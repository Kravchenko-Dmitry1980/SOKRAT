param(
    [ValidateSet('Technical', 'Approved')]
    [string]$Mode = 'Technical',
    [string]$BaseUrl,
    [string]$ApprovalRecord
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$privatePath = Join-Path $projectRoot '.private'

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'Project-local Python environment is missing. Run the approved Bootstrap.ps1 first.'
}

if ($Mode -eq 'Technical') {
    if ($PSBoundParameters.ContainsKey('ApprovalRecord')) {
        throw 'Technical QR samples cannot receive a print approval record.'
    }
    if ($PSBoundParameters.ContainsKey('BaseUrl') -and $BaseUrl -ne 'http://127.0.0.1:3100') {
        throw 'Technical QR mode is restricted to the local loopback origin.'
    }
    $BaseUrl = 'http://127.0.0.1:3100'
}
else {
    if (-not $PSBoundParameters.ContainsKey('BaseUrl') -or
        -not $PSBoundParameters.ContainsKey('ApprovalRecord')) {
        throw 'Approved mode requires an explicitly supplied HTTPS origin and .private approval record.'
    }
    $ApprovalRecord = (Resolve-Path -LiteralPath $ApprovalRecord).Path
    $privateRoot = (Resolve-Path -LiteralPath (Join-Path $projectRoot '.private')).Path
    if (-not $ApprovalRecord.StartsWith(($privateRoot + [IO.Path]::DirectorySeparatorChar), [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Approval record must be stored under .private/.'
    }
}

if (-not (Test-Path -LiteralPath $privatePath -PathType Container)) {
    [void](New-Item -ItemType Directory -Path $privatePath)
}
$privateItem = Get-Item -LiteralPath $privatePath -Force
if (($privateItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
    throw '.private must be a real directory inside the project workspace.'
}
$privateRoot = (Resolve-Path -LiteralPath $privatePath).Path
$qrRoot = Join-Path $privateRoot 'qr'
if (-not (Test-Path -LiteralPath $qrRoot -PathType Container)) {
    [void](New-Item -ItemType Directory -Path $qrRoot)
}
$qrItem = Get-Item -LiteralPath $qrRoot -Force
if (($qrItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
    throw '.private/qr must not redirect artifact writes outside the project workspace.'
}
$runName = 'run-' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ') + '-' + [Guid]::NewGuid().ToString('N')
$outputDir = Join-Path $qrRoot $runName
$arguments = @(
    '-m', 'sokrat.qr', 'generate',
    '--base-url', $BaseUrl,
    '--stable-path', '/books/ai-dentistry',
    '--output-dir', $outputDir
)
if ($Mode -eq 'Approved') {
    $arguments += @('--approval-record', $ApprovalRecord)
}

Push-Location $projectRoot
try {
    & $python @arguments
    if ($LASTEXITCODE -ne 0) {
        throw 'QR generation or independent decode verification failed.'
    }
}
finally {
    Pop-Location
}

Write-Output "Manifest: $((Join-Path $outputDir 'manifest.json'))"
