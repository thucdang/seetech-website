<#
.SYNOPSIS
    Install Docker Desktop onto D:\Docker (protecting C: disk space) with WSL2 backend.
    Right-click -> Run with PowerShell as Administrator, or execute in an elevated PowerShell.
#>
$ErrorActionPreference = "Stop"

$Installer = "D:\DockerSetup\Docker Desktop_4.101.0_Machine_X64_exe_en-US.exe"
if (-not (Test-Path $Installer)) {
    New-Item -ItemType Directory -Force -Path D:\DockerSetup | Out-Null
    winget download --id Docker.DockerDesktop -e -d D:\DockerSetup --accept-package-agreements --accept-source-agreements --skip-dependencies
}

New-Item -ItemType Directory -Force -Path D:\Docker\Program, D:\Docker\wsl | Out-Null

Write-Host "Installing Docker Desktop into D:\Docker\Program (WSL2 data on D:\Docker\wsl)..." -ForegroundColor Cyan
Start-Process -Wait -FilePath $Installer -ArgumentList @(
    "install",
    "--accept-license",
    "--backend=wsl-2",
    "--installation-dir=D:\Docker\Program",
    "--wsl-default-data-root=D:\Docker\wsl"
) -Verb RunAs

Write-Host "Docker Desktop installation finished. Please launch Docker Desktop from Start Menu, wait until Engine is ready, then run .\scripts\setup_local.ps1." -ForegroundColor Green
