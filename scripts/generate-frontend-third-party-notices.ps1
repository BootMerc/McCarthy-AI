[CmdletBinding()]
param(
    [string]$OutputPath = "frontend\public\licenses\THIRD_PARTY_NOTICES.txt"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$frontendDirectory = Join-Path $repositoryRoot "frontend"
if ([System.IO.Path]::IsPathRooted($OutputPath)) {
    $resolvedOutput = [System.IO.Path]::GetFullPath($OutputPath)
}
else {
    $resolvedOutput = [System.IO.Path]::GetFullPath((Join-Path $repositoryRoot $OutputPath))
}
$outputDirectory = Split-Path -Parent $resolvedOutput
$reportFile = Join-Path ([System.IO.Path]::GetTempPath()) ("mccarthy-third-party-licenses-{0}.json" -f [guid]::NewGuid().ToString("N"))

if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    throw "npm is required to generate frontend third-party notices."
}

Push-Location $frontendDirectory
try {
    $reportLines = & npm.cmd exec --silent --yes --package @lizenz/checker@1.0.0 -- license-checker --production --json 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw "The frontend dependency license inventory failed (exit $LASTEXITCODE)."
    }
}
finally {
    Pop-Location
}

$reportText = $reportLines -join [Environment]::NewLine
$jsonStart = $reportText.IndexOf("{")
if ($jsonStart -lt 0) {
    throw "The dependency license tool did not return a JSON report."
}

$reportText = $reportText.Substring($jsonStart)
[System.IO.File]::WriteAllText($reportFile, $reportText, [System.Text.UTF8Encoding]::new($false))
$report = Get-Content -LiteralPath $reportFile -Raw | ConvertFrom-Json
Remove-Item -LiteralPath $reportFile -Force

$builder = [System.Text.StringBuilder]::new()
[void]$builder.AppendLine("McCarthy AI frontend - third-party dependency notices")
[void]$builder.AppendLine("Generated from the locked frontend dependency tree. Each dependency remains under its own license.")
[void]$builder.AppendLine("McCarthy AI's original project code is separately licensed under Apache-2.0.")
[void]$builder.AppendLine()
[void]$builder.AppendLine("PACKAGE INVENTORY")
[void]$builder.AppendLine("=================")

$entries = @($report.PSObject.Properties | Sort-Object Name)
foreach ($entry in $entries) {
    $package = $entry.Value
    $repositoryProperty = $package.PSObject.Properties["repository"]
    $licenseProperty = $package.PSObject.Properties["licenses"]
    $repository = if ($repositoryProperty -and $repositoryProperty.Value) { " - $($repositoryProperty.Value)" } else { "" }
    $license = if ($licenseProperty) { $licenseProperty.Value } else { "License metadata not supplied" }
    [void]$builder.AppendLine("$($entry.Name) | License: $license$repository")
}

$licenseFiles = @{}
$noticeFiles = @{}
foreach ($entry in $entries) {
    foreach ($kind in @("licenseFile", "noticeFile")) {
        $pathProperty = $entry.Value.PSObject.Properties[$kind]
        if (-not $pathProperty) {
            continue
        }
        $path = $pathProperty.Value
        if (-not $path -or -not (Test-Path -LiteralPath $path -PathType Leaf)) {
            continue
        }

        $hash = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
        $target = if ($kind -eq "noticeFile") { $noticeFiles } else { $licenseFiles }
        if (-not $target.ContainsKey($hash)) {
            $target[$hash] = [pscustomobject]@{
                Path = $path
                Packages = [System.Collections.Generic.List[string]]::new()
            }
        }
        $target[$hash].Packages.Add($entry.Name)
    }
}

foreach ($section in @(
    @{ Title = "LICENSE TEXTS"; Entries = $licenseFiles },
    @{ Title = "PACKAGE NOTICE FILES"; Entries = $noticeFiles }
)) {
    [void]$builder.AppendLine()
    [void]$builder.AppendLine($section.Title)
    [void]$builder.AppendLine(("=" * $section.Title.Length))
    foreach ($hash in ($section.Entries.Keys | Sort-Object)) {
        $item = $section.Entries[$hash]
        [void]$builder.AppendLine()
        [void]$builder.AppendLine("Packages: $($item.Packages -join ', ')")
        [void]$builder.AppendLine("Source file: $([System.IO.Path]::GetFileName($item.Path))")
        [void]$builder.AppendLine("SHA-256: $hash")
        [void]$builder.AppendLine("-" * 72)
        $sourceText = Get-Content -LiteralPath $item.Path -Raw
        # Preserve the upstream legal wording while avoiding whitespace-only diff noise.
        $sourceText = $sourceText -replace "(?m)[ \t]+$", ""
        # Some README files use a seven-character Markdown heading underline. Prefix it so
        # Git does not mistake source documentation for an unresolved merge-conflict marker.
        $sourceText = [regex]::Replace($sourceText, '(?m)^(<{7,}|={7,}|>{7,})(.*)$', 'Source text: $1$2')
        [void]$builder.AppendLine($sourceText.TrimEnd())
    }
}

New-Item -ItemType Directory -Path $outputDirectory -Force | Out-Null
[System.IO.File]::WriteAllText($resolvedOutput, $builder.ToString(), [System.Text.UTF8Encoding]::new($false))
Write-Host "Wrote notices for $($entries.Count) frontend dependency instances to $resolvedOutput" -ForegroundColor Green
