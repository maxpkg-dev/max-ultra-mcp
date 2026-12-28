# Verifies the uninstall cleanup with a stand-in package, user profile, 3ds Max startup folder and client CLIs: nothing real is read or changed.
# Copyright (c) 2026 Lukianenko Vasyl
# Project website: https://3dground.net
# Developed by Lukianenko Vasyl

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
function Assert-Uninstall([bool]$Condition, [string]$Message) { if (-not $Condition) { throw $Message } }
$repositoryRoot = Split-Path -Parent $PSScriptRoot
$systemRoot = [Environment]::SystemDirectory
$powershellPath = Join-Path $systemRoot 'WindowsPowerShell\v1.0\powershell.exe'

# The stand-in package gets its own copy of a Node.js runtime, found the way the Node suites find theirs.
$nodeCandidates = @((Join-Path $repositoryRoot 'runtime\win-x64\node.exe'))
$nodeCommand = Get-Command node -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if ($nodeCommand) { $nodeCandidates += $nodeCommand.Source }
if ($env:USERPROFILE) { $nodeCandidates += Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe' }
$nodeSource = @($nodeCandidates | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) } | Select-Object -First 1)
if ($nodeSource.Count -eq 0) { throw 'The bundled Node.js runtime is missing and Node.js was not found. Run scripts\prepare-portable-node.ps1.' }

$fixtureRoot = Join-Path ([IO.Path]::GetTempPath()) ('max-ultra-uninstall-' + [Guid]::NewGuid().ToString('N'))
$packageRoot = Join-Path $fixtureRoot 'Package With Spaces'
$otherCopyRoot = Join-Path $fixtureRoot 'Source Checkout'
$profileRoot = Join-Path $fixtureRoot 'Example User'
$emptyProfileRoot = Join-Path $fixtureRoot 'Empty User'
$configHome = Join-Path $fixtureRoot 'Config Home'
$startupRoot = Join-Path $fixtureRoot 'Max Startup'
$otherStartupRoot = Join-Path $fixtureRoot 'Other Max Startup'
$binRoot = Join-Path $fixtureRoot 'bin'
$autostartName = '3DGROUND-Max-Ultra-MCP-Autostart.ms'
$entryScript = Join-Path $packageRoot '01_START_MAX_ULTRA_MCP_FIRST.ms'
$otherEntryScript = Join-Path $otherCopyRoot '01_START_MAX_ULTRA_MCP_FIRST.ms'
$serverPath = Join-Path $packageRoot 'core\server.js'
$nodePath = Join-Path $packageRoot 'runtime\win-x64\node.exe'
$utf8 = New-Object Text.UTF8Encoding($false)

function Write-Fixture([string]$Path, [string]$Contents) {
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $Path))
    [IO.File]::WriteAllText($Path, $Contents, $utf8)
}

