# EXTRAÇÃO COMPLETA DA ESTRATÉGIA PRÉ-FLOP — Henrique (NVT)
**Data:** 2026-12-17 · **Frente:** `frente/extracao-ranges-preflop` · **Tipo:** EXTRAÇÃO *read-only* (zero toque em range/código vivo) · **Autor do despacho:** Eduardo

> **Pedido do Eduardo (literal):** *"espero que tenha entendido eu quero TODOS!! todos os ranges… OPEN raise, cold call, 3bet, 4bet, allin, resteal… inclusive aqueles que não citei que são correlacionados com qualquer decisão pré-flop!"*
>
> Este documento é o **mapa legível**. O **conteúdo bruto, mão a mão, de TODOS os 9.552 nós** (todas as 169 mãos de cada range, com frequência e fonte) está nos **APÊNDICES** (`EXTRACAO_RANGES_PREFLOP_APENDICES/`), commitados junto. O relatório embute o **núcleo vivo** (chip-EV) e aponta, família por família, para o apêndice onde está o resto.

---

## ÍNDICE

- **[0] Como ler este documento** (notação, o que é "range" aqui)
- **[1] FONTES — o que alimenta o pré-flop** (live × shadow × ingestão) + provenância
- **[2] Dimensões da estratégia viva** (modos × stages × stacks × posições × nós/spot)
- **[3] O MOTOR — como o vivo escolhe a ação** (roteamento, regime por stack, nunca-abstém, call-off)
- **[4] SIZING — as LEIS de tamanho** (open, iso, 3bet, squeeze, 4bet, blind-war) — `sizing.py`
- **[5] OS RANGES, por família (NÓ × POSIÇÃO × STACK × TIPO):**
  - 5.1 OPEN / RFI (`open_raise`)
  - 5.2 OPEN-SHOVE / push-fold curto (`open_shove`)
  - 5.3 vs_open — COLD-CALL/FLAT + 3BET + FOLD (`vs_open`)
  - 5.4 vs_open_shove — CALL-OFF vs open-jam (`vs_open_shove`)
  - 5.5 vs_3bet — 4BET/CALL/FOLD (`vs_3bet`)
  - 5.6 3bet_shove — 3BET ALL-IN / RESTEAL curto (`3bet_shove`)
  - 5.7 SQUEEZE (open + caller[es])
  - 5.8 LIMP / ISO / LIMP-BEHIND / vs_limp / sb_first_in — batalha de blinds
  - 5.9 DEFESA DO BB e BLIND WAR SB×BB
  - 5.10 CALL-OFF sintetizado por equity (`advise_call_off`)
- **[6] CAMADA ICM/PKO que ALTERA o pré-flop** (`icm_rp.py`)
- **[7] EXPLOIT pré-flop por HUD** (`preflop_exploit.py`)
- **[8] TreeBook — estudo NÃO-executável** (squeeze/4bet/5bet/limp deep)
- **[9] SHADOW / REFERÊNCIA / INGESTÃO** (GTOWizard, PKO reg-life, HRC, deep packs)
- **[10] COBERTURA & LACUNAS** (auditorias vivas + gap-map)
- **[11] APÊNDICES** (dumps completos mão-a-mão)

---

## [0] COMO LER ESTE DOCUMENTO

**Unidade de "range".** O pack guarda cada decisão como um **nó**. Cada nó tem um vetor de **169 mãos** (a grade padrão `AA, AKs, …, 22`) e, por **ação legal** (`fold/call/raise/all_in/three_bet/three_bet_shove/four_bet/limp/check`), uma **frequência 0–1** por mão. O campo `totals` dá a **% de combos** da ação no range.

Notação usada nas tabelas e nos apêndices:
- Mão **sem %** = jogada **100%** daquela ação (ex.: `AA`, `AKs`).
- Mão **com `(xx%)`** = jogada mista naquela % (ex.: `55(50%)` = metade dos combos).
- `[xx.x%]` ao lado da ação = **% de combos** do range inteiro naquela ação (`totals`).
- `outOfRange(n)` = mãos explicitamente **fora** do range daquele nó.
- `[V]` = `validated:true` no pack · `src=` = origem do nó (`solver` = HRC; `nash_pushfold` = tabela Nash push/fold).

**O que é LIVE/efetivo vs SHADOW** está explícito na seção [1]. Resumo: **tudo que está no pack `nvt-ranges-validados.json` é o que o `advise_from_reading`/`advise_first_in` aplica ao vivo.** As ranges `strategy_data/ranges_gtow`, `ranges_pko`, `preflop_hrc`, `preflop_trees` e os packs `*-deep` são **fontes de ingestão / referência / estudo** — não governam o clique por si.

---

## [1] FONTES — o que alimenta o pré-flop

### 1.1 Pack VIVO (a autoridade do clique)
| Papel | Arquivo | Nós | validated | Gerado | sha256 (16) |
|---|---|---|---|---|---|
| **LIVE (default)** | `C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json` | **9.552** | **9.552** | 2026-11-16T23:39 | `ccfc5b7884cd6d1a` |
| REF deep (opcional `--deep`) | `nvt-ranges-deep.json` | 1.200 | 80 | 2026-11-08 | `142090a9f2be773c` |

- O carregador vivo é **`PreflopAdvisor`** (`preflop_advisor.py`). O operador (`operar_mesa.py:321`) usa `DEFAULT_RANGES = find_data('nvt-ranges-validados.json')` e **`--deep` default `None`** (`operar_mesa.py:569`) → **por padrão só o pack validado carrega.** `table_advisor.py:548` exige `--ranges` (o validado) e `--deep` opcional.
- `find_data` (`app_paths.py:18`) acha o pack ao lado do repo (pasta pai), portátil em qualquer PC.
- **Todos os 9.552 nós do pack vivo têm `validated:true`** — o pack já é o merge homologado (curto HRC + deep 30/40/100 + Nash push/fold + PKO reg-life). A proveniência de cada nó fica em `source.id` (`solver`/`nash_pushfold`) e `family` (ex.: `hrc:chip_40`), capturados nos apêndices.
- Carga: `from_file` (um pack) ou `from_files` (validado **primeiro**, depois deep) — `preflop_advisor.py:463-495`. Colisão de chave resolve **validado > referência**, sem sombra silenciosa (B02, `:409-437`), registrada em `manifest()`.

