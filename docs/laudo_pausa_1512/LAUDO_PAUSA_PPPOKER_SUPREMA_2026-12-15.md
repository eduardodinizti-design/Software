# LAUDO DE STATUS E PONTO DE PAUSA — PPPoker · Suprema · X-Poker
**Data:** 2026-12-15 · **Autor:** Claude (Opus 4.8), a pedido do Eduardo / Camille
**Decisão oficial (Eduardo):** PAUSAR PPPoker e X-Poker; FOCO EXCLUSIVO na Suprema. Este laudo é a base da pausa.
**Repo:** `C:\Meus Projetos\Aplicativos\_repo_software` · **Branch:** `fix/p0-1-arvore-referencia-nao-executavel` @ `80a58f2` · `origin/main` @ `1f47ddd` · `main` (local) @ `38a191b`
**Build instalado:** `dist\Henrique\Henrique.exe` — **2026-12-11 22:44:16**, 21.417.238 bytes.

> **Regra deste laudo:** cada afirmação é marcada como **[EVIDÊNCIA VIVA]** (medida hoje, no artefato que roda, com caminho do log) ou **[AFIRMAÇÃO DE CÓDIGO/MEMÓRIA]** (o que o código/registro diz, NÃO exercitado hoje). O que está incerto é marcado **[INCERTO]** com o que falta para saber. Nada suavizado.

---

## 0. Encerramento da sessão e onde estão os logs

**[EVIDÊNCIA VIVA]** Sessão encerrada em ordem antes deste laudo:
- Agente PPPoker armado + guardião: **parados** (sob autorização do Eduardo nesta sessão).
- Emitter de medição (Frida): **parado limpo** via `AttachConsole`+`GenerateConsoleCtrlEvent(CTRL_BREAK)` → `DETACHED reason='application-requested'` → `EXIT pid=5680 10:34:21`.
- Monitor `trava1_monitor`: **parado** (TaskStop).
- Nenhum processo meu (emitter/agente/monitor) vivo ao fechar; **nada meu anexado** ao PPPoker.
- Cliente **PPPoker (pid 17112) permanece aberto** — é do Eduardo; não toquei.

