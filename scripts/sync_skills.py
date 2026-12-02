#!/usr/bin/env python3
"""
Controlled, intentional skill synchronization for coding agents:
- Google Antigravity (~/.gemini/config/skills)
- OpenAI Codex (~/.codex/skills)
- OpenCode (~/.config/opencode/skills)
- Claude Code (~/.claude/skills)

Fully mirrors directories (without leftovers) and removes obsolete skills.
"""

import argparse
import pathlib
import shutil
import sys

if __package__:
    from .check_upstreams import check
else:
    from check_upstreams import check

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
REPO_SKILLS = ROOT_DIR / "skills"
X100_SKILLS = ROOT_DIR / "runtimes" / "100x" / "skills"
REA_SKILL = ROOT_DIR / "runtimes" / "rea" / ".agents" / "skills" / "reverse-engineer-anything"
UNSLOP_SKILL = ROOT_DIR / "runtimes" / "100x" / "vendor" / "unslop-text"
PHONE_SKILL = ROOT_DIR / "runtimes" / "phone-harness" / "skills" / "phone-harness"
HOME = pathlib.Path.home()

TARGETS = {
    "antigravity": HOME / ".gemini" / "config" / "skills",
    "codex": HOME / ".codex" / "skills",
    "opencode": HOME / ".config" / "opencode" / "skills",
    "claude": HOME / ".claude" / "skills"
}

OBSOLETE_SKILLS = {
    "autonomous-orchestrator",
    "memory-context",
    "horizon-deliberator",
    "integrar-temenos",
    "level-graduator",
    "harness-evaluator",
    "harness-tracer",
    "meta-harness",
    "qa-orchestrator",
    "adversarial-traverser",
    "constellation-individuator",
    "dialogo-sombra",
    "graph-grounding",
    "refusal-discipline",
    "skill-contract-attestor",
    "temenos",
    "union-tracer",
    "jev-browser-use",
    "jev-compaction",
    "jev-computer-use",
    "jev-frontier-work",
    "jev-mailbox",
    "jev-memory",
    "jev-model-routing",
    "jev-search",
    "jev-setup",
    "jev-skill-select",
    "jev-social-research"
}

RENAMED_SKILLS = {
    "blueprint": "new-scope",
    "quality-gate": "qa-scope",
    "forge": "execute-scope",
}

FAST_CODE_POLICY_TOKEN = b"{{FAST_CODE_SUBAGENTS_POLICY}}"

_FAST_CODE_HAIKU_POLICY = (
    "Dispatch inline builder subagent with explicit `model: haiku-5.5`, `effort: extra-high`; "
    "never inherit session defaults."
)
FAST_CODE_PROVIDER_POLICIES = {
    "antigravity": (
        "Dispatch inline builder subagent via `invoke_subagent` with `Model: flash` "
        "(allowed: `inherit`, `flash_lite`, `flash`, `pro`; no effort parameter exists)."
    ),
    "codex": (
        "Dispatch inline builder subagent via `spawn_agent` with `model: gpt-6-luna`, "
        "`reasoning_effort: xhigh`, `fork_turns: none`."
    ),
    "claude": _FAST_CODE_HAIKU_POLICY,
    "opencode": _FAST_CODE_HAIKU_POLICY,
}

SEMANTIC_WORKER_POLICY_TOKEN = b"{{PROJECT_MAPPER_SEMANTIC_WORKER_POLICY}}"
_SEMANTIC_HAIKU = (
    "For semantic investigation workers, use `Task` with `model: haiku-5.5` "
    "and `effort: extra-high` when permitted and available."
)
SEMANTIC_WORKER_PROVIDER_POLICIES = {
    "antigravity": "For semantic investigation workers, use `invoke_subagent` with `Model: flash` when permitted and available; no effort parameter exists.",
    "codex": "For semantic investigation workers, use `spawn_agent` with `model: gpt-6-luna`, `reasoning_effort: xhigh`, `fork_turns: none` when permitted and available.",
    "claude": _SEMANTIC_HAIKU,
    "opencode": _SEMANTIC_HAIKU,
}
PROVIDER_POLICY_TOKENS = {
    FAST_CODE_POLICY_TOKEN: FAST_CODE_PROVIDER_POLICIES,
    SEMANTIC_WORKER_POLICY_TOKEN: SEMANTIC_WORKER_PROVIDER_POLICIES,
}


def get_skill_sources(components=None):
    if components is None:
        components = set()
        if (ROOT_DIR / '.git').exists():
            components = {entry['id'] for entry in check(ROOT_DIR) if entry['initialized']}
    sources = {}

    def add(path):
        if not path.is_dir() or not (path / 'SKILL.md').is_file():
            return
        if path.name in sources:
            raise ValueError(f'Duplicate canonical skill name: {path.name}')
        sources[path.name] = path
    if REPO_SKILLS.is_dir():
        for path in sorted(REPO_SKILLS.iterdir()):
            add(path)
    if '100x' in components:
        for path in sorted(X100_SKILLS.iterdir()):
            if path.name == '100x' or path.name.startswith('100x-'):
                add(path)
        add(UNSLOP_SKILL)
    if 'rea' in components:
        add(REA_SKILL)
    if 'phone-harness' in components:
        add(PHONE_SKILL)
    return sources


def get_available_skills():
    return sorted(get_skill_sources())


