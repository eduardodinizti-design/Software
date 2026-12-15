# LAUDO COMPLETO — HENRIQUE na SUPREMA (estado atual)
**Data:** 2026-12-15 · **Autor:** Claude (Opus 4.8), a pedido do Eduardo · **Foco:** agora é EXCLUSIVO na Suprema.
**Repo:** `_repo_software` · **Branch:** `fix/p0-1-arvore-referencia-nao-executavel` @ `80a58f2` · **Build instalado:** `dist\Henrique\Henrique.exe` 2026-12-11 22:44.
**Método:** levantamento ESTÁTICO de código (4 frentes em paralelo) + 2 suítes de teste rodadas + leitura do launcher. A Suprema NÃO esteve em mesa hoje (ver §9), então isto é **estado-de-código + testes offline**, não medição ao vivo. Marcas: **[OK]** funciona/plugado · **[SHADOW]** existe mas não arma a decisão · **[FRÁGIL]** funciona com risco medido · **[QUEBRADO]** defeito vivo · **[MANUAL]** depende do Eduardo · **[INCERTO]** não determinável estaticamente.

---

## 0. Como a Suprema é operada (launcher `iniciar_suprema.py`)
Wizard gráfico "clicou-rodou" (atalho "NVT Suprema" na área de trabalho; zero console). Com a Suprema aberta numa mesa, sobe em **1 único hook Frida**:
1. **AGENTE** (`suprema_agente.py`): dados + .txt Hand2Note (sala `SupremaPoker`) + snapshot por sala p/ HUD + **decisão**; **clica só se ARMADO** (checkbox "Armar" → flag `suprema_armed.flag`, lido no início). **DRY por padrão.**
2. **WATCHER** (`nvt-watch`): ingere os .txt → banco (só com membro autorizado + DSN).
3. **HUD OVERLAY**: `nvttracker.viz.hud_overlay --layout suprema --live-only` — caixas nos 9 assentos (o launcher passa `--hud-dir`, ligando o emissor).
Parada limpa: CTRL_BREAK no agente → unload+detach (não derruba a Suprema). **Armar/desarmar só efetiva ao reabrir** (hook único já no ar).

---

## 1. Arquitetura (a cadeia da decisão)
`suprema_net` (hook SSL READ-ONLY) → `suprema_state` (monta `table_state`) → **cérebro** `PreflopAdvisor` via `assistir_suprema.load_advisor/decide_and_plan` → `suprema_act.plan_action` (plano) → `suprema_click` (clique). Multi-mesa roteado por `SupremaRouter`/`RoomOrder`. **Duas percepções coexistem:** REDE (fonte primária, rica) e VISÃO/YOLO+OCR (paralela — serve de capstone e, sobretudo, de **guarda de clique** no tiling).

---

## 2. PERCEPÇÃO (o que o Henrique LÊ)
- **[OK] via REDE** (`suprema_net`→`suprema_state`): cartas do hero (decode `rank=code%16/suit=code//16`, provado 31/31 showdowns), stacks (`coins`), aposta por rua (`chips_round`), pote, ações legais + presets de raise, blinds/posição ancorada no role real (SB=82/BB=93), e contexto MTT/PKO (bounty, nível, avgStack, players_left, rebuy/addon). Turn-gate real por `countdown.seat` (prompt sozinho não prova a vez).
- **[FRÁGIL] Mute do hook (3-4 min):** o hook de rede às vezes fica MUDO quando o cliente passa a ler por `SSL_read_ex`/outro caminho. **Causa-raiz declarada EM INVESTIGAÇÃO** no próprio código; auto-re-attach foi revertido (não restaura). Hoje só avisa (watchdog). **É o furo nº1 da percepção** — sem leitura, nada funciona.
- **[FRÁGIL] Multi-mesa (`suprema_tile_binder`):** casa roomID→mesa-na-tela por **OCR Tesseract do ID cinza impresso no feltro** — texto de baixo contraste, lento (~8,8s sob contenção), intermitente. É a **causa documentada do sit-out/"ora clica ora morre"** no tiling. Mitigado (cache + keep-last-good + OCR em background não-bloqueante), não eliminado.
- **[FRÁGIL] via VISÃO:** `suprema_action_vision` classifica a barra de ação por cor/forma, mas **`ACTION_BAR` só está validada em fixture SINTÉTICO** (todas as capturas reais pegaram o feltro, sem a barra); depende de calibração HSV + resolução; é **fail-open** (só bloqueia quando VÊ UI errada — pode deixar passar clique ruim se a medição falhar). Slots de carta do layout são **ESTIMADOS** (afeta só o caminho visão).
- **[INCERTO/incompleto] via YOLO** (`vision_yolo/suprema_vision`): lê cartas/ações/stacks(OCR), mas **NÃO lê bets/pote/to_call** (`# TODO F3b` aberto) — caminho cego para preço, incompleto vs. a rede.
- **Postura:** toda incerteza vira ABSTENÇÃO explícita (`BB_DESCONHECIDO`, `HERO_CARDS_UNKNOWN`, `POSICOES_INCONSISTENTES`, `BOARD_PARCIAL`, coluna/mesa não casada).

