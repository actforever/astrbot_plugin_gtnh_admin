[CmdletBinding()]
param(
    [switch]$AllowUncommitted
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$distDir = Join-Path $projectRoot "dist"

$changes = @(& git -C $projectRoot status --porcelain --untracked-files=all)
if ($LASTEXITCODE -ne 0) {
    throw "Unable to read Git status."
}
if ($changes.Count -gt 0 -and -not $AllowUncommitted) {
    throw "The worktree has uncommitted changes. Commit them or pass -AllowUncommitted to build HEAD."
}
if ($changes.Count -gt 0) {
    Write-Warning "The worktree is dirty; the package will be built from committed HEAD."
}

$metadataText = (& git -C $projectRoot show "HEAD:metadata.yaml") -join "`n"
if ($LASTEXITCODE -ne 0) {
    throw "Unable to read metadata.yaml from HEAD."
}

$nameMatch = [regex]::Match($metadataText, "(?m)^name:\s*([A-Za-z0-9_]+)\s*$")
$versionMatch = [regex]::Match(
    $metadataText,
    "(?m)^version:\s*[""']?([^""'\s]+)[""']?\s*$"
)
if (-not $nameMatch.Success -or -not $versionMatch.Success) {
    throw "metadata.yaml is missing a usable name or version."
}

$pluginName = $nameMatch.Groups[1].Value
$version = $versionMatch.Groups[1].Value
$outputPath = Join-Path $distDir "$pluginName-$version.zip"
$tempPath = "${outputPath}.tmp"

New-Item -ItemType Directory -Path $distDir -Force | Out-Null
Remove-Item -LiteralPath $tempPath -Force -ErrorAction SilentlyContinue

& git -C $projectRoot archive `
    --format=zip `
    "--prefix=$pluginName/" `
    "--output=$tempPath" `
    HEAD -- . `
    ":(exclude)tests/**" `
    ":(exclude)scripts/**" `
    ":(exclude).gitignore" `
    ":(exclude).gitattributes"
if ($LASTEXITCODE -ne 0) {
    throw "git archive failed."
}

Move-Item -LiteralPath $tempPath -Destination $outputPath -Force

Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [System.IO.Compression.ZipFile]::OpenRead($outputPath)
try {
    $entries = @($archive.Entries | ForEach-Object { $_.FullName })
} finally {
    $archive.Dispose()
}

$prefix = "$pluginName/"
$requiredEntries = @(
    "metadata.yaml",
    "main.py",
    "_conf_schema.json",
    "requirements.txt"
)
foreach ($entry in $requiredEntries) {
    if ($entries -notcontains "$prefix$entry") {
        throw "The package is missing required file: $entry"
    }
}

$forbidden = $entries | Where-Object {
    $_ -match "(^|/)(\.git|\.idea|__pycache__|tests|scripts)(/|$)"
}
if ($forbidden) {
    throw "The package contains development files: $($forbidden -join ', ')"
}

$file = Get-Item -LiteralPath $outputPath
if ($file.Length -ge 16MB) {
    throw "The package exceeds the AstrBot marketplace 16MB limit."
}

$hash = (Get-FileHash -LiteralPath $outputPath -Algorithm SHA256).Hash
Write-Output "Built: $outputPath"
Write-Output "Size: $($file.Length) bytes"
Write-Output "SHA256: $hash"
Write-Output "Entries: $($entries.Count)"
