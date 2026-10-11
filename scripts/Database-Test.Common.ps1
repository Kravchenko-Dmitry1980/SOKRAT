function Get-VerifiedSokratDatabaseContainer {
    $projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
    $composeFile = Join-Path $projectRoot 'infra\compose.yaml'
    $envFile = Join-Path $projectRoot '.env'
    if (-not (Test-Path -LiteralPath $envFile -PathType Leaf)) {
        throw 'Project-local database configuration is missing; database checks did not run.'
    }

    $containerId = (docker compose --project-name sokrat-local --file $composeFile --env-file $envFile ps --all --quiet db).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $containerId) {
        throw 'The expected SOKRAT database container is unavailable; no other database will be used.'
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
        throw 'Database container identity did not match SOKRAT; no database command was run.'
    }

    $containerStatus = (docker inspect --format '{{.State.Status}}' $containerId).Trim()
    if ($LASTEXITCODE -ne 0 -or $containerStatus -ne 'running') {
        throw 'The verified SOKRAT database container is not running; start the local project first.'
    }
    $healthStatus = (docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}missing{{end}}' $containerId).Trim()
    if ($LASTEXITCODE -ne 0 -or $healthStatus -ne 'healthy') {
        throw 'The verified SOKRAT database container is not healthy; database checks did not run.'
    }
    return $containerId
}

function Invoke-SokratDatabaseCommand {
    param(
        [Parameter(Mandatory = $true)][string]$ContainerId,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )
    $result = @(& docker exec $ContainerId @Arguments 2>$null)
    if ($LASTEXITCODE -ne 0) {
        throw 'A synthetic database test command failed; command output is suppressed.'
    }
    return $result
}

function Get-SokratPrivateReportsRoot {
    $projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
    $privatePath = Join-Path $projectRoot '.private'
    if (-not (Test-Path -LiteralPath $privatePath -PathType Container)) {
        [void](New-Item -ItemType Directory -Path $privatePath)
    }
    $privateItem = Get-Item -LiteralPath $privatePath -Force
    if (($privateItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw '.private must be a real local directory; no report or backup was written.'
    }
    $reportsPath = Join-Path $privatePath 'reports'
    if (-not (Test-Path -LiteralPath $reportsPath -PathType Container)) {
        [void](New-Item -ItemType Directory -Path $reportsPath)
    }
    $reportsItem = Get-Item -LiteralPath $reportsPath -Force
    if (($reportsItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw '.private/reports must not redirect files outside the workspace.'
    }
    $resolvedReportsPath = (Resolve-Path -LiteralPath $reportsPath).Path
    $projectPrefix = $projectRoot.TrimEnd('\') + '\'
    if (-not $resolvedReportsPath.StartsWith($projectPrefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw '.private/reports resolved outside the project workspace.'
    }
    return $resolvedReportsPath
}

function Get-SokratStringSha256 {
    param([Parameter(Mandatory = $true)][string]$Value)
    $bytes = [Text.Encoding]::UTF8.GetBytes($Value)
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try {
        return [Convert]::ToHexString($algorithm.ComputeHash($bytes)).ToLowerInvariant()
    }
    finally {
        $algorithm.Dispose()
    }
}