## 3. DECISÃO (o que o cérebro decide)
- **Cérebro** = `preflop_advisor.PreflopAdvisor`, montado com a **range do Eduardo sobre o GTO** (`nvt-ranges-eduardo.json` > `-validados` > `-deep`).
- **[OK] Pré-flop completo:** fold/call/raise/all-in **+ size** (`sizing.size_bb`/`multiplier`) **+ mix** (frequências). Camadas bounded: ICM/stage auto, caça de bounty PKO auto, `sitout_steal`, `sb_complete`, `trap_premium`, e o gate **`commit_authority`** (rebaixa call sem autoridade → fold; anti call-off).
- **[SHADOW] Pós-flop:** EXISTE (`postflop_advisor.advise_postflop` + `postflop_sizing` quando board≥3), **mas `validated=False`** (heurístico, não homologado). Ou seja: o Henrique JOGA o pós-flop, mas numa lógica não-ratificada.
- **Mix** é resolvido no cérebro; o executor clica **ação única** (não há execução probabilística no clique).

## 4. EXECUÇÃO (o que clica)
- **[OK] Clica:** fold/call/check/all-in. Gating de segurança **robusto**: `BotControl` default **PAUSED**, `--armed` + hotkeys (Ctrl+Alt+R arma / P pausa / D desliga); turn-gate + `_SpotGate` (1 decisão por spot estável); anti-thrash (1 ação por sala/mão/rua); **re-validação anti-stale** (relê hand_id/to_call e aborta se a mão mudou ou entrou raise/shove entre decidir e clicar); guarda anti-Lobby; clique STALE (>6s) descartado; árbitro de cursor global (`click_lock`).
- **[FRÁGIL] RAISE = o elo fraco da execução:** o raise vivo depende de **frações fixas + derivação de coluna** (`suprema_click` Aumentar→preset 2X/3X/4X→Confirmar). **Abstém** quando a visão não acha a barra (`preclick_allows` → `state=='NONE'` → `ABSTAIN_NO_ACTION_UI`) ou quando a coluna não é localizada no tiling.
- **[QUEBRADO/GAP] Rota de RAISE por VISÃO não fiada:** `raise_open_click`/`panel_size_click`/`panel_confirm_click` (acham "Aumentar", clicam o preset real, Confirmam) estão **implementadas e com teste** (`test_suprema_raise_vision`) mas **NÃO têm call-site no `suprema_agente`** — código pronto, não integrado. É o conserto de maior alavanca p/ o raise.
- **Correção de registro:** o lock `NO_RAISE_PANEL`/`mNone` (da memória) é do **PPPoker** (`raise_panel.py`/`operar_mesa.py`), **NÃO** do path vivo da Suprema. Na Suprema a abstenção de raise é por visão/coluna, como acima.
- **Sizes:** preset + slider (2X/3X/4X pré; ½/⅔/1 POT pós); **sem digitação fina**; se o size não foi lido, emite raise com `chips=None` e confia no default do painel (`BET_SIZE_NAO_LIDO`).

