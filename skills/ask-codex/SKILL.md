---
name: ask-codex
description: Delegate tasks, consultations, code reviews, or isolated implementations to the local OpenAI Codex CLI (codex-cli) transparently on behalf of the user. Automatically determines the optimal execution profile (read-only, review, worktree isolation, or structured extraction) and handles all Windows/PowerShell CLI nuances.
---

# Ask Codex (`ask-codex`)

## Project context

When this skill needs context for an existing project, first check for its
`.project-mapper/graph.sqlite`. With a compatible installed
`project_mapper.py`, query from the project root using
`python "<mapper>" . --offline` followed by `coverage --summary`,
`search "<term>"`, `node <key>`, `open <id>`, or
`trace <key> --direction both --depth 2` as needed. Check graph identity,
snapshot, coverage and gaps; reopen decisive current sources. A map is a lead,
not proof of runtime behavior or permission to write. If the map or compatible
CLI is absent, unreadable or incomplete, consult `docs/README.md` and its
index, then relevant source and tests; if unavailable, use the root README,
manifests and source. Report material gaps. Do not create or update the map
unless requested; preserve this skill's scope and any supplied exact paths.

This skill enables Antigravity to orchestrate and delegate tasks to the locally installed **OpenAI Codex CLI (`codex-cli`)** on Windows.

The fundamental premise of this skill is **full transparency for the user**:
* The user need not know terminal commands, flags (`--sandbox`, `--worktree`, `--approve-for-me`, `-c model=...`), PowerShell pipes, or temporary files.
* The user makes natural-language requests (e.g., *"Ask Codex what it thinks of this function"*, *"Ask Codex to review my changes using gpt-6-luna/extra-high"*, *"Have Codex refactor this routine in isolation"*).
* Antigravity interprets intent, identifies the requested model and reasoning effort, selects the appropriate execution profile, manages the background call, and delivers a clear, consolidated, actionable response.

---

## 1. Intent Interpretation and Routing Matrix

When the user requests interaction with Codex, analyze the intent and select the corresponding execution profile:

| User Intent | Example Request | Execution Profile | CLI Mechanics |
| :--- | :--- | :--- | :--- |
| **Consultation / Opinion / Analysis** | *"Ask Codex whether this logic has flaws"*, *"What does Codex think of..."* | **ReadOnly** | `--sandbox read-only --ephemeral` |
| **Code Review** | *"Ask Codex to review my diff"*, *"Have Codex audit the uncommitted files"* | **Review** | `codex review --uncommitted` |
| **Experimental Implementation / Refactoring** | *"Ask Codex to implement function X in isolation"*, *"Have Codex refactor this"* | **WorktreeWrite** (Isolated) | `--worktree --sandbox workspace-write --approve-for-me` |
| **Direct Change (Authorized)** | *"Ask Codex to apply the fix directly to the code"* | **WorkspaceWrite** | `--sandbox workspace-write --approve-for-me` |
| **Structured Diagnosis** | *"Ask Codex for a JSON vulnerability report"* | **Structured JSON** | `--output-schema <schema.json> -o <out.json>` |

---

## 2. Model and Reasoning Effort Selection

The user may specify which model or reasoning profile Codex should use for the task.

### Environment Defaults
* **Default model:** `gpt-6.1-sol`, passed explicitly by the helper.
* **Default reasoning effort:** `low`.

### Available Models
* `gpt-6.1-sol` (default)
* `gpt-6-luna`
* `gpt-5.6-sol`
* Other models supported by the user’s OpenAI account (e.g., `o3`).

### Reasoning Effort Levels (`reasoning.effort`)
Codex and the OpenAI API support seven native levels. The skill automatically maps and normalizes English and Portuguese aliases:

| Native Level (OpenAI/Codex) | Description | Accepted Invocation Aliases |
| :--- | :--- | :--- |
| `none` | Disables extended reasoning | `none`, `nenhum`, `zero`, `off` |
| `minimal` | Minimal reasoning for a quick response | `minimal`, `minimo`, `mínimo`, `min` |
| `low` *(Current default)* | Light reasoning (the helper’s explicit default) | `low`, `baixo` |
| `medium` | Balanced reasoning | `medium`, `medio`, `médio`, `med` |
| `high` | Deep reasoning for complex problems | `high`, `alto` |
| `xhigh` | Extra-high reasoning for high-precision tasks | `xhigh`, `extra-high`, `extra_high`, `extra-alto`, `extra_alto`, `extra` |
| `max` | Maximum effort allowed by the model | `max`, `maximo`, `máximo`, `maximum` |

### Combined Notation in Natural Language
The user can request the `model/effort` format directly:
* *"Ask Codex using `gpt-6-luna/extra-high`..."*
* *"Consult Codex using `o3/high`..."*

---

## 3. Windows / PowerShell Details

> [!IMPORTANT]
> **Stdin rule:** In PowerShell, `codex exec` blocks the terminal waiting for EOF if invoked without a pipe or input redirection. **Never** invoke `codex exec` without closing stdin.

### Invocation

Always use one of the following approaches:

### Option A: Bundled Helper Script (Recommended)
The skill includes [scripts/Invoke-Codex.ps1](scripts/Invoke-Codex.ps1). In the examples, `$skillRoot` is the path to this skill directory:

```powershell
# Read-only consultation with the default model
powershell -ExecutionPolicy Bypass -File "$skillRoot\scripts\Invoke-Codex.ps1" `
  -Prompt "Analyze whether calculateTax has unhandled edge cases" `
  -Mode ReadOnly

# Consultation with a specific model and reasoning effort (combined notation)
powershell -ExecutionPolicy Bypass -File "$skillRoot\scripts\Invoke-Codex.ps1" `
  -Prompt "Analyze the cyclomatic complexity of this routine" `
  -Model "gpt-6-luna/extra-high" `
  -Mode ReadOnly

# Review uncommitted code
powershell -ExecutionPolicy Bypass -File "$skillRoot\scripts\Invoke-Codex.ps1" `
  -Mode Review `
  -ReviewTarget "--uncommitted"

# Implementation in a disposable Git worktree (does not affect the active branch)
powershell -ExecutionPolicy Bypass -File "$skillRoot\scripts\Invoke-Codex.ps1" `
  -Prompt "Add input validation and create unit tests for the Auth module" `
  -Model "gpt-6-luna" `
  -ReasoningEffort "xhigh" `
  -Mode WorktreeWrite
```

### Option B: Direct One-Liner Invocation
When invoking directly with a PowerShell command:

```powershell
$tmp = [System.IO.Path]::GetTempFileName(); `
"Your question here" | codex exec --skip-git-repo-check --sandbox read-only --ephemeral -c model="gpt-6-luna" -c model_reasoning_effort="xhigh" -o $tmp - 2>$null; `
Get-Content $tmp -Raw -Encoding UTF8; `
Remove-Item $tmp -Force
```

---

## 4. Approach and Result Presentation

When returning the response to the user:

1. **Synthesis:** Do not expose raw terminal logs, Codex traces, or subprocess metadata unless relevant. Present Codex’s analysis or assessment clearly, mentioning the model if customized.
2. **Sparring Partner / Cross-Validation:** Since Codex (GPT) and you (Gemini) are different models, add value by stating whether you agree or identified an additional point Codex missed.
3. **Worktree Management (if applicable):**
   * If Codex generated code in a worktree (`WorktreeWrite`), tell the user what was produced.
   * Inspect the generated worktree diff before suggesting integration into the working branch.
   * Ask whether the user wants to approve the merge or discard the experiment.
