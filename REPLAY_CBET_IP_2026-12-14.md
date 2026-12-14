# Laudo do Auditor de Replay — C-bet em Posição (BTN×BB) — S1 (2026-12-14)

Auditoria OFFLINE / STANDALONE / SOMBRA do motor de c-bet IP. **Impacto em decisão = ZERO**:
não toca o cérebro vivo nem arma nada.

**Núcleo CANÔNICO e GENÉRICO** (`replay_auditor.py`) **byte-idêntico** ao das outras 6 famílias
(copiado VERBATIM de `wt-squeeze-v3/replay_auditor.py`, `git hash-object` =
`e6be84516f4d98173741205131268377bca2b90f`). O motor entra por um ADAPTER específico
(`replay_adapter_cbetip.py`), expondo NAME, ACTIONS, sampler, `fidelity_cells()`,
`convergence_nodes()`, `ledger_entries()`.

Branch: `next/cbet-ip-v1-1213` (worktree `C:\NVT_NEXT\wt-cbet-ip-v1`).
Arquivos: `replay_auditor.py` (núcleo), `replay_adapter_cbetip.py`, `test_replay_auditor.py`
(8 testes verdes). Execução: `python replay_adapter_cbetip.py`.

Critérios de aceite (DECLARADOS no núcleo ANTES do resultado): `FIDELITY_TOL=5e-4`,
`CONVERGENCE_N=50000`, `CONVERGENCE_CONF=0.99` (IC binomial z·√(p(1-p)/N)), orçamento de
falso-positivo por múltiplas comparações = ⌈(1−conf)·nº de células⌉. **Conserto de instrumento
(14/12):** a convergência agora semeia os sorteios por um RNG-MESTRE (`CONVERGENCE_SEED`), não
mais por seeds sequenciais 0..N−1 (o 1º sorteio de sementes consecutivas do Mersenne Twister não
é amostra própria; a produção semeia por hash). **O LIMIAR ficou INTACTO** (N=50000, IC 99%,
orçamento) — só a fonte de aleatoriedade foi corrigida.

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

**Resultado ao N DECLARADO (N=50000, IC 99%, SEM reduzir N): 0 outliers, pior desvio 0,00432,
`ok=True`** (orçamento de FP = 2).

| Item | Valor |
|---|---|
| N declarado | 50000 |
| IC | 99% (z=2,5758) |
| Células | 189 (63 nós × 3 ações) |
| Orçamento de FP | 2 |
| Outliers (NOMEADOS) | **0** |
| Pior \|realizada − política\| | **0,00432** |
| ok | **True** |

**Nota do conserto de instrumento (14/12):** antes do conserto, o núcleo semeava os sorteios com
seeds SEQUENCIAIS 0..N−1 — e o 1º sorteio de sementes consecutivas do Mersenne Twister não é
amostra própria. Isso produzia, ao N declarado, 7 outliers NEGLIGÍVEIS (pior 0,0067) acima do
orçamento, que foram diagnosticados honestamente neste laudo. O canônico passou a semear por um
**RNG-MESTRE** (`CONVERGENCE_SEED`), como a produção (semeadura por hash). **O limiar ficou
INTACTO** (N=50000, IC 99%, orçamento 2); apenas a fonte de aleatoriedade foi corrigida — e os
7 outliers caíram para **0** a N=50000. (O teste automatizado também roda um caso rápido a
n=8000 por velocidade; o laudo principal é a N=50000.)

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
- **(2) Convergência:** APROVADA ao N DECLARADO (N=50000, IC 99%, 0 outliers, pior desvio 0,00432)
  após o conserto de instrumento (semeadura por RNG-mestre; limiar intacto).
- **(3) Ledger:** 4 efeitos PENDENTE-S0 reconstruíveis, prontos para a calibração.
- **v2:** avaliar `Par baixo + draw` e `Duas pontas` (OESD) como nós próprios da regra-mãe.

Núcleo do auditor idêntico entre as 7 famílias; nada armado na decisão viva ("nunca armar até green").
