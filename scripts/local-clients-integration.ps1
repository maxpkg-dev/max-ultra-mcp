# Status and one-click setup for the clients on the Use Local Models page: OpenCode (through its CLI), T3 Code (through its settings file),
# Strata (through its local API or its settings file) and Orca (through the agents it runs).
# Copyright (c) 2026 Lukianenko Vasyl
# Project website: https://3dground.net
# Developed by Lukianenko Vasyl

# Local models handle a short tool list far better than a long one, so these clients get the core profile.
$localClientProfile = 'core'

function New-LocalClientStatus([string]$State, [string]$Detail, [string]$InstallUrl, [string]$Instructions) {
    return [ordered]@{
        state = $State; detail = $Detail; configured = ($State -in @('configured', 'restart_required')).ToString().ToLowerInvariant()
        desktopState = if ($State -eq 'desktop_missing') { 'missing' } else { 'installed' }
        desktopInstallUrl = $InstallUrl; desktopInstructions = $Instructions; commandPath = ''; configPath = ''
    }
}

function Get-LocalServerArguments([string]$ServerPath, [int]$Port) {
    $arguments = @([IO.Path]::GetFullPath($ServerPath), '--stdio', '--profile', $localClientProfile)
    if ($Port -ne 47635) { $arguments += @('--port', [string]$Port) }
    return , $arguments
}

$openCodeInstallUrl = 'https://opencode.ai/download'
$openCodeInstructions = 'Install OpenCode from opencode.ai, then refresh status and click the OpenCode card to connect it. For a local model, start Ollama or LM Studio first: OpenCode finds them on this computer by itself. Pick the model in OpenCode with /models.'

function Resolve-OpenCodeCommandPath {
    # OpenCode installs in many ways, and 3ds Max keeps the PATH it started with, so the usual install places are checked too.
    # The desktop app from opencode.ai/download carries the CLI as a sidecar (opencode-cli.exe) next to its own program, in a folder
    # named after its app id: %LOCALAPPDATA%\Programs\ai.opencode.desktop. Keep the places in step with opencode_places in python\max_ultra\agents.py.
    $found = Resolve-ClientCommandPath 'opencode' 'opencode'
    if ($found) { return $found }
    $candidates = New-Object System.Collections.Generic.List[string]
    if ($env:USERPROFILE) { foreach ($relative in @('.opencode\bin\opencode.exe', '.bun\bin\opencode.exe', 'scoop\shims\opencode.exe')) { $candidates.Add((Join-Path $env:USERPROFILE $relative)) } }
    if ($env:APPDATA) { foreach ($relative in @('npm\opencode.cmd', 'npm\opencode.exe', 'npm\opencode.ps1')) { $candidates.Add((Join-Path $env:APPDATA $relative)) } }
    if ($env:LOCALAPPDATA) {
        foreach ($relative in @('pnpm\opencode.exe', 'pnpm\opencode.cmd', 'mise\shims\opencode.exe', 'mise\shims\opencode.cmd', 'Microsoft\WinGet\Links\opencode.exe')) { $candidates.Add((Join-Path $env:LOCALAPPDATA $relative)) }
    }
    foreach ($candidate in $candidates) { if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate } }
    $desktopRoots = @($(if ($env:LOCALAPPDATA) { Join-Path $env:LOCALAPPDATA 'Programs' }), $env:LOCALAPPDATA, $env:ProgramFiles) | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Container) }
    foreach ($root in $desktopRoots) {
        foreach ($folder in @(Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '(?i)opencode' -and $_.Name -notmatch '(?i)updater|cache|temp' } | Sort-Object Name)) {
            # Only the sidecar name is taken: the desktop program itself may also be named OpenCode.exe and would open a window.
            $sidecar = Get-ChildItem -LiteralPath $folder.FullName -Filter 'opencode-cli*.exe' -File -Recurse -Depth 3 -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($sidecar) { return $sidecar.FullName }
        }
    }
    return $null
}

