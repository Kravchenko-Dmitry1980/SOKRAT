param(
    [switch]$EnsureDevAdmin
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$apiRoot = Join-Path $projectRoot 'services\api'
$webRoot = Join-Path $projectRoot 'apps\web'
$venvPath = Join-Path $projectRoot '.venv'
$composeFile = Join-Path $projectRoot 'infra\compose.yaml'
$envFile = Join-Path $projectRoot '.env'
$runRoot = Join-Path $projectRoot '.private\run'
$logRoot = Join-Path $projectRoot '.private\logs'
$pythonPath = Join-Path $venvPath 'Scripts\python.exe'
$nodePath = (Get-Command node -ErrorAction Stop).Source
$nextCli = Join-Path $projectRoot 'node_modules\next\dist\bin\next'
$runId = '{0}-{1}' -f (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssZ'), ([guid]::NewGuid().ToString('N').Substring(0, 8))
$started = [System.Collections.Generic.List[object]]::new()

function Assert-PortFree([int]$Port) {
    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
    if ($listeners.Count -gt 0) {
        throw "Local port $Port is already in use; no existing process was inspected or stopped."
    }
}

function Wait-Http([string]$Uri, [int]$ProcessId) {
    for ($attempt = 0; $attempt -lt 40; $attempt++) {
        if (-not (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue)) {
            throw "A SOKRAT process exited before its HTTP endpoint became ready."
        }
        try {
            $response = Invoke-WebRequest -Uri $Uri -Method Get -TimeoutSec 2
            if ($response.StatusCode -eq 200) {
                return
            }
        }
        catch {
            Start-Sleep -Milliseconds 500
        }
    }
    throw 'A SOKRAT HTTP endpoint did not become ready within 20 seconds.'
}

function Write-Receipt($Entry) {
    $receipt = [ordered]@{
        runId = $runId
        service = $Entry.Service
        pid = $Entry.Process.Id
        expectedCommand = $Entry.ExpectedCommand
        executable = $Entry.Executable
        workingDirectory = $Entry.WorkingDirectory
        startedAtUtc = (Get-Date).ToUniversalTime().ToString('o')
        stoppedAtUtc = $null
    }
    $json = $receipt | ConvertTo-Json -Depth 4
    [System.IO.File]::WriteAllText(
        $Entry.ReceiptPath,
        $json,
        [System.Text.UTF8Encoding]::new($false)
    )
}

function Stop-OwnedProcess($Entry) {
    $processInfo = Get-CimInstance Win32_Process -Filter "ProcessId = $($Entry.Process.Id)" -ErrorAction SilentlyContinue
    if (-not $processInfo) {
        return
    }
    $command = [string]$processInfo.CommandLine
    if (
        $command.IndexOf($projectRoot, [StringComparison]::OrdinalIgnoreCase) -lt 0 -or
        $command.IndexOf($Entry.ExpectedCommand, [StringComparison]::OrdinalIgnoreCase) -lt 0
    ) {
        return
    }
    Stop-Process -Id $Entry.Process.Id -Force -ErrorAction SilentlyContinue
}

if (-not (Test-Path -LiteralPath $pythonPath) -or -not (Test-Path -LiteralPath $nextCli)) {
    throw 'Project Python or Next.js dependencies are missing; run scripts/Bootstrap.ps1 -Mode Synthetic.'
}
if (-not (Test-Path -LiteralPath $envFile)) {
    throw 'Project .env is missing; run scripts/Bootstrap.ps1 -Mode Synthetic.'
}

$containerId = (docker compose --project-name sokrat-local --file $composeFile --env-file $envFile ps --all --quiet db).Trim()
if ($LASTEXITCODE -ne 0 -or -not $containerId) {
    throw 'Project-local PostgreSQL is not initialized; run scripts/Bootstrap.ps1 -Mode Synthetic.'
}
$projectLabel = (docker inspect --format '{{index .Config.Labels "com.docker.compose.project"}}' $containerId).Trim()
$serviceLabel = (docker inspect --format '{{index .Config.Labels "com.docker.compose.service"}}' $containerId).Trim()
$imageId = (docker inspect --format '{{.Image}}' $containerId).Trim()
$expectedImageId = (docker image inspect 'postgres@sha256:23af655ba1ddf74eaa002e3deaf5fce022ab8791672336a7c1fb0ef2d57efb7f' --format '{{.Id}}').Trim()
$mounts = docker inspect --format '{{json .Mounts}}' $containerId | ConvertFrom-Json
$volumeNames = @($mounts | Where-Object { $_.Type -eq 'volume' } | ForEach-Object { $_.Name })
if (
    $LASTEXITCODE -ne 0 -or
    $projectLabel -ne 'sokrat-local' -or
    $serviceLabel -ne 'db' -or
    $imageId -ne $expectedImageId -or
    $volumeNames.Count -ne 1 -or
    $volumeNames[0] -ne 'sokrat-local_pgdata'
) {
    throw 'The selected Docker container does not match the SOKRAT database contract; it was left untouched.'
}
$containerStatus = (docker inspect --format '{{.State.Status}}' $containerId).Trim()
if ($containerStatus -ne 'running') {
    Assert-PortFree 55432
    docker compose --project-name sokrat-local --file $composeFile --env-file $envFile start db
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not start the existing SOKRAT database container.'
    }
}
$databaseHealthy = $false
for ($attempt = 0; $attempt -lt 60; $attempt++) {
    $databaseHealth = (docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}missing{{end}}' $containerId).Trim()
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not read the project-local database health state.'
    }
    if ($databaseHealth -eq 'healthy') {
        $databaseHealthy = $true
        break
    }
    if ($databaseHealth -eq 'unhealthy') {
        throw 'Project-local PostgreSQL reported unhealthy.'
    }
    Start-Sleep -Seconds 1
}
if (-not $databaseHealthy) {
    throw 'Project-local PostgreSQL did not become healthy within 60 seconds.'
}

