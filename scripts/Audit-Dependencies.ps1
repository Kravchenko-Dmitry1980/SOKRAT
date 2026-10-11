$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$pythonAudit = Join-Path $projectRoot '.venv\Scripts\pip-audit.exe'

if (-not (Test-Path -LiteralPath $pythonAudit -PathType Leaf)) {
    throw 'Project-local pip-audit is missing; dependency audit cannot be reported as passed.'
}

Push-Location $projectRoot
try {
    $npmOutput = (& npm audit --audit-level=high --json 2>$null | Out-String)
    $npmExit = $LASTEXITCODE
    if ($npmExit -ne 0) {
        [Console]::Error.WriteLine('npm audit failed, was unavailable, or found a high/critical advisory; details are suppressed.')
        exit 2
    }
    try {
        $npmReport = $npmOutput | ConvertFrom-Json -ErrorAction Stop
        $npmVulnerabilities = $npmReport.metadata.vulnerabilities
        if ($npmVulnerabilities.high -gt 0 -or $npmVulnerabilities.critical -gt 0) {
            [Console]::Error.WriteLine('npm audit found a high/critical advisory; details are suppressed.')
            exit 2
        }
    }
    catch {
        [Console]::Error.WriteLine('npm audit returned an unreadable report; dependency status is unknown.')
        exit 2
    }

    $pipOutput = (& $pythonAudit --format=json 2>$null | Out-String)
    $pipExit = $LASTEXITCODE
    if ($pipExit -ne 0) {
        [Console]::Error.WriteLine('pip-audit failed, was unavailable, or found an advisory; details are suppressed.')
        exit 2
    }
    try {
        $pipReport = $pipOutput | ConvertFrom-Json -ErrorAction Stop
        if ($pipReport -is [System.Array]) {
            $dependencies = @($pipReport)
        }
        elseif ($null -ne $pipReport.dependencies) {
            $dependencies = @($pipReport.dependencies)
        }
        else {
            throw 'Unrecognized pip-audit JSON schema.'
        }
        $advisoryCount = 0
        foreach ($dependency in $dependencies) {
            $advisories = @($dependency.vulns | Where-Object { $null -ne $_ })
            $advisoryCount += $advisories.Count
        }
        if ($advisoryCount -gt 0) {
            [Console]::Error.WriteLine("pip-audit found $advisoryCount advisory record(s); details are suppressed.")
            exit 2
        }
    }
    catch {
        [Console]::Error.WriteLine('pip-audit returned an unreadable report; dependency status is unknown.')
        exit 2
    }

    Write-Output 'Dependency audit passed: no high/critical npm advisory and no pip-audit findings. Local sokrat-api is not a PyPI package and is excluded by pip-audit.'
}
finally {
    Pop-Location
}
exit 0
