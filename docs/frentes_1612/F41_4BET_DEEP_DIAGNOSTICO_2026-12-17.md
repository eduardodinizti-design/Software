# F41 — Diagnóstico do 4bet deep + guarda preparada (NÃO aplicada)

**Data:** 2026-12-17 · **Branch/worktree:** `frente/f41-4bet-deep-guarda` (`_wt_f41`)
**Estado:** patch + testes NA WORKTREE, aguardando homologação do Eduardo. **Nada arma. Sem merge, sem push, sem toque em tabela/pack.**

---

## 1. O problema

A regra de sizing **"4bet = all-in"** é incondicional: vale igual no curto e no deep. A 50bb+ um 4bet
sized (não-jam) é obrigatório, mas o código manda o stack inteiro — um 4bet deep sai como **all-in
automático**, que é commit cego de ~100bb num spot que pede reraise dimensionado.

## 2. Onde o 4bet vira all_in (arquivo:linha)

### 2.1 Raiz — `sizing.py` (regra de sizing)
Antes do fix, o ramo `four_bet` de `recommend_size` (originalmente **`sizing.py:129-130`**):

```python
if action == 'four_bet':
    return dict(action='four_bet', size_bb=cap, basis='4bet all-in (solver)', heuristic=False)
```

`cap = hero_stack_bb` (`sizing.py:93`). Logo `size_bb` = stack inteiro = **all-in, sem nenhum gate de
profundidade**. A 50bb, 100bb ou 200bb, o 4bet vira jam. Esta é a origem exata da regra "4bet = all-in".

Observação: um **4bet-jam de curto legítimo** também tem nome próprio de ação — `four_bet_shove` — tratado
no ramo da família all-in (`sizing.py:106-107`), que continua jam por construção (é um shove por nome).

### 2.2 Costura do advisor — `preflop_advisor.py:1808-1811`
O conselho é dimensionado aqui, no fim de `advise_table`:

```python
if result.get('recommended'):
    result['sizing'] = sizing.size_from_reading(result['recommended'], table_state,
                                                positions['hero'], spot.get('opener'),
                                                stage=kwargs.get('stage'))
```

`size_from_reading` → `recommend_size(action, ...)`. Se `recommended == 'four_bet'`, cai no ramo 2.1 e
devolve all-in. **`recommended` vem do mix do pack** (`preflop_advisor.py:785`:
`max(mix, key=frequency)['action']`).

### 2.3 Execução — `suprema_act.py` (planejador)
`four_bet`/`five_bet` entram em `_FAM_RAISE` (`suprema_act.py:29`) → família `RAISE`. Em `plan_action`,
`_target_chips` lê `sizing.size_bb` (`suprema_act.py:56-66`). Dois caminhos perigosos se o size não
resolve: se `size_bb` é número grande → clampa ao topo e vira `ALL_IN` (`suprema_act.py:196-197`); se
`size_bb` é `None` → `target = rr['min']` = **min-raise** (`suprema_act.py:182-183`). Ou seja: nular o
size **não** basta — sem guarda explícita o 4bet deep ou jama ou dá min-raise. Os dois são clique.

### 2.4 Reachability hoje (por que é guarda PREPARADA, não hotfix de produção)
- O **pack vivo** (`strategy_data/preflop_hrc/nvt-preflop-hrc-20261114.json`) representa a agressão
  vs_3bet como **`all_in`** (`legalActions: ["call","all_in","fold"]`), **não** como `four_bet` sized.
  Varredura: nenhum nó do pack contém a string `four_bet` (0 ocorrências em 106 JSONs).
- `vs3bet_defense.py` (que decide `'4bet'`/`'jam'`, inclusive ramos **DEEP** —
  `OFFSUIT_ABROADWAY_OOP_4BET_DEEP` em `vs3bet_defense.py:204`, `AX_SUITED_4BET_BLUFF_VS_POLAR` em :199)
  é **SHADOW**: só o teste o importa (`import vs3bet_defense` só em `test_vs3bet_defense.py`). Não está
  costurado no `advise()` vivo.
- `five_bet` só aparece em estudo/sombra: `preflop_tree_book.py:43` (rótulo de cenário) e
  `shadow_mode.py:53` (mapa de família). Nenhum emissor vivo.

Conclusão: **hoje o `four_bet`/`five_bet` sized não é emitido na linha viva** — a regra 2.1 é uma
**mina latente**. Ela dispara no instante em que qualquer nó/modulo (promoção do `vs3bet_defense`, nó de
4bet sized no pack, árvore de `vs_4bet`) passar a emitir `recommended='four_bet'`/`'five_bet'` no deep.
A guarda fecha a mina **antes** disso. (O leak IRMÃO — `all_in` de vs_3bet em nó deep, `sizing.py:106-107`
→ cap — existe na linha viva mas é ação `all_in`, não a regra "4bet=all-in"; fica **fora do escopo** desta
frente e **sinalizado** no §6 como frente futura.)

## 3. A separação curto × deep × 5bet (onde cada um começa/termina, em bb)

