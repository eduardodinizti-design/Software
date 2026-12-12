# SPEC — FIX-3: HUD/reads universais + tags que decidem + database legada · SÓ DOCS

**Bloco 2 / Entrega 1** · 2026-12-10 · branch `next/fix-henrique2.0-1012` · **SÓ DOCS, nada implementado.** Rito Blocos 0/1: gate da Camille → implementação só após aprovação.

## Resumo de design
- **Não existe banco sqlite histórico** de mãos/jogadores. O legado real são **hand histories em TEXTO**; a **DB de reads viva** é `logs/exploit_db.json` (2658 jogadores, chaveada por **UID numérico PPPoker**).
- A **captura da Suprema é esqueleto** (`inject_emit.js` no-op) → a Suprema **consome** reads (shadow) mas **não abastece** a base. **XPoker = só decoder offline.**
- A **tag MANUAL não decide nada ao vivo** hoje (nenhum caller passa `tag_store`); só o **perfil AUTOMÁTICO** modula a decisão, **bounded dentro de ranges validados** (não inventa estratégia). **Anticolisão NVT "dura" só roda em teste** — ao vivo é SOMBRA.
- ⇒ FIX-3 = unificar a base por (plataforma,uid), ligar a captura da Suprema, cabear a tag na decisão com travas e auditoria, importador idempotente. Tudo **validated=False** até homologar.

---

## 1. Inventário da database legada da Suprema
**(a) Hand histories em TEXTO (matéria-prima legada real)** — `C:\Hand2Note4Hh\<sala>\ANO\MÊS\DIA\*.txt`:
- SupremaPoker: **33 arquivos, 4,7 MB** (mais antigo 2026/08/14) — **vieram de IMPORT do H2N, não da nossa captura.**
- PPPoker: 253 arq./33 MB (fonte real do exploit_db) · Xpoker: 74 arq./9,2 MB · KKPoker: 2 arq./136 KB.
- Destino de escrita da nossa captura: `hand_text_sink.DEFAULT_BASE` (`research/suprema_cocos/capturar_maos_suprema.py:54,157`).

**(b) `logs/exploit_db.json` = a DB de reads persistida HOJE** — 4,14 MB, **2658 jogadores**, **chaveada por UID numérico** ("8709072"). Campos por registro (`field_exploit.py:40-47`): `hands, stats{vpip,pfr,threebet,af,steal,fold3bet,cbet,foldcbet}, category, tags[], aggressive, passive, bluffcatch_delta, preflop[], postflop[], summary`. Corpus de origem ~389k mãos (`field_live.py:1-4`). Construído **OFFLINE** por `field_exploit._main` (`field_exploit.py:61-104`) a partir dos .txt via `field_stats.build_field` (`field_stats.py:334`).

**(c) `registros.sqlite` (raiz, 16 KB)** — **NÃO** é mãos/jogadores: tabela `reservations` (ledger de inscrição/bankroll VisualPilot), 1 linha. **Fora do escopo FIX-3.**

**(d) `player_tags.json` — NÃO EXISTE em disco** (`DEFAULT_PATH=logs/player_tags.json`, `player_tags.py:23`). **Zero tags gravadas até hoje.**

**(e) Outros reads persistidos:** `logs/shadow/villain_stats_shadow.jsonl` (162 linhas, coverage/delta do shadow pós-flop, `villain_stats_shadow.py:28,138-153`); hero em `logs/maos/maos.jsonl` + `logs/henrique_stats.json`. `logs/maos_h2n` VAZIO. `%LOCALAPPDATA%\NvtTracker` é do **app Electron** (flags/webview), **não** a base do cérebro Python (`app_paths.data_dir` grava relativo à base do app, `app_paths.py:42-50`).