function Get-OpenCodeStatus([DateTime]$DeadlineUtc, [int]$TimeoutMilliseconds = $clientCommandTimeoutMilliseconds) {
    $commandPath = Resolve-OpenCodeCommandPath
    if (-not $commandPath) {
        return New-LocalClientStatus 'desktop_missing' 'OpenCode was not found. Install it, then refresh status.' $openCodeInstallUrl $openCodeInstructions
    }
    $listProbe = Invoke-ExternalCommand $commandPath @('mcp', 'list') $DeadlineUtc $TimeoutMilliseconds
    if ($listProbe.TimedOut -or $listProbe.InvocationFailed -or $listProbe.ExitCode -ne 0) {
        $status = New-LocalClientStatus 'check_failed' 'OpenCode did not list its MCP servers. Run "opencode mcp list" in a terminal, then refresh status.' $openCodeInstallUrl $openCodeInstructions
        $status.commandPath = $commandPath
        return $status
    }
    if ([string]$listProbe.Output -match '(?i)no mcp servers') {
        # The first "mcp list" of a cold OpenCode can answer before it has read its settings; the next one lists the servers.
        Start-Sleep -Milliseconds 700
        $secondProbe = Invoke-ExternalCommand $commandPath @('mcp', 'list') $DeadlineUtc $TimeoutMilliseconds
        if (-not $secondProbe.TimedOut -and -not $secondProbe.InvocationFailed -and $secondProbe.ExitCode -eq 0) { $listProbe = $secondProbe }
    }
    $line = @([string]$listProbe.Output -split "`r?`n" | Where-Object { $_ -match '(?i)(^|[\s\u2713\u2717*-])max-ultra-mcp(\s|$)' } | Select-Object -First 1)
    if ($line.Count -eq 0) {
        $status = New-LocalClientStatus 'not_configured' 'Installed. Click the OpenCode card to connect it.' $openCodeInstallUrl $openCodeInstructions
    }
    elseif (Test-StdioHostRestartRequired 'opencode') {
        $status = New-LocalClientStatus 'restart_required' 'Connected, but OpenCode still runs the previous Max Ultra MCP server. Restart OpenCode.' $openCodeInstallUrl $openCodeInstructions
    }
    else {
        $reported = ([string]$line[0]).Trim()
        $detail = if ($reported -match '(?i)connected') { 'OpenCode lists the server as connected.' } else { 'Registered in OpenCode. It reports: ' + $reported }
        $status = New-LocalClientStatus 'configured' $detail $openCodeInstallUrl $openCodeInstructions
    }
    $status.commandPath = $commandPath
    return $status
}

function Install-OpenCodeClient($Status, [string]$NodePath, [DateTime]$DeadlineUtc) {
    if ([string]::IsNullOrWhiteSpace($NodePath) -or -not (Test-Path -LiteralPath $serverPath -PathType Leaf)) { $Status.state = 'runtime_missing'; $Status.configured = 'false'; $Status.detail = 'The Max Ultra MCP runtime is unavailable. Refresh status.'; return $Status }
    $arguments = @('mcp', 'add', $serverName, '--global', '--', [IO.Path]::GetFullPath($NodePath)) + (Get-LocalServerArguments $serverPath $Port)
    $install = Invoke-ExternalCommand $Status.commandPath $arguments $DeadlineUtc $clientCommandTimeoutMilliseconds
    # The first "mcp list" after OpenCode's first registration starts the new server and can take longer than a status check allows.
    $refreshed = Get-OpenCodeStatus $DeadlineUtc 30000
    if ($refreshed.state -eq 'check_failed') { $refreshed = Get-OpenCodeStatus $DeadlineUtc 30000 }
    if ($refreshed.state -in @('configured', 'restart_required')) {
        if ($refreshed.state -eq 'configured') { $refreshed.detail = 'Connected. Start a chat in OpenCode and run the Test prompt. ' + $refreshed.detail }
        return $refreshed
    }
    if ($refreshed.state -eq 'check_failed' -and -not $install.TimedOut -and -not $install.InvocationFailed -and $install.ExitCode -eq 0) {
        $refreshed.detail = 'OpenCode saved the server, but did not confirm its status in time. Click Refresh Status in a moment.'
        return $refreshed
    }
    $reason = if ($install.TimedOut) { 'timed out' } elseif ($install.InvocationFailed) { 'could not start' } else { 'exited with code ' + $install.ExitCode }
    $refreshed.state = 'install_failed'
    $refreshed.configured = 'false'
    $refreshed.detail = 'OpenCode "mcp add" ' + $reason + '. Add the server by hand with the values on the Manual setup tab, then refresh status.'
    return $refreshed
}

