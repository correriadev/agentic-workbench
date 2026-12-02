---
name: ask-opencode
description: Delegate tasks, consultations, or second-opinion reviews to the local OpenCode AI CLI transparently on behalf of the user. Automatically launches the headless daemon under the hood, manages sessions, selects models and reasoning efforts, extracts clean responses, and guarantees complete process termination after execution.
---

# Ask OpenCode (`ask-opencode`)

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

This skill enables Antigravity to delegate consultations, tasks, and analyses to the locally installed **OpenCode AI CLI** on Windows.

The fundamental premise is **full transparency for the user with a strictly controlled lifecycle**:
* The user makes natural-language requests (e.g., *"Ask OpenCode using gpt-6-luna/xhigh..."*, *"Ask OpenCode using deepseek-v4-pro..."*, *"What does OpenCode think of this function?"*).
* Antigravity manages communication through a high-performance local headless API, eliminating common Windows terminal hangs.
* **Lifecycle guarantee:** The OpenCode process starts on demand and **must be terminated after each use** (or batch of queries), ensuring no daemon runs indefinitely in the background.

---

## 1. Complete Model and Reasoning Effort Catalog

Without an explicit choice, the helper uses `glm-5.3` with `high` effort. For `glm-5.3`, `opencode-go` accepts only `low`, `high`, and `max`; `medium` is unsupported. Explicit overrides take precedence.

OpenCode in this environment is connected to the **`opencode-go`** and **`opencode`** (free) providers. Below is the full catalog of available models and their supported reasoning variants:

### Models from Provider `opencode-go`

| Model (`modelID`) | Display Name | Supported Reasoning Efforts (`variant`) |
| :--- | :--- | :--- |
| **`gpt-6-luna`** | GPT-6 Luna | `none`, `low`, `medium`, `high`, `xhigh`, `max` |
| **`gpt-5.6-luna`** | GPT-5.6 Luna | `none`, `low`, `medium`, `high`, `xhigh`, `max` |
| **`glm-5.3`** | GLM-5.3 | `low`, `high`, `max` |
| **`glm-5.3-flash`** | GLM-5.3-Flash | `low`, `high`, `max` |
| **`glm-5.2`** | GLM-5.2 | `high`, `max` |
| **`claude-haiku-5-5`** | Claude Haiku 5.5 | `low`, `medium`, `high`, `xhigh`, `max` |
| **`deepseek-v4-pro`** | DeepSeek V4 Pro (New) | `high`, `max` |
| **`deepseek-v4.1-flash`** | DeepSeek V4.1 Flash | `low`, `high`, `max` |
| **`deepseek-v4-flash`** | DeepSeek V4 Flash | `low`, `high`, `max` |
| **`deepseek-v4-flash-vision-exp`** | DeepSeek V4 Flash Vision | `low`, `high`, `max` |
| **`grok-4.7`** | Grok 4.7 | `low`, `medium`, `high`, `xhigh` |
| **`grok-4.6`** | Grok 4.6 | `low`, `medium`, `high`, `xhigh` |
| **`qwen3.8-max`** | Qwen3.8 Max | `low`, `medium`, `xhigh` |
| **`qwen3.8-flash`** | Qwen3.8 Flash | `low`, `medium`, `xhigh` |
| **`qwen3.7-plus`** | Qwen3.7 Plus | `high`, `max` |
| **`kimi-k3`** | Kimi K3 | `max` |
| **`kimi-k2.7-code`** | Kimi K2.7 Code | Default |
| **`minimax-m3`** | MiniMax-M3 | `none`, `thinking` |
| **`minimax-m2.7`** | MiniMax-M2.7 | Default |
| **`mimo-v2.6-pro`** | MiMo-V2.6-Pro | Default |
| **`mimo-v2.6-flash`** | MiMo-V2.6-Flash | Default |
| **`mimo-v2.5-pro`** | MiMo V2.5 Pro | Default |
| **`mimo-v2.5`** | MiMo V2.5 | Default |
| **`hy4-preview`** | Hy4 preview | `none`, `high` |
| **`hy3`** | Hy3 | `none`, `low`, `high` |
| **`longcat-2.0`** | LongCat-2.0 | `low`, `medium`, `high` |
| **`longcat-2.5-preview-free`**| LongCat 2.5 Preview | `low`, `medium`, `high` |
| **`muse-spark-1.3-contributor`** | Muse Spark 1.3 | `minimal`, `low`, `medium`, `high`, `xhigh` |
| **`muse-spark-1.2-contributor`** | Muse Spark 1.2 | `minimal`, `low`, `medium`, `high`, `xhigh` |
| **`space-bunny`** | Space Bunny | `low`, `medium`, `high`, `xhigh`, `max` |

