$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
. (Join-Path $PSScriptRoot 'Database-Test.Common.ps1')

$containerId = Get-VerifiedSokratDatabaseContainer
$reportsRoot = Get-SokratPrivateReportsRoot
$runId = [Guid]::NewGuid().ToString('N')
$databaseName = "sokrat_backuptest_$runId"
$remoteDump = "/tmp/sokrat-backup-$runId.dump"
$remoteFile = "/tmp/sokrat-backup-file-$runId.bin"
$backupPath = Join-Path $reportsRoot "backup-$runId.dump"
$sourceFilePath = Join-Path $reportsRoot "synthetic-file-source-$runId.bin"
$backupFilePath = Join-Path $reportsRoot "backup-file-$runId.bin"
$manifestPath = Join-Path $reportsRoot "backup-$runId.json"
$marker = 'synthetic-backup-fixture-v1'
$markerHash = Get-SokratStringSha256 $marker
$rowCanonical = "1|$marker|$markerHash"
$rowHash = Get-SokratStringSha256 $rowCanonical
$databaseCreated = $false
$remoteDumpCreated = $false
$sourceFileCreated = $false
$remoteFileCreated = $false

if (
    (Test-Path -LiteralPath $backupPath) -or
    (Test-Path -LiteralPath $sourceFilePath) -or
    (Test-Path -LiteralPath $backupFilePath) -or
    (Test-Path -LiteralPath $manifestPath)
) {
    throw 'Unique backup artifact path unexpectedly exists; existing files were left untouched.'
}

try {
    [void](Invoke-SokratDatabaseCommand $containerId @('createdb', '-U', 'sokrat', $databaseName))
    $databaseCreated = $true
    $createSql = 'CREATE TABLE synthetic_backup_probe (record_id integer PRIMARY KEY, marker text NOT NULL, marker_sha256 text NOT NULL, row_sha256 text NOT NULL);'
    $insertSql = "INSERT INTO synthetic_backup_probe VALUES (1, '$marker', '$markerHash', '$rowHash');"
    [void](Invoke-SokratDatabaseCommand $containerId @('psql', '-X', '-q', '-v', 'ON_ERROR_STOP=1', '-U', 'sokrat', '-d', $databaseName, '-c', $createSql))
    [void](Invoke-SokratDatabaseCommand $containerId @('psql', '-X', '-q', '-v', 'ON_ERROR_STOP=1', '-U', 'sokrat', '-d', $databaseName, '-c', $insertSql))
    [void](Invoke-SokratDatabaseCommand $containerId @('pg_dump', '-Fc', '--no-owner', '--no-acl', '-U', 'sokrat', '-d', $databaseName, '-f', $remoteDump))
    $remoteDumpCreated = $true

    & docker cp "${containerId}:$remoteDump" $backupPath *> $null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $backupPath -PathType Leaf)) {
        throw 'Synthetic database backup could not be copied to private storage.'
    }

    $syntheticFileBytes = [Text.Encoding]::UTF8.GetBytes(("synthetic-backup-file-fixture-v1`n" * 64))
    $sourceFileStream = [IO.File]::Open(
        $sourceFilePath,
        [IO.FileMode]::CreateNew,
        [IO.FileAccess]::Write,
        [IO.FileShare]::None
    )
    $sourceFileCreated = $true
    try {
        $sourceFileStream.Write($syntheticFileBytes, 0, $syntheticFileBytes.Length)
    }
    finally {
        $sourceFileStream.Dispose()
    }
    $sourceFileHash = (Get-FileHash -LiteralPath $sourceFilePath -Algorithm SHA256).Hash.ToLowerInvariant()
    & docker cp $sourceFilePath "${containerId}:$remoteFile" *> $null
    if ($LASTEXITCODE -ne 0) {
        throw 'Synthetic file could not be copied into the isolated backup path.'
    }
    $remoteFileCreated = $true
    & docker cp "${containerId}:$remoteFile" $backupFilePath *> $null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $backupFilePath -PathType Leaf)) {
        throw 'Synthetic file backup could not be copied to private storage.'
    }
    $backupFileHash = (Get-FileHash -LiteralPath $backupFilePath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($backupFileHash -ne $sourceFileHash) {
        throw 'Synthetic file changed during the local backup transfer.'
    }

    $fileHash = (Get-FileHash -LiteralPath $backupPath -Algorithm SHA256).Hash.ToLowerInvariant()
    $fileInfo = Get-Item -LiteralPath $backupPath
    $manifest = [ordered]@{
        schema_version = 1
        fixture = 'synthetic-only'
        backup_file = [IO.Path]::GetFileName($backupPath)
        backup_sha256 = $fileHash
        byte_count = $fileInfo.Length
        data_file = [IO.Path]::GetFileName($backupFilePath)
        data_file_sha256 = $backupFileHash
        data_file_byte_count = (Get-Item -LiteralPath $backupFilePath).Length
        marker_sha256 = $markerHash
        row_sha256 = $rowHash
        created_at_utc = [DateTime]::UtcNow.ToString('o')
    }
    $manifestJson = $manifest | ConvertTo-Json -Depth 4
    $manifestBytes = [Text.UTF8Encoding]::new($false).GetBytes($manifestJson + "`n")
    $manifestStream = [IO.File]::Open($manifestPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try {
        $manifestStream.Write($manifestBytes, 0, $manifestBytes.Length)
    }
    finally {
        $manifestStream.Dispose()
    }

    Write-Output "Backup: $backupPath"
    Write-Output "SHA256: $fileHash"
    Write-Output "Synthetic file backup SHA256: $backupFileHash"
    Write-Output 'Scope: synthetic-only isolated database; no primary data copied.'
}
finally {
    $cleanupFailed = $false
    if ($databaseCreated) {
        [void](& docker exec $containerId dropdb --if-exists -U sokrat $databaseName 2>$null)
        if ($LASTEXITCODE -ne 0) { $cleanupFailed = $true }
    }
    if ($remoteDumpCreated) {
        [void](& docker exec $containerId rm -- $remoteDump 2>$null)
        if ($LASTEXITCODE -ne 0) { $cleanupFailed = $true }
    }
    if ($remoteFileCreated) {
        [void](& docker exec $containerId rm -- $remoteFile 2>$null)
        if ($LASTEXITCODE -ne 0) { $cleanupFailed = $true }
    }
    if ($sourceFileCreated -and (Test-Path -LiteralPath $sourceFilePath -PathType Leaf)) {
        Remove-Item -LiteralPath $sourceFilePath -Force
    }
    if ($cleanupFailed) {
        [Console]::Error.WriteLine('Synthetic backup cleanup did not complete; inspect only the generated backup-test database/container file.')
        exit 2
    }
}
