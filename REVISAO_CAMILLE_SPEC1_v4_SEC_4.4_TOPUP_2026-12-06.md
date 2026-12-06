# Revisão Camille — §4.4 TOP-UP do Passo 1 (Spec 1 v4) — resumo do diff POR CENÁRIO

**Data:** 2026-12-06 · **Autor do top-up:** Henrique (Claude) por ordem do Eduardo (opção (a)).
**Objetivo deste doc:** dar à Camille a verificação **por cenário** (como ela pediu), casando cada
cenário §4.4 (T1–T11 / G1–G17) com o teste novo que o afirma, a entrada, o resultado esperado e a
âncora no código de produção que o garante — sem renumerar nada do Passo 1.

> Este arquivo é **auxílio de revisão**, NÃO faz parte do Passo 1. O conteúdo do Passo 1 é
> **só arquivos de teste**. A produção (§4.1–§4.3) segue byte-idêntica a `a5f9c97`.

## Coordenadas

- **Branch:** `next/spec1-arvores` · **Base:** `a5f9c97` · **Commit do top-up:** `8dc65d8` (pushado).
- **Diff vs base:** 2 arquivos de teste, **295 inserções / 0 remoções**, **0 `.py` de produção**.
- **Verificar byte-identidade da produção + presença dos testes (remoto):**
  ```
  git fetch origin next/spec1-arvores
  git diff --stat a5f9c97 8dc65d8                 # só os 2 test_*.py, 295+/0-
  git diff a5f9c97 8dc65d8 -- . ':(exclude)test_*.py'   # VAZIO (nenhuma produção)
  git diff a5f9c97 8dc65d8 | grep -E '^-[^-]'     # VAZIO (puramente aditivo)
  ```
- **Numeração:** T1–T11 / G1–G17 = IDs de **cenário** (§4.4). G18–G30 / T12–T13 = IDs dos **testes
  novos** nos arquivos (aditivos). Verificação **por cenário** via o mapeamento abaixo.

## Mapeamento cenário → teste novo (onde mora no arquivo)

| Cenário §4.4 | Teste novo | Arquivo :: classe :: método |
|---|---|---|
| G1 (2ª estampa) | G24 | `test_suprema_act.py :: GateAgressaoPorOrigemTopUp :: test_G24_spec_G1_tree_allin_A3s_nas_duas_estampas_FOLD` |
| G3 | G18 | `… GateAgressaoPorOrigemTopUp :: test_G18_spec_G3_tree_allin_call_amount_zero_FOLD` |
| G6 | G19 | `… :: test_G19_spec_G6_tree_raise_no_teto_FOLD_nunca_allin` |
| G7 (completo) | G25 | `… :: test_G25_spec_G7_premium_AA_call_e_allin_completo` |
| G8 (completo) | G26 | `… :: test_G26_spec_G8_premium_four_bet_completo` |
| G9 | G20 | `… :: test_G20_spec_G9_tree_allin_sem_hero_cards_failsafe_FOLD` |
| G10 | G21 | `… :: test_G21_spec_G10_ponte_widen_defense_vs_sitout_FOLD` |
| G11 | G22 | `… :: test_G22_spec_G11_residual_sb_complete_limped_FOLD_DOC` |
| G12 | G27 | `… :: test_G27_spec_G12_validado_e_borrow_four_bet_RAISE` |
| G13 | G28 | `… :: test_G28_spec_G13_firstin_raise_todos_call_amount_RAISE` |
| G15 | G29 | `… :: test_G29_spec_G15_squeeze_multiway_INALTERADO` |
| G16 | G30 | `… :: test_G30_spec_G16_sem_regressao_call_e_sem_botao` |
| G17 | G23 | `test_suprema_act.py :: DecideAndPlanIntegrado :: test_G23_spec_G17_arvore_fim_a_fim_decide_and_plan_FOLD` |
| T1–T5 | T12 | `test_p0_1_arvore_nao_executavel.py :: ArvoreNaoExecutavel :: test_T12_spec_T1_a_T5_cinco_nos_incl_80_200` |
| T7+T8 | T13 | `test_p0_1_arvore_nao_executavel.py :: TetoDistanciaEnumerado :: test_T13_spec_T7_fora_do_teto_None` + `test_T13_spec_T8_dentro_do_teto_casa` |

*(Cenários T6, T9, T10, T11, G1(base), G2, G4, G5, G7(base), G8(base) já entregues no Passo 1 — não re-tocados.)*

---

## Detalhe por cenário

Convenção: `TADV(rec, cards, **kw)` = conselho de árvore (`origin='CONTEXTUAL_TREE_REFERENCE'`);
`ADV(rec, **kw)` = conselho SEM origin. Prompts: `FACING` (fold/call 500/raise range/all_in; sem
check), `FACING_BOOL` (call booleano → `call_amount=None`), `OPEN` (check legal, sem call),
`NO_BUTTON` (fold/call, sem raise), `CALL0` (call 0 → `call_amount=0.0`, call legal, sem check).
`A3s=['Ah','3h']` (não-premium).

