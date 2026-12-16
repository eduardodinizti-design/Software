# F14 — READS VIVOS · Inventário + Medição + Spec da fiação (Passo 1)

**Data:** 2026-12-16 · **Branch:** `frente/f14-reads-vivos` · **Dono:** Camille (frente F14)
**Escopo deste passo:** SÓ inventário + medição + spec em papel. **ZERO mudança de fiação, nada arma, caminho de clique intocado.** O Passo 2 só começa após homologação da Camille; a virada de flag é palavra do Eduardo.

> Fonte de dados (read-only): `C:/Meus Projetos/Aplicativos/_repo_software/logs/suprema_raw/*.jsonl` (28 arquivos, 134.551 linhas) e `.../logs/exploit_db.json`. Esses `logs/` são gitignored (não vivem na worktree). Nenhum deles foi alterado.

---

## 1. Mapa do pipeline de reads (read-only, com arquivo:linha)

### 1.1 Fontes de stat de vilão (duas pontes, ambas default-inertes)

| Ponte | Arquivo:linha | O que produz |
|---|---|---|
| **DB pré-computada (campo)** | `field_live.py:32` `hud_from_seats(seat_to_id, db)` · `field_live.py:85` `hud_from_table(seats, players, db)` | `{seat: {'stats':{8 stats}, 'confidence':'high', '_age':0, 'category','tags','hands','_source':'field_db'}}` para cada assento cujo **uid está no `exploit_db` com `hands>=30`** (`MIN_HANDS`, `field_live.py:19`). Assento sem uid / uid fora da DB / amostra <30 = **omitido** (o advisor cai na base). |
| **HUD por OCR da tela** | `table_advisor.py:400-406` (`read_seat_huds`) | mesmo formato `state['hud']`, lido da tela — caro (~1s/8 assentos), opt-in por `enable_hud`. Fora do caminho Suprema vivo. |

### 1.2 Classificador

`hud_exploit.py:27` **`classify_villain(stats)`** → `dict(category, tags, bluffcatch_delta, aggressive, passive)`.
- `stats` vazio/None → `category='unknown', tags=[], bluffcatch_delta=0.0, aggressive=False, passive=False` (`hud_exploit.py:31-33`). **Este é o "profile vazio".**
- Limiares em `hud_exploit.py:13-20` (FISH_GAP=15, NIT_VPIP=15, LAG_PFR=24…). Os 8 stats (ordem fixa): `vpip, pfr, steal, cr, threebet, fold3bet, cbet, foldcbet` (`hud_exploit.py:9`).
- `shove_calloff_delta(profile)` (`hud_exploit.py:91`) e `exploit_caveats(profile)` (`hud_exploit.py:111`) derivam do mesmo profile.

### 1.3 Seleção do vilão + gate de confiança

- `villain_stats_shadow.py:71` `pick_villain_seat(state)` — agressor-vilão rastreado; HU = único vilão; **multiway sem agressor conhecido → None (pula, não chuta)**.
- `villain_stats_shadow.py:89` `_stats_of(hud, vseat)` — só usa entry com `confidence=='high'` e `_age` falsy (mesmo gate do advisor, `table_advisor.py:103-108`).

### 1.4 Onde o modo shadow/armed decide

`villain_stats_shadow.py:31` `mode()` lê **`NVT_VILLAIN_STATS` = off|shadow|armed** (default **shadow**; valor inválido → shadow).
`villain_stats_shadow.py:212` `apply(..., advise_fn)`:
- **off**: `advise_fn(None)`.
- **armed**: resolve `vstats` (defensivo) e `advise_fn(vstats)`.
- **shadow** (default): o VIVO é SEMPRE `advise_fn(None)`; se houver vilão casado, roda `advise_fn(vstats)` **à parte** e loga o delta. Nunca altera o vivo. **INVARIANTE (`villain_stats_shadow.py:221`): em shadow/off a advice devolvida é exatamente a de `advise_fn(None)`.**

### 1.5 Consumidores (quem recebe o quê)

| Consumidor | Arquivo:linha | Campo recebido | Carve-out que o read ACIONA |
|---|---|---|---|
| **Pós-flop bluff-catch** | `postflop_advisor.py:557-559` | `villain_stats` → `profile` | `ex_delta = profile['bluffcatch_delta']` (bounded ±0.07, `hud_exploit.py:20`) somado à equity exigida. **profile None → `ex_delta=0.0`** (`postflop_advisor.py:558`). É o vazamento OF-1 do F10: o `passive` que empurraria o over-fold **nunca dispara no default**. |
| **Pós-flop (read passivo, 2º ponto)** | `postflop_advisor.py:1495` | idem | idem (`_rvp = classify_villain(...)`) |
| **Pré-flop call-off vs shove** | `preflop_advisor.py:1914-1916` | `villain_stats` → `profile` | `ex_delta = shove_calloff_delta(profile)` (bounded ±0.06, `hud_exploit.py:108`) somado à equity ICM exigida. **profile None → `ex_delta=0.0`**. |

### 1.6 Caminho VIVO Suprema (como chega hoje)