$t3CodeInstallUrl = 'https://t3.codes/download'
$t3CodeInstructions = 'T3 Code passes its MCP servers to the agents it runs (Claude Code, Codex, OpenCode and ACP agents). For a local model, choose OpenCode in T3 Code and pick an Ollama or LM Studio model there. Start a new agent session after connecting.'

function Get-T3CodeSettingsPath([string]$UserProfilePath = $env:USERPROFILE) {
    if ([string]::IsNullOrWhiteSpace($UserProfilePath)) { return '' }
    return Join-Path $UserProfilePath '.t3\userdata\settings.json'
}

function Test-T3CodeInstalled([string]$UserProfilePath = $env:USERPROFILE, [string]$LocalAppDataPath = $env:LOCALAPPDATA) {
    if (Resolve-ClientCommandPath 't3code' 't3') { return $true }
    if ($UserProfilePath -and (Test-Path -LiteralPath (Join-Path $UserProfilePath '.t3') -PathType Container)) { return $true }
    if ($LocalAppDataPath) {
        foreach ($folder in @('T3 Code', 'T3 Code (Beta)', 't3code')) {
            foreach ($program in @('T3 Code.exe', 'T3 Code (Beta).exe')) {
                if (Test-Path -LiteralPath (Join-Path $LocalAppDataPath (Join-Path 'Programs' (Join-Path $folder $program))) -PathType Leaf) { return $true }
            }
        }
    }
    return $false
}

function Get-T3CodeStatus([string]$NodePath, [string]$UserProfilePath = $env:USERPROFILE, [string]$LocalAppDataPath = $env:LOCALAPPDATA) {
    $configPath = Get-T3CodeSettingsPath $UserProfilePath
    if (-not (Test-T3CodeInstalled $UserProfilePath $LocalAppDataPath)) {
        return New-LocalClientStatus 'desktop_missing' 'T3 Code was not found. Install it and open it once, then refresh status.' $t3CodeInstallUrl $t3CodeInstructions
    }
    $status = New-LocalClientStatus 'not_configured' 'Installed. Click the T3 Code card to connect it.' $t3CodeInstallUrl $t3CodeInstructions
    $status.configPath = $configPath
    try {
        if (-not $configPath -or -not (Test-Path -LiteralPath $configPath -PathType Leaf)) { return $status }
        if ((Get-Item -LiteralPath $configPath).Length -gt 1048576) { throw 'Settings are too large.' }
        $raw = [IO.File]::ReadAllText($configPath)
        if ([string]::IsNullOrWhiteSpace($raw)) { return $status }
        $config = $raw | ConvertFrom-Json -ErrorAction Stop
        if ($config -isnot [PSCustomObject]) { throw 'Invalid settings object.' }
        $servers = Get-AntigravityProperty $config 'mcpServers'
        $entry = Get-AntigravityProperty $servers 'max-ultra-mcp'
        if ($null -eq $entry) { return $status }
        $status.detail = 'Saved settings need updating. Click the T3 Code card to connect it again.'
        if ((Get-AntigravityProperty $entry 'enabled' $true) -eq $false) { $status.detail = 'The server is turned off in T3 Code Settings > Tools. Turn it on and refresh.'; return $status }
        # T3 Code keeps the command under "transport"; Max Ultra MCP 1.9.1 and earlier wrote it directly in the entry.
        $launch = Get-AntigravityProperty $entry 'transport'
        if ($null -eq $launch) { $launch = $entry }
        elseif ([string](Get-AntigravityProperty $launch 'type' 'stdio') -cne 'stdio') { return $status }
        $command = [string](Get-AntigravityProperty $launch 'command' '')
        $actual = @(Get-AntigravityProperty $launch 'args' @() | ForEach-Object { [string]$_ })
        $expected = Get-LocalServerArguments $serverPath $Port
        if (-not $NodePath -or -not [IO.Path]::IsPathRooted($command) -or [IO.Path]::GetFullPath($command) -ine [IO.Path]::GetFullPath($NodePath)) { return $status }
        if ($actual.Count -ne $expected.Count -or [IO.Path]::GetFullPath($actual[0]) -ine $expected[0]) { return $status }
        for ($index = 1; $index -lt $expected.Count; $index++) { if ($actual[$index] -cne $expected[$index]) { return $status } }
        if (Test-StdioHostRestartRequired 't3code') {
            $status.state = 'restart_required'; $status.configured = 'true'
            $status.detail = 'Settings match, but T3 Code still runs the previous Max Ultra MCP server. Quit T3 Code completely and open it again.'
            return $status
        }
        $status.state = 'configured'; $status.configured = 'true'
        $status.detail = 'Settings match. Start a new agent session in T3 Code and run the Test prompt. Connection not verified.'
    }
    catch {
        $status.state = 'check_failed'
        $status.detail = 'Could not read valid T3 Code settings. Review ' + $configPath + ' and refresh status.'
    }
    return $status
}