### 1.2 Fontes SHADOW / REFERÊNCIA / INGESTÃO (NÃO governam o clique por si)
| Fonte | Local | Papel | Live? |
|---|---|---|---|
| GTOWizard transcrito | `strategy_data/ranges_gtow/*.json` (63 arq.) | RFI/BB-vs-SB/shove transcritos (chip-EV) | **SHADOW** — nenhuma referência viva fora de ingestão/transcrição |
| PKO reg-life | `strategy_data/ranges_pko/bounty_p*.json` (15 arq.) | Bounty "práticos" reg-life | **SHADOW/ingestão** |
| HRC bruto | `strategy_data/preflop_hrc/nvt-preflop-hrc-*.json` | fonte HRC que gera nós `hrc:*` do pack vivo | **ingestão** |
| TreeBook | `strategy_data/preflop_trees/*.json` (12 arq.) | squeeze/4bet/5bet/limp deep | **ESTUDO** não-executável (`execution_allowed=False`) |
| Deep packs | `nvt-ranges-{deep,icm-deep,pko-deep,eduardo}.json` | referência profunda / fonte reg-life | REF (só entram se passados a `--deep`) |

Detalhe por família na seção [9]. **Ingestão/promoção:** `ingerir_ranges_transcritos.py`, `ingerir_sb_vs_open.py`, `hrc_ingest.py`, `sync_ranges.py`, `promover_ranges.py`, `homologar_ranges_transcritos.py`, `transcrever_*.py` → destino final = o pack validado.

### 1.3 Ferramentas de DUMP/AUDITORIA usadas nesta extração (todas read-only)
`explicar_preflop.py` (explica um spot+mão), `auditoria_preflop_completa.py` (grid first-in), `auditar_preflop_total.py` (varre 57.915 situações), `preflop_coverage.py` (ledger), `gap_map_preflop.py` (classifica buracos), `preflop_advisor.py`/`preflop_equity.py` (`range_from_node`). Dumps completos gerados nos apêndices.

---

## [2] DIMENSÕES DA ESTRATÉGIA VIVA

O pack vivo cobre o produto **modo × stage × stack × posição × spot**:

- **MODOS (4):** `chip_ev` (torneio normal/freezeout sem ICM), `icm` (ICM puro), `pko` (bounty/PKO chip-EV), `pko_icm` (PKO + ICM).
- **STAGES (5):** `early`, `pre_itm`, `mid`, `bubble`, `ft` (reta final). O modo+stage é escolhido ao vivo pela fase detectada (`mtt_rank.py`, bounty readers, ICM stage).
- **STACKS / buckets (11 nativos):** `5, 8, 10, 12, 15, 20, 25, 30, 35, 40, 100` bb. Buckets de consulta `STACK_BUCKETS = (5,8,10,12,15,20,25,30,40,50,60,80,100)` — 50/60/80 **emprestam** o vizinho (flag); ≥100 usa 100 como referência.
- **POSIÇÕES (hero):** `UTG, UTG+1, UTG+2, LJ, HJ, CO, BTN, SB` abrem; **BB** aparece como defensor/blind-war. Mesa de referência **9-max**.
- **SPOTS (12):** `open_raise, open_shove, vs_open, vs_open_shove, vs_3bet, 3bet_shove, limp, limp_call, vs_limp, vs_limp_jam, vs_iso, sb_first_in`.

### 2.1 Contagem de nós por (modo, stage, spot) — inventário vivo (9.552 nós)

```
chip_ev  mid     : open_raise 40  open_shove 40  vs_open 180  vs_open_shove 180  vs_3bet 119  3bet_shove 144  limp 1  limp_call 1  vs_limp 1
icm      mid     : open_raise 48  vs_open 216  vs_3bet 212  sb_first_in 6  vs_iso 6  vs_limp 6  vs_limp_jam 3
icm      pre_itm : open_raise 96  open_shove 40  vs_open 432  vs_open_shove 180  vs_3bet 346  3bet_shove 300  limp 3  limp_call 3  vs_limp 3
icm      bubble  : open_raise 112 open_shove 52  vs_open 504  vs_open_shove 180  vs_3bet 436  3bet_shove 300  sb_first_in 6  vs_iso 6  vs_limp 9  vs_limp_jam 3  limp 3  limp_call 3
icm      ft      : open_raise 112 open_shove 40  vs_open 504  vs_open_shove 180  vs_3bet 443  3bet_shove 300  sb_first_in 6  vs_iso 6  vs_limp 9  vs_limp_jam 3  limp 3  limp_call 3
pko      early   : open_raise 16  vs_open 72  vs_3bet 71
pko      mid     : open_raise 24  open_shove 32  vs_open 108 vs_open_shove 180 vs_3bet 108 3bet_shove 144 limp 1 limp_call 1 vs_limp 1
pko_icm  early   : open_raise 16  vs_open 72  vs_3bet 72  sb_first_in 2 vs_iso 2 vs_limp 2 vs_limp_jam 1
pko_icm  pre_itm : open_raise 24  open_shove 40  vs_open 108 vs_open_shove 180 vs_3bet 103 3bet_shove 216 limp 3 limp_call 3 vs_limp 3
pko_icm  mid     : open_raise 40  vs_open 180 vs_3bet 176 sb_first_in 5 vs_iso 5 vs_limp 5 vs_limp_jam 4
pko_icm  bubble  : open_raise 40  open_shove 40  vs_open 180 vs_open_shove 180 vs_3bet 172 3bet_shove 222 sb_first_in 3 vs_iso 3 vs_limp 6 vs_limp_jam 3 limp 3 limp_call 3
pko_icm  ft      : open_raise 40  open_shove 40  vs_open 180 vs_open_shove 180 vs_3bet 171 3bet_shove 216 sb_first_in 3 vs_iso 3 vs_limp 6 vs_limp_jam 3 limp 3 limp_call 3
```
> Inventário **completo** (cada nó, com os stacks presentes e o flag V/ref): apêndice `INVENTORY.txt` e `INVENTORY_COUNTS.txt`. Totais por modo: **chip_ev 706 · icm 5.123 · pko 758 · pko_icm 2.965**.