- **Mapa seat→uid:** `suprema_state.py:455` `SupremaTable.seat_to_id()` → `{seat_key: uid}` (uid da raiz da msg = hero, `suprema_state.py:188-190`).
- **Pós-flop:** `suprema_state.py:773-799` monta o closure `_advise(_vstats)` (advise_postflop + `postflop_sizing.enforce`) e chama `villain_stats_shadow.apply(..., seat_to_id=table.seat_to_id(), db=villain_stats_shadow.load_db(), advise_fn=_advise)`. **Default shadow ⇒ `_advise(None)` ⇒ idêntico ao legado.**
- **Pré-flop:** `suprema_state.py:824-832` só injeta `state['hud']` **quando `NVT_VILLAIN_STATS=='armed'`** (`field_live.hud_from_seats`). Shadow/off ⇒ sem hud ⇒ byte-a-byte legado.
- **Protobuf (PPPoker/outras):** espelho em `protobuf_state.py:292-313` + `seat_to_id_from_entry` (`protobuf_state.py:141`).
- **`table_advisor.advise_table`** (outro caminho, observadores): bridge em `table_advisor.py:411-415` (`field_live.hud_from_table` com `field_players`+`field_db`) e anotação de tags em `:418-420`. `operar_mesa.py:730,960-970` liga esse caminho **só com `--field-exploit`**.

### 1.7 Tags manuais (frente irmã F9) — fora do consumo de decisão

`player_tags.TagStore` (`player_tags.py:36`) grava uid→tag (JSON `logs/player_tags.json`). `tag_plan.resolve/canonical` (`tag_plan.py:80,57`) traça plano por tag. `tag_live.annotate_hud` / `attach_shadow` (chamados em `table_advisor.py:418-420,473-475`) **só anotam/sombream** — não mexem em `recommended`. **Fora do escopo do F14** (consumo de tag no pré-flop é a frente seguinte).

---

## 2. Medição sobre o corpus real (3.072 mãos MTT Suprema)

Script read-only (não wired): `scratchpad/f14_medir_reads.py` (reproduz `hud_from_seats`+`classify_villain` sobre o corpus; não importa nenhum caminho de decisão). Chave de mão = `(roomID, game_counter)`; hero = uid na raiz da msg (`487238`, `1754193`); vilão = qualquer outro uid em `game_seat`.

```
arquivos jsonl ...... 28
linhas lidas ........ 134.551  (parse_err=0)
MAOS distintas ...... 3.072          (≈ as "3.056" do briefing; delta = frames extra/mãos parciais)
hero_uids (raiz msg)  2  -> [487238, 1754193]
VILAOS distintos .... 1.270
exploit_db entries .. 2.658  (TODOS com hands>=30; base cash PPPoker)
```

**Mãos por vilão (distribuição):**

| mãos observadas | nº de vilãos |
|---|---|
| 1 | 67 |
| 2–4 | 238 |
| 5–9 | 262 |
| 10–29 | 473 |
| 30–99 | 227 |
| 100+ | 3 |

média = 17,14 · mediana = 11 · max = 140 mãos/vilão.

### 2.1 Taxa de profile NÃO-VAZIO — realidade de HOJE (DB cash)

```
vilãos casados no exploit_db ........ 114 / 1.270   (8,98%)
TAXA profile não-vazio (por obs mão×vilão) . 2.407 / 21.762   (11,06%)
categorias dos casados ............... {reg: 80, fish: 29, nit: 5}
```

**→ No default (shadow) a taxa efetiva que alimenta a decisão é 0%** (o vivo é sempre `advise_fn(None)`). Mesmo se armado HOJE contra a DB cash, só ~11% das observações vilão×mão teriam qualquer profile.

### 2.2 ⚠️ O casamento de hoje é AMBÍGUO (não é prova de mesma pessoa)

Os espaços de uid **se sobrepõem numericamente**, então um match não prova ser o mesmo humano:

```
exploit_db uid range ........ min=120.619  max=13.872.996  mediana=1.667.930
Suprema villain uid range ... min=287.830  max=1.851.602   mediana=1.428.169
db keys dentro do range Suprema [287.830 .. 1.851.602]: 1.598 de 2.383
```

O `exploit_db` é **construído do PPPoker (cash)** (`field_live.py:5`; MEMORY: ~389k mãos PPPoker). Como as faixas de id colidem, cada um dos 114 matches pode ser (a) coincidência de inteiro = **stats de um estranho**, ou (b) mesmo humano **em outro formato de jogo (cash ≠ MTT)** = ranges/tendências diferentes. **Em qualquer das hipóteses, armar contra a DB cash alimentaria a decisão Suprema com um read de população errada.** É exatamente o que a regra "populações não se misturam" proíbe e o que o Passo 2 resolve.

### 2.3 Potencial do Passo 2 (base Suprema-only, do próprio corpus)

```
vilãos com >=30 mãos NO corpus Suprema ... 230  (18,11% dos vilãos)
vilãos com >=100 mãos .................... 3
obs (mão×vilão) alcançáveis (de vilão >=30 mãos) . 10.809 / 21.762  (49,67%)
```

