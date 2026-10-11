param(
    [Parameter(Mandatory = $true)]
    [string]$Manifest
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$privatePath = Join-Path $projectRoot '.private'
$qrRootPath = Join-Path $privatePath 'qr'
foreach ($directory in @($privatePath, $qrRootPath)) {
    $directoryItem = Get-Item -LiteralPath $directory -Force
    if (($directoryItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw 'QR verification refuses a redirected .private directory.'
    }
}
$qrRoot = (Resolve-Path -LiteralPath $qrRootPath).Path
$manifestPath = (Resolve-Path -LiteralPath $Manifest).Path

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Project-local Python environment is missing. Run the approved Bootstrap.ps1 first.'
}
if (-not $manifestPath.StartsWith(($qrRoot + [IO.Path]::DirectorySeparatorChar), [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Manifest must be inside .private/qr/.'
}

Push-Location $projectRoot
try {
    & $python -m sokrat.qr verify --manifest $manifestPath
    if ($LASTEXITCODE -ne 0) {
        throw 'QR bundle verification failed.'
    }
}
finally {
    Pop-Location
}