**Logs de hoje preservados** (copiados para `docs/laudo_pausa_1512/evidencia/`, portanto versionados no git):
- `pppoker_agente_2026-12-15.log` (1,5 MB) — agente do build.
- `emitir_seats_SOURCE_2026-12-15.log` (78 KB) — emitter de medição: contém a **prova do mis-seat** e o **crash**.
- `suprema_agente_2026-12-15.log` (26 KB).
- `trava1_monitor/` — `RELATORIO_SESSAO_VIVA.md`, `ledger.jsonl`, `status.json`, `monitor.log` (origem: `dist\Henrique\_internal\logs\trava1_monitor\`).
- `DIAG_uid_holecard_emitir_seats_1512.diff` — o diff do diag (instrumentação não-commitada; ver §5 RC-2).
- Logs originais de hoje ainda em disco: `dist\Henrique\_internal\logs\*_2026-12-15.log` e `logs\*_2026-12-15.log`. X-Poker: `dist\Henrique\_internal\logs\xpoker_agente_2026-12-15.log` (830 KB, não copiado — só DRY).

---

## 1. PPPoker

### 1.1 Percepção (o que lê)
- **[EVIDÊNCIA VIVA]** A leitura viva do PPPoker vem de **UM hook Frida IL2CPP**: `research/ppp_il2cpp/emitir_seats.js` (injetado na memória Unity do `PPPoker.exe`) → grava `logs/estado_mesa.json` → o agente `pppoker_agente.py` lê esse arquivo a cada tick (`DEFAULT_LIVE='logs/estado_mesa.json'`).
- **[EVIDÊNCIA VIVA]** Lê com estabilidade: assento↔{uid,nick,stack}, cartas (`_handCardsCode`), board, pote, `to_call`, dealer/sb, e **`actseat`** = `_nowTurnActionSeatId` (a vez da mesa — lido CERTO, confirmado por VEZ-DIAG em sessões anteriores).
- **[EVIDÊNCIA VIVA]** Cartas autoritativas do hero chegam por mensagem separada **`MultipleTableHoleCardRSP`** → `logs/live_holecards.json` (ex. de hoje: mesa 15551043 = `5d Ts`). Essa é a fonte confiável de qual é a mão do hero.
- **[EVIDÊNCIA VIVA] O que NÃO lê de forma confiável:** **o assento do hero (`heroseat`)** — ver defeito §4.1. E os **botões de ação** não vêm do hook: vêm de **OCR** (`operar_mesa.read_action_buttons` → `ppp_execute.resolve_click`) — ver §4.3 (SEM_BOTOES).
- **[AFIRMAÇÃO DE CÓDIGO]** `protobuf_state.py` é um caminho **paralelo/legado** e **NÃO** é a fonte do estado vivo. (No working tree está modificado e não-commitado — §5.)

### 1.2 Decisão (o que o cérebro decide ao vivo)
- **[EVIDÊNCIA VIVA]** O cérebro pré-flop/pós-flop está vivo e ligado, MAS **não chegou a decidir-para-agir** porque o *turn-gate* nunca liberou: com `NVT_PPP_TURNGATE=strict`, só passa `sig='YES'` quando `actseat==heroseat`. Medição de hoje (`pppoker_agente_2026-12-15.log`): **`sig=YES` = 0**, `sig=NO` = **3701**, `sig=UNKNOWN` = **74**. Zero liberações em ~3775 avaliações.
- **[EVIDÊNCIA VIVA]** `ABSTAIN HERO_CARDS_UNKNOWN` = **353** — abstenções por não saber a mão do hero no momento (acoplado ao mesmo problema de fiar hole cards/assento).
- **[AFIRMAÇÃO DE CÓDIGO]** Os sidecars de sombra (squeeze/icm-pko/3bet/blind-war/cbet/turn-river/multiway — TRAVA 2) existem SÓ em branches de sombra e **não entram** neste build (§5). Portanto não decidiram nada hoje.

### 1.3 Execução (o que clica)
- **[EVIDÊNCIA VIVA]** **Nada clicou no PPPoker hoje.** Como `sig` nunca foi YES, o turn-gate barrou toda ação antes da execução. Isso é consistente por design (não clicar fora da vez), mas o efeito líquido é: **o Henrique não joga o PPPoker**.
- **[EVIDÊNCIA VIVA — grave, sem suavizar]** O stack rodou **ARMADO** nesta sessão (`pppoker --sizing --armar` + `pppoker-agente --armar`), contradizendo a premissa de "só leitura". **Só não clicou porque `sig` nunca confirmou** — não por trava de segurança. Foi parado sob autorização do Eduardo.
- **[AFIRMAÇÃO DE CÓDIGO]** Mesmo com `sig=YES`, a camada de clique dependeria do OCR achar a linha de botões (§4.3) — hoje 74× `SEM_BOTOES`.

---

## 2. Suprema

### 2.1 Percepção
- **[EVIDÊNCIA VIVA]** Hoje a Suprema **ficou em lobby/idle**: `suprema_agente_2026-12-15.log` (432 linhas) mostra o hook de rede anexado e a janela **calibrada** (`hwnd=1310936 client=638x1133 @ (37,67) calibrado=True`), mas **`game_events=0`** em 384 amostras (`NET-DIAG`). **0 erros.** O Eduardo não sentou em mesa da Suprema → a percepção de mesa **não foi exercitada hoje**.
- **[AFIRMAÇÃO DE CÓDIGO/MEMÓRIA]** Quando há mesa, a Suprema lê por hook de rede (SSL_read) + visão; decodifica cartas (rank=code%16, suit=code//16). **[INCERTO]** A estabilidade real da leitura de mesa da Suprema **não tem medição de hoje**; o que existe é de sessões anteriores. Falta: uma sessão com mesa ativa para medir.

### 2.2 Decisão
- **[EVIDÊNCIA VIVA]** **0 decisões** hoje (sem mesa). Log final: `ações=0 | salas(vivas)=[] | todas=[] | mãos H2N: 0`.
- **[AFIRMAÇÃO DE CÓDIGO/MEMÓRIA]** O cérebro MTT (PKO/bounty/ICM/rank) existe e é compartilhado. Não exercitado hoje.

### 2.3 Execução (incl. passivo-only)
- **[EVIDÊNCIA VIVA]** **0 ações** hoje. `FALHA_EXECUCAO_UI=0`, `turn_fallback=0` — porque não houve mesa, não porque esteja provado funcionando. Parada limpa (`Ctrl+Alt+D`).
- **[AFIRMAÇÃO DE CÓDIGO/MEMÓRIA — defeito conhecido]** A Suprema tem histórico de **abster no RAISE** ("raise abstém sempre, 0 pós-flop; perde o RAISE via `NO_RAISE_PANEL`" — memória `nvt-suprema-raise-abstem-coluna-mnone-1211`). Isso caracteriza um comportamento **efetivamente passivo-only no raise** até prova em contrário. **[INCERTO]** não reconfirmado hoje (sem mesa). Falta: sessão com mesa + spot de raise para medir se ainda abstém.
- **[AFIRMAÇÃO DE CÓDIGO/MEMÓRIA] Add-on:** disparado por `suprema_addon --addon`; há **falso positivo conhecido** (dispara em ratio tipo "15/16") cujo **fix NÃO foi aplicado** → add-on hoje é **manual** (memória `nvt-addon-falso-positivo-ratio-0212`).

---

## 3. X-Poker (também pausado)
- **[EVIDÊNCIA VIVA]** Hoje **DRY, sem clique**: `xpoker_agente_2026-12-15.log` → `--armar IGNORADO: X-Poker não executa nesta etapa (DRY)`.
- **[AFIRMAÇÃO DE CÓDIGO/MEMÓRIA]** Protocolo de rede do X-Poker foi crackeado (JSON em PLAINTEXT no `WSARecv`); tooling é read-only; **falta** decodar cartas e o `xpoker_state`. Código em arquivos **não-commitados** (§5): `xpoker_state.py`, `operar_xpoker.py`, `capturar_xpoker_*`, `research/xpoker/xpoker_layout.json`.

---

## 4. Defeitos conhecidos (um a um, com causa raiz)

### 4.1 PPPoker — LEAK DO HEROSEAT (causa cravada HOJE) — **CRÍTICO, raiz da TRAVA-1**
- **Sintoma:** `sig` nunca vira YES → o Henrique não age no PPPoker (§1.2).
- **Causa raiz [EVIDÊNCIA VIVA]:** o `heroseat` emitido pelo hook vem da heurística frágil **"último jogador com ≥2 cartas visíveis"** (`emitir_seats.js`, bloco do `heroSrc='cards'`). No **showdown** (vários revelam cartas) isso seleciona um **vilão**. `actseat` é lido certo, mas `heroseat` errado → `actseat==heroseat` nunca fecha na vez real do hero.
- **Prova [EVIDÊNCIA VIVA]** (`emitir_seats_SOURCE_2026-12-15.log`): showdown 3-way, mesa 15551043 — hole autoritativa do hero `[261,1034]=5d Ts` está no **assento 0** (`seat_por_holecard=0`), mas o hook emitiu **assento 3** (`seat_por_cartas=3 heroseat_emitido=3`) → `DIVERGE_holecard_x_cartas=true`.
- **Correção (pronta, NÃO aplicada):** `research/ppp_il2cpp/FIX_heroseat_holecard_2026-12-15.patch` — resolve `heroseat` casando as **hole cards autoritativas da `MultipleTableHoleCardRSP`** ao assento; cartas-face-up viram fallback. Base = blob commitado `6127ff84` (HEAD = origin/main). **Aguarda homologação da Camille antes de rodar ao vivo.** O patch **não** contém deref inseguro (ver §4.4).

### 4.2 PPPoker — DIAG DO UID: rodou, resultado NEGATIVO
- **[EVIDÊNCIA VIVA]** O diag de UID rodou (read-only, bounded 1×/mesa). Resultado: **`heroUid=null`**, **nenhum campo self-uid** no `HoldemManager` (varredura de campos `/uid/` só achou `_clubOwnerUid`, `_nearPlayerUidList`, campos `squid*`), e **`_nearPlayerUidList` decodifica vazio**. **Conclusão: o caminho "heroseat por UID" é inviável** — não existe o identificador. Por isso a correção §4.1 usa hole cards, não UID.

### 4.3 PPPoker — SEM_BOTOES (camada OCR) — frente separada
- **[EVIDÊNCIA VIVA]** `SEM_BOTOES` = **74** hoje. Causa: os botões de ação vêm de **OCR** (`read_action_buttons`), não do hook; quando a `EXPERIMENTAL_BUTTON_ROW` não é reconhecida, retorna `SEM_BOTOES`.
- **Ordem (Camille):** SEM_BOTOES é **frente separada, DEPOIS** do heroseat. Não foi atacado nesta sessão. **[INCERTO]** causa raiz do OCR (resolução/escala/âncora) ainda não diagnosticada.

### 4.4 PPPoker — TRAVAMENTO/QUEDA DO APP HOJE (fatal error)
- **[EVIDÊNCIA VIVA]** O `PPPoker.exe` caiu (`DETACHED reason='process-terminated'` → `EXIT pid=24024 10:30:06`, em `emitir_seats_SOURCE_2026-12-15.log`).
- **Causa raiz (assumida) [EVIDÊNCIA VIVA]:** instrumentação de medição MINHA lia `_nearPlayerUidList` como lista **a cada tick** (deref de ponteiro não-validado no hot path do Frida). Ponteiro inválido entre mãos → access violation → fatal error. O hook é read-only, mas uma **leitura** de ponteiro ruim derruba o processo. **[INCERTO em 100%]** não há dump do PPPoker para cravar o endereço, mas a correlação temporal + o fato de o read ser a única novidade no hot path apontam para ela.
- **Mitigação feita [EVIDÊNCIA VIVA]:** removi o read; religuei o emitter endurecido no PPPoker reaberto e **não travou mais** (a prova §4.1 saiu com o app estável; parada limpa 10:34:21). **Lição registrada:** nunca fazer deref de ponteiro não-validado por tick no hook; parada SEMPRE por Ctrl+Break (kill no osso deixa hooks IL2CPP pendurados e crasha).

### 4.5 Suprema — ver §2.3: raise passivo-only (histórico, não reconfirmado hoje) e add-on falso-positivo (fix não aplicado → manual).

---

## 5. Onde o código mora (branches/commits + RC-2 + build)

### 5.1 Peças vivas (commitadas)
- **Hook de leitura PPPoker:** `research/ppp_il2cpp/emitir_seats.js`, blob **`6127ff84`**, **idêntico em HEAD (`80a58f2`) e `origin/main` (`1f47ddd`)**. (Correção de registro: menções anteriores a "fa126bae" estavam **erradas**; o valor real é `6127ff84`.)
- **Agente PPPoker:** `pppoker_agente.py` — **sem modificação local** (commitado, bate com HEAD).
- **TRAVA 2 (sidecars de sombra) — SÓ em branches, FORA deste build:** `shadow/squeeze-sidecar` @ `61bb416` · `shadow/icm-pko-sidecar` @ `f9d2eb3` · `shadow/3bet-sidecar` @ `a4a9d5e` · `shadow/blind-war-sidecar` @ `402d4c9` · `shadow/cbet-ip-sidecar` @ `47c167b` · `shadow/cbet-oop-sidecar` @ `a036816` · `shadow/turn-river-sidecar` @ `f571102` · `shadow/multiway-sidecar` @ `9ca95e6`.
- **TRAVA 3:** `s0/calibracao-trava3` @ `1a6ca9c` · forense MTT/PKO `s0/d1-forense-mtt-pko` @ `bdb834f`.
- **Build instalado** (`dist\Henrique\Henrique.exe`, 2026-12-11 22:44): empacota a versão de 11/12; **NÃO** contém os sidecars da TRAVA 2.

### 5.2 Exposição RC-2 (não-commitado — "não auditado, pode se perder"), item por item
**Feito NESTA sessão (meu):**
- `research/ppp_il2cpp/emitir_seats.js` — **MODIFICADO +31/−1** (instrumentação de diag UID/holecard). Preservado como `docs/laudo_pausa_1512/evidencia/DIAG_uid_holecard_emitir_seats_1512.diff`. **O working tree ainda carrega esse diag** (decisão pendente: reverter ou commitar na retomada — não decidi sozinho).
- `research/ppp_il2cpp/FIX_heroseat_holecard_2026-12-15.patch` — a correção §4.1 (este laudo **commita** o arquivo, fechando a perda; segue NÃO aplicado).

**Modificado e não-commitado, NÃO feito nesta sessão — [INCERTO] proveniência/intenção (não posso atestar):**
- `suprema_agente.py`, `suprema_action_vision.py`, `suprema_state.py`, `suprema_tile_binder.py` — relevantes para o foco Suprema; **precisam ser auditados/decididos antes de qualquer build novo**.
- `alarmes.py`, `human_timing.py`, `pppoker_replay.py`, `protobuf_state.py`.
- Testes modificados: `test_alarmes.py`, `test_human_timing.py`, `test_suprema_action_vision.py`, `test_suprema_tile_binder.py`.

**Não rastreado (untracked) — [INCERTO] proveniência:**
- X-Poker: `xpoker_state.py`, `operar_xpoker.py`, `capturar_xpoker_net.py/.js`, `capturar_xpoker_diag.py/.js`, `capturar_xpoker_wsarecv.js`, `research/xpoker/xpoker_layout.json`, `test_xpoker_state.py`, `test_capturar_xpoker_net.py`, `test_operar_xpoker.py`.
- Pós-flop: `test_postflop_deep_semibluff.py`, `test_postflop_fase2_size_read.py`, `test_suprema_raise_vision.py`.
- Docs/planos soltos: `AUDITORIA_HENRIQUE_POSFLOP_2026-12-04.md`, `BLUEPRINT_TECNICO_HENRIQUE_AI_1.0.md`, `ESPECIFICACAO_TECNICA_V1_*.md`, `PLANO_*_2026-12-05*.md/.pdf`, `RELATORIO_EXECUCAO_ETAPA0_E_2.0_2026-12-05.md`, `docs/fase2/*`.

> **Nota:** este laudo commita APENAS o próprio laudo, as evidências de hoje e o patch da §4.1. **Não** commita as demais mudanças de working tree acima — a decisão sobre elas (auditar, commitar ou reverter) fica para a Camille/Eduardo, por não poder atestar sua proveniência.

---

## 6. Itens em voo no momento da pausa
- **Rodando e parado em ordem:** stack PPPoker armado (`--sizing --armar`) + agente armado + guardião → **parados** (autorizado pelo Eduardo). Emitter de medição → **parado limpo** (10:34:21). Monitor `trava1_monitor` → **parado**.
- **Pela metade:** nada de execução; a **medição do heroseat foi CONCLUÍDA** (prova capturada). O **patch §4.1 está pronto, aguardando homologação** — não aplicado.
- **Aberto deixado:** cliente `PPPoker.exe` (pid 17112) do Eduardo segue aberto (não é meu).
- **Logs:** em `docs/laudo_pausa_1512/evidencia/` (versionados) + originais em `dist\Henrique\_internal\logs\` e `logs\`.

---

## 7. PONTO DE PAUSA (uma frase por plataforma) + 1º passo da retomada

- **PPPoker:** pausamos com a **leitura de mesa funcionando** (assento, vez, cartas, pote, board), **o jogo quebrado porque o `heroseat` é mal resolvido no showdown** (heurística "último com 2 cartas" pega vilão) → `sig` nunca YES → não age; causa cravada e correção pronta mas não homologada. → **1º passo:** homologar e aplicar `FIX_heroseat_holecard_2026-12-15.patch`, re-injetar o hook e validar em DRY se `sig` vira YES; depois atacar o `SEM_BOTOES` (OCR).
- **Suprema:** pausamos (na prática, apenas suspendendo a atenção — o foco PASSA a ser ela) com a **leitura/execução NÃO exercitadas hoje** (ficou em lobby, 0 mesa, 0 erro), e os defeitos conhecidos **não reconfirmados**: raise historicamente passivo-only e add-on manual por falso-positivo. → **1º passo:** sessão com **mesa ativa** na Suprema para MEDIR leitura e execução de verdade (em especial se o RAISE ainda abstém via `NO_RAISE_PANEL`) e auditar os `suprema_*.py` não-commitados (§5.2) antes de qualquer build.
- **X-Poker:** pausamos com **leitura de rede crackeada mas incompleta** (falta decodar cartas/`xpoker_state`) e execução em DRY por design; todo o código ainda **fora do git**. → **1º passo:** quando voltar, commitar os arquivos X-Poker (fechar RC-2) e completar o `xpoker_state` antes de qualquer teste.

---

## 8. Caminho deste laudo (para a Camille conferir)
`docs/laudo_pausa_1512/LAUDO_PAUSA_PPPOKER_SUPREMA_2026-12-15.md` — commitado no branch `fix/p0-1-arvore-referencia-nao-executavel`, junto com `docs/laudo_pausa_1512/evidencia/` e `research/ppp_il2cpp/FIX_heroseat_holecard_2026-12-15.patch`.