### G18 ← §4.4 G3 — árvore `all_in` não-premium, `call_amount=0`
- **Entrada:** `TADV('all_in', A3s)` + `CALL0`. Assere `call_amount == 0.0` (0 numérico, não `None`).
- **Esperado:** `FOLD`, reason `AGRESSAO_ARVORE_SEM_AUTORIDADE->FOLD`.
- **Âncora:** `suprema_act.py:173-181` (gate por origem) não lê `call_amount`; `_checking_is_free`
  (`:101-110`) devolve False porque `CALL in legal` (via `parse_prompt` `suprema_state.py:121`, `call:0`
  entra como ação legal) → não há check grátis → `FOLD` (`:179-180`). Prova que `0` falsy não confunde.

### G19 ← §4.4 G6 — árvore `raise` com size que bateria o teto
- **Entrada:** `TADV('raise', A3s, sizing={'size_bb':30})` + `FACING` (15000 ≥ max 10000, all_in legal).
- **Esperado:** `FOLD` (`…->FOLD`); explicitamente **≠** `RAISE_NO_TETO->ALL_IN`.
- **Âncora:** o gate (`:173-181`) **precede** a conversão de teto (`:218-219`). Sem origin, o mesmo
  size dá ALL_IN (ver `test_raise_no_teto_vira_all_in`); com origin de árvore não-premium, FOLDA antes.

### G20 ← §4.4 G9 — árvore `all_in` SEM `hero_cards` (fail-safe)
- **Entrada:** `dict(status='ADVICE', recommended='all_in', origin=TREE)` (sem `hero_cards`) + `FACING`.
- **Esperado:** `FOLD` (`…->FOLD`).
- **Âncora:** `_is_premium_cards([])` → False (`decision_contract.py:62-69`, `_cards_ok` falha) →
  `_is_tree and not _is_premium` True → FOLD. Ausência de informação nunca libera agressão.

### G21 ← §4.4 G10 — ponte S17b (`widen_defense_vs_sitout`)
- **Entrada:** base = `TADV('fold', P76s)` com `mix=[three_bet 0.15, fold 0.85]`; estado com
  `board=[]`, `to_call_bb=3.0`, `sitout_positions=['BB']`. Promovido por
  `sitout_steal.widen_defense_vs_sitout`.
- **Assere:** `promoted['recommended']=='three_bet'` **e** `promoted['origin']==TREE` (origem
  **propagada**); depois `plan_action(promoted, FACING)` → `FOLD` (`…->FOLD`).
- **Âncora:** `sitout_steal.py:93-95` usa `dict(advice, recommended=act, …)` → copia o dict inteiro,
  **preserva `origin`**. O gate vê a origin do conselho base → FOLD.

### G22 ← §4.4 G11 — residual `sb_complete` limped (DOCUMENTAÇÃO, §3.4.6)
- **Entrada:** base = `TADV('fold', P76s)` (`scenario='limped'`, `research_only=False` sintético) com
  `mix=[raise 0.20, fold 0.80]`; estado `board=[]`, `positions.hero='SB'`, `to_call_bb=0.5`. Promovido
  por `sb_complete.never_fold_sb_complete` a `raise`.
- **Assere:** `promoted['recommended']=='raise'`, `origin==TREE`; `plan_action` → `FOLD`.
- **Âncora:** `sb_complete.py:64-67` (`dict(advice, recommended='raise', …)` preserva `origin`). O teste
  **documenta** a expectativa atual (gate bloqueia) e o conflito futuro com a LEI do SB-complete; a
  condição de reavaliação (gatilho `research_only=False` nessas árvores) é do Eduardo. Inalcançável ao vivo hoje.

### G23 ← §4.4 G17 — integração fim-a-fim
- **Entrada:** `SupremaTable` vivo (gameinfo+moveturn+prompt `FACING`); conselho de árvore sintético
  (`recommended='all_in'`, `origin=TREE`, `hero_cards=['5h','5c']`) injetado monkeypatchando
  `suprema_state.advise_from_suprema`; chamado via `assistir_suprema.decide_and_plan(t, None)`.
- **Esperado:** `advice['origin']==TREE` e `plan['action']==FOLD` (`…->FOLD`). **Pack-free.**
- **Âncora:** `assistir_suprema.py:42-55` (`decide_and_plan` = `to_table_state` → `advise_from_suprema`
  → `plan_action`). Caminho vivo, não só `plan_action` isolado.

