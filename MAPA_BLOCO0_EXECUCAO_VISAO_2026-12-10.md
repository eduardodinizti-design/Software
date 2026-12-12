# MAPA + PLANO — Bloco 0 (execução por visão, trava de turno, seq. de raise)

**Data:** 2026-12-10 · **Branch:** `next/fix-henrique2.0-1012`
**Objetivo:** matar o `ABSTAIN_NO_ACTION_UI` (9/24 ≈ 37,5% na sessão nº 2 — o cérebro decidiu certo e **não clicou**), **sem** trocar morte-por-abstenção por clique-fora-de-hora.
**Estado:** terreno levantado (leitura pura). **Nada implementado.** Aguarda verificação da Camille no artefato (Bloco 1) antes de codar.

---

## 1. Caminho de execução (produtor → fila → worker)

```
prompt REAL (Frida net) → SupremaTable.hero_turn_active=True  [suprema_state.py:229-231]
   → on_state → advisor decide → auto_emit(state, advice, plan, hero)  [suprema_agente.py:325]
       → anti-thrash (1 ação por sala/mão/rua)                         [:339-352]
       → click_q.put((ts, plan, hwnd, ri, nr, posflop, act, tocall, delay, tag,
                       (revalidate_fn, hand_id)))                       [:425-426]
           → _click_worker (thread desacoplada do callback Frida)       [:150]
               → stale-check / lobby-guard / think                     [:158-199]
               → VISÃO: window_detect → preclick_allows                 [:224-225]   ← AQUI o abstain
                     se não-ok → print ABSTÉM + save_abstain_shot + continue [:226-240]
               → route_click_screen (FOLD/CALL = centro real)          [:241]
               → re-validação anti-stale (mão/to_call)                  [:260-278]
               → click sob árbitro de cursor                           [:286-297]
```

Revalidação viva: `revalidate_fn = (lambda r=room: _live_snap(r))` [:838]; `_live_snap` devolve hoje **`(hand_id, to_call_bb)`** [:733-745] lendo `router.table(room).to_table_state()`.

---

## 2. Onde o turno é PROVADO (e por que a trava da Camille já vale)

**A prova de turno é de PROTOCOLO, não de visão** — `SupremaTable.hero_turn_active` = `countdown.seat == hero_seat` [`suprema_state.py:229-236`]; `legal_actions()` só retorna ações com a vez ligada [`:416-418`]. O `action_buttons.py` declara no topo: *"observation only, **never hero-turn proof**"* e separa `PRESELECTION_ROW` (pré-turno, anula todas as ações) de `EXPERIMENTAL_BUTTON_ROW` (vez real) [`action_buttons.py:1, 84-94`].

A trava da Camille (*"o painel de preseleção sozinho NÃO prova turno; ele aparece antes da vez"*) **já está blindada** e provada por teste: `test_suprema_turn_gate.py::test_prompt_preacao_com_relogio_em_vilao_nao_liga_a_vez` — prompt de pré-ação com o relógio num vilão **não liga a vez** (é o bug "clique antes da vez" do Eduardo 02/12). ⇒ **o Bloco 0 NÃO vai tratar painel de preseleção como turno.** O turno continua sendo `hero_turn_active`; a visão é só a *affordance* de clique.

---

## 3. Onde nasce o `ABSTAIN_NO_ACTION_UI` e por quê

- Guarda pura: `suprema_action_vision.preclick_allows(action, det)` → `state=='NONE'` ⇒ `(False, 'ABSTAIN_NO_ACTION_UI')` [`suprema_action_vision.py:300-301`].
- `state='NONE'` vem de `detect_action_ui` quando acha menos de 2 caixas-botão no rodapé (`len(row) < 2` → `NO_BUTTON_ROW`) [`:146-147`]. Varredura HSV por forma/cor (verde/laranja/vermelho/roxo) + filtros anti-feltro [`:80-107`].
- Emitido no worker [`suprema_agente.py:226-240`]: **uma** `window_detect`, e no primeiro miss → `continue` (abstenção **silenciosa e imediata**, sem re-scan). É a causa raiz dos 37,5%.

Filosofia atual (correta, manter): *"clicar errado é pior que abster; nunca travar por achismo"* (FAIL-OPEN) [`:289`]. O Bloco 0 **não** afrouxa isso — só troca "miss único → desiste" por "miss → re-tenta dentro do relógio → só então falha ALTA".

---

## 4. Plano do Bloco 0 (aterrado no código)

### 0.1 — Autoridade de turno = estado; visão = affordance
- **Não** mexer no turno: ele já é `hero_turn_active`. A fila só recebe ação porque um prompt REAL ligou a vez (produtor). Nenhuma mudança que faça preseleção virar turno.