---

## [3] O MOTOR — como o vivo escolhe a ação

Fluxo (`preflop_advisor.py`): a leitura da mesa (`table_state`) entra em **`advise_from_reading`** (`:1071`), que chama o núcleo `_advise_from_reading_core` (`:1261`) e, se o núcleo abstiver por **cobertura**, o **`_never_abstain_fallback`** (`:1129`) garante ação. Abstenção só por **percepção** (leitura ruim) — nunca por falta de range.

1. **Classificação do spot** — `infer_live_spot` (`:281`) delega a `strategy.scenarios.classify` (classificador ÚNICO lab+vivo). Converte o cenário (com limpers/callers) no shape legado `{spot, opener, callers, allin}`. Mapeamento: `unopened/limped → first_in`; `open/open_with_callers → vs_open` (ou `vs_open_shove` se all-in); `vs_3bet`; `threebet_cold`; `vs_4bet_or_more → abstain`.
2. **Detecção de SHOVE** — `_opener_is_shove` (`:229`): all-in se o stack atrás do abridor ~0 (`SHOVE_REMAINING_BB=0.75`); **ou** se o prompt só oferece `call/fold` (sem `raise/bet` legal); **ou** aposta ≥ stack do hero; **ou** `to_call ≥ 0.6×stack` (guarda de preço, `SHOVE_CALLOFF_TOCALL_FRACTION`); **ou** commit ≥ 50% do stack e ≥ 15bb (deep). Isso roteia para as tabelas de call-off (`vs_open_shove`, call-off synth).
3. **Bucket de stack** — `bucket_stack` (`:504`): bucket nativo mais próximo. **Alinhamento de grade** (`ALIGN_TOL = 0.20`): um nó validado do MESMO contexto a ≤20% do stack real conta como validado (ex.: 33bb→30bb). Fora disso, **empréstimo flaggeado** (`validated=False`) só para spots `BORROWABLE_SPOTS = {open_raise, open_shove, vs_open, vs_limp}`.
4. **REGIME por stack** — `advise_first_in` (`:929`): na **zona de shove** (`SHOVE_ZONE_MAX_BB = 20`) tenta **`open_shove` ANTES** de `open_raise` (push/fold puro — evita o "mini-raise suicida"); mais fundo, `open_raise` antes. `PUSHFOLD_MAX_BB = 12`. SB/BB sem range de open usam a régua do BTN/CO para ISO sobre limper; no BB, `fold` grátis vira **`check`**.
5. **vs_3bet curto = COMMIT** — até `VS3BET_JAM_MAX_BB = 25` um 3bet enfrentado é tratado como 4bet-jam/call-off mesmo sem nó exato (`_commit_band_vs3bet_cover`, `:1207`).
6. **NUNCA-ABSTÉM** (`_never_abstain_fallback`, `:1129`) — quando falta cobertura, decide pela **teoria mais próxima por TIER de mão** (`_hand_tier`):
   - **Enfrentando aposta:** `premium` núcleo `{AA,KK,QQ,AKs,AKo}` → all-in (curto/all-in) senão call; premium não-núcleo (TT/JJ…) → all-in curto, flat só aposta pequena (`to_call≤3`), reraise grande deep → **fold de proteção**. `strong` + deep + `to_call≤3` → call. Resto → fold.
   - **Sem aposta (first-in-ish):** premium/strong → all_in(curto)/raise; playable deep → raise; **BB → check** (nunca foldar de graça); resto fold.
   - Tudo isso sai `validated=False, execution_allowed=False, exploratory=True` + caveat `GAP_COBERTURA_APROX` → o gap é logado p/ solver depois.
7. **CALL-OFF sintetizado** (`advise_call_off`, `:1839`) — quando falta o nó da decisão de pagar um all-in: calcula **equity da mão vs range de shove Nash do vilão** (Monte-Carlo determinístico, `preflop_equity.equity_vs_range`) e paga se `equity ≥ pot_odds + risk_premium(ICM) − overlay_bounty(PKO)`. Detalhe na seção 5.10.

**Prova de não-abstenção:** `auditar_preflop_total.py` varreu **57.915 situações** (8 pos × 11 stacks × spots × 5 modos/stages × 13 mãos) → **ABSTÉM: 0 (0.00%)**. `auditoria_preflop_completa.py` (first-in, chip-EV): **cobertura 100% (800/800)**, 0 buraco, 0 lixo-EP abrindo, 0 premium sem agir *exceto* os **limps do SB** 10-15bb (AA/KK/QQ/AKs limpam — é a **estratégia de limp do SB**, seção 5.8, não erro).

---

## [4] SIZING — as LEIS de tamanho (`sizing.py`)

Os tamanhos **não** vêm do rótulo do botão nem das apostas históricas do pack — espelham a árvore de aposta contra a qual as ranges HRC foram resolvidas.

| Ação | Tamanho | Fonte |
|---|---|---|
| **OPEN (sem limper)** | **2.0bb SEMPRE**; **2.5bb** só no INÍCIO (late-reg ABERTA **E** stack >40bb) | `OPEN_RAISE_BB=2.0`, `OPEN_RAISE_DEEP_BB=2.5`, `open_size_bb()` `:32` |
| **ISO vs limpers** | open + **1bb por limper**, **capado em 4bb** → 1 limper=3bb, 2+=4bb | `ISO_ADD_PER_LIMPER_BB=1.0`, `ISO_MAX_BB=4.0` (Eduardo 23/11) `:113` |
| **3BET-to** | **3× open IP / 4× open OOP**; na **reta final (ft)** 2.5× IP / 3.5× OOP | `three_bet_mult()` `:43`; `THREEBET_*_MULT` `:22-25` |
| **SQUEEZE** (3bet s/ open+caller) | 3bet mult **+1 open por caller** → IP 0c=3× 1c=4× 2c=5×; OOP 0c=4× 1c=5× 2c=6× | `SQUEEZE_ADD_PER_CALLER_MULT=1.0` `:29`, `count_callers()` `:147` |
| **4BET** | **all-in** (solver) | `recommend_size('four_bet')` `:129` |
| **5BET / open_shove / 3bet_shove / vs_open_shove** | **all-in** (stack) | `:106` |
| **CALL / LIMP / CHECK** | exatos (`to_call` / 1bb / 0) | `:100-105` |
| **BLIND WAR (BB iso do complete do SB)** | o complete do SB conta como **1 limper** → BB iso a **3bb** (não mini-raise 2×) | `_sb_completed()` `:134`, `size_from_reading()` `:174` |