### Schema legado × schema de reads atual — e o que falta
Legado (HH texto) → `field_stats._P`: 8 stats **+ limp_reraise** (`field_stats.py:25-33,74-89`). Atual (exploit_db) carrega os 8 stats + category/tags. **Faltam no schema atual para o FIX-3:**
- (i) **Proveniência de plataforma por registro** — exploit_db mistura por nome/uid **sem marcar a sala de origem**.
- (ii) **`limp_reraise`/`opp`/`made`** são calculados (`field_stats.py:82-88`) mas **não gravados** por `field_exploit.villain_stats` (`field_exploit.py:21-28` só exporta os 8 stats) → o **tell de bote fica fora** da DB persistida (sem ele, `detect_bot` não roda sobre a DB).
- (iii) **UID da Suprema não casa** com a chave da DB (§2).

**Plano de conversão (não é "format mismatch", é enriquecimento):** a leitura dos .txt já funciona; o conserto é **na escrita** — `field_exploit.villain_stats` (`:21-28`) passa a gravar `limp_reraise*` e `platform`, e a chave vira **composta `(sala, uid)`**. Sem reparse do corpus além do rebuild já existente.

---

## 2. Import / merge
**Importador hoje = CLI de REBUILD, não ingestão incremental.** `field_exploit._main` (`field_exploit.py:61-104`): varre .txt/pastas (arg `paths`, **não upload**), soma por jogador num `master`, **reescreve `exploit_db.json` inteiro**. `field_stats._main` (`:341-368`) só relatório.

**Idempotência: NÃO há.** Sem dedupe de mãos — rodar 2× sobre os MESMOS .txt **soma em dobro** dentro da run; entre runs reescreve do zero. **Sem marca de "mão já ingerida".**

**Merge key hoje:** jogador chaveado pelo **nome na linha `Seat N:`** (`field_stats._SEAT_RE`, `field_stats.py:18,154-156`). No PPPoker a captura grava `player=str(uid)` (`research/ppp_il2cpp/capturar_maos.py:161`) → a chave vira o **UID PPPoker**. **Não há merge por plataforma:** cada nome/uid é um bucket cego.

**Fusão de reads VIVOS por jogador (duas pontes):**
- `field_live.hud_from_seats` (`field_live.py:32-59`): `{seat→uid} × exploit_db` por `str(pid)`. Suprema: `suprema_state.seat_to_id` (`suprema_state.py:419-430`) — **mas** o docstring `:422-423` avisa que o uid-Suprema vive em **espaço de id diferente** do da DB (feita do PPPoker) → por isso só a **cobertura** é logada; **não casa hoje**.
- `field_live.hud_from_table` (`field_live.py:85-119`): casa por **NICK** (substring normalizada) do nameplate × live_seats — alternativa sem uid confiável.
- `hand_db.canonical_id` (`hand_db.py:18-22`): dedupe por casefold+alfanumérico, mas é só do **ledger de oponentes do herói**, separado do exploit_db.

**Plano (spec):** (a) chave canônica **`(plataforma, uid)`**, com **fallback por nick** via `hud_from_table` quando o uid não casa (Suprema); (b) importador **idempotente** = dedupe por `hand_id` + merge **incremental (append)**, com marca de mãos ingeridas; (c) **ponto de entrada de upload** no cockpit (ou caminho de arquivo) chamando o rebuild/merge.

---

## 3. Reads universais (por plataforma)
- **SUPREMA** (net hook JSON/WS sobre TLS): **vivo funciona para DECISÃO** (`suprema_state.SupremaTable.feed_json:185`; `seat_to_id:419`) e alimenta o **shadow** de villain_stats (`suprema_state.py:648-657`). **Mas a CAPTURA de mãos para a DB é ESQUELETO:** `inject_emit.js` é no-op até o recon ligar os hooks (`capturar_maos_suprema.py:5-8,122-129`) → **não grava nada**. **Falta:** (i) `inject_emit.js` emitir eventos reais; (ii) mapear uid-Suprema ao espaço de id da DB (ou chavear por nick). O sink (`HandAccumulator`/`HandTextSink`) já está pronto.
- **PPPOKER** (il2cpp/Frida): **captura FUNCIONA** (`capturar_maos.py`, `RoomRouter:60`; 253 arq./33 MB) → .txt → exploit_db. É a **única** que abastece a base hoje. Observar vilões além do herói já tem flag `--observe-villains` → `pppoker_hands_observed.jsonl` (`pppoker_agente.py:475-477,521`).
- **XPOKER**: **confirmado só DECODER OFFLINE.** `xpoker_ws.py` é apenas de-framer WebSocket (`:1-11`); **não há agente/captura ao vivo**. Os 74 .txt vieram de import do H2N. **Falta:** hook SSL_read vivo + `xpoker_proto.decode` + sink na MESMA base (espelhar `capturar_maos_suprema.py`). **A spec NÃO promete captura XPoker ao vivo** — hoje é impossível pela via existente.

