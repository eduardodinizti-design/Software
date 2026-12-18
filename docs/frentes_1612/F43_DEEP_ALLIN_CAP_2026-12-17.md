# F43 — Vazamento IRMÃO do 4bet: all-in DEEP via cap em `vs_open`/`vs_3bet`

**Data:** 2026-12-17 · **Branch:** `frente/f43-deep-allin-cap` · **Worktree:** `_wt_f43`
**Autora:** Camille (auditora) · **Dono:** Eduardo
**Estado:** PREPARADA — patch + testes na worktree, **aguardando homologação**. Nada armado,
nada mergeado, **nenhum nó do pack/tabela alterado**.

---

## 0. Resumo executivo

Achado da F41: existe um leak **irmão** do 4bet deep, mas **VIVO hoje**. Um nó **DEEP**
(efetivo ≥ 50bb) em `vs_open`/`vs_3bet` cuja ação armazenada é o **`all_in` genérico** cai no
`cap = hero_stack` de `sizing.recommend_size` e **JAMA o stack inteiro (~100bb)** na linha viva —
uma **conversão silenciosa** de "all-in" para "stack inteiro". A guarda da F41 fecha o `four_bet`
*sized* virando stack pelo cap; este caso é a **ação `all_in`** propriamente dita, que **escapa**
da guarda dela (a F41 só trata `four_bet`/`five_bet`, dentro de `fam == RAISE`).

Escopo entregue, em duas partes:
- **(a) Conteúdo de tabela (read-only, NÃO alterado):** enumeração dos nós DEEP cujo stored
  action dominante é `all_in` → vão para **adjudicação da régua**.
- **(b) Conversão do sizing (defeito de código):** guarda em `sizing.py` + consumo em
  `suprema_act.py` → no DEEP o `all_in` genérico **não arma** (ABSTAIN / fallback sem clique) até
  adjudicação; **curto (<50bb) preservado** (jam intacto).

---

## 1. Parte (a) — Conteúdo de tabela (adjudicação da régua, SEM alteração)

Varredura do pack vivo `nvt-ranges-validados.json` (pasta-pai do repo; read-only). Critério:
nós com `spot ∈ {vs_open, vs_3bet}`, `context.stack ≥ 50`, em que `all_in` é a ação **dominante
(argmax de freq)** para alguma mão — ou seja, o que o cérebro recomendaria como `all_in`.

**Resultado: 19 nós. Todos `vs_3bet`, todos stack=100bb, todos modo `pko_icm` (formato pko).
Nenhum nó `vs_open` deep tem `all_in` dominante.** (Superfície mais ampla: 72 nós deep em
`vs_open`/`vs_3bet` *listam* `all_in` como legal — 0 em vs_open, 72 em vs_3bet — mas só nos 19
abaixo o `all_in` é dominante para alguma mão.)

| Eixo | Distribuição |
|---|---|
| Spot | `vs_3bet` (19/19); `vs_open` (0) |
| Stack | 100bb (19/19) |
| Modo/formato | `pko_icm` / `pko` (19/19) |
| Stage | early (13), mid (6) |
| Posição do hero | UTG(3), UTG+1(3), UTG+2(2), LJ(4), HJ(1), CO(3), BTN(2), SB(1) |
| Mãos (ocorrências) | KK(16), AJs(5), AKs(4), ATs(4), **Q5s(1)** |

Nós (id · hero vs 3bettor · mãos com `all_in` dominante):

```
hrc_pkoearly_100:vs_3bet:UTG:BTN:_     UTG  vs BTN  — KK
hrc_pkoearly_100:vs_3bet:UTG:SB:_      UTG  vs SB   — AKs
hrc_pkoearly_100:vs_3bet:UTG+1:BTN:_   UTG+1 vs BTN — AKs, KK
hrc_pkoearly_100:vs_3bet:UTG+1:SB:_    UTG+1 vs SB  — AKs
hrc_pkoearly_100:vs_3bet:UTG+2:BTN:_   UTG+2 vs BTN — KK
hrc_pkoearly_100:vs_3bet:LJ:HJ:_       LJ   vs HJ   — KK
hrc_pkoearly_100:vs_3bet:LJ:CO:_       LJ   vs CO   — KK
hrc_pkoearly_100:vs_3bet:LJ:BB:_       LJ   vs BB   — KK
hrc_pkoearly_100:vs_3bet:HJ:CO:_       HJ   vs CO   — ATs, KK
hrc_pkoearly_100:vs_3bet:CO:BTN:_      CO   vs BTN  — ATs, KK, Q5s   <-- Q5s SUSPEITO
hrc_pkoearly_100:vs_3bet:CO:SB:_       CO   vs SB   — AJs, KK
hrc_pkoearly_100:vs_3bet:BTN:SB:_      BTN  vs SB   — AJs, ATs, KK
hrc_pkoearly_100:vs_3bet:SB:BB:_       SB   vs BB   — AJs, ATs, KK
hrc_pkomid_100:vs_3bet:UTG:BTN:_       UTG  vs BTN  — KK
hrc_pkomid_100:vs_3bet:UTG+1:BTN:_     UTG+1 vs BTN — AKs, KK
hrc_pkomid_100:vs_3bet:UTG+2:BTN:_     UTG+2 vs BTN — KK
hrc_pkomid_100:vs_3bet:LJ:BTN:_        LJ   vs BTN  — KK
hrc_pkomid_100:vs_3bet:CO:SB:_         CO   vs SB   — AJs
hrc_pkomid_100:vs_3bet:BTN:SB:_        BTN  vs SB   — AJs, KK
```

