$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
. (Join-Path $PSScriptRoot 'Local.Common.ps1')
$runRoot = Join-SokratPath -Base $projectRoot -Segments @('.private', 'run')
$composeFile = Join-SokratPath -Base $projectRoot -Segments @('infra', 'compose.yaml')
$envFile = Join-Path $projectRoot '.env'
$unverifiedProcess = $false

if (Test-Path -LiteralPath $runRoot) {
    $receipts = @(
        Get-ChildItem -LiteralPath $runRoot -File |
            Where-Object { $_.Name -match '^\d{8}T\d{6}Z-[a-f0-9]{8}-(api|web)\.json$' }
    )
    foreach ($receiptFile in $receipts) {
        $receipt = Get-Content -LiteralPath $receiptFile.FullName -Raw | ConvertFrom-Json
        if ($receipt.stoppedAtUtc) {
            continue
        }

        if ($receipt.service -eq 'api') {
            $expectedWorkingDirectory = Join-SokratPath -Base $projectRoot -Segments @('services', 'api')
            $expectedCommand = 'sokrat.main:app'
        }
        elseif ($receipt.service -eq 'web') {
            $expectedWorkingDirectory = Join-SokratPath -Base $projectRoot -Segments @('apps', 'web')
            $expectedCommand = if ($IsWindows) {
                'next\dist\bin\next'
            }
            else {
                Join-SokratPath -Base $projectRoot -Segments @('node_modules', 'next', 'dist', 'bin', 'next')
            }
        }
        else {
            $unverifiedProcess = $true
            Write-Output 'Unknown process receipt; process and database left untouched.'
            continue
        }

        $pathComparison = if ($IsWindows) {
            [System.StringComparison]::OrdinalIgnoreCase
        }
        else {
            [System.StringComparison]::Ordinal
        }
        $receiptPathMatches = [string]::Equals(
            [string]$receipt.workingDirectory,
            $expectedWorkingDirectory,
            $pathComparison
        )
        if (-not $receiptPathMatches -or $receipt.expectedCommand -ne $expectedCommand) {
            $unverifiedProcess = $true
            Write-Output 'Process receipt does not match the expected project entry point; process and database left untouched.'
            continue
        }

        $snapshot = @(Get-SokratProcessSnapshot)
        $processInfo = @($snapshot | Where-Object { $_.ProcessId -eq [int]$receipt.pid } | Select-Object -First 1)
        if ($processInfo.Count -eq 0) {
            $orphanProcessesStopped = Stop-SokratOrphanServiceProcesses -ProjectRoot $projectRoot -Service $receipt.service -ExpectedCommand $expectedCommand
            if (-not $orphanProcessesStopped) {
                $unverifiedProcess = $true
                Write-Output "Could not safely verify stopped SOKRAT $($receipt.service) child processes; the database was left running."
                continue
            }
        }
        else {
            if (-not (Test-SokratProcessIdentity -Process $processInfo[0] -ProjectRoot $projectRoot -Executable ([string]$receipt.executable) -ExpectedCommand $expectedCommand -Service $receipt.service)) {
                $unverifiedProcess = $true
                Write-Output "Receipt $($receipt.runId)/$($receipt.service) does not match its recorded project command; process left untouched."
                continue
            }
            try {
                Stop-SokratProcessTree -RootProcessId ([int]$receipt.pid) -VerifiedRootCommand $processInfo[0].CommandLine
            }
            catch {
                $unverifiedProcess = $true
                Write-Output "Could not safely stop the recorded SOKRAT $($receipt.service) process; the database was left running."
                continue
            }
        }

        $receipt.stoppedAtUtc = (Get-Date).ToUniversalTime().ToString('o')
        $receipt | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $receiptFile.FullName -Encoding utf8NoBOM
    }
}

if ($unverifiedProcess) {
    Write-Output 'At least one process could not be verified; the database was left running.'
}
elseif (Test-Path -LiteralPath $envFile) {
    $containerId = (docker compose --project-name sokrat-local --file $composeFile --env-file $envFile ps --all --quiet db).Trim()
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not inspect the project-local database container.'
    }
    if ($containerId) {
        $projectLabel = (docker inspect --format '{{index .Config.Labels "com.docker.compose.project"}}' $containerId).Trim()
        $serviceLabel = (docker inspect --format '{{index .Config.Labels "com.docker.compose.service"}}' $containerId).Trim()
        $imageId = (docker inspect --format '{{.Image}}' $containerId).Trim()
        $expectedImageId = (docker image inspect 'postgres@sha256:23af655ba1ddf74eaa002e3deaf5fce022ab8791672336a7c1fb0ef2d57efb7f' --format '{{.Id}}').Trim()
        $mounts = (docker inspect --format '{{json .Mounts}}' $containerId | ConvertFrom-Json)
        $volumeNames = @($mounts | Where-Object { $_.Type -eq 'volume' } | ForEach-Object { $_.Name })
        if (
            $LASTEXITCODE -ne 0 -or
            $projectLabel -ne 'sokrat-local' -or
            $serviceLabel -ne 'db' -or
            $imageId -ne $expectedImageId -or
            $volumeNames.Count -ne 1 -or
            $volumeNames[0] -ne 'sokrat-local_pgdata'
        ) {
            throw 'The selected Docker container is not the recorded SOKRAT database; it was left untouched.'
        }
        docker compose --project-name sokrat-local --file $composeFile --env-file $envFile stop db
        if ($LASTEXITCODE -ne 0) {
            throw 'Could not stop the SOKRAT database container.'
        }
    }
}

Write-Output 'Stopped only receipt-verified SOKRAT processes and database container; local data volume was preserved.'
