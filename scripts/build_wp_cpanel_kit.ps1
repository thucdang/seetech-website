<#
.SYNOPSIS
    Package uploadable WordPress theme & plugin ZIPs for cPanel Shared Hosting (e.g. P.A. Vietnam Business 1).
#>
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$DistDir = Join-Path $Root "wordpress\dist"
New-Item -ItemType Directory -Force -Path $DistDir | Out-Null

$ThemeSrc = Join-Path $Root "wordpress\wp-content\themes\seetech"
$PluginSrc = Join-Path $Root "wordpress\wp-content\plugins\seetech-core"

$ThemeZip = Join-Path $DistDir "seetech-theme.zip"
$PluginZip = Join-Path $DistDir "seetech-core.zip"

if (Test-Path $ThemeZip) { Remove-Item $ThemeZip -Force }
if (Test-Path $PluginZip) { Remove-Item $PluginZip -Force }

Compress-Archive -Path $ThemeSrc -DestinationPath $ThemeZip -CompressionLevel Optimal
Compress-Archive -Path $PluginSrc -DestinationPath $PluginZip -CompressionLevel Optimal

Write-Host "Built uploadable WordPress packages:" -ForegroundColor Green
Get-Item $ThemeZip, $PluginZip | Format-Table Name,@{n='SizeMB';e={[math]::Round($_.Length/1MB,2)}}
