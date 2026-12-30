$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker is required. Install Docker Desktop first."
}
if (-not (Get-Command make -ErrorAction SilentlyContinue)) {
    throw "GNU Make is required. Install it with Chocolatey or MSYS2."
}
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    throw "Node.js 22 or newer is required for local web development."
}

$pythonCommand = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
    $pythonCommand = "py"
}
elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $pythonCommand = "python"
}
else {
    throw "Python 3.11 or newer is required for local service development."
}

Write-Host "Installing web dependencies..."
Push-Location web
try {
    $npm = "npm"
    if (Get-Command npm.cmd -ErrorAction SilentlyContinue) {
        $npm = "npm.cmd"
    }
    if (Test-Path -LiteralPath "package-lock.json") {
        & $npm ci
    }
    else {
        & $npm install
    }
    if ($LASTEXITCODE -ne 0) { throw "npm install failed." }
}
finally {
    Pop-Location
}

foreach ($service in @("agent-service", "mall-service")) {
    Write-Host "Creating $service/.venv..."
    $venvPython = Join-Path $projectRoot "$service/.venv/Scripts/python.exe"
    if (-not (Test-Path -LiteralPath $venvPython)) {
        if ($pythonCommand -eq "py") {
            & py -3 -m venv (Join-Path $service ".venv")
        }
        else {
            & python -m venv (Join-Path $service ".venv")
        }
        if ($LASTEXITCODE -ne 0) { throw "Could not create $service virtual environment." }
    }
    & $venvPython -m pip install --upgrade pip
    & $venvPython -m pip install -r (Join-Path $service "requirements-dev.txt")
    if ($LASTEXITCODE -ne 0) { throw "Python dependency installation failed for $service." }
}

Write-Host "Local dependencies installed."
Write-Host "Use 'make start', 'make check' and 'make stop' for the Docker deployment."

