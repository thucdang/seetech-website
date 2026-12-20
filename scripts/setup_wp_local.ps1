<#
.SYNOPSIS
    Start local WordPress + MariaDB (Shared Hosting mirror) via Docker Compose on http://localhost:8088
    and auto-import all 64 products, 313 images, 7 articles, 11 static pages, and 110 301 redirects.
#>
$ErrorActionPreference = "Stop"

$DockerBinPaths = @("D:\Docker\Program\resources\bin", "C:\Program Files\Docker\Docker\resources\bin")
foreach ($p in $DockerBinPaths) {
    if ((Test-Path $p) -and ($env:PATH -notlike "*$p*")) {
        $env:PATH = "$p;$env:PATH"
    }
}

Write-Host "==> [1/4] Checking Docker Engine..." -ForegroundColor Cyan
docker version --format "Docker Server {{.Server.Version}}" | Out-Host
if ($LASTEXITCODE -ne 0) {
    throw "Docker Desktop is not running yet. Please open Docker Desktop from Start Menu and wait until Engine running."
}

$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root
try {
    Write-Host "==> [2/4] Starting MariaDB 10.11 + WordPress 6 PHP 8.2..." -ForegroundColor Cyan
    docker compose -f docker-compose.wp.yml up -d
    if ($LASTEXITCODE -ne 0) { throw "docker compose up failed" }

    Write-Host "==> [3/4] Waiting for WordPress web server & configuring WP..." -ForegroundColor Cyan
    for ($i = 0; $i -lt 30; $i++) {
        $ready = docker compose -f docker-compose.wp.yml exec -T wpcli sh -c "test -f /var/www/html/wp-includes/version.php && echo OK" 2>$null
        if ($ready -match "OK") { break }
        Start-Sleep -Seconds 2
    }

    docker compose -f docker-compose.wp.yml exec -T wpcli wp core install `
        --url="http://localhost:8088" `
        --title="SEETECH Broadcast & Pro AV" `
        --admin_user="seetechadmin" `
        --admin_password="SeetechWpLocal2026!" `
        --admin_email="admin@seetech.com.vn" `
        --skip-email

    docker compose -f docker-compose.wp.yml exec -T wpcli wp theme activate seetech
    docker compose -f docker-compose.wp.yml exec -T wpcli wp plugin activate seetech-core
    docker compose -f docker-compose.wp.yml exec -T wpcli wp rewrite structure "/%postname%/" --hard

    Write-Host "==> [4/4] Importing 64 products, 313 images, 7 articles, 11 pages & 110 redirects..." -ForegroundColor Cyan
    docker compose -f docker-compose.wp.yml exec -T wpcli wp seetech import
    docker compose -f docker-compose.wp.yml exec -T wpcli wp rewrite flush --hard

    Write-Host "`nWORDPRESS READY! Open http://localhost:8088 (Admin: http://localhost:8088/wp-admin | seetechadmin / SeetechWpLocal2026!)" -ForegroundColor Green
} finally {
    Pop-Location
}
