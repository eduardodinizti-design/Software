# F10 — Pacote OVER-FOLD pós-flop (OFFLINE / SOMBRA)

**Frente:** F10 — Pacote over-fold. **Worktree:** `_wt_f10` · branch `frente/f10-overfold-posflop` (base = branch do F3).
**Escopo (Regra 9):** medição + spec OFFLINE do vazamento nº 1 do F3. **ZERO** contato com o caminho vivo; nenhum flag
virado; nada arma. §7 (timing/execução) segue do Eduardo. Prova reprodutível (snapshots + diff) em `F10_prova/`.

> Honestidade: este doc **mede** e **especifica**. O pacote existe como **sidecar de sombra**
> (`postflop_overfold_shadow.py`), **não** importado por `suprema_agente`/`suprema_state`/`table_advisor`/
> `commit_authority` — só pela medição A/B (`ab_overfold.py`). Armar = §7 + palavra do Eduardo, FORA desta frente.

---

## 1. Localização do over-fold (números reais)

Alvo do F3: `scorecard_guia_posflop.py` mede **guia=CALL → advisor=FOLD = 47,0% (86/183)**, concentrado em
`bluff_catch` (43,7%) e ação `call` (28,4%). Reconfirmado nesta worktree (baseline idêntico).

Ferramenta de localização: `f10_localize.py` (reusa a reconstrução de spot do scorecard; guarda o advice completo —
`pot_odds`, `made`, caveat do fold). Fatiamento dos **86** casos:

| Dimensão | Distribuição (top) |
|---|---|
| **Caveat que carimba o FOLD** | **`MARGINAL_BLUFFCATCH_FOLD_DEFAULT_EXPLOITABLE` 56 (65,1%)** · VILLAIN_HAS_INITIATIVE 7 · DIRTY_OUTS 9 · MARGINAL_FOLD_VS_3BET_RANGE 4 · VILLAIN_RANGE_STRONGER 4 |
| **MADE (classe da mão)** | second_pair 31 (36%) · third_pair 19 (22%) · air 12 · board_pair_only 7 · overcards 6 · underpair 6 · low_pair 4 |
| **PREÇO (pot_odds)** | 0,15–0,40 (BIG_BET) 56 (65%) · 0,15–0,25 30 (35%) — **100% a preço PAGÁVEL; nenhum overbet/all-in** |
| **STREET** | FLOP 59 (69%) · TURN 19 (22%) · RIVER 8 (9%) |
| **N_VILÕES** | HU 81 (94%) · 2 = 5 |
| **POS (herói→vilão)** | BB→BTN 56 · BTN→BB 24 · BB→SB 6 |
| **SECTION** | float 39 · bluff_catch 17 · triple_barrel 10 · squeeze 9 · blind_war 6 · multiway 5 |

**Nó dominante (OF-1):** os **56** carimbados por `MARGINAL_BLUFFCATCH_FOLD_DEFAULT_EXPLOITABLE` são, por construção
do ramo do advisor (`postflop_advisor.py` ~linha 874): **par feito bluff-catcher (second/third/low/underpair)
enfrentando UMA aposta, a preço pagável (pot_odds 0,206–0,284), sem range e sem read de vilão** — o advisor **folda
por default assumindo pool que sub-blefa**. O ramo SOFT-FIELD (`MARGINAL_DEFENDE_CAMPO_MOLE_GUIA_CAP14`, ~linha 851)
**já defende** esse nó, mas só quando `soft_field=True`; o corpus roda com `soft_field=False` (campo duro), então o
default-fold domina. **Esse é o over-fold estrutural.**

A **LEI (o guia) ensina CALL** exatamente aqui — notas do próprio corpus:
- *"Qualquer par/A-high com backdoor paga a c-bet"* (blind_war, flop).
- *"Call uma vez: o range de check-raise tem blefes suficientes"* (bluff_catch, flop).

Os demais caveats são outra natureza (draws/air por rule-of-2-and-4; pote de 3bet SPR baixo; iniciativa) — **não** o
default-fold de par feito. Ver §3 (fora do escopo do pacote v1).

---

## 2. Spec da correção — política range × frequência POR CLASSE DE NÓ

### Nó OF-1 — par feito bluff-catcher vs aposta única (ALVO do pacote v1)
- **Gatilho:** `recommended=='fold'` ∧ `made ∈ {second_pair, third_pair, low_pair}` ∧ FLOP/TURN ∧ HU (`n_opp==1`) ∧
  enfrentando **uma aposta** (`facing` ∧ `villain_line ∉ _RAISE_LINES`) ∧ `pot_type != three_bet` ∧
  `0 < pot_odds ≤ _BIG_BET_POT_ODDS (0,40)` ∧ **sem read passivo**.
- **Ação:** FOLD → **CALL**.
- **Frequência:** **MDF**. Enfrentando aposta `B` no pote `S`, defende `MDF = S/(S+B)`; nos tamanhos do nó
  (f≈0,35–0,6 → pot_odds 0,206–0,284) **MDF = 62%–74%**. O par feito (2º/3º) está no **topo** da região de
  bluff-catch → cabe **100%** desse subconjunto dentro do MDF. **Defende 100% do subconjunto feito.**
- **Fonte:** guia (notas do corpus, §1) **[CITADO]**; guia cap.14 p.83 *"par defende o barril de turn 98–100%"*
  (já citado no advisor ~linha 768) **[CITADO]**; MDF — `poker-fundamentos-posflop` **[CITADO]**; piso de preço
  barato já no núcleo (`_CHEAP_POT_ODDS=0,15`, `CHEAP_POT_ODDS_FLOOR_CALL`).

