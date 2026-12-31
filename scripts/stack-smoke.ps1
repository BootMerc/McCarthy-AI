[CmdletBinding()]
param(
    [ValidateRange(60, 900)]
    [int]$WaitTimeoutSeconds = 240
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$composeFile = Join-Path $repositoryRoot "compose.yaml"
$environmentFile = Join-Path $repositoryRoot ".env"
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$suffix = [guid]::NewGuid().ToString("N").Substring(0, 8)
$projectName = "mccarthy-stack-smoke-$timestamp-$suffix"
$imageName = "mccarthy-backend:$projectName"
$testImageName = "mccarthy-backend-test:$projectName"
$frontendImageName = "mccarthy-frontend:$projectName"
$overrideFile = Join-Path $env:TEMP "$projectName.override.yaml"
$locationPushed = $false
$script:ComposePrefix = @(
    "compose",
    "--project-name", $projectName,
    "--env-file", $environmentFile,
    "-f", $composeFile,
    "-f", $overrideFile
)
$smokeStarted = $false
$overrideWritten = $false

function Get-DockerOutput {
    param([Parameter(Mandatory = $true)][string[]]$Arguments)

    $output = & docker @Arguments
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "Docker command failed (exit $exitCode): docker $($Arguments -join ' ')"
    }
    return [string]::Join([Environment]::NewLine, @($output)).Trim()
}

function Invoke-Docker {
    param([Parameter(Mandatory = $true)][string[]]$Arguments)

    & docker @Arguments
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "Docker command failed (exit $exitCode): docker $($Arguments -join ' ')"
    }
}

function Get-ComposeOutput {
    param([Parameter(Mandatory = $true)][string[]]$Arguments)

    $allArguments = @($script:ComposePrefix) + @($Arguments)
    return Get-DockerOutput -Arguments $allArguments
}

function Invoke-Compose {
    param([Parameter(Mandatory = $true)][string[]]$Arguments)

    $allArguments = @($script:ComposePrefix) + @($Arguments)
    Invoke-Docker -Arguments $allArguments
}

function Get-HostPort {
    param(
        [Parameter(Mandatory = $true)][string]$Service,
        [Parameter(Mandatory = $true)][int]$ContainerPort
    )

    $mapping = Get-ComposeOutput -Arguments @("port", $Service, [string]$ContainerPort)
    if ($mapping -notmatch ":(?<port>\d+)$") {
        throw "Could not read the dynamically assigned host port for $Service."
    }
    return [int]$Matches["port"]
}

function Restore-ProcessEnvironment {
    param([Parameter(Mandatory = $true)][hashtable]$PreviousValues)

    foreach ($name in $PreviousValues.Keys) {
        [Environment]::SetEnvironmentVariable($name, $PreviousValues[$name], "Process")
    }
}