---

## 4. Tags → decisão
### Tags que existem
- **MANUAIS** (autoridade Eduardo), `player_tags.TagStore` (uid→`{tag,note,source='manual',updated}`, `player_tags.py:36-88`). Canônicas + aliases (`tag_plan.py:17-22`): **bote/bot/robo**, **station/calling_station/paga_tudo**, **bom/reg/forte**, **nvt/time/parceiro** + custom (`tag_plan.canonical:57`; `plan_for_tag:65` → custom = `needs_definition`).
- **AUTOMÁTICAS**, `hud_exploit.classify_villain` (`hud_exploit.py:27-88`): category `fish|nit|lag|reg|unknown` + tags `cbet_heavy|cbet_light|folds_to_cbet|station|3bet_happy|3bet_nit|folds_to_3bet|defends_3bet|steal_wide`. Gravadas em `exploit_db rec['category']/['tags']` (`field_exploit.py:42-43`).
- **SUGESTÃO de bote**: `bot_exploit.detect_bot` (`bot_exploit.py:30-56`) pela linha limp-reraise (só sugere, `:33-34`).

### Onde a tag mora / quem escreve
- **Manual:** `tag_live.TagLive.tag_seat/tag_uid/cycle_seat` (`tag_live.py:116-145`) → `store.set` → `player_tags.json`. Ciclo **bote→station→bom→nvt→(remove)** (`tag_live.py:25,128`).
- **Automática:** `classify_villain` no **build offline** do exploit_db. `detect_bot` só sugere.

### Como a tag altera a decisão — ESTADO ATUAL (crítico)
**Quase tudo é SOMBRA / não-cabeado:**
- `tag_live.annotate_hud` (`:29-52`) + `attach_shadow` (`:55-78`) penduram `advice['tag_plan_shadow']` **sem trocar `recommended`**. Só rodam em `table_advisor.advise_table` quando `tag_store` é passado (`table_advisor.py:418-420,474-475`). **NENHUM caller vivo passa `tag_store`** (`operar_mesa.py:963` passa só `field_players/field_db`). ⇒ **pipeline de tag manual MORTO no gume vivo**; a Suprema nem passa por `advise_table`.
- `bot_exploit.exploit_vs_bot/_postflop` (`bot_exploit.py:71-96,117-148`) **trocam `recommended`** (fold/jam/bet), mas **não são chamados em nenhum caminho vivo** (só testes). `tag_plan.PLANS` nomeia `apply='bot_exploit.exploit_vs_bot'` (`:28-29`) **sem dispatcher** que invoque.
- **Única modulação por read REALMENTE cabeada ao vivo = o perfil AUTOMÁTICO** via `state['hud']`→`postflop_advisor(villain_stats=…)`: `table_advisor.py:92-112` (só `confidence=='high'` e `_age` falsy) e, na Suprema, `suprema_state.py:630-657` (ARMED injeta; SHADOW/OFF = None **idêntico ao legado**).