function Install-T3CodeClient($Status, [string]$NodePath, [DateTime]$DeadlineUtc) {
    if ([string]::IsNullOrWhiteSpace($NodePath) -or -not (Test-Path -LiteralPath $serverPath -PathType Leaf)) { $Status.state = 'runtime_missing'; $Status.configured = 'false'; $Status.detail = 'The Max Ultra MCP runtime is unavailable. Refresh status.'; return $Status }
    $configHelper = Join-Path $projectRoot 'core\antigravity-config.js'
    $install = Invoke-ExternalCommand $NodePath @($configHelper, '--config', $Status.configPath, '--node', $NodePath, '--server', $serverPath, '--profile', $localClientProfile, '--port', [string]$Port, '--style', 'args') $DeadlineUtc 20000
    $outcome = $null
    try { $outcome = ([string]$install.Output).Trim() | ConvertFrom-Json -ErrorAction Stop } catch { }
    $refreshed = Get-T3CodeStatus $NodePath
    if ($null -ne $outcome -and (Get-AntigravityProperty $outcome 'ok' $false) -eq $true -and $refreshed.state -in @('configured', 'restart_required')) {
        $backup = [string](Get-AntigravityProperty $outcome 'backupPath' '')
        if ($backup) { $refreshed.detail += ' Previous settings were backed up to ' + $backup + '.' }
        return $refreshed
    }
    $refreshed.state = 'install_failed'
    $refreshed.configured = 'false'
    $refreshed.detail = [string](Get-AntigravityProperty (Get-AntigravityProperty $outcome 'error') 'message' 'Could not save T3 Code settings. Refresh status and retry.')
    return $refreshed
}

function Find-RegisteredProgram([string]$DisplayNamePattern, [string]$ProgramPattern) {
    # The program of an app installed for this user, also in a folder the user chose; its uninstall entry names it as the icon.
    foreach ($entry in @(Get-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue)) {
        if ([string](Get-AntigravityProperty $entry 'DisplayName' '') -notmatch $DisplayNamePattern) { continue }
        $program = ([string](Get-AntigravityProperty $entry 'DisplayIcon' '') -replace ',-?\d+$', '').Trim('"')
        if ($program -match $ProgramPattern -and (Test-Path -LiteralPath $program -PathType Leaf)) { return $program }
    }
    return $null
}

$strataInstallUrl = 'https://github.com/niko1221/strata'
$strataInstructions = 'Strata runs the model and the chat on this computer. After connecting, start a new chat in Strata and allow the Max Ultra MCP tools when it asks.'

