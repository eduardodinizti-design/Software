# F17 — REPLAYER DE MÃOS · Inventário do replayável (Passo 1)

**Data:** 2026-12-16 · **Branch:** `frente/f17-replayer-maos` · **Dono:** Camille (frente F17) · **Base:** baseline integrado `5d0c123`
**Superfície:** TRACKER (cockpit), **DISPLAY-ONLY**. **Escopo deste passo:** SÓ inventário + medição read-only. **Zero código de produto, zero UI, zero fiação. NADA toca decisão/clique.** O Passo 2 (o visualizador) só começa após homologação da Camille.

> **Fontes medidas (read-only, nada alterado):**
> - Corpus cru de REDE: `docs/laudo_suprema_1512/evidence_fase5_2026-12-15/suprema_raw.jsonl` (769 linhas, 1 mesa `roomID=14625_51737450_15`, 16 mãos completas) — formato idêntico ao vivo `logs/suprema_raw/*.jsonl`.
> - Rota do cérebro: `.../evidence_fase5_2026-12-15/decisoes_internal.jsonl` (23 decisões, `table=14625_51736688_1`) e `decisoes_repo.jsonl` (5.257 decisões) — formato idêntico ao vivo `logs/shadow/decisoes.jsonl`.
> - Pipeline de reconstrução exercitado tal-e-qual o F14: `suprema_hand_builder.SupremaHandBuilder` → `hand_accumulator.HandAccumulator` → `hand_history_emit.emit_hand`. Sonda read-only em scratchpad; nenhum arquivo do repo escrito.

---

## 0. Resumo honesto

O replay é viável HOJE e com riqueza alta: a reconstrução do F14 já devolve, **por mão**, as ações de **todos os jogadores rua a rua**, o **board completo**, **stacks iniciais e pote derivável**, **posições/assentos**, e **cartas de vilão no showdown**. A lacuna central é a **junção com a rota do cérebro**: o `decisoes.jsonl` **não guarda o `game_counter`** (o id da mão da reconstrução), então a ligação é por **chave composta aproximada** (`roomID` + janela de tempo + `hero_cards`), não por id exato — e a rota hoje é **predominantemente pré-flop** (o schema admite pós-flop, o corpus vivo não o mostra). Duas degradações honestas já visíveis no corpus: **cartas do próprio hero presentes em só 4/16 mãos** e **hero não identificado em 2/16** (pós-bust/sem prompt). Nada disso se inventa: o replay sinaliza "parcial".

---

## 1. Tabela de cobertura — dimensão × COBERTO/LACUNA × fonte × exemplo real

Reconstrução de `suprema_raw.jsonl` (16 mãos, mãos `#444`–`#459`). Fonte entre a reconstrução (campos do `hand` dict em `hand_accumulator._finalize`, `hand_accumulator.py:365-380`) e o cru da Suprema.

