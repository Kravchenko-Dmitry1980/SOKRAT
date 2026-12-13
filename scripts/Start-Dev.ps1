param(
    [switch]$Setup
)

$ErrorActionPreference = 'Stop'
if ($Setup) {
    & (Join-Path $PSScriptRoot 'Bootstrap.ps1') -Mode Synthetic
}
& (Join-Path $PSScriptRoot 'Start-Local.ps1') -EnsureDevAdmin