### 0.2 — Re-scan com backoff DENTRO do relógio (substitui o abstain imediato)
Ponto único de cirurgia: `suprema_agente.py:224-240`.
- Trocar a chamada única por um **laço limitado**: `window_detect` → se `preclick_allows` não-ok **e** a causa é `ABSTAIN_NO_ACTION_UI` (state NONE = barra não achada) → re-capturar (novo `_oneshot`) e reler com backoff **150ms, 300ms, 600ms…** até o teto.
- **Teto do relógio:** `min(N tentativas, X% do countdown.sec restante)`. Hoje o worker não recebe o relógio → **estender `_live_snap`** para devolver também `hero_turn_active` e o `sec` restante (ou criar `_live_turn(room)`); exige guardar `countdown.sec`+timestamp na `SupremaTable` (hoje ela guarda só `_turn_seat` [`suprema_state.py:218`]).
- **Guarda de turno no laço:** antes de cada re-tentativa, confirmar que **ainda é a vez** (`hero_turn_active` via `_live_turn`) — se a vez caiu (vilão/relógio), **parar sem clicar** (não é FALHA; o spot acabou).
- **Esgotou o relógio com a vez ainda ligada:** `[AG] FALHA_EXECUCAO_UI` (log ALTO) + `save_abstain_shot` já existente [`:234-237`], renomeado/rotulado como FALHA com causa. **Nunca** o `ABSTAIN_NO_ACTION_UI` silencioso.
- `PRESELECTION_ROW`/`BET_PANEL`-para-clique-único **continuam** abstendo (não são miss; são UI legítima de outro momento).

### 0.2b — Revalidação no instante do clique (estender o que já existe)
- O worker já reletê mão/to_call e aborta stale [`:260-278`]. **Estender** para reconfirmar `hero_turn_active` no clique (via `_live_turn`): se a vez caiu entre o fim do re-scan e o clique → aborta. `decision_identity` [`action_coordinator.py:53-60`] permanece a base do IDENTITY_CHANGED.

### 0.3 — Sequência de raise (revisar, não reabrir)
- `raise_sequencer.py` já gate-ia `NAO_E_VEZ_DO_HERO` [`:273`] e `raise_panel.py`/`detect_action_ui` já detectam `BET_PANEL` + `targets` (presets/confirm/±). Bloco 0 revisa se o re-scan/backoff também cobre a **abertura do painel** (Aumentar → painel → preset/slider → Confirmar) dentro do relógio; provável reaproveitamento direto.

---

## 5. Bateria de aceite (fonte = estados REAIS da sessão nº 2)

- Insumo: dumps `logs/suprema_raw/*.jsonl` da sessão (preservados) + fixtures de visão `research/suprema_cocos/fixtures/action_buttons_2911/`.
- Casos obrigatórios:
  1. **Turno ligado + barra achada na 1ª** → executa (sem regressão).
  2. **Turno ligado + 1º miss, barra aparece no backoff** → re-scan → executa; `ABSTAIN_NO_ACTION_UI = 0`.
  3. **Turno ligado + barra nunca aparece até o teto** → `FALHA_EXECUCAO_UI` com causa + screenshot (não silencioso).
  4. **Relógio no vilão / preseleção** → **não** clica (trava da Camille), sem FALHA.
  5. **Vez cai durante o backoff** → para sem clicar.
  6. **Vez cai entre re-scan e clique** → aborta no clique.
- Métrica de saída: `ABSTAIN_NO_ACTION_UI = 0` nos estados da bateria (vira execução ou FALHA com causa).

---

## 6. Arquivos a tocar (cirúrgico)
- `suprema_agente.py` — laço de re-scan no worker [`224-240`]; reconfirmar turno no clique [`260-278`]; consumir relógio/turno de `_live_turn`.
- `suprema_state.py` — guardar `countdown.sec`(+ts) p/ orçamento; expor turno+relógio vivo.
- `suprema_agente.py::_live_snap` [`733-745`] — enriquecer o snapshot (ou novo `_live_turn`).
- (revisar) `raise_sequencer.py` / `suprema_action_vision.py` — cobertura do painel no backoff.
- Testes: `test_suprema_action_vision.py`, novo `test_rescan_backoff`, extensão de `test_suprema_turn_gate.py`.

## 7. Decisões de DESIGN para a Camille (antes de codar)
1. **Parâmetros do backoff:** N tentativas e X% do relógio (sugestão inicial: N=4, passos 150/300/600/1200ms, teto ≤ 40% do `countdown.sec`). 
2. **Guardar `countdown.sec` na `SupremaTable`?** (preciso do relógio restante p/ orçar; hoje só `_turn_seat`).
3. **Rótulo/arquivo do `FALHA_EXECUCAO_UI`** (naming do screenshot + agregação no relatório da sessão).

## 8. O que o Bloco 0 NÃO fará (trava Camille, registrada)
- Não tratará `PRESELECTION_ROW`/painel de preseleção como prova de turno.
- Não ligará a vez por prompt de pré-ação com o relógio no vilão.
- Não afrouxará o FAIL-OPEN "clicar errado é pior que abster": o re-scan só re-tenta **com a vez confirmada**; fora da vez, não clica.

*Relaciona: `SPEC_BLOCO0_DIFFS_BLOCO1_HENRIQUE2.0_2026-12-10.md` (spec aprovada do Bloco 0) · `LAUDO_ENTREGA_BUILD_BLOCO1_2026-12-10.md`.*
