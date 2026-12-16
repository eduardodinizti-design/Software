# F13 — Sourcing de solver OF-2 / OF-3 (OFFLINE, SÓ DADOS)

**Frente:** F13 — sourcing de solver. **Worktree:** `_wt_f13` · branch `frente/f13-sourcing-solver`.
**Escopo (Regra 9):** PRODUZIR a base de dados (packs) para as duas classes de nó que o F10 marcou PENDENTES
por falta de base de solver — **OF-2** (pote de 3bet, SPR~1,2) e **OF-3** (draws/air por equity/implied-odds por
combo). **Zero política escrita no motor.** Nada arma, nada é wired na decisão. Procedência rotulada POR ITEM;
tudo que o solver local não cobre vira **LACUNA/PENDENTE explícita — sem fabricar número.**

> Insumo: `_wt_f10/docs/frentes_1612/F10_PACOTE_OVERFOLD_POSFLOP_2026-12-16.md` (§2 classes fora do pacote v1;
> §5.3 "OF-2 e OF-3 só avançam com base de solver dedicada — não inventar número").

> ## CARIMBOS DE HOMOLOGAÇÃO (Eduardo, 16/12 — via Camille)
> 1. **OF-1 — gate de textura OFF é o DEFAULT CONFIRMADO.** O solver fecha nas **duas profundidades (38bb e
>    25bb)** que o par feito paga a c-bet em board que esmaga o range (§7.3 / §7.5 R1); o gate de textura **não se
>    sustenta**. Decisão do Eduardo: mantém OFF. Resíduo de OF-1 encerrado (salvo o nó de turn, agora rodado — §7.6 R4).
> 2. **OF-2 — ranges fundados HRC chip-EV 25bb HOMOLOGADOS como premissa.** O que era "premissa declarada" vira
>    **premissa homologada (Eduardo)**: `founded_hrc25_spr_sweep` (vs_open SB:BTN 3bet / vs_3bet BTN:SB call). A
>    premissa antiga fica preservada em `entries_premise` (rotulada, 1ª passada). Consumo segue §7 — nada no motor.
> 3. **Squeeze 3-way até o flop — LACUNA ACEITA (Eduardo).** A lacuna dura (TexasSolver v0.2.0 é heads-up; 3-way
>    até o flop insolúvel) fica **declarada**, **sem busca de solver multiway por agora**. `multiway_dead_money`
>    cobre só o caso caller-folda (dead money, HU). Não se aproxima o 3-way real.
> 4. **SPR <0,7 / >2,0 e filtragem de range do turn — PENDENTE (Eduardo), SEM rodadas novas.** Ficam registrados
>    como pendentes; nenhum solve adicional autorizado por agora.
> 5. **Refinamento candidato do OF-1 (registro de spec).** O **carve-out de turn low-pair** (lastro do §7.6 R4 —
>    par baixo folda ~95% à barrela, fold CORRETO, classe distinta do flop 2nd-pair-forte que paga) entra como
>    **refinamento CANDIDATO a quando o §7 do OF-1 abrir** — nota de candidatura, **NÃO política ligada**. Gravado
>    na spec do pacote: `of1_residue_solver.json` → `pack_spec_notes.carve_out_turn_low_pair_CANDIDATO`.

---

> **ATUALIZAÇÃO (rodadas TexasSolver autorizadas):** o §0 abaixo valia para a worktree. Depois um binário
> TexasSolver **foi localizado na máquina** e as rodadas CFR foram executadas — ver **§7 (Rodadas TexasSolver)**
> e os packs `*_solver.json`. O §0 fica como registro da primeira entrega (guia + enumerador).

## 0. Restrição de sourcing (primeira entrega — guia + enumerador)

**Na worktree não havia binário TexasSolver / estudo CFR de pote 3bet.** Os packs de solver que já existem em
`strategy_data/postflop_solver/` (`btn_vs_bb_*`, `as7d2c_pr12_*`, `sb40_srp_*`) são **todos de pote single-raised
(SRP)**, importados de estudos externos por `import_texas_srp.py` — **nenhum cobre pote de 3bet nem mix por combo
de draw**. Portanto:

