# Nota de resolução — FRENTE O-1 (G-C8)

**Defeito:** `iniciar_pppoker.py` (entrada única do PPPoker no launcher) não repassa `--addon` ao
subprocesso do `pppoker_agente.py` → o vigia de ADD-ON pronto/provado no agente nunca liga numa sessão
iniciada pelo launcher.

**Correção (desenhada, SÓ DOCS — patch NÃO aplicado):** repassar `--addon` no bloco que monta o `cmd`
do agente, com default **LIGADO** e desligar explícito por `--no-addon` (CLI) ou `NVT_PPP_NO_ADDON=1`
(env). Gating do agente preservado: o launcher passa só a flag crua; o vigia só sobe com
`--addon` + `--armar` (`execute is not None`) e o clique segue gated por `execution_allowed`. Nenhum
valor/limiar novo (o agente usa seu próprio `--addon-max-cost=10` já existente).

**Escopo:** 2 inserções em `iniciar_pppoker.py` (1 arg `--no-addon`, 1 bloco de 6 linhas no `cmd`).
`iniciar_henrique.py` **não** é tocado (default LIGADO + env cobrem o caminho launcher-do-launcher).

**Entregáveis:** `SPEC_OP_O1_LAUNCHER_ADDON_2026-12-06.md`,
`DIFF_OP_O1_LAUNCHER_ADDON_2026-12-06.patch` (byte-exato vs `5c43d7a`, 1820 bytes, LF), esta nota.

**Provas:** `git apply --check` plain **OK**; `git apply --check --cached` **OK**; `py_compile`+`ast`
do pós-patch **OK**; working tree byte-idêntico a `5c43d7a` (`git diff` vazio). Patch NÃO aplicado na
árvore de produção.

**Pendente / próximo:** revisão Camille → autorização Eduardo p/ implementar; validação ao vivo
(etapa do Eduardo). Stable intocável. Sem merge.
