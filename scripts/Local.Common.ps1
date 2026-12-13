function Join-SokratPath {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Base,
        [Parameter(Mandatory = $true)]
        [string[]]$Segments
    )

    $path = $Base
    foreach ($segment in $Segments) {
        $path = Join-Path -Path $path -ChildPath $segment
    }
    return $path
}

function Get-SokratPythonPath {
    param([Parameter(Mandatory = $true)][string]$ProjectRoot)

    if ($IsWindows) {
        return Join-SokratPath -Base $ProjectRoot -Segments @('.venv', 'Scripts', 'python.exe')
    }
    if ($IsMacOS) {
        return Join-SokratPath -Base $ProjectRoot -Segments @('.venv', 'bin', 'python')
    }
    throw 'Local development startup is supported on Windows and macOS only.'
}

function Assert-SokratPortFree {
    param([Parameter(Mandatory = $true)][int]$Port)

    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
    $started = $false
    try {
        $listener.Start()
        $started = $true
    }
    catch {
        throw "Local port $Port is unavailable; no existing process was inspected or stopped."
    }
    finally {
        if ($started) {
            $listener.Stop()
        }
    }
}

function Get-SokratProcessSnapshot {
    if ($IsWindows) {
        return @(
            Get-CimInstance -ClassName Win32_Process | ForEach-Object {
                [pscustomobject]@{
                    ProcessId = [int]$_.ProcessId
                    ParentProcessId = [int]$_.ParentProcessId
                    CommandLine = [string]$_.CommandLine
                    ExecutablePath = [string]$_.ExecutablePath
                }
            }
        )
    }
    if ($IsMacOS) {
        $lines = @(& /bin/ps -ww -Ao pid=,ppid=,command= 2>$null)
        if ($LASTEXITCODE -ne 0) {
            throw 'Could not inspect local process ownership with macOS ps.'
        }
        return @(
            foreach ($line in $lines) {
                if ([string]$line -match '^\s*(?<pid>\d+)\s+(?<parent>\d+)\s+(?<command>.*)$') {
                    [pscustomobject]@{
                        ProcessId = [int]$Matches.pid
                        ParentProcessId = [int]$Matches.parent
                        CommandLine = [string]$Matches.command
                        ExecutablePath = $null
                    }
                }
            }
        )
    }
    throw 'Local process inspection is supported on Windows and macOS only.'
}

function Get-SokratProcessTree {
    param(
        [Parameter(Mandatory = $true)]
        [int]$RootProcessId,
        [Parameter(Mandatory = $true)]
        [object[]]$Snapshot
    )

    $root = @($Snapshot | Where-Object { $_.ProcessId -eq $RootProcessId })
    if ($root.Count -eq 0) {
        return @()
    }

    $tree = [System.Collections.Generic.List[object]]::new()
    $seen = [System.Collections.Generic.HashSet[int]]::new()
    $frontier = [System.Collections.Generic.Queue[int]]::new()
    $frontier.Enqueue($RootProcessId)
    [void]$seen.Add($RootProcessId)

    while ($frontier.Count -gt 0) {
        $parentId = $frontier.Dequeue()
        $parent = @($Snapshot | Where-Object { $_.ProcessId -eq $parentId } | Select-Object -First 1)
        if ($parent.Count -gt 0) {
            $tree.Add($parent[0])
        }
        foreach ($child in @($Snapshot | Where-Object { $_.ParentProcessId -eq $parentId })) {
            if ($seen.Add([int]$child.ProcessId)) {
                $frontier.Enqueue([int]$child.ProcessId)
            }
        }
    }
    return @($tree)
}

