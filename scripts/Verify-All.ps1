param(
    [ValidateSet('Synthetic')]
    [string]$Mode = 'Synthetic',
    [switch]$ReuseLocalWebServer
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
$webRoot = Join-Path $projectRoot 'apps/web'
$webTsconfigPath = Join-Path $webRoot 'tsconfig.json'
$webNextEnvPath = Join-Path $webRoot 'next-env.d.ts'
$nextPath = Join-Path $webRoot '.next'
$verificationBuildDirName = ".next-verify-$runId"
$verificationBuildPath = Join-Path $webRoot $verificationBuildDirName
$privateBuildPath = Join-Path $reportsRoot "next-build-$runId"
$preservedExistingBuild = Test-Path -LiteralPath $nextPath -PathType Container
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

function Save-VerificationBuildPrivately {
    if (-not (Test-Path -LiteralPath $verificationBuildPath -PathType Container)) {
        return $false
    }

    $buildItem = Get-Item -LiteralPath $verificationBuildPath -Force
    if (($buildItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw 'Generated verification build is redirected; private save stopped.'
    }
    $resolvedWebRoot = (Resolve-Path -LiteralPath $webRoot).Path
    $resolvedBuild = (Resolve-Path -LiteralPath $verificationBuildPath).Path
    $relativeBuild = [IO.Path]::GetRelativePath($resolvedWebRoot, $resolvedBuild)
    if ($relativeBuild -ne $verificationBuildDirName) {
        throw 'Generated verification build resolved outside its unique app-local directory.'
    }
    if (Test-Path -LiteralPath $privateBuildPath) {
        throw 'Unique private build-evidence path unexpectedly exists; existing files were left untouched.'
    }

    [void](Move-Item -LiteralPath $resolvedBuild -Destination $privateBuildPath)
    Write-Host "Generated build saved privately: $privateBuildPath"
    return $true
}

try {
    if (Test-Path -LiteralPath $verificationBuildPath) {
        throw 'Unique Next.js verification directory unexpectedly exists; existing files were left untouched.'
    }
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

    $previousNextDistDir = $env:SOKRAT_NEXT_DIST_DIR
    $tsconfigBeforeBuildBytes = [IO.File]::ReadAllBytes($webTsconfigPath)
    $tsconfigBeforeBuildText = [IO.File]::ReadAllText($webTsconfigPath)
    $nextEnvBeforeBuildBytes = [IO.File]::ReadAllBytes($webNextEnvPath)
    $nextEnvBeforeBuildText = [IO.File]::ReadAllText($webNextEnvPath)
    try {
        $env:SOKRAT_NEXT_DIST_DIR = $verificationBuildDirName
        Invoke-FailFastStep -Name 'next-build' -Executable 'npm' -Arguments @('run', 'build') | Out-Null
    }
    finally {
        if ($null -eq $previousNextDistDir) {
            Remove-Item Env:SOKRAT_NEXT_DIST_DIR -ErrorAction SilentlyContinue
        }
        else {
            $env:SOKRAT_NEXT_DIST_DIR = $previousNextDistDir
        }

        $tsconfigAfterBuildText = [IO.File]::ReadAllText($webTsconfigPath)
        if ($tsconfigAfterBuildText -ne $tsconfigBeforeBuildText) {
            try {
                $tsconfigBefore = ConvertFrom-Json -InputObject $tsconfigBeforeBuildText -AsHashtable
                $tsconfigAfter = ConvertFrom-Json -InputObject $tsconfigAfterBuildText -AsHashtable
                $expectedIncludes = @($tsconfigBefore['include']) + @(
                    "$verificationBuildDirName/types/**/*.ts",
                    "$verificationBuildDirName/dev/types/**/*.ts"
                )
                $actualIncludes = @($tsconfigAfter['include'])
                if (
                    $actualIncludes.Count -ne $expectedIncludes.Count -or
                    [string]::Join("`n", $actualIncludes) -cne [string]::Join("`n", $expectedIncludes)
                ) {
                    throw 'Next.js changed tsconfig include entries beyond the two generated paths for this run.'
                }

                [void]$tsconfigBefore.Remove('include')
                [void]$tsconfigAfter.Remove('include')
                $beforeWithoutIncludes = ConvertTo-Json -InputObject $tsconfigBefore -Depth 100 -Compress
                $afterWithoutIncludes = ConvertTo-Json -InputObject $tsconfigAfter -Depth 100 -Compress
                if ($beforeWithoutIncludes -cne $afterWithoutIncludes) {
                    throw 'Next.js changed tsconfig settings beyond generated include paths.'
                }

                [IO.File]::WriteAllBytes($webTsconfigPath, $tsconfigBeforeBuildBytes)
                Write-Host 'Restored apps/web/tsconfig.json after removing generated Next.js type paths.'
            }
            catch {
                throw "Next.js changed apps/web/tsconfig.json unexpectedly; the file was preserved for review. $($_.Exception.Message)"
            }
        }

        $nextEnvAfterBuildText = [IO.File]::ReadAllText($webNextEnvPath)
        if ($nextEnvAfterBuildText -cne $nextEnvBeforeBuildText) {
            $generatedTypePrefix = "./$verificationBuildDirName/types/"
            $generatedReferenceCount = [regex]::Matches(
                $nextEnvAfterBuildText,
                [regex]::Escape($generatedTypePrefix)
            ).Count
            $nextEnvBeforeEquivalent = $nextEnvAfterBuildText.Replace(
                $generatedTypePrefix,
                './.next/dev/types/'
            )
            if ($generatedReferenceCount -ne 2 -or $nextEnvBeforeEquivalent -cne $nextEnvBeforeBuildText) {
                throw 'Next.js changed apps/web/next-env.d.ts beyond the two generated type paths for this run.'
            }

            [IO.File]::WriteAllBytes($webNextEnvPath, $nextEnvBeforeBuildBytes)
            Write-Host 'Restored apps/web/next-env.d.ts after removing generated Next.js type paths.'
        }
    }
    $buildOutputSavedPrivately = Save-VerificationBuildPrivately
    if (-not $buildOutputSavedPrivately) {
        throw 'Next.js reported success without creating the isolated verification build.'
    }

    if ($ReuseLocalWebServer) {
        $listeners = @(
            Get-NetTCPConnection -State Listen -LocalPort 3100 -ErrorAction SilentlyContinue |
                Where-Object { $_.LocalAddress -eq '127.0.0.1' }
        )
        if ($listeners.Count -eq 0) {
            throw 'ReuseLocalWebServer was requested, but no loopback listener is active on port 3100.'
        }
        $healthResponse = Invoke-WebRequest -Uri 'http://127.0.0.1:3100/api/v1/health' -TimeoutSec 5 -UseBasicParsing
        $healthPayload = $healthResponse.Content | ConvertFrom-Json
        if (
            $healthResponse.StatusCode -ne 200 -or
            $healthPayload.status -ne 'ok' -or
            $healthResponse.Headers['X-Content-Type-Options'] -ne 'nosniff'
        ) {
            throw 'The loopback service did not pass the SOKRAT health and security-header preflight.'
        }
        Write-Host 'Verified SOKRAT loopback health before reusing the local web server.'

        $previousReuseServer = $env:SOKRAT_E2E_REUSE_SERVER
        try {
            $env:SOKRAT_E2E_REUSE_SERVER = 'true'
            Invoke-FailFastStep -Name 'playwright-e2e' -Executable 'npm' -Arguments @('run', 'e2e') | Out-Null
        }
        finally {
            if ($null -eq $previousReuseServer) {
                Remove-Item Env:SOKRAT_E2E_REUSE_SERVER -ErrorAction SilentlyContinue
            }
            else {
                $env:SOKRAT_E2E_REUSE_SERVER = $previousReuseServer
            }
        }
    }
    else {
        Invoke-FailFastStep -Name 'playwright-e2e' -Executable 'npm' -Arguments @('run', 'e2e') | Out-Null
    }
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
    if (-not $buildOutputSavedPrivately) {
        $buildOutputSavedPrivately = Save-VerificationBuildPrivately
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