- **Não produzi nenhuma frequência GTO nova de CFR.** Isso seria fabricar.
- O que **dá para produzir sem fabricar** eu produzi: (a) a **decisão + limiar do GUIA** para OF-2 (o corpus já
  carimba "SPR ~1,2"); (b) **equity real por enumeração** para OF-3, usando o avaliador próprio do projeto.
- O que o solver local **não cobre** está listado em **§4 (LACUNAS)**.

---

## 1. OF-2 — pote de 3BET, SPR~1,2 (commit-or-fold)

**Pack:** `strategy_data/postflop_solver/of2_3bet_spr_guide.json` — schema `nvt-of2-3bet-spr-guide.v1`,
`grading="guide_decision"` (decisão do guia, **não** frequência GTO).

**Config do nó (registrada no pack):** `pot_type=three_bet`; `street=FLOP`; `spr_target_of2=[1.2,1.5]`;
`pot_bb_flop=18.0` (de `scorecard_guia_posflop.POT_3BET`, com SPR~1,2 declarado pelo guia); família = squeeze
(3bettor vs open).

**Fonte / procedência (por item):** seção `squeeze` do corpus `fixtures/guia_posflop_fixtures.json`. Cada entry
carrega `corpus_index`, `board`, `hero_hand`, `spr_bucket`, `guide_action`, `guide_note` (o limiar textual) e
`provenance = "GUIA corpus ... idx=N secao=squeeze"`. **Zero fabricação** — transcreve a decisão e o limiar que o
guia já enuncia.

**Conteúdo:**
- `entries_of2_spr_low` — **15 nós** SPR~1,2/1,5 (o alvo OF-2). Ações do guia: **all_in 7, call 6, check_fold 2.**
- `entries_all_squeeze_context` — os **43** nós squeeze (inclui a linha do agressor e o degrau SPR~3, p/ contexto).

**Limiares de equity que o próprio guia enuncia** (campo `equity_thresholds_from_guide`):
- par baixo / A-high: **~17–20%** (notas idx 1461/1480/1487);
- draw enfrentando o shove: **odds contra ~25–33% são boas** (notas idx 1466/1483).

Ou seja, o guia trata OF-2 como **commit-or-fold por classe de mão**: top pair+/segundo par com SPR baixo →
all-in; par baixo/A-high/draw → call se a equity cobre ~17–33%; board que esmaga o range do squeeze (baixo/
conectado) com air → check-fold.

**LACUNA OF-2 (no pack, campo `LACUNA`):**
- `cfr_frequency_per_combo` — **PENDENTE**: o **mix GTO** (frequência call/fold por combo perto do limiar) exige
  um estudo CFR de pote 3bet que **não existe localmente**. O guia dá a decisão e o limiar, não o mix per-combo.
- `range_do_vilao_per_combo` — **PENDENTE**: o corpus dá a classe de mão + ação, não o range ponderado do 3bettor.

---

## 2. OF-3 — draws / air por equity / implied-odds por combo

**Pack:** `strategy_data/postflop_solver/of3_draw_equity.json` — schema `nvt-of3-draw-equity.v1`,
`grading="equity"`.

**Método (registrado no pack, campo `method`):**
- **equity:** enumeração Monte Carlo com o **avaliador próprio do projeto** `preflop_equity.eval7` (avaliador exato
  de 7 cartas) via `preflop_equity.equity_vs_range`, **semente fixa** (`iters=40000, seed=0`) → determinístico.
  **REUSO** do motor de equity existente (Regra 2), não duplico pipeline.
- **required_equity (pot-odds):** `preflop_equity.required_equity(to_call, pot)` = `to_call/(pot_na_mesa+to_call)`.
- cada combo traz `equity_mc_spread_pp` (|seed0 − seed1|, ~±0,3pp) como prova de estabilidade do Monte Carlo.

**Preços do nó (campo `prices`)** — batem com o F10 (`f/(1+2f)`):