## 5. HUD + TAGS + GRAVAÇÃO
**HUD — são TRÊS coisas distintas (não confundir):**
- **(1) [OK] BADGE de estado** (`status_overlay.py`): faixa no topo, arrastável — mostra ARMADO/PAUSADO/DESABILITADO + última ação/leitura por mesa. **Plugado e ON por default** (`--no-overlay` desliga). NÃO mostra stats de vilão nem posição.
- **(2) HUD por assento da Suprema** (`suprema_live_emit`): **só EMISSOR de JSON** (`<sala>.json` = ID + bb por assento). O **desenho** é o overlay externo `nvttracker.viz.hud_overlay` (**fora deste repo**, em `C:\Users\tacao\NvtVoz\nvttracker`). Via **launcher sobe** (ele passa `--hud-dir`); rodando o agente "cru" sem `--hud-dir`, **fica OFF**. Importante: a caixa mostra **só ID + bb** — posição e bounty foram REMOVIDOS de propósito (piscavam). Então **NÃO é uma HUD rica de stats de vilão.** *(Isto refina minha mensagem anterior "HUD plugada": o overlay por assento sobe pelo launcher, mas é ID/bb, não stats.)*
- **(3) HUD VIP de 8 stats** (`table_reading/hud_reader` por template-matching de dígitos) → categoriza vilão (`hud_exploit`, deltas bounded) → **é da trilha de VISÃO/PPPoker**, consumida pelos advisors; **NÃO é usada pela Suprema**. A Suprema usa `villain_stats_shadow` da DB, em **[SHADOW]** (só com `NVT_VILLAIN_STATS=armed`).

**[SHADOW] TAGS:** `player_tags` (store manual uid→tag em JSON, texto livre) + `tag_plan` (tag→plano, **hardcoded**) + `tag_live`. **SEM cores por tag.** Só entram em **sombra** (`attach_shadow`, `validated=False`) e **só no pipeline de VISÃO** (`table_advisor`) — **NÃO na decisão da Suprema**. Confere com a iniciativa pendente "HUD+tags".

**[OK] GRAVAÇÃO/resultado/evidência (todos plugados e ativos no agente):**
- `suprema_hand_builder`: reconstrói hand history dos snapshots de rede (infere ações por delta de `chips_round`), dirige o HandAccumulator → .txt sala `SupremaPoker` → watcher → banco (H2N). Trata side pots; persiste hero_uid.
- `suprema_results`: 1 linha jsonl por torneio no bust (schema v1). **Furo [QUEBRADO]:** o estágio de **OCR do pop-up de CLASSIFICAÇÃO está bloqueado** (sem print calibrado) → `prize=None` (nunca chuta), rank cai na aproximação por players_left. A lógica texto→campos é pura e testada.
- `suprema_evidence`: screenshots dos pontos EXATOS de clique e das caixas quando uma ação não-fold abstém (prova visual). Ativo.

## 6. OPERAÇÃO DE TORNEIO
- **[OK] Automático (default ON, gated por ARMADO + árbitro):** anti-sit-out (`suprema_sitout`: clica "Estou de volta" por OCR de texto, não cor); bust (`suprema_bust`: clica SAIR + grava resultado + print de prêmio via `suprema_galeria`); rebuy (`suprema_rebuy`: auto **só em PKO**, nunca Double/Sair); add-on (`suprema_addon` via `reentry_watcher`); guarda de lobby (abstém clique se mesa não está cheia); roteamento multi-mesa (`suprema_multi`).
- **[MANUAL]:** **INSCRIÇÃO/REGISTRO** em torneio — `suprema_registro` é **só visão pura, sem clique e sem call-site em runtime** → registro automático **NÃO existe** no agente Suprema; rebuy não-PKO; e o add-on está tratado como manual na operação (apesar do default de código ser auto — por causa do FP abaixo).
- **[QUEBRADO] Add-on FP "15/16":** confirmado no código — `_RATIO_RE = \d[.\d]*\s*/\s*\d[.\d]*` entra na assinatura do drawer por **OR**, casando "15/16" (contagem de late-reg/mesas). **Nenhum fix narrowing** (exigir o ratio adjacente a "Entradas"); única mitigação = exigir também o blob vermelho do botão. É o motivo de manter o add-on manual.
- **[INCERTO/não-validado ao vivo] Mapa sala→coluna** (`suprema_multi`): o próprio código avisa que a ordem L→R real e o re-tiling "PRECISAM de validação DRY de 30s ao vivo".
- **Pós-bust NÃO re-inscreve** (só fecha a mesa); voltar à grade é manual / `grade_runner`.

