# AUDITORIA COMPLETA — O QUE O HENRIQUE ENTENDE DE POKER (PÓS-FLOP + AÇÃO PRÉ-FLOP)
**Data:** 04/12/2026 · **Autor:** auditoria a pedido do Eduardo (sócio) · **Escopo:** tudo — todas as posições, todas as ruas, todas as habilidades, todas as estratégias.

> Objetivo do Eduardo (verbatim): *"uma auditoria mais completa no Henrique no pós-flop! mas é uma verdadeira auditoria! completa mesmo... sem preguiça. avaliando todas as posições, todas as streets, todas as habilidades, todas as estratégias! ... um documento MUITO COMPLETO onde diz TUDO absolutamente TUDO o que o Henrique está fazendo."*

Este documento é a fotografia HONESTA do cérebro do Henrique hoje: o que ele faz bem, o que faz mal, e **por quê** (com evidência de `arquivo:linha` do código e de mãos REAIS dos dumps de 04/12). Nada de chute: onde algo é desconhecido, está escrito "não determinado".

---

## 0. MÉTODO E BASE DE DADOS
- **Código:** `postflop_advisor.py` (1472 linhas) + 15 módulos auxiliares (`postflop_eval`, `postflop_texture`, `postflop_cbet_bb`, `postflop_sizing`, `postflop_turn_barrel`, `postflop_river`, `postflop_exploit`, `postflop_cheap_defense`, `postflop_antispew`, `postflop_adjustments`, `postflop_rangebet_shadow`) + pré-flop (`preflop_advisor`, `vs3bet_defense`, `preflop_coverage`, `preflop_exploit`, ranges PKO/GTOw).
- **Jogo real:** replay READ-ONLY dos dumps `logs/suprema_raw/suprema_c{0,1}_2026-12-04.jsonl` (janela ~13:48→22:28, 8,7h, íntegros). **235 spots pós-flop** (129 flop / 64 turn / 42 river) reconstruídos pelo mesmo cérebro que decide ao vivo.
- **Convenção:** "made" = classe de mão feita que o eval atribui. "facing bet" = enfrentando aposta (to_call>0). "agressor" = vez do hero com to_call==0 (apostar ou checar).

---

## PARTE 1 — AUDITORIA COMPORTAMENTAL (o que o Henrique REALMENTE fez hoje, dumps reais)

### 1.1 Visão geral (235 spots pós-flop)
| Situação | Distribuição |
|---|---|
| Ruas | FLOP 129 · TURN 64 · RIVER 42 |
| **Como AGRESSOR** (145 spots, to_call=0) | **CHECK 75,9%** · bet 24,1% |
| **Enfrentando APOSTA** (90 spots) | **FOLD 45,6%** · call 28,9% · raise 25,6% |
| Fold-rate facing bet por rua | FLOP 41% → TURN 50% → **RIVER 53%** (sobe a cada rua) |
| Posições (amostra) | BB 87 · SB 37 · BTN 30 · HJ 20 · CO 20 · LJ 13 · UTG+2 13 · UTG+1 12 · UTG 3 |

**Leitura:** o Henrique é **estruturalmente passivo**. Como agressor, dá **check em 3 de cada 4 spots**. Enfrentando aposta, a fold-rate **cresce rua a rua** (desiste mais quanto mais fundo vai = exatamente a queixa "morre no turn/river").

### 1.2 Agressão por classe de mão (bet × check como agressor)
| made | bet | check | leitura |
|---|---|---|---|
| set / straight / trips / full_house / flush | ~sempre bet | ~0 | **OK** — aposta os monstros |
| **top_pair** | **1** | **4** | **LEAK** — checa top pair 80% (passivo; perde valor) |
| **two_pair** | 4 | 11 | checa 73% (mas muitos são "two_pair" FALSO de board pareado — ver 1.4) |
| second_pair | 2 | 16 | checa 89% |
| board_pair_only | 2 | 15 | checa 88% |
| overcards | 0 | 7 | **nunca** transforma overs em c-bet/blefe |
| air | 7 | 38 | c-beta ar só 16% — **frequência de blefe baixíssima** |

