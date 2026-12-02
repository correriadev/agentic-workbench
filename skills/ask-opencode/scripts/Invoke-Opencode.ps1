<#
.SYNOPSIS
    High-performance wrapper with a strictly controlled lifecycle for the OpenCode CLI.

.DESCRIPTION
    Starts the 'opencode serve --port 4096' daemon on demand in the background,
    creates an isolated session, runs the prompt with the requested model and variant (reasoning effort),
    extracts the clean response text, and ensures immediate termination of all OpenCode processes
    after execution.

.PARAMETER Prompt
    Text instruction for OpenCode.

.PARAMETER Model
    Model identifier (e.g., 'glm-5.3-flash', 'gpt-6-luna', 'qwen3.8-flash', 'big-pickle').
    Supports combined 'model/variant' notation (e.g., 'gpt-6-luna/xhigh' or 'glm-5.3-flash/max').

.PARAMETER Variant
    Reasoning effort or variant:
    'none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max', 'thinking'.

.PARAMETER Agent
    OpenCode agent to use (default: 'build'). Examples: 'build', 'explore', 'software-architect'.

.PARAMETER Port
    OpenCode server port (default: 4096).

.PARAMETER AutoKill
    Ensure OpenCode processes are terminated after the response (default: $true).

.PARAMETER KillOnly
    Only terminate any residual OpenCode processes on the system immediately.
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0, Mandatory = $false)]
    [string]$Prompt,

    [Parameter(Position = 1)]
    [string]$Model = 'glm-5.3',

    [Parameter(Position = 2)]
    [string]$Variant,

    [Parameter()]
    [string]$Agent = 'build',

    [Parameter()]
    [int]$Port = 4096,

    [Parameter()]
    [bool]$AutoKill = $true,

    [Parameter()]
    [switch]$KillOnly
)

$ErrorActionPreference = 'Stop'

function Stop-OpenCodeProcesses {
    [CmdletBinding()]
    param()
    # Terminate with Stop-Process and reinforce with taskkill /F on Windows
    try {
        Get-Process -Name "*opencode*" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    } catch {}
    try {
        & taskkill.exe /F /IM "opencode.exe" /T 2>$null | Out-Null
    } catch {}
}

# If only terminating residual processes
if ($KillOnly) {
    Stop-OpenCodeProcesses
    return "All OpenCode processes were terminated successfully."
}

if ([string]::IsNullOrWhiteSpace($Prompt)) {
    throw "The -Prompt parameter is required when -KillOnly is not specified."
}

# Normalize combined Model and Variant (e.g., gpt-6-luna/xhigh or opencode-go/gpt-6-luna/xhigh)
if ($Model -match '^(.*?)/([^/]+)$' -and -not $Variant) {
    $firstPart = $Matches[1]
    $secondPart = $Matches[2]
    if ($secondPart.ToLower() -in @('none', 'minimal', 'minimo', 'mínimo', 'low', 'baixo', 'medium', 'medio', 'médio', 'high', 'alto', 'xhigh', 'extra-high', 'max', 'maximo', 'máximo', 'thinking')) {
        $Model = $firstPart
        $Variant = $secondPart
    }
}

if (-not $Variant) { $Variant = 'high' }

# Normalize Variant (reasoning effort)
if ($Variant) {
    $cleanVariant = $Variant.ToLower().Trim()
    switch ($cleanVariant) {
        { $_ -in @('none', 'nenhum', 'zero', 'off') } { $Variant = 'none' }
        { $_ -in @('minimal', 'minimo', 'mínimo', 'min') } { $Variant = 'minimal' }
        { $_ -in @('low', 'baixo') } { $Variant = 'low' }
        { $_ -in @('medium', 'medio', 'médio', 'med') } { $Variant = 'medium' }
        { $_ -in @('high', 'alto') } { $Variant = 'high' }
        { $_ -in @('xhigh', 'extra-high', 'extra_high', 'extra-alto', 'extra_alto', 'extra') } { $Variant = 'xhigh' }
        { $_ -in @('max', 'maximo', 'máximo', 'maximum') } { $Variant = 'max' }
        { $_ -in @('thinking') } { $Variant = 'thinking' }
        default { $Variant = $cleanVariant }
    }
}

