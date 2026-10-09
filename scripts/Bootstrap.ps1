param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('Synthetic')]
    [string]$Mode
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$composeFile = Join-Path $projectRoot 'infra\compose.yaml'
$envFile = Join-Path $projectRoot '.env'
$venvPath = Join-Path $projectRoot '.venv'
$pythonPath = $null
$startedDatabase = $false

function New-LocalToken {
    $bytes = [byte[]]::new(32)
    [System.Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
    return [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
}

function Assert-CommandSucceeded([string]$Message) {
    if ($LASTEXITCODE -ne 0) {
        throw $Message
    }
}

function Assert-ProjectDatabase([string]$ContainerId, [string]$ExpectedImageId) {
    $projectLabel = (docker inspect --format '{{index .Config.Labels "com.docker.compose.project"}}' $ContainerId).Trim()
    $serviceLabel = (docker inspect --format '{{index .Config.Labels "com.docker.compose.service"}}' $ContainerId).Trim()
    $imageId = (docker inspect --format '{{.Image}}' $ContainerId).Trim()
    $mounts = docker inspect --format '{{json .Mounts}}' $ContainerId | ConvertFrom-Json
    $volumeNames = @($mounts | Where-Object { $_.Type -eq 'volume' } | ForEach-Object { $_.Name })
    if (
        $projectLabel -ne 'sokrat-local' -or
        $serviceLabel -ne 'db' -or
        $imageId -ne $ExpectedImageId -or
        $volumeNames.Count -ne 1 -or
        $volumeNames[0] -ne 'sokrat-local_pgdata'
    ) {
        throw 'Existing Docker resources do not match the pinned SOKRAT database; they were left untouched.'
    }
}

Push-Location $projectRoot
try {
    if ($Mode -ne 'Synthetic') {
        throw 'Only the synthetic local setup is allowed by this bootstrap.'
    }

    $nodeVersion = (node --version).Trim()
    Assert-CommandSucceeded 'Node.js is unavailable.'
    if ($nodeVersion -ne 'v24.19.0') {
        throw "Expected Node.js v24.19.0 from .nvmrc; found $nodeVersion. No global upgrade was attempted."
    }

    $npmVersion = (npm --version).Trim()
    Assert-CommandSucceeded 'npm is unavailable.'
    if ($npmVersion -ne '11.17.0') {
        throw "Expected npm 11.17.0 with Node.js v24.19.0; found $npmVersion."
    }

    Push-Location $env:TEMP
    try {
        $pythonPath = (uv python find 3.12.13 --no-project --managed-python --no-python-downloads).Trim()
        Assert-CommandSucceeded 'Cached Python 3.12.13 is unavailable; bootstrap will not download Python.'
    }
    finally {
        Pop-Location
    }
    if (-not (Test-Path -LiteralPath $pythonPath)) {
        throw 'uv returned a missing Python interpreter path.'
    }
    $pythonVersion = (& $pythonPath --version).Trim()
    if ($pythonVersion -ne 'Python 3.12.13') {
        throw "Expected Python 3.12.13; found $pythonVersion."
    }

    $env:UV_PROJECT_ENVIRONMENT = $venvPath
    uv sync --project (Join-Path $projectRoot 'services\api') --python $pythonPath --locked --no-python-downloads
    Assert-CommandSucceeded 'Python dependency sync failed.'

    if (Test-Path -LiteralPath (Join-Path $projectRoot 'node_modules\.package-lock.json')) {
        npm ls --depth=0
        Assert-CommandSucceeded 'Existing local Node modules do not match declared direct dependencies; preserve them and repair deliberately.'
    }
    else {
        npm ci --ignore-scripts
        Assert-CommandSucceeded 'Pinned Node dependency installation failed.'
    }

    & (Join-Path $PSScriptRoot 'Export-OpenApi.ps1') -Check
    if ($LASTEXITCODE -ne 0) {
        throw 'OpenAPI contract validation failed.'
    }

    if (-not (Test-Path -LiteralPath '.env')) {
        $sample = Get-Content -LiteralPath '.env.example' -Raw
        $dbPassword = New-LocalToken
        $sessionSecret = New-LocalToken
        $tokenPepper = New-LocalToken
        $databaseUrl = "postgresql+psycopg://sokrat:$dbPassword@127.0.0.1:55432/sokrat"
        $content = $sample.Replace('SOKRAT_DB_PASSWORD=', "SOKRAT_DB_PASSWORD=$dbPassword")
        $content = $content.Replace('SOKRAT_DATABASE_URL=', "SOKRAT_DATABASE_URL=$databaseUrl")
        $content = $content.Replace('SOKRAT_SESSION_SECRET=', "SOKRAT_SESSION_SECRET=$sessionSecret")
        $content = $content.Replace('SOKRAT_TOKEN_PEPPER=', "SOKRAT_TOKEN_PEPPER=$tokenPepper")
        $envPath = Join-Path $projectRoot '.env'
        $bytes = [System.Text.UTF8Encoding]::new($false).GetBytes($content)
        $stream = [System.IO.File]::Open(
            $envPath,
            [System.IO.FileMode]::CreateNew,
            [System.IO.FileAccess]::Write,
            [System.IO.FileShare]::None
        )
        try {
            $stream.Write($bytes, 0, $bytes.Length)
        }
        finally {
            $stream.Dispose()
        }
        $dbPassword = $null
        $sessionSecret = $null
        $tokenPepper = $null
        $databaseUrl = $null
        $content = $null
        $sample = $null
        Write-Output 'Created ignored project-local .env with random local secrets; values were not displayed.'
    }
    else {
        Write-Output 'Preserving the existing .env without reading or replacing it.'
    }

    $postgresImage = 'postgres@sha256:23af655ba1ddf74eaa002e3deaf5fce022ab8791672336a7c1fb0ef2d57efb7f'
    $expectedImageId = (docker image inspect $postgresImage --format '{{.Id}}').Trim()
    Assert-CommandSucceeded 'The exact pinned PostgreSQL image is not local; bootstrap will not pull it.'

    docker compose --project-name sokrat-local --file $composeFile --env-file $envFile config --quiet
    Assert-CommandSucceeded 'Docker Compose configuration is invalid.'
    $projectContainers = @(docker ps -a --filter 'label=com.docker.compose.project=sokrat-local' --format '{{.ID}}')
    Assert-CommandSucceeded 'Could not inspect local Docker project containers.'
    if ($projectContainers.Count -gt 1) {
        throw 'Multiple sokrat-local containers exist; no container was changed.'
    }
    if ($projectContainers.Count -eq 1) {
        $containerId = $projectContainers[0]
        Assert-ProjectDatabase $containerId $expectedImageId
        $containerStatus = (docker inspect --format '{{.State.Status}}' $containerId).Trim()
        Assert-CommandSucceeded 'Could not inspect the existing SOKRAT database state.'
        if ($containerStatus -ne 'running') {
            $existingPort = @(Get-NetTCPConnection -State Listen -LocalPort 55432 -ErrorAction SilentlyContinue)
            if ($existingPort.Count -gt 0) {
                throw 'Local port 55432 is occupied; stopped SOKRAT database was left untouched.'
            }
            docker compose --project-name sokrat-local --file $composeFile --env-file $envFile start db
            Assert-CommandSucceeded 'Could not start the existing SOKRAT database container.'
            $startedDatabase = $true
        }
        Write-Output 'Reusing the existing verified project-local database and preserving its volume.'
    }
    else {
        $projectVolumes = @(docker volume ls --filter 'name=sokrat-local_' --format '{{.Name}}')
        Assert-CommandSucceeded 'Could not inspect local Docker project volumes.'
        if ($projectVolumes.Count -gt 0) {
            throw 'A sokrat-local Docker volume exists without its matching container; preserving it and stopping before reuse.'
        }
        $existingPort = @(Get-NetTCPConnection -State Listen -LocalPort 55432 -ErrorAction SilentlyContinue)
        if ($existingPort.Count -gt 0) {
            throw 'Local port 55432 is already in use; no process was stopped or changed.'
        }
        docker compose --project-name sokrat-local --file $composeFile --env-file $envFile up --detach db
        Assert-CommandSucceeded 'Project-local PostgreSQL failed to start.'
        $startedDatabase = $true
        $containerId = (docker compose --project-name sokrat-local --file $composeFile --env-file $envFile ps --quiet db).Trim()
        Assert-CommandSucceeded 'Could not locate the project-local database container.'
        Assert-ProjectDatabase $containerId $expectedImageId
    }
    $healthy = $false
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        $health = (docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}missing{{end}}' $containerId).Trim()
        Assert-CommandSucceeded 'Could not read the project-local database health state.'
        if ($health -eq 'healthy') {
            $healthy = $true
            break
        }
        if ($health -eq 'unhealthy') {
            throw 'Project-local PostgreSQL reported unhealthy.'
        }
        Start-Sleep -Seconds 1
    }
    if (-not $healthy) {
        throw 'Project-local PostgreSQL did not become healthy within 60 seconds.'
    }

    Push-Location (Join-Path $projectRoot 'services\api')
    try {
        & (Join-Path $venvPath 'Scripts\python.exe') -m alembic upgrade head
        if ($LASTEXITCODE -ne 0) {
            throw 'Alembic upgrade failed.'
        }
        & (Join-Path $venvPath 'Scripts\python.exe') -m pytest tests -q
        if ($LASTEXITCODE -ne 0) {
            throw 'API test suite failed.'
        }
    }
    finally {
        Pop-Location
    }

    Write-Output 'Bootstrap passed: synthetic environment, pinned dependencies, OpenAPI, local PostgreSQL, migration, and API tests.'
}
catch {
    if ($startedDatabase) {
        docker compose --project-name sokrat-local --file $composeFile --env-file $envFile stop db *> $null
    }
    throw
}
finally {
    Pop-Location
}