try {
    Push-Location $repositoryRoot
    $locationPushed = $true

Write-Host "McCarthy isolated Compose stack smoke test" -ForegroundColor Cyan
    Write-Host "Disposable Compose project: $projectName"
    Write-Host "The regular Compose project and its volumes will not be stopped or removed."

    foreach ($commandName in @("docker", "uv", "npm", "curl.exe")) {
        if (-not (Get-Command $commandName -ErrorAction SilentlyContinue)) {
            throw "Required command '$commandName' was not found on PATH."
        }
    }
    if (-not (Test-Path -LiteralPath $environmentFile -PathType Leaf)) {
        throw "Local .env is missing. Copy .env.example to .env and configure it first."
    }

    $null = Get-DockerOutput -Arguments @("info", "--format", "{{.ServerVersion}}")
    $composeVersionText = Get-DockerOutput -Arguments @("compose", "version", "--short")
    if ($composeVersionText -notmatch "(?<version>\d+\.\d+\.\d+)") {
        throw "Could not determine the Docker Compose version from '$composeVersionText'."
    }
    if ([version]$Matches["version"] -lt [version]"2.24.4") {
        throw "Docker Compose 2.24.4 or newer is required for safe ports: !override support."
    }

    $regularProjectServices = Get-DockerOutput -Arguments @(
        "compose", "--env-file", $environmentFile, "-f", $composeFile,
        "ps", "--services", "--status", "running"
    )
    if (-not [string]::IsNullOrWhiteSpace($regularProjectServices)) {
        throw "The regular Compose project is running ($regularProjectServices). Stop it yourself before this memory-intensive smoke test; this script will not stop it."
    }

    $existingContainers = Get-DockerOutput -Arguments @(
        "ps", "--all", "--quiet", "--filter", "label=com.docker.compose.project=$projectName"
    )
    $existingVolumes = Get-DockerOutput -Arguments @(
        "volume", "ls", "--quiet", "--filter", "label=com.docker.compose.project=$projectName"
    )
    $existingNetworks = Get-DockerOutput -Arguments @(
        "network", "ls", "--quiet", "--filter", "label=com.docker.compose.project=$projectName"
    )
    if ($existingContainers -or $existingVolumes -or $existingNetworks) {
        throw "A resource already exists for the generated project name. Nothing was changed; rerun the script to generate a new name."
    }

    $override = @"
services:
  postgres:
    ports: !override
      - "127.0.0.1::5432"
    mem_limit: 512m
  redis:
    ports: !override
      - "127.0.0.1::6379"
    mem_limit: 256m
    command: !override
      - redis-server
      - --appendonly
      - "yes"
      - --maxmemory
      - 192mb
      - --maxmemory-policy
      - noeviction
  migrate:
    image: "$imageName"
  api:
    image: "$imageName"
    ports: !override
      - "127.0.0.1::8000"
    mem_limit: 512m
    environment:
      API_MEM_LIMIT: "512m"
      INFERENCE_CACHE_MAX_MB: "64"
      STORAGE_ROOT: /app/storage
  frontend:
    image: "$frontendImageName"
    ports: !override
      - "127.0.0.1::3000"
    mem_limit: 128m
  worker-ingest:
    image: "$imageName"
    mem_limit: 512m
    environment:
      INGEST_WORKER_MEM_LIMIT: "512m"
      INGEST_MEMORY_BUDGET_MB: "256"
      STORAGE_ROOT: /app/storage
  worker-train:
    image: "$imageName"
    mem_limit: 512m
    environment:
      TRAIN_WORKER_MEM_LIMIT: "512m"
      TRAIN_MEMORY_BUDGET_MB: "256"
      STORAGE_ROOT: /app/storage
  integration-tests:
    image: "$testImageName"
    build:
      context: .
      dockerfile: backend/Dockerfile
      target: integration-test
    profiles:
      - tests
    user: "10001:10001"
    mem_limit: 768m
    env_file:
      - .env
    environment:
      APP_ENV: development
      DATABASE_URL: "postgresql+psycopg://`${POSTGRES_USER:-mccarthy}:`${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in .env}@postgres:5432/`${POSTGRES_DB:-mccarthy}"
      REDIS_URL: "redis://redis:6379/0"
      STORAGE_ROOT: /app/storage
      API_PROXY_TARGET: "http://api:8000"
    volumes: !override
      - storage_data:/app/storage
    command:
      - pytest
      - -q
      - -p
      - no:cacheprovider
      - -o
      - addopts=-ra --strict-markers --strict-config --import-mode=importlib
      - -m
      - integration
      - backend/tests/integration
"@
    Set-Content -LiteralPath $overrideFile -Value $override -Encoding UTF8
    $overrideWritten = $true

    Write-Host "`nValidating isolated Compose configuration..." -ForegroundColor Cyan
    Invoke-Compose -Arguments @("config", "--quiet")

    Write-Host "`nBuilding the backend, frontend and integration-test images..." -ForegroundColor Cyan
    $smokeStarted = $true
    Invoke-Compose -Arguments @("build", "api", "integration-tests", "frontend")

    Write-Host "`nStarting the isolated services..." -ForegroundColor Cyan
    Invoke-Compose -Arguments @(
        "up", "--detach", "--no-build", "--wait", "--wait-timeout", [string]$WaitTimeoutSeconds
    )

    $migrationContainer = Get-ComposeOutput -Arguments @("ps", "--all", "--quiet", "migrate")
    if ([string]::IsNullOrWhiteSpace($migrationContainer)) {
        throw "The migration container was not found after Compose startup."
    }
    $migrationStatus = Get-DockerOutput -Arguments @(
        "inspect", "--format", "{{.State.Status}}", $migrationContainer
    )
    $migrationExitCode = Get-DockerOutput -Arguments @(
        "inspect", "--format", "{{.State.ExitCode}}", $migrationContainer
    )
    if ($migrationStatus -ne "exited" -or [int]$migrationExitCode -ne 0) {
        throw "The Alembic migration did not complete successfully (status=$migrationStatus, exit=$migrationExitCode)."
    }
    Write-Host "PASS: Alembic migration completed successfully." -ForegroundColor Green

    Write-Host "`nVerifying the registry migration downgrade/upgrade round-trip against disposable PostgreSQL..." -ForegroundColor Cyan
    Invoke-Compose -Arguments @(
        "run", "--rm", "--no-deps", "integration-tests", "python", "scripts/migration_roundtrip.py"
    )

    $apiPort = Get-HostPort -Service "api" -ContainerPort 8000
    $readyResponse = Invoke-RestMethod -Uri "http://127.0.0.1:$apiPort/health/ready" -TimeoutSec 10
    if ($readyResponse.status -ne "ready") {
        throw "The API readiness endpoint returned an unexpected status."
    }
    Write-Host "PASS: API readiness confirms PostgreSQL and Redis are reachable." -ForegroundColor Green

    $frontendPort = Get-HostPort -Service "frontend" -ContainerPort 3000
    $frontendHealth = & curl.exe --silent --show-error --fail --max-time 10 "http://127.0.0.1:$frontendPort/health/live"
    if ($LASTEXITCODE -ne 0 -or $frontendHealth.Trim() -ne "ok") {
        throw "The frontend container health endpoint returned an unexpected status."
    }
    Write-Host "PASS: The production frontend container is serving HTTP." -ForegroundColor Green

    $previousEnvironment = @{}
    foreach ($name in @("APP_ENV", "API_PROXY_TARGET", "MCCARTHY_LIVE_E2E", "MCCARTHY_BASE_URL")) { # gitleaks:allow - environment variable names, not credential values
        $previousEnvironment[$name] = [Environment]::GetEnvironmentVariable($name, "Process")
    }

    try {
        $env:APP_ENV = "development"
        $env:API_PROXY_TARGET = "http://127.0.0.1:$apiPort"

        Write-Host "`nRunning integration tests inside the isolated Docker network with the API storage volume..." -ForegroundColor Cyan
        Invoke-Compose -Arguments @("run", "--rm", "--no-deps", "integration-tests")

        $env:MCCARTHY_LIVE_E2E = "1"
        $env:MCCARTHY_BASE_URL = "http://127.0.0.1:$frontendPort"
        Write-Host "`nRunning the live Chromium workflow through the production frontend proxy and isolated API/workers..." -ForegroundColor Cyan
        & npm --prefix frontend run test:e2e -- --grep "@live" --workers=1
        $browserExitCode = $LASTEXITCODE
        if ($browserExitCode -ne 0) {
            throw "Live browser dataset, training and artifact lifecycle tests failed (exit $browserExitCode)."
        }
    }
    finally {
        Restore-ProcessEnvironment -PreviousValues $previousEnvironment
    }

    Write-Host "`nPASS: All isolated stack smoke checks completed." -ForegroundColor Green
    Invoke-Compose -Arguments @("ps", "--all")
}
catch {
    Write-Error $_
}
finally {
    try {
        if ($smokeStarted) {
            Write-Warning "Cleanup is limited to Compose project '$projectName' and its uniquely named test resources."
            $confirmation = Read-Host "Type the exact project name to remove its containers, network and disposable volumes"
            if ($confirmation -ceq $projectName) {
                $cleanupSucceeded = $false
                try {
                    Invoke-Compose -Arguments @("down", "--volumes", "--remove-orphans")
                    $cleanupSucceeded = $true
                }
                catch {
                    Write-Warning "Compose cleanup failed: $_"
                }

                if ($cleanupSucceeded) {
                    try {
                        Invoke-Docker -Arguments @("image", "rm", $imageName)
                    }
                    catch {
                        Write-Warning "The isolated image could not be removed automatically: $_"
                    }
                    try {
                        Invoke-Docker -Arguments @("image", "rm", $testImageName)
                    }
                    catch {
                        Write-Warning "The isolated integration-test image could not be removed automatically: $_"
                    }
                    try {
                        Invoke-Docker -Arguments @("image", "rm", $frontendImageName)
                    }
                    catch {
                        Write-Warning "The isolated frontend image could not be removed automatically: $_"
                    }
                    if (Test-Path -LiteralPath $overrideFile) {
                        Remove-Item -LiteralPath $overrideFile -Force
                    }
                    Write-Host "Disposable Compose resources cleaned up." -ForegroundColor Green
                }
                else {
                    Write-Warning "Resources were not fully removed. Keep this override file for a targeted retry: $overrideFile"
                }
            }
            else {
                Write-Warning "Cleanup was not confirmed. The test stack remains isolated and running."
                Write-Host "Override file retained: $overrideFile"
                Write-Host "To remove only this test project later, run:"
                Write-Host "docker compose --project-name $projectName --env-file `"$environmentFile`" -f `"$composeFile`" -f `"$overrideFile`" down --volumes --remove-orphans"
            }
        }
        elseif ($overrideWritten -and (Test-Path -LiteralPath $overrideFile)) {
            Remove-Item -LiteralPath $overrideFile -Force
        }
    }
    finally {
        if ($locationPushed) {
            Pop-Location
        }
    }
}