`size_from_reading` (`:165`) monta o contexto da leitura e aplica tudo acima; `ft` reduz os 3bets automaticamente.

---

## [5] OS RANGES, por família

> Cada subseção traz: **o que é**, **inventário vivo** (quais nós existem), **exemplo(s) real(is) mão-a-mão** do núcleo chip-EV, **como ICM/PKO mudam**, **fonte** e **ponteiro para o apêndice** com TODOS os nós daquela família.

### 5.1 OPEN / RFI — `open_raise`
**O que é:** a mão em pote não aberto, regime de open-raise (deep). Ação `raise` (size pela seção [4]). Nós chip-EV existem em **15, 20, 25, 30, 40, 100bb** (abaixo de 15 o regime é push/fold → `open_shove`, seção 5.2). Heroes UTG..SB. Em ICM/PKO há nós equivalentes por stage.

**Exemplo real — chip_ev, UTG, 15bb (`src=solver`):** (nós análogos p/ cada posição/stack no apêndice)
```
All-in [6.5%]: AA(50) AKs(50) AQs(50) AJs(50) ATs(50) A9s(50) A5s(67) A4s(9) AKo(67) KK(50) KQs(50)
               KJs(55) KTs(50) AQo(52) KQo(39) QQ(50) QJs(50) QTs(50) AJo(50) JJ(50) JTs(67) TT(50)
               99(67) 88(67) 77(67) 66(67) 55(65)
Raise  [9.6%]: A8s ATo + AA(50) AKs(50) AQs(50) AJs(50) ATs(50) A9s(50) A7s(50) A6s(66) A5s(33) A4s(15)
               A3s(50) AKo(33) KK(50) KQs(50) KJs(45) KTs(50) K9s(50) K8s(50) AQo(48) KQo(61) QQ(50)
               QJs(50) QTs(50) Q9s(76) AJo(50) KJo(53) QJo(50) JJ(50) JTs(33) J9s(50) KTo(50) TT(50)
               T9s(50) A9o(50) 99(33) 88(33) 77(33) 66(33)
Fold   [83.9%]: resto (lista completa no apêndice)
```
> Leitura: a 15bb o UTG já está no limiar — a maior parte do range "aberto" é **misto raise/all-in**; mãos médias ora abrem ora shovam (depende do runout do mix). Posições mais tardias (CO/BTN) abrem MUITO mais largo; UTG é o mais apertado.

**ICM/PKO:** mesma estrutura, por stage. Em ICM a abertura **aperta** na bolha/FT (bustar custa pay-jump); em PKO alguns opens **alargam** (bounty). Nós: `icm|{pre_itm,bubble,ft}|open_raise`, `pko|{early,mid}`, `pko_icm|…`. **Fonte:** `open_range_combos()` (`:518`, ação `raise`). **Apêndice:** `dump_chip_ev.txt` §open_raise (todos pos×stack); ICM/PKO em `dump_icm.txt`/`dump_pko.txt`/`dump_pko_icm.txt`.

### 5.2 OPEN-SHOVE / push-fold curto — `open_shove`
**O que é:** primeira-aposta all-in no regime curto. `src=nash_pushfold`. Nós chip-EV em **5, 8, 10, 12, 15bb** × todas as posições. É o range que o `advise_first_in` tenta **antes** do open-raise quando stack <20bb.

**Exemplo real — chip_ev, UTG (as % de jam caem com o stack):**
```
5bb  [24.5%]: AA AKs AQs AJs ATs A9s A8s A7s A6s A5s A4s A3s A2s AKo KK KQs KJs KTs K9s K8s AQo KQo QQ
              QJs QTs Q9s AJo KJo QJo JJ JTs J9s ATo KTo TT T9s A9o 99 A8o 88 77 66 55 44 33 + mistos
8bb  [19.6%]: AA AKs..A3s AKo KK KQs KJs KTs K9s AQo KQo QQ QJs QTs Q9s AJo KJo JJ JTs J9s ATo TT T9s A9o
              99 88 77 66 55 44 33 + mistos
10bb [17.0%]: AA AKs AQs AJs ATs A9s A8s A7s A5s AKo KK KQs KJs KTs K9s AQo KQo QQ QJs QTs Q9s AJo JJ JTs
              J9s ATo TT T9s 99 88 77 66 55 44 + mistos
12bb [14.4%]: AA AKs AQs AJs ATs A9s AKo KK KQs KJs KTs K9s AQo KQo QQ QJs QTs AJo JJ JTs TT 99 88 77 66
              55 + mistos
15bb [8.3%] : AA AKs AQs AJs ATs AKo KK KQs KJs KTs AQo QQ QJs JJ TT 99 88 77 + 55(50) 44(50)
```
> Quanto mais curto, mais largo o jam (a 5bb UTG shova ~24%; posições tardias a 5bb passam de 30%). **UTG+2 5bb** já inclui `K6s, Q8s, J8s, 87s`. **Fonte:** nós `open_shove`, `_nash_chip_ev_jam`/`_nash_shadow_node` (`:821`, `:575`). **Apêndice:** §open_shove de cada dump (todas posições × 5-15bb; ICM/PKO/pko_icm por stage).

### 5.3 vs_open — COLD-CALL / FLAT + 3BET + FOLD — `vs_open`
**O que é:** o hero enfrenta **um open** (pote de um raise). O nó carrega as 4 ações num só range: **`3bet`** (valor+blefe), **`Call`** (cold-call/flat), **`All-in`** (3bet-jam/call-off curto) e **`Fold`**. É o maior spot do pack (180 nós só em chip_ev mid; 504 em icm bubble/ft).