| Preço | fração aposta | pot_odds | fonte |
|---|---|---|---|
| srp_small | 1/3 | **0,20** | F10 nó bluff-catch SRP |
| srp_half | 0,5 | **0,25** | F10 nó bluff-catch SRP |
| srp_big | 0,6 | **0,273** | F10 (pot_odds~0,284) |
| 3bet_shove_spr1.2 | shove | **0,30** | guia squeeze SPR~1,2 (odds ~25–33%) |

**Config por board (registrada):** 4 boards **ancorados em fixtures reais** do corpus (`anchor_corpus`) + no nó
OF-3 do F10; `villain_value_range_declared` (rótulos de mão) + `villain_combos_count`. **21 combos** de draw/air.

**Procedência por combo (campo `provenance`):**
- `equity` = **ENUMERAÇÃO** (preflop_equity, iters/seed registrados) — número **real** dado o input.
- `villain_range` = **PREMISSA DECLARADA** por nós (range de valor/commit do vilão no board) — **NÃO é range GTO
  de solver**. Rótulo honesto: a equity é real; a escolha do range não é GTO.
- `rule_of_2_and_4` = cross-check do guia (heurística de outs), não usado como número do pack.

**Auto-auditoria:** cada combo traz `hero_flop_category` (0=carta alta, 1=par). Todos os 21 combos draw/air são
**categoria 0** — nenhum "draw" é mão feita mal rotulada (o teste trava isso).

**Leitura do dado (equity vs limiar, descritiva — NÃO é política):** no shove SPR~1,2 (pot_odds 0,30) a equity
separa limpo: nut/flush draw (~34–42%), OESD (~29–33%) e combo draw (~52–54%) **cobrem** → pagar; two-overcards
(~12–21%) e air (~3–10%) **não cobrem** → foldar. Isso **confere** com o guia (draw paga SPR~1,2; air folda) — mas
é só o dado de equity×limiar, **não** o mix nem uma decisão wired.

**LACUNA OF-3 (no pack, campo `LACUNA`):**
- `villain_range_gto` — **PENDENTE**: range do vilão é premissa declarada, não saída de CFR.
- `mix_frequency` — **PENDENTE**: frequência GTO call/fold quando `equity ≈ pot-odds` exige CFR per-nó.
- `turn_river_runout` — **PENDENTE**: equity é all-in até o showdown; linha por carta de turn/river não destilada.

---

## 3. Como uma política futura consumiria (nota de consumo)

> **Nenhuma destas conexões existe hoje.** São o contrato de consumo para quando o Eduardo autorizar (§7).

- **OF-2:** ler `guide_action` por `(classe de mão, spr_bucket)` como commit-or-fold, e cruzar a equity do combo
  (pack OF-3 / enumerador) contra o limiar `~17–33%` de `equity_thresholds_from_guide`. O mix per-combo fica
  **em aberto** até o CFR de 3bet (LACUNA §4).
- **OF-3:** ler `equity_vs_declared_value_range` por combo e comparar com `pot_odds_required` do preço do nó
  (`equity_covers_potodds` / `margin_pp`) para a decisão de pagar draw/air por implied-odds; aplicar
  `implied_odds_note` (SPR~1,2 → implied-odds ~0, commit-or-fold; SRP flop → implied-odds positivas p/ draws nut).
- Ambos os packs seguem o padrão dos packs SRP existentes (JSON em `strategy_data/postflop_solver/`,
  `schema`/`grading`/`context`, `execution` nunca ligada) — consumo por um sidecar de **sombra**, como o F10.

---

## 4. LACUNAS consolidadas (o que o solver/guia NÃO cobriu)

| Item | Classe | Status | O que o guia cobre |
|---|---|---|---|
| Mix GTO call/fold por combo (3bet) | OF-2 | **PENDENTE (CFR)** | decisão commit-or-fold + limiar ~17–33% |
| Range ponderado do 3bettor por combo | OF-2 | **PENDENTE (CFR)** | classe de mão + ação (sem pesos) |
| Range GTO do vilão (draws) | OF-3 | **PENDENTE (CFR)** | — (usamos premissa declarada; equity é real) |
| Frequência de mix perto do limiar | OF-3 | **PENDENTE (CFR)** | equity×pot-odds (limiar), não o mix |
| Runout turn/river por carta | OF-3 | **PENDENTE** | equity all-in até showdown (agregado) |