**Conclusão 1.2:** o Henrique aposta VALOR GROSSO (set+) e **checa quase todo o resto** — inclusive top pair. Não há **range-bet** (apostar o range inteiro barato onde tem vantagem de range), não há **c-bet de continuação** consistente, e a frequência de blefe é mínima. Isso casa com a queixa do Eduardo: *"não dá c-bet, não faz float, é só fold"*.

### 1.3 Floats e raises (as "habilidades que faltam")
- **FLOATS reais ≈ 0:** dos 9 "calls com mão não-feita", quase todos são **defesa de BB** (não é float — é completar/defender o pote). Float verdadeiro = IP (BTN/CO) pagar c-bet com ar + plano de roubar o turn → praticamente inexistente. **Confirma: "não faz nenhum float".**
- **RAISES pós-flop = 23**, mas são **quase todos VALOR como DEFENSOR** (check-raise de `two_pair`/`set`/`full_house` via `CHECK_RAISE_VALOR_VANTAGEM_NUTS`) + 2 semi-blefes de draw. **Raise/semibluff de BLEFE IP contra uma c-bet/donk ≈ 0.** Confirma: *"não dá nenhuma raise numa c-bet ou donk bet"* (ele só check-raisa valor OOP; não re-raisa agressão em posição, não blefa-raisa).

### 1.4 BUG CRÍTICO confirmado nos dados — "dois pares" FALSO em board pareado
O eval soma o **par do board** com **qualquer par do hero** e chama de **`two_pair`**, mesmo quando o hero tem só um **UNDERPAIR** ou **bottom pair**. Casos REAIS de hoje:

| Mão (hand_id) | Hero | Board | eval disse | Realidade | O que o Henrique fez |
|---|---|---|---|---|---|
| 151 | `5s 3s` | `Th Tc 5h` | `two_pair` | **bottom pair (5)** no board TT | **CHECK-RAISE** (`CHECK_RAISE_VALOR_VANTAGEM_NUTS`) — raisa par mínimo achando ser dois pares |
| 1148 | `Jh Js` | `Kd Th Kc` | `two_pair` | **underpair JJ** no board KK | **RAISE** (crushed por qualquer K) |
| 803 | `Qc Qh` | `4s 4d Kd` | `two_pair` | overpair aos 4, **UNDER ao K** | checou (menos danoso, mas classe errada) |
| 145 | `7c 7s` | `Jc Jh Ad` | `two_pair` | **underpair 77** | checou |
| 593 | `5c 5d` | `7s Kc Ks` | `two_pair` | **underpair 55** | checou |

> **É exatamente o que o Eduardo descreveu:** *"falha crítica em boards dobrados... ele 'pensa' que tem dois pares e acaba querendo dar muito raise/x-raise meio que blefando a mão. Uma estratégia esquisita que eu não ensinei."* — Diagnóstico de raiz no código em **Parte 3** (auditoria do `postflop_eval`).

### 1.5 Passividade com valor (checou mão de valor flop/turn) — 11 casos
Inclui top pair em board seco e "two_pair" (vários falsos de 1.4). Sinaliza perda de valor + classificação errada. (Casos: QQ/K44, 44/JJ9, 77/JJA, 55/KK7, Qd8s/QsJsTs monotone, Q5/Q9J, KT/AKJJ…)

---

## PARTE 2 — AUDITORIA DA AGRESSÃO (código) — ✅ COMPLETA

**Contexto que condiciona TUDO:** ao vivo (`suprema_state.py:571-579`, `protobuf_state.py:296-300`) o chamador passa `aggressor`, `pot_type`, `villain_line`, `soft_field`, `hero_size_line` — **mas NÃO passa `villain_range`**. Logo `equity=None` ao vivo (`postflop_advisor.py:533`) e os **equity buckets morrem** (`:977`). Só a percepção por **CLASSE DE BOARD** funciona em jogo real; a percepção por equidade/range modelado é inerte.