**Exemplo real — chip_ev, BB vs BTN open, 25bb (`src=solver`):**
```
3bet  [15.3%]: AA AKs KK QQ + AQs(78) AJs(37) ATs(48) A9s(50) A8s(7) A6s(33) AKo(50) KQs(11) JJ(57)
               JTs(50) JTo(22) T9s(33) A8o(33) Q8o(50) T8o(50) A7o(19)…[blefes offsuit mistos]…J2o(33)
All-in[13.6%]: AQo AJo ATo TT A9o 99 88 77 66 33 22 + AJs(63) ATs(53) A5s(50) KQo(50) QJs(50) QTs(50)
               JJ(43) A5o(86)… (3bet-jam de valor/semibluff no curto-deep de 25bb)
Call  [57.3%]: A3s A2s KJs KTs K9s K8s K5s..K2s Q9s..Q2s J9s..J2s T8s..T2s + muitos offsuit — FLAT largo
               do BB (defende barato, fecha ação, closed pot)
Fold  [13.7%]: 94o 93o 83o 73o T2o 92o 82o 72o 62o 32o + mistos
```
> O **cold-call/flat** é o `Call`. O **3BET de valor** topo (AA/KK/QQ/AKs/AQs); **3bet-blefe** = os offsuit mistos (bloqueadores/desconexão) promovidos pelo exploit vs quem over-folda (seção [7]). Posições IP (ex.: BTN vs CO) flatam mais apertado e 3betam polarizado; o BB flata muito mais largo (desconto do blind + closed pot). **Fonte:** nós `vs_open`; flat consultável por `call_range_combos()` (`:541`). **Apêndice:** §vs_open de cada dump (todo par abridor×respondente × stack × modo).

### 5.4 vs_open_shove — CALL-OFF vs open-jam — `vs_open_shove`
**O que é:** o hero enfrenta um **open all-in** (push/fold). Tabela pura `call/fold`. `src=nash_pushfold`. 180 nós em chip_ev mid (todos os pares × stacks curtos).

**Exemplo real — chip_ev, BB vs SB open-shove, 12bb:**
```
Call [49.6%]: AA AKs..A2s AKo KK KQs..K2s AQo KQo QQ QJs..Q2s AJo KJo QJo JJ JTs..J6s ATo KTo QTo JTo
              TT T9s T8s T7s A9o K9o Q9o J9o T9o 99 98s A8o K8o Q8o J8o 88 A7o K7o Q7o 77 A6o K6o Q6o 66
              A5o K5o 55 A4o K4o 44 A3o K3o 33 A2o K2o 22 + J5s(50) 97s(50) T8o(50) Q5o(50)
Fold [50.4%]: resto (J4s J3s… lixo offsuit médio/baixo)
```
> Blind-war 12bb: BB paga **~50%** do range contra o shove do SB (o SB shova muito largo, o BB tem preço). **Fonte:** nós `vs_open_shove`; alternativa sintetizada por equity = `advise_call_off(shove_spot='open_shove')`. **Apêndice:** §vs_open_shove de cada dump.

### 5.5 vs_3bet — 4BET / CALL / FOLD — `vs_3bet`
**O que é:** o hero **abriu** e enfrenta um **3bet**. Ações: **`All-in`** (4bet-jam / 4bet all-in), **`Call`** (flat o 3bet), **`Fold`**. (Nó guarda hero=abridor, vs=3bettor.) 119 nós chip-EV mid; centenas em ICM.

**Exemplo real — chip_ev, BTN (abriu) vs SB 3bet, 25bb:**
```
All-in[19.4%]: AKo KQs AQo AJo JJ TT 99 44 33 + AKs(66) AQs(34) AJs(62) A5s(16) A4s(75) A3s(62) A2s(80)
               KK(9) KJs(20) K9s(73) KQo(50) QQ(76) ATo(88) A9o(77) 88(50) 55(74)  → 4BET-JAM (valor+blocker)
Call  [29.1%]: AA ATs A9s A8s A7s A6s KTs K8s K6s QJs QTs Q9s QJo JTs J9s T9s 98s A8o 77 66 + AKs(34)
               AQs(66) KK(91) KJs(80) K7s(74) K5s(46)…  → FLAT o 3bet (realiza em posição)
Fold  [51.5%]: Q7s..Q2s J7s..J4s QTo JTo T7s..T4s K9o Q9o… + mistos
outOfRange(70): J3s J2s T3s T2s 94s… (lixo nunca aberto → nem aparece como defesa)
```
> **4BET de valor** = topo que re-jama (AA faz Call-trap aqui!; AKo/KK/QQ/AKs jamam). **4BET-blefe/semibluff** = Ax-suited bloqueador (A5s/A4s/A3s/A2s). **5BET/all-in** aparece como o próprio `All-in` no curto; deep, o 4bet já é o all-in (seção [4]). **Fonte:** nós `vs_3bet`; curto 20-25bb coberto por `_commit_band_vs3bet_cover`. **Apêndice:** §vs_3bet.

### 5.6 3bet_shove — 3BET ALL-IN / RESTEAL curto — `3bet_shove`
**O que é:** o hero re-shova (3bet all-in) sobre um open, no curto. É o **RESTEAL** quando o hero está nos blinds/late e o stack é de jam. Tabela `all_in/fold`. `src=nash_pushfold`. 144 nós chip-EV mid.

**Exemplo real — chip_ev, BB vs BTN open, 12bb (resteal-jam):**
```
All-in[46.0%]: AA AKs..A2s AKo KK KQs..K2s AQo KQo QQ QJs..Q4s AJo KJo QJo JJ JTs J9s J8s J7s ATo KTo
               QTo JTo TT T9s T8s A9o K9o Q9o J9o T9o 99 98s 97s A8o K8o Q8o 88 87s A7o K7o 77 76s A6o
               K6o 66 A5o K5o 55 A4o K4o 44 A3o K3o 33 A2o K2o 22 + Q3s(50) T7s(50) 86s(50) 65s(50)
Fold  [54.0%]: Q2s J6s..J2s T6s..T2s 96s… (lixo)
```
> Resteal a 12bb vs open do BTN: o BB **re-jama 46%** (quase qualquer Ax/Kx/par/broadway + conectores). O range aperta vs opens de posição mais cedo (UTG) e afrouxa vs late. **Fonte:** nós `3bet_shove`; vilão lido por `_shove_range_node` (`:1814`). **Apêndice:** §3bet_shove.