**Para fechar as LACUNAS** é preciso rodar um estudo CFR (TexasSolver) de **pote de 3bet SPR~1,2** (ranges do
squeeze declarados, 22bb efetivos, menu do nosso slider) e destilar com um irmão do `import_texas_srp.py`. Sem o
binário/estudo, **não há número a fabricar** — fica PENDENTE.

---

## 7. Rodadas TexasSolver (SOLVER — segunda entrega)

**Solver localizado:** `C:\Users\tacao\OneDrive\Área de Trabalho\texas\console_solver.exe` — **TexasSolver
v0.2.0 (Windows, console)**, discounted CFR, com `resources/` e pipeline de estudo (`rodar.bat`, `entradas/`,
`resultados/`). Rodado **fora da worktree** (onde está instalado); os **packs voltam para a branch**. Smoke test
+ 8 solves executados, todos `exit 0`, **exploitability final 0,03%–0,18%** (convergência boa).

**Procedência SOLVER (rotulada em cada board, campo `provenance`):** `TexasSolver v0.2.0 ... discounted CFR,
isomorphism on`; `exploitability/iters` lidos do log; ranges/stacks/SPR do input `.txt`. **Distinta** da
procedência "guia"/"premissa declarada" dos packs da 1ª entrega.

Importador: `f13_import_solver.py` (offline; lê os dumps do solver, destila a estratégia GTO por combo no nó de
decisão; **não** importa motor). `python f13_import_solver.py --dir <pasta_dos_dumps>`.

### 7.1 OF-2 — pote 3bet squeeze, SPR~1,2 — `of2_3bet_spr_solver.json` (schema `nvt-of2-3bet-spr-solver.v1`)
- **Config registrada:** pot=14, effective_stack=17 → **SPR ~1,21**; menu commit-or-fold (flop bet 33 + allin;
  turn/river allin); 4 boards do corpus squeeze (As7c4d, Jc5d2d, QhTc4s, 9c6c5c).
- **Procedência dupla rotulada:** o **MIX pós-flop é SOLVER** (frequência GTO por combo); os **ranges preflop são
  PREMISSA DECLARADA ~22bb** (squeeze OOP / flat IP) — **não** saída de solve preflop. LACUNA explícita no pack.
- **O que fecha:** a lacuna nº1 da 1ª entrega (mix GTO per-combo do pote 3bet, que o guia não dava). Agora há,
  por combo: `squeezer_oop_line` (check/bet/commit) e `caller_ip_response` (call/fold ao allin). Ex. coerente:
  underpair à carta alta (99 em A-high/QT) **check** ~99%; overpair (99 em J52) **commit** ~98%; set (99 em 965)
  **commit** ~99,8%.

### 7.2 OF-3 — draws/air vs c-bet — `of3_draw_solver.json` (schema `nvt-of3-draw-solver.v1`)
- **Config:** nó SRP (BTN IP c-bet × BB OOP), pot 5.5, **38bb** efetivo, ranges HRC chip-EV 40bb (reuso do estudo
  SRP), flop+turn+river. Boards de draw: KdTd6c, 9h8s2s.
- **O que fecha:** o **MIX GTO call/fold/raise por combo de draw** (que a 1ª entrega marcou PENDENTE; a equity por
  combo já estava no `of3_draw_equity.json`). **Consumir os dois juntos** (equity do enumerador + mix do solver).
- **Achado (confirma o leak):** draws **continuam** (nunca foldam) — nut FD/combo draw **raise** ~100%
  (semi-blefe); OESD **call** 67–100%; **air folda** ~100% (Kd4c fold 99,99%). Ou seja: o over-fold de **draw** é
  um leak real (GTO raramente folda draw); o fold de **air** é correto.

### 7.3 Resíduo de OF-1 — par feito vs c-bet em board que esmaga o range — `of1_residue_solver.json`
- **Config:** mesmo nó SRP (38bb, ranges HRC 40bb); boards **range-crushing** AsKsQd e KhQdTc. Combos-alvo do F10
  (2nd pair): AsKsQd/Kc5c, KhQdTc/Qs5s.
