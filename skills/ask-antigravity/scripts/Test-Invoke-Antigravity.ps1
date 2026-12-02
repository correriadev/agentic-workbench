# Offline contract checks: no authentication, network requests, or model usage.
$ErrorActionPreference = 'Stop'
$wrapper = Join-Path $PSScriptRoot 'Invoke-Antigravity.ps1'
$originalLocation = (Get-Location).Path
$global:askAntigravityTestExit = 0
$global:askAntigravityTestResult = '{"status":"SUCCESS","response":"análise válida"}'
function global:agy {
    $global:askAntigravityTestArgs = @($args)
    $global:LASTEXITCODE = $global:askAntigravityTestExit
    $global:askAntigravityTestResult
}
function Assert($Condition, $Message) {
    if (-not $Condition) { throw $Message }
}
function Assert-Fails([scriptblock]$Action) {
    $failed = $false
    try { & $Action | Out-Null } catch { $failed = $true }
    Assert $failed 'Expected a failure.'
}
$schema = [System.IO.Path]::GetTempFileName()
$output = [System.IO.Path]::GetTempFileName()
try {
    $answer = & $wrapper -Prompt 'Revise "ação".' -Mode Review -Model 'example/extra-high'
    Assert ($answer -eq 'análise válida') 'Response changed.'
    Assert ($global:askAntigravityTestArgs -contains 'plan') 'Review must use plan.'
    Assert ($global:askAntigravityTestArgs -contains 'xhigh') 'Incorrect effort alias.'
    Assert ($global:askAntigravityTestArgs -contains '--sandbox') 'Sandbox missing.'
    Assert ($global:askAntigravityTestArgs -notcontains '--dangerously-skip-permissions') 'Permissions elevated.'
    & $wrapper -Prompt 'Fix it.' -Mode WorkspaceWrite -Model 'example/high' -ReasoningEffort low | Out-Null
    Assert ($global:askAntigravityTestArgs -contains 'accept-edits') 'Incorrect write mode.'
    Assert ($global:askAntigravityTestArgs -contains 'low') 'Explicit effort must take precedence.'
    Set-Content -LiteralPath $schema -Value '{"type":"object"}' -Encoding UTF8
    $global:askAntigravityTestResult = '{"status":"SUCCESS","structured_output":{"ok":true}}'
    & $wrapper -Prompt 'Extract.' -OutputSchema $schema -OutputFile $output | Out-Null
    Assert ((Get-Content -LiteralPath $output -Raw | ConvertFrom-Json).ok) 'Invalid structured output.'
    $global:askAntigravityTestResult = '{"status":"WAITING","error":"permission denied"}'
    Assert-Fails { & $wrapper -Prompt 'Analyze.' }
    $global:askAntigravityTestExit = 1
    Assert-Fails { & $wrapper -Prompt 'Analyze.' }
    $global:askAntigravityTestExit = 0
    $global:askAntigravityTestResult = 'not json'
    Assert-Fails { & $wrapper -Prompt 'Analyze.' }
    Assert-Fails { & $wrapper -Prompt 'Analyze.' -ReasoningEffort none }
    Assert ((Get-Location).Path -eq $originalLocation) 'Directory not restored.'
    'Offline checks passed.'
} finally {
    Remove-Item -LiteralPath $schema, $output -Force
    Remove-Item Function:\agy
    Remove-Variable -Scope Global -Name askAntigravityTestArgs, askAntigravityTestExit, askAntigravityTestResult
}
