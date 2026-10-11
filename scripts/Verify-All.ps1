param(
    [ValidateSet('Synthetic')]
    [string]$Mode = 'Synthetic'
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
. (Join-Path $PSScriptRoot 'Database-Test.Common.ps1')
$reportsRoot = Get-SokratPrivateReportsRoot
$runId = [Guid]::NewGuid().ToString('N')
$reportPath = Join-Path $reportsRoot "verify-$runId.json"
$pythonPath = Join-Path $projectRoot '.venv/Scripts/python.exe'
$steps = [Collections.Generic.List[object]]::new()
$overallStatus = 'FAIL'
$nextPath = Join-Path $projectRoot 'apps/web/.next'
$preservedNextPath = Join-Path $projectRoot "apps/web/.next.codex-preserved-$runId"
$privateBuildPath = Join-Path $reportsRoot "next-build-$runId"
$preservedExistingBuild = $false
$buildOutputSavedPrivately = $false
$backupPath = $null

if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf)) {
    throw 'Project virtual-environment Python is unavailable; no global interpreter will be used.'
}
if (-not (Test-Path -LiteralPath $reportsRoot -PathType Container)) {
    [void](New-Item -ItemType Directory -Path $reportsRoot)
}
if (Test-Path -LiteralPath $reportPath) {
    throw 'Unique verification report path unexpectedly exists; existing files were left untouched.'
}

function Invoke-TrackedStep {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$Executable,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )

    $startedAt = [DateTime]::UtcNow
    $captured = @()
    $exitCode = 1
    try {
        Push-Location -LiteralPath $projectRoot
        try {
            $captured = @(& $Executable @Arguments 2>&1 | ForEach-Object { $_.ToString() })
            $exitCode = $LASTEXITCODE
            if ($null -eq $exitCode) { $exitCode = 0 }
        }
        finally {
            Pop-Location
        }
    }
    catch {
        $captured += $_.Exception.Message
        $exitCode = 1
    }

    $status = if ($exitCode -eq 0) { 'PASS' } else { 'FAIL' }
    $steps.Add([ordered]@{
        name = $Name
        command = "$Executable $($Arguments -join ' ')"
        status = $status
        exit_code = [int]$exitCode
        started_at_utc = $startedAt.ToString('o')
        finished_at_utc = [DateTime]::UtcNow.ToString('o')
    })

    if ($exitCode -eq 0) {
        foreach ($line in ($captured | Where-Object {
            $_ -match '(?i)(passed|test files|tests?\s+\d|no fixes applied|dependency audit passed|secret/privacy source|privacy path check|backup:|restore report:|pass restore checksum)'
        } | Select-Object -Last 6)) {
            if ($line -notmatch '^\s*SHA256:') { Write-Host $line }
        }
        Write-Host "[$Name] PASS"
    }
    else {
        foreach ($line in $captured) { Write-Host $line }
        Write-Host "[$Name] FAIL (exit $exitCode)"
    }

    return [PSCustomObject]@{
        Name = $Name
        ExitCode = [int]$exitCode
        Output = $captured
    }
}

function Invoke-FailFastStep {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$Executable,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )
    $result = Invoke-TrackedStep -Name $Name -Executable $Executable -Arguments $Arguments
    if ($result.ExitCode -ne 0) {
        throw "Verification stopped after failed step: $Name."
    }
    return $result
}

