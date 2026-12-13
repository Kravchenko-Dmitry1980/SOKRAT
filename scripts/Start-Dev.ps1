param(
    [switch]$Setup
)

$ErrorActionPreference = 'Stop'
if (-not ($IsWindows -or $IsMacOS)) {
    throw 'Local development startup is supported on Windows and macOS only.'
}
if ($Setup) {
    & (Join-Path $PSScriptRoot 'Bootstrap.ps1') -Mode Synthetic
}
& (Join-Path $PSScriptRoot 'Start-Local.ps1') -EnsureDevAdmin