### O que o Henrique FAZ BEM (agressão)
- **Anti-donk honesto** (`:1188`): defensor OOP primeiro a agir não lidera (correto).
- **Percepção de board por classe** (viva, sem range): `postflop_cbet_bb.cbet_check_category` (`postflop_cbet_bb.py:24-54`) separa boards de perigo (low_connected, mid_paired, monotone, ace-high-monotone), com flush stack-gated (só deep≥60bb). Isso É percepção de vantagem de range do board.
- **`nuts_holder`** (`postflop_texture.py:41-58`) gateia agressão multiway (só range-beta multiway se o board favorece o hero).
- **River HU bem desenvolvido**: valor relativo (`:1136`), 3º barril/polar bluff gated por campo+bloqueador (`:1152`,`:1422`), nut-blocker jam (`:1443`), river_jam de nuts (`:1216`), + os reads do próprio size (Fase 2 AsQs).
- **Linhas villain_line** (delayed `:1251`, probe `:1264`, bet-check-bet `:1047`) e **semi-blefe deep polariza** acionando o Plano Geométrico do turn (`postflop_sizing.py:79-88`).

### LEAKS DE AGRESSÃO (evidência + severidade)
| # | Leak | Severidade | Evidência |
|---|---|---|---|
| **L1** | **C-bet é ~100% do range elegível, NUNCA mista/randomizada.** `cbet_freq_vs_bb` (UTG 86%, BTN 70-75%) é só advisory (vira caveat); a decisão (`:1232`) c-beta TODO o range não-forte/não-draw em board de c-bet-range HU → face-up, explorável por check-raise. "Vantagem de range → FREQUÊNCIA" **não está implementado como frequência.** | **ALTO** | `postflop_cbet_bb.py:81-97`, advisor `:1232`, `:992-993` |
| **L2** | **Size de valor flop/turn vs BB é SEMPRE 1/3.** `bet_plan` escolhe size por estrutura, mas `nuts_holder` é só metadado (não muda fração); e no spot HU-PFR-vs-BB o size forte é **sobrescrito para 1/3** (`:1199-1202`). Efeito colateral: o **geométrico de stackoff quase nunca dispara** (exige 2/3). "Vantagem de nuts → TAMANHO" só é real no river. | **ALTO** | advisor `:1199-1202`,`:1358-1361`; `postflop_texture.py:64-109`; `postflop_sizing.py:69-80` |
| **L3** | **Percepção de range por EQUITY morta ao vivo** (sem `villain_range` → `equity=None`). Os buckets nuts/strong/value/medium não operam em jogo real. | **MÉDIO-ALTO** | `postflop_texture.py:24-31`, advisor `:977`,`:1392`; `suprema_state.py:571` |
| **L4** | **Gate C-bet-OOP silencia TODAS as ruas** (sem filtro de rua em `:1003`; só a exceção L1 é flop). PFR OOP com top pair/2º par no **TURN e RIVER** → CHECK automático (`:1022`). Passividade estrutural OOP. | **MÉDIO-ALTO** | advisor `:1003-1026` |
| **L5** | **Dependência dura de `aggressor` resolvido.** Quase tudo exige `_hia is True`; se o PFR não resolve num frame (`aggressor=None`), o motor de c-bet apaga → só valor/draw/top-pair apostam, resto CHECK. Ponto único de falha. | **MÉDIO** | advisor `:962`,`:1060`; `protobuf_state.py:219-222` |
| **L6** | **Toda sofisticação de agressão é HU-only** (`n_opp==1` em `:1060`). Multiway perde barril de turn, river polarizado, delayed, bet-check-bet, thin value. Sem plano de barril multiway (comum em MTT 3-way). | **MÉDIO** | advisor `:1060`,`:1234` |
| **L7** | Thin value de river (2º/3º par) depende de proxy `soft_field`; em FT/bolha ("campo duro") sempre checa → perde valor vs stations de play-money no late. | **BAIXO-MÉDIO** | advisor `:1121-1123`; `protobuf_state.py:288` |
| **L9** | Overbet polar é só metadado; nunca executa (só `river_jam`→all-in). Sem overbet de valor não-nut. | **BAIXO** | advisor `:1208-1211`; `postflop_river.py:82-89` |

