# F22 — Prontidão das 8 engines do pós-flop (inventário READ-ONLY)

**Data:** 2026-12-16 · **Jogador:** Henrique · **Dono:** Eduardo · **Auditora:** Camille
**Frente:** F22 — mapa de prontidão. **Worktree:** `_wt_f22` · branch `frente/f22-prontidao-engines`
(base no baseline integrado `17017b5`).
**Escopo (Regra 9):** **inventário read-only** do código/branches/docs da árvore atual. **NENHUM CÓDIGO**
tocado — este doc é o insumo para abrir a fiação em sombra de cada família como **frente própria** depois.
Nada arma; o pacote §7 (homologar/armar) segue do Eduardo, FORA desta frente.

> **Honestidade de sourcing:** todo número abaixo é **citado da fonte** (doc da frente, régua, pack) ou
> marcado **PENDENTE / não-medido**. Não há número fabricado. Onde o inventário achou uma família sem
> sombra comparativa ou sem divergência medida, está dito assim.

---

## 0. Ground truth — como a advice pós-flop é montada hoje (lido do código)

Dois pontos de montagem (F3 §0, reconfirmado nesta worktree, sem tocar):

1. **`postflop_advisor.advise_postflop(...)`** — núcleo heurístico EXPLORATÓRIO; aplica
   `_apply_postflop_overrides(...)` (kill-switch `NVT_POSFLOP_ARM`, default `1`). Toda saída carrega
   `execution_allowed=False`; o pós-flop só clica no vivo pelo carve-out de autoridade
   (`commit_authority.py`), fora desta frente.
2. **`table_advisor._attach_solver_shadow(...)`** — overlay dos packs de SOLVER sobre a advice pronta.

**Seam de sombra pós-flop VIVO** (`suprema_agente.py::_make_advice_hook._hook`, gated em `if _board:`)
hospeda hoje, READ-ONLY, três sidecars pós-flop (nunca mutam `recommended`/plano/clique):
`postflop_antispew.attach_shadow`, `postflop_rangebet_shadow.attach_shadow`, `of1_shadow_live.observe_live`
(F18). É o ÚNICO ponto onde sombra pós-flop computa sobre o frame vivo.

**Estados possíveis de uma família** (legenda F3 §1):
`ARMADA` = reescreve `recommended` (pode alimentar clique via carve-out) · `DIRIGE-advice` = reescreve
`recommended` mas reafirma `execution_allowed=False` (homologada, não clica) · `SOMBRA-pura` = só anexa
campo `*_shadow`/caveat, nunca toca `recommended` · `SÓ-CORPUS` = sem módulo dedicado, medida só pela
régua (`scorecard_guia_posflop`) · `NÃO-COMPUTADA` = engine não roda no pós-flop.

> **Nota de recorte:** as "8 engines" da F22 são **famílias de SPOT** (seções do corpus-guia). Elas não
> mapeiam 1:1 com os "pacotes de integração" do F3 §1 (que são camadas transversais: antispew, range-bet,
> solver-cbet, etc.). O mapa abaixo cruza as duas visões: por família de spot, qual pacote/sidecar a serve.

---

## 1. Mapa por família (as 8 engines)

