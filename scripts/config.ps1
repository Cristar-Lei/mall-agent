$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$configDir = Join-Path $projectRoot "config"
$target = Join-Path $configDir "config.yaml"
$example = Join-Path $configDir "config.example.yaml"

if (-not (Test-Path -LiteralPath $target)) {
    if (-not (Test-Path -LiteralPath $example)) {
        throw "Missing config/config.example.yaml"
    }
    Copy-Item -LiteralPath $example -Destination $target
    Write-Host "Created config/config.yaml from config/config.example.yaml"
}