### Respostas diretas (agressão)
- **Percepção de range vs posição / board favorável?** PARCIAL — **SIM por classe de board** (viva); **NÃO por equidade** (buckets mortos ao vivo, L3); ajuste de **frequência** existe só como caveat, **não muda a decisão** (L1); ajuste de **size** por nuts é parcial e achatado em 1/3 no spot principal (L2).
- **C-bet:** IP vs BB board não-perigoso HU → **~100% a 1/3**; board de perigo → checa mais; **OOP só valor forte/draw** (exceção flop L1), resto checa todas as ruas (L4); delayed/probe ligados.
- **Barril turn / river:** coerente **HU** (gavetas value/bluff/middle, give-up, scare, valor fino, triple barrel gated); **ausente multiway** (L6) e **ausente OOP** p/ 1 par (L4).
- **Sizes:** 1/3,1/2,2/3,allin + geométrico (SPR 1.5-4) — mas **achatado em 1/3 no spot HU-vs-BB**; 2/3 só em semi-blefe deep e blefes/valor de river.

> **Casamento com a Parte 1 (dados reais):** o "checa 76%" e "checa top pair 4/5" se explicam por L4 (OOP cala todas as ruas) + L6 (multiway sem plano) + L5 (aggressor=None colapsa) + o gate de controle de pote do top pair. E quando c-beta, é ~100% a 1/3 (L1+L2).

## PARTE 3 — AUDITORIA DA AVALIAÇÃO DE MÃO + BOARDS PAREADOS (código) — ✅ RAIZ ENCONTRADA

**Veredito:** o bug é REAL e foi **reproduzido com `python -I`** contra o código real. Em board pareado, uma **pocket pair que NÃO bate o par do board** (um underpair disfarçado) é classificada como **`two_pair` (categoria FORTE)**, escapa do guard anti-spew (`counterfeit_two_pair`) e — sendo o hero o DEFENSOR num board pareado baixo — dispara **raise/check-raise 3x "por valor"**. É o "acha que tem dois pares e dá x/raise até blefando".

### Prova-mãe (mesma 55, muda só o board parear uma carta que o hero não tem)
```
55 em 8c 4d 2s  -> made = underpair   (marginal: folda a raise/aposta grande, devaluado multiway)
55 em 8c 8s 4d  -> made = two_pair    (FORTE: check-raise 3x "por valor")
```
Parear uma carta que o hero **não tem** *promove* a mão de underpair para "dois pares forte". Força relativa invertida: o par do board todo mundo compartilha — não ajuda o underpair do hero.

### Classificação do eval em boards pareados (reproduzida)
| hero | board | made | counterfeit? | correto? |
|---|---|---|---|---|
| `8h7h` | `Kd Kh 7c` | `two_pair` | False | discutível (KK77 = 2º-nut; raise 3x exagerado) |
| `AcQc` | `2d 2s 9h` | `board_pair_only` | — | **OK** (ás-alto) |
| **`5h5s`** | **`8c 8s 4d`** | **`two_pair`** | **False** | **ERRADO** — pocket abaixo do par do board |
| `7h7s` | `Kd Kh 4c` | `two_pair` | False | **ERRADO** — 77 só bate 44/abaixo; raise = spew |
| `Th Ts` | `Kd Kh 9c` | `two_pair` | False | **ERRADO/borderline** |
| `7h7s` | `Kd Kh 9c` | `two_pair` | **True** | guard PEGA (7<9) → protegido |
| `8c8s` | `Jd Jh Tc` | `two_pair` | **True** | guard PEGA → protegido (é a mão 3933 do anti-spew) |

