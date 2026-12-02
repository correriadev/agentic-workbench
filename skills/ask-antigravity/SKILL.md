---
name: ask-antigravity
description: Delegate consultations, code reviews, implementations, or structured reports to the locally installed Google Antigravity CLI (agy) on behalf of the user. Use when the user asks to consult or assign work to Antigravity.
---

# Ask Antigravity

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

Enables Codex or another agent to delegate tasks to the **Antigravity CLI (`agy`)** on Windows/PowerShell. Interpret the natural-language request, prepare context, and present a consolidated response; the user need not know flags or temporary files.

## Preparation

- Confirm `Get-Command agy` and consult `agy --help` before assuming flags are supported. Do not confuse the `agy` CLI with the `antigravity` editor launcher.
- Use existing authentication. If login is missing, report the blocker and direct the user to authenticate interactively with `agy`; do not copy credentials or install tools automatically.
- Run in the requested project directory. Each call receives its own context: include the objective, relevant files, acceptance criteria, and authorization limits. Do not send secrets.
- Use [scripts/Invoke-Antigravity.ps1](scripts/Invoke-Antigravity.ps1), resolving the path relative to this skill directory.

## Routing

| Request | Execution |
| --- | --- |
| Consultation, opinion, or analysis | `-Mode ReadOnly`: `--mode plan --sandbox` and an instruction not to modify files. |
| Code review | `-Mode Review`: the same planning mode; include the target, base, or diff in the prompt. Do not assume a `review` subcommand exists. |
| Isolated implementation | Create a Git worktree and run `-Mode WorkspaceWrite -WorkingDirectory <worktree>`. |
| Authorized direct change | `-Mode WorkspaceWrite -WorkingDirectory <project>`: `--mode accept-edits --sandbox`. |
| Structured report | Combine the appropriate mode with `-OutputSchema <schema.json>`; the helper returns serialized `structured_output`. |

`ReadOnly` expresses planning intent; it is not equivalent to the Codex `read-only` sandbox. `--sandbox` restricts commands, but should not be presented as a guarantee of absolute isolation. Preserve local permissions: do not use `--dangerously-skip-permissions`, YOLO, or global changes to bypass restrictions. Tools may be denied in headless mode even if the process succeeds; check stderr warnings and response completeness.

## Models and effort

Without an explicit choice, use `gemini-4-argon` with `low` effort. The helper passes these defaults explicitly. User overrides take precedence; check `agy models` for availability.

The helper accepts `-Model <slug>`, `-ReasoningEffort low|medium|high|xhigh|max`, and `-Model <slug>/extra-high` notation. Normalize `baixo`, `médio`, `alto`, `extra-high`, `extra-alto`, and `máximo`. A separate effort takes precedence over the suffix. Availability depends on the model and installed version; do not silently substitute a rejected choice.

## Examples

In the examples, `$skillRoot` is the absolute path to this skill directory.

```powershell
& "$skillRoot\scripts\Invoke-Antigravity.ps1" `
  -Prompt 'Analyze edge cases for calculateTax in src/tax.py.' `
  -Mode ReadOnly -WorkingDirectory 'C:\projects\app'

& "$skillRoot\scripts\Invoke-Antigravity.ps1" `
  -Prompt 'Review the uncommitted diff. Report bugs with file, line, and impact; do not edit files.' `
  -Mode Review -WorkingDirectory 'C:\projects\app' -ReasoningEffort high

& "$skillRoot\scripts\Invoke-Antigravity.ps1" `
  -Prompt 'List the Auth module risks using the provided schema.' `
  -OutputSchema 'C:\projects\risk.schema.json' -WorkingDirectory 'C:\projects\app'
```

The helper closes stdin, keeps stderr visible, validates the exit code and JSON status, and sets a ten-minute limit. Adjust it with `-TimeoutSeconds`. `-OutputFile` saves only a successful response as UTF-8. Do not automatically continue previous conversations.

## Isolated implementation

Choose a new path outside the current tree and an unused branch name. Create the worktree with `git worktree add -b <branch> <path> HEAD`, checking the exit code. It starts from `HEAD`: uncommitted changes are not transferred. If needed, explicitly prepare context without overwriting existing work.

Run the helper with `-Mode WorkspaceWrite` in that worktree and tell the user its path. Inspect the diff and tests before integrating. Preserve the worktree if there is a failure or work to review. Integrate only within the authorization given; do not automatically remove branches or worktrees. A worktree isolates tracked files, not external services or credentials.

## Delivery

Summarize Antigravity’s assessment and identify the model and effort when requested. Distinguish its conclusions from your own assessment. For changes, report files, validations performed, and limitations. Do not claim tests ran when tools were denied. On failure, report the error and preserve the work; do not automatically repeat actions that may have external effects.

Official references: [headless](https://antigravity.google/docs/cli/headless/) and [CLI](https://antigravity.google/docs/cli/reference/). If they differ, check the local installation’s `--help`.