### 5.7 SQUEEZE — 3bet sobre open + caller(es)
**O que é:** não há um spot `squeeze` separado no pack vivo — o squeeze é a **ação `3bet`/`all_in` do nó `vs_open` com `callers≥1`**, com o **SIZE inflado** pela regra de squeeze (seção [4]: +1 open por caller). O **classificador** (`infer_live_spot`, cenário `open_with_callers`) preserva `n_callers`, e `size_from_reading`/`count_callers` (`sizing.py:147`) aplicam o multiplicador. O **range** de squeeze = o range de 3bet/jam do `vs_open` da posição; o **tamanho** é o que muda (dinheiro morto dos callers).

- **SQUEEZE curto** = `3bet_shove` com callers (re-jam sobre open+call).
- **SQUEEZE deep** (multiway profundo) **não é solvado** no pack vivo → cai no **TreeBook de estudo** `open_two_callers_BB_*` (seção [8]) e, ao vivo, no **nunca-abstém** (premium jama/3beta; resto fold). É **lacuna conhecida** (seção [10]).

**Fonte:** `sizing.SQUEEZE_ADD_PER_CALLER_MULT` (`:29`), `recommend_size('three_bet', callers=n)` (`:122-128`), `preflop_tree_book._family('open_two_callers_BB_…')`.

### 5.8 LIMP / ISO / LIMP-BEHIND / vs_limp / sb_first_in — batalha de blinds
Família de spots de limp (pequena no chip-EV: `limp`, `limp_call`, `vs_limp` = 1 nó cada a 25bb SB/BB; rica em ICM/PKO por stage).

- **`limp` (SB first-in, 25bb)** — o SB mistura **Raise 24% / Limp 49% / All-in 14% / Fold 13%**. **AA/KK/QQ LIMPAM** (trap) junto com muito range marginal — é a **estratégia de limp do SB** (por isso a auditoria "premium não agiu" no SB 10-15bb é esperada, não bug).
- **`limp_call` (SB, 25bb)** — o que o SB limpa e paga um iso: `All-in 18.5% / Call 46.8% / Fold 34.6%`; `outOfRange: AA AKs KK QQ` (esses não limp-callam — abrem/raisam).
- **`vs_limp` (BB vs limp do SB, 25bb)** — o BB **isola (Raise 43%)**, shova 8%, e **dá Check 49%** (nunca folda de graça). Mãos do iso: AA–77, Ax, broadways, muitos suited.
- **`sb_first_in`** / **`vs_iso`** / **`vs_limp_jam`** — spots ICM/PKO adicionais (SB primeiro a agir; defesa do iso; jam vs limp).

**ISO vs limpers (regra viva, `preflop_advisor.py:83` + `_is_iso_hand` `:92`):** o field limpa muito valor → **não** punir com a range larga de open. **ISO-raise só mão com blocker + jogabilidade multiway**; o resto que a range abriria vira **LIMP-BEHIND (flat)** — e **só em posição tardia** (`_LIMP_BEHIND_POS = {BTN, CO, SB}`); de EP/MP não se limpa behind (iso ou fold). Régua do iso = o **range de open da PRÓPRIA posição** (`_iso_worthy` `:964`); SB/BB usam a régua do **CO** (mais apertada que BTN, Eduardo 23/11). Size do iso pela seção [4] (3bb/4bb cap).

**Apêndice:** §limp/§limp_call/§vs_limp/§sb_first_in/§vs_iso/§vs_limp_jam de cada dump.

### 5.9 DEFESA DO BB e BLIND WAR SB×BB
- **Defesa do BB vs open** = o nó `vs_open` com hero=BB (exemplo em 5.3): flat muito largo + 3bet polarizado + fold do lixo; o size do vilão (via `_opener_is_shove`) decide se é flat ou call-off.
- **Blind war SB×BB:** SB abre/limpa (5.8); BB **isola o complete do SB a 3bb** (o complete conta como 1 limper, `sizing.py:174`), defende largo e **dá check grátis** quando aplicável; vs shove do SB usa `vs_open_shove` (5.4) ou call-off synth. BB **nunca folda com check disponível** (regra viva, `advise_first_in` `:957`).
- **RESTEAL/STEAL:** steal = open largo de CO/BTN/SB (5.1/5.2) com **exploit de steal** vs blinds tight (seção [7], `STEAL_VS_TIGHT_BLINDS`/`STEAL_AGGRESSIVE_VS_NIT`); resteal = `3bet_shove`/3bet do `vs_open` dos blinds (5.5/5.6).

### 5.10 CALL-OFF sintetizado por equity — `advise_call_off` (`:1839`)
Quando falta o nó validado da decisão de **pagar um all-in**, o motor **sintetiza** por equity (não inventa range):
1. Pega o **range de shove Nash do vilão** (`_shove_range_node`, spot `3bet_shove` ou `open_shove`, bucket mais próximo).
2. **Equity** da mão do hero vs esse range até o showdown — `equity_vs_range` (`preflop_equity.py:143`), Monte-Carlo determinístico (seed fixo, cache por nó+cartas).
3. **Pot odds** `required_equity = to_call/(pot+to_call)` (`:132`).
4. **ICM:** soma o **risk premium** (`icm_rp.risk_premium`/proxy `_icm_risk_premium`); com stack do vilão conhecido usa **risk advantage** (quem cobre pressiona).
5. **PKO:** `bounty_bb` (entrada) vira **pote extra** quando o hero **cobre** o shove (vencer elimina) → exige menos equity.
6. **Exploit:** `shove_calloff_delta(profile)` ajusta o limiar pelo perfil do shover (loose → paga mais largo; nit → aperta).
7. Decisão: `call` se `equity ≥ pot_odds + rp + delta − bounty`, senão `fold`. Sai `exploratory, execution_allowed=False` (gate externo autoriza o clique).

**Fonte:** `advise_call_off`, `preflop_equity`, `icm_rp`, `preflop_exploit.shove_calloff_delta`.

---

## [6] CAMADA ICM/PKO que ALTERA o pré-flop (`icm_rp.py`)

Modelo de **referência calibrado** (não é solver de ICM), calibrado pela skill `poker-icm-mtt`. Só atua em `mode ∈ {icm, pko_icm}` (chip-EV e pko-puro = RP 0).

