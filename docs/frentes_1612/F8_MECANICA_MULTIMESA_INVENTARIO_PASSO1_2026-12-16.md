# F8 — Mecânica (Módulo 6) · Passo 1: inventário da percepção multi-mesa + escada de provas

**Despacho:** Camille — F8 (frente paralela, worktree própria `frente/f8-mecanica-multimesa`). **Passo 1 = inventário + escada de provas, read-only/DRY.** NÃO arma multi-mesa, NÃO escreve código de decisão. Cerca: não toca o caminho vivo de 1 mesa.

**Escopo/dono (Regra 9):** dono = **inventário da mecânica multi-mesa + spec da escada de provas**. Só LÊ. Nenhum arme neste passo (Regra 4 — arme é gesto do Eduardo). Nada de clique, autoridade ou decisão.

**Papel do Claude nesta sessão:** ler código + logs/laudos já commitados e escrever ESTE documento. Nenhum processo tocado, nenhuma GUI aberta, nenhum cliente aberto (Regras 1, 3, 4). O churn do guardião (33 relançamentos) é da frente **F4** (já relatado em `docs/medicao_1612/F4_GUARDIAO_RELANCAMENTOS_2026-12-16.md`); aqui só é referenciado quando a mecânica depende dele.

> **Honestidade de método:** quase tudo abaixo é lido de código e de laudos de sessões PASSADAS. **O multi-mesa ao vivo da Suprema NÃO foi observado nesta sessão** e a última sessão armada (16/12) rodou **1 mesa** (`docs/medicao_1612/LAUDO_MEDICAO_ARMADA_2026-12-16.md`). O próprio código avisa, em dois pontos, que a ordem L→R e o re-tiling **"PRECISAM de validação DRY ao vivo"**. Logo a escada de provas (§3) é a forma de cravar o que só a mesa viva conta — conduzida pelo Eduardo.

---

## 1. Estado real da percepção multi-mesa

### 1.1 A cadeia (quem mapeia a mesa)

```
suprema_net (hook SSL, READ-ONLY)
  → suprema_multi.SupremaRouter   (1 SupremaTable por roomID; hero_uid propagado p/ todas)
  → suprema_multi.RoomOrder       (roomID → COLUNA + contagem de mesas VIVAS)
  → suprema_tile_binder.TileBinder (roomID → COLUNA por VISÃO/OCR do ID no feltro)
  → suprema_click.table_rect_for_room (rect REAL por visão, senão _tile_rect de colunas iguais)
  → suprema_agente._room_index / _n_rooms (resolve a coluna da mesa p/ o clique, OU ABSTÉM)
```

**Fato-raiz do protocolo (`suprema_multi.RoomOrder`, docstring l.60-80):** a Suprema **não carimba posição-de-tela em nenhum evento** — a varredura recursiva do dump 2026-11-21 só achou `mtttablecount`/`remainTables` (metadados do TORNEIO, não o índice do tile). Então **a posição na tela é DEDUZIDA, nunca lida**. É a fragilidade estrutural de todo o multi-mesa: não há fonte de verdade de "onde a mesa está".

Duas deduções coexistem:
- **Ordem append-only (`RoomOrder`)**: a coluna de uma sala = a ordem da 1ª aparição; sala nova entra na última coluna; índice de sala viva nunca muda. Liveness por **staleness relativa** (poda a mesa que atrasa vs. a mais recente — break global não poda ninguém). **Tiles por torneio (`live_tiles`/`tournament_of`)**: `roomID = <clube>_<TORNEIO>_<mesa>`; table-moves (`..._2 → _4 → _5`) colapsam em **1 tile por torneio** (a mesa de evento mais recente). Isso conserta a inflação de `n_rooms` a cada rebalanceamento.
- **Visão / OCR do ID (`TileBinder`)**: âncora na realidade pixel, não no palpite de ordem — ver §1.2.

### 1.2 Onde o OCR de IDs entra

`suprema_tile_binder.py` é o coração do mapeamento por visão:
- Localiza cada mesa pelo **ID cinza impresso no feltro** (`"ID: 112814625_<sala>_<x>"` no rodapé). Varre faixas do rodapé (`ID_BAND_CENTERS = (0.865, 0.805, 0.930, 0.955)`), lê dígitos por Tesseract com **autocontraste por tile** (`_band_fragments`), agrupa fragmentos por x-proximidade (`cluster_fragments`/`boxes_from_fragments`), e casa `roomID → box` pela **maior subcadeia comum** (`match_rooms_to_boxes`, LCS, limiar `MATCH_MIN_LCS=7`, com completagem por eliminação `MATCH_ELIM_MIN_LCS=5`).
- O Lobby é excluído **por construção** (não tem ID longo de mesa no feltro; filtro `MIN_ID_DIGITS=10`).
- Publica os **rects REAIS** (frações do client) em `suprema_click.set_room_rects` → o clique usa a geometria real, não "N colunas iguais".
- `column_of(room)` devolve a coluna **só se dentro da grade (0..n-1)**; senão `None` → o agente **ABSTÉM** (`suprema_tile_binder.py:427`).