### Carve-outs de segurança (o pacote NUNCA reabre leaks conhecidos)
- **underpair EXCLUÍDO** — protege o call-off −50k (H2N #61; `UNDERPAIR_DEVALUED_FOLD`).
- **RIVER EXCLUÍDO** — ali valem o fold-seguro pool-underbluff e o hero-call próprios do núcleo.
- **multiway EXCLUÍDO** — range de valor domina.
- **raise conhecida / overbet / aposta grande (pot_odds>0,40) EXCLUÍDOS** — não é o nó barato de bluff-catch.
- **read PASSIVO conhecido EXCLUÍDO** — pool que sub-blefa: o fold segue sendo o exploit correto.

### Classes de nó FORA do pacote v1 — **PENDENTE** (não inventa número)
- **OF-2 — pote de 3BET / squeeze (SPR~1,2, 9 casos):** range de valor mais forte, commit-or-fold. Política
  range×freq **PENDENTE** (exige base de solver de pote 3bet).
- **OF-3 — draws / air por equity (DIRTY_OUTS / rule-of-2-and-4, ~32 casos não-par):** decisão por implied-odds
  per-combo. **PENDENTE** (exige solver/implied-odds per-combo).
- **Frequência sub-MDF por COMBO** para sizes maiores (quando MDF<100%): **PENDENTE** (exige solver per-nó). No nó
  OF-1 atual o subconjunto cabe inteiro no MDF, então a frequência é 100% dele — sem necessidade de seleção por combo.

---

## 3. Medição A/B OFFLINE (motor atual × motor + pacote)

Harness: `ab_overfold.py`. A = `advise_postflop` as-is; B = A + overlay puro do pacote (só FOLD→CALL no nó OF-1).
Sobre os **1826** fixtures do guia:

| Métrica | A (motor atual) | B (motor + pacote) | Δ |
|---|---|---|---|
| **(a) Concordância (4 baldes) vs guia** | 1171/1826 = **64,13%** | 1211/1826 = **66,32%** | **+2,19 pp** |
| **(b) Taxa de over-fold** (guia=CALL & advisor=FOLD; base 183) | 86 = **47,0%** | 43 = **23,5%** | **−43 casos / −23,5 pp** |

**Células que mudaram A→B: 48 — TODAS `fold → call`, TODAS dentro do nó OF-1** (invariância: todo caso mudado tem
`fired=True`; nenhum outro balde se move). Efeito enumerado (nada escondido):
- **43 ajudam** (guia=CALL → acerta);
- **2 neutros** (guia=AGGRO → segue desacordo nos dois lados);
- **3 viram desacordo novo** (guia=FOLD → pacote=call) — **listados**:
  - `bluff_catch TURN  Kc5h3s4c Ts3h low_pair    po=0.273`
  - `bluff_catch FLOP  AsKsQd   Kc5c second_pair po=0.276`
  - `bluff_catch FLOP  KhQdTc   Qs5s second_pair po=0.276`
  (par feito em board que **esmaga o range do vilão** — o pacote v1 não lê textura; custo conhecido, 3 contra 43.)

**Prova reprodutível** em `docs/frentes_1612/F10_prova/`: `snapshot_A_motor_atual.txt`, `snapshot_B_motor_pacote.txt`,
`diff_A_B.txt` (exatamente 48 linhas `|fold` → `|call`). Reproduzir:
```
python ab_overfold.py                      # relatório (a)+(b)+(c)+(d)
python ab_overfold.py --snapshot A > A.txt
python ab_overfold.py --snapshot B > B.txt
diff A.txt B.txt                            # 48 mudanças, todas fold->call
```

---

## 4. Arquivos (prova de caminho vivo intocado)

**Criados (sombra/offline; nenhum importado pelo caminho vivo):**
- `postflop_overfold_shadow.py` — pacote (sidecar de sombra; `attach_overfold_shadow` nunca toca `recommended`).
- `ab_overfold.py` — medição A/B offline.
- `f10_localize.py` — localizador do over-fold (fatiamento da §1; `python f10_localize.py --repo .`).
- `test_postflop_overfold_shadow.py` — 7 testes (nó, carve-outs, pureza de sombra, MDF).
- `docs/frentes_1612/F10_PACOTE_OVERFOLD_POSFLOP_2026-12-16.md` (este) + `F10_prova/` (snapshots + diff).

**NÃO tocados (caminho vivo):** `suprema_agente.py`, `suprema_state.py`, `table_advisor.py`, `commit_authority.py`,
`postflop_advisor.py` — e nenhum flag/kill-switch. O pacote não está wired em lugar nenhum da decisão/clique.

---

## 5. O que precisa de decisão do Eduardo (§7)
1. **Armar o nó OF-1?** O pacote derruba o over-fold pela metade (−23,5 pp) com +2,19 pp de concordância global, ao
   custo enumerado de 3 novos desacordos (par feito em board que esmaga o range). Armar = gesto do Eduardo (§7).
2. **Gate de campo/leitura:** o pacote é field-neutro mas read-gated (não sobrepõe read passivo). No vivo, confirmar a
   fonte de `villain_passive`/textura antes de qualquer arme.
3. **OF-2 (3bet) e OF-3 (draws/air):** só avançam com base de solver dedicada (PENDENTE) — não inventar número.