**Risk Premium (RP) = equity extra exigida além das pot odds p/ pagar all-in:**
- **Base por fração de field** (stacks iguais): 75%→2.2% · 50%→3.5% · 25%→7.9% · bolha ITM→13.5% (`_FIELD_RP`, interpolado). Base por **stage** quando não há fração: `pre_itm 5% · bubble 13.5% · ft 11.5% · mid 3.5%` (`_STAGE_RP`). Teto `RP_CAP=30%`.
- **Cobertura (assimetria par-a-par):** `coverage_factor = min(1, villain/hero)`. Quem **cobre** arrisca só o stack do vilão → RP menor; quem é **coberto** arrisca o próprio → RP cheio.
- **Refino de FT/bolha pela MESA toda** (`table_pressure_factor`): **rank** de stack (chip-leader 0.75 e short 0.70 têm RP menor; **2º em fichas = pico 1.20**) + **"RP na lua"** (stack moribundo ≤1.5bb na mesa → pay-jump iminente, RP ×1.5). Cap combinado 1.6.
- **PKO:** `PKO_RP_SCALE=0.6` (bounty alivia a pressão ICM pura) + **`bounty_power`** (desconto do bounty como fração de pote extra, só se o hero cobre).

**Como MUDA o pré-flop:** eleva o **piso de equity** para **call-off/call de all-in** → na bolha/FT **aperta** defesa do BB, call de shove, 4bet-jam marginal; o **jam Nash chip-EV é largo demais sob ICM** → `ICM_JAM_MODES` **dropa os jams marginais** (piso = `stage_rp × stack × 0.30`, `ICM_JAM_CALLED_PROXY`). PKO **afrouxa** (bounty desconta). `risk_advantage` POSITIVO = o hero cobre → **pressiona** (3beta/jama mais).

**Fonte:** `icm_rp.py` inteiro; `scale_bounty_bb` (`preflop_advisor.py:355`); `_icm_jam_floor_bb` (`:808`); constantes `ICM_JAM_MODES`/`ICM_JAM_CALLED_PROXY` (`:70-71`).

---

## [7] EXPLOIT pré-flop por HUD (`preflop_exploit.py`)

**Delta BOUNDED sobre o GTO** (ranges validadas = base e autoridade). Nunca reescreve o range: **só** promove/rebaixa mãos que o GTO **já joga com alguma frequência** (lê o `mix` da advice; `MIN_MIX=0.10`). Nunca abre/3beta fora do range; nunca folda o que o GTO joga 100%.

| Gatilho | Condição | Desvio |
|---|---|---|
| `THREEBET_BLUFF_VS_FOLD3BET` | `fold3bet ≥ 55%` e GTO 3beta ≥10% | fold/call → **3bet-blefe** |
| `NO_3BET_BLUFF_VS_STATION` | station (`fold3bet<30`) e mão não-valor | 3bet → **call** (realiza equity) |
| `TIGHTEN_FLAT_VS_NIT` | nit e flat misto (<80%) | call → **fold** |
| `FLAT_WIDE_VS_FISH` | fish e GTO paga ≥10% | fold → **call** (isola o peixe) |
| `STEAL_VS_TIGHT_BLINDS` | CO/BTN/SB, blinds tight, GTO abre ≥10% | fold → **raise** |
| `STEAL_AGGRESSIVE_VS_NIT` | blinds nit, mão jogável (`_steal_worthy_aggressive`) | fold → **raise** (expande) |

3bet de **valor** (mantém vs station) = `QQ+, AK, AQs` (`_is_value_3bet`). Steal agressivo evita lixo offsuit desconexo. Call-off: `shove_calloff_delta(profile)` (usado em 5.10). **Fonte:** `preflop_exploit.py`; perfis em `hud_exploit.classify_villain`.

---

## [8] TreeBook — ESTUDO NÃO-executável (`preflop_tree_book.py` + `strategy_data/preflop_trees/`)

Livro de **árvores de EV solvadas** (provider GTOpen) para spots específicos **sem nó no pack vivo**. Carga preguiçosa (`_trees()` `:639`). Devolve conselho **de referência/estudo** — `execution_allowed=False`, **nunca clica** (`:834`). `lookup` exige `mode=chip_ev, stage=mid, regular` e distância de contexto ≤ `ln(3)`.

| Família (arquivo) | Cenário | Depths |
|---|---|---|
| `two_limps_BTN_{50,80,200}` | BTN sobre 2 limpers (UTG,HJ) | 50/80/200bb |
| `open_two_callers_BB_{50,80,200}` | **SQUEEZE** deep: BB sobre open(UTG)+2 callers(HJ,CO) | 50/80/200bb |
| `CO_vs_SB_3bet_{50,80,200}` | CO enfrenta 3bet do SB → **4bet** | 50/80/200bb |
| `SB_vs_CO_4bet_{50,80,200}` | SB enfrenta 4bet do CO → **5bet** | 50/80/200bb |

Cobre justamente os buracos deep (squeeze deep, 4bet/5bet deep, limp deep) como **estudo**. **Fonte:** `preflop_tree_book.py`; `_tree_consult`/`_tree_from_reading` (`:831`, `:1038`).

---

## [9] SHADOW / REFERÊNCIA / INGESTÃO

### 9.1 GTOWizard transcrito — `strategy_data/ranges_gtow/*.json` (63 arquivos) — SHADOW
Estrutura: `{source, spot, stack_bb, tool:'gtowizard_chipev', summary:{fold/call/raise/allin %+combos}, hands:{MÃO:{ação:freq}}}`. Cobre, por stack (12,15,30,40,50,70,100bb):
- **RFI por posição:** `rfi_{utg,utg1,lj,hj,co,btn,sb}_*bb` (8 posições × 7 stacks).
- **BB vs SB:** `bb_vs_sb_rfi_*bb` (BB enfrenta open do SB), `bb_vs_sb_limp_*bb` (BB vs limp do SB), `bb_vs_sb_shove_{10,12,15,20}bb` (BB vs shove do SB).
Ex. `rfi_btn_40bb`: raise 51.4% / fold 48.1% / allin 0.5%. **Papel:** fonte de transcrição/validação; **sem referência viva** fora de `ingerir_*`/`transcrever_*`.