### 1.3 Camada de clique

`suprema_click.table_rect_for_room` (l.234): usa o **rect real por visão** (binder) quando há publicação fresca e consistente (`real_rect_frac`, TTL `REAL_RECT_TTL=45s`, checagem `n==n_rooms`); **senão** cai no `_tile_rect` de colunas iguais (l.167). O `_tile_rect` só é geometria validada para **1 mesa** (ancorada à direita, pula o Lobby) e **2 mesas iguais de retrato 9:16**; o layout real de N mesas largas com Lobby **não** é colunas iguais.

### 1.4 Rota por VISÃO quando o OCR falha (o que segura o multi-mesa hoje)

`suprema_action_vision.py` roteia pela barra de ação (sinal de cor forte), independente do OCR do ID:
- `felt_bands` acha o span de cada mesa pelo feltro verde (Lobby = GAP → pulado) → `detect_action_bands` + `pick_table_band` (banda da mesa da vez por `tile_index`).
- `window_detect_columns` + `pick_active_column`: fatia por coluna, acha a ÚNICA coluna com barra; **se >1 coluna pede ação ao mesmo tempo → `(None, None)` = ABSTÉM** (anti-conflation).
- `route_click_screen` (FOLD/CALL), `column_from_bar` (deriva coluna da posição x da barra).
- `preclick_allows`: guarda fail-open — só ABSTÉM quando VÊ UI errada/ausente (`state=='NONE'`, ou painel aberto p/ clique único).

**Limitação honesta herdada do laudo (`LAUDO_SUPREMA_COMPLETO_2026-12-15.md` l.26):** `ACTION_BAR` está validada **só em fixture SINTÉTICO** — todas as capturas reais pegaram o feltro sem a barra. A rota de visão é o fallback do multi-mesa, mas ela mesma não tem prova de pixel real na vez do herói.

---

## 2. O que quebra primeiro sob multi-mesa (com evidência)

Em ordem de probabilidade de ser o primeiro a cair:

1. **`col=mNone` — binder sem mapa → ABSTENÇÃO (o furo nº1).**
   Com **2+ tiles** e OCR do ID sem casar, `_room_index` retorna `None` (`suprema_agente.py:889-896`) e o stdout imprime `... >>> ... col=mNone/<N> ...` (formato `col=m%s/%s`, l.542). Com `ri=None` o worker só sobrevive por VISÃO (banda/barra); se a visão também não acha barra limpa → **ABSTÉM** (l.313-316). Abstenção repetida na vez do herói = time-out = **sit-out**. É a causa documentada do **"ora clica ora morre"** no tiling (`LAUDO_SUPREMA_COMPLETO` l.25: OCR do ID cinza ~8,8s sob contenção, intermitente).
   - **Correção de registro (importante):** o lock histórico `NO_RAISE_PANEL`/`mNone` da memória (`nvt-suprema-raise-abstem-coluna-mnone-1211`) é do **PPPoker** (`raise_panel.py`/`operar_mesa.py`), **NÃO** do caminho vivo da Suprema (`LAUDO_SUPREMA_COMPLETO` l.40). Na Suprema, `col=mNone` é **o log do agente** quando a coluna não foi resolvida — não um lock de painel. Não confundir as duas coisas na próxima sessão.

2. **Lobby ocupando uma coluna → clique no Lobby/chat.**
   O layout real (bug ao vivo 28/11) é `[Lobby | mesa LARGA | mesa LARGA | ...]`, não N retratos iguais. O modelo antigo de "N colunas a partir de x=0" punha a coluna 0 **sobre o Lobby** → o Fold caía no chat (`suprema_tile_binder.py` docstring l.1-6). Por isso o agente **proíbe o fallback por ordem de 1ª aparição** no tiling (`suprema_agente.py:889-895`): `order.index` não sabe onde está o Lobby → col0 pode ser o Lobby → prefere ABSTER. A defesa viva é a banda de feltro (`felt_bands`), que trata o Lobby como GAP.