Assert-PortFree 8100
Assert-PortFree 3100
if ($EnsureDevAdmin) {
    Push-Location $apiRoot
    try {
        & $pythonPath -m sokrat.cli create-admin --if-missing --login admin --display-name 'Администратор разработки'
        if ($LASTEXITCODE -ne 0) {
            throw 'Не удалось подготовить локальную учётную запись. Запустите команду в интерактивном PowerShell и проверьте ввод пароля.'
        }
    }
    finally {
        Pop-Location
    }
}
New-Item -ItemType Directory -Path $runRoot -Force | Out-Null
New-Item -ItemType Directory -Path $logRoot -Force | Out-Null

try {
    $apiReceipt = Join-Path $runRoot "$runId-api.json"
    $apiStdout = Join-Path $logRoot "$runId-api.stdout.log"
    $apiStderr = Join-Path $logRoot "$runId-api.stderr.log"
    $apiProcess = Start-Process `
        -FilePath $pythonPath `
        -ArgumentList @('-m', 'uvicorn', 'sokrat.main:app', '--host', '127.0.0.1', '--port', '8100') `
        -WorkingDirectory $apiRoot `
        -PassThru `
        -WindowStyle Hidden `
        -RedirectStandardOutput $apiStdout `
        -RedirectStandardError $apiStderr
    $apiEntry = [pscustomobject]@{
        Service = 'api'
        Process = $apiProcess
        ExpectedCommand = 'sokrat.main:app'
        Executable = $pythonPath
        WorkingDirectory = $apiRoot
        ReceiptPath = $apiReceipt
    }
    $started.Add($apiEntry)
    Write-Receipt $apiEntry

    $webReceipt = Join-Path $runRoot "$runId-web.json"
    $webStdout = Join-Path $logRoot "$runId-web.stdout.log"
    $webStderr = Join-Path $logRoot "$runId-web.stderr.log"
    $webProcess = Start-Process `
        -FilePath $nodePath `
        -ArgumentList @($nextCli, 'dev', '--hostname', '127.0.0.1', '--port', '3100') `
        -WorkingDirectory $webRoot `
        -PassThru `
        -WindowStyle Hidden `
        -RedirectStandardOutput $webStdout `
        -RedirectStandardError $webStderr `
        -Environment @{ NEXT_TELEMETRY_DISABLED = '1' }
    $webEntry = [pscustomobject]@{
        Service = 'web'
        Process = $webProcess
        ExpectedCommand = 'next\dist\bin\next'
        Executable = $nodePath
        WorkingDirectory = $webRoot
        ReceiptPath = $webReceipt
    }
    $started.Add($webEntry)
    Write-Receipt $webEntry

    Wait-Http 'http://127.0.0.1:8100/api/v1/health' $apiProcess.Id
    Wait-Http 'http://127.0.0.1:3100/' $webProcess.Id
    Write-Output 'SOKRAT local services are ready at http://127.0.0.1:3100 and http://127.0.0.1:8100.'
    Write-Output "Run receipt: $runId"
}
catch {
    foreach ($entry in $started) {
        Stop-OwnedProcess $entry
        if (Test-Path -LiteralPath $entry.ReceiptPath) {
            $receipt = Get-Content -LiteralPath $entry.ReceiptPath -Raw | ConvertFrom-Json
            $receipt.stoppedAtUtc = (Get-Date).ToUniversalTime().ToString('o')
            $receipt | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $entry.ReceiptPath -Encoding utf8NoBOM
        }
    }
    throw
}