# Map providerID and modelID
$providerID = 'opencode-go'
$modelID = $Model

if ($Model -match '^([^/]+)/(.+)$') {
    $providerID = $Matches[1]
    $modelID = $Matches[2]
} else {
    $freeModels = @(
        'big-pickle', 'exo-free', 'fledge-alpha-free', 'ling-3.0-flash-fin-free',
        'ling-3.1-flash-free', 'longcat-2.5-preview-free', 'mimo-v2.6-flash-free',
        'muse-spark-1.3-contributor-free', 'nemotron-3.5-lightning-free',
        'nemotron-3-ultra-free', 'space-bunny-free'
    )
    if ($modelID -in $freeModels) {
        $providerID = 'opencode'
    } else {
        $providerID = 'opencode-go'
    }
}

$baseUrl = "http://127.0.0.1:$Port"

# Start the headless server if necessary
$serverRunning = $false
try {
    $null = Invoke-RestMethod -Uri "$baseUrl/session" -Method Get -TimeoutSec 1 -ErrorAction Stop
    $serverRunning = $true
} catch {
    $serverRunning = $false
}

if (-not $serverRunning) {
    $opencodeCmd = Get-Command opencode -ErrorAction SilentlyContinue
    if (-not $opencodeCmd) {
        throw "The 'opencode' command was not found in the system PATH."
    }
    
    Start-Process -FilePath "opencode.cmd" -ArgumentList "serve --port $Port" -WindowStyle Hidden
    
    $retries = 15
    while ($retries -gt 0) {
        Start-Sleep -Milliseconds 400
        try {
            $null = Invoke-RestMethod -Uri "$baseUrl/session" -Method Get -TimeoutSec 1 -ErrorAction Stop
            $serverRunning = $true
            break
        } catch {
            $retries--
        }
    }
    if (-not $serverRunning) {
        throw "Could not connect to the opencode serve server on port $Port."
    }
}

# Create an ephemeral session
$session = Invoke-RestMethod -Uri "$baseUrl/session" -Method Post -ContentType "application/json" -Body '{}' -TimeoutSec 10
$sessionId = $session.id

try {
    $modelObj = @{
        modelID = $modelID
        providerID = $providerID
    }
    if ($Variant) {
        $modelObj['variant'] = $Variant
    }

    $bodyObj = @{
        agent = $Agent
        model = $modelObj
        parts = @(
            @{
                type = "text"
                text = $Prompt
            }
        )
    }

    $jsonBody = $bodyObj | ConvertTo-Json -Depth 5

    # Send the message and capture the response
    $postResponse = Invoke-RestMethod -Uri "$baseUrl/session/$sessionId/message" -Method Post -ContentType "application/json" -Body $jsonBody -TimeoutSec 600

    if ($postResponse -and $postResponse.parts) {
        $textParts = $postResponse.parts | Where-Object { $_.type -eq 'text' } | ForEach-Object { $_.text }
        if ($textParts) {
            return ($textParts -join "`n").Trim()
        }
    }

    # Poll in case the response is asynchronous
    $pollAttempts = 20
    while ($pollAttempts -gt 0) {
        Start-Sleep -Milliseconds 800
        $messages = Invoke-RestMethod -Uri "$baseUrl/session/$sessionId/message" -Method Get -TimeoutSec 10
        $lastAssistantMsg = $messages | Where-Object { $_.role -eq 'assistant' } | Select-Object -Last 1
        if ($lastAssistantMsg -and $lastAssistantMsg.parts) {
            $textParts = $lastAssistantMsg.parts | Where-Object { $_.type -eq 'text' } | ForEach-Object { $_.text }
            if ($textParts) {
                return ($textParts -join "`n").Trim()
            }
        }
        $pollAttempts--
    }

    throw "OpenCode returned no text response within the time limit."
}
finally {
    # Clean up the temporary session
    try {
        $null = Invoke-RestMethod -Uri "$baseUrl/session/$sessionId" -Method Delete -TimeoutSec 3 -ErrorAction SilentlyContinue
    } catch {}

    # Ensure the OpenCode process is terminated
    if ($AutoKill) {
        Stop-OpenCodeProcesses
    }
}