try {
    Invoke-FailFastStep -Name 'api-pytest' -Executable $pythonPath -Arguments @(
        '-m', 'pytest', 'services/api/tests', '-q', '--tb=short'
    ) | Out-Null
    Invoke-FailFastStep -Name 'python-ruff' -Executable $pythonPath -Arguments @(
        '-m', 'ruff', 'check', 'services/api'
    ) | Out-Null
    Invoke-FailFastStep -Name 'python-format' -Executable $pythonPath -Arguments @(
        '-m', 'ruff', 'format', '--check', 'services/api'
    ) | Out-Null
    Invoke-FailFastStep -Name 'biome-lint' -Executable 'npm' -Arguments @('run', 'lint') | Out-Null
    Invoke-FailFastStep -Name 'biome-format' -Executable 'npm' -Arguments @('run', 'format:check') | Out-Null
    Invoke-FailFastStep -Name 'web-typecheck' -Executable 'npm' -Arguments @('run', 'typecheck') | Out-Null
    Invoke-FailFastStep -Name 'web-vitest' -Executable 'npm' -Arguments @('test') | Out-Null

    if (Test-Path -LiteralPath $nextPath) {
        $nextItem = Get-Item -LiteralPath $nextPath -Force
        if (($nextItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
            throw 'Existing Next.js build directory is redirected; build stopped to preserve it.'
        }
        $resolvedNext = (Resolve-Path -LiteralPath $nextPath).Path
        $webRoot = (Resolve-Path -LiteralPath (Join-Path $projectRoot 'apps/web')).Path.TrimEnd('\') + '\'
        if (-not $resolvedNext.StartsWith($webRoot, [StringComparison]::OrdinalIgnoreCase)) {
            throw 'Existing Next.js build directory resolves outside the web workspace; build stopped.'
        }
        if (Test-Path -LiteralPath $preservedNextPath) {
            throw 'Unique Next.js preservation path unexpectedly exists; existing files were left untouched.'
        }
        Move-Item -LiteralPath $nextPath -Destination $preservedNextPath
        $preservedExistingBuild = $true
    }

    Invoke-FailFastStep -Name 'next-build' -Executable 'npm' -Arguments @('run', 'build') | Out-Null
    Invoke-FailFastStep -Name 'playwright-e2e' -Executable 'npm' -Arguments @('run', 'e2e') | Out-Null
    Invoke-FailFastStep -Name 'privacy-paths' -Executable 'pwsh' -Arguments @(
        '-NoProfile', '-File', (Join-Path $projectRoot 'scripts/Check-Privacy.ps1')
    ) | Out-Null
    Invoke-FailFastStep -Name 'secret-and-build-scan' -Executable 'pwsh' -Arguments @(
        '-NoProfile', '-File', (Join-Path $projectRoot 'scripts/Scan-Secrets.ps1')
    ) | Out-Null
    Invoke-FailFastStep -Name 'dependency-audit' -Executable 'pwsh' -Arguments @(
        '-NoProfile', '-File', (Join-Path $projectRoot 'scripts/Audit-Dependencies.ps1')
    ) | Out-Null

    $backup = Invoke-FailFastStep -Name 'synthetic-backup' -Executable 'pwsh' -Arguments @(
        '-NoProfile', '-File', (Join-Path $projectRoot 'scripts/Backup-Test.ps1')
    )
    $backupLine = $backup.Output | Where-Object { $_ -match '^Backup: ' } | Select-Object -Last 1
    if (-not $backupLine) { throw 'Synthetic backup path was not returned; restore was not attempted.' }
    $backupPath = $backupLine.Substring('Backup: '.Length).Trim()
    $resolvedBackup = (Resolve-Path -LiteralPath $backupPath).Path
    $reportsPrefix = (Resolve-Path -LiteralPath $reportsRoot).Path.TrimEnd('\') + '\'
    if (-not $resolvedBackup.StartsWith($reportsPrefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Synthetic backup resolved outside private reports; restore was not attempted.'
    }
    Invoke-FailFastStep -Name 'synthetic-restore' -Executable 'pwsh' -Arguments @(
        '-NoProfile', '-File', (Join-Path $projectRoot 'scripts/Restore-Test.ps1'), '-Backup', $resolvedBackup
    ) | Out-Null

    $overallStatus = 'PASS'
}
catch {
    Write-Host $_.Exception.Message
    if ($steps.Count -lt 14) {
        $completed = @($steps | ForEach-Object { $_.name })
        $planned = @(
            'api-pytest', 'python-ruff', 'python-format', 'biome-lint', 'biome-format',
            'web-typecheck', 'web-vitest', 'next-build', 'playwright-e2e', 'privacy-paths',
            'secret-and-build-scan', 'dependency-audit', 'synthetic-backup', 'synthetic-restore'
        )
        foreach ($name in $planned) {
            if ($name -notin $completed) {
                $steps.Add([ordered]@{
                    name = $name
                    command = $null
                    status = 'NOT_RUN'
                    exit_code = $null
                    started_at_utc = $null
                    finished_at_utc = $null
                })
            }
        }
    }
}
finally {
    if ($preservedExistingBuild) {
        if (Test-Path -LiteralPath $nextPath) {
            $newBuild = (Resolve-Path -LiteralPath $nextPath).Path
            $webRoot = (Resolve-Path -LiteralPath (Join-Path $projectRoot 'apps/web')).Path.TrimEnd('\') + '\'
            if (-not $newBuild.StartsWith($webRoot, [StringComparison]::OrdinalIgnoreCase)) {
                throw 'Generated Next.js output resolved outside the web workspace; preservation was stopped.'
            }
            if (Test-Path -LiteralPath $privateBuildPath) {
                throw 'Unique private build-evidence path unexpectedly exists; files were left untouched.'
            }
            Move-Item -LiteralPath $nextPath -Destination $privateBuildPath
            $buildOutputSavedPrivately = $true
        }
        Move-Item -LiteralPath $preservedNextPath -Destination $nextPath
    }

    $report = [ordered]@{
        schema_version = 1
        run_id = $runId
        mode = $Mode
        status = $overallStatus
        workspace = 'SOKRAT'
        synthetic_only = $true
        started_at_utc = ($steps | Where-Object { $_.started_at_utc } | Select-Object -First 1).started_at_utc
        finished_at_utc = [DateTime]::UtcNow.ToString('o')
        preserved_preexisting_next_build = $preservedExistingBuild
        generated_build_saved_privately = $buildOutputSavedPrivately
        generated_build_path = if ($buildOutputSavedPrivately) { $privateBuildPath } else { $null }
        steps = @($steps)
    }
    $json = $report | ConvertTo-Json -Depth 8
    $bytes = [Text.UTF8Encoding]::new($false).GetBytes($json + "`n")
    $stream = [IO.File]::Open($reportPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try {
        $stream.Write($bytes, 0, $bytes.Length)
    }
    finally {
        $stream.Dispose()
    }
    Write-Host "Report: $reportPath"
    Write-Host "Overall: $overallStatus"
}

if ($overallStatus -ne 'PASS') { exit 1 }
exit 0
