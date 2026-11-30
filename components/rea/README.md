# REA

O fork `correriadev/rea` mantém o CLI, o servidor MCP, os grafos de
investigação e as regras de governança. O Workbench usa o bundle de evidências
produzido pelo REA para inicializar uma suíte independente com o Journey
Verifier. [Fork do REA](https://github.com/correriadev/rea)

## Como usar a integração

1. Na raiz do Workbench, inicialize o commit fixado com
   `git submodule update --init --depth 1 -- runtimes/rea`.
2. Compile o fork e execute o CLI pelo caminho `runtimes/rea/scripts/rea.mjs`.
   Para MCP, configure o cliente com o Node e o caminho absoluto desse
   launcher, seguido de `mcp`. [Instalação e configuração](../../docs/adr/guides/REA-INTEGRATION.md)
3. Gere o bundle durante a análise com `--evidence_output <bundle.json>` e
   verifique-o com `inspect-evidence-bundle`. Passe o arquivo para
   `python skills/journey-verifier/scripts/init_suite.py --bundle <bundle.json> <diretório-da-suíte>`.

O teste `test_rea_handoff.py` verifica esse fluxo com o CLI compilado e um
alvo estático de teste. A suíte gerada ainda precisa das jornadas e das
asserções que o projeto exige.

Evolua o runtime no fork. Depois de validar e integrar a alteração, atualize
a referência em `runtimes/rea` e repita o teste de entrega de evidências.
[Atualização dos forks](../../upstreams/README.md)