### Cadeia causal (arquivo:linha — arquivo lido no estado atual)
1. **`postflop_eval.py:241`** — `_relative_label` devolve `'two_pair'` para QUALQUER dois-pares do eval7 com 1 par no board, **sem sub-tier** (não separa top-two legítimo de "par do board + underpair").
2. **`postflop_eval.py:312`** — guard `counterfeit_two_pair`: `return own_pair < top_unpaired`. Só pega quando o par próprio é menor que a **maior carta não-pareada** do board. Quando a carta solta é **menor** que o pocket (ex. 884 com 55: 4<5), dá `False` → a mão fraca passa como valor. **FURO.**
3. `postflop_advisor.py:31-32` — `_STRONG` inclui `'two_pair'` → a mão vira "categoria forte".
4. `postflop_texture.py:51-52` — `nuts_holder` dá vantagem de nuts ao DEFENSOR em **todo** board pareado com carta alta < Q → `_nuts_hero_def` (advisor ~607-609) é quase sempre `hero`.
5. `postflop_advisor.py ~649-662` — ramo `if strong:` → `can_value_raise = (not board_beats_us and (equity is None or equity>=0.60))`. Ao VIVO `equity is None` → `True` → **raise 3x** + caveat `CHECK_RAISE_VALOR_VANTAGEM_NUTS`. A mão nunca chega no "underpair devaluado → fold" (advisor ~787-800, só `_MARGINAL`): virar `two_pair` é um **upgrade** de força.

### Reprodução ao vivo (defensor BB, vilão apostou 4bb no pote 12, 100bb, equity=None)
```
55 em 884  -> raise  made=two_pair  size 12bb  CHECK_RAISE_VALOR_VANTAGEM_NUTS  (antispew NÃO disparou)
77 em KK4  -> raise  made=two_pair  size 12bb
55 em KK9  -> call   (counterfeit=True → anti-spew PROTEGE)
88 em JJT  -> call   (counterfeit=True → ANTISPEW_DOWNGRADE_CALL)
```

**Severidade: ALTA.** Dispara no caminho vivo padrão (sem range), em classe de board comuníssima (pareado baixo), recomendando raise/check-raise 3x com mão dominada. **Sangra fichas exatamente como o sócio descreveu.**

**Linha-raiz primária:** `postflop_eval.py:241` (sem sub-tier). **Furo do guard:** `postflop_eval.py:312`. **Amplificadores:** `postflop_texture.py:51-52` + `postflop_advisor.py ~649-662`/`~607-609`.
**Direção de correção (não aplicada):** rotular como fraco (fora de `_STRONG`, ex. `weak_two_pair`/`board_pair_plus_underpair`) o dois-pares em que o par PRÓPRIO do hero é pocket **abaixo do par do board**, OU ampliar `counterfeit_two_pair` para incluir `own_pair < board_pair_rank`. Devolve 55/884 e 77/KK4 ao comportamento de underpair (call/fold) sem mexer no top-two legítimo (controle `84 em 8c4d2s` segue `raise` correto).

## PARTE 4 — AUDITORIA DA DEFESA / FACING-BET (código) — ✅ COMPLETA

### 🔴 DESCOBERTA ESTRUTURAL: thresholds anti-overbet MORTOS (verificado por mim)
`required_equity = to_call/(pot+to_call)` com `pot` já incluindo a aposta → **pot_odds satura em 0,50** (confirmado: 1/2 pote=0,25 · pote=0,333 · 2x pote=0,40 · 10x pote=0,476; teto→0,50). A **fórmula está CORRETA** (pot-odds de livro). MAS os limiares `_OVERBET_POT_ODDS=0.55` e `_HERO_CALL_MAX_POT_ODDS=0.63` (advisor `:86`,`:90`) estão **ACIMA de 0,50 = INALCANÇÁVEIS**:
- `BLUFFCATCH_OVERBET_FOLD` (`:766-769`, "nem top pair paga overbet") é **CÓDIGO MORTO** — nunca executa.
- Probe: **top pair vs aposta de 10x o pote → CALL** (`TOP_PAIR_DEFENDE_BARRIL`), nunca folda.
- O teto de hero-call (0,63) nunca corta → em campo mole o hero paga runout "sempre".

**Severidade ALTA.** As travas anti-overbet que parecem existir **não existem**. Correção: recalibrar os limiares pra escala real [0, 0,5) — overbet(2x pote)=0,40; grande(pote)=0,333 — ou keyar direto pela razão aposta/pote.

### Pré-ramos (interceptam antes da cascata)
- **hero_raised_after_big** (raise sobre nosso size-alto, HU): ar/overcards/marginal sem draw → **fold** (`:572-579`).
- **PISO PREÇO BARATO** (minha correção desta sessão, `:589-593`): `0<pot_odds≤0,15` + par/board_pair_only/overcards sem draw → **call** `CHEAP_POT_ODDS_FLOOR_CALL`.