| Dimensão | Status | Fonte (arquivo:campo) | Exemplo real (mão #445/#446) |
|---|---|---|---|
| **Ações de TODOS os jogadores, rua a rua** | **COBERTO** (inferido por delta, conserva dinheiro) | `suprema_hand_builder.py:208-251` (delta de `chips_round` por assento, rua a rua) → `hand['streets']` (`hand_accumulator.py:186`) | #445 preflop: `1704253: folds · 300860: calls 3000 · 763890: calls 3000 · 1754193: all-in 45300 · 1786556: all-in 73900 · 1732127: all-in 46200 · 300860: folds · 763890: folds`. 11/16 mãos têm ação além do pré-flop. |
| **Board completo (flop/turn/river)** | **COBERTO** (15/16) | `suprema_hand_builder.py:210-221` (`gameinfo.shared_cards` → `decode_board`) → `hand['board']` (`hand_accumulator.py:260-269`) | #446 `board={'flop':['Th','Jh','7c'],'turn':['Qs'],'river':['6s']}`. A 1 mão sem board terminou no pré-flop. |
| **Stacks iniciais por assento** | **COBERTO** | `suprema_hand_builder.py:112` (`coins+chips` no 1º avistamento) → `hand['seats']` (`hand_accumulator.py:271-276`) | #445 `Seat 0:1786556 (75900) · Seat 8:1754193 (45800)` … 9 assentos. |
| **Pote por ação (acompanhando)** | **DERIVÁVEL** (não armazenado por ação; derivável da soma posts+ações) | `hand['posts']` + `hand['streets']` com `amount`/`to` por ação; total em `hand['total_pot']` e `collected` (`hand_accumulator.py:188-199`) | #446 `total_pot=91900`, `collected=[{'300860':91900}]`, `uncalled=(3392,'300860')`. O pote **corrente** sai acumulando os `amount`; o **final** é verdade-terreno do `gameover.allpots`. |
| **Posições/assentos (botão)** | **COBERTO** | `suprema_hand_builder.py:95` (`dealer_seat`) → `hand['button_seat']` | #445 `button=8`; SB/BB derivados por role (`82/93`, `suprema_hand_builder.py:122-126`). |
| **Cartas do HERO** | **PARCIAL** (só 4/16 no corpus) | `suprema_hand_builder.py:141-155` (assento do hero pelo uid do `prompt`, só cartas do PRÓPRIO hero) → `hand['hero_cards']` | #445 `hero=1786556 hero_cards=['Th','Kc']`. Em 12/16 mãos a reconstrução não capturou as 2 cartas do hero (hero foldou cedo / snapshot sem cartas / hero bustou) → **replay marca "cartas do hero: n/d"**. |
| **Cartas de VILÃO (só showdown)** | **COBERTO quando revelado** (10/16) | `suprema_hand_builder.py:277-286` (`gameover.game_result.seats[].cards` → `decode_cards`) → `hand['shown']` | #445 `shown=[{'1732127':['As','Kh']},{'1754193':['9c','Ah']}]`. Sem showdown/oculto → entrada ausente, **nunca chutada** (`hand_accumulator.py:137`). |
| **Hero identificado na mão** | **PARCIAL** (14/16) | `suprema_hand_builder.py:136-163` (uid do hero persistido; pós-bust sem prompt → `hero_seat=None`) | #444 `hero=None` (prompt do hero ainda não aprendido) → a mão renderiza como **observada** (sem "ponto de vista do hero"). |
| **Vencedor + pote + uncalled** | **COBERTO** | `suprema_hand_builder.py:260-287` (`allpots` somados; maior `coins` final) | #445 `1754193 collected 154200`. Side pots somados (corrige imbalance multiway, nota em `suprema_hand_builder.py:262-266`). |
| **Datetime da mão** | **COBERTO** (resolução de 1s, UTC) | `suprema_hand_builder.py:173` (`gamestart.ts` ms → UTC) → `hand['datetime']`/`end_datetime` | #445 `2026/12/16 01:03:43 UTC`. Observação p/ junção: o dict só expõe string de **1 segundo**; o `ts` em ms existe no cru (refinamento do Passo 2). |
| **Rota do cérebro (decisão por rua)** | **PARCIAL** (pré-flop no corpus; schema admite pós-flop) | `logs/shadow/decisoes.jsonl` via `shadow_mode.make_record` (`shadow_mode.py:127-147`); agrupado por `cockpit_panels.group_hands` (`cockpit_panels.py:212-263`) | 23/23 decisões do corpus interno são **pré-flop** (`vs_open, open_raise, 3bet_shove, call_off_*…`). `_street_of` (`cockpit_panels.py:139-154`) sabe derivar flop/turn/river de `node_id`/`authority=POSTFLOP_FRACTION`, mas **não há decisão pós-flop no corpus** — pós-flop foi SHADOW. |

**Degradação honesta (resumo numérico do corpus):** 16 mãos → board 15 · multi-street 11 · hero identificado 14 · **cartas do hero 4** · cartas de vilão (showdown) 10.

---

## 2. Como a mão casa com a rota do cérebro (chave de junção `decisoes ↔ mão`)

**Não há id compartilhado.** A reconstrução chaveia a mão por `game_counter` (`hand['hand_id']` = `"445"`, `suprema_hand_builder.py:174`). O `decisoes.jsonl` **não grava `game_counter` nem `hand_id`** (confirmado: 0 ocorrências em ambos os corpora). Os campos do registro de decisão são: `ts, frame, table, hero_cards, position, stack_bb, to_call_bb, spot, node_id, validated, gto_status, gto_recommended, bot_action, authority, result_state, verdict` (+ `click_result`/`anticollision` opcionais) — `shadow_mode.py:134-146`.

**Chave de junção HONESTA (composta, aproximada):**

1. **`decisao.table == mão.roomID`** — âncora forte. No vivo da Suprema, `decisoes.table` É o `roomID` (ex. `14625_51736688_1`), mesmo formato do `roomID` da reconstrução. *(Legado: em corpus antigo PPPoker `table` é um table-tag curto tipo `"29x3"` — para esses a âncora é mais fraca.)*
2. **`decisao.ts` dentro da janela `[mão.gamestart, mão.gameover]`** — ambos carimbam UTC. (O dict de mão hoje só expõe datetime de 1s; o `ts` ms do cru é refinamento do Passo 2 para janela precisa.)
3. **`decisao.hero_cards == mão.hero_cards`** — desempata quando a janela é frouxa. Mesma representação `['Th','Kc']` nos dois lados (confirmado).

**Colisão declarada:** mesmas cartas do hero na mesma mesa dentro da janela → junção ambígua. Rara, mas possível → o replay deve marcar a rota como **"associação provável"**, não afirmar. E quando `mão.hero_cards` está n/d (12/16) ou `hero=None` (2/16), a chave (3) não existe → rota **não casável** → replay mostra a mão **sem a faixa do cérebro**, sinalizado.

**Nota do corpus de evidência:** o `suprema_raw.jsonl` (roomID `...51737450_15`) e o `decisoes_internal.jsonl` (roomID `...51736688_1`) são de **mesas/sessões diferentes** — a junção não é demonstrável *neste par específico* de arquivos (mesas distintas), mas a chave acima é a de projeto e casa pelos três campos quando as fontes são da mesma sessão.

**Id de marcação:** o cockpit já deriva um id próprio por mão da rota — `_hand_id = sha1(table|1ª_ts|hero_cards)[:12]` (`cockpit_panels.py:207-209`). O replayer do Passo 2 deve reusar ESSE id como chave das marcações (⭐/nota), para herdar o portão já existente sem inventar id novo.

---

## 3. O que o replay mostraria HOJE × o que ficaria sinalizado como PARCIAL

**Renderizável HOJE (da reconstrução, sem fonte nova):**
- **Mesa com posições e assentos** — 9 lugares, botão, SB/BB (`button_seat` + roles). ✔
- **Board surgindo rua a rua** — flop/turn/river do `hand['board']`. ✔ (15/16)
- **Ações em sequência, por rua, de TODOS os jogadores** — `hand['streets']` com valor por ação. ✔ (passo-a-passo ◀▶ e por rua são navegação sobre essa lista)
- **Pote acompanhando** — derivável acumulando posts+ações; total/uncalled como verdade-terreno do gameover. ✔ (derivável)
- **Stacks por assento no início** — `hand['seats']`. ✔
- **Cartas de vilão no showdown** — `hand['shown']`. ✔ (10/16, quando revelado)
- **Rota do cérebro ao lado** — quando casável e logada: `spot, node_id, gto_recommended, bot_action, authority, verdict` por decisão (`group_hands.route`). ✔ parcial (pré-flop)

**Sinalizado como PARCIAL (degradação honesta, nunca inventado):**
- **Cartas do hero**: só 4/16 → "ponto de vista do hero indisponível nesta mão".
- **Hero não identificado** (2/16): mão renderiza como **observada** (sem destaque do hero).
- **Rota pós-flop**: ausente no corpus vivo → faixa do cérebro mostra só o pré-flop; ruas pós-flop ficam "sem decisão registrada".
- **Stack/pote exato POR ação intermediária**: derivado, não armazenado por frame → exibir como derivado, com o total/uncalled do gameover como âncora.
- **Janela de tempo**: resolução de 1s no dict → associação de rota marcada "provável" quando a mesa teve mãos muito próximas.
- **Ação como DELTA inferido**: as ações vêm de delta de `chips_round` (money-conserving), não de um log literal de cliques do vilão — fiel ao saldo, mas é **reconstrução**, não transcrição. Exibir como tal.

---

## 4. Proposta (papel) de render do Passo 2 na seção "Mãos & Rotas" do Tracker

**Onde encaixa:** a seção já existe — `cockpit_panels.build_hands` (`cockpit_panels.py:283-294`) monta "MÃOS com ROTAS" a partir de `decisoes.jsonl` (rota por rua) + marcas do cockpit. HOJE ela mostra **só a rota do cérebro**. O Passo 2 **acrescenta o replay da mão física ao lado da rota**, sem tocar o caminho vivo.

**Fiação proposta (toda DISPLAY-ONLY, leitura):**
1. **Novo leitor read-only** (análogo a `read_decisoes`): lê `logs/suprema_raw/*.jsonl` e roda `SupremaHandBuilder`/`HandAccumulator` **em memória** para obter o `hand` dict por mão (NÃO escreve `.txt`, NÃO toca o watcher/banco; `on_hand` coleta e descarta o texto). Mesma invariância do F14: a reconstrução é pura.
2. **Junção** pela chave da §2 (`roomID` + janela + `hero_cards`) para pendurar a `route` (do `group_hands`) na mão reconstruída. Sem casar → mão sem faixa de cérebro (sinalizado); rota sem mão → entra como hoje (rota pura).
3. **Payload de render** por mão (acréscimo ao dict de `build_hands`): `seats[]`, `button_seat`, `board{flop,turn,river}`, `streets{rua:[ações]}`, `hero/hero_cards` (ou flag n/d), `shown[]`, `pot_derivado[]` (acumulado por ação) + `total_pot`, `route[]` (cérebro), e flags de parcialidade (`hero_cards_nd`, `hero_unknown`, `route_preflop_only`, `route_assoc_provavel`).
4. **Visualizador** (clicar numa mão em "Mãos & Rotas"): mesa com posições/cartas; board rua a rua; ações em sequência (passo-a-passo ◀▶ e por rua); pote acompanhando (derivado); rota do cérebro na coluna lateral alinhada à rua. Tudo leitura; nenhum botão de ação/clique de jogo.

**⭐/tags a partir do replay (consome o portão existente, não inventa escrita):**
- A marcação de mão JÁ existe e é LOCAL do cockpit: `set_hand_mark(hand_id, fav=, note=)` grava **só** em `logs/cockpit_marks.json` (`cockpit_panels.py:81-95`), **nunca** em `exploit_db.json`/`player_tags.json` (PORTÃO ABSOLUTO declarado em `cockpit_panels.py:16-20`).
- O replay reusa esse portão com o **mesmo `hand_id`** (sha1 `table|1ª_ts|hero_cards`, `cockpit_panels.py:207-209`): ⭐ e nota disparadas do replay chamam `set_hand_mark` como o painel já faz. **Nenhum caminho novo de escrita; nenhuma tag do agente tocada.**

---

## 5. Exigências de invariância da construção futura (padrão F9/F12/F14)

- **Sombra primeiro:** o leitor de replay roda em paralelo, sem alterar `decisoes.jsonl`, `suprema_raw/*.jsonl`, `exploit_db.json`, `player_tags.json` nem o H2N. Reconstrução puramente em memória (texto emitido é descartado).
- **Diff enumerado:** o Passo 2 só adiciona (a) um leitor read-only novo e (b) campos novos no dict de `build_hands`; a rota pré-existente e as marcas ficam byte-equivalentes quando não há mão casada.
- **Degradação honesta como invariante:** toda dimensão parcial (§3) carrega flag explícita; proibido preencher carta/ação/pote por chute (espelha `hand_accumulator.py:137` e `suprema_hand_builder.py` — assento oculto é omitido).
- **Cerca de superfície (Regra 9):** dono único = cockpit (`painel_cockpit`); nada de `suprema_agente`/executor/clique/advisors; GUI só o Eduardo abre.

---

## 6. Pendente para o Passo 2 (depende da homologação da Camille)

1. Leitor read-only de replay (reconstrução em memória) + junção pela chave composta — **construir em sombra, diff enumerado**.
2. Visualizador na seção "Mãos & Rotas" (mesa/board/ações/pote/rota) — **DISPLAY-ONLY**.
3. ⭐/tags do replay reusando `set_hand_mark` (portão local existente).
4. **Refinamento candidato:** expor o `ts` em ms da mão (hoje datetime de 1s) para janela de junção precisa — reduz "associação provável".
5. **Lacuna declarada (sem rodada nova):** rota pós-flop no `decisoes.jsonl` depende de o agente logar decisão pós-flop (hoje SHADOW/ausente no corpus). Enquanto não houver, a faixa do cérebro é pré-flop e as ruas pós-flop ficam "sem decisão registrada".

---

*Passo 1 — inventário read-only. Nenhum arquivo de produto alterado; nenhuma fiação; decisão/clique intocados.*

---

# F17 — REPLAYER DE MÃOS · Passo 2 (leitor + visualizador) — 2026-12-16

**Autorizado pelo Eduardo** (junção aproximada ACEITA com marcação "associação provável"; hand-id compartilhado + ts em ms = candidato futuro, NÃO aberto; rota pós-flop = lacuna declarada no payload). DISPLAY-ONLY; nada toca decisão/clique; sem GUI.

## Construído (tudo cockpit-owned, read-only exceto o portão de marca existente)
- **`replay_reader.py`** (novo) — leitor READ-ONLY. `build_replay(hand_id)`: reagrupa `logs/shadow/decisoes.jsonl` (via `cockpit_panels.group_hands`), reconstrói a mão EM MEMÓRIA pelo pipeline do F14 (`SupremaHandBuilder`→`HandAccumulator`, `on_hand` coleta e **descarta** o texto; `sink=None` → nada escrito), junta pela chave composta do Passo 1 (`table==roomID` + `ts` na janela `[gamestart,gameover]` ±2s + `hero_cards`) e devolve o payload de render com **flags de parcialidade**. Único `open()` do módulo é leitura. `measure_join()` reproduz a homologação.
- **`painel_cockpit.py`** — rota nova `GET /api/replay?hand_id=…` → `replay_reader.build_replay` (read-only).
- **`painel_cockpit.html`** — na seção "Mãos & Rotas": link **🎬 replay** por mão abre um overlay com **mesa (assentos/posições/stacks)**, **board surgindo rua a rua**, **ações em sequência** (passo-a-passo ◀ ▶ e por rua, com assento ativo destacado), **pote derivado acompanhando**, **showdown**, e a **rota do cérebro ao lado**. As **parcialidades ficam VISÍVEIS** (badges "cartas do hero n/d", "associação provável", "rota pós-flop ausente", etc.). ⭐/nota no replay chamam o portão existente.
- **`test_replay_reader.py`** (novo) — 7 testes âncorados no corpus de evidência commitado (junção 1:1, runout com board visível, lógica da flag pós-flop, table-tag legado não casável, mão desconhecida, **invariância read-only: o leitor não cria/altera arquivo**).

## Payload — flags de parcialidade (degradação honesta, nunca inventado)
`matched` ∈ {`1a1`, `provavel`, `sem_mao`} · `candidatos` (nº de mãos físicas na janela) · `flags`: `hero_cards_nd`, `hero_desconhecido`, `rota_posflop_ausente` (mão TEVE jogo pós-flop mas a rota não cobre), `associacao_provavel` (colisão → mão escolhida pela janela mais próxima, SINALIZADA), `sem_mao_fisica`, `table_nao_casavel` (table-tag legado PPPoker), `mao_desconhecida`.

## HOMOLOGAÇÃO — junção em dados REAIS da MESMA SESSÃO (não só no corpus de evidência)
`replay_reader.measure_join` sobre `C:/.../_repo_software/logs/shadow/decisoes.jsonl` (5.294 decisões) × `logs/suprema_raw/*.jsonl` (134.551 linhas, 1.688 mãos reconstruídas em 56 salas pareadas). Só as decisões com `table` roomID-style (casável com o raw):

| Resultado | Qtd | % do total roomID-style (2.021) |
|---|---|---|
| **casou 1:1** | 1.665 | 82.4% |
| **associação provável** (colisão) | 153 | 7.6% |
| sem casar | 90 | 4.5% |
| sala sem raw (fora do recorte de dias) | 113 | 5.6% |

**Taxa de colisão entre as CASADAS (1:1 + provável) = 8.42%.** Exemplos 1:1 reais: `room=14625_51768162_5 → suprema_hand_id=24` (3bet_shove, board rua a rua, showdown revelado) e `#23` (open_raise/fold). Colisão real verificada (`matched=provavel`, candidatos=2, flag acesa).

> Decisões legado com `table` curto PPPoker (`19x0`, `27x1`…) NÃO casam com o raw Suprema → ficam `table_nao_casavel`/`sem_mao`, por desenho (declarado, não é erro).

## Invariância / cercas
- **Nenhuma escrita nova:** o leitor só LÊ; reconstrução em memória (texto descartado, `sink=None`). A única escrita do cockpit é a MARCA local pelo portão EXISTENTE `cockpit_panels.set_hand_mark` → `logs/cockpit_marks.json` (nunca `exploit_db.json`/`player_tags.json`).
- **Intocados:** `suprema_agente`/executor/clique/advisors e o `decisoes.jsonl` (só leitura).
- **Prova:** `git diff` toca só `painel_cockpit.{py,html}` + 2 arquivos novos (`replay_reader.py`, `test_replay_reader.py`). Suíte da superfície verde (69 testes: cockpit + reader + reconstrução + emissor). SPA passa `node --check`.

---

# F17 — REPLAYER DE MÃOS · Passo 3 (padrão visual NVT Replay) — 2026-12-16

**Autorizado pelo Eduardo** (alvo visual = NVT Replay, `nvt-replay.vercel.app`). DISPLAY-ONLY, cercas idênticas ao Passo 2.

## 3.1 — INVENTÁRIO DO ALVO (achado local)
- **Onde vive o código:** LOCAL, em `C:/Meus Projetos/Aplicativos/telas para NVT tracker/replayer/orientacao.txt` (76 KB): **especificação + CÓDIGO-FONTE COMPLETO** do NVT Replay (1 HTML/CSS/JS **puro, sem framework, sem build**). Logo em `nvt-logo-table.png` (mesma pasta). Referência viva: `nvt-replay.vercel.app`.
- **Formato de mão consumido:** hand-history **texto PokerStars** (PPPoker/Suprema/X-Poker), só NLHE, via `NVTReplay.parseHand`/`parseFile` — **exatamente o que o `HandAccumulator.emit_hand` já produz** (mesma linhagem do tracker). (Também aceita link PPPoker via fetch externo e Hand2Note — irrelevantes aqui.)
- **Embutível/alimentável programaticamente:** SIM — engine vanilla exposto em `window.NVTReplay` (`parseHand`/`buildFrames`); `buildFrames(hand)` vira a lista de frames (estado completo da mesa por instante) que o renderizador desenha. Totalmente portável.

## GUARDA DE PRIVACIDADE — NÃO atingida
Como o **código-fonte é local**, a via preferida (portar, zero egresso) é possível. **Nenhuma mão do Eduardo sai para a vercel** nem para qualquer serviço externo. Não houve envio de dado.

## VIA ESCOLHIDA: PORTAR o renderizador para o cockpit (local)
Por quê: fonte local disponível → zero egresso; e o `emit_hand` do F17 já fala o formato que o parser NVT consome → ponte natural e battle-tested. Descartado embutir a vercel (egresso de mãos privadas).

## 3.2 — INTEGRAÇÃO construída (tudo local, display-only)
- **`replay_table.html`** (novo) — renderizador NVT Replay **portado VERBATIM** (mesa oval/feltro, assentos com herói embaixo, cartas grandes do herói e do bordo, pote, fichas da rua, botão do dealer, bolha de ação, **playback rua a rua** com `⏮ ◀ ▶ ⏭`, **velocidade 0.5×–4×**, abas de rua, scrubber, atalhos ←/→/espaço, **som Web Audio sintetizado**, toggles "Converter em BB"/"Revelar cartas antes"). Visual = tokens oklch do NVT Range Lab. **3 adaptações de cerca:** (1) **zero egresso** — removidos o carregador .txt, o importador de link PPPoker e TODO `fetch` externo; removido o `<link>` do Google Fonts (usa fontes do sistema); a única rede é `GET /api/replay` de **mesma origem**; (2) alimentado pelo **payload da F17** (`hand_text` = Hand2Note reconstruído em memória → `parseHand` → `buildFrames`); (3) **rota do cérebro** no painel lateral + **parcialidades sinalizadas** (badges) + ⭐/nota pelo portão.
- **`painel_cockpit.py`** — rota nova `GET /replay_table.html` (serve a página local, sem injetar dados).
- **`replay_reader.py`** — payload passa a carregar `hand_text` (saída `emit_hand` da mão casada), reconstruído em memória; **não é persistido** (nenhum `.txt`, watcher/banco intocados).
- **`painel_cockpit.html`** — o 🎬 de "Mãos & Rotas" agora abre o replay **no padrão NVT** num `<iframe src="/replay_table.html?hand_id=…">` (substitui o overlay simples do Passo 2). O iframe isola o CSS do NVT sem conflitar com o tema do cockpit.

## PROVA (end-to-end, dados reais)
- Engine portado roda em node sobre o `hand_text` de mão real (#445): **1 mão, 0 erros; 9 jogadores; botão 8; blinds 1500/3000; board 4c 6d 9h 6h Ad; herói com [Th Kc]; 31 frames; pote final 154200** (bate com o `total_pot` da reconstrução); posições SB/BB/UTG…/BTN corretas.
- HTTP: `GET /replay_table.html` → 200 (contém o engine NVT; **sem `fonts.googleapis`** — egresso zero); `GET /api/replay?hand_id=…` → 200 (tolerante: sem logs → `matched=sem_mao`); sem `hand_id` → 400.
- `node --check` nas duas SPAs (cockpit + replay_table) OK. Suíte da superfície verde (69 testes).

## Cercas / invariância
Nenhuma escrita nova: `hand_text` reconstruído em memória e descartado; única escrita = portão `set_hand_mark` → `logs/cockpit_marks.json`. `suprema_agente`/executor/clique/advisors e o `decisoes.jsonl` intocados (só leitura). `git diff` toca `replay_reader.py`, `painel_cockpit.{py,html}` + `replay_table.html` (novo). Zero egresso de dados do Eduardo.