function Get-StrataArguments([string]$StrataAction, [string]$NodePath) {
    $arguments = @((Join-Path $projectRoot 'core\strata-config.js'), '--action', $StrataAction, '--user-profile', $env:USERPROFILE, '--node', $NodePath, '--server', $serverPath, '--profile', $localClientProfile, '--port', [string]$Port)
    if ($env:LOCALAPPDATA) { $arguments += @('--local-app-data', $env:LOCALAPPDATA) }
    if ($env:STRATA_HOME) { $arguments += @('--strata-home', $env:STRATA_HOME) }
    if (@(Get-Process -Name 'strata-desktop' -ErrorAction SilentlyContinue).Count -gt 0) { $arguments += @('--process-running', 'true') }
    return , $arguments
}

function Test-StrataInstalled([string]$UserProfilePath = $env:USERPROFILE, [string]$LocalAppDataPath = $env:LOCALAPPDATA) {
    $strataHome = if ($env:STRATA_HOME) { $env:STRATA_HOME } elseif ($UserProfilePath) { Join-Path $UserProfilePath '.strata' } else { '' }
    if ($strataHome -and (Test-Path -LiteralPath (Join-Path $strataHome 'data\state.json') -PathType Leaf)) { return $true }
    if ($LocalAppDataPath -and (Test-Path -LiteralPath (Join-Path $LocalAppDataPath 'Programs\Strata\strata-desktop.exe') -PathType Leaf)) { return $true }
    return [bool](Find-RegisteredProgram '^Strata$' '(?i)\\strata-desktop\.exe$')
}

function Get-StrataStatus([string]$NodePath, [DateTime]$DeadlineUtc) {
    if (-not (Test-StrataInstalled)) {
        return New-LocalClientStatus 'desktop_missing' 'Strata was not found. Install it and open it once, then refresh status.' $strataInstallUrl $strataInstructions
    }
    $status = New-LocalClientStatus 'not_configured' 'Installed. Click the Strata card to connect it.' $strataInstallUrl $strataInstructions
    if ([string]::IsNullOrWhiteSpace($NodePath) -or -not (Test-Path -LiteralPath $serverPath -PathType Leaf)) { $status.state = 'runtime_missing'; $status.detail = 'The Max Ultra MCP runtime is unavailable. Refresh status.'; return $status }
    $probe = Invoke-ExternalCommand $NodePath (Get-StrataArguments 'status' $NodePath) $DeadlineUtc 8000
    $outcome = $null
    try { $outcome = ([string]$probe.Output).Trim() | ConvertFrom-Json -ErrorAction Stop } catch { }
    if ($null -eq $outcome -or (Get-AntigravityProperty $outcome 'ok' $false) -ne $true) {
        $status.state = 'check_failed'; $status.detail = 'Could not read the Strata settings. Open Strata once, then refresh status.'
        return $status
    }
    switch ([string](Get-AntigravityProperty $outcome 'entry' '')) {
        'configured' {
            $status.configured = 'true'
            if (Test-StdioHostRestartRequired 'strata') { $status.state = 'restart_required'; $status.detail = 'Connected, but Strata still runs the previous Max Ultra MCP server. Quit Strata completely and open it again.' }
            else { $status.state = 'configured'; $status.detail = 'Saved in Strata. Start a new chat in Strata and run the Test prompt. Connection not verified.' }
        }
        'disabled' { $status.detail = 'The server is turned off in Strata. Click the Strata card to turn it on.' }
        'outdated' { $status.detail = 'Saved settings need updating. Click the Strata card to connect it again.' }
        'foreign' { $status.detail = 'Strata has another tool named max-ultra-mcp. Rename or remove it in Strata under Settings > Tools, then connect.' }
        'no_state' { $status.detail = 'Installed, but not opened yet. Open Strata once, then click the Strata card.' }
    }
    return $status
}