### Free Models (`opencode`)

| Model (`modelID`) | Display Name | Supported Reasoning Efforts (`variant`) |
| :--- | :--- | :--- |
| **`big-pickle`** | Big Pickle | Default |
| **`exo-free`** | Exo Free | `high` |
| **`fledge-alpha-free`** | Fledge Alpha Free | `low`, `high`, `max` |
| **`ling-3.1-flash-free`** | Ling 3.1 Flash Free | `low`, `medium`, `high` |
| **`ling-3.0-flash-fin-free`** | Ling 3.0 Flash Fin Free | `low`, `medium`, `high` |
| **`longcat-2.5-preview-free`** | LongCat 2.5 Preview Free | `low`, `medium`, `high` |
| **`mimo-v2.6-flash-free`** | MiMo-V2.6-Flash Free | Default |
| **`muse-spark-1.3-contributor-free`** | Muse Spark 1.3 Free | `minimal`, `low`, `medium`, `high`, `xhigh` |
| **`nemotron-3.5-lightning-free`** | Nemotron 3.5 Lightning | Default |
| **`nemotron-3-ultra-free`** | Nemotron 3 Ultra Free | Default |
| **`space-bunny-free`** | Space Bunny Free | `low`, `medium`, `high`, `xhigh`, `max` |

---

## 2. Reasoning Effort Equivalence Table (PT / EN)

The skill automatically normalizes English and Portuguese terms:

| Native Variant | Accepted Invocation Aliases |
| :--- | :--- |
| `none` | `none`, `nenhum`, `zero`, `off` |
| `minimal` | `minimal`, `minimo`, `mínimo`, `min` |
| `low` | `low`, `baixo` |
| `medium` | `medium`, `medio`, `médio`, `med` |
| `high` | `high`, `alto` |
| `xhigh` | `xhigh`, `extra-high`, `extra_high`, `extra-alto`, `extra_alto`, `extra` |
| `max` | `max`, `maximo`, `máximo`, `maximum` |
| `thinking` | `thinking` |

---

## 3. Invocation and Process Control

The skill uses [scripts/Invoke-Opencode.ps1](scripts/Invoke-Opencode.ps1). In the examples, `$skillRoot` is the path to this skill directory.

### Example Call with AutoKill (Default Behavior)
```powershell
powershell -ExecutionPolicy Bypass -File "$skillRoot\scripts\Invoke-Opencode.ps1" `
  -Prompt "Explain the difference between a mutex and a semaphore" `
  -Model "gpt-6-luna/xhigh"
```

### Example with a Free Model
```powershell
powershell -ExecutionPolicy Bypass -File "$skillRoot\scripts\Invoke-Opencode.ps1" `
  -Prompt "Validate this regular expression" `
  -Model "big-pickle"
```

### Force Manual Cleanup of Residual Processes
If needed, the agent or user can immediately terminate any residual OpenCode processes at any time:
```powershell
powershell -ExecutionPolicy Bypass -File "$skillRoot\scripts\Invoke-Opencode.ps1" -KillOnly
```