**Observação para a adjudicação:** a maioria (KK/AKs/AJs/ATs) é 5-bet-jam de valor plausível a
100bb em PKO/ICM; o **`Q5s` (CO vs BTN)** destoa — candidato a confronto/limp-trap, mesma família
de suspeitos que a F40 levantou. **Esta frente NÃO altera nenhum desses nós** — a decisão de manter
ou derrubar cada um é da régua (Eduardo). A guarda (b) apenas impede que, **enquanto não adjudicado**,
qualquer um deles seja convertido em jam de ~100bb sem clique.

---

## 2. Parte (b) — Conversão do sizing (defeito de código)

### 2.1 Caminho exato do vazamento (arquivo:linha)

1. `preflop_advisor.py:1808-1811` — fecha o conselho com
   `result['sizing'] = sizing.size_from_reading(result['recommended'], ...)`. Com
   `recommended == 'all_in'` (nó DEEP vs_3bet), a ação entra no sizing.
2. `sizing.py:size_from_reading` → `recommend_size(action='all_in', hero_stack_bb≈100, ...)`.
3. `sizing.py:recommend_size` — `cap = hero_stack_bb` (`sizing.py:93`); a branch de all-in
   (**`sizing.py:106-107` no original**) fazia
   `return dict(action='all_in', size_bb=cap, ...)` → **`size_bb ≈ 100` = stack inteiro**.
   É a **conversão silenciosa** (o nó diz "all-in"; o sizing devolve "stack inteiro").
4. `suprema_act.py:plan_action` — `fam == ALL_IN` (`suprema_act.py:160`) e, com o botão All-in
   legal, `return dict(action=ALL_IN, ...)` (**`suprema_act.py:161-162`**) → **CLICA all-in** de
   ~100bb. **O LEAK.** (Note: esse `return` é **antes** do bloco `fam == RAISE` onde a F41 põe a
   guarda `blocked`→ABSTAIN — por isso o caso `all_in` **escapa** da F41.)

### 2.2 A guarda (patch)

Fronteira **50bb**, espelhando `vs3bet_defense.SHORT_BB` e a própria F41
(`FOURBET_ALLIN_MAX_BB = 50`). CURTO = efetivo < 50 (jam OK); DEEP = efetivo ≥ 50 (bloqueado).

**`sizing.py`** — nova constante `DEEP_ALLIN_MAX_BB = 50.0` e guarda **só do `all_in` genérico**:

```python
if action in ('all_in', 'open_shove', 'vs_open_shove', 'three_bet_shove', 'four_bet_shove'):
    # GUARDA ALL-IN DEEP (F43): so o 'all_in' GENERICO e bloqueado no DEEP. ...
    if (action == 'all_in' and isinstance(hero_stack_bb, (int, float))
            and hero_stack_bb >= DEEP_ALLIN_MAX_BB):
        return dict(action=action, size_bb=None, heuristic=True, blocked=True, deep=True,
                    basis='all_in DEEP bloqueado (efetivo >= %gbb, sem sizing solved) -> fallback sem clique'
                           % DEEP_ALLIN_MAX_BB)
    return dict(action=action, size_bb=cap, basis='all-in', heuristic=False)
```

Os **shoves explícitos** (`open_shove`/`vs_open_shove`/`three_bet_shove`/`four_bet_shove` =
push/fold deliberado do Nash) **não** são conversão silenciosa → seguem jamando mesmo deep.

**`suprema_act.py`** — consumo do contrato `blocked`→ABSTAIN, no bloco `fam == ALL_IN` (antes do
`return ALL_IN`), reutilizando a convenção da F41:

