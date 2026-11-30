# 100x Engineer Skill

O Workbench é a fonte canônica de Project Mapper, New Scope, Execute Scope e
QA Scope. O fork `correriadev/100x-engineer-skill` empacota as cópias geradas
dessas quatro skills no CLI e no plugin Claude. [Fork do 100x](https://github.com/correriadev/100x-engineer-skill)

## Como usar a integração

Execute na raiz do Workbench.

```bash
git submodule update --init --depth 1 -- runtimes/100x
python scripts/sync_100x_skills.py --check
node runtimes/100x/bin/100x.mjs help workbench
```

O comando `100x workbench` expõe as ferramentas de engenharia pelos
subcomandos `mapper`, `scope`, `execute` e `qa`. Com o fork inicializado,
`sync_skills.py` também distribui as skills próprias do 100x. O teste
`test_packaged_100x.py` verifica a identidade do candidato pelo CLI empacotado,
inclusive quando o projeto muda de diretório.

Edite as quatro skills em `skills/` e rode `sync_100x_skills.py --checkout`
apontando para um clone separado do fork. Regenere o plugin, integre o PR do
fork e atualize a referência em `runtimes/100x`. [Como publicar as cópias](../../upstreams/README.md#publish-changes-to-the-shared-100x-skills)