## 7. TESTES
34 `test_suprema_*.py` + 7 de HUD/tags/stats no root, cobrindo rede/estado/clique/visão/bust/results/hand_builder/turn-gate/raise/multi. Suítes pedidas rodadas agora: **`test_suprema_action_vision` + `test_suprema_tile_binder` → 57 passed, 0 falhas** (pytest+cv2+numpy presentes). Saúde boa.

## 8. ESTADO GIT / RC-2
- **Commitado (OK):** quase todos os `suprema_*.py` + `vision_yolo/suprema_*` batem com HEAD.
- **[RC-2] Modificado e NÃO-commitado (pode se perder, não auditado):** `suprema_action_vision.py` **(+247)**, `suprema_agente.py` **(+109)**, `suprema_state.py` **(+89)**, `suprema_tile_binder.py` **(+52)** — os 4 módulos-núcleo da percepção+agente. **Os agentes leram esse código do working tree.** Decisão de auditar/commitar/reverter esses 4 fica para a Camille/Eduardo antes de qualquer build novo.

## 9. EVIDÊNCIA VIVA DE HOJE (15/12)
A Suprema ficou em **lobby/idle**: `suprema_agente_2026-12-15.log` → `game_events=0` em 384 amostras, janela calibrada, **0 ações, 0 erros, 0 mãos**, parada limpa. **Nada da §§2–6 foi exercitado ao vivo hoje** — tudo acima é código+testes, não medição de mesa.

---

## 10. NECESSIDADES DE TRABALHO — o que atacar (priorizado)
**Pré-condição p/ P0:** uma sessão **com MESA ativa na Suprema** (DRY) — todos os P0 são "não validáveis estaticamente / precisa de mesa".

**P0 — sem isto o Henrique não joga a Suprema de verdade:**
1. **RAISE ao vivo.** Fiar a rota de raise por VISÃO (já pronta e testada: `raise_open_click`/`panel_size_click`/`panel_confirm_click`) no `suprema_agente`, OU validar as frações/coluna ao vivo. Hoje o raise abstém quando a visão não acha barra/coluna. **Maior alavanca.**
2. **Mute do hook de rede (3-4 min).** Investigar a causa-raiz (migração `SSL_read`→`SSL_read_ex`/outro caminho). Sem leitura estável, todo o resto é intermitente.
3. **OCR do ID no multi-mesa** (`suprema_tile_binder`) + validação DRY 30s do mapa sala→coluna (`suprema_multi`). É a causa do sit-out/"morre" no tiling.

**P1 — conserto de código, parte sem precisar de mesa:**
4. **Add-on FP "15/16"** — aplicar o narrowing (ratio só adjacente a "Entradas") p/ religar o add-on automático. *(Pode ser feito HOJE, offline + fixtures.)*
5. **ACTION_BAR por visão** — validar em pixel real (hoje só fixture sintético); a guarda de pré-clique depende disso.
6. **Pós-flop** — decidir homologação (hoje `validated=False`, shadow).

**P2 — recursos/qualidade:**
7. **Registro/inscrição automática** — não existe (manual); decidir se pluga no agente ou fica no `grade_runner`/VisualPilot.
8. **OCR do pop-up de classificação** (`suprema_results`) — calibrar com print real p/ `prize` parar de vir None.
9. **HUD rica de stats na Suprema** — hoje só badge + caixas ID/bb; os 8 stats de vilão são da trilha de visão. Decidir se traz pra Suprema (iniciativa HUD).
10. **Tags coloridas plugadas na decisão** — hoje sem cor, hardcoded, shadow.
11. **Bounty PKO** — calibrar `BOUNTY_CHIP_SCALE` (hoje None → `SEM_CALIBRACAO`); e **commitar/auditar os 4 módulos RC-2** (§8).

---

## 11. PONTO DE PARTIDA (1 frase)
A Suprema **lê e decide bem o pré-flop (rede + range do Eduardo) e clica fold/call/check/all-in com segurança**, mas **o RAISE ao vivo é frágil (rota por visão pronta porém não fiada)**, a **leitura sofre mute e o multi-mesa depende de OCR fraco**, e **pós-flop/tags/stats-de-vilão são shadow** — então o 1º passo é uma **sessão DRY com mesa ativa** para medir raise/mute/tiling, com o **fix do add-on "15/16"** aproveitável já hoje offline.

**Caminho deste laudo:** `docs/laudo_suprema_1512/LAUDO_SUPREMA_COMPLETO_2026-12-15.md`.
