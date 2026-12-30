$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

Write-Host "Building web..."
Push-Location web
try {
    $npm = "npm"
    if (Get-Command npm.cmd -ErrorAction SilentlyContinue) {
        $npm = "npm.cmd"
    }
    & $npm run build
    if ($LASTEXITCODE -ne 0) { throw "Web build failed." }
}
finally {
    Pop-Location
}

foreach ($service in @("agent-service", "mall-service")) {
    Write-Host "Testing $service..."
    $python = Join-Path $projectRoot "$service/.venv/Scripts/python.exe"
    if (-not (Test-Path -LiteralPath $python)) {
        throw "Missing $python. Run 'make install' first."
    }
    Push-Location $service
    try {
        & $python -m pytest
        if ($LASTEXITCODE -ne 0) { throw "$service tests failed." }
    }
    finally {
        Pop-Location
    }
}

Write-Host "All local checks passed."