def sync_single_skill(src_dir: pathlib.Path, dst_dir: pathlib.Path, dry_run: bool = False,
                      target_name: str = None):
    transformations = []
    for path in sorted(src_dir.rglob("*")):
        if path.is_file():
            content = path.read_bytes()
            for token, policies in PROVIDER_POLICY_TOKENS.items():
                if token in content:
                    if target_name not in policies:
                        raise ValueError("A known target_name is required to render provider policy tokens")
                    transformations.append((path.relative_to(src_dir), token, policies[target_name].encode("utf-8")))

    existed = dst_dir.exists()
    action = "Replace (mirror)" if existed else "Create"
    if transformations:
        names = {t[1].decode() for t in transformations if t[1] in PROVIDER_POLICY_TOKENS}
        token_names = ", ".join(sorted(names))
        files_str = ", ".join(sorted({str(t[0]) for t in transformations}))
        action += f"; transform {token_names} -> {target_name} in {files_str}"
    if dry_run:
        return action
    if existed:
        shutil.rmtree(dst_dir)
    shutil.copytree(src_dir, dst_dir)
    for relative_path, token, replacement in transformations:
        destination = dst_dir / relative_path
        destination.write_bytes(destination.read_bytes().replace(token, replacement))
    return action


def main():
    parser = argparse.ArgumentParser(description="Canonical skill synchronization for coding agents.")
    parser.add_argument("--dry-run", action="store_true", help="Preview actions without modifying the disk.")
    parser.add_argument("--skill", type=str, default=None, help="Synchronize only a specific skill.")
    parser.add_argument("--target", choices=["all", "antigravity", "codex", "opencode", "claude"], default="all",
                        help="Limit synchronization to a specific agent.")
    parser.add_argument("--no-prune", action="store_true", help="Do not remove obsolete skills from destinations.")
    parser.add_argument("--prune-renamed", action="store_true",
                        help="After synchronization, remove old names of selected renamed skills.")
    args = parser.parse_args()
    if args.no_prune and args.prune_renamed:
        parser.error("--no-prune and --prune-renamed cannot be used together")

    try:
        sources = get_skill_sources(()) if args.skill else get_skill_sources()
        if args.skill and args.skill not in sources:
            sources = get_skill_sources()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f'Error: {error}', file=sys.stderr)
        sys.exit(1)
    available_skills = sorted(sources)
    if not available_skills:
        print(f"Error: No valid skill found in {REPO_SKILLS}", file=sys.stderr)
        sys.exit(1)

    if args.skill:
        if args.skill not in available_skills:
            component = {'reverse-engineer-anything': 'rea', 'phone-harness': 'phone-harness',
                         'unslop-text': '100x'}.get(args.skill)
            if args.skill == '100x' or args.skill.startswith('100x-'):
                component = '100x'
            if component:
                print(f"To make the skill available, run git submodule update --init -- runtimes/{component}.",
                      file=sys.stderr)
            print(f"Error: Skill '{args.skill}' not found in the repository. Available:", file=sys.stderr)
            for s in available_skills:
                print(f"  - {s}", file=sys.stderr)
            sys.exit(1)
        skills_to_sync = [args.skill]
    else:
        skills_to_sync = available_skills

    targets_to_process = TARGETS if args.target == "all" else {args.target: TARGETS[args.target]}

    mode_label = "[DRY-RUN] " if args.dry_run else ""
    print(f"{mode_label}SKILL SYNCHRONIZATION ({len(skills_to_sync)} canonical skill(s))")

    for target_name, target_dir in targets_to_process.items():
        print(f"\n-> Target: {target_name.upper()} ({target_dir})")
        if not target_dir.exists():
            if args.dry_run:
                print(f"   [!] Directory will be created: {target_dir}")
            else:
                target_dir.mkdir(parents=True, exist_ok=True)

        if not args.no_prune and target_dir.exists():
            for item in target_dir.iterdir():
                if item.is_dir() and item.name in OBSOLETE_SKILLS:
                    if args.dry_run:
                        print(f"   [-] [PRUNE] Will remove obsolete skill: {item.name}")
                    else:
                        shutil.rmtree(item)
                        print(f"   [-] [PRUNED] Removed obsolete skill: {item.name}")

        for skill_name in skills_to_sync:
            src = sources[skill_name]
            dst = target_dir / skill_name
            action = sync_single_skill(src, dst, dry_run=args.dry_run, target_name=target_name)
            prefix = "[PLAN] " if args.dry_run else "[OK]   "
            print(f"   {prefix}{action}: {skill_name}")

        for old_name, new_name in RENAMED_SKILLS.items():
            old = target_dir / old_name
            if new_name not in skills_to_sync or not old.exists():
                continue
            if old.is_symlink() or not old.is_dir():
                print(f"   [!] Old name is not a safe directory: {old_name}; not removed")
            elif not args.prune_renamed:
                print(f"   [!] Old name present: {old_name} -> {new_name}; use --prune-renamed to remove it")
            elif args.dry_run:
                print(f"   [-] [PRUNE] Will remove old name: {old_name} -> {new_name}")
            else:
                shutil.rmtree(old)
                print(f"   [-] [PRUNED] Removed old name: {old_name} -> {new_name}")

    print("\nDry run completed." if args.dry_run else "\nSynchronization completed successfully.")


if __name__ == "__main__":
    main()
