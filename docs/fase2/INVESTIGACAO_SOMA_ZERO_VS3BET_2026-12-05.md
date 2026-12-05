# INVESTIGAÇÃO P0-1 — Fallback de mãos SOMA-ZERO (vs_3bet)

**Data:** 2026-12-05 · **Ambiente:** `C:\NVT_NEXT\Henrique-Next` · **Branch:** `fase2/invest-soma-zero-vs3bet`
**Natureza:** SOMENTE INVESTIGAÇÃO — nenhum arquivo existente modificado, nada corrigido, sem push/merge/deploy.

---

## 1. Arquivos e funções envolvidos
| Camada | Arquivo : função | Papel |
|---|---|---|
| Lookup | `preflop_advisor.py : advise()` (l.649; chave l.776–805) | decide status/ação da mão |
| Roteamento vivo | `preflop_advisor.py : advise_from_reading` (l.1071) + `_advise_from_reading_core` (vs_3bet l.1378/1429/1695) | roteia o spot e devolve o resultado |
| Nunca-abstém | `preflop_advisor.py : _never_abstain_fallback` (l.1129) | SÓ dispara em `status=='ABSTAIN'` |
| Árvore (estudo) | `preflop_advisor.py : _tree_from_reading` (l.1038) | "conselho de ESTUDO (nunca executável)" |
| Executor SUPREMA | `suprema_act.py : plan_action` (l.109) + `suprema_agente.py` (l.395) | status≠ADVICE → ABSTAIN → "não age" |
| Executor PPPoker | `action_coordinator.py : plan_from_buttons` (l.77) + anti-freeze em `operar_mesa.py` (l.1227) | SEM_ACAO → check-grátis/senão-fold |
| Contrato | `decision_contract.py : evaluate` (l.72) | `reference_authority` exige `status=='ADVICE'` |
| Packs | `nvt-ranges-validados.json`, `-deep`, `-eduardo`, `-icm-deep`, `-pko-deep` | origem dos ranges |

## 2. Fluxo completo da consulta
`operar_mesa`/`suprema_agente` → `advise_from_reading` → core roteia `spot='vs_3bet'` → `advise()` →
l.776 **checa `outOfRange` ANTES do mix** → l.778–785 monta o mix (freq>0) → `recommended` → status.

## 3. Resultado EXATO para mãos soma-zero
Medição nos packs (READ-ONLY, script em scratchpad):

| Pack | slots vs_3bet | soma-zero | soma-zero ∈ outOfRange | **soma-zero FORA de outOfRange** |
|---|---|---|---|---|
| validados | 410.501 | **159.609** | 159.609 | **0** |
| deep | 91.260 | 7.846 | 7.846 | **0** |
| eduardo | — | 0 | 0 | 0 |
| icm-deep / pko-deep | 36.504 | 0 | 0 | 0 |

**Achado central:** em TODOS os packs, `soma-zero ⟺ outOfRange` (0 soma-zero fora de `outOfRange`).
Logo `advise()` sempre retorna **`status='OUT_OF_RANGE'`** (l.777) para essas mãos — **SEM `recommended`, SEM `mix`**.
Não é FOLD, ABSTAIN, nem ERROR no lookup; é `OUT_OF_RANGE`.

- **Pergunta 2 (FOLD/ABSTAIN/ERROR/outro):** lookup = `OUT_OF_RANGE`. Resultado FINAL diverge por executor (§5).
- **Pergunta 3 (`outOfRange`):** **CONSULTADO** (l.776), e é ele que determina o resultado.
- **Pergunta 4 (`totals`):** **IGNORADO** no lookup. `totals` é agregado `{ação: pct}` (ex.: vs_3bet
  `{all_in:3.27, call:76.06, fold:20.67}`) — NÃO é per-mão; não diz QUAIS combos deveriam pagar.
- **Pergunta 5 (origem do range):** o comportamento NÃO muda por origem — todas as origens respeitam
  `soma-zero⟺outOfRange`. Eduardo não tem soma-zero; validados/deep tratam igual (`OUT_OF_RANGE`).
  Precedência: nó **validado** vence referência/deep na colisão de chave (`__init__` l.420–437).
