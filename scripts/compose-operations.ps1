# Shared Docker Compose helpers for the self-hosted operator scripts.

$script:RepositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$script:EnvironmentFile = Join-Path $script:RepositoryRoot ".env"
$script:ComposeFile = Join-Path $script:RepositoryRoot "compose.yaml"
$script:ComposePrefix = @(
    "compose",
    "--project-directory", $script:RepositoryRoot,
    "--env-file", $script:EnvironmentFile,
    "-f", $script:ComposeFile
)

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

    return (Get-DockerOutput -Arguments (@($script:ComposePrefix) + @($Arguments)))
}

function Invoke-Compose {
    param([Parameter(Mandatory = $true)][string[]]$Arguments)

    Invoke-Docker -Arguments (@($script:ComposePrefix) + @($Arguments))
}

function Assert-OperatorPrerequisites {
    param([switch]$SkipEngine)

    foreach ($commandName in @("docker", "git")) {
        if (-not (Get-Command $commandName -ErrorAction SilentlyContinue)) {
            throw "Required command '$commandName' was not found on PATH."
        }
    }
    if (-not (Test-Path -LiteralPath $script:EnvironmentFile -PathType Leaf)) {
        throw "The repository .env file is missing. Copy .env.example to .env and configure it first."
    }
    if (-not $SkipEngine) {
        $null = Get-DockerOutput -Arguments @("info", "--format", "{{.ServerVersion}}")
    }
    Invoke-Compose -Arguments @("config", "--quiet")
}

function Get-RunningComposeServices {
    param([Parameter(Mandatory = $true)][string[]]$Services)

    $running = [System.Collections.Generic.List[string]]::new()
    foreach ($service in $Services) {
        $containerId = Get-ComposeOutput -Arguments @("ps", "--quiet", "--status", "running", $service)
        if (-not [string]::IsNullOrWhiteSpace($containerId)) {
            $running.Add($service)
        }
    }
    return @($running.ToArray())
}