Uma base construída **só da população Suprema** cobriria ~18% dos vilãos distintos, mas **~50% das observações vilão×mão** (os vilãos recorrentes concentram as observações). Teto limitado por amostra: só 3 vilãos passam de 100 mãos em 3.072 mãos — a base cresce com o grind.

---

## 3. Spec da fiação (papel — para o Passo 2)

### 3.1 O que o MODO ARMADO muda na decisão

| | SHADOW (default) / OFF | ARMED |
|---|---|---|
| Pós-flop | `villain_stats_shadow.apply` devolve `advise_fn(None)` (shadow loga delta à parte) | `apply` resolve `vstats` e devolve `advise_fn(vstats)` → `profile` nudgeia `bluffcatch_delta` (±0.07) |
| Pré-flop | `state['hud']` **não** é injetado (`suprema_state.py:826` só injeta se `mode()=='armed'`) | `hud_from_seats` injeta `state['hud']` → call-off usa `shove_calloff_delta` (±0.06) |
| Efeito máximo | nenhum (0%) | nudge BOUNDED da equity exigida; só ACIONA carve-outs já existentes |

### 3.2 Campos que cada consumidor recebe

- **Pós-flop** (`advise_postflop(..., villain_stats=...)`): dict dos **8 stats**; vira `profile` com `bluffcatch_delta` consumido em `postflop_advisor.py:558`.
- **Pré-flop call-off** (`advise_call_off(..., villain_stats=...)`): mesmos 8 stats via `state['hud'][vseat]['stats']` com gate `confidence=='high'` (`preflop_advisor.py:1446`); vira `profile` com `shove_calloff_delta` em `:1915`.
- Proveniência marcada: `_source='field_db'` (`field_live.py:57`) distingue DB da leitura de tela.

### 3.3 Regra de FALLBACK (INEGOCIÁVEL)

1. **profile VAZIO ⇒ comportamento de HOJE, byte a byte.** Garantido na origem: `classify_villain(None/{})` devolve `bluffcatch_delta=0.0` e `aggressive/passive=False` (`hud_exploit.py:31-33`), e cada consumidor faz `ex_delta = ... if profile else 0.0` (`postflop_advisor.py:558`, `preflop_advisor.py:1915`). `ex_delta=0.0` ⇒ equity exigida idêntica.
2. **O read só pode ACIONAR carve-outs que JÁ EXISTEM** (`bluffcatch_delta`, `shove_calloff_delta`) — **nunca muda a política base** (ranges, sizes, roteamento). Delta sempre bounded (±0.07 / ±0.06).
3. **Gates de omissão seguros:** uid ausente / fora da DB / `hands<30` / `confidence≠high` / multiway sem agressor ⇒ omite o assento ⇒ profile vazio ⇒ fallback (1).
4. **Invariante de arme** (padrão F9/F12): em DRY, diff enumerado decisão-com-read × decisão-sem-read sobre o corpus; toda mudança de rótulo/ação listada, não escondida. A virada do flag é palavra do Eduardo.

### 3.4 Populações NÃO se misturam (registro para o Passo 2)

- A base de vilões **Suprema** é **separada** da base **cash PPPoker** (`exploit_db.json` atual). A cash fica **intocada**.
- Motivo medido (§2.2): os id-spaces colidem numericamente → casar contra a DB cash é read de população errada.
- Passo 2 constrói **offline** uma base só da população Suprema (`logs/suprema_raw`), chaveada pelo uid Suprema, e liga o pipeline pro profile chegar ao advisor **com instrumentação de chegada** (taxa de profile não-vazio no log, padrão F12), **ainda em DRY** até prova + palavra do Eduardo.

---

## 4. Cerca cumprida (arquivos tocados)

- **Criado só:** este doc (`docs/frentes_1612/F14_READS_VIVOS_INVENTARIO_PASSO1_2026-12-16.md`).
- **Script de medição:** fora da worktree, no scratchpad (`scratchpad/f14_medir_reads.py`) — read-only, **não wired**, não commitado.
- **ZERO** mudança em `field_live.py`, `hud_exploit.py`, `villain_stats_shadow.py`, `tag_plan.py`, `suprema_state.py`, `protobuf_state.py`, advisors ou qualquer fiação. Nada armado. Caminho de clique intocado.

---

## 5. O que fica pro Passo 2 (depende da homologação da Camille + palavra do Eduardo)

1. **Build offline da base Suprema-only** (chaveada por uid Suprema, a partir de `logs/suprema_raw`), separada da cash — teto ~18% dos vilãos / ~50% das obs com a amostra atual.
2. **Ligar o pipeline** pro profile Suprema chegar ao advisor, com instrumentação de chegada (taxa de profile não-vazio no log, padrão F12).
3. **Prova em DRY** + diff enumerado (decisões com read × sem read no corpus) antes de qualquer arme. Virada do flag = Eduardo.
4. **Fora do escopo de propósito:** consumo de tags/stats no PRÉ-FLOP (frente seguinte, quando os reads existirem).
