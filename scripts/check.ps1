param(
    [int]$TimeoutSeconds = 90
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

$configText = Get-Content -LiteralPath (Join-Path $projectRoot "config/config.yaml") -Raw
$portMatch = [regex]::Match(
    $configText,
    "(?m)^deployment:\r?\n(?:  .*\r?\n)*?  host_ports:\r?\n(?:    .*\r?\n)*?    web:\s*(\d+)"
)
if (-not $portMatch.Success) {
    throw "config/config.yaml 中缺少 deployment.host_ports.web"
}
$webPort = [int]$portMatch.Groups[1].Value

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
if ($productCount -ne 9) {
    throw "Expected 9 seeded products from MySQL, got $productCount."
}
Write-Host ("  [OK] {0,-14} MySQL seed returned {1} products" -f "mysql-seed", $productCount)

$cartUrl = "http://127.0.0.1:$webPort/api/mall/v1/cart?customer_id=1"
$cartResponse = Invoke-WebRequest -Uri $cartUrl -UseBasicParsing -TimeoutSec 5
$cart = $cartResponse.Content | ConvertFrom-Json
if ($cartResponse.StatusCode -ne 200 -or $cart.customer_id -ne 1) {
    throw "Shopping cart storage is not ready: $cartUrl"
}
Write-Host ("  [OK] {0,-14} Cart storage responded" -f "cart-storage")

$cachePing = docker exec my-mall-session-cache-1 redis-cli ping 2>$null
if ($LASTEXITCODE -ne 0 -or "$cachePing".Trim() -ne "PONG") {
    throw "Redis session cache did not answer PING."
}
Write-Host ("  [OK] {0,-14} {1}" -f "session-cache", "Redis PING returned PONG")

$archivePing = docker exec my-mall-session-archive-1 mongosh --quiet --eval "quit(db.hello().isWritablePrimary ? 0 : 1)" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "MongoDB session archive is not a writable replica-set primary."
}
Write-Host ("  [OK] {0,-14} {1}" -f "session-archive", "MongoDB writable primary")

Write-Host ""
Write-Host "Self-check passed: six services and storage dependencies are ready."
Write-Host "Open: $statusUrl"