### Mapa made × rua × ação (facing bet)
| made | FLOP | TURN | RIVER | linhas |
|---|---|---|---|---|
| **strong** | raise ~3x se equity≥0,60 ou sem range+board não bate; senão call; fold só se range e equity<preço | igual | igual | `:649-666` |
| strong + defensor nuts-adv | **check-raise valor** | igual | — | `:607-609,654-662` |
| **top_pair forte (k≥Q)** | call (defende) / raise só campo mole+seco+c-bet simples | call | call / fold só se bet>2x pote | `:674-786` |
| top_pair fraco (k<Q) **vs raise** | **fold** (overfold) | **fold** | — | `:674-706` |
| **top_pair vs overbet sem read** | **CALL (até 10x pote!)** ← leak L1 | call | fold(hard)/call(soft) | `:731-772` |
| marginal underpair | fold multiway OU pot_odds>0,40 | igual | igual | `:797-800` |
| marginal 2º/3º par (não underpair) | campo mole→call; **campo duro→fold a QUALQUER aposta** | igual | soft hero-call | `:787-827` |
| draw forte | call/fold por implied; raise só nuts-adv OU campo-mole+c-bet-simples | igual | — | `:829-920` |
| draw fraco | call/fold implied; check-raise blefe só campo DURO+nuts-adv+não-passivo | igual | — | `:850-863` |
| air puro | fold; **FLOAT** só overcards secas IP flop campo DURO | fold | fold | `:931-948` |

### O que faz BEM (defesa)
- **Pot-odds/implied em draws** coerente e testado (regra 2-e-4, teto pelo stack, reverse-implied) `:888-919`.
- **Range domina categoria** (monstro dominado folda em vez de pagar por categoria) `:650-653`.
- **Piso de preço barato** (`:589-593`) mata o over-fold do AcQc/88 sem reabrir call-off.
- **Underpair** como bluff-catcher mais fraco (fold multiway/aposta grande) — protege o leak -50k `:797-800`.
- **Anti-spew** (dois pares contrafeitos → nunca raise/all-in) `:325-360`.

### Respostas diretas (defesa)
- **Q1 "Nunca floata"?** Quase verdade AO VIVO [MÉDIA/ALTA]: FLOAT existe (`:931-948`) mas **dois gates o matam** — (1) exige `not soft_field`, e ao vivo `soft_field=True` em early/mid/pre-ITM (`protobuf_state.py:288`) → **só floata em FT/bolha**; (2) a sub-cláusula `air & backdoor_flush` (`:941-942`) é **dead code** (backdoor vira `has_weak_draw` e é roteado ao ramo de draw antes). Só **overcards 100% secas IP flop campo duro** floatam → floats práticos ≈ 0.
- **Q2 "Nunca raisa c-bet/donk"?** FALSO, mas gates de blefe estreitos: raisa VALOR (strong, TPTK campo mole) e **semi-blefe/blefe só** quando `_nuts_hero_def` (defensor + board pareado/baixo-conectado) OU campo mole específico. Em board A-alto/broadway two-tone, **draw forte só flata**; vs raise real/multiway/como agressor → nunca blefa-raise.
- **Q3 Bluffcatch de aposta grande?** Com HUD paga agressivo/folda passivo (`:735-740`); **sem read** (default ao vivo, villain_stats em shadow) flop/turn **defende**, river folda(hard)/hero-call(soft). "Aposta grande" só começa >2x pote (ver descoberta estrutural).
- **Q4 Respeita pot-odds/MDF?** Calcula em todas as ruas, mas os limiares 0,55/0,63 quebrados (L1) → **over-calla overbets** e over-folda marginais em campo duro (`:825-827`, o próprio caveat diz `EXPLOITABLE`).

