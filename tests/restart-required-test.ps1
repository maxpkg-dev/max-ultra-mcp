# Verifies that "Restart required" is reported only for the AI client that still runs an outdated stdio server, using synthetic process lists.
# Copyright (c) 2026 Lukianenko Vasyl
# Project website: https://3dground.net
# Developed by Lukianenko Vasyl

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
function Assert-Restart([bool]$Condition, [string]$Message) { if (-not $Condition) { throw $Message } }
$repositoryRoot = Split-Path -Parent $PSScriptRoot
$tokens = $null; $errors = $null
$ast = [Management.Automation.Language.Parser]::ParseFile((Join-Path $repositoryRoot 'scripts\agent-integration.ps1'), [ref]$tokens, [ref]$errors)
Assert-Restart ($errors.Count -eq 0) 'Integration helper syntax failed.'
foreach ($definition in $ast.FindAll({param($entry) $entry -is [Management.Automation.Language.FunctionDefinitionAst]}, $false)) { . ([scriptblock]::Create($definition.Extent.Text)) }

$fixtureRoot = Join-Path ([IO.Path]::GetTempPath()) ('max-ultra-restart-test-' + [Guid]::NewGuid().ToString('N'))
try {
    [void][IO.Directory]::CreateDirectory($fixtureRoot)
    $serverPath = Join-Path $fixtureRoot 'core\server.js'
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $serverPath))
    [IO.File]::WriteAllText($serverPath, '// synthetic server')
    $serverTime = [DateTime]::Now.AddHours(-1)
    (Get-Item -LiteralPath $serverPath).LastWriteTime = $serverTime
    $old = $serverTime.AddHours(-2)
    $new = $serverTime.AddMinutes(10)
    function New-Process([int]$Id, [int]$ParentId, [string]$Name, [DateTime]$Started, [string]$CommandLine = '') {
        return [pscustomobject]@{ ProcessId = $Id; ParentProcessId = $ParentId; Name = $Name; CreationDate = $Started; CommandLine = $CommandLine }
    }
    $stdio = '"node.exe" "' + $serverPath + '" --stdio'
    $daemon = '"node.exe" "' + $serverPath + '" --daemon --port 47635'
    function Test-Clients($Processes) {
        $script:syntheticProcesses = $Processes
        $script:outdatedStdioHostOwners = $null
        $openai = Test-StdioHostRestartRequired 'openai'
        $claude = Test-StdioHostRestartRequired 'claudeCode'
        return "openai=$openai claudeCode=$claude"
    }
    function Get-CimInstance { return $script:syntheticProcesses }

    $codexApp = New-Process 100 4 'Codex.exe' $old.AddMinutes(-5)
    $codexCli = New-Process 101 100 'codex.exe' $old.AddMinutes(-4)
    $claudeApp = New-Process 200 4 'claude.exe' $old.AddMinutes(-5)
    $shell = New-Process 201 200 'cmd.exe' $old.AddMinutes(-4)

    # The case from the AI Client Setup window: Codex keeps a server from before the update, Claude Code already runs the new one.
    $result = Test-Clients @($codexApp, $codexCli, (New-Process 102 101 'node.exe' $old $stdio), $claudeApp, $shell, (New-Process 202 201 'node.exe' $new $stdio))
    Assert-Restart ($result -eq 'openai=True claudeCode=False') "Outdated Codex server marked the wrong clients: $result"

    $result = Test-Clients @($codexApp, $codexCli, (New-Process 102 101 'node.exe' $new $stdio), $claudeApp, $shell, (New-Process 202 201 'node.exe' $old $stdio))
    Assert-Restart ($result -eq 'openai=False claudeCode=True') "Outdated Claude Code server marked the wrong clients: $result"

    $result = Test-Clients @($codexApp, $codexCli, (New-Process 102 101 'node.exe' $new $stdio), $claudeApp, $shell, (New-Process 202 201 'node.exe' $new $stdio))
    Assert-Restart ($result -eq 'openai=False claudeCode=False') "Current servers asked for a restart: $result"

    # Local-model clients are told apart from Codex and Claude Code.
    $openCodeCli = New-Process 600 4 'opencode.exe' $old.AddMinutes(-5)
    $t3App = New-Process 700 4 'T3 Code.exe' $old.AddMinutes(-5)
    $script:syntheticProcesses = @($openCodeCli, (New-Process 601 600 'node.exe' $old $stdio), $t3App, (New-Process 701 700 'node.exe' $new $stdio))
    $script:outdatedStdioHostOwners = $null
    $result = "openai=$(Test-StdioHostRestartRequired 'openai') opencode=$(Test-StdioHostRestartRequired 'opencode') t3code=$(Test-StdioHostRestartRequired 't3code')"
    Assert-Restart ($result -eq 'openai=False opencode=True t3code=False') "Outdated OpenCode server marked the wrong clients: $result"

    # The Max-owned daemon is not a client's stdio server.
    $result = Test-Clients @((New-Process 300 4 '3dsmax.exe' $old.AddMinutes(-5)), (New-Process 301 300 'node.exe' $old $daemon))
    Assert-Restart ($result -eq 'openai=False claudeCode=False') "The Max daemon asked a client to restart: $result"

    # A server whose client cannot be identified still asks every client to restart, as before.
    $result = Test-Clients @((New-Process 400 999 'node.exe' $old $stdio))
    Assert-Restart ($result -eq 'openai=True claudeCode=True') "Orphan outdated server was ignored: $result"

    # A reused process id that started after the server is not its parent.
    $result = Test-Clients @((New-Process 500 4 'codex.exe' $new.AddMinutes(30)), (New-Process 501 500 'node.exe' $old $stdio))
    Assert-Restart ($result -eq 'openai=True claudeCode=True') "Reused parent id was taken as the owner: $result"

    # The process list is read once per helper run.
    $script:cimCalls = 0
    function Get-CimInstance { $script:cimCalls++; return $script:syntheticProcesses }
    $script:outdatedStdioHostOwners = $null
    [void](Test-StdioHostRestartRequired 'openai'); [void](Test-StdioHostRestartRequired 'claudeCode')
    Assert-Restart ($script:cimCalls -eq 1) "Process list was read $($script:cimCalls) times."
    Write-Output 'Restart-required checks passed.'
}
finally {
    Remove-Item -LiteralPath $fixtureRoot -Recurse -Force -ErrorAction SilentlyContinue
}