function ConvertTo-JsonText([string]$Value) { return '"' + $Value.Replace('\', '\\') + '"' }

function Write-Autostart([string]$Folder, [string]$StartedScript) {
    Write-Fixture (Join-Path $Folder $autostartName) ("-- Max Ultra MCP owned startup entry.`nfileIn @`"" + $StartedScript + "`" quiet: true`n")
}

# Runs the installed copy of the script as the uninstall hook does. The environment points at the stand-in profile, and
# PATH holds only the stand-in CLIs and Windows itself, so a real Codex or Claude Code can never be reached.
function Invoke-Uninstall([string[]]$Arguments, [string]$ProfileFolder) {
    $names = @('USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'PATH', 'XDG_CONFIG_HOME', 'STRATA_HOME')
    $saved = @{}
    foreach ($name in $names) { $saved[$name] = [Environment]::GetEnvironmentVariable($name) }
    try {
        $env:USERPROFILE = $ProfileFolder
        $env:APPDATA = Join-Path $ProfileFolder 'AppData\Roaming'
        $env:LOCALAPPDATA = Join-Path $ProfileFolder 'AppData\Local'
        $env:PATH = $binRoot + ';' + $systemRoot + ';' + (Split-Path -Parent $powershellPath)
        $env:XDG_CONFIG_HOME = $configHome
        & $powershellPath -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File (Join-Path $packageRoot 'scripts\maxpkg-uninstall.ps1') -PackageRoot $packageRoot @Arguments | Out-Null
        return $LASTEXITCODE
    }
    finally { foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name, $saved[$name]) } }
}

function Get-FixtureFiles([string]$Folder) {
    if (-not (Test-Path -LiteralPath $Folder)) { return @() }
    return @(Get-ChildItem -LiteralPath $Folder -Recurse -File | ForEach-Object { $_.FullName.Substring($Folder.Length + 1) } | Sort-Object)
}

try {
    foreach ($folder in @($binRoot, $emptyProfileRoot, (Join-Path $packageRoot 'scripts'), (Join-Path $packageRoot 'core'), (Split-Path -Parent $nodePath))) { [void][IO.Directory]::CreateDirectory($folder) }
    Copy-Item -LiteralPath (Join-Path $repositoryRoot 'scripts\maxpkg-uninstall.ps1') -Destination (Join-Path $packageRoot 'scripts')
    foreach ($name in @('client-entry-removal.js', 'strata-config.js', 'antigravity-config.js')) { Copy-Item -LiteralPath (Join-Path $repositoryRoot ('core\' + $name)) -Destination (Join-Path $packageRoot 'core') }
    Copy-Item -LiteralPath $nodeSource[0] -Destination $nodePath
    Write-Fixture $serverPath '// stand-in server'
    Write-Fixture (Join-Path $packageRoot 'manifest.ini') "[package]`nname=Max Ultra MCP`n"
    Write-Fixture $entryScript '-- stand-in entry'
    Write-Fixture $otherEntryScript '-- stand-in entry of another copy'
    foreach ($client in @('codex', 'claude')) {
        Write-Fixture (Join-Path $binRoot ($client + '.cmd')) ("@echo off`r`necho %*>> `"%~dp0" + $client + "-calls.txt`"`r`nexit /b 0`r`n")
    }

    $node = ConvertTo-JsonText $nodePath
    $server = ConvertTo-JsonText $serverPath
    $otherServer = ConvertTo-JsonText (Join-Path $otherCopyRoot 'core\server.js')
    $antigravityPath = Join-Path $profileRoot '.gemini\config\mcp_config.json'
    $t3CodePath = Join-Path $profileRoot '.t3\userdata\settings.json'
    $openCodePath = Join-Path $profileRoot '.config\opencode\opencode.json'
    $openCodeHomePath = Join-Path $configHome 'opencode\opencode.jsonc'
    $unrelatedStartup = Join-Path $startupRoot 'another-tool-startup.ms'

    # 1. Everything is this package's own: the autostart entry and the three client entries go, their neighbours stay.
    Write-Autostart $startupRoot $entryScript
    Write-Fixture $unrelatedStartup '-- another tool'
    Write-Fixture $antigravityPath ("{`n  `"theme`": `"dark`",`n  `"mcpServers`": {`n    `"first`": { `"command`": `"other`" },`n    `"max-ultra-mcp`": {`n      `"command`": $node,`n      `"args`": [$server, `"--stdio`"],`n      `"env`": { `"MAX_ULTRA_MCP_TOOL_PROFILE`": `"archviz`" }`n    }`n  },`n  `"large`": 900719925474099312345`n}`n")
    $antigravityExpected = "{`n  `"theme`": `"dark`",`n  `"mcpServers`": {`n    `"first`": { `"command`": `"other`" }`n  },`n  `"large`": 900719925474099312345`n}`n"
    Write-Fixture $t3CodePath ('{"theme":"dark","mcpServers":{"playwright":{"command":"npx","args":["@playwright/mcp@latest"]},"max-ultra-mcp":{"command":' + $node + ',"args":[' + $server + ',"--stdio","--profile","core"]}}}')
    $t3CodeExpected = '{"theme":"dark","mcpServers":{"playwright":{"command":"npx","args":["@playwright/mcp@latest"]}}}'
    Write-Fixture $openCodePath ("{`n  `"mcp`": {`n    `"servers`": {`n      `"max-ultra-mcp`": { `"type`": `"local`", `"command`": [$node, $server, `"--stdio`", `"--profile`", `"core`"] },`n      `"context7`": { `"type`": `"remote`", `"url`": `"https://example.invalid/mcp`" }`n    }`n  }`n}`n")
    $openCodeExpected = "{`n  `"mcp`": {`n    `"servers`": {`n      `"context7`": { `"type`": `"remote`", `"url`": `"https://example.invalid/mcp`" }`n    }`n  }`n}`n"
    $openCodeHomeOwned = "{`n  // OpenCode settings`n  `"mcp`": {`n    `"context7`": { `"type`": `"remote`", `"url`": `"https://example.invalid/mcp`" }, // keep`n    `"max-ultra-mcp`": {`n      `"type`": `"local`",`n      `"command`": [$node, $server, `"--stdio`", `"--profile`", `"core`"],`n      `"enabled`": true,`n    },`n  },`n}`n"
    $openCodeHomeExpected = "{`n  // OpenCode settings`n  `"mcp`": {`n    `"context7`": { `"type`": `"remote`", `"url`": `"https://example.invalid/mcp`" }, // keep`n  },`n}`n"
    Write-Fixture $openCodeHomePath $openCodeHomeOwned
    $strataPath = Join-Path $profileRoot '.strata\data\state.json'
    Write-Fixture $strataPath ('{"version":1,"agentTools":{"custom":[{"id":"notes","name":"Notes","kind":"command","command":"notes.exe"},{"id":"max_ultra_mcp","name":"max-ultra-mcp","kind":"server","address":' + $node + ',"args":[' + $server + ',"--stdio","--profile","core"]}]}}')
    # A free port, so a Strata that really runs on this computer is not asked.
    Write-Fixture (Join-Path $profileRoot 'AppData\Local\Strata\shell-prefs.json') '{"port":1031}'

    $exitCode = Invoke-Uninstall @('-StartupScriptsPath', $startupRoot, '-UserProfilePath', $profileRoot, '-ConfigHomePath', $configHome) $profileRoot
    Assert-Uninstall ($exitCode -eq 0) "Uninstall cleanup failed with exit code $exitCode."
    Assert-Uninstall (-not (Test-Path -LiteralPath (Join-Path $startupRoot $autostartName))) 'The owned autostart entry was left behind.'
    Assert-Uninstall (Test-Path -LiteralPath $unrelatedStartup -PathType Leaf) 'Another startup script was removed.'
    Assert-Uninstall ([IO.File]::ReadAllText($antigravityPath) -ceq $antigravityExpected) 'Antigravity settings differ from the expected text.'
    Assert-Uninstall ([IO.File]::ReadAllText($t3CodePath) -ceq $t3CodeExpected) 'T3 Code settings differ from the expected text.'
    Assert-Uninstall ([IO.File]::ReadAllText($openCodePath) -ceq $openCodeExpected) 'OpenCode settings differ from the expected text.'
    Assert-Uninstall ([IO.File]::ReadAllText($openCodeHomePath) -ceq $openCodeHomeExpected) 'OpenCode settings in the configuration home differ from the expected text.'
    $strataSaved = [IO.File]::ReadAllText($strataPath) | ConvertFrom-Json
    Assert-Uninstall ($strataSaved.version -eq 1 -and @($strataSaved.agentTools.custom).Count -eq 1 -and $strataSaved.agentTools.custom[0].name -eq 'Notes') 'The Strata entry was left behind, or another Strata tool was removed.'
    Assert-Uninstall (([IO.File]::ReadAllText($t3CodePath) | ConvertFrom-Json).mcpServers.playwright.command -eq 'npx') 'T3 Code settings are no longer valid.'
    Assert-Uninstall (([IO.File]::ReadAllText($antigravityPath) | ConvertFrom-Json).mcpServers.first.command -eq 'other') 'Antigravity settings are no longer valid.'
    Assert-Uninstall (([IO.File]::ReadAllText((Join-Path $binRoot 'codex-calls.txt'))).Trim() -eq 'mcp remove max-ultra-mcp') 'The Codex registration was not removed through its CLI.'
    Assert-Uninstall (([IO.File]::ReadAllText((Join-Path $binRoot 'claude-calls.txt'))).Trim() -eq 'mcp remove max-ultra-mcp --scope user') 'The Claude Code registration was not removed through its CLI.'
    $leftovers = @(@(Get-FixtureFiles $profileRoot) + @(Get-FixtureFiles $configHome) | Where-Object { $_ -match '\.(tmp|bak|lock)$' })
    Assert-Uninstall ($leftovers.Count -eq 0) "Cleanup left working files behind: $($leftovers -join ', ')"

    # 2. Nothing to clean: no client folders, no startup folder, and an entry that starts another existing copy.
    Write-Autostart $otherStartupRoot $otherEntryScript
    $exitCode = Invoke-Uninstall @('-StartupScriptsPath', (Join-Path $fixtureRoot 'Missing Startup'), '-UserProfilePath', $emptyProfileRoot, '-ConfigHomePath', (Join-Path $fixtureRoot 'Missing Config Home')) $emptyProfileRoot
    Assert-Uninstall ($exitCode -eq 0) "Cleanup with nothing installed failed with exit code $exitCode."
    Assert-Uninstall (@(Get-FixtureFiles $emptyProfileRoot).Count -eq 0) 'Cleanup created files in a profile without any client.'
    $exitCode = Invoke-Uninstall @('-StartupScriptsPath', $otherStartupRoot, '-UserProfilePath', $emptyProfileRoot) $emptyProfileRoot
    Assert-Uninstall ($exitCode -eq 0) "Cleanup beside another copy failed with exit code $exitCode."
    Assert-Uninstall (Test-Path -LiteralPath (Join-Path $otherStartupRoot $autostartName) -PathType Leaf) 'The autostart entry of another existing copy was removed.'

    # 3. Not ours, damaged or locked: every file stays byte for byte and the uninstall still succeeds.
    $foreignAutostart = "-- Startup script written by the user.`nfileIn @`"" + $entryScript + "`" quiet: true`n"
    Write-Fixture (Join-Path $startupRoot $autostartName) $foreignAutostart
    $foreignAntigravity = '{"mcpServers":{"max-ultra-mcp":{"command":"node","args":[' + $otherServer + ',"--stdio"]},"other":{"command":"keep"}}}'
    Write-Fixture $antigravityPath $foreignAntigravity
    Write-Fixture $t3CodePath '{ not json'
    Write-Fixture $openCodeHomePath $openCodeHomeOwned
    $lock = [IO.File]::Open($openCodeHomePath, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::None)
    try {
        $exitCode = Invoke-Uninstall @('-StartupScriptsPath', $startupRoot, '-UserProfilePath', $profileRoot, '-ConfigHomePath', $configHome) $profileRoot
    }
    finally { $lock.Dispose() }
    Assert-Uninstall ($exitCode -eq 0) "A failed cleanup failed the uninstall with exit code $exitCode."
    Assert-Uninstall ([IO.File]::ReadAllText((Join-Path $startupRoot $autostartName)) -ceq $foreignAutostart) 'A startup script without the product line was changed.'
    Assert-Uninstall ([IO.File]::ReadAllText($antigravityPath) -ceq $foreignAntigravity) 'An entry that starts another copy was changed.'
    Assert-Uninstall ([IO.File]::ReadAllText($t3CodePath) -ceq '{ not json') 'Damaged T3 Code settings were changed.'
    Assert-Uninstall ([IO.File]::ReadAllText($openCodeHomePath) -ceq $openCodeHomeOwned) 'Locked OpenCode settings were changed.'

    # 4. The hook passes only the startup folder: the profile and configuration home come from the environment. An
    #    entry whose target no longer exists is stale and goes; the unlocked OpenCode file is cleaned now.
    Remove-Item -LiteralPath $otherEntryScript -Force
    $exitCode = Invoke-Uninstall @('-StartupScriptsPath', $otherStartupRoot) $profileRoot
    Assert-Uninstall ($exitCode -eq 0) "Cleanup with defaults failed with exit code $exitCode."
    Assert-Uninstall (-not (Test-Path -LiteralPath (Join-Path $otherStartupRoot $autostartName))) 'A stale autostart entry was left behind.'
    Assert-Uninstall ([IO.File]::ReadAllText($openCodeHomePath) -ceq $openCodeHomeExpected) 'OpenCode settings from the environment location were not cleaned.'
    Assert-Uninstall ([IO.File]::ReadAllText($antigravityPath) -ceq $foreignAntigravity) 'A second run changed an entry that starts another copy.'
    Write-Output 'MaxPkg uninstall cleanup tests passed: owned autostart entry and Antigravity, T3 Code and OpenCode entries removed with their neighbours intact; foreign, damaged, locked and missing files left alone (stand-in package, profile and startup folder).'
}
finally {
    Remove-Item -LiteralPath $fixtureRoot -Recurse -Force -ErrorAction SilentlyContinue
}
