#!/usr/bin/env python3
"""
Sincronizador intencional e controlado de skills para Coding Agents:
- Google Antigravity (~/.gemini/config/skills)
- OpenAI Codex (~/.codex/skills)
- OpenCode (~/.config/opencode/skills)
- Claude Code (~/.claude/skills)

Garante espelhamento completo de diretórios (sem resíduos) e purga de skills obsoletas.
"""

import argparse
import pathlib
import shutil
import sys

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
REPO_SKILLS = ROOT_DIR / "skills"
X100_SKILLS = ROOT_DIR / "components" / "100x" / "skills"
REA_SKILL = ROOT_DIR / "components" / "rea" / ".agents" / "skills" / "reverse-engineer-anything"
UNSLOP_SKILL = ROOT_DIR / "components" / "100x" / "vendor" / "unslop-text"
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


def get_skill_sources():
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
    if X100_SKILLS.is_dir():
        for path in sorted(X100_SKILLS.iterdir()):
            if path.name == '100x' or path.name.startswith('100x-'):
                add(path)
    add(REA_SKILL)
    add(UNSLOP_SKILL)
    return sources


def get_available_skills():
    return sorted(get_skill_sources())


def sync_single_skill(src_dir: pathlib.Path, dst_dir: pathlib.Path, dry_run: bool = False,
                      target_name: str = None, workbench_rea: bool = False):
    transformations = []
    for path in sorted(src_dir.rglob("*")):
        if path.is_file():
            content = path.read_bytes()
            for token, policies in PROVIDER_POLICY_TOKENS.items():
                if token in content:
                    if target_name not in policies:
                        raise ValueError("A known target_name is required to render provider policy tokens")
                    transformations.append((path.relative_to(src_dir), token, policies[target_name].encode("utf-8")))
    if workbench_rea:
        path = src_dir / 'SKILL.md'
        content = path.read_bytes()
        old_command = b'npx -y rea-agents@latest analyze-javascript-application'
        old_fallback = (b'Prefer an existing `rea` CLI. When none is installed and REA package acquisition\n'
                        b'is within the authorized scope, use `npx -y rea-agents@latest` in its place from a\n'
                        b'trusted directory outside the target project, with absolute target paths.')
        new_fallback = (b'Use the REA CLI built from the Agentic Workbench checkout, with absolute target paths. '
                        b'If unavailable, follow the Workbench component setup; do not substitute an upstream package. '
                        b'Update this component through the Workbench upstream process, not `rea update`.')
        for old, new in ((old_command, b'rea analyze-javascript-application'), (old_fallback, new_fallback)):
            if content.count(old) != 1:
                raise ValueError('REA skill fallback changed; reconcile it before synchronization')
            transformations.append((path.relative_to(src_dir), old, new))

    existed = dst_dir.exists()
    action = "Substituir (mirror)" if existed else "Criar"
    if transformations:
        names = {t[1].decode() for t in transformations if t[1] in PROVIDER_POLICY_TOKENS}
        if workbench_rea:
            names.add('REA Workbench runtime')
        token_names = ", ".join(sorted(names))
        files_str = ", ".join(sorted({str(t[0]) for t in transformations}))
        action += f"; transformar {token_names} -> {target_name} em {files_str}"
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
    parser = argparse.ArgumentParser(description="Sincronizador canônico de skills para coding agents.")
    parser.add_argument("--dry-run", action="store_true", help="Simula as ações sem modificar o disco.")
    parser.add_argument("--skill", type=str, default=None, help="Sincroniza apenas uma skill específica.")
    parser.add_argument("--target", choices=["all", "antigravity", "codex", "opencode", "claude"], default="all",
                        help="Limita a sincronização a um agente específico.")
    parser.add_argument("--no-prune", action="store_true", help="Não remove skills obsoletas dos destinos.")
    parser.add_argument("--prune-renamed", action="store_true",
                        help="Após sincronizar, remove nomes antigos das skills renomeadas selecionadas.")
    args = parser.parse_args()
    if args.no_prune and args.prune_renamed:
        parser.error("--no-prune e --prune-renamed não podem ser usados juntos")

    try:
        sources = get_skill_sources()
    except ValueError as error:
        print(f'Erro: {error}', file=sys.stderr)
        sys.exit(1)
    available_skills = sorted(sources)
    if not available_skills:
        print(f"Erro: Nenhuma skill válida encontrada em {REPO_SKILLS}", file=sys.stderr)
        sys.exit(1)

    if args.skill:
        if args.skill not in available_skills:
            print(f"Erro: Skill '{args.skill}' não encontrada no repositório. Disponíveis:", file=sys.stderr)
            for s in available_skills:
                print(f"  - {s}", file=sys.stderr)
            sys.exit(1)
        skills_to_sync = [args.skill]
    else:
        skills_to_sync = available_skills

    targets_to_process = TARGETS if args.target == "all" else {args.target: TARGETS[args.target]}

    mode_label = "[DRY-RUN] " if args.dry_run else ""
    print(f"{mode_label}SINCRONIZAÇÃO DE SKILLS ({len(skills_to_sync)} canônica(s))")

    for target_name, target_dir in targets_to_process.items():
        print(f"\n-> Destino: {target_name.upper()} ({target_dir})")
        if not target_dir.exists():
            if args.dry_run:
                print(f"   [!] Diretório será criado: {target_dir}")
            else:
                target_dir.mkdir(parents=True, exist_ok=True)

        if not args.no_prune and target_dir.exists():
            for item in target_dir.iterdir():
                if item.is_dir() and item.name in OBSOLETE_SKILLS:
                    if args.dry_run:
                        print(f"   [-] [PRUNE] Removerá obsoleta: {item.name}")
                    else:
                        shutil.rmtree(item)
                        print(f"   [-] [PRUNED] Removida obsoleta: {item.name}")

        for skill_name in skills_to_sync:
            src = sources[skill_name]
            dst = target_dir / skill_name
            action = sync_single_skill(src, dst, dry_run=args.dry_run, target_name=target_name,
                                       workbench_rea=src == REA_SKILL)
            prefix = "[PLAN] " if args.dry_run else "[OK]   "
            print(f"   {prefix}{action}: {skill_name}")

        for old_name, new_name in RENAMED_SKILLS.items():
            old = target_dir / old_name
            if new_name not in skills_to_sync or not old.exists():
                continue
            if old.is_symlink() or not old.is_dir():
                print(f"   [!] Nome antigo não é diretório seguro: {old_name}; não removido")
            elif not args.prune_renamed:
                print(f"   [!] Nome antigo presente: {old_name} -> {new_name}; use --prune-renamed para removê-lo")
            elif args.dry_run:
                print(f"   [-] [PRUNE] Removerá nome antigo: {old_name} -> {new_name}")
            else:
                shutil.rmtree(old)
                print(f"   [-] [PRUNED] Removido nome antigo: {old_name} -> {new_name}")

    print("\nDry-run concluído." if args.dry_run else "\nSincronização concluída com sucesso.")


if __name__ == "__main__":
    main()
