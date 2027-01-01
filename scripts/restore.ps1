[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = "High")]
param(
    [Parameter(Mandatory = $true)]
    [string]$BackupPath,
    [ValidateRange(60, 900)]
    [int]$WaitTimeoutSeconds = 300
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "compose-operations.ps1")

$applicationServices = @("api", "frontend", "worker-ingest", "worker-train")
$dataServices = @("postgres", "redis")
$allServices = $dataServices + $applicationServices
$runningServicesBeforeRestore = @()
$databaseTempPath = $null
$restoreDataCompleted = $false
$restoreCompleted = $false
$restoreSkipped = $false

function Assert-BackupFile {
    param(
        [Parameter(Mandatory = $true)]$Record,
        [Parameter(Mandatory = $true)][string]$ExpectedName,
        [Parameter(Mandatory = $true)][string]$BackupDirectory
    )

    if ($Record.name -ne $ExpectedName) {
        throw "The backup manifest must reference '$ExpectedName'; refusing an unexpected path."
    }
    $path = Join-Path $BackupDirectory $ExpectedName
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Backup file is missing: $path"
    }
    $file = Get-Item -LiteralPath $path
    if ([long]$Record.size_bytes -ne $file.Length) {
        throw "Backup file size does not match the manifest: $ExpectedName"
    }
    $actualHash = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualHash -ne ([string]$Record.sha256).ToLowerInvariant()) {
        throw "Backup SHA-256 verification failed: $ExpectedName"
    }
    return $path
}