function Get-SokratServiceProcessCandidates {
    param(
        [Parameter(Mandatory = $true)]
        [object[]]$Snapshot,
        [Parameter(Mandatory = $true)]
        [string]$ProjectRoot,
        [Parameter(Mandatory = $true)]
        [ValidateSet('api', 'web')]
        [string]$Service,
        [Parameter(Mandatory = $true)]
        [string]$ExpectedCommand
    )

    $comparison = if ($IsWindows) {
        [System.StringComparison]::OrdinalIgnoreCase
    }
    else {
        [System.StringComparison]::Ordinal
    }
    return @(
        $Snapshot | Where-Object {
            $command = [string]$_.CommandLine
            $belongsToProject = $command.IndexOf($ProjectRoot, $comparison) -ge 0
            $belongsToService = if ($Service -eq 'api') {
                $command.IndexOf($ExpectedCommand, $comparison) -ge 0
            }
            else {
                $command.IndexOf($ExpectedCommand, $comparison) -ge 0 -or
                $command.IndexOf('node_modules/next/', $comparison) -ge 0 -or
                $command.IndexOf('node_modules\next\', $comparison) -ge 0 -or
                $command.IndexOf('next-server', $comparison) -ge 0
            }
            $belongsToProject -and $belongsToService
        }
    )
}

function Test-SokratProcessIdentity {
    param(
        [Parameter(Mandatory = $true)]
        [pscustomobject]$Process,
        [Parameter(Mandatory = $true)]
        [string]$ProjectRoot,
        [Parameter(Mandatory = $true)]
        [string]$Executable,
        [Parameter(Mandatory = $true)]
        [string]$ExpectedCommand,
        [Parameter(Mandatory = $true)]
        [ValidateSet('api', 'web')]
        [string]$Service
    )

    $comparison = if ($IsWindows) {
        [System.StringComparison]::OrdinalIgnoreCase
    }
    else {
        [System.StringComparison]::Ordinal
    }
    if ($IsWindows -and $Process.ExecutablePath -cne $Executable) {
        return $false
    }
    if ($IsMacOS) {
        $candidates = @(Get-SokratServiceProcessCandidates -Snapshot @($Process) -ProjectRoot $ProjectRoot -Service $Service -ExpectedCommand $ExpectedCommand)
        return ($candidates.Count -eq 1)
    }
    return (
        $Process.CommandLine.IndexOf($ProjectRoot, $comparison) -ge 0 -and
        $Process.CommandLine.IndexOf($ExpectedCommand, $comparison) -ge 0
    )
}

function Stop-SokratProcessTree {
    param(
        [Parameter(Mandatory = $true)]
        [int]$RootProcessId,
        [Parameter(Mandatory = $true)]
        [string]$VerifiedRootCommand
    )

    $snapshot = @(Get-SokratProcessSnapshot)
    $root = @($snapshot | Where-Object { $_.ProcessId -eq $RootProcessId } | Select-Object -First 1)
    if ($root.Count -eq 0) {
        return
    }
    if ($root[0].CommandLine -cne $VerifiedRootCommand) {
        throw 'The recorded process ID now belongs to a different command; it was left running.'
    }

    $tree = @(Get-SokratProcessTree -RootProcessId $RootProcessId -Snapshot $snapshot)
    if ($IsWindows) {
        & (Join-SokratPath -Base $env:SystemRoot -Segments @('System32', 'taskkill.exe')) /PID $RootProcessId /T /F *> $null
        if ($LASTEXITCODE -ne 0) {
            $remaining = @(Get-SokratProcessSnapshot | Where-Object { $tree.ProcessId -contains $_.ProcessId })
            if ($remaining.Count -gt 0) {
                throw 'Could not stop the verified SOKRAT process tree.'
            }
        }
    }
    elseif ($IsMacOS) {
        [array]::Reverse($tree)
        foreach ($process in $tree) {
            $current = @(Get-SokratProcessSnapshot | Where-Object { $_.ProcessId -eq $process.ProcessId })
            if ($current.Count -eq 0) {
                continue
            }
            if ($current[0].CommandLine -cne $process.CommandLine) {
                throw 'A process ID changed during shutdown; the changed process was left running.'
            }
            & /bin/kill -TERM $process.ProcessId 2>$null
        }

        Start-Sleep -Milliseconds 1500
        foreach ($process in $tree) {
            $current = @(Get-SokratProcessSnapshot | Where-Object { $_.ProcessId -eq $process.ProcessId })
            if ($current.Count -eq 0) {
                continue
            }
            if ($current[0].CommandLine -cne $process.CommandLine) {
                throw 'A process ID changed during shutdown; the changed process was left running.'
            }
            & /bin/kill -KILL $process.ProcessId 2>$null
        }
    }

    Start-Sleep -Milliseconds 250
    $live = @(Get-SokratProcessSnapshot | Where-Object { $tree.ProcessId -contains $_.ProcessId })
    if ($live.Count -gt 0) {
        throw 'A process from the verified SOKRAT process tree is still running.'
    }
}

function Stop-SokratOrphanServiceProcesses {
    param(
        [Parameter(Mandatory = $true)]
        [string]$ProjectRoot,
        [Parameter(Mandatory = $true)]
        [ValidateSet('api', 'web')]
        [string]$Service,
        [Parameter(Mandatory = $true)]
        [string]$ExpectedCommand
    )

    if (-not $IsMacOS) {
        return $true
    }
    $snapshot = @(Get-SokratProcessSnapshot)
    $candidates = @(Get-SokratServiceProcessCandidates -Snapshot $snapshot -ProjectRoot $ProjectRoot -Service $Service -ExpectedCommand $ExpectedCommand)
    foreach ($candidate in $candidates) {
        try {
            Stop-SokratProcessTree -RootProcessId $candidate.ProcessId -VerifiedRootCommand $candidate.CommandLine
        }
        catch {
            return $false
        }
    }
    $remaining = @(Get-SokratServiceProcessCandidates -Snapshot (Get-SokratProcessSnapshot) -ProjectRoot $ProjectRoot -Service $Service -ExpectedCommand $ExpectedCommand)
    return ($remaining.Count -eq 0)
}