function Install-StrataClient($Status, [string]$NodePath, [DateTime]$DeadlineUtc) {
    if ($Status.state -eq 'runtime_missing') { return $Status }
    $install = Invoke-ExternalCommand $NodePath (Get-StrataArguments 'connect' $NodePath) $DeadlineUtc 45000
    $outcome = $null
    try { $outcome = ([string]$install.Output).Trim() | ConvertFrom-Json -ErrorAction Stop } catch { }
    $refreshed = Get-StrataStatus $NodePath $DeadlineUtc
    if ($null -ne $outcome -and (Get-AntigravityProperty $outcome 'ok' $false) -eq $true -and $refreshed.state -in @('configured', 'restart_required')) {
        $backup = [string](Get-AntigravityProperty $outcome 'backupPath' '')
        if ($backup) { $refreshed.detail += ' Previous settings were backed up to ' + $backup + '.' }
        return $refreshed
    }
    $refreshed.state = 'install_failed'
    $refreshed.configured = 'false'
    $refreshed.detail = [string](Get-AntigravityProperty (Get-AntigravityProperty $outcome 'error') 'message' 'Could not save the Strata settings. Refresh status and retry.')
    return $refreshed
}

$orcaInstallUrl = 'https://orca.dev'
$orcaInstructions = 'Orca runs Codex, Claude Code and OpenCode with their own MCP servers. It lists Max Ultra MCP under Settings > MCP servers > In your agents.'

function Test-OrcaInstalled([string]$LocalAppDataPath = $env:LOCALAPPDATA) {
    # Another Orca exists, Microsoft's MSI editor; the agent app is an Electron one and has app.asar beside its program.
    $candidates = @($(if ($LocalAppDataPath) { Join-Path $LocalAppDataPath 'Programs\Orca\Orca.exe' }), (Find-RegisteredProgram '^Orca(\s+\d.*)?$' '(?i)\\Orca\.exe$'))
    foreach ($program in $candidates) {
        if ($program -and (Test-Path -LiteralPath $program -PathType Leaf) -and (Test-Path -LiteralPath (Join-Path (Split-Path -Parent $program) 'resources\app.asar') -PathType Leaf)) { return $true }
    }
    return $false
}

function Test-AgentNeedsConnection([string]$State) { return $State -in @('not_configured', 'install_failed') }

function Get-OrcaStatus([bool]$Installed, $AgentStates, [bool]$AfterConnect = $false) {
    if (-not $Installed) { return New-LocalClientStatus 'desktop_missing' 'Orca was not found. Install it, then refresh status.' $orcaInstallUrl $orcaInstructions }
    $connected = @($AgentStates.Keys | Where-Object { $AgentStates[$_] -in @('configured', 'restart_required') })
    $waiting = @($AgentStates.Keys | Where-Object { Test-AgentNeedsConnection $AgentStates[$_] })
    $unchecked = @($AgentStates.Keys | Where-Object { $AgentStates[$_] -in @('check_failed', 'runtime_missing', 'runtime_check_failed') })
    $note = if ($unchecked.Count) { ' Could not check: ' + ($unchecked -join ', ') + '. Refresh status.' } else { '' }
    if ($waiting.Count) {
        $lead = if ($connected.Count) { 'Connected: ' + ($connected -join ', ') + '. ' } else { '' }
        if ($AfterConnect) { return New-LocalClientStatus 'install_failed' ($lead + 'Could not connect: ' + ($waiting -join ', ') + '. Open the card of that agent for details.' + $note) $orcaInstallUrl $orcaInstructions }
        $state = if ($connected.Count) { 'partly_connected' } else { 'not_configured' }
        return New-LocalClientStatus $state ($lead + 'Click the Orca card to connect ' + ($waiting -join ', ') + ' for it.' + $note) $orcaInstallUrl $orcaInstructions
    }
    if ($connected.Count) { return New-LocalClientStatus 'configured' ('Orca can use Max Ultra MCP through ' + ($connected -join ', ') + '. Start a new agent session in Orca and run the Test prompt.' + $note) $orcaInstallUrl $orcaInstructions }
    if ($unchecked.Count) { return New-LocalClientStatus 'check_failed' $note.Trim() $orcaInstallUrl $orcaInstructions }
    return New-LocalClientStatus 'agents_missing' 'Orca needs an agent to run. Connect Codex or Claude Code under Use Cloud Agents, or install OpenCode, then refresh status.' $orcaInstallUrl $orcaInstructions
}