- **ACHADO HONESTO (campo `solver_finding`, contraria a premissa — não escondido):** nestes boards o solver manda
  o **par feito (2nd pair) CALL ~99%, NÃO fold** (Kc5c call 1,00; Qs5s call 1,00). **O separador de textura que o
  F10 Passo 2 buscava — "par feito folda em board que esmaga o range" — NÃO é confirmado pelo solver neste depth.**
  Se algo, **aproxima o pacote (call) do GTO** mesmo nesses boards.
- **CAVEAT decisivo:** profundidade **38bb** (ranges/stack do estudo SRP) **≠** ~25bb do nó vivo do F10. A textura
  casa; SPR/implied-odds não. **Re-rodar a ~25bb antes de concluir = PENDENTE.**

### 7.5 RE-RODADAS (3ª entrega — depth correto 25bb + SPR sweep + ranges fundados)

Autorizadas pelo Eduardo. Mesmo binário TexasSolver v0.2.0; dumps no scratchpad; 14 solves,
exploitability 0,002%–0,25% (convergiu). Importador atualizado (`f13_import_solver.py`).

**Rodada 1 — resíduo OF-1 a ~25bb EFETIVOS (profundidade do nó VIVO do F10).** Mesmos boards
range-crushing (AsKsQd, KhQdTc), mesmos combos-alvo (Kc5c, Qs5s, 2nd pair), só mudou
`effective_stack` 38→25 (isola a variável depth). **VEREDITO — RESÍDUO FECHADO:** a 25bb,
**6/6 combos-alvo PAGAM 100%, 0 foldam** (campo `solver_finding.f10_target_combos_25bb` +
`veredito`). **O achado de 38bb SE CONFIRMA no depth certo:** o par feito (2nd pair) paga a
c-bet mesmo em board que esmaga o range. **O gate de textura do OF-1 (F10 Passo 2) NÃO se
sustenta** — o default-call do pacote está mais perto do GTO nesses boards, nas duas
profundidades. Resíduo encerrado (não vira lacuna).

**Rodada 2 — varredura de SPR do pote 3bet (OF-2).** SPR **1,0 / 1,21 / 1,5** (pot 14 fixo,
stack = SPR×14), 4 boards cada → `founded_hrc25_spr_sweep`. Captura a transição: overpair
(99 em J52) **commita ~100%** a SPR 1,0–1,21 e **relaxa pra pot-control** a SPR 1,5 (check
36% / bet pequena 55% / commit 9%) — comportamento GTO esperado. SPR<1,0 e >1,5 = fora da
faixa squeeze → **PENDENTE** (declarado, não aproximado).

**Rodada 3 — ranges-premissa ~22bb do OF-2 → SUBSTITUÍDOS por ranges FUNDADOS.** Em vez da
premissa declarada, as rodadas `founded_hrc25_*` usam **ranges HRC chip-EV 25bb** do próprio
projeto (`strategy_data/preflop_hrc/nvt-preflop-hrc-20261114.json`): squeezer = nó
`vs_open SB:BTN three_bet` (peso=freq); flat = `vs_3bet BTN:SB call` (peso=freq). Procedência
rotulada por item. **Caveat honesto:** é 3bet HU (SB vs BTN), não squeeze com caller
intermediário — o squeeze multiway real fica **PENDENTE**. A premissa antiga fica em
`entries_premise` (1ª passada, rotulada).

### 7.6 RODADAS PENDENTES (4ª entrega — autorizadas pelo Eduardo via Camille)

Mesmo binário/disciplina; 15 solves, exploitability ~0%–0,29%; dumps no scratchpad.

**R1 — squeeze multiway COM CALLER.** **LACUNA DURA declarada:** TexasSolver v0.2.0 é
**heads-up** — um pote **3-way até o flop é INSOLÚVEL** com este binário. O que foi rodado
(`multiway_dead_money`): o caso em que o **caller FOLDA ao squeeze** → dead money no pote
(pot 16,2 / stack 17 → **SPR ~1,05**), ainda HU pós-flop. Comportamento: igual ao commit de
SPR baixo (overpair QQ commita ~100%). O **3-way real (caller paga e vai a 3 ao flop)** fica
**PENDENTE** (exige solver multiway) — **não aproximado como HU**.

