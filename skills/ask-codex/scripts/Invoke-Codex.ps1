<#
.SYNOPSIS
    Robust wrapper for invoking codex-cli transparently and non-interactively on Windows/PowerShell.

.DESCRIPTION
    Handles input pipes, Git repository checks, temporary files (-o),
    sandbox modes (read-only, workspace-write, worktree), model selection, and reasoning effort.

.PARAMETER Prompt
    Text instruction for Codex (required for execution modes).

.PARAMETER Mode
    Operating mode:
      - 'ReadOnly' (default): Strict read-only mode for consultations, explanations, and audits.
      - 'WorktreeWrite': Implements changes in an isolated temporary Git worktree.
      - 'WorkspaceWrite': Modifies the current working tree directly with automatic approval.
      - 'Review': Runs 'codex review' against uncommitted changes or a base.

.PARAMETER Model
    Specific model to use (e.g., 'gpt-6.1-sol', 'gpt-6-luna', 'o3').
    Supports combined model/effort notation: 'gpt-6-luna/extra-high' ou 'gpt-6-luna/xhigh'.

.PARAMETER ReasoningEffort
    Reasoning effort level: 'none', 'minimal', 'low', 'medium', 'high', 'xhigh' (or 'extra-high'), 'max'.

.PARAMETER OutputSchema
    Path to a JSON Schema file to require deterministic structured output.

.PARAMETER ReviewTarget
    Review command target (default: '--uncommitted').

.PARAMETER Ephemeral
    Do not persist the Codex chat session/history (default: $true).

.PARAMETER OutputFile
    Custom output path. If omitted, uses a temporary file and returns its contents.
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0, Mandatory = $false)]
    [string]$Prompt,

    [Parameter(Position = 1)]
    [ValidateSet('ReadOnly', 'WorktreeWrite', 'WorkspaceWrite', 'Review')]
    [string]$Mode = 'ReadOnly',

    [Parameter()]
    [string]$Model = 'gpt-6.1-sol',

    [Parameter()]
    [string]$ReasoningEffort,

    [Parameter()]
    [string]$OutputSchema,

    [Parameter()]
    [string]$ReviewTarget = '--uncommitted',

    [Parameter()]
    [switch]$Ephemeral = $true,

    [Parameter()]
    [string]$OutputFile
)

$ErrorActionPreference = 'Stop'

# Locate the Codex binary
$codexCmd = Get-Command codex -ErrorAction SilentlyContinue
if (-not $codexCmd) {
    throw "The 'codex' executable was not found in the system PATH."
}

# Support combined 'model/effort' notation (e.g., gpt-6-luna/extra-high)
if ($Model -match '^([^/]+)/([^/]+)$') {
    $Model = $Matches[1]
    if (-not $ReasoningEffort) {
        $ReasoningEffort = $Matches[2]
    }
}

# Normalize reasoning effort (English and Portuguese aliases to native OpenAI enums)
if ($ReasoningEffort) {
    $cleanEffort = $ReasoningEffort.ToLower().Trim()
    switch ($cleanEffort) {
        { $_ -in @('none', 'nenhum', 'zero', 'off') } { $ReasoningEffort = 'none' }
        { $_ -in @('minimal', 'minimo', 'mínimo', 'min') } { $ReasoningEffort = 'minimal' }
        { $_ -in @('low', 'baixo') } { $ReasoningEffort = 'low' }
        { $_ -in @('medium', 'medio', 'médio', 'med') } { $ReasoningEffort = 'medium' }
        { $_ -in @('high', 'alto') } { $ReasoningEffort = 'high' }
        { $_ -in @('xhigh', 'extra-high', 'extra_high', 'extra-alto', 'extra_alto', 'extra') } { $ReasoningEffort = 'xhigh' }
        { $_ -in @('max', 'maximo', 'máximo', 'maximum') } { $ReasoningEffort = 'max' }
        default { $ReasoningEffort = $cleanEffort }
    }
}

if (-not $ReasoningEffort) { $ReasoningEffort = 'low' }

# Check whether we are inside a Git repository
$isGitRepo = $false
try {
    $gitStatus = & git rev-parse --is-inside-work-tree 2>$null
    if ($LASTEXITCODE -eq 0 -and $gitStatus -eq 'true') {
        $isGitRepo = $true
    }
} catch {
    $isGitRepo = $false
}

# Manage the temporary output file
$tempFileCreated = $false
if (-not $OutputFile) {
    $OutputFile = [System.IO.Path]::GetTempFileName()
    $tempFileCreated = $true
}

try {
    if ($Mode -eq 'Review') {
        if (-not $isGitRepo) {
            throw "The 'Review' mode requires the current directory to be a valid Git repository."
        }
        $argsList = @('review')
        $argsList += @('-c', "model=`"$Model`"", '-c', "model_reasoning_effort=`"$ReasoningEffort`"")
        if ($ReviewTarget) {
            $argsList += $ReviewTarget
        }
        
        $prevEAP = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            $output = $null | & $codexCmd.Source @argsList 2>&1
            return ($output -join "`n")
        } finally {
            $ErrorActionPreference = $prevEAP
        }
    }

    if ([string]::IsNullOrWhiteSpace($Prompt)) {
        throw "The -Prompt parameter is required for mode '$Mode'."
    }

    $argsList = @('exec')

    switch ($Mode) {
        'ReadOnly' {
            $argsList += @('--sandbox', 'read-only')
        }
        'WorktreeWrite' {
            if (-not $isGitRepo) {
                throw "The 'WorktreeWrite' mode requires the current directory to be a valid Git repository."
            }
            $argsList += @('--worktree', '--approve-for-me')
        }
        'WorkspaceWrite' {
            $argsList += @('--approve-for-me')
        }
    }

    # Outside a Git repository, skip the check unless using a worktree
    if (-not $isGitRepo -and $Mode -ne 'WorktreeWrite') {
        $argsList += '--skip-git-repo-check'
    }

    if ($Ephemeral) {
        $argsList += '--ephemeral'
    }

    # Model and reasoning configuration
    if ($Model) {
        $argsList += @('-c', "model=`"$Model`"")
    }

    if ($ReasoningEffort) {
        $argsList += @('-c', "model_reasoning_effort=`"$ReasoningEffort`"")
    }

    if ($OutputSchema -and (Test-Path $OutputSchema)) {
        $argsList += @('--output-schema', (Resolve-Path $OutputSchema).Path)
    }

    $argsList += @('-o', $OutputFile)
    $argsList += '-' # Pass instructions via stdin to avoid truncation and hangs

    $prevEAP = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $Prompt | & $codexCmd.Source @argsList | Out-Null
    } finally {
        $ErrorActionPreference = $prevEAP
    }

    if (Test-Path $OutputFile) {
        $content = Get-Content -Path $OutputFile -Raw -Encoding UTF8
        if ($content) {
            return $content.Trim()
        } else {
            return ""
        }
    } else {
        throw "Codex did not produce the expected output file: $OutputFile"
    }
}
finally {
    if ($tempFileCreated -and (Test-Path $OutputFile)) {
        Remove-Item -Path $OutputFile -Force -ErrorAction SilentlyContinue
    }
}