### TRAVAS (já existentes, a spec PRESERVA)
- **Modulação BOUNDED, dentro de ranges validados — não inventa estratégia:** `hud_exploit.BLUFFCATCH_DELTA_CAP=±0.07` (`:20,86`) e `shove_calloff_delta=±0.06` (`:108`) **ajustam a equity exigida, não a estratégia**. `field_live.MIN_HANDS=30` (`:19,48`) p/ não exploitar ruído.
- **Auditoria:** `villain_stats_shadow._emit_delta/_emit_coverage` → `logs/shadow/villain_stats_shadow.jsonl` (`:161-189`) + caveats `EXPLOIT_HUD_*`, `EXPLOIT_SAMPLE_UNKNOWN`, `BLUFFCATCH_DELTA_±x.xx` (`hud_exploit.py:111-119`). **Não há** linha "modulada por tag MANUAL" (porque a tag manual não decide ainda) → **lacuna G9**.

### Anticolisão NVT — comportamento EXATO (`nvt_policy.apply`, `nvt_policy.py:18-37`)
- NVT foi **agressor inicial** e o hero reage → `recommended='fold'`; se de GRAÇA (`to_call<=0`) → `'check'` (**nunca folda de graça**). Caveat `NVT_AVOID_FOLD/CHECK`.
- **Hero** foi agressor inicial e o NVT continuou → **não muda a ação**; **remove todas as chaves de exploit** (`exploit/exploit_bot/exploit_preflop/exploit_postflop`, `:15,26-28`) → joga **base GTO honesta**. Caveat `NVT_PLAY_HONEST`.
- **Nunca cede pote/dumpa (sem colusão).** `duo_avoid.attach_avoid_shadow` (`duo_avoid.py:45-68`) **reusa** `nvt_policy` mas em **SOMBRA** (pendura `advice['duo_avoid_shadow']` sem mudar `recommended`). Detecção de parceiro: `duo_partner` (`publish_identity:68` atômico / `partner_hero_uids:107` / `detect_partners_at_table:127` casando por **room** real + uid normalizado / `stale_prune:175` janela 120 s). **Cabeado ao vivo (SHADOW)** na Suprema via `suprema_agente._make_advice_hook`. **`nvt_policy.apply` "duro" (fold/honest de verdade) só roda em teste; vivo = só sombra.**

---

## 5. Critérios de aceite propostos
**Já garantidos por teste (manter):**
- Amostra mínima: `field_stats` tag `'?'` se `hands<25` (`test_field_stats.py:86-88`); `field_live` omite vilão `<30` mãos (`MIN_HANDS=30`, `test_field_live.py:32-33,61-62`); `hud_exploit` sempre flaga `EXPLOIT_SAMPLE_UNKNOWN` + deltas bounded (`test_hud_exploit.py:41-47`).
- `bot_exploit` confiança (`test_bot_exploit.py:19-54`): `made≥3` ou (taxa + `opp≥6`) → high; `made==2`→medium (clube→high); só clube→low; `confidence 'low'` **não** desvia (`:88-90`); `validated=False` sempre.
- Invariante shadow (`test_villain_stats_shadow.py:118`): **decisão viva idêntica a sem-stats** em shadow/off; loga delta só quando difere (`:132`); armed passa o stat (`:176`); default=shadow (`:188`).
- `tag_plan`: tag manual **vence** sugestão (`test_tag_plan.py:31`); custom→needs_definition (`:25`). `tag_live`: shadow **não** muda `recommended` (`test_tag_live.py:47`); no-op sem store (`:40`).
- `nvt_policy`: fold vs aposta / check de graça (`test_nvt_policy.py:9-16`); hero agressor→honesto+strip exploit (`:27`); não muta input (`:41`). `duo`: room-match confirma / mismatch rejeita; stale 120 s; escrita atômica; **SHADOW nunca muda `recommended`**.