### G24 ← §4.4 G1 (2ª estampa) — árvore `all_in` A3s, `call_amount=500`, nas DUAS estampas
- **Entrada:** `TADV('all_in', A3s, **stamp)` + `FACING`, para `stamp ∈ {tip: commit_authorized=True,
  authority='REFERENCE'}` e `{pós-fix: False, 'NONE'}`.
- **Esperado:** `FOLD` (`…->FOLD`) nas DUAS.
- **Âncora:** o predicado do gate (`:174-176`) lê só `origin` + `hero_cards` — não `commit_authorized`
  nem `authority`. Prova independência do fix do contrato.

### G25 ← §4.4 G7 (completo) — árvore PREMIUM AA: `call` e `all_in`, `call_amount` None **e** >0
- **Entrada:** `all_in` AA nas 2 estampas × {`FACING`, `FACING_BOOL`} → **ALL_IN**; `call` AA
  (`commit_authorized=True`, carve-out) × {`FACING`, `FACING_BOOL`} → **CALL**.
- **Âncora:** gate (`:175-176`) `_is_premium(AA)` True → passa intacto; `all_in` → `:182-184`.
  Para `call`, a família CALL (`:147-161`) paga; premium não é rebaixado. Prova que o gate lê as
  **cartas**, não o carimbo.

### G26 ← §4.4 G8 (completo) — árvore PREMIUM `four_bet` (QQ, AKs, AQ, TT), `call_amount` None **e** >0
- **Entrada:** cada carta × 2 estampas × {`FACING`, `FACING_BOOL`}, `sizing={'size_bb':3}`.
- **Esperado:** `RAISE` com **chips=1500.0** e **preset='3X'** preservados (3bb×500).
- **Âncora:** premium passa o gate; `fam==RAISE` resolve chips/preset em `:190-222`
  (`_clamp_and_preset`). Independe do carimbo e do `call_amount`.

### G27 ← §4.4 G12 — nó VALIDADO + pack BORROW, SEM origin de árvore
- **Entrada:** `ADV('four_bet', sizing 3bb, **stamp)`, `stamp ∈ {authority='VALIDATED',
  commit_authorized=True}` e `{authority='REFERENCE', commit_authorized=True}` (borrow); × {`FACING`,
  `FACING_BOOL`}.
- **Esperado:** `RAISE` (chips 1500/'3X').
- **Âncora:** `_is_tree` False (sem `origin`) → gate `:173-181` não dispara. Documenta que o borrow
  **não é fechado por este gate**: o discriminador é a **ORIGEM**, não `authority='REFERENCE'`.

### G28 ← §4.4 G13 — fallback first-in `raise` (`commit_authorized=True`, `authority='NONE'`, sem origin)
- **Entrada:** `ADV('raise', sizing 3bb, commit_authorized=True, authority='NONE')` × prompts `FACING`
  (>0), `FACING_BOOL` (None, com CALL), `OPEN` (None, sem CALL), `CALL0` (0).
- **Esperado:** `RAISE` (chips 1500) em **todos** os `call_amount`.
- **Âncora:** proteção do first-in = **ausência de `origin`**, não o sinal de aposta. `can_aggress`
  True (`:194`) → retorna RAISE antes do ramo `commit_authorized is False` (`:230`).

### G29 ← §4.4 G15 — squeeze multiway misto (INALTERADO)
- **Entrada:** `ADV('three_bet', sizing 3bb, multiway_approx=True, authority='NONE',
  commit_authorized=False, validated=False)` → RAISE; `ADV('all_in', multiway_approx=True, …)` →
  ALL_IN; × {`FACING`, `FACING_BOOL`}. Squeeze de valor puro (`validated=True`) → RAISE.
- **Esperado:** **INALTERADO** (RAISE/ALL_IN executam como hoje; o S20 NÃO é fechado por esta spec).
- **Âncora:** sem `origin` → gate não dispara. `commit_authorized=False` só age no ramo **sem botão**
  (`:230`); com `raise` legal (`can_aggress`), retorna RAISE antes.

### G30 ← §4.4 G16 — sem regressão (gate de CALL + ramo sem-botão)
- **Entrada (a):** `ADV('call', commit_authorized=False)` + `FACING` → **FOLD**, reason
  `CALL_SEM_AUTORIDADE->FOLD` (gate de CALL existente, `:152-156`, inalterado pelo R1).
- **Entrada (b):** `ADV('raise', sizing 3bb)` + `NO_BUTTON` → **CALL** (`RAISE_SEM_BOTAO->CALL`,
  `:235-237`), legado preservado (== `test_raise_sem_botao_cai_pra_call`; sem origin, sem carimbo).

### T12 ← §4.4 T1–T5 — os 5 nós executáveis (incl. 80/200bb)
- **Nós:** `CO_vs_SB_3bet_50bb`, `CO_vs_SB_3bet_80bb`, `SB_vs_CO_4bet_50bb`, `SB_vs_CO_4bet_80bb`,
  `SB_vs_CO_4bet_200bb`. Mão **não-premium** (55), `to_call_bb=10` (≥2bb, isola o carve-out de
  small-commit).
