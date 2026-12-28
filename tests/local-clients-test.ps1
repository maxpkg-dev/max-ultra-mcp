# Verifies the Use Local Models setup: OpenCode through a stand-in CLI and T3 Code through its settings file, in an isolated user profile.
# Copyright (c) 2026 Lukianenko Vasyl
# Project website: https://3dground.net
# Developed by Lukianenko Vasyl

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
function Assert-Local([bool]$Condition, [string]$Message) { if (-not $Condition) { throw $Message } }
$repositoryRoot = Split-Path -Parent $PSScriptRoot
$helper = Join-Path $repositoryRoot 'scripts\agent-integration.ps1'
$powershellPath = Join-Path ([Environment]::SystemDirectory) 'WindowsPowerShell\v1.0\powershell.exe'
$fixtureRoot = Join-Path ([IO.Path]::GetTempPath()) ('max-ultra-local-clients-' + [Guid]::NewGuid().ToString('N'))
$profileRoot = Join-Path $fixtureRoot 'Example User'
$binRoot = Join-Path $fixtureRoot 'bin'

function Read-Section([string]$Path, [string]$Section) {
    $values = @{}
    $current = ''
    foreach ($line in [IO.File]::ReadAllLines($Path)) {
        if ($line -match '^\[(.+)\]$') { $current = $Matches[1]; continue }
        if ($current -eq $Section -and $line -match '^([^=]+)=(.*)$') { $values[$Matches[1]] = $Matches[2] }
    }
    return $values
}

function Invoke-Helper([string[]]$Arguments) {
    $resultPath = Join-Path $fixtureRoot ('result-' + [Guid]::NewGuid().ToString('N') + '.ini')
    $saved = @{ USERPROFILE = $env:USERPROFILE; APPDATA = $env:APPDATA; LOCALAPPDATA = $env:LOCALAPPDATA; PATH = $env:PATH }
    try {
        $env:USERPROFILE = $profileRoot
        $env:APPDATA = Join-Path $profileRoot 'AppData\Roaming'
        $env:LOCALAPPDATA = Join-Path $profileRoot 'AppData\Local'
        $env:PATH = $binRoot + ';' + $env:PATH
        & $powershellPath -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $helper -ResultPath $resultPath @Arguments | Out-Null
        Assert-Local ($LASTEXITCODE -eq 0) "Helper failed for $($Arguments -join ' ')."
    }
    finally { foreach ($key in $saved.Keys) { Set-Item -Path ('env:' + $key) -Value $saved[$key] } }
    return $resultPath
}