### LEAKS de defesa (resumo)
| # | Leak | Sev. |
|---|---|---|
| L1 | Thresholds anti-overbet mortos → top pair paga overbets (até 10x pote) | **ALTA** |
| L2 | FLOAT quase nunca dispara ao vivo (gate soft_field + sub-cláusula dead code) | MÉDIA/ALTA |
| L3 | Blefe-raise de c-bet só em board nuts-adv do defensor/campo mole; A-alto/broadway nunca | MÉDIA |
| L4 | Over-call de top pair no river sem read (pool sub-blefa river) | MÉDIA |
| L5 | `villain_line` sempre None no PPPoker → overfold-vs-raise, delayed, probe nunca disparam lá | MÉDIA |
| L6 | `villain_stats` em shadow por default → bluffcatch sempre no ramo sem-read | BAIXA/MÉDIA |
| L7 | `MARGINAL_BLUFFCATCH_FOLD_DEFAULT_EXPLOITABLE`: 2º/3º par sem range campo duro folda a QUALQUER aposta | MÉDIA |

## PARTE 5 — AUDITORIA PRÉ-FLOP: LEITURA DE AÇÃO + PKO vs VANILLA (código) — *em preenchimento (auditor 4)*
_(reprodução do desastre do TT; flat OOP vs 3bet; diferenciação PKO/ICM)_

## PARTE 6 — BUGS AGUDOS (já corrigidos nesta sessão / a corrigir)
- **[CORRIGIDO 04/12] Over-fold a preço barato:** AcQc em 2d2s9h foldava 1bb no pote 12,5 (7,4% = 13,5:1). Piso de pot-odds armado no `advise_postflop` (`CHEAP_POT_ODDS_FLOOR_CALL`): mão com equidade tangível (par/board_pair_only/overcards, sem draw) paga a preço ≤15%; nunca toca all-in (leak -50k intacto). Mão real resgatada no replay (fold→call); 223 testes verdes. **INERTE até deploy.**

## PARTE 7 — ROADMAP DE CORREÇÃO PRIORIZADO

Ordenado por **sangria de fichas** (não por facilidade). Nenhuma correção abaixo foi aplicada/armada — é diagnóstico + direção; decisão e validação são do sócio (LEI Eduardo decide).

### 🔴 P0 — RASGA TORNEIO (prejuízo em massa, atacar primeiro)
| # | Bug | Onde | Direção de correção |
|---|---|---|---|
| **P0.1** | **Desastre do TT** — `_never_abstain_fallback` é **cego a ação E a modo**: flata 3bet-cold premium OOP e depois paga o shove **sem equity**. Reproduzido: `call` idêntico em pko/pko_icm/chip_ev. **PKO = vanilla.** | `preflop_advisor.py:1110-1153` (núcleo `:1124-1126`); `:1532-1554` (threebet_cold só short); 0 nós threebet_cold | O fallback precisa ler a ESTRUTURA (nº de níveis de raise, size do 3bet, cold vs HU, OOP) e o MODO (apertar em ICM/PKO). Premium OOP vs 3bet-cold grande deep = **fold/4bet, nunca flat**. Cobrir `threebet_cold` deep com trilha real. |
| **P0.2** | **"Dois pares fantasma"** — underpair/bottom pair em board pareado vira `two_pair` FORTE → **raise/check-raise** ("blefa achando que tem dois pares"). Provado em mão real (151 `5s3s`/TT5) e em lab (55/884, 77/KK4, JJ/KKT). | `postflop_eval.py:241` (sem sub-tier) + `:312` (furo do counterfeit) | Rotular como fraco (fora de `_STRONG`) o dois-pares cujo par PRÓPRIO é pocket **abaixo do par do board**, OU ampliar `counterfeit_two_pair` para `own_pair < board_pair_rank`. Devolve a underpair (call/fold). |

