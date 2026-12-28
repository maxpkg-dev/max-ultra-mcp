# Removes AI-client registrations and the owned autostart entry, and stops only Node processes launched from this package.
# Copyright (c) 2026 Lukianenko Vasyl
# Project website: https://3dground.net
# Developed by Lukianenko Vasyl

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$PackageRoot,
    # The 3ds Max userStartupScripts folder; the uninstall hook reads it from the running Max.
    [string]$StartupScriptsPath = '',
    [string]$UserProfilePath = $env:USERPROFILE,
    [string]$ConfigHomePath = $env:XDG_CONFIG_HOME
)

$ErrorActionPreference = 'Stop'
trap {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}

$resolvedPackageRoot = [IO.Path]::GetFullPath($PackageRoot)
$serverPath = [IO.Path]::GetFullPath((Join-Path $resolvedPackageRoot 'core\server.js'))
$manifestPath = Join-Path $resolvedPackageRoot 'manifest.ini'
if (-not $serverPath.StartsWith($resolvedPackageRoot, [StringComparison]::OrdinalIgnoreCase) -or
    -not (Test-Path -LiteralPath $serverPath -PathType Leaf) -or
    -not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) {
    throw 'The supplied folder is not an installed Max Ultra MCP package.'
}

# Deletes the "Autostart with 3ds Max" entry, which would otherwise run a missing file at every Max start.
# A file without the product's first line is not ours. An entry that starts another existing copy of the product,
# such as a source checkout, belongs to that copy and stays.
function Remove-OwnedAutostartEntry([string]$StartupFolder) {
    if ([string]::IsNullOrWhiteSpace($StartupFolder)) { return }
    $entryPath = Join-Path $StartupFolder '3DGROUND-Max-Ultra-MCP-Autostart.ms'
    if (-not (Test-Path -LiteralPath $entryPath -PathType Leaf)) { return }
    if ((Get-Item -LiteralPath $entryPath).Length -gt 65536) { return }
    $entryLines = @([IO.File]::ReadAllLines($entryPath))
    if ($entryLines.Count -eq 0 -or $entryLines[0].TrimEnd() -cne '-- Max Ultra MCP owned startup entry.') { return }
    if ($entryLines.Count -gt 1 -and $entryLines[1] -match '^fileIn @"(.+)" quiet: true\s*$') {
        $startedScript = $Matches[1]
        $insidePackage = $false
        try {
            $packagePrefix = $resolvedPackageRoot.TrimEnd('\') + '\'
            $insidePackage = [IO.Path]::GetFullPath($startedScript).StartsWith($packagePrefix, [StringComparison]::OrdinalIgnoreCase)
        } catch {}
        if (-not $insidePackage -and (Test-Path -LiteralPath $startedScript -PathType Leaf)) { return }
    }
    Remove-Item -LiteralPath $entryPath -Force
}

# Antigravity, T3 Code, OpenCode and Strata keep their servers in settings files and offer no command that removes one.
# The bundled helper cuts out only the entry that starts this installation and leaves the rest of each file as it was.
function Remove-OwnedSettingsEntries([string]$ProfileFolder, [string]$ConfigHome) {
    if ([string]::IsNullOrWhiteSpace($ProfileFolder) -or -not [IO.Path]::IsPathRooted($ProfileFolder)) { return }
    $helperPath = Join-Path $resolvedPackageRoot 'core\client-entry-removal.js'
    $nodePath = Join-Path $resolvedPackageRoot 'runtime\win-x64\node.exe'
    if (-not (Test-Path -LiteralPath $nodePath -PathType Leaf)) {
        $nodeCommand = Get-Command node -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        $nodePath = if ($nodeCommand) { $nodeCommand.Source } else { '' }
    }
    if ([string]::IsNullOrWhiteSpace($nodePath) -or -not (Test-Path -LiteralPath $helperPath -PathType Leaf)) { return }
    $helperArguments = @($helperPath, '--package-root', $resolvedPackageRoot, '--user-profile', [IO.Path]::GetFullPath($ProfileFolder))
    if (-not [string]::IsNullOrWhiteSpace($ConfigHome) -and [IO.Path]::IsPathRooted($ConfigHome)) {
        $helperArguments += @('--config-home', [IO.Path]::GetFullPath($ConfigHome))
    }
    foreach ($folder in @(@('--local-app-data', $env:LOCALAPPDATA), @('--strata-home', $env:STRATA_HOME))) {
        if (-not [string]::IsNullOrWhiteSpace($folder[1]) -and [IO.Path]::IsPathRooted($folder[1])) { $helperArguments += @($folder[0], [IO.Path]::GetFullPath($folder[1])) }
    }
    $startInfo = New-Object Diagnostics.ProcessStartInfo
    $startInfo.FileName = $nodePath
    # Windows paths cannot contain a quote; a trailing backslash would escape the closing one.
    $startInfo.Arguments = (@($helperArguments | ForEach-Object { '"' + $_.TrimEnd('\') + '"' }) -join ' ')
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $helperProcess = [Diagnostics.Process]::Start($startInfo)
    if ($null -eq $helperProcess) { return }
    try {
        if (-not $helperProcess.WaitForExit(10000)) { $helperProcess.Kill() }
    } finally {
        $helperProcess.Dispose()
    }
}

# Cleanup outside the package is best effort: a locked, damaged or missing file must never block the uninstall.
try { Remove-OwnedAutostartEntry $StartupScriptsPath } catch {}
try { Remove-OwnedSettingsEntries $UserProfilePath $ConfigHomePath } catch {}

function Resolve-ClientCommandPath([string]$ClientId, [string]$ExecutableName) {
    $clientCommand = Get-Command $ExecutableName -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($clientCommand -and $clientCommand.Source) { return $clientCommand.Source }
    $candidates = New-Object System.Collections.Generic.List[string]
    if ($ClientId -eq 'openai' -and -not [string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) {
        $codexBinRoot = Join-Path $env:LOCALAPPDATA 'OpenAI\Codex\bin'
        if (Test-Path -LiteralPath $codexBinRoot -PathType Container) {
            Get-ChildItem -LiteralPath $codexBinRoot -Directory -ErrorAction SilentlyContinue |
                Sort-Object LastWriteTime -Descending |
                ForEach-Object { $candidates.Add((Join-Path $_.FullName 'codex.exe')) }
        }
    }
    if ($ClientId -eq 'claudeCode') {
        if (-not [string]::IsNullOrWhiteSpace($env:USERPROFILE)) {
            $candidates.Add((Join-Path $env:USERPROFILE '.local\bin\claude.exe'))
        }
        if (-not [string]::IsNullOrWhiteSpace($env:APPDATA)) {
            $candidates.Add((Join-Path $env:APPDATA 'npm\claude.cmd'))
        }
    }
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
    }
    return $null
}

function Invoke-OptionalClientRemoval([string]$ClientId, [string]$ExecutableName, [string[]]$Arguments) {
    $clientPath = Resolve-ClientCommandPath $ClientId $ExecutableName
    if ([string]::IsNullOrWhiteSpace($clientPath)) { return }
    try { & $clientPath @Arguments 2>$null | Out-Null } catch {}
}

Invoke-OptionalClientRemoval 'openai' 'codex' @('mcp','remove','max-ultra-mcp')
Invoke-OptionalClientRemoval 'claudeCode' 'claude' @('mcp','remove','max-ultra-mcp','--scope','user')

$escapedServerPath = [Regex]::Escape($serverPath)

function Get-PackageOwnedNodeProcesses {
    return @(Get-CimInstance Win32_Process -Filter "Name = 'node.exe'" -ErrorAction SilentlyContinue |
        Where-Object {
            -not [string]::IsNullOrWhiteSpace([string]$_.CommandLine) -and
            [Regex]::IsMatch([string]$_.CommandLine, $escapedServerPath, [Text.RegularExpressions.RegexOptions]::IgnoreCase)
        })
}

function Stop-PackageOwnedNodeProcess($OwnedProcess) {
    $currentProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $($OwnedProcess.ProcessId)" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($null -eq $currentProcess -or
        -not [Regex]::IsMatch([string]$currentProcess.CommandLine, $escapedServerPath, [Text.RegularExpressions.RegexOptions]::IgnoreCase)) {
        return
    }

    try {
        Stop-Process -Id $currentProcess.ProcessId -Force -ErrorAction Stop
    } catch {
        $recheckedProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $($currentProcess.ProcessId)" -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($null -ne $recheckedProcess -and
            [Regex]::IsMatch([string]$recheckedProcess.CommandLine, $escapedServerPath, [Text.RegularExpressions.RegexOptions]::IgnoreCase)) {
            throw "Could not stop a package-owned Max Ultra MCP process. Close connected AI clients and try again."
        }
    }
}

$deadline = [DateTime]::UtcNow.AddSeconds(10)
$quietSince = $null
do {
    $ownedProcesses = @(Get-PackageOwnedNodeProcesses)
    if ($ownedProcesses.Count -eq 0) {
        if ($null -eq $quietSince) { $quietSince = [DateTime]::UtcNow }
        if (([DateTime]::UtcNow - $quietSince).TotalMilliseconds -ge 750) { exit 0 }
    } else {
        $quietSince = $null
        foreach ($ownedProcess in $ownedProcesses) {
            Stop-PackageOwnedNodeProcess $ownedProcess
        }
    }
    Start-Sleep -Milliseconds 100
} while ([DateTime]::UtcNow -lt $deadline)

throw 'Package-owned Max Ultra MCP processes keep restarting. Close ChatGPT Desktop, Codex, and Claude Code, then try again.'
