# Phone Harness

O fork `correriadev/phone-harness` mantém o runtime, a skill e o launcher que
operam Android e iPhone. No Workbench, Execute Scope e Journey Verifier usam
as observações do aparelho para validar jornadas. QA Scope avalia essas
evidências contra o contrato de QA. [Fork do Phone Harness](https://github.com/correriadev/phone-harness)

## Como usar a integração

Na raiz do Workbench, inicialize o fork e confira a distribuição da skill.

```bash
git submodule update --init --depth 1 -- runtimes/phone-harness
python scripts/sync_skills.py --skill phone-harness --target codex --dry-run --no-prune
```

Prepare o ambiente Python e instale a skill para o agente escolhido. Ao usar
uma cópia instalada, passe `--checkout` ou defina `PHONE_HARNESS_CHECKOUT`
com o caminho de `runtimes/phone-harness`. Selecione o aparelho Android ou a
sessão autorizada antes de executar a jornada. [Instalação e seleção do alvo](../../docs/adr/guides/PHONE-HARNESS.md)

O teste `test_phone_harness_adapter.py` confirma que a skill copiada consegue
abrir a referência de operações no checkout fixado. Colete o resultado
funcional separadamente no aparelho e no build da jornada.

Evolua o launcher e os backends no fork. Atualize a referência em
`runtimes/phone-harness` depois de validar a nova revisão. [Atualização dos forks](../../upstreams/README.md)