**R2 — SPR fora da faixa 1,0–1,5.** Rodado **SPR 0,7 e 2,0** (além de 1,0/1,21/1,5). Achado:
o **commit-or-fold se mantém a SPR ≤ ~1,21** (overpair QQ jam ~100% a 0,7/1,0/1,21) e
**dissolve em pot-control a partir de ~1,5** (QQ passa a bet pequena ~89% a 1,5 e ~93% a 2,0,
commit quase some). Ou seja, a "lei" commit-or-fold do guia vale na **janela SPR≲1,2** e some
acima. SPR<0,7 e >2,0 = **PENDENTE marginal** (fora do squeeze curto).

**R3 — OF-3 draws a ~25bb.** Re-rodado os boards de draw (KdTd6c, 9h8s2s) a `effective_stack`
25 (além de 38). Achado: **draws continuam nunca foldando a 25bb** — nut FD Ad5d: a 25bb
CALL 27% / RAISE 73% / **FOLD 0%** (a 38bb era RAISE 98%); o semi-blefe-raise encolhe no
stack curto, mas a continuação é total. O leak de over-fold de draw é confirmado também no
depth vivo. Pack `of3_draw_solver.json` agora tem boards a 38bb (`srp_*`) e 25bb (`srp25_*`).

**R4 — nó de TURN Kc5h3s4c (low_pair), solve A PARTIR DO TURN.** `turn_node_Kc5h3s4c` no
pack OF-1. Achado: o **par baixo (par de 3, Ts3h) FOLDA ~95%** à barrela de turn (bet ~50%)
no board K5 3 4. **Isso CONFIRMA que o fold do F10 nesse caso é CORRETO** — é over-fold de
*par feito forte* (2nd pair) que não existe; *par baixo* na turn folda mesmo (GTO). Distinção
registrada: **flop 2nd-pair paga (§7.5 R1) × turn low-pair folda (aqui)** — classes
diferentes. Caveat honesto: o range OOP no turn é o **pré-flop (HRC 40bb), não filtrado pela
linha de call do flop** → superestima mãos fracas; ler o par baixo como referência, filtragem
de flop = PENDENTE.

### 7.4 LACUNAS que CONTINUAM (não aproximadas em silêncio)
| Item | Classe | Status |
|---|---|---|
| Range preflop do squeeze/flat (OF-2) | OF-2 | **FECHADO (homologado)** — ranges HRC chip-EV 25bb (Eduardo) |
| Varredura de SPR do pote 3bet | OF-2 | **FECHADO na faixa útil** (§7.6 R2) — SPR 0,7/1,0/1,21/1,5/2,0; SPR<0,7 e >2,0 PENDENTE marginal |
| Squeeze multiway 3-way ATÉ O FLOP | OF-2 | **LACUNA DURA — ACEITA (Eduardo)** (§7.6 R1) — TexasSolver é HU; só caller-folda (dead money) rodado; 3-way real declarado, sem busca de solver multiway |
| SPR <0,7 / >2,0 e filtragem de range do turn | OF-2/OF-1 | **PENDENTE (Eduardo)** — sem rodadas novas por agora |
| Re-rodar OF-1 a ~25bb (nó vivo do F10) | OF-1 | **FECHADO** (§7.5 R1) — 2nd pair paga 100% a 25bb; resíduo encerrado |
| Re-rodar OF-3 a ~25bb | OF-3 | **FECHADO** (§7.6 R3) — draw nunca folda a 25bb (nut FD call27/raise73/fold0) |
| Nó de TURN Kc5h3s4c (low_pair) | OF-1 | **FECHADO** (§7.6 R4) — par baixo folda ~95% (fold CORRETO); caveat de range não-filtrado |
| Equity per-combo do solver (só frequência exportada) | todos | o dump dá o **mix**; equity por combo fica no `of3_draw_equity.json` (enumerador) |