```python
if fam == ALL_IN:
    # GUARDA ALL-IN DEEP (F43): ... reutiliza o contrato blocked->ABSTAIN da F41 ...
    _sz = (advice or {}).get('sizing') or {}
    if _sz.get('blocked'):
        return dict(action=ABSTAIN,
                    reason='ALLIN_DEEP_BLOQUEADO:%s' % (_sz.get('basis') or _sz.get('action')))
    if ALL_IN in legal:
        return dict(action=ALL_IN, reason='all_in')
    ...
```

### 2.3 Diff (resumo)

```
 sizing.py      | 20 ++++++++++++++++++++   (constante DEEP_ALLIN_MAX_BB + guarda na branch all-in)
 suprema_act.py | 10 ++++++++++            (consumo blocked->ABSTAIN no bloco fam == ALL_IN)
 2 files changed, 30 insertions(+)
```

Nenhuma linha removida/alterada fora das inserções — adição pura.

---

## 3. Testes (`test_f43_deep_allin_cap.py`) — nos dois sentidos + regressão

12 testes, todos PASS; `py_compile` OK em `sizing.py` e `suprema_act.py`.

- **DEEP → ABSTAIN:** `all_in` a 100bb → `blocked=True, size_bb=None` (nunca mais cap=100);
  fronteira 50bb bloqueada; `size_from_reading` ponta-a-ponta (vs_3bet 100bb) → blocked;
  `plan_action` com botão All-in legal → **ABSTAIN** (`ALLIN_DEEP_BLOQUEADO`).
- **CURTO → jama (sentido oposto):** `all_in` a 20bb/49bb → `size_bb` = stack (jam), sem blocked;
  `size_from_reading` a 18bb → jam; `plan_action` → **ALL_IN**.
- **Regressão:** shoves explícitos deep **não** bloqueados (jamam); `all_in` sem stack lido
  (None) não bloqueia; `four_bet` intacto nesta branch; `all_in` sem dict de sizing → ALL_IN.

Regressão externa (verde): `test_sizing.py`, `test_suprema_act.py`, `test_suprema_act_jam.py`,
`test_squeeze_sizing.py`, `test_preflop_commit_size.py`, `test_shove_zone_coverage.py`,
`test_vs3bet_premium_short_jam.py` → **151 passed**; `test_preflop_advisor.py` → **75 passed**.

---

## 4. Fronteira Regra 9 — superfície e coexistência com a F41

- **Superfície tocada:** `sizing.py` **e** `suprema_act.py` — a **mesma** da F41. Declarado.
- **Colisão de hunk? NÃO.** Verificado contra `frente/f41-4bet-deep-guarda`:
  - `sizing.py`: a F41 edita o docstring (l.6-8), insere `FOURBET_ALLIN_MAX_BB` após a constante
    `SQUEEZE_ADD_PER_CALLER_MULT`, e reescreve a branch `four_bet`/`five_bet`. A **F43 NÃO toca
    nenhuma dessas linhas**: insere `DEEP_ALLIN_MAX_BB` junto do bloco `OPEN_DEEP_THRESHOLD_BB`
    (≈16 linhas acima da âncora da F41) e edita **só a branch `all_in`** (que a F41 não toca).
    O docstring **não** foi editado pela F43 (de propósito, para não colidir).
  - `suprema_act.py`: a F41 põe a guarda em `fam == RAISE` (após `want_jam`); a **F43 põe em
    `fam == ALL_IN`** (antes do `return ALL_IN`). Blocos disjuntos.
- **Dependência da F41? NÃO (dependência dura).** Cada frente é **autocontida** (producer no sizing
  + consumer no suprema_act): o `four_bet`/`five_bet` cai em `fam == RAISE` (F41); o `all_in` cai em
  `fam == ALL_IN` (F43) e **retorna antes** de alcançar o bloco da F41. As duas **compartilham a
  convenção** `blocked`→ABSTAIN, mas não compartilham linha. **Ordem de merge livre** (F41→F43 ou
  F43→F41); recomendação: manter o mesmo nome de fronteira (50bb) coerente — `DEEP_ALLIN_MAX_BB`
  (F43) e `FOURBET_ALLIN_MAX_BB` (F41) são constantes distintas de mesmo valor, por clareza de
  domínio (all-in genérico vs 4bet/5bet).

**Veredito da fronteira: COEXISTE sem sobrepor.** Não houve colisão real de hunk → não foi
necessário parar nem empilhar forçado.

---

## 5. Proibições respeitadas

- Nenhum merge, nenhum push, **nenhuma aplicação na linha viva**.
- **Nenhum nó do pack/tabela alterado** — a parte (a) é 100% leitura; os 19 nós vão para a régua.
- Edição **só** em `_wt_f43`; `_repo_software` intocado. Agente nasce PAUSED/DRY — nada arma.
- Guarda = **fallback sem clique (ABSTAIN)** até adjudicação, exatamente o padrão da F41.
