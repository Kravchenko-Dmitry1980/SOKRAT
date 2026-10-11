param(
    [Parameter(Mandatory = $true)]
    [string]$Backup
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
. (Join-Path $PSScriptRoot 'Database-Test.Common.ps1')

$reportsRoot = Get-SokratPrivateReportsRoot
$backupPath = (Resolve-Path -LiteralPath $Backup).Path
$reportsPrefix = $reportsRoot.TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
if (-not $backupPath.StartsWith($reportsPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Restore-Test accepts only an identified private synthetic backup artifact.'
}
$backupItem = Get-Item -LiteralPath $backupPath -Force
if (($backupItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
    throw 'Restore-Test refuses redirected backup files.'
}
if ($backupItem.Name -notmatch '^backup-([a-f0-9]{32})\.dump$') {
    throw 'Backup filename is not a generated synthetic backup; no database was created.'
}
$runId = $Matches[1]
$manifestPath = Join-Path $reportsRoot "backup-$runId.json"
if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
    throw 'Synthetic backup manifest is missing; restore stopped before database creation.'
}
$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
$backupHash = (Get-FileHash -LiteralPath $backupPath -Algorithm SHA256).Hash.ToLowerInvariant()
$backupFilePath = Join-Path $reportsRoot ([string]$manifest.data_file)
if (
    $manifest.data_file -notmatch "^backup-file-$runId\.bin$" -or
    -not (Test-Path -LiteralPath $backupFilePath -PathType Leaf)
) {
    throw 'Synthetic backup file is missing or has an unexpected name; restore stopped before database creation.'
}
$backupFileItem = Get-Item -LiteralPath $backupFilePath -Force
if (($backupFileItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
    throw 'Restore-Test refuses redirected backup files.'
}
$backupFileHash = (Get-FileHash -LiteralPath $backupFilePath -Algorithm SHA256).Hash.ToLowerInvariant()
if (
    $manifest.schema_version -ne 1 -or
    $manifest.fixture -ne 'synthetic-only' -or
    $manifest.backup_file -ne $backupItem.Name -or
    $manifest.backup_sha256 -ne $backupHash -or
    $manifest.byte_count -ne $backupItem.Length -or
    $manifest.data_file_sha256 -notmatch '^[0-9a-f]{64}$' -or
    $manifest.data_file_sha256 -ne $backupFileHash -or
    $manifest.data_file_byte_count -ne $backupFileItem.Length -or
    $manifest.marker_sha256 -notmatch '^[0-9a-f]{64}$' -or
    $manifest.row_sha256 -notmatch '^[0-9a-f]{64}$'
) {
    throw 'Synthetic backup checksum or manifest did not match; restore stopped before database creation.'
}

$containerId = Get-VerifiedSokratDatabaseContainer
$restoreDatabase = "sokrat_restoretest_$runId"
$remoteDump = "/tmp/sokrat-restore-$runId.dump"
$remoteFile = "/tmp/sokrat-restore-file-$runId.bin"
$restoredFilePath = Join-Path $reportsRoot "restored-file-$runId.bin"
$restoreReport = Join-Path $reportsRoot "restore-$runId.json"
$databaseCreated = $false
$remoteDumpCreated = $false
$remoteFileCreated = $false
$restoredFileCreated = $false
if (Test-Path -LiteralPath $restoreReport) {
    throw 'Unique restore report path unexpectedly exists; existing files were left untouched.'
}
if (Test-Path -LiteralPath $restoredFilePath) {
    throw 'Unique restored-file path unexpectedly exists; existing files were left untouched.'
}

try {
    & docker cp $backupPath "${containerId}:$remoteDump" *> $null
    if ($LASTEXITCODE -ne 0) {
        throw 'Synthetic backup could not be copied to the isolated restore path.'
    }
    $remoteDumpCreated = $true
    $remoteHashOutput = Invoke-SokratDatabaseCommand $containerId @('sha256sum', $remoteDump)
    $remoteHash = (($remoteHashOutput -join '').Split(' ', [StringSplitOptions]::RemoveEmptyEntries))[0].ToLowerInvariant()
    if ($remoteHash -ne $backupHash) {
        throw 'Backup file checksum changed during the local restore transfer.'
    }

    & docker cp $backupFilePath "${containerId}:$remoteFile" *> $null
    if ($LASTEXITCODE -ne 0) {
        throw 'Synthetic file backup could not be copied into the isolated restore path.'
    }
    $remoteFileCreated = $true
    $remoteDataHashOutput = Invoke-SokratDatabaseCommand $containerId @('sha256sum', $remoteFile)
    $remoteDataHash = (($remoteDataHashOutput -join '').Split(' ', [StringSplitOptions]::RemoveEmptyEntries))[0].ToLowerInvariant()
    if ($remoteDataHash -ne $backupFileHash) {
        throw 'Synthetic file checksum changed during the local restore transfer.'
    }
    & docker cp "${containerId}:$remoteFile" $restoredFilePath *> $null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $restoredFilePath -PathType Leaf)) {
        throw 'Synthetic file could not be restored to the isolated local path.'
    }
    $restoredFileCreated = $true
    $restoredFileHash = (Get-FileHash -LiteralPath $restoredFilePath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($restoredFileHash -ne $backupFileHash) {
        throw 'Restored synthetic file checksum did not match the backup.'
    }

    [void](Invoke-SokratDatabaseCommand $containerId @('createdb', '-U', 'sokrat', $restoreDatabase))
    $databaseCreated = $true
    [void](Invoke-SokratDatabaseCommand $containerId @('pg_restore', '--exit-on-error', '--no-owner', '--no-acl', '-U', 'sokrat', '-d', $restoreDatabase, $remoteDump))
    $query = 'SELECT record_id::text || ''|'' || marker || ''|'' || marker_sha256 || ''|'' || row_sha256 FROM synthetic_backup_probe ORDER BY record_id;'
    $rowOutput = Invoke-SokratDatabaseCommand $containerId @('psql', '-X', '-q', '-tA', '-v', 'ON_ERROR_STOP=1', '-U', 'sokrat', '-d', $restoreDatabase, '-c', $query)
    $row = ($rowOutput -join '').Trim()
    $parts = $row.Split('|')
    if (
        $parts.Count -ne 4 -or
        $parts[0] -ne '1' -or
        $parts[1] -ne 'synthetic-backup-fixture-v1' -or
        $parts[2] -ne $manifest.marker_sha256 -or
        $parts[3] -ne $manifest.row_sha256
    ) {
        throw 'Restored synthetic row checksum did not match the expected fixture.'
    }

    $report = [ordered]@{
        schema_version = 1
        status = 'PASS'
        fixture = 'synthetic-only'
        backup_sha256 = $backupHash
        transferred_sha256 = $remoteHash
        backup_file_sha256 = $backupFileHash
        transferred_file_sha256 = $remoteDataHash
        restored_file_sha256 = $restoredFileHash
        restored_row_sha256 = $parts[3]
        target_database = $restoreDatabase
        restored_at_utc = [DateTime]::UtcNow.ToString('o')
    }
    $json = $report | ConvertTo-Json -Depth 4
    $bytes = [Text.UTF8Encoding]::new($false).GetBytes($json + "`n")
    $stream = [IO.File]::Open($restoreReport, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try {
        $stream.Write($bytes, 0, $bytes.Length)
    }
    finally {
        $stream.Dispose()
    }
    Write-Output "Restore report: $restoreReport"
    Write-Output "PASS restore checksum: $backupHash"
}
finally {
    $cleanupFailed = $false
    if ($databaseCreated) {
        [void](& docker exec $containerId dropdb --if-exists -U sokrat $restoreDatabase 2>$null)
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
    if ($restoredFileCreated -and (Test-Path -LiteralPath $restoredFilePath -PathType Leaf)) {
        Remove-Item -LiteralPath $restoredFilePath -Force
    }
    if ($cleanupFailed) {
        [Console]::Error.WriteLine('Restore-test cleanup did not complete; only its generated synthetic target should be inspected.')
        exit 2
    }
}
