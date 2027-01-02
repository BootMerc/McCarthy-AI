[CmdletBinding()]
param(
    [string]$BackupRoot = "backups",
    [ValidateRange(60, 900)]
    [int]$WaitTimeoutSeconds = 300
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "compose-operations.ps1")

Push-Location $script:RepositoryRoot
$backupPath = $null
$previousCommit = $null
$upgradeCompleted = $false
try {
    Assert-OperatorPrerequisites
    $gitStatus = (& git status --porcelain)
    if ($LASTEXITCODE -ne 0) {
        throw "Could not inspect Git working-tree status."
    }
    if (-not [string]::IsNullOrWhiteSpace([string]::Join("", @($gitStatus)))) {
        throw "The working tree is not clean. Commit or stash local changes before upgrading."
    }
    $upstream = (& git rev-parse --abbrev-ref --symbolic-full-name '@{u}')
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace([string]$upstream)) {
        throw "The current branch must track a remote upstream before the pre-upgrade backup is taken."
    }
    $previousCommit = (& git rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0) {
        throw "Could not read the current Git commit."
    }

    if (-not [System.IO.Path]::IsPathRooted($BackupRoot)) {
        $BackupRoot = Join-Path $script:RepositoryRoot $BackupRoot
    }
    $stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
    $backupPath = Join-Path ([System.IO.Path]::GetFullPath($BackupRoot)) "pre-upgrade-$stamp"

    Write-Host "Creating a verified pre-upgrade database and storage backup..." -ForegroundColor Cyan
    & (Join-Path $PSScriptRoot "backup.ps1") -Destination $backupPath -LeaveApplicationStopped
    if (-not $?) {
        throw "The pre-upgrade backup script failed. The application was not upgraded."
    }

    Write-Host "Pulling the current branch with fast-forward-only semantics..." -ForegroundColor Cyan
    & git -C $script:RepositoryRoot pull --ff-only
    if ($LASTEXITCODE -ne 0) {
        throw "Git pull failed. No new application images have been built."
    }
    Write-Host "Validating the updated Compose configuration..." -ForegroundColor Cyan
    Invoke-Compose -Arguments @("config", "--quiet")
    $newCommit = (& git rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0) {
        throw "Could not read the updated Git commit."
    }

    Write-Host "Building current backend and frontend images..." -ForegroundColor Cyan
    Invoke-Compose -Arguments @("build")

    Write-Host "Starting the updated stack; the migration gate runs before the API and workers..." -ForegroundColor Cyan
    Invoke-Compose -Arguments @(
        "up", "--detach", "--wait", "--wait-timeout", [string]$WaitTimeoutSeconds
    )

    $upgradeCompleted = $true
    Write-Host "`nUpgrade completed successfully." -ForegroundColor Green
    Write-Host "Previous commit: $previousCommit"
    Write-Host "Current commit:  $newCommit"
    Write-Host "Pre-upgrade backup: $backupPath"
}
catch {
    Write-Error $_
    if (-not [string]::IsNullOrWhiteSpace($backupPath)) {
        Write-Warning "The application was not automatically rolled back. The pre-upgrade backup is: $backupPath"
        if (-not [string]::IsNullOrWhiteSpace($previousCommit)) {
            Write-Warning "For rollback, check out commit $previousCommit, rebuild its images, restore the backup with scripts/restore.ps1, then start the stack."
        }
    }
    throw
}
finally {
    if (-not $upgradeCompleted) {
        Write-Warning "The upgrade did not complete. Application services may be stopped or partially started; inspect docker compose ps and logs before exposing the app or retrying/restoring."
    }
    Pop-Location
}