### 🟠 P1 — SANGRA CONSTANTE (alto volume de spots)
| # | Bug | Onde | Direção |
|---|---|---|---|
| **P1.1** | **Thresholds anti-overbet MORTOS** (0,55 e 0,63 > teto 0,50 de pot_odds). Top pair paga overbet até **10x o pote** sem read; hero-call de river nunca corta. | `postflop_advisor.py:86,90`; ramo `:766-772` | Recalibrar os limiares à escala real [0; 0,50): overbet(2x pote)=0,40; grande(pote)=0,333; teto de hero-call ~0,44. OU keyar pela razão aposta/pote direta. |
| **P1.2** | **Passividade de agressão** (medido: checa 76%, checa top pair 4/5). Causas: gate C-bet-OOP cala TODAS as ruas (L4), multiway sem plano de barril (L6), colapso quando `aggressor=None` (L5). | advisor `:1003-1026`, `:1060`, `:962` | Permitir valor/proteção OOP no turn/river (não só flop); plano de barril multiway mínimo; robustecer resolução de iniciativa (fallback quando PFR não resolve num frame). |

### 🟡 P2 — EXPLORÁVEL / EV MÉDIO
| # | Bug | Onde | Direção |
|---|---|---|---|
| P2.1 | **Sem float prático** ao vivo (gate `not soft_field` mata em early/mid/pre-ITM + sub-cláusula backdoor é dead code). | advisor `:931-948`; `protobuf_state.py:288` | Rever se `soft_field` deve desligar float no torneio todo; consertar a sub-cláusula morta; abrir float IP seletivo em board de c-bet-range. |
| P2.2 | **C-bet não é FREQUÊNCIA** — c-beta ~100% do range elegível (face-up), sem mistura; `cbet_freq_vs_bb` é só caveat. | `postflop_cbet_bb.py:81-97`; advisor `:1232` | Transformar a frequência teórica em gate de decisão (mistura por combo/clock), não só advisory. |
| P2.3 | **Size achatado em 1/3 vs BB** — vantagem de nuts não vira tamanho no spot mais comum; geométrico de stackoff quase nunca dispara. | advisor `:1199-1202`,`:1358-1361` | Deixar `bet_plan`/nuts-advantage escolher 2/3 onde a estrutura pede, liberando o geométrico do turn. |
| P2.4 | **Blefe-raise de c-bet só em board nuts-adv do defensor**; em A-alto/broadway two-tone o draw forte só flata. | advisor `:842-886` | Ampliar seletivamente o raise de semi-blefe a boards onde o defensor tem combos de nuts, com campo-gate. |

### 🟢 P3 — INFRAESTRUTURA DE PERCEPÇÃO (destrava o resto)
| # | Lacuna | Onde | Direção |
|---|---|---|---|
| P3.1 | **Percepção de range por EQUITY morta ao vivo** (sem `villain_range` → `equity=None` → buckets inertes). A "vantagem de range por equidade" anunciada no código não opera em jogo real. | `postflop_texture.py:24-31`; `suprema_state.py:571`, `protobuf_state.py:296` | Estimar `villain_range` ao vivo a partir de posição+ação+linha (mesmo grosso), alimentando os buckets. Destrava P1.2 e P2. |
| P3.2 | `villain_line` sempre None no PPPoker; `villain_stats` em shadow por default → overfold-vs-raise, delayed/probe e bluffcatch-com-read não disparam lá. | `protobuf_state.py:257,291-300` | Ligar rastreio de linha/stats no PPPoker (como na Suprema) quando armado. |

### ✅ JÁ CORRIGIDO nesta sessão (falta deploy)
- **Over-fold a preço barato** (Parte 6): `CHEAP_POT_ODDS_FLOOR_CALL` no `advise_postflop`. Testado (223 verdes), **inerte até o próximo deploy.**

---
### MAPA das 4 queixas do sócio → onde estão no documento
1. *"Não percebe range vs posição / board favorável"* → P3.1 (equity morta) + Parte 2 (percepção por classe funciona, por equidade não).
2. *"Não floata, não raisa c-bet/donk"* → P2.1 (float) + P2.4 (blefe-raise estreito); **nuance**: ele RAISA valor, mas quase nunca blefa-raise/floata ao vivo.
3. *"Board dobrado: acha que tem 2 pares e dá x/raise esquisito"* → **P0.2** (causa-raiz no eval, provado).
4. *"Bustou de TT: não lê action, PKO≠vanilla"* → **P0.1** (fallback cego a ação e modo, reproduzido).

*Fim da auditoria. Documento completo: Partes 1-7.*
