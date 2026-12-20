<#
.SYNOPSIS
    Start the local SEETECH WordPress + MySQL stack.
#>
$ErrorActionPreference = "Stop"

$DockerBinPaths = @("D:\Docker\Program\resources\bin", "C:\Program Files\Docker\Docker\resources\bin")
foreach ($p in $DockerBinPaths) {
    if ((Test-Path $p) -and ($env:PATH -notlike "*$p*")) {
        $env:PATH = "$p;$env:PATH"
    }
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker is required. Install Docker Desktop and rerun this script."
}

if (-not (Test-Path ".env.local")) {
    $raw = Get-Content ".env.example" -Raw
    $raw = $raw.Replace("replace_with_strong_database_password_32chars", "seetech_dev_db_password")
    $raw = $raw.Replace("replace_with_strong_root_database_password_32chars", "seetech_dev_root_password")
    $raw = $raw.Replace("replace_with_strong_admin_password_min_14_chars", "SeetechLocalAdmin2026!")
    Set-Content -Path ".env.local" -Value $raw -Encoding UTF8
}

docker compose --env-file .env.local up -d --build
if ($LASTEXITCODE -ne 0) {
    throw "docker compose up failed (exit $LASTEXITCODE)"
}

Write-Host "`nSEETECH WordPress is starting at http://localhost:8080" -ForegroundColor Green
Write-Host "WordPress admin: http://localhost:8080/wp-admin" -ForegroundColor Green