| # | Engine | Onde vive (sidecar/base) | Sombra ligada? | Divergência medida (fonte) | Falta p/ §7 |
|---|--------|--------------------------|----------------|----------------------------|-------------|
| 1 | **cbet-IP** | Núcleo `postflop_advisor` (c-bet IP) + `solver_cbet_shadow` (BTN vs BB 20-30bb, via `table_advisor._prefer_solver_on_covered_spot`) + `solver_srp_shadow` (40/100bb) + `postflop_rangebet_shadow` (check→bet ~33%, IP-gated) + `postflop_cbet_bb` (tabela `cbet_freq_vs_bb`). Cross-checks `solver_pr12_shadow`/`solver_turn_shadow`. **Baseline `17017b5`.** | **SIM.** `solver_cbet`/`solver_srp` = **DIRIGE-advice** (reescrevem recommended, `execution_allowed=False`); `rangebet` = **ARMADA** (IP-gated); `rangebet_shadow` logado no seam vivo; `pr12`/`sb40` = SOMBRA-pura. | Solver-oráculo (F3 §3.2): **73,47%** todos os nós (37882/51560), **82,62%** nós decisivos (28484/34478); matriz leak residual mais **agressivo** (check→bet 8312 > bet→check 5366). Corpus: `cbet_ip` **73,5%** (F3 §3.3). | É a mais madura: **DIRIGE-advice já homologado**. Armar = §7. Expandir packs além de 25/40/100bb HU; medir em frames HU reais (replay 15/12 **não engajou** os packs — F3 §4). |
| 2 | **cbet-OOP** | Núcleo `postflop_advisor` gate `CBET_OOP_CHECK_MARGINAL` (~:1056). Fix `4f6b531` threadou `hero_in_position` p/ o override de range-bet só disparar quando `hero_in_position is not False` (não pisa o check OOP). **Baseline `17017b5`.** | **SIM** (via núcleo + seam). Homologação 15/12 marca `validated=False` (SHADOW até palavra da Camille). | **Maior salto medido:** `cbet_oop` **56,7% → 83,7%** (+27 pp) após `4f6b531`; geral 62,9%→64,1%; **solver IP INALTERADO** (IP preservado). Fonte: `HOMOLOGACAO_CBET_OOP_2026-12-15.md`. | Homologação da Camille → arme (§7). O conserto já vive no núcleo mas `validated=False`. Quase pronto. |
| 3 | **ICM/PKO** | `icm_rp.py` (modelo RP de referência) + `suprema_icm_stage.py` (lê `players_left`/`places_paid` vivo) + `suprema_bounty.py` + packs `strategy_data/ranges_pko/*`. **Wired só PRÉ-FLOP** (calloff/push-fold em `preflop_advisor`/`suprema_agente`). **Baseline `17017b5`.** | **NÃO no pós-flop.** `postflop_advisor` só carimba o caveat **`ICM_PKO_NOT_APPLIED_POSTFLOP`** (~:473) quando `mode != chip_ev`. RP pré-flop é **ARMADA** (calloff vivo). | **NÃO-MEDIDA no pós-flop** — o pós-flop **não computa** ICM/PKO. RP pré-flop calibrado vs skill `poker-icm-mtt` (docstring `icm_rp.py`: field 75%→2,2% … bolha→13,5%), mas **isso é pré-flop**. | **Greenfield pós-flop:** sidecar de sombra ICM-aware pós-flop (RP sobre call-off de aposta/barril, desconto PKO) + medição. Hoje = zero cobertura pós-flop. |
| 4 | **squeeze** (3bettor vs open, SPR~1,2) | Núcleo via `pot_type=='three_bet'` (`postflop_advisor` ~:518). **Base OFFLINE (F13, presente no baseline):** `of2_3bet_spr_guide.json` (decisão do guia) + `of2_3bet_spr_solver.json` (mix GTO per-combo, TexasSolver v0.2.0) + `of3_draw_equity.json` (equity enumerada). | **NÃO** (nenhum sidecar vivo consome os packs OF-2). Medida só pela régua. | Corpus: seção `squeeze` **67,4%** (F3 §3.3). OF-2 nó SPR~1,2: guia all_in 7 / call 6 / check_fold 2 (15 nós); solver exploitability **0,03–0,18%** (F13 §7.1); ex. underpair→check ~99%, overpair→commit ~98%, set→commit ~99,8%. | Fiar um sidecar de sombra que consuma os packs OF-2; **homologar ranges premissa ~22bb** (não são solve preflop); **varrer mais SPR** (só ~1,21 rodado). PENDENTE F13 §7.4. |
| 5 | **3bet** (pote de 3bet HU, pós-flop) | Núcleo `pot_type=='three_bet'` (~:518) — **mesmo ramo da squeeze** (a squeeze é o sub-caso 3bettor-vs-open). Árvores pré `strategy_data/preflop_trees/CO_vs_SB_3bet_{50,80,200}.json`. Packs OF-2 (F13) cobrem o nó de flop. **Baseline `17017b5`.** | **NÃO** (nenhuma sombra viva de pote 3bet). | Cruza com a squeeze (mix OF-2 per-combo, F13 §7.1). Linha do **caller 3bet** (não-squeeze) **não solvada** separadamente. | Igual à squeeze; além disso, nó do caller de 3bet não coberto. PENDENTE. |
| 6 | **turn/river** | Núcleo `postflop_turn_barrel.py` + `postflop_river.py` (~:16-17). Solver de turn via `solver_srp_shadow` (flop+**turn**) + `solver_turn_shadow` + `solver_pr12_shadow` (turn As7d2c). **Baseline `17017b5`.** | **PARCIAL.** `solver_srp` DIRIGE-advice **só flop** (turn = só guia — F3 §1 #4); turn/river majoritariamente heurístico. Sem comparador de sombra dedicado às linhas de barril. | Corpus por rua estável: FLOP 64,0 / **TURN 64,4** / **RIVER 64,2** (F3 §3.3); seções fracas turn/river-pesadas: `triple_barrel` **62,2**, `float` **58,4**, ação `call` 28,4%. Replay real: 1 raise / 11 pós-flop (T9s straight no turn = VALOR, não spew — F3 §3.5). | Solver de **runout turn/river por carta** (F13 OF-3 `turn_river_runout` = **PENDENTE**); comparador de sombra das linhas de barril (2º/3º barril). |
| 7 | **multiway** | Núcleo `multiway_equity.apply_multiway_penalty` (deságio de equity, `postflop_advisor` ~:551) + `cbet_bluff_blocked`. Carve-outs excluem multiway do OF-1/cheap-defense. (`multiway_bb_defense.py` é **PRÉ-FLOP** — defesa do BB, não pós-flop.) **Baseline `17017b5`.** | **NÃO** (sem comparador de sombra pós-flop multiway; é penalidade heurística no núcleo). | Corpus: seção `multiway` **76,3%** (forte — F3 §3.3). Solvers são **HU only** → **não engajam** multiway (F3 §4). | Base de solver/sim **multiway** (hoje só HU); captura de frames multiway (PENDENTE F3 §4). A penalidade é heurística, não validada por solver. |
| 8 | **blind-war** (SB vs BB) | **SEM módulo dedicado** — núcleo heurístico. `solver_sb40_shadow` (SB×BB 40bb) toca de raspão o flop SB OOP, mas é **SOMBRA-pura** e **amostragem incremental/parcial** (F3 §1 #6). **Baseline `17017b5`.** | **PARCIAL/sombra-pura** (`solver_sb40` só anexa `solver_shadow_sb40`, não dirige). | Corpus: seção `blind_war` **73,0%** (F3 §3.3). `solver_sb40` = amostragem parcial, **sem número de divergência consolidado**. | Pack de solver SB-vs-BB completo (`sb40` é parcial) + comparador de sombra. PENDENTE. |

### 1.1 Leak transversal — over-fold de bluff-catcher (OF-1/OF-2/OF-3)

Corta as famílias de **defesa** (cbet-OOP / `float` / `bluff_catch`), por isso fica fora da grade de 8 mas
é o leak sistêmico nº1:

- **OF-1** (par feito bluff-catcher vs aposta única): sidecar `postflop_overfold_shadow.py` + **sombra VIVA
  ligada** `of1_shadow_live.observe_live` no seam (F18, baseline). **Divergência VIVA medida sobre o corpus:
  48 fold→call = 26,2% dos folds / 2,6% dos spots**; cruzamento com `ab_overfold.py` = 48 = 48 (F18 §4).
  A/B offline: over-fold **47,0% → 23,5%** (−43 casos), concordância global **+2,19 pp**, custo de 3
  desacordos novos (F10 §3). Falta §7: armar o nó OF-1 (gesto do Eduardo); **divergência em SESSÃO REAL
  armada = LACUNA** (não houve sessão viva — F18 §5).
- **OF-2/OF-3** (pote 3bet / draws-air): base de solver produzida (F13); **sem sombra viva**. Achado honesto
  F13 §7.3: a ~38bb o par feito **paga ~99%** em board range-crushing (contraria o gate de textura do F10
  Passo 2); **re-rodar a ~25bb = PENDENTE**. Draws **nunca foldam** no GTO (over-fold de draw = leak real);
  air folda = correto (F13 §7.2).

---

## 2. Ordem de ataque proposta

**Critério:** volume de nós × retorno. Como o Eduardo já apontou, **ICM/PKO e cbets na frente**. Cada
posição é justificada pelo que o inventário achou (número citado ou marcado PENDENTE).

1. **cbet-IP** — **volume máximo** (solver-oráculo cobre **51.560 nós**, 34.478 decisivos — F3 §3.2) e
   **já DIRIGE-advice homologado** (82,62% decisivo). Retorno: menor esforço para o pacote §7 (já está
   wired/homologado; falta só o gesto de armar). Começa por aqui porque o degrau que falta é o menor.
2. **cbet-OOP** — **maior retorno já realizado**: +27 pp (56,7%→83,7%) com `4f6b531`, solver IP intacto
   (`HOMOLOGACAO_CBET_OOP`). Falta só a homologação da Camille → arme. Volume alto (toda c-bet OOP do PFR).
3. **ICM/PKO (pós-flop)** — **retorno marginal estruturalmente máximo**: hoje é **NÃO-COMPUTADA** no
   pós-flop (caveat `ICM_PKO_NOT_APPLIED_POSTFLOP`), e **todo** nó pós-flop de torneio tem pressão ICM →
   cobertura zero = maior espaço. **Mas é o maior custo** (greenfield: precisa de sidecar RP pós-flop +
   sombra + medição). O "retorno" aqui é **estrutural, não medido** (não há número pós-flop a citar) —
   marcado honestamente como alvo de alto retorno/alto custo, não como ganho já medido.
4. **Over-fold / bluff-catch (OF-1)** — **sombra VIVA já ligada** (F18) e **divergência já medida**
   (26,2% dos folds; over-fold 47%→23,5% no A/B). Retorno alto e já quantificado; falta a sessão real
   armada + o gesto §7. Fica alto porque o caminho vivo já existe e o número já está na mão.
5. **squeeze / 3bet (OF-2)** — **base de solver pronta** (F13, exploitability 0,03–0,18%) mas **sem sombra
   viva**. Volume de nós **menor** (pote de 3bet é menos frequente que c-bet). Próximo passo claro: fiar o
   sidecar de sombra que consome os packs OF-2. Gated em homologar ranges ~22bb + varrer SPR.
6. **turn/river** — leak concentrado em `triple_barrel` (62,2) e `float` (58,4); solver só dirige o **flop**
   (turn = só guia). Precisa de **runout por carta** (PENDENTE F13). Volume médio; retorno médio; custo de
   dado (solve a partir do turn/river) alto.
7. **multiway** — já **forte** (76,3% no corpus) e a penalidade heurística segura; solvers são **HU-only**,
   então o próximo passo (base multiway) é caro e o leak medido é pequeno. Baixa prioridade por **retorno
   baixo medido**, apesar do volume real (muito spot MTT é multiway) — reavaliar se captura multiway mostrar
   divergência.
8. **blind-war** — 73,0% no corpus, **sem módulo dedicado**, `sb40` só parcial/sombra-pura. Precisa de pack
   SB-vs-BB completo. Último por **falta de base** e retorno não isolado.

> **Ressalva ao critério:** o "retorno" de **cbet-IP/OOP** e do **over-fold** é **número medido** (citado).
> O "retorno" de **ICM/PKO** é **estrutural/não-medido** (o pós-flop não computa ICM hoje, então não há
> divergência a citar). A posição #3 reflete o espaço de cobertura (zero), não um ganho já provado —
> conforme a honestidade de sourcing desta frente.

---

## 3. PENDENTE / não-medido (consolidado)

- **ICM/PKO pós-flop:** divergência **não-medida** (engine não computa pós-flop). Sem sidecar, sem sombra.
- **Sessão viva armada:** a divergência OF-1 **da própria sessão** é LACUNA (F18 §5) — a medição 26,2% é
  sobre o corpus-guia, não sobre frames vivos armados.
- **OF-1 a ~25bb:** o solver contraria o gate de textura a 38bb; re-rodar a ~25bb (nó vivo do F10) =
  PENDENTE (F13 §7.3/§7.4).
- **OF-2:** ranges premissa ~22bb não-homologados; varredura de SPR (só ~1,21). PENDENTE.
- **OF-3:** range GTO do vilão (premissa declarada), mix perto do limiar, runout turn/river = PENDENTE.
- **Multiway:** solvers HU-only; sem base/sim multiway; captura de frames multiway pendente.
- **blind-war:** sem pack SB-vs-BB completo (`sb40` parcial).
- **Frames reais pós-flop:** 1 só dump (769 eventos → 11 decisões pós-flop); packs de solver **não
  engajaram** (multiway/MTT profundo, fora de 25/40/100bb HU) — medição de pacote sobre frames reais é
  anedótica (F3 §4).
- **Branches de base:** F13 (sourcing OF-2/OF-3) **não é ancestral** do baseline `17017b5` (`git branch
  --no-merged`), mas os packs `of2_*`/`of3_*`/`of1_residue_*.json` e o doc F13 **estão presentes na árvore
  do baseline** (conteúdo integrado). F11 (portão de tags), F16, F7 também não-mergeadas.

---

## 4. Nota de encaminhamento

Este doc é **inventário/mapa** — não implementa nada. A **fiação em sombra de CADA família** abre como
**frente própria** a partir daqui (padrão F14/F18: sidecar read-only + log próprio + prova de invariância
byte-a-byte + divergência enumerada antes de qualquer merge). O pacote §7 (homologar/armar) é sempre o
Eduardo. Nada nesta frente arma; nenhum arquivo do caminho vivo foi tocado.