- **Pergunta 6 (árvore executável sobrepõe?):** **NÃO.** `_tree_from_reading` é estudo
  (`execution_allowed=False`); o P0-1 anterior já removeu a autoridade REFERENCE da árvore.
- **Ramo latente `recommended=None`:** existe no código (l.785, mix vazio) mas é **inalcançável**
  com dado real (nenhuma mão soma-zero fora de `outOfRange`). Se um pack futuro criar uma, `advise()`
  devolveria `status='ADVICE', recommended=None` — Suprema ABSTÉM, PPPoker cai no anti-freeze.

## 4. Casos reproduzidos (mãos REAIS, sem inventar frequências)
`test_soma_zero_vs3bet_investigacao.py` (NOVO; 5 verdes):
- **Mão real:** `K4s`, nó `chip_ev|mid|40|vs_3bet|UTG|UTG+1`, **validated=True** (fonte HRC chip-EV 40bb).
  `freq={all_in:0, call:0, fold:0}` soma=0; índice ∈ `outOfRange`.
- `advise(vs_3bet)` → `status='OUT_OF_RANGE'`, sem `recommended`/`mix`.
- `totals` é dict agregado (não indexável por mão).
- **Executor SUPREMA:** `plan_action({status:OUT_OF_RANGE})` → `ABSTAIN / SEM_ADVICE`.
- **Executor PPPoker:** `plan_from_buttons` → `SEM_ACAO_RECOMENDADA:OUT_OF_RANGE` → anti-freeze
  (operar_mesa l.1227) joga check-se-grátis/senão **FOLD** (premium → call).

## 5. Severidade operacional do P0-1
- **Sangria de fichas: BAIXA.** Nenhum executor PAGA/comita com mão soma-zero. O pior caso é
  abstenção (Suprema) = resultado de fichas ≈ fold (nada além do que já está no pote).
- **Divergência entre executores (o achado real): MÉDIA (Suprema).**
  - PPPoker: `OUT_OF_RANGE` facing-3bet não-premium → **FOLD** (correto).
  - Suprema: `OUT_OF_RANGE` → **ABSTÉM / "não age"** (sem fallback anti-freeze de fold). Em spots
    rotineiros de fold-para-3bet (mão aberta que não segue vs o 3bet), o hero não folda pelo cérebro
    → depende do relógio/humano → risco de sit-out e viola a LEI "nunca abstém". Inconsistente com PPPoker.
- **Integridade de dados:** os 159.609 são **auto-consistentes** (`soma-zero⟺outOfRange`): é a
  codificação do pack para "fora do range que segue" (fold). `totals` NÃO prova que combos específicos
  deveriam pagar (é agregado). Se a hipótese for "`outOfRange` está SUPER-povoado" (exclui mãos que
  deveriam pagar), isso é questão de DADO DE RANGE (reconciliar com solver), separada do fallback — e
  não demonstrável só pelo `totals`.

## 6. Confirmação de não-modificação
`git status` na branch de investigação: **nenhum arquivo rastreado modificado**; único arquivo novo =
`test_soma_zero_vs3bet_investigacao.py` (reprodução) + este relatório. Scratchpad fora do repo. Sem
alteração em ranges, árvores, Stable, anti-colisão ou estratégia-base. Sem push/merge/deploy.

## 7. Direções de correção (NÃO aplicadas — decisão do Eduardo)
1. **Uniformizar o executor Suprema** ao PPPoker: `OUT_OF_RANGE`/sem-recommended facing-bet, não-premium,
   com cartas lidas → FOLD seguro (anti-freeze), em vez de abstenção. (Correção de EXECUÇÃO, não de range.)
2. **(Opcional) Blindar o ramo latente** `recommended=None` para o mesmo piso seguro.
3. **(Separado) Reconciliar `outOfRange` vs solver** se a hipótese for que o range que segue está estreito
   demais — isso é dado de range, exige solver, e não deve ser inferido de `totals`.
