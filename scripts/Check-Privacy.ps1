param(
    [string[]]$Paths
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
Push-Location $projectRoot
try {
    if ($PSBoundParameters.ContainsKey('Paths')) {
        $candidatePaths = @($Paths)
    }
    else {
        $candidatePaths = @(git ls-files --cached --others --exclude-standard)
        if ($LASTEXITCODE -ne 0) {
            throw 'Could not inspect repository paths.'
        }
    }

    $blocked = $false
    foreach ($path in $candidatePaths) {
        $normalized = $path.Replace('\', '/').ToLowerInvariant()
        if (
            $normalized -match '(^|/)\.private(/|$)' -or
            $normalized -match '(^|/)\.env($|\.(?!example$))' -or
            $normalized -eq 'oblogka.png' -or
            $normalized -match '^prompts/' -or
            $normalized -match '\.(pdf|epub|mp4|webm|mov|mp3|wav|m4a|png|jpe?g|webp|sqlite3?|db|dump)$'
        ) {
            $blocked = $true
            break
        }
    }

    if ($blocked) {
        [Console]::Error.WriteLine('Privacy check blocked a private, source, or media path; details omitted.')
        exit 2
    }

    Write-Output "Privacy path check passed for $($candidatePaths.Count) paths."
}
finally {
    Pop-Location
}
