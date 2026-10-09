$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$runRoot = Join-Path $projectRoot '.private\run'
$composeFile = Join-Path $projectRoot 'infra\compose.yaml'
$envFile = Join-Path $projectRoot '.env'

if (Test-Path -LiteralPath $runRoot) {
    $receipts = @(
        Get-ChildItem -LiteralPath $runRoot -File |
            Where-Object { $_.Name -match '^\d{8}T\d{6}Z-[a-f0-9]{8}-(api|web)\.json$' }
    )
    $unverifiedProcess = $false
    foreach ($receiptFile in $receipts) {
        $receipt = Get-Content -LiteralPath $receiptFile.FullName -Raw | ConvertFrom-Json
        if ($receipt.stoppedAtUtc) {
            continue
        }

        $expectedWorkingDirectory = if ($receipt.service -eq 'api') {
            Join-Path $projectRoot 'services\api'
        }
        elseif ($receipt.service -eq 'web') {
            Join-Path $projectRoot 'apps\web'
        }
        else {
            $unverifiedProcess = $true
            Write-Output 'Unknown process receipt; process and database left untouched.'
            continue
        }
        if (
            $receipt.workingDirectory -ne $expectedWorkingDirectory -or
            $receipt.expectedCommand -ne $(if ($receipt.service -eq 'api') { 'sokrat.main:app' } else { 'next\dist\bin\next' })
        ) {
            $unverifiedProcess = $true
            Write-Output 'Process receipt does not match the expected project entry point; process and database left untouched.'
            continue
        }

        $processInfo = Get-CimInstance Win32_Process -Filter "ProcessId = $($receipt.pid)" -ErrorAction SilentlyContinue
        if ($processInfo) {
            $command = [string]$processInfo.CommandLine
            $expectedPath = $receipt.expectedCommand
            if (
                $processInfo.ExecutablePath -ne $receipt.executable -or
                $command.IndexOf($projectRoot, [StringComparison]::OrdinalIgnoreCase) -lt 0 -or
                $command.IndexOf($expectedPath, [StringComparison]::OrdinalIgnoreCase) -lt 0
            ) {
                $unverifiedProcess = $true
                Write-Output "Receipt $($receipt.runId)/$($receipt.service) does not match its recorded project command; process left untouched."
                continue
            }

            $processTree = [System.Collections.Generic.HashSet[int]]::new()
            [void]$processTree.Add([int]$receipt.pid)
            $allProcesses = @(Get-CimInstance Win32_Process)
            $frontier = @([int]$receipt.pid)
            while ($frontier.Count -gt 0) {
                $children = @(
                    $allProcesses |
                        Where-Object { $frontier -contains [int]$_.ParentProcessId } |
                        ForEach-Object { [int]$_.ProcessId }
                )
                $frontier = @($children | Where-Object { $processTree.Add($_) })
            }

            & "$env:SystemRoot\System32\taskkill.exe" /PID $receipt.pid /T /F *> $null
            if ($LASTEXITCODE -ne 0) {
                $remaining = @(Get-CimInstance Win32_Process | Where-Object { $processTree.Contains([int]$_.ProcessId) })
                if ($remaining.Count -gt 0) {
                    throw "Could not stop the verified SOKRAT $($receipt.service) process tree."
                }
            }
            Start-Sleep -Milliseconds 250
            $remaining = @(Get-CimInstance Win32_Process | Where-Object { $processTree.Contains([int]$_.ProcessId) })
            if ($remaining.Count -gt 0) {
                throw "A process from the verified SOKRAT $($receipt.service) process tree is still running."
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
