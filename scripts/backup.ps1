[CmdletBinding()]
param(
    [string]$Destination,
    [switch]$LeaveApplicationStopped
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "compose-operations.ps1")

$applicationServices = @("api", "frontend", "worker-ingest", "worker-train")
$runningApplicationServices = @()
$databaseTempPath = $null
$backupCompleted = $false
$backupDirectoryCreated = $false

Push-Location $script:RepositoryRoot
try {
    Assert-OperatorPrerequisites
    $postgresId = Get-PostgresContainerId

    if ([string]::IsNullOrWhiteSpace($Destination)) {
        $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
        $suffix = [guid]::NewGuid().ToString("N").Substring(0, 8)
        $Destination = Join-Path (Join-Path $script:RepositoryRoot "backups") "mccarthy-$stamp-$suffix"
    }
    if (-not [System.IO.Path]::IsPathRooted($Destination)) {
        $Destination = Join-Path $script:RepositoryRoot $Destination
    }
    $Destination = [System.IO.Path]::GetFullPath($Destination)
    if (Test-Path -LiteralPath $Destination) {
        throw "Backup destination already exists: $Destination"
    }
    $null = New-Item -ItemType Directory -Path $Destination -Force
    $backupDirectoryCreated = $true

    $runningApplicationServices = @(Get-RunningComposeServices -Services $applicationServices)
    if ($runningApplicationServices.Count -gt 0) {
        Write-Host "Stopping API, frontend and workers for a consistent snapshot (allowing warm worker shutdown)..." -ForegroundColor Cyan
        Invoke-Compose -Arguments (@("stop", "--timeout", "1800") + $applicationServices)
    }

    Write-Host "Checking PostgreSQL readiness..." -ForegroundColor Cyan
    Invoke-Compose -Arguments @(
        "exec", "-T", "postgres", "sh", "-c",
        'pg_isready --username="$POSTGRES_USER" --dbname="$POSTGRES_DB"'
    )

    $revision = Get-PostgresMigrationRevision
    if ([string]::IsNullOrWhiteSpace($revision)) {
        throw "The database has no Alembic revision. Refusing to create an unversioned application backup."
    }

    $databaseName = "database.dump"
    $storageName = "storage.tar.gz"
    $databaseTempPath = "/tmp/mccarthy-backup-$([guid]::NewGuid().ToString('N')).dump"
    $databasePath = Join-Path $Destination $databaseName
    $storagePath = Join-Path $Destination $storageName

    Write-Host "Creating a PostgreSQL custom-format dump..." -ForegroundColor Cyan
    $dumpCommand = 'pg_dump --format=custom --no-owner --no-acl --username="$POSTGRES_USER" --dbname="$POSTGRES_DB" --file=' + $databaseTempPath
    Invoke-Compose -Arguments @("exec", "-T", "postgres", "sh", "-c", $dumpCommand)
    Invoke-Docker -Arguments @("cp", "${postgresId}:$databaseTempPath", $databasePath)
    Invoke-Compose -Arguments @(
        "exec", "-T", "postgres", "sh", "-c",
        "pg_restore --list $databaseTempPath >/dev/null"
    )

    Write-Host "Archiving the application storage volume..." -ForegroundColor Cyan
    $apiContainerId = Ensure-ApiStorageContainer -RequireExistingStorageVolume
    Invoke-StorageArchiveHelper -Operation "create" -ArchivePath "/tmp/storage.tar.gz" `
        -ApiContainerId $apiContainerId -CopyToHost $storagePath

    $databaseFile = Get-Item -LiteralPath $databasePath
    $storageFile = Get-Item -LiteralPath $storagePath
    $gitCommit = (& git -C $script:RepositoryRoot rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0) {
        throw "Could not read the current Git commit for the backup manifest."
    }
    $projectName = Get-DockerOutput -Arguments @(
        "inspect", "--format", '{{ index .Config.Labels "com.docker.compose.project" }}', $postgresId
    )

    $manifest = [ordered]@{
        format_version = 1
        application = "McCarthy AI"
        created_at_utc = (Get-Date).ToUniversalTime().ToString("o")
        git_commit = $gitCommit
        compose_project = $projectName
        database_migration_revision = $revision
        files = [ordered]@{
            database_dump = [ordered]@{
                name = $databaseName
                size_bytes = $databaseFile.Length
                sha256 = (Get-FileHash -LiteralPath $databasePath -Algorithm SHA256).Hash.ToLowerInvariant()
            }
            storage_archive = [ordered]@{
                name = $storageName
                size_bytes = $storageFile.Length
                sha256 = (Get-FileHash -LiteralPath $storagePath -Algorithm SHA256).Hash.ToLowerInvariant()
            }
        }
        exclusions = @(".env and application secrets", "Redis broker, cache and rate-limit state")
    }
    $manifest | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $Destination "manifest.json") -Encoding UTF8
    $backupCompleted = $true

    Write-Host "`nBackup completed successfully:" -ForegroundColor Green
    Write-Host "BACKUP_PATH=$Destination"
    Write-Host "Database revision: $revision"
    Write-Host "Database dump: $($databaseFile.Length) bytes"
    Write-Host "Storage archive: $($storageFile.Length) bytes"
    Write-Host "Keep this backup and your .env file in separate protected locations."
}
finally {
    if (-not [string]::IsNullOrWhiteSpace($databaseTempPath)) {
        try {
            Invoke-Compose -Arguments @("exec", "-T", "postgres", "rm", "-f", $databaseTempPath)
        }
        catch {
            Write-Warning "Could not remove the temporary database dump from the PostgreSQL container: $_"
        }
    }
    if ($runningApplicationServices.Count -gt 0 -and (-not $backupCompleted -or -not $LeaveApplicationStopped)) {
        try {
            Write-Host "Restarting the application services that were running before the backup..." -ForegroundColor Cyan
            Invoke-Compose -Arguments (@("start") + $runningApplicationServices)
        }
        catch {
            Write-Warning "The backup was taken, but one or more application services did not restart: $_"
        }
    }
    elseif ($runningApplicationServices.Count -gt 0 -and $backupCompleted -and $LeaveApplicationStopped) {
        Write-Host "Application services remain stopped for the caller's upgrade operation." -ForegroundColor Yellow
    }
    if (-not $backupCompleted -and $backupDirectoryCreated -and -not [string]::IsNullOrWhiteSpace($Destination) -and
        (Test-Path -LiteralPath $Destination -PathType Container)) {
        Remove-Item -LiteralPath $Destination -Recurse -Force
    }
    Pop-Location
}