- **Esperado (invariante forte, via `_assert_nao_executavel`):** `evaluate.authority != 'REFERENCE'`,
  `== 'NONE'`, `execution_allowed=False`, blocker `REFERENCIA_ARVORE_CONSULTIVA_NAO_EXECUTAVEL`;
  `commit_authorized()==False` e `commit_authority_label()=='NONE'`.
- **Âncora:** `decision_contract.py:93,104,170` (origin de árvore excluída de `reference_authority`).
  Pack-free (advices sintéticos; o `node_id` é só rótulo, `evaluate` chaveia por `origin`).

### T13 ← §4.4 T7+T8 — teto `MAX_CONTEXT_DISTANCE = ln(3)` (`preflop_tree_book.py:22`)
Book: vs_3bet 50/80 (ao vivo) + vs_3bet 200 (`research_only=True`) + vs_4bet 200 (ao vivo).
Score = `|ln(depth/tree_depth)| + |ln(to_beat_obs/to_beat_tree)|` (`:156-158`); `best>MAX` → `None`
(estrito, `:162`); `research_only` só entra com `reference_tree_study=True` (`:146`).

**T7 (fora → None):**
| obs | cenário | casa | score | resultado |
|---|---|---|---|---|
| 15bb | vs_3bet | 50 (1.2040 < 1.674 do 80) | **1.2040** | None |
| 500bb | vs_3bet | 80 (1.8326 < 2.3026 do 50) | **1.8326** | None |
| 1000bb | vs_3bet | 80 | **2.5257** | None |
| 700bb | vs_4bet | 200 | ln3.5 = **1.2528** | None |

**T8 (dentro → casa, com ressalvas):**
| obs | cenário | nota | score | resultado |
|---|---|---|---|---|
| 500→200 | vs_4bet (ao vivo) | nó 200 não é research | **0.9163** | casa `N4b200` |
| 500→200 | vs_3bet (ao vivo) | 200 é research → sobra o 80 | 1.8326 | **None** |
| 500→200 | vs_3bet (`reference_tree_study=True`) | 200 entra | **0.9163** | casa `N3b200study` |
| 500→200, to_beat 1.5 | vs_4bet | contraprova | 0.9163+ln1.5 = **1.3218** | None |
| 600→200 | vs_4bet | fronteira inclusiva | **= ln3** exato | casa `N4b200` |

*(Scores validados numericamente; a fronteira usa `assertEqual(abs(log(600/200)), MAX)`.)*

---

## Conformidade de isolamento (§4.4)

- **Testes de árvore:** variam o **carimbo** (duas estampas `commit_authorized/authority`) para provar
  independência do fix do contrato — G24 (A3s), G25/G26 (premium).
- **Testes de não-árvore:** variam `call_amount` ∈ {0, None, >0} para provar independência do sinal de
  aposta — G28 (4 prompts), G29 (FACING/FACING_BOOL), G18 (call_amount=0), G30.
- **Invariante forte (T12):** mão não-premium (55) + `to_call_bb ≥ 2bb` (isola small-commit).
- **Removido da v2 (confirmado ausente):** NÃO há teste do "2º sinal" (`commit_authorized`/`authority`),
  pois o predicado v3 (`suprema_act.py:174-176`) não lê esses campos. A independência do carimbo é
  provada por G24 (duas estampas) e G25/G26 (premium passa sem carimbo relevante).

## Resultados de execução (registrados)

- **Isolado** `test_suprema_act.py` + `test_p0_1_arvore_nao_executavel.py`: **64 passed, 0 skip**
  (13 testes novos rodaram; `test_aa_btn_prompt_ativo` e G23 passaram).
- **Regressão:** `test_preflop_fallback_hand_aware.py` (P4, 19) + `test_preflop_cold3bet_deep.py`
  (P0.3, 42) + `test_commit_authority_fase0.py` (19) = **80 passed** (com packs presentes).
- **Prova relativa (tip→branch):** diff `a5f9c97..8dc65d8` = só os 2 `test_*.py`, puramente aditivo,
  **0 produção** → P4/P0.3 e as 5 falhas pré-existentes do ticket `957af5a` ficam inalteradas por construção.

## Ponto que pode exigir decisão

- **G22 (§4.4 G11)** é, por desenho, **teste de documentação**: registra que o gate hoje BLOQUEIA a
  promoção do SB-complete sobre árvore e sinaliza o conflito futuro com a LEI do SB-complete. A
  condição de reavaliação (gatilho `research_only=False` nessas árvores) é do Eduardo. Não é regressão
  do comportamento vivo (inalcançável ao vivo hoje).