3. **Ordem L→R e re-tiling NÃO validados ao vivo.**
   `RoomOrder` assume que (a) append == esquerda→direita e (b) quando uma mesa some a Suprema **re-tila fechando o buraco** (as demais deslizam). Ambas são **suposições** — o código diz em letra: *"A ordem L/R REAL precisa de uma validação DRY de 30s ao vivo"* e *"Se a validação ao vivo mostrar que o cliente deixa buraco, trocar `live_rooms()`"* (`suprema_multi.py:72-80`; eco em `LAUDO_SUPREMA_COMPLETO` l.60). Se a suposição estiver errada, a coluna escorrega → clique na mesa vizinha.

4. **Conflation das barras das 2 mesas.**
   Varrer a janela inteira soma as barras das 2 mesas e pode virar um "painel" falso (`suprema_action_vision.py` docstring de `detect_action_columns` l.380; comentário l.302-304). Mitigado fatiando por coluna/banda e **abstendo quando >1 coluna pede ação** (`pick_active_column`). É mitigação, não prova.

5. **Colisão de cursor entre contas/plataformas.**
   O clique é serializado por um **lock GLOBAL de cursor** (`click_arbiter.click_lock`, importado em `suprema_agente.py:56`; uso l.361-378): se o cursor está ocupado por outra plataforma/conta, o agente **PULA o clique** (não força). O cursor volta à posição (restore) para multi-mesa (l.405). Com 4 contas isso vira contenção real — ponto a medir no degrau 3.

6. **Aceleração do think-time infla com o nº de telas.**
   `screen_count.total()` soma as mesas vivas de todas as plataformas (arquivos em `logs/screens/`, frescor 25s) e alimenta o **motor de aceleração**: quanto mais telas, mais rápido o Henrique decide para não estourar o tempo (`screen_count.py` docstring; report em `suprema_agente.py:537`). Multi-mesa comprime o orçamento de tempo por decisão — a interação com o **piso de think pós-flop ≥3s** (I1) precisa ser medida sob 2+ mesas (na sessão de 1 mesa o piso passou 14/14).

7. **OCR lento sob contenção (~8,8s) × janela da vez.**
   Já não roda no caminho da decisão (foi movido p/ background não-bloqueante, `ensure(blocking=False)`, com cooldown por `_ts` e keep-last-good) — mas enquanto o binder não casa, **a cada mão o roteamento depende 100% da visão**. Em 2+ mesas, se a visão também falhar, a janela da vez passa → sit-out. Mitigado, não eliminado.

---

## 3. Escada de provas (SPEC — nenhum degrau executado neste passo)

**Lei que atravessa a escada:** **arme é gesto deliberado do Eduardo** (Regra 4) — nenhum degrau abaixo é executado por mim, nem por flag/atalho. Esta seção é só a **spec** da escada; a execução de cada degrau exige autorização do Eduardo e é conduzida por ele. Observação é read-only/DRY até o degrau que o Eduardo explicitamente armar.

Cada degrau tem **critério de prova objetivo** (passa/reprova), medível pelo `medir_sessao.py` / `decisoes.jsonl` / stdout + `logs/screens/`, sem tocar o código de decisão.

### Degrau 1 — 2 mesas DRY (sem clique)
**Objetivo:** provar que a MECÂNICA de percepção mapeia 2 mesas corretamente, antes de qualquer clique.
**Como:** cockpit DRY (nasce PAUSED/DRY, Regra 4), 2 torneios abertos lado a lado; só observar.
**Critérios de prova (todos):**
- (1a) `_n_rooms()` estabiliza em **2** por ≥30s contínuos (sem oscilar 2↔3 por table-move) — valida o colapso por torneio (`live_tiles`).
- (1b) `binder.column_of` devolve **colunas distintas {0,1}** para as 2 salas, OU, quando o OCR não casa, `col=mNone` aparece **com a banda de feltro resolvendo** (log de banda) — nunca clique (é DRY).
- (1c) **Ordem L→R confirmada contra os olhos do Eduardo**: a coluna 0 do log = a mesa da ESQUERDA na tela (fecha a validação DRY 30s que o código pede). Registrar o veredito.
- (1d) Com o Lobby aberto numa coluna, `felt_bands` retorna **exatamente 2 bandas** (Lobby virou GAP) — prova anti-Lobby.
- (1e) Zero traceback; mute do hook registrado se ocorrer (não bloqueia o degrau, mas é anotado).
**Reprova se:** `_n_rooms` oscila sob table-move; coluna 0 do log ≠ mesa da esquerda; `felt_bands` acha 1 ou 3 bandas com 2 mesas.

