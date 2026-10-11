$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$rootPrefix = $projectRoot.TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
$pathRules = @(
    '(^|/)\.private(/|$)',
    '(^|/)\.env($|\.(?!example$))',
    '(^|/)oblogka\.png$',
    '(^|/)prompts/',
    '\.(pdf|epub|mp4|webm|mov|mp3|wav|m4a|p12|pfx|pem|key|sqlite3?|db|dump)$'
)
$pathRuleNames = @('private_path', 'environment_path', 'cover_path', 'prompt_path', 'media_or_key_path')
$secretRules = @(
    '-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----',
    '\bAKIA[0-9A-Z]{16}\b',
    '\b(?:gh[pousr]_[A-Za-z0-9_]{30,}|github_pat_[A-Za-z0-9_]{30,})\b',
    '\bsk-(?!test-)(?:proj-)?[A-Za-z0-9_-]{32,}\b',
    '\bsk_(?:live|prod)_[A-Za-z0-9]{24,}\b',
    '(?m)^[ \t]*(?:SOKRAT_)?(?:DATABASE_URL|DB_PASSWORD|TOKEN_PEPPER|SESSION_SECRET|POLZA_API_KEY)[ \t]*=[ \t]*[^#\s][^\r\n]*$',
    '(?i)(?:api[_-]?key|client[_-]?secret|access[_-]?token|refresh[_-]?token|password|private[_-]?key)\s*[:=]\s*["''](?<value>[A-Za-z0-9/+=_.-]{32,})["'']'
)
$secretRuleNames = @(
    'private_key_block', 'aws_key_shape', 'github_token_shape', 'openai_key_shape',
    'polza_key_shape', 'environment_assignment', 'credential_literal'
)

function Find-SecretRuleInLargeFile {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string[]]$Rules
    )

    $stream = [IO.File]::OpenRead($Path)
    $buffer = [byte[]]::new(1MB)
    $carry = [byte[]]::new(0)
    $overlapSize = 1MB
    try {
        while (($read = $stream.Read($buffer, 0, $buffer.Length)) -gt 0) {
            $combined = [byte[]]::new($carry.Length + $read)
            if ($carry.Length -gt 0) {
                [Buffer]::BlockCopy($carry, 0, $combined, 0, $carry.Length)
            }
            [Buffer]::BlockCopy($buffer, 0, $combined, $carry.Length, $read)
            # Secret patterns are ASCII; Latin-1 preserves those bytes while keeping the scan bounded.
            $segment = [Text.Encoding]::Latin1.GetString($combined)

            if ($segment -match '-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----') {
                return 0
            }
            for ($ruleIndex = 0; $ruleIndex -lt $Rules.Count; $ruleIndex++) {
                $matches = [regex]::Matches($segment, $Rules[$ruleIndex])
                if ($matches.Count -eq 0) {
                    continue
                }
                if ($ruleIndex -eq ($Rules.Count - 1)) {
                    $hasUnmarkedSecret = $false
                    foreach ($match in $matches) {
                        $value = $match.Groups['value'].Value
                        if ($value -notmatch '(?i)(synthetic|example|placeholder|test|dummy|changeme|redacted|none|local|fake)') {
                            $hasUnmarkedSecret = $true
                            break
                        }
                    }
                    if (-not $hasUnmarkedSecret) {
                        continue
                    }
                }
                return $ruleIndex
            }

            $carryLength = [Math]::Min($overlapSize, $combined.Length)
            $carry = [byte[]]::new($carryLength)
            if ($carryLength -gt 0) {
                [Buffer]::BlockCopy($combined, $combined.Length - $carryLength, $carry, 0, $carryLength)
            }
        }
    }
    finally {
        $stream.Dispose()
    }
    return -1
}

Push-Location $projectRoot
try {
    $relativePaths = @(git ls-files --cached --others --exclude-standard)
    if ($LASTEXITCODE -ne 0) {
        throw 'Git could not enumerate public candidate paths; secret scan failed closed.'
    }

    $buildRoot = Join-Path $projectRoot 'apps\web\.next'
    if (Test-Path -LiteralPath $buildRoot -PathType Container) {
        foreach ($outputName in @('static', 'server')) {
            $outputRoot = Join-Path $buildRoot $outputName
            if (Test-Path -LiteralPath $outputRoot -PathType Container) {
                $relativePaths += Get-ChildItem -LiteralPath $outputRoot -File -Recurse -Force | ForEach-Object {
                    [IO.Path]::GetRelativePath($projectRoot, $_.FullName)
                }
            }
        }
        $relativePaths += Get-ChildItem -LiteralPath $buildRoot -File -Force | ForEach-Object {
            [IO.Path]::GetRelativePath($projectRoot, $_.FullName)
        }
    }

    $suspected = 0
    $reasonCounts = [ordered]@{}
    foreach ($name in @($pathRuleNames) + @('reparse_path', 'oversize_file') + @($secretRuleNames)) {
        $reasonCounts[$name] = 0
    }
    foreach ($relativePath in ($relativePaths | Sort-Object -Unique)) {
        $normalized = $relativePath.Replace('\', '/')
        $matchedPathRule = -1
        for ($pathIndex = 0; $pathIndex -lt $pathRules.Count; $pathIndex++) {
            if ($normalized -match $pathRules[$pathIndex]) {
                $matchedPathRule = $pathIndex
                break
            }
        }
        if ($matchedPathRule -ge 0) {
            $reasonCounts[$pathRuleNames[$matchedPathRule]]++
            $suspected++
            continue
        }
        $fullPath = Join-Path $projectRoot $relativePath
        if (-not (Test-Path -LiteralPath $fullPath -PathType Leaf)) {
            continue
        }
        $item = Get-Item -LiteralPath $fullPath -Force
        if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
            $reasonCounts['reparse_path']++
            $suspected++
            continue
        }
        if ($item.Length -gt 20MB) {
            $ruleIndex = Find-SecretRuleInLargeFile -Path $item.FullName -Rules $secretRules
            if ($ruleIndex -ge 0) {
                $reasonCounts[$secretRuleNames[$ruleIndex]]++
                $suspected++
            }
            continue
        }

        $content = [IO.File]::ReadAllText($item.FullName)
        for ($ruleIndex = 0; $ruleIndex -lt $secretRules.Count; $ruleIndex++) {
            $matches = [regex]::Matches($content, $secretRules[$ruleIndex])
            if ($matches.Count -eq 0) {
                continue
            }
            if ($ruleIndex -eq ($secretRules.Count - 1)) {
                $hasUnmarkedSecret = $false
                foreach ($match in $matches) {
                    $value = $match.Groups['value'].Value
                    if ($value -notmatch '(?i)(synthetic|example|placeholder|test|dummy|changeme|redacted|none|local|fake)') {
                        $hasUnmarkedSecret = $true
                        break
                    }
                }
                if (-not $hasUnmarkedSecret) {
                    continue
                }
            }
            $reasonCounts[$secretRuleNames[$ruleIndex]]++
            $suspected++
            break
        }
    }

    if ($suspected -gt 0) {
        $reasonSummary = @(
            $reasonCounts.GetEnumerator() |
                Where-Object { $_.Value -gt 0 } |
                ForEach-Object { "$($_.Key)=$($_.Value)" }
        ) -join ', '
        [Console]::Error.WriteLine("Secret/privacy scan blocked $suspected candidate(s); classes: $reasonSummary; paths and values are suppressed.")
        exit 2
    }
    Write-Output "Secret/privacy source and built-output scan passed for $($relativePaths.Count) candidate paths; values were not printed."
}
finally {
    Pop-Location
}
exit 0
