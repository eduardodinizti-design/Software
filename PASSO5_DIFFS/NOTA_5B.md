# NOTA DE RESOLUÇÃO — 5B (alinhamento do 20bb)

**Patch:** `5B.patch` · **Base:** `418106d` · `git apply --check` OK · `py_compile` OK.
**Natureza:** diff apenas, NÃO aplicado. Produção byte-idêntica à base. Mudança de **1 linha**.

## Decisão aplicada
AC2-1 = **candidato (A)** — commit-band inclusiva no piso.
**Ponto de inserção exato:** `preflop_advisor.py:1490`, a guarda do despacho de `_commit_band_vs3bet_cover`:
`SHOVE_ZONE_MAX_BB < _stk <= VS3BET_JAM_MAX_BB` → `SHOVE_ZONE_MAX_BB <= _stk <= VS3BET_JAM_MAX_BB`
(único caractere: `<` → `<=`). Nenhuma outra mudança; a LÓGICA da banda (`_commit_band_vs3bet_cover`, `:1222-`) é intocada.

## Ponto sutil PROVADO (exigência do coordenador)
Em **exatamente 20,0bb**, para mão **NÃO-núcleo** (TT/JJ), a banda devolve **decisão de FOLD** (não abstain):
`_commit_band_vs3bet_cover` (`:1235`) faz `rec = 'call' if _h in {AA,KK,QQ,AKs,AKo} else 'fold'` e
retorna sempre `status='ADVICE'` — **nunca abstém**. Logo o fold se FECHA na própria banda; o fluxo
NÃO cai no fallback genérico (`<= 20`) e o cliff NÃO persiste pela porta dos fundos.
**Não foi preciso mudar a lógica da banda além do comparador → stop-condition NÃO disparada.**

### Prova viva (patch aplicado em temporário, depois revertido), modos SEM nó (pko, pko_icm):
| stk | TT/JJ | AA | via |
|---|---|---|---|
| 19.9 (`< 20`) | all_in | all_in | fallback (zona de shove, regime push/fold) |
| **20.0** | **fold** | **call** | **COMMIT_BAND** (decisão, não abstain) |
| 20.1 | fold | call | COMMIT_BAND |

**Antes (base):** 20,0 → TT `all_in` via fallback genérico (`GAP_APROX`), descontínuo com 20,1 (`fold`).
**Depois (5B):** 20,0 → TT `fold` via commit-band, CONTÍNUO com 20,1. A fresta de 0,1bb fechou. A
transição que resta (19,9 jam ↔ 20,0 commit) é a **fronteira de regime deliberada** em `SHOVE_ZONE_MAX_BB`
(push/fold abaixo de 20bb; commit-band em 20–25bb), não a inconsistência que o item visava.

## As quatro definições de "20bb" após 5B
- Fallback "short" `:1156` `<= 20` — inalterado (cobre a zona de shove `< 20`; em 20,0 a banda intercepta antes de chegar ao fallback).
- Commit-band `:1490` **`20 <= stk <= 25`** — ALTERADO (inclui 20,0).
- 4bet-jam premium curto `:1506` `< 20` — inalterado (puro push/fold).
- threebet_cold `:1646` `< 20` — inalterado.
- Roteador `_vs3b_short` `:1452` `<= 25` — inalterado (continua entrando no bloco call-off em 20,0).

## Desvios sinalizados
- **D-5B-1 (sequenciamento 5A/5B):** mesma base `418106d`, regiões distintas; aplicam juntos sem conflito. Implementação sequenciará; 5B re-verifica o diff contra a base pós-5A. **Só registro.**
- Nenhum outro desvio. Mudança mínima e cirúrgica.

## Teste de regressão previsto (para a implementação)
- **T-20bb-1:** TT e JJ em 20,0bb, `vs_3bet`, pko/pko_icm, call-off abstendo → `fold` com caveat `COLD_3BET_COMMIT_BAND_21_25` (não `GAP_APROX`).
- **T-20bb-2 (não-regressão):** chip_ev/icm@20bb inalterados (nó decide).
- **T-20bb-3 (continuidade):** 20,0 == 20,1 para TT/JJ (fold) e núcleo (call); 19,9 segue push/fold.
