[CmdletBinding()]
param(
    [switch]$SkipE2E
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$frontendDirectory = Join-Path $repositoryRoot "frontend"

function Invoke-Check {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][scriptblock]$Command
    )

    Write-Host "`n== $Name ==" -ForegroundColor Cyan
    & $Command
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        throw "Check failed (exit $exitCode): $Name"
    }
    Write-Host "PASS: $Name" -ForegroundColor Green
}

Push-Location $repositoryRoot
try {
    foreach ($commandName in @("uv", "node", "npm", "docker", "git")) {
        if (-not (Get-Command $commandName -ErrorAction SilentlyContinue)) {
            throw "Required command '$commandName' was not found on PATH. Install it and retry."
        }
    }

    if (-not (Test-Path -LiteralPath ".env" -PathType Leaf)) {
        throw "Local .env is missing. Copy .env.example to .env and configure it before verification."
    }
    if (-not (Test-Path -LiteralPath (Join-Path $frontendDirectory "node_modules") -PathType Container)) {
        throw "Frontend dependencies are missing. Run 'npm ci' from the frontend directory first."
    }

    Invoke-Check "Sync the locked Python workspace" { uv sync --locked --all-packages }
    Invoke-Check "Validate uv.lock" { uv lock --check }
    Invoke-Check "Validate synchronized release version metadata" {
        uv run python scripts/check_release_version.py
    }
    Invoke-Check "Check Python formatting" { uv run ruff format --check . }
    Invoke-Check "Lint Python" { uv run ruff check . }
    Invoke-Check "Type-check backend and ML engine" { uv run mypy }
    Invoke-Check "Run Python unit tests" { uv run pytest -q }

    Push-Location $frontendDirectory
    try {
        Invoke-Check "Check frontend formatting" { npm run format:check }
        Invoke-Check "Check workflow and project documentation formatting" {
            npm exec -- prettier --check ../.github/workflows/ci.yml ../.github/workflows/release.yml ../.github/release.yml ../README.md ../PROGRESS.md ../docs/architecture.md ../docs/development_roadmap.md ../docs/security.md ../docs/operations.md ../docs/phase-3-dataset-plan.md ../docs/phase-4-experiment-plan.md ../docs/phase-5-training-plan.md ../docs/phase-6-model-registry-plan.md ../docs/phase-8-release-plan.md ../docs/phase-8-ml-framework-plan.md ../docs/phase-8-beta-readiness-plan.md
        }
        Invoke-Check "Lint frontend" { npm run lint }
        Invoke-Check "Type-check frontend" { npm run typecheck }
        Invoke-Check "Check generated OpenAPI types" { npm run api:types:check }
        Invoke-Check "Run frontend unit tests" { npm test }
        Invoke-Check "Build production frontend" { npm run build }
        if (-not $SkipE2E) {
            Invoke-Check "Run Playwright browser smoke test" { npm run test:e2e }
        }
    }
    finally {
        Pop-Location
    }

    Invoke-Check "Validate Docker Compose configuration (no containers started)" {
        docker compose config --quiet
    }
    Invoke-Check "Parse operator PowerShell scripts" {
        $operatorScripts = @(
            "compose-operations.ps1",
            "backup.ps1",
            "restore.ps1",
            "upgrade.ps1"
        )
        foreach ($scriptName in $operatorScripts) {
            $scriptPath = Join-Path $PSScriptRoot $scriptName
            $tokens = $null
            $parseErrors = $null
            [System.Management.Automation.Language.Parser]::ParseFile(
                $scriptPath, [ref]$tokens, [ref]$parseErrors
            ) | Out-Null
            if ($parseErrors.Count -gt 0) {
                throw "PowerShell syntax errors in ${scriptName}: $($parseErrors -join '; ')"
            }
        }
    }
    Invoke-Check "Check whitespace errors in tracked changes" { git diff --check }

    Write-Host "`nAll requested verification checks passed." -ForegroundColor Green
    if ($SkipE2E) {
        Write-Host "Playwright was skipped. Run 'npm run test:e2e' from frontend when ready."
    }
}
finally {
    Pop-Location
}