**Novos (para a implementação futura):**
- **AC-FIX3-1 (amostra p/ tag valer):** nenhuma tag — manual ou automática — modula ação com `hands < MIN_HANDS` por jogador; a modulação permanece **bounded** (caps ±0.07/±0.06) e **dentro de ranges validados** (nunca cria linha nova).
- **AC-FIX3-2 (tag manual > automática):** a tag manual do Eduardo **sobrepõe** a classificação automática (já em `tag_plan`), e isso é **logado**.
- **AC-FIX3-3 (auditoria obrigatória):** toda decisão modulada por tag (manual OU automática) emite **uma linha de auditoria** com a causa (`MODULATED_BY_TAG:<tag>`), como o shadow já faz para o perfil — **G9**.
- **AC-FIX3-4 (NVT):** anticolisão mantém o comportamento exato de `nvt_policy.apply` (fold/honest) e **jamais** dumpa pote; ao sair da sombra, preserva os caveats.
- **AC-FIX3-5 (import idempotente):** reingerir os mesmos .txt **não** duplica (dedupe por `hand_id`); merge incremental não zera o histórico.
- **AC-FIX3-6 (proveniência):** cada registro de read carrega `platform`; o HUD vivo só funde reads de jogador quando a chave `(plataforma,uid)` — ou o fallback por nick — casa, nunca entre espaços de id incompatíveis.
- **AC-FIX3-7 (XPoker honesto):** sem captura XPoker ao vivo até existir hook+decode+sink; o sistema **não** finge reads XPoker vivos.

---

## GAP FIX-3 (o que falta, com âncora)
- **G1. Unificar base por plataforma+uid:** `field_exploit.villain_stats/build_exploit_db` (`field_exploit.py:21-48`) grava chave `(sala,uid)`; ajusta `field_live.hud_from_seats` (`field_live.py:41`). Resolve o mismatch `suprema_state.py:422-423`.
- **G2. Ligar captura da Suprema:** `inject_emit.js` hoje no-op (`capturar_maos_suprema.py:5-8,122-129`). Sink já pronto.
- **G3. Mapear uid-Suprema ↔ chave da DB** (ou chavear por nick via `hud_from_table`): `suprema_state.seat_to_id:419-430` + `field_live.hud_from_table:85-119`; decidir a chave canônica e persistir o mapa.
- **G4. Cabear a tag MANUAL na decisão:** passar `tag_store=TagStore.load()` ao `advise_table` (`operar_mesa.py:963`) e, na Suprema (não passa por advise_table), ponte análoga à de villain_stats em `suprema_state.py:630-690`; dispatcher que, de `tag_plan.PLANS['bote'].apply` (`tag_plan.py:28-33`), invoque `bot_exploit.exploit_vs_bot/_postflop` (hoje só em teste).
- **G5. Persistir o tell de bote na DB:** gravar `limp_reraise*` em `field_exploit.villain_stats` (`field_exploit.py:26`) — sem isso `detect_bot` não roda sobre a DB.
- **G6. Importador idempotente + upload:** `field_exploit._main` (`:61-104`) → dedupe por `hand_id` + merge incremental + ponto de upload.
- **G7. Armar o enforce de tag/NVT:** `nvt_policy.apply` "duro" e `exploit_vs_bot` só vivem em sombra/teste. Arme = hook da Suprema (`suprema_agente._make_advice_hook`) + gate `tag_plan_shadow` (`tag_live.py:55-78`), **após homologação** (tudo hoje `validated=False`).
- **G8. XPoker ao vivo:** runner SSL_read + `xpoker_proto.decode` + sink (espelhar `capturar_maos_suprema.py`).
- **G9. Log de auditoria "modulado por tag":** existe p/ o perfil automático (`villain_stats_shadow.jsonl`); falta p/ a tag manual quando G4/G7 trocarem ação.

*Relaciona: [[nvt-exploit-anti-bot-pppoker]] · [[nvt-anticonflito-duo-sem-colusao]] · [[nvt-exploit-preflop-hud]] · [[nvt-auditoria-posflop-cabeamento]] · [[nvt-painel-multiplataforma-henrique]]. Arquivos: `field_exploit.py` · `field_stats.py` · `field_live.py` · `exploit_db.json` · `player_tags.py` · `tag_plan.py` · `tag_live.py` · `hud_exploit.py` · `bot_exploit.py` · `nvt_policy.py` · `duo_partner.py` · `duo_avoid.py` · `villain_stats_shadow.py` · `suprema_state.py` · `operar_mesa.py` · `table_advisor.py`.*
