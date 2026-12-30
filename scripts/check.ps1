param(
    [int]$TimeoutSeconds = 90
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

function Get-DotEnvValue {
    param([string]$Name, [string]$DefaultValue)
    $file = Join-Path $projectRoot ".env"
    if (-not (Test-Path -LiteralPath $file)) {
        return $DefaultValue
    }
    foreach ($line in Get-Content -LiteralPath $file) {
        if ($line -match "^\s*$([regex]::Escape($Name))\s*=\s*(.*?)\s*$") {
            return $Matches[1].Trim('"').Trim("'")
        }
    }
    return $DefaultValue
}

$webPort = Get-DotEnvValue "WEB_PORT" "3000"

$checks = @(
    @{
        Name = "web"
        Url = "http://127.0.0.1:$webPort/healthz"
        ExpectedService = "web"
    },
    @{
        Name = "agent-service"
        Url = "http://127.0.0.1:$webPort/api/agent/health"
        ExpectedService = "agent-service"
    },
    @{
        Name = "mall-service"
        Url = "http://127.0.0.1:$webPort/api/mall/health"
        ExpectedService = "mall-service"
    }
)

function Test-Endpoint {
    param([hashtable]$Check)
    try {
        $response = Invoke-WebRequest -Uri $Check.Url -UseBasicParsing -TimeoutSec 5
        $body = $response.Content | ConvertFrom-Json
        if ($response.StatusCode -eq 200 -and $body.status -eq "ok" -and $body.service -eq $Check.ExpectedService) {
            return $body
        }
        return $null
    }
    catch {
        return $null
    }
}

Write-Host "Waiting up to $TimeoutSeconds seconds for the Docker deployment..."
$deadline = (Get-Date).AddSeconds($TimeoutSeconds)
$results = @{}

foreach ($check in $checks) {
    $body = $null
    while ((Get-Date) -lt $deadline -and $null -eq $body) {
        $body = Test-Endpoint $check
        if ($null -eq $body) {
            Start-Sleep -Milliseconds 800
        }
    }
    if ($null -eq $body) {
        throw "Health check failed: $($check.Name) at $($check.Url). Run 'make logs' for details."
    }
    $results[$check.Name] = $body
    Write-Host ("  [OK] {0,-14} {1}" -f $check.Name, $check.Url)
}

$demoUrl = "http://127.0.0.1:$webPort/"
$demoPage = Invoke-WebRequest -Uri $demoUrl -UseBasicParsing -TimeoutSec 5
if ($demoPage.StatusCode -ne 200 -or $demoPage.Content -notmatch 'id="root"') {
    throw "Demo page failed: $demoUrl"
}
Write-Host ("  [OK] {0,-14} {1}" -f "demo-page", $demoUrl)

$statusUrl = "http://127.0.0.1:$webPort/status"
$statusPage = Invoke-WebRequest -Uri $statusUrl -UseBasicParsing -TimeoutSec 5
if ($statusPage.StatusCode -ne 200 -or $statusPage.Content -notmatch 'id="root"') {
    throw "Status page failed: $statusUrl"
}
Write-Host ("  [OK] {0,-14} {1}" -f "status-page", $statusUrl)

$productsUrl = "http://127.0.0.1:$webPort/api/mall/v1/products"
$productsResponse = Invoke-WebRequest -Uri $productsUrl -UseBasicParsing -TimeoutSec 5
$products = $productsResponse.Content | ConvertFrom-Json
$productCount = @($products).Count
if ($productCount -ne 3) {
    throw "Expected 3 seeded products from MySQL, got $productCount."
}
Write-Host ("  [OK] {0,-14} MySQL seed returned {1} products" -f "mysql-seed", $productCount)

Write-Host ""
Write-Host "Self-check passed: web, agent-service, mall-service and MySQL are ready."
Write-Host "Open: $statusUrl"