Fronteira única = **50bb efetivo**, espelhando `vs3bet_defense.SHORT_BB = 50` ("< 50bb = curto, começa a
haver 4bet-jam") e a própria F41 ("4bet a 50bb+" = zona do bug). Constante nova:
`sizing.FOURBET_ALLIN_MAX_BB = 50.0`.

| Faixa (efetivo) | 4bet | 5bet |
|---|---|---|
| **CURTO** — `< 50bb` (zona de commit; abaixo de ~25bb é push/fold puro) | **all-in** (jam) — preservado | **all-in** (jam) |
| **DEEP** — `>= 50bb` | **BLOQUEADO** → fallback sem clique (ABSTAIN) | **BLOQUEADO** → fallback sem clique (ABSTAIN) |

- **Curto:** o 4bet/5bet é commit — all-in é correto e **continua** exatamente como antes.
- **Deep:** não existe sizing de 4bet solved; a guarda **não jama e não min-raisa** — devolve bloqueio e o
  planejador ABSTÉM (sem clique) até existir sizing próprio de 4bet deep homologado.
- **5bet** espelha o 4bet (curto = jam, deep = bloqueado), conforme pedido.

## 4. A guarda (descrição + diff)

Duas camadas, ambas **fora** de `preflop_advisor.py` e **fora** de tabelas/packs:

**Camada 1 — `sizing.py` (raiz da regra).** Ramo `four_bet` vira `('four_bet','five_bet')`; no deep
(`hero_stack_bb >= FOURBET_ALLIN_MAX_BB`) devolve `size_bb=None, blocked=True, deep=True` com `basis`
explicando; no curto devolve o all-in de sempre (`size_bb=cap`).

```python
if action in ('four_bet', 'five_bet'):
    if isinstance(hero_stack_bb, (int, float)) and hero_stack_bb >= FOURBET_ALLIN_MAX_BB:
        return dict(action=action, size_bb=None, heuristic=True, blocked=True, deep=True,
                    basis='%s DEEP bloqueado (efetivo >= %gbb, sem sizing solved) -> fallback sem clique'
                           % (action, FOURBET_ALLIN_MAX_BB))
    return dict(action=action, size_bb=cap, heuristic=False,
                basis='%s all-in (solver, curto < %gbb)' % (action, FOURBET_ALLIN_MAX_BB))
```

**Camada 2 — `suprema_act.py` (seam de execução, ponto do "sem clique").** No início da família `RAISE`,
se o sizing veio `blocked` (e não é um jam por slider não-lido), devolve **ABSTAIN** em vez de min-raise:

```python
if fam == RAISE:
    _sz = (advice or {}).get('sizing') or {}
    if _sz.get('blocked') and not want_jam:
        return dict(action=ABSTAIN,
                    reason='4BET_DEEP_BLOQUEADO:%s' % (_sz.get('basis') or _sz.get('action')))
    rr = table.prompt.get('raise_range') or {}
    ...
```

Por que as duas camadas: nular o size na raiz não impede o clique (seam cairia em min-raise,
`suprema_act.py:182-183`). A camada 2 transforma o bloqueio em **no-click** real (ABSTAIN), que é o
fallback pedido. O 4bet **curto** não vem `blocked` → segue o fluxo normal e jama.

## 5. Testes (3 provas pedidas + unidade da raiz) — TODOS PASSAM

`py_compile`: `sizing.py`, `suprema_act.py`, `test_sizing.py`, `test_suprema_act.py` → OK.

Raiz (`test_sizing.py`):
- `test_four_bet_curto_all_in_deep_bloqueado` — 35bb/49bb → all-in; 50bb/100bb → `size_bb is None` + `blocked`.
- `test_five_bet_curto_all_in_deep_bloqueado` — 30bb → all-in; 80bb → bloqueado.
- (o antigo `test_four_bet_is_all_in`, que afirmava all-in a **50bb**, foi substituído — 50bb agora é a
  zona do bug que a F41 bloqueia; o "continua all-in" migrou para stack curto 35/49bb.)

Seam end-to-end (`test_suprema_act.py`), cérebro(`sizing.recommend_size`) → `plan_action` num prompt real:
- **4bet CURTO continua all_in** — `test_4bet_curto_continua_all_in` (35bb → `ALL_IN`).
- **4bet DEEP bloqueado** — `test_4bet_deep_bloqueado_abstain` (100bb → `ABSTAIN`, reason `4BET_DEEP_BLOQUEADO`).
- **5bet DEEP bloqueado** — `test_5bet_deep_bloqueado_abstain` (100bb → `ABSTAIN`).

Resultado: `test_sizing.py` + `test_suprema_act.py` → **34 passed**. Regressão
(`test_preflop_advisor, test_scenarios, test_roteamento, test_action_coordinator, test_vs3bet_defense,
test_squeeze_sizing, test_preflop_commit_size`) → **146 passed**.

## 6. Sinalizações / frentes futuras
- **`preflop_advisor.py` NÃO foi tocado** (superfície da F33). Toda a guarda vive em `sizing.py` +
  `suprema_act.py`.
- **`suprema_act.py` tocado** (seam de execução; não é tabela/pack nem advisor). Não há outra frente
  ativa declarada dona dessa superfície — **sinalizo para coordenação de ordem de merge** (regra 9).
- **Frente futura (fora do escopo F41):** o `all_in` de `vs_3bet`/`vs_open` em nó **deep**
  (`sizing.py:106-107` → cap) é o leak irmão na linha viva hoje (ação `all_in`, não `four_bet`). Pede
  decisão própria — se um nó deep recomenda `all_in` sobre 3bet, hoje jama 100bb. Não corrigido aqui.
- Quando existir **sizing de 4bet deep solved**, o deep deixa de ser `blocked` e passa a devolver o size
  próprio — a guarda é o degrau até lá, não o estado final.

---
*Patch e testes prontos na worktree; aguardando homologação. Nada arma.*