function Get-ComposeContainerId {
    param(
        [Parameter(Mandatory = $true)][string]$Service,
        [switch]$IncludeStopped
    )

    $arguments = @("ps", "--quiet")
    if ($IncludeStopped) {
        $arguments += "--all"
    }
    $arguments += $Service
    $containerId = Get-ComposeOutput -Arguments $arguments
    if ([string]::IsNullOrWhiteSpace($containerId)) {
        return $null
    }
    $ids = @($containerId -split "\r?\n" | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
    if ($ids.Count -ne 1) {
        throw "Expected one Compose container for service '$Service'; found $($ids.Count). Scaling is not supported by this operator script."
    }
    return $ids[0].Trim()
}

function Get-ComposeStorageVolumeName {
    param([Parameter(Mandatory = $true)][string]$ProjectName)

    $volumeOutput = Get-DockerOutput -Arguments @(
        "volume", "ls", "--quiet",
        "--filter", "label=com.docker.compose.project=$ProjectName",
        "--filter", "label=com.docker.compose.volume=storage_data"
    )
    if ([string]::IsNullOrWhiteSpace($volumeOutput)) {
        return $null
    }
    $volumes = @($volumeOutput -split "\r?\n" | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
    if ($volumes.Count -ne 1) {
        throw "Expected exactly one storage_data volume for Compose project '$ProjectName'; found $($volumes.Count)."
    }
    return $volumes[0].Trim()
}

function Ensure-ApiStorageContainer {
    param(
        [switch]$RequireExistingStorageVolume,
        [switch]$SkipImageBuild
    )

    $expectedStorageVolume = $null
    if ($RequireExistingStorageVolume) {
        $postgresContainer = Get-PostgresContainerId
        $projectName = Get-DockerOutput -Arguments @(
            "inspect", "--format", '{{ index .Config.Labels `com.docker.compose.project` }}', $postgresContainer
        )
        $storageVolume = Get-ComposeStorageVolumeName -ProjectName $projectName
        if ([string]::IsNullOrWhiteSpace($storageVolume)) {
            throw "The Compose storage_data volume does not exist. Refusing to create a backup of an empty replacement volume."
        }
        $expectedStorageVolume = $storageVolume
    }
    # The API container can be from the previous release (notably on the first CP3
    # upgrade). Build the current checkout so the one-shot helper has the archive CLI.
    if (-not $SkipImageBuild) {
        Invoke-Compose -Arguments @("build", "api") | Out-Host
    }
    $containerId = Get-ComposeContainerId -Service "api" -IncludeStopped
    if ([string]::IsNullOrWhiteSpace($containerId)) {
        Write-Host "Creating the API service container so the existing storage volume can be mounted..." -ForegroundColor Cyan
        Invoke-Compose -Arguments @("create", "--no-deps", "api")
        $containerId = Get-ComposeContainerId -Service "api" -IncludeStopped
    }
    if ([string]::IsNullOrWhiteSpace($containerId)) {
        throw "Could not find or create the API container required to mount storage_data."
    }
    $running = Get-DockerOutput -Arguments @("inspect", "--format", "{{.State.Running}}", $containerId)
    if ($running -eq "true") {
        throw "The API container must be stopped before storage maintenance."
    }
    $mounts = Get-DockerOutput -Arguments @(
        "inspect", "--format", "{{range .Mounts}}{{println .Destination}}{{end}}", $containerId
    )
    if ($mounts -notmatch "(?m)^/app/storage$") {
        throw "The API container does not mount /app/storage; refusing to touch an unknown volume."
    }
    if (-not [string]::IsNullOrWhiteSpace($expectedStorageVolume)) {
        $mountedStorageVolume = Get-DockerOutput -Arguments @(
            "inspect", "--format", '{{range .Mounts}}{{if eq .Destination `/app/storage`}}{{.Name}}{{end}}{{end}}', $containerId
        )
        if ($mountedStorageVolume -ne $expectedStorageVolume) {
            throw "The API container's /app/storage mount does not match this Compose project's storage_data volume."
        }
    }
    return $containerId
}

function Invoke-StorageArchiveHelper {
    param(
        [Parameter(Mandatory = $true)][ValidateSet("create", "verify", "restore")][string]$Operation,
        [Parameter(Mandatory = $true)][string]$ArchivePath,
        [Parameter(Mandatory = $true)][string]$ApiContainerId,
        [string]$CopyFromHost,
        [string]$CopyToHost
    )

    $apiImage = "mccarthy-backend:local"
    $helperName = "mccarthy-storage-$Operation-$([guid]::NewGuid().ToString('N').Substring(0, 10))"
    $helperId = Get-DockerOutput -Arguments @(
        "create", "--name", $helperName,
        "--volumes-from", $ApiContainerId,
        "--entrypoint", "python", $apiImage,
        "-m", "mccarthy_api.operations.storage_archive", $Operation, $ArchivePath
    )
    try {
        if (-not [string]::IsNullOrWhiteSpace($CopyFromHost)) {
            Invoke-Docker -Arguments @("cp", $CopyFromHost, "${helperId}:$ArchivePath")
        }
        Invoke-Docker -Arguments @("start", "--attach", $helperId)
        if ($Operation -eq "create") {
            if ([string]::IsNullOrWhiteSpace($CopyToHost)) {
                throw "CopyToHost is required when creating a storage archive."
            }
            Invoke-Docker -Arguments @("cp", "${helperId}:$ArchivePath", $CopyToHost)
        }
    }
    finally {
        $null = & docker rm --force $helperId 2>&1
    }
}

function Get-PostgresContainerId {
    $containerId = Get-ComposeContainerId -Service "postgres"
    if ([string]::IsNullOrWhiteSpace($containerId)) {
        throw "The PostgreSQL service is not running. Start the Compose stack before backing up or restoring."
    }
    return $containerId
}

function Get-PostgresMigrationRevision {
    $psqlCommand = 'psql --no-psqlrc --set=ON_ERROR_STOP=1 --username=$POSTGRES_USER --dbname=$POSTGRES_DB --tuples-only --no-align'
    $arguments = @($script:ComposePrefix) + @("exec", "-T", "postgres", "sh", "-c", $psqlCommand)
    $output = "SELECT version_num FROM alembic_version;" | & docker @arguments
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "Could not read the PostgreSQL Alembic migration revision (exit $exitCode)."
    }
    return [string]::Join([Environment]::NewLine, @($output)).Trim()
}