### 9.2 PKO reg-life — `strategy_data/ranges_pko/bounty_p*.json` (15 arquivos) — SHADOW/ingestão
Estrutura `{source:'Bounty Ranges Praticos', context:<texto>, tool:'reg_life_bounty_solver', summary, hands}`. Ex. `bounty_p12_0` (Blind War SB): fold 54% / raise 46%. Fonte dos nós PKO reg-life (via `nvt-ranges-eduardo.json`, 80 nós, engine `reg-life-transcrito`).

### 9.3 HRC bruto — `strategy_data/preflop_hrc/nvt-preflop-hrc-20261114.json` — ingestão
Fonte HRC que o `hrc_ingest.py`/`hrc_tree_ingest.py` converte nos nós `family:hrc:*` (chip_40, pko_early/mid, etc.) do pack vivo.

### 9.4 Deep packs — REF (só com `--deep`)
`nvt-ranges-deep.json` (1200 nós, 80 val — 40/100bb reference), `nvt-ranges-icm-deep.json` (480, 0 val), `nvt-ranges-pko-deep.json` (480, 0 val), `nvt-ranges-eduardo.json` (80 val — reg-life/PKO fonte).

---

## [10] COBERTURA & LACUNAS

### 10.1 Provas vivas (rodadas nesta extração, read-only)
- **`auditar_preflop_total.py`** → **57.915 situações, ABSTÉM 0 (0.00%)**. *"ZERO ABSTEM: toda situação pré-flop tem ação."*
- **`auditoria_preflop_completa.py`** (first-in, chip-EV, 8 pos × 10 stacks) → **cobertura 100% (800/800)**; ações {raise 322, all_in 328, fold 134, limp 16}; **0** lixo-EP abrindo, **0** buraco; os 6 "premium que não agiu" = **limps do SB** 10-15bb (estratégia de limp, 5.8).

### 10.2 Gap-map (`gap_map_preflop.py` sobre o pack vivo) — onde é TABELADO vs falta SOLVE
Classificação dos buracos **executáveis** (células modo×stage×spread×spot×bucket×par que o vivo pode pedir):
- **NEEDS_RANGE 83%** (9.659 células) — só há nó **distante**: jam 20-25bb não cobre 5-15bb; **squeeze deep e PKO deep não solvados**. Topo: `pko_icm 3bet_shove/vs_open/vs_3bet`, `icm 3bet_shove/vs_3bet/vs_open`. → **NÃO fabricar**; é o que o nunca-abstém (teoria mais próxima) e o TreeBook (estudo) cobrem hoje.
- **BUCKET_MISMATCH 12%** (1.414) — nó adjacente ≤20%: **já alinhado** pelo advisor (não é lacuna real).
- **SPREAD_MISSING 5%** (560) — existe noutro spread (só `open_shove` ICM/pko_icm): ingerir o spread faltante.
- **SPARSE 0%** — **nada** totalmente ausente.

### 10.3 Lacunas conhecidas (confirmadas pelo código/ferramentas)
1. **Squeeze DEEP** (multiway profundo) — sem nó solvado; coberto por estudo (TreeBook `open_two_callers_BB`) + nunca-abstém. (memória: *cobertura 96,4%, resta squeeze deep + vs_limp*.)
2. **vs_limp** fora da batalha de blinds SB×BB — o nó `vs_limp` modela BB vs limp do SB; limp de EP/MP multiway cai no iso/limp-behind heurístico.
3. **PKO/ICM deep** (30-100bb em `3bet_shove/vs_3bet/vs_open`) — grade nativa PKO topa em 25bb; deep usa borrow flaggeado / nunca-abstém.
4. **4bet/5bet DEEP** — executável só até o commit-band; deep vira estudo (TreeBook `CO_vs_SB_3bet`, `SB_vs_CO_4bet`).
5. **50/60/80bb** — degraus sem solve: emprestam o bucket vizinho (flag `STACK_BUCKETED`).

### 10.4 Nota sobre a ferramenta de ledger
`preflop_coverage.py` **falha** neste pack (espera `node['spread']` top-level; o pack novo guarda `spread` opcional) — **não corrigido** (cerca: zero toque em código). As contagens de cobertura acima vêm do **inventário direto** (seção 2.1 / apêndice `INVENTORY.txt`) + gap-map + auditorias, que não dependem dessa ferramenta.

---

## [11] APÊNDICES — extração COMPLETA mão-a-mão (commitados)

Pasta `docs/frentes_1612/EXTRACAO_RANGES_PREFLOP_APENDICES/`:

| Arquivo | Conteúdo | Tamanho |
|---|---|---|
| `dump_chip_ev.txt` | **706** nós chip-EV, todos os spots, cada mão com freq+% | ~0.9 MB |
| `dump_icm.txt` | **5.123** nós ICM (early/pre_itm/mid/bubble/ft) | ~8.0 MB |
| `dump_pko.txt` | **758** nós PKO (early/mid) | ~1.0 MB |
| `dump_pko_icm.txt` | **2.965** nós PKO-ICM | ~4.4 MB |
| `INVENTORY.txt` | catálogo de **todos** os nós: mode\|stage\|spot\|hero\|vs → stacks presentes (V/ref) | ~0.1 MB |
| `INVENTORY_COUNTS.txt` | contagem por (modo,stage,spot) | — |

Cada bloco de nó nos dumps: `[V] modo|stage|stackbb|spot|hero|vs|spread|src` seguido de uma linha por ação (`Ação [totals%]: mãos…`) e `outOfRange`. É a materialização literal de **todas as 169 mãos de cada um dos 9.552 ranges** do pack vivo — o "TODOS" do pedido.

---

### Procedência desta extração
Pack vivo `nvt-ranges-validados.json` sha256 `ccfc5b7884cd6d1a…` (9.552 nós). Dumps gerados por script read-only (`range_from_node`-equivalente sobre `freq`/`hands`). Nenhum range, nó, size ou linha de decisão foi alterado; nada foi armado; nenhuma GUI foi lançada. Trabalho exclusivo na worktree `_wt_preflop`, branch `frente/extracao-ranges-preflop`.
