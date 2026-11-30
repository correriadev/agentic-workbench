# Agentic Workbench

> Skills e protocolos de engenharia para **Google Antigravity**, **OpenAI Codex**, **OpenCode** e **Claude Code**.

O Workbench reúne skills, REA, 100x e Phone Harness para investigar, mapear, testar e executar. Escolha capacidades conforme a fronteira do projeto; explicite cobertura E2E e incertezas.

Os componentes mantêm runtimes próprios. Skills são canônicas em `skills/`; cópias compartilhadas do 100x são geradas dessa fonte. Atualizações oficiais seguem [`upstreams/README.md`](upstreams/README.md).

---

## Sumário Rápido

1. [Início Rápido (Quickstart)](#1-início-rápido-quickstart)
2. [Fluxos de Trabalho Recomendados](#2-fluxos-de-trabalho-recomendados)
3. [Catálogo Canônico de Skills](#3-catálogo-canônico-de-skills)
4. [Plugins e Ferramentas Complementares](#4-plugins-e-ferramentas-complementares)
5. [Sincronização entre Coding Agents](#5-sincronização-entre-coding-agents)
6. [Estrutura do Repositório e Documentação](#6-estrutura-do-repositório-e-documentação)

---

## 1. Início Rápido (Quickstart)

### Passo 1: Clone o repositório

```bash
git clone https://github.com/correriadev/agentic-workbench.git
cd agentic-workbench
```

### Passo 2: Sincronize as skills para seus agentes instalados

O sincronizador distribui instruções e scripts para os agentes locais:

```bash
# Simulação segura (não altera arquivos)
python scripts/sync_skills.py --dry-run

# Sincronizar todas as skills para os 4 agentes
python scripts/sync_skills.py

# Ou sincronizar apenas para o seu agente em uso:
python scripts/sync_skills.py --target antigravity   # ~/.gemini/config/skills
python scripts/sync_skills.py --target codex         # ~/.codex/skills
python scripts/sync_skills.py --target claude        # ~/.claude/skills
python scripts/sync_skills.py --target opencode      # ~/.config/opencode/skills
```

### Passo 3: Use as skills diretamente nos agentes

Invoque as skills pelo nome ou objetivo. A sincronização inclui skills do 100x, `unslop-text`, a investigação do REA e a adaptação canônica `phone-harness`; não instala runtimes nem registra o MCP do REA.

- **REA:** em `components/rea/`, use o Node.js exigido pelo componente e execute `npm ci --ignore-scripts` e `npm run build:cached`. As cinco dependências opcionais em `third_party/` são submódulos fixados na `.gitmodules` raiz; inicialize apenas as necessárias. O build básico não as inicializa.
- **100x:** siga [`components/100x/docs/install.md`](components/100x/docs/install.md).
- **Phone Harness:** instale o fonte integrado em um ambiente Python isolado e use o launcher do Workbench. O [guia de integração](docs/adr/guides/PHONE-HARNESS.md) cobre instalação, Android/iPhone local, cloud, seleção do alvo e limitações. A distribuição da skill não copia o componente nem conecta um telefone.

Antes de distribuir mudanças nas skills compartilhadas, execute:

```bash
python scripts/sync_100x_skills.py
node components/100x/scripts/build-claude-plugin.mjs
python scripts/sync_100x_skills.py --check
python scripts/check_upstreams.py
python scripts/sync_rea_submodules.py --check
```

---

## 2. Fluxos de Trabalho Recomendados

### Construção e validação

**Direto:** `execute-scope` implementa, cria verificações ou roda procedimentos sem exigir contratos. Após inspeção somente leitura, apresenta ação, alvo, pré-condições, efeitos e verificação antes de escrever ou causar efeitos. RED → GREEN se aplica a mudanças no comportamento do produto.

**Planejado:** indique o plano ou `change_id`. Em `docs/specs/<change_id>/`, `new-scope` mantém `context.sqlite` e seu resumo `SCOPE.md`; Execute Scope publica `tasks.json` com revisão, estados e evidências. `qa-scope plan` mantém obrigações em `qa.json` e pode criar escopo independente sem o banco. Reconcilie contratos e revisões antes de executar na working tree. Consulte os [contratos e regras de gravação](docs/adr/ARCHITECTURE.md#change-contract).

Para E2E, Execute Scope reutiliza runner e runbook, verifica ambiente e candidato e registra observações, falhas e bloqueios. No modo planejado, vincula `evidence_checks` às obrigações de `qa.json.contract` e ao candidato. Suíte verde com observações ausentes deixa lacunas; `qa-scope check` julga a evidência. As skills consultam o mapa do Project Mapper e recorrem a `docs/` quando ausente ou incompleto.

### Pesquisa Aprofundada e Meta-Engenharia

`researcher` decompõe tópicos e consolida em `docs/research/`. `skill-creator` cria, audita e otimiza skills para economia de tokens e prompt caching.

---

## 3. Catálogo Canônico de Skills

Cada skill tem sua especificação em `skills/<nome>/SKILL.md`.

### 🛠️ Engenharia Core & TDD

| Skill | Papel |
|---|---|
| [`the-grumpy-tech-lead`](skills/the-grumpy-tech-lead/SKILL.md) | Revisa recursos, queries N+1, contratos e design. |
| [`project-memory`](skills/project-memory/SKILL.md) | Mantém a memória documental em `docs/` (`.digest.md`, `.graph.json`, ADRs). |
| [`new-scope`](skills/new-scope/SKILL.md) | Planeja a alteração em SQLite, gera o resumo e projeta tarefas para o Execute Scope. |
| [`qa-scope`](skills/qa-scope/SKILL.md) | Define as obrigações de evidência em `plan` e avalia o candidato em `check`. |
| [`journey-verifier`](skills/journey-verifier/SKILL.md) | Gera repo E2E separado, executa jornadas reais e observa efeitos por canais independentes. |
| [`execute-scope`](skills/execute-scope/SKILL.md) | Implementa mudanças, cria verificações e executa procedimentos existentes, incluindo E2E. |
| [`phone-harness`](skills/phone-harness/SKILL.md) | Opera Android/iPhone pelo componente integrado; produz observações para jornadas e verificações mobile. |

### 💡 Produto, Design & Pesquisa

| Skill | Papel |
|---|---|
| [`brainstorming`](skills/brainstorming/SKILL.md) | Explora conceitos, restrições e alternativas antes do código. |
| [`experiment-design`](skills/experiment-design/SKILL.md) | Planeja experimentos e interpreta evidências para decisões. |
| [`pbb-design`](skills/pbb-design/SKILL.md) | Alinha problemas, expectativas, personas e PBIs. |
| [`read-ui-prototype`](skills/read-ui-prototype/SKILL.md) | Extrai especificações semânticas e acessíveis a partir de protótipos de tela e imagens. |
| [`researcher`](skills/researcher/SKILL.md) | Pesquisa macro/micro com síntese em `docs/research/`. |
| [`prompt-generator`](skills/prompt-generator/SKILL.md) | Estrutura meta-prompts, personas e instruções de sistema. |
| [`skill-creator`](skills/skill-creator/SKILL.md) | Cria, audita e otimiza skills e seu consumo de tokens. |

### 🧭 Navegação, Mentoria & Delegação CLI

| Skill | Papel |
|---|---|
| [`codebase-memory`](skills/codebase-memory/SKILL.md) | Exploração estrutural do código via Knowledge Graph (AST) com o servidor MCP. |
| [`project-mapper`](skills/project-mapper/SKILL.md) | Publica descobertas em JSON com relações e evidências por trecho; SQLite permite localizar, abrir e seguir ligações. |
| [`contextual-mentorship`](skills/contextual-mentorship/SKILL.md) | Mentoria técnica guiada e aprendizado colaborativo. |
| [`outcome-delegation`](skills/outcome-delegation/SKILL.md) | Briefs verificáveis e avaliação dos resultados delegados. |
| [`ask-antigravity`](skills/ask-antigravity/SKILL.md) | Delega tarefas e revisões para a CLI local do Google Antigravity (`agy`). |
| [`ask-codex`](skills/ask-codex/SKILL.md) | Delega tarefas e revisões isoladas para a CLI local do OpenAI Codex. |
| [`ask-opencode`](skills/ask-opencode/SKILL.md) | Delega tarefas e pareceres técnicos para a CLI local do OpenCode. |
| [`ask-claude`](skills/ask-claude/SKILL.md) | Delega tarefas, consultas e revisões para a CLI local do Anthropic Claude. |

---

## 4. Plugins e Ferramentas Complementares

| Ferramenta / Plugin | Benefício Principal |
|---|---|
| **Caveman** | Respostas técnicas diretas e economia de tokens. |
| **Ponytail** | Menor alteração segura que resolve o problema (YAGNI). |
| **Codebase Memory MCP** | Consultas AST estruturais (`search_graph`, `trace_path`). |
| **Open Graph MCP** | Changesets e locks transacionais entre agentes. |
| **RTK (Rust Token Killer)** | Comprime saídas de terminal, builds e logs. |

---

## 5. Sincronização entre Coding Agents

O script [`scripts/sync_skills.py`](scripts/sync_skills.py) gerencia a distribuição das skills:

```bash
# Sincronizar apenas uma skill específica
python scripts/sync_skills.py --skill new-scope

# Sincronizar uma skill para um único agente
python scripts/sync_skills.py --skill execute-scope --target codex

# Inspecionar espelhamento e limpeza sem escrever
python scripts/sync_skills.py --dry-run
```

- **Espelhamento:** Substitui cópias de destino e remove arquivos órfãos e skills obsoletas.
- **Nomes renomeados:** Inspecione `python scripts/sync_skills.py --dry-run --prune-renamed` antes de usar `--prune-renamed` para remover `blueprint`, `quality-gate` e `forge` correspondentes às skills sincronizadas. Sem essa opção, preserva e sinaliza as instalações antigas.
- **Phone Harness:** sincroniza apenas `skills/phone-harness/`. Na cópia instalada, informe `--workbench` ou `AGENTIC_WORKBENCH_ROOT` para localizar o checkout que contém `components/phone-harness/`.

---

## 6. Estrutura do Repositório e Documentação

```text
agentic-workbench/
├── components/       # REA, 100x e Phone Harness
├── upstreams/        # Origens, versões e atualização
├── docs/             # Índice README, digest e grafo de documentos
│   └── adr/          # ARCHITECTURE, TESTS e guides/PHONE-HARNESS.md
├── scripts/          # cleanup.ps1, cleanup.sh e sincronizadores
├── skills/           # Skills canônicas autocontidas
├── AGENTS.md         # Regras para os agentes
├── CLAUDE.md         # Contexto específico do Claude Code
└── README.md
```

### Comandos de Validação da Documentação

```powershell
# Regenerar o grafo de documentos
python skills/project-memory/scripts/generate_docs_graph.py docs

# Validar conformidade de ontologia e links
python skills/project-memory/scripts/validate_ontology.py docs
```