### Degrau 2 — 2 mesas em medição armada (clique real, 1 conta)
**Pré-requisito:** degrau 1 PASSOU + **nova autorização do Eduardo** para armar (Regra 4). Delimitação herdada do spot armado vigente (1º raise/all-in limpo) permanece.
**Critérios de prova (todos):**
- (2a) **Zero misclick de mesa:** todo clique logado cai na coluna da sala cuja vez era do herói (cruzar `col=m<i>` do stdout com a sala do `roomID` da decisão). Nenhum clique na coluna/sala errada, nenhum no Lobby.
- (2b) **Abstenção nomeada quando incerto:** nos spots em que binder+visão não resolvem, o log mostra ABSTENÇÃO explícita (`col=mNone` + "sem barra LIMPA p/ rotear → ABSTÉM") — **nunca** clique às cegas. Contar abstenções e confirmar que nenhuma virou clique.
- (2c) **Piso de think sob 2 mesas:** 100% dos cliques pós-flop com think ≥3,0s mesmo com a aceleração de `screen_count` ativa (replicar o I1 que passou em 1 mesa, agora com `total()≥2`).
- (2d) **Sem sit-out por janela perdida:** nenhuma vez do herói expirou por abstenção repetida numa mesa enquanto a outra jogava (cruzar com anti-sit-out).
- (2e) Re-validação anti-stale e árbitro de cursor sem regressão (0 abortos indevidos, 0 clique forçado com cursor ocupado).
**Reprova se:** qualquer clique em mesa errada/Lobby; qualquer clique em spot que deveria abster; violação do piso de think; sit-out atribuível a perda de janela no tiling.

### Degrau 3 — 4 contas no mesmo torneio (multi-conta real)
**Pré-requisito:** degrau 2 PASSOU + autorização explícita do Eduardo. Entra o **anti-colisão/anti-colusão** (duo_partner/duo_avoid, hoje SHADOW) e a contenção de cursor entre 4 clientes.
**Critérios de prova (todos):**
- (3a) **Serialização de cursor sem starvation:** com 4 contas disputando o `click_lock` global, nenhuma conta fica sem clicar na sua vez por contenção (medir tempo de espera pelo lock `_tlock` e "cursor ocupado → pulo" no stdout; pulos não podem coincidir com a vez do herói daquela conta).
- (3b) **Isolamento de percepção por conta:** `hero_uid` ancora o herói no assento certo em cada mesa/conta (`SupremaRouter` propaga o uid) — nenhuma decisão usa o estado da mesa de outra conta.
- (3c) **Anti-colisão ativo e logado:** nos spots em que 2+ contas do grupo estão na mesma mão, o anti-conflito dispara (evento nomeado) — provar que não há ação coordenada indevida.
- (3d) Degraus 1-2 **mantêm-se** a 4 contas (0 misclick de mesa, abstenção nomeada, piso de think, 0 sit-out por janela perdida).
- (3e) OCR do ID sob contenção de 4 clientes: medir latência real de `read_table_boxes` e confirmar que o caminho não-bloqueante segura a decisão (a decisão nunca espera o OCR).
**Reprova se:** starvation de cursor na vez do herói; estado cruzado entre contas; anti-colisão silencioso quando deveria disparar; qualquer regressão dos degraus anteriores.

---

## 4. Pendências e limites honestos

- **Só a mesa viva crava:** a ordem L→R, o re-tiling (fecha buraco vs. deixa buraco) e o pixel real da `ACTION_BAR` na vez do herói **não têm prova offline** — são os itens 1c/1d/2a da escada, e dependem de sessão DRY/armada que o **Eduardo** conduz.
- **Nenhum arme multi-mesa feito** (Regra 4). Nenhum cliente aberto, nenhuma GUI (Regra 3), nenhum processo tocado (Regra 1).
- **Não toquei o caminho vivo de 1 mesa** (cerca da frente): este documento é inventário + spec.
- O churn do guardião (33 relançamentos, vários `ações=0`) é **observação nomeada da F4** — interage com a escada (um relançamento no meio de uma mão multi-mesa seria grave), mas o veredito "nenhuma queda no meio de mão detectada" é da F4; aqui fica como item a vigiar nos degraus 2-3.
- **Rota de RAISE por visão não fiada** (`raise_open_click`/`panel_size_click`/`panel_confirm_click` prontas e testadas, sem call-site) — fora do escopo F8 (é execução/decisão), mas afeta a prova 2a quando a ação é raise no tiling. Registrado para a frente dona.
