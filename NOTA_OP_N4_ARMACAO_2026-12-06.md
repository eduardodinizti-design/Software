# NOTA DE RESOLUÇÃO — OP N4 ARMAÇÃO (06/12, onda 21:00, Item 3)

**Entrega:** SÓ DOCS. Produção byte-idêntica a `5c43d7a` (patch **NÃO aplicado**).
**Arquivos:** `SPEC_OP_N4_ARMACAO_2026-12-06.md`, `DIFF_OP_N4_ARMACAO_2026-12-06.patch`, esta nota.

## O que foi desenhado (o que FALTAVA para o freio EXISTIR)
- **(a) Feed de PnL REAL:** `session_summary.summarize_today(...).profit` (lucro líquido do dia,
  negativo = perda, R$ play-money; fronteira = data LOCAL, idêntica ao `grade_runner`). Cabeado
  ao `should_stop` **sem tocar no gate**, via um `LivePnlGrindPlanner` que ignora o `pnl_bb=0.0`
  do gate e usa o feed vivo.
- **(b) Orçamento/stop-loss:** `NVT_DAILY_BUDGET` (já existe) + `NVT_STOP_LOSS` (nova LEITURA de
  env; valor é do operador, nunca inventado). Descasamento de unidade endereçado na spec §2.2.
- **(c) Injeção no `iniciar_henrique`:** novo `grind_feed.py` + `_build_grind_feed()` +
  `start_runner`/`start_runner_armed_grade` repassando `planner`/`ledger` ao runner, com **guarda
  por assinatura** (seguro de aplicar antes do gate N4).

## Decisões-chave (para a Camille/Eduardo ratificarem — NÃO decididas aqui)
1. **Só o STOP-LOSS é armado.** A metade ORÇAMENTO fica DORMANT (committed()≈0 em produção, pois o
   registrar roda em subprocesso com ledger `:memory:`). Conforme a revisão independente do diff
   N4: **não se arma o gate de orçamento com unidades divergentes** — e não armamos.
2. **Redundância do orçamento = PONTO PARA EDUARDO** (spec §3.3): a metade orçamento do N4 é
   redundante com o `DAILY_BUDGET_EXCEEDED` já barrado no clique pelo `SessionConfig`+ledger.
3. **Stacking (spec §2.4):** esta armação assume o `DIFF_OP_N4_GRIND_GATE` aplicado ANTES; não toca
   `grade_runner`/`grind_planner` (sem conflito com a frente do N4).

## Pendências que RESTAM após a armação
Moeda cross-platform (ppcoin×R$; sem taxa inventada) · ledger/orçamento DORMANT até `--db` no
registrar · `NVT_STOP_LOSS` a setar pelo Eduardo · rótulo "bb" vs custo play-money · ratificar o
stacking · validação ao vivo. Detalhe na spec §4.

## Provas
`git apply --check` plain+cached vs `5c43d7a` → OK · py_compile pós-patch (armação) e pós-STACK
(gate+armação) → OK · smoke do freio end-to-end via `_grind_should_stop` real (stop-loss arma,
não dispara em perda pequena, best-effort em arquivo ausente) → OK · degrade-safe sem gate (planner
ignorado, runner inalterado) → OK · `git diff 5c43d7a -- iniciar_henrique.py grade_runner.py
grind_planner.py` = 0 linhas.