try {
    foreach ($folder in @($binRoot, (Join-Path $profileRoot 'AppData\Roaming'), (Join-Path $profileRoot 'AppData\Local'))) { [void][IO.Directory]::CreateDirectory($folder) }
    # Stand-in for the OpenCode CLI: "mcp add" records its arguments, "mcp list" reports the saved server. The first list after
    # a registration fails, as a slow first start of the new server does, so Connect must retry it.
    $registered = Join-Path $binRoot 'registered.txt'
    [IO.File]::WriteAllText((Join-Path $binRoot 'opencode.cmd'), (@(
        '@echo off',
        'if not "%~1"=="mcp" exit /b 2',
        'if "%~2"=="add" goto add',
        'if not "%~2"=="list" exit /b 2',
        'if exist "%~dp0first-list.txt" (del "%~dp0first-list.txt" & exit /b 1)',
        'if exist "%~dp0cold.txt" (del "%~dp0cold.txt" & echo No MCP servers configured & exit /b 0)',
        'if exist "%~dp0registered.txt" (echo   max-ultra-mcp  connected) else (echo No MCP servers configured)',
        'exit /b 0',
        ':add',
        'echo %*> "%~dp0registered.txt"',
        'echo first> "%~dp0first-list.txt"',
        'exit /b 0'
    ) -join "`r`n"))

    $status = Invoke-Helper @('-Action', 'Status')
    $openCode = Read-Section $status 'opencode'
    $t3Code = Read-Section $status 't3code'
    Assert-Local ($openCode.state -eq 'not_configured') "OpenCode state before setup: $($openCode.state)"
    Assert-Local ($t3Code.state -eq 'desktop_missing') "T3 Code without its folder: $($t3Code.state)"

    $install = Invoke-Helper @('-Action', 'Install', '-InstallOpenCode')
    $openCode = Read-Section $install 'opencode'
    Assert-Local ($openCode.state -eq 'configured') "OpenCode after Connect: $($openCode.state) $($openCode.detail)"
    $recorded = [IO.File]::ReadAllText($registered)
    Assert-Local ($recorded -match '^mcp add max-ultra-mcp --global -- ') "OpenCode registration command: $recorded"
    Assert-Local ($recorded -match 'core\\server\.js"? --stdio --profile core\s*$') "OpenCode server arguments: $recorded"

    # A cold OpenCode can report no servers once although ours is saved.
    [IO.File]::WriteAllText((Join-Path $binRoot 'cold.txt'), 'cold')
    $openCode = Read-Section (Invoke-Helper @('-Action', 'Status')) 'opencode'
    Assert-Local ($openCode.state -eq 'configured') "A cold OpenCode start was read as not connected: $($openCode.state)"

    $settingsPath = Join-Path $profileRoot '.t3\userdata\settings.json'
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $settingsPath))
    [IO.File]::WriteAllText($settingsPath, '{"theme":"dark","mcpServers":{"playwright":{"command":"npx","args":["@playwright/mcp@latest"]}}}')
    $t3Code = Read-Section (Invoke-Helper @('-Action', 'Status')) 't3code'
    Assert-Local ($t3Code.state -eq 'not_configured') "T3 Code before Connect: $($t3Code.state)"
    $t3Code = Read-Section (Invoke-Helper @('-Action', 'Install', '-InstallT3Code')) 't3code'
    Assert-Local ($t3Code.state -eq 'configured') "T3 Code after Connect: $($t3Code.state) $($t3Code.detail)"
    $saved = [IO.File]::ReadAllText($settingsPath) | ConvertFrom-Json
    Assert-Local ($saved.theme -eq 'dark' -and $null -ne $saved.mcpServers.playwright) 'T3 Code settings lost other values.'
    Assert-Local ((@($saved.mcpServers.'max-ultra-mcp'.transport.args) -join ' ') -match '--stdio --profile core$') 'T3 Code entry arguments are wrong.'
    Assert-Local (@(Get-ChildItem -LiteralPath (Split-Path -Parent $settingsPath) -Filter '*.bak').Count -eq 1) 'T3 Code settings backup is missing.'

    # The entry of 1.9.1 and earlier, without transport, still counts; another transport does not.
    $entry = $saved.mcpServers.'max-ultra-mcp'
    $flat = [ordered]@{ mcpServers = [ordered]@{ 'max-ultra-mcp' = [ordered]@{ command = $entry.transport.command; args = @($entry.transport.args) } } }
    [IO.File]::WriteAllText($settingsPath, ($flat | ConvertTo-Json -Depth 8))
    $t3Code = Read-Section (Invoke-Helper @('-Action', 'Status')) 't3code'
    Assert-Local ($t3Code.state -eq 'configured') "A T3 Code entry without transport was not accepted: $($t3Code.state) $($t3Code.detail)"
    [IO.File]::WriteAllText($settingsPath, '{"mcpServers":{"max-ultra-mcp":{"enabled":true,"transport":{"type":"http","url":"https://example.invalid/mcp"}}}}')
    $t3Code = Read-Section (Invoke-Helper @('-Action', 'Status')) 't3code'
    Assert-Local ($t3Code.state -eq 'not_configured') "Another server under our name counted as ready: $($t3Code.state)"

    $entry.enabled = $false
    [IO.File]::WriteAllText($settingsPath, ($saved | ConvertTo-Json -Depth 8))
    $t3Code = Read-Section (Invoke-Helper @('-Action', 'Status')) 't3code'
    Assert-Local ($t3Code.state -eq 'not_configured' -and $t3Code.detail -match 'turned off') "A turned-off T3 Code server counted as ready: $($t3Code.state)"

    [IO.File]::WriteAllText($settingsPath, '{ not json')
    $t3Code = Read-Section (Invoke-Helper @('-Action', 'Status')) 't3code'
    Assert-Local ($t3Code.state -eq 'check_failed') "Broken T3 Code settings were not reported: $($t3Code.state)"
    # OpenCode is found where its installers put it, even when the PATH of 3ds Max does not list it yet.
    $tokens = $null; $errors = $null
    $ast = [Management.Automation.Language.Parser]::ParseFile((Join-Path $repositoryRoot 'scripts\local-clients-integration.ps1'), [ref]$tokens, [ref]$errors)
    Assert-Local ($errors.Count -eq 0) 'Local client helper syntax failed.'
    foreach ($definition in $ast.FindAll({param($entry) $entry -is [Management.Automation.Language.FunctionDefinitionAst]}, $false)) { . ([scriptblock]::Create($definition.Extent.Text)) }
    function Resolve-ClientCommandPath([string]$ClientId, [string]$ExecutableName) { return $null }
    $saved = @{ USERPROFILE = $env:USERPROFILE; APPDATA = $env:APPDATA; LOCALAPPDATA = $env:LOCALAPPDATA; ProgramFiles = $env:ProgramFiles }
    try {
        $locateRoot = Join-Path $fixtureRoot 'Locate User'
        $env:USERPROFILE = $locateRoot; $env:APPDATA = Join-Path $locateRoot 'Roaming'; $env:LOCALAPPDATA = Join-Path $locateRoot 'Local'; $env:ProgramFiles = Join-Path $locateRoot 'Program Files'
        foreach ($folder in @($env:APPDATA, $env:LOCALAPPDATA, $env:ProgramFiles)) { [void][IO.Directory]::CreateDirectory($folder) }
        Assert-Local ($null -eq (Resolve-OpenCodeCommandPath)) 'OpenCode was found where it is not installed.'
        # The desktop app: only its CLI sidecar is used, never the program that opens a window.
        $desktop = Join-Path $env:LOCALAPPDATA 'Programs\OpenCode'
        [void][IO.Directory]::CreateDirectory($desktop)
        [IO.File]::WriteAllText((Join-Path $desktop 'OpenCode.exe'), '')
        Assert-Local ($null -eq (Resolve-OpenCodeCommandPath)) 'The OpenCode desktop program was taken for its CLI.'
        # The current installer names the folder after the app id; the updater's folder is not an install.
        $appId = Join-Path $env:LOCALAPPDATA 'Programs\ai.opencode.desktop'
        $updater = Join-Path $env:LOCALAPPDATA '@opencodedesktop-updater'
        foreach ($folder in @($appId, $updater)) { [void][IO.Directory]::CreateDirectory($folder) }
        [IO.File]::WriteAllText((Join-Path $appId 'opencode-desktop.exe'), '')
        [IO.File]::WriteAllText((Join-Path $updater 'opencode-cli.exe'), '')
        Assert-Local ($null -eq (Resolve-OpenCodeCommandPath)) "The desktop program or its updater was taken for the CLI: $(Resolve-OpenCodeCommandPath)"
        $appIdCli = Join-Path $appId 'opencode-cli.exe'
        [IO.File]::WriteAllText($appIdCli, '')
        Assert-Local ((Resolve-OpenCodeCommandPath) -eq $appIdCli) "The CLI in ai.opencode.desktop was not found: $(Resolve-OpenCodeCommandPath)"
        Remove-Item -LiteralPath $appIdCli
        $sidecar = Join-Path $desktop 'opencode-cli.exe'
        [IO.File]::WriteAllText($sidecar, '')
        Assert-Local ((Resolve-OpenCodeCommandPath) -eq $sidecar) "The desktop app CLI was not found: $(Resolve-OpenCodeCommandPath)"
        # T3 Code that was never opened has no .t3 folder; its program is found under either product name.
        Assert-Local (-not (Test-T3CodeInstalled $env:USERPROFILE $env:LOCALAPPDATA)) 'T3 Code was found where it is not installed.'
        $t3Program = Join-Path $env:LOCALAPPDATA 'Programs\t3code\T3 Code (Beta).exe'
        [void][IO.Directory]::CreateDirectory((Split-Path -Parent $t3Program))
        [IO.File]::WriteAllText($t3Program, '')
        Assert-Local (Test-T3CodeInstalled $env:USERPROFILE $env:LOCALAPPDATA) 'T3 Code (Beta) was not found.'
        # A CLI install wins over the desktop sidecar.
        $installed = Join-Path $env:USERPROFILE '.opencode\bin\opencode.exe'
        [void][IO.Directory]::CreateDirectory((Split-Path -Parent $installed))
        [IO.File]::WriteAllText($installed, '')
        Assert-Local ((Resolve-OpenCodeCommandPath) -eq $installed) "The install script location was not found: $(Resolve-OpenCodeCommandPath)"
        Remove-Item -LiteralPath $installed
        $npm = Join-Path $env:APPDATA 'npm\opencode.cmd'
        [void][IO.Directory]::CreateDirectory((Split-Path -Parent $npm))
        [IO.File]::WriteAllText($npm, '')
        Assert-Local ((Resolve-OpenCodeCommandPath) -eq $npm) "The npm install was not found: $(Resolve-OpenCodeCommandPath)"
    }
    finally { foreach ($key in $saved.Keys) { Set-Item -Path ('env:' + $key) -Value $saved[$key] } }
    Write-Output 'Local client setup tests passed: OpenCode CLI registration and install places, T3 Code settings with backup, turned-off and broken settings (isolated profile).'
}
finally {
    Remove-Item -LiteralPath $fixtureRoot -Recurse -Force -ErrorAction SilentlyContinue
}