Push-Location $script:RepositoryRoot
try {
    Assert-OperatorPrerequisites -SkipEngine
    $BackupPath = (Resolve-Path -LiteralPath $BackupPath).Path
    if (-not (Test-Path -LiteralPath $BackupPath -PathType Container)) {
        throw "BackupPath must be a directory containing manifest.json: $BackupPath"
    }
    $manifestPath = Join-Path $BackupPath "manifest.json"
    if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
        throw "Backup manifest is missing: $manifestPath"
    }
    $manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
    if ([int]$manifest.format_version -ne 1 -or $manifest.application -ne "McCarthy AI") {
        throw "Unsupported or invalid McCarthy AI backup manifest."
    }
    $databasePath = Assert-BackupFile -Record $manifest.files.database_dump `
        -ExpectedName "database.dump" -BackupDirectory $BackupPath
    $storagePath = Assert-BackupFile -Record $manifest.files.storage_archive `
        -ExpectedName "storage.tar.gz" -BackupDirectory $BackupPath

    $projectTarget = "the configured PostgreSQL database and /app/storage volume"
    if (-not $PSCmdlet.ShouldProcess($projectTarget, "Replace application data from backup '$BackupPath'")) {
        $restoreSkipped = $true
        return
    }
    $null = Get-DockerOutput -Arguments @("info", "--format", "{{.ServerVersion}}")

    Write-Host "Building the checked-out backend and frontend images before changing persistent data..." -ForegroundColor Cyan
    Invoke-Compose -Arguments @("build", "api", "frontend")

    $runningServicesBeforeRestore = @(Get-RunningComposeServices -Services $allServices)
    $runningApplicationServices = @(
        $runningServicesBeforeRestore | Where-Object { $applicationServices -contains $_ }
    )
    if ($runningApplicationServices.Count -gt 0) {
        Write-Host "Stopping API, frontend and workers before replacing persistent data..." -ForegroundColor Cyan
        Invoke-Compose -Arguments (@("stop", "--timeout", "1800") + $applicationServices)
    }

    Write-Host "Starting PostgreSQL and Redis for the restore..." -ForegroundColor Cyan
    Invoke-Compose -Arguments @("up", "--detach", "--wait", "--wait-timeout", "120", "postgres", "redis")
    $postgresId = Get-PostgresContainerId
    $apiContainerId = Ensure-ApiStorageContainer -SkipImageBuild

    $databaseTempPath = "/tmp/mccarthy-restore-$([guid]::NewGuid().ToString('N')).dump"
    Write-Host "Copying and validating the PostgreSQL archive before changing the database..." -ForegroundColor Cyan
    Invoke-Docker -Arguments @("cp", $databasePath, "${postgresId}:$databaseTempPath")
    Invoke-Compose -Arguments @(
        "exec", "-T", "postgres", "sh", "-c", "pg_restore --list $databaseTempPath >/dev/null"
    )

    Write-Host "Validating the storage archive before changing the storage volume..." -ForegroundColor Cyan
    Invoke-StorageArchiveHelper -Operation "verify" -ArchivePath "/tmp/storage-restore.tar.gz" `
        -ApiContainerId $apiContainerId -CopyFromHost $storagePath

    Write-Warning "This operation permanently replaces the configured database and all files in /app/storage."
    Write-Host "Backup Alembic revision: $($manifest.database_migration_revision)"
    Write-Host "Backup Git commit: $($manifest.git_commit)"

    Write-Host "Restoring PostgreSQL..." -ForegroundColor Cyan
    $restoreDatabaseCommand = 'dropdb --if-exists --force --username="$POSTGRES_USER" "$POSTGRES_DB" && createdb --username="$POSTGRES_USER" --owner="$POSTGRES_USER" "$POSTGRES_DB" && pg_restore --exit-on-error --no-owner --no-acl --username="$POSTGRES_USER" --dbname="$POSTGRES_DB" ' + $databaseTempPath
    Invoke-Compose -Arguments @("exec", "-T", "postgres", "sh", "-c", $restoreDatabaseCommand)

    Write-Host "Restoring application files..." -ForegroundColor Cyan
    Invoke-StorageArchiveHelper -Operation "restore" -ArchivePath "/tmp/storage-restore.tar.gz" `
        -ApiContainerId $apiContainerId -CopyFromHost $storagePath

    Write-Host "Clearing Redis broker/cache state so stale queued messages are not replayed..." -ForegroundColor Cyan
    Invoke-Compose -Arguments @("exec", "-T", "redis", "redis-cli", "FLUSHDB")

    Write-Host "Applying migrations from the checked-out application version..." -ForegroundColor Cyan
    Invoke-Compose -Arguments @("run", "--rm", "--no-deps", "migrate")
    $restoredRevision = Get-PostgresMigrationRevision
    if ([string]::IsNullOrWhiteSpace($restoredRevision)) {
        throw "Restore completed without a readable Alembic revision."
    }
    Invoke-Compose -Arguments @("exec", "-T", "postgres", "rm", "-f", $databaseTempPath)
    $databaseTempPath = $null
    $restoreDataCompleted = $true

    if ($runningApplicationServices.Count -gt 0) {
        Write-Host "Recreating application services with the checked-out images..." -ForegroundColor Cyan
        Invoke-Compose -Arguments (
            @("up", "--detach", "--no-deps", "--wait", "--wait-timeout", [string]$WaitTimeoutSeconds) +
            $runningApplicationServices
        )
    }
    $dataServicesToStop = @(
        $dataServices | Where-Object { $runningServicesBeforeRestore -notcontains $_ }
    )
    if ($dataServicesToStop.Count -gt 0) {
        Invoke-Compose -Arguments (@("stop") + $dataServicesToStop)
    }

    $restoreCompleted = $true
    Write-Host "`nRestore completed successfully." -ForegroundColor Green
    Write-Host "Restored revision after current-code migrations: $restoredRevision"
    Write-Host "Redis was reset; rate-limit counters and queued broker messages were not restored."
}
finally {
    if (-not [string]::IsNullOrWhiteSpace($databaseTempPath)) {
        try {
            Invoke-Compose -Arguments @("exec", "-T", "postgres", "rm", "-f", $databaseTempPath)
        }
        catch {
            Write-Warning "Could not remove the temporary database dump from PostgreSQL: $_"
        }
    }
    if ($restoreSkipped) {
        Write-Host "Restore skipped; no application data was changed." -ForegroundColor Yellow
    }
    elseif (-not $restoreCompleted) {
        if ($restoreDataCompleted) {
            Write-Warning "The database, storage and migrations were restored, but the service restart/cleanup stage did not finish. Check docker compose ps and logs before exposing the app."
        }
        else {
            Write-Warning "Restore did not complete cleanly. Check docker compose ps and logs; if database replacement began, retry from the unchanged backup before exposing the app."
        }
    }
    Pop-Location
}