> **Honestidade de sourcing:** o dump do TexasSolver v0.2.0 exporta **estratégia (frequências)** por combo, não EV/
> equity por combo. Por isso a equity por combo continua vindo do enumerador próprio (`of3_draw_equity.json`) e o
> **mix GTO** vem do solver (`*_solver.json`). Nenhuma classe foi aproximada sem rótulo.

---

## 5. Arquivos (prova de motor intocado)

**Criados (offline; nenhum importado pelo caminho vivo):**
- `f13_sourcing_of2_of3.py` — gerador 1ª entrega (corpus + `preflop_equity`; escreve os 2 JSON guia/equity).
- `f13_import_solver.py` — importador das rodadas TexasSolver (lê dumps do solver; `preflop_equity` só p/ categoria
  de mão; escreve os 3 packs `*_solver.json`). `python f13_import_solver.py --dir <dumps>`.
- `strategy_data/postflop_solver/of2_3bet_spr_guide.json` — OF-2 (guia).
- `strategy_data/postflop_solver/of3_draw_equity.json` — OF-3 (equity enumerada).
- `strategy_data/postflop_solver/of2_3bet_spr_solver.json` — OF-2 (SOLVER, mix GTO 3bet SPR~1,2).
- `strategy_data/postflop_solver/of3_draw_solver.json` — OF-3 (SOLVER, mix GTO draws/air).
- `strategy_data/postflop_solver/of1_residue_solver.json` — resíduo OF-1 (SOLVER + `solver_finding` honesto).
- `test_f13_sourcing.py` — 15 testes (1ª entrega + packs SOLVER: procedência SOLVER, LACUNA, freq somam 1, finding
  honesto, e **pureza**: gerador E importador não importam motor/estado/executor).
- `docs/frentes_1612/F13_SOURCING_SOLVER_OF2_OF3_2026-12-16.md` (este).

> As rodadas do solver (inputs `.txt`, dumps `.json`, logs) ficam no scratchpad da sessão, fora da worktree/git
> (são grandes, ~30 MB cada). Só os **packs destilados** entram na branch. Reproduzível: inputs re-geráveis pelo
> `f13_import_solver.py` + os `.txt` descritos em §7.

**NÃO tocados (caminho vivo):** `suprema_agente.py`, `suprema_state.py`, `table_advisor.py`,
`postflop_advisor.py`, `commit_authority.py`, executor/clique — e nenhum flag/kill-switch. `preflop_equity.py` foi
só **importado** (não alterado). Nada está wired em decisão nenhuma.

---

## 6. O que precisa de decisão do Eduardo (§7)

1. **~~Rodar o CFR de 3bet SPR~1,2?~~ FEITO + REFINADO** (§7, §7.5): mix GTO per-combo de OF-2 produzido com
   **ranges HRC chip-EV 25bb HOMOLOGADOS** e **SPR varrido 0,7–2,0** (§7.6). Resta o **squeeze 3-way até o flop**
   = **LACUNA DURA** (TexasSolver é heads-up; só o caso caller-folda foi rodado) — decisão: aceitar a lacuna ou
   buscar um solver multiway.
2. **Resíduo de OF-1 — FECHADO em definitivo (§7.5 R1):** re-rodado a **25bb** (depth do nó vivo), o par feito
   (2nd pair) **paga 100%** em AsKsQd/KhQdTc — confirma o achado de 38bb. **O gate de textura do OF-1 (F10
   Passo 2) NÃO se justifica:** o default-call do pacote está mais perto do GTO nesses boards. Decisão do Eduardo
   (carimbo): **gate de textura OFF confirmado.** O nó de TURN Kc5h3s4c foi rodado (§7.6 R4): o **par BAIXO folda
   ~95%** à barrela — fold CORRETO; o over-fold é de *par feito forte*, que não existe. Classes distintas.
3. **A premissa de range de OF-3** (range de valor do vilão por board, no pack `_equity`) é nossa, declarada —
   homologar ou substituir pela saída do solver.
4. **Armar qualquer consumo** destes packs (sidecar de sombra) segue §7-Eduardo + palavra dele — **fora desta
   frente**. Aqui é só a base de dados; motor intocado.
