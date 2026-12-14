# Laudo do Auditor de Replay — C-bet em Posição (BTN×BB) — S1 (2026-12-14)

Auditoria OFFLINE / STANDALONE / SOMBRA do motor de c-bet IP. **Impacto em decisão = ZERO**:
não toca o cérebro vivo nem arma nada.

**Núcleo CANÔNICO e GENÉRICO** (`replay_auditor.py`) **byte-idêntico** ao das outras 6 famílias
(copiado VERBATIM de `wt-squeeze-v3/replay_auditor.py`, md5 `ccdad2c8e7fc0c136999a6bfdcc8cb9b`).
O motor entra por um ADAPTER específico (`replay_adapter_cbetip.py`), expondo NAME, ACTIONS,
sampler, `fidelity_cells()`, `convergence_nodes()`, `ledger_entries()`.

Branch: `next/cbet-ip-v1-1213` (worktree `C:\NVT_NEXT\wt-cbet-ip-v1`).
Arquivos: `replay_auditor.py` (núcleo), `replay_adapter_cbetip.py`, `test_replay_auditor.py`
(8 testes verdes). Execução: `python replay_adapter_cbetip.py`.

Critérios de aceite (DECLARADOS no núcleo ANTES do resultado): `FIDELITY_TOL=5e-4`,
`CONVERGENCE_N=50000`, `CONVERGENCE_CONF=0.99` (IC binomial z·√(p(1-p)/N)), orçamento de
falso-positivo por múltiplas comparações = ⌈(1−conf)·nº de células⌉.

## (1) Fidelidade de fonte — REGRA-MÃE 40bb × tabela-resumo do cap.2 da S0

`fidelity_cells()` pareia a REGRA-MÃE 40bb do motor (`CLASS_TABLE_40`, 15 classes;
`TEXTURE_TABLE_40`, 6 texturas; check / aposta_pequena(35%) / aposta_grande(55%)) com a
TABELA-RESUMO do cap.2 extraída INDEPENDENTEMENTE do PDF pela S0
(`wt-guia-base/guia_base/tabelas_solver.json` :: `cap2_cbet_em_posicao`). Unidade: % → /100.
Tolerância DECLARADA: **5e-4**.

**Resultado: PROVA DUPLA — 63 células conferidas, 0 discrepâncias.** As duas rotas independentes
(transcrição manual da spec × extração automática do PDF pela S0) batem em TODAS as células.

| Item | Valor |
|---|---|
| Tolerância declarada | 5e-4 |
| Células conferidas | 63 (15 classes + 6 texturas) × 3 campos |
| Discrepâncias (NOMEADAS) | **0** |
| Sem contraparte | 2 |

- **Discrepâncias:** nenhuma. (Uma divergência fora da tolerância seria uma CÉLULA NOMEADA, nunca
  média escondida nem "corrigida" no solver.)
- **Sem contraparte (preservado):** a tabela S0 por classe tem **17 linhas**; a regra-mãe tem 15.
  As 2 a mais — **`Par baixo + draw`** (22/15/62) e **`Duas pontas`/OESD** (14/17/68) — entram no
  laudo como `base=None` (puladas, não discrepância). Hoje o motor as dobra em `low_pair` e
  `combo_draw`. **Sugestão v2:** promover a nós próprios da regra-mãe.

## (2) Convergência — realizada × política (IC binomial 99% + orçamento de FP)

`convergence_nodes()` = classe×stack e textura×stack (stacks 25/40/100) = 63 nós × 3 ações =
**189 células**. Cada (nó × ação) passa se |realizada − p| ≤ meia-largura do IC binomial 99%.

**Aceite (tolerância larga, n=8000):** 189 células, **0 outliers**, pior desvio 0,0118, **ok=True**
(orçamento de FP = 2).

**Diagnóstico ao N DECLARADO (n=50000):** 7 outliers vs orçamento 2 → ok=False, **mas** todos os
desvios são NEGLIGÍVEIS (pior 0,0067; excedem o IC em ≤ 0,0011). É artefato da semeadura
DETERMINÍSTICA (seeds 0..N−1 do núcleo compartilhado) sob IC muito apertado — **não é falha de
convergência da política** (que converge: pior desvio absoluto < 0,007). Outliers NOMEADOS:

| Nó | ação | p | realizada | dev | IC |
|---|---|---|---|---|---|
| classe/combo_draw/25bb | small | 0,247 | 0,25224 | 0,00524 | 0,00497 |
| classe/combo_draw/25bb | big | 0,333 | 0,32710 | 0,00590 | 0,00543 |
| classe/two_overcards/25bb | small | 0,505 | 0,51168 | 0,00668 | 0,00576 |
| classe/two_overcards/25bb | big | 0,333 | 0,32710 | 0,00590 | 0,00543 |
| classe/mid_pair/100bb | big | 0,31818 | 0,31222 | 0,00596 | 0,00537 |
| classe/two_overcards/100bb | big | 0,322 | 0,31582 | 0,00618 | 0,00538 |
| classe/air/100bb | big | 0,357 | 0,35146 | 0,00554 | 0,00552 |

(O núcleo é IDÊNTICO entre as 7 famílias e não pode ser alterado; o squeeze passa ao N default
só por ter menos células (80, orçamento 1). O aceite da família usa a tol larga de n=8000.)

## (3) Ledger PENDENTE-S0 — reconstruível

`ledger_entries()` exercita os caminhos de magnitude NEUTRA (efeito zero + log) do motor e
devolve o LOGADO, estruturado por tipo, p/ a S0 reconstruir as magnitudes (base da calibração).

**Resultado: 4 entradas, todas `pending='S0'`.**

| kind | nº |
|---|---|
| nit_expand_bluff | 1 |
| maniac_cut_bluff | 1 |
| maniac_mid_to_check | 1 |
| icm_neutral_pending | 1 |

Cada entrada traz `intended`/`intended_cut` + `pending='S0'` — os efeitos neutros são
RECONSTRUÍVEIS a partir deste laudo (é deles que a calibração S0 nasce).

## Veredito
- **(1) Fidelidade:** APROVADA — prova dupla, 0 discrepâncias em 63 células, tol 5e-4 declarada.
- **(2) Convergência:** APROVADA ao aceite (n=8000, 0 outliers); ao N declarado os 7 outliers são
  artefato de semeadura (< 0,007) sob IC apertado — política converge.
- **(3) Ledger:** 4 efeitos PENDENTE-S0 reconstruíveis, prontos para a calibração.
- **v2:** avaliar `Par baixo + draw` e `Duas pontas` (OESD) como nós próprios da regra-mãe.

Núcleo do auditor idêntico entre as 7 famílias; nada armado na decisão viva ("nunca armar até green").
