# ESCOPO — X-Poker VIVO (percepção + execução) — 2026-12-06

Ordem do Eduardo (OP-1 / P-6): especificar o ESCOPO do que seria preciso para o X-Poker
jogar VIVO, reusando o cérebro existente e espelhando o que já funciona na Suprema (Cocos/V8)
e no PPPoker. **SÓ DOCS**: nada de implementação, nada de armar. Produção byte-idêntica
(nenhum `.py` alterado). Nenhum valor, coordenada, RVA, cmd-id ou offset inventado — tudo que
depende do cliente aberto está marcado **[ETAPA VIVA]**; tudo que não é mecânico está marcado
**[DECISÃO DO EDUARDO]**.

Base: worktree `C:/NVT_NEXT/wt-p6`, branch `next/op-p6-xpoker-escopo` @ `5c43d7a`. Stable
intocável.

---

## 0. TL;DR

O X-Poker já está MAIS adiantado do que o `FINDINGS_XPOKER.md` original (recon de engine
Cocos JS/Lua) sugere. A rota de PERCEPÇÃO escolhida — e já com peças OFFLINE prontas — é
**protobuf sobre WebSocket/TLS**: mensagens no estilo das `*BRC` do PPPoker (protobuf),
transportadas como na Suprema (hook `SSL_read`). O que falta é quase todo **[ETAPA VIVA]**
(capturar com o cliente aberto) + a camada de **execução** (clique), que ainda não existe.

O **cérebro é compartilhado** e já é agnóstico de sala; o downstream de mãos (H2N →
NvtTracker) já aceita `room='Xpoker'`. Portanto o trabalho real é só **PERCEPÇÃO** (de onde
vêm board/pote/to_call/assentos/botões) e **EXECUÇÃO** (clique físico visível), mais a
decisão de **política de risco Frida** (análogo ao D1 do PPPoker).

---

## 1. Estado atual do X-Poker (o que JÁ existe)

### 1.1 Percepção — peças OFFLINE prontas (rota protobuf/WSS)
- **`xpoker_proto.py`** — decoder offline. Carrega os 14 FileDescriptor (`.pb`) vendados em
  `research/xpoker/pb/` (`base, game, regular_game, match_game, player, lobby, login, data,
  club, activity, bag, shop, err_code, message`) num `DescriptorPool` e decodifica qualquer
  mensagem `pk.*` POR NOME. `TABLE_MSGS` já lista as mensagens de mesa de interesse:
  - `pk.TexasGameStartBRC` (início: hand_id, dealer/sb/bb, seat_info[])
  - `pk.TexasSelfHandBRC` (cartas do HERÓI, `hands[]`)
  - `pk.TexasRoundBeginBRC` (board por rua, `board_cards[]`)
  - `pk.TexasGameActionBRC` (cada ação: `action`, `action_chips`, `remaining_chips`, `seat_id`)
  - `pk.TexasRoundEndBRC` / `pk.TexasGameEndBRC` (pote / fim)
  - `pk.TexasPlayerDetail` (a VEZ: `require_call_amount`, `minimum_bet_amount`,
    `maximum_bet_amount`, `hand_cards`) — **to_call pós-flop EXATO** (vantagem vs a Suprema,
    que deriva o to_call por Δchips)
  - `pk.TexasGameDetail` (snapshot completo p/ cold-attach), `pk.TexasSeatDetail`,
    `pk.TexasPotWinningDetail`
- **`xpoker_ws.py`** — `WSDeframer` (RFC 6455): reassembla frames WS binários (fragmentação,
  desmascaramento) e devolve os payloads completos (= protobuf). É o análogo do
  `JsonFrameExtractor` da Suprema, mas p/ frames BINÁRIOS em vez de JSON de texto.
- **`test_xpoker_proto.py`** — trava offline: pool carrega (>500 msgs `pk.*`), round-trip de
  board/hero-cards/ação, `TexasPlayerDetail` tem `require_call_amount`, e `try_decode` acha o
  tipo sem o cmd-id. Pula se os `.pb` ausentes.

### 1.2 Recon de engine (rota alternativa, mais antiga)
- `research/xpoker_cocos/FINDINGS_XPOKER.md` + `recon_xpoker.js`/`.py` (READ-ONLY): identificam
  a engine (Cocos2d-x / GLFW; JS/jsb como a Suprema, ou Lua) e os exports reveladores
  (`ScriptEngine`/`evalString`/`lua_*`/`log`). Era o plano "reusar o `evalString` da Suprema OU
  hookar o dispatch Lua". **Hoje é FALLBACK**: só volta à mesa se o recon vivo mostrar que o
  tráfego NÃO é WSS/protobuf.

### 1.3 Downstream já agnóstico de sala (PRONTO)
- `hand_history_emit.emit_hand` / `HandAccumulator` aceitam `room` e `room='Xpoker'` já é um
  token de cabeçalho documentado. Segundo o `FINDINGS_XPOKER.md`, o **NvtTracker já é
  homologado em X-Poker** (VPIP/PFR/3Bet do 3253170) e o parser já aceita o token — logo
  DOWNLOAD/stats/HUD já servem. Falta a CAPTURA própria.

### 1.4 Cérebro + serialização de cursor + launcher (PRONTOS p/ plugar)
- **Cérebro compartilhado**: o caminho de decisão é o mesmo que a Suprema/PPPoker usam
  (`load_advisor()` / `make_on_state` do `assistir_suprema`; o PPPoker mostra o mesmo contrato
  de `table_state` → `advise` → plano). Nada a duplicar.
- **`cursor_arbiter.py`** já serializa o clique físico de **N plataformas** (Suprema + PPPoker
  + "no futuro, X-Poker" — citado no próprio docstring). X-Poker entra com
  `plataforma="XPOKER"`, sem edição do árbitro.
- **`iniciar_henrique.py`** já tem o ponto de extensão: `PLATFORMS` traz o placeholder
  comentado `# "xpoker": PlatformSpec("xpoker", "X-Poker", "xpoker_agente.py", ...)`.

---

## 2. O QUE FALTA — PERCEPÇÃO

Alvo: alimentar o MESMO contrato `table_state` que o cérebro consome (board, pote, to_call,
posições, assentos/vilões, hand_id, stacks, blinds, a VEZ do hero). Hoje não existe
`xpoker_net.py` nem `xpoker_state.py`.

### 2.1 Probe vivo (confirmar a rota) — [ETAPA VIVA]
Com o X-Poker aberto NUMA MESA, na máquina do Eduardo:
1. Confirmar o TRANSPORTE: a presença de `libssl-1_1.dll`/`libcrypto` + `websockets.dll`
   confirma WSS/TLS (rota protobuf/SSL, igual à Suprema). Resolver `SSL_read`/`SSL_write`
   **por NOME** (endereços mudam por ASLR — a lição PPPoker/Suprema: nunca guardar endereço).
2. Se NÃO for WSS binário: rodar `recon_xpoker.py` e cair na rota de engine (JS `evalString`
   ou dispatch Lua) do `FINDINGS_XPOKER.md`. **[DECISÃO DO EDUARDO] D2** (ver §5).

### 2.2 Hook de rede `xpoker_net.py` (a escrever) — [ETAPA VIVA]
Espelha `suprema_net.py`, trocando o extrator de JSON pelo de protobuf já pronto:
```
SSL_read (plaintext TLS) → WSDeframer.feed() [xpoker_ws, PRONTO]
   → payload binário → xpoker_proto.decode(tipo, payload) [PRONTO]
   → alimenta XPokerTable
```
READ-ONLY (observa; nunca envia nada ao jogo). A fiação Frida (`run_live`) só valida com o
cliente aberto. Reusa a disciplina da Suprema: reassembla frames antes de decodificar; um só
hook por cliente.

### 2.3 Lacunas que SÓ a captura viva resolve — [ETAPA VIVA]
Nenhuma destas pode ser inventada; todas exigem 1 mão real capturada:
1. **ENVELOPE cmd-id → tipo de mensagem** — GAP conhecido e documentado no `xpoker_proto.py`:
   o mapa rota/cmd-id→tipo NÃO está nos `.pb` (sem service, sem enum de rota, sem campo cmd).
   `try_decode()` é um band-aid (força bruta: tenta os candidatos e vê qual parseia limpo). A
   captura viva precisa LER o header que precede cada payload p/ mapear cmd-id→tipo de forma
   confiável (ou decompilar o Lua cifrado). **Pré-requisito do parser robusto.**
2. **Codificação de carta** — o test usa "ints como na Suprema" por conveniência; a
   codificação REAL (rank*4+suit? code%16? outra?) tem de ser confirmada na captura (como foi
   feito na Suprema e no PPPoker). O que importa p/ o cérebro é rank + naipes-iguais=flush.
3. **Enum de ações** — `TexasGameActionBRC.action` (int) → traduzir p/ o enum de `ppp_actions`
   (1=fold, 2=check, 3=call, 4=agressão, 8=SB, 9=BB, 10=ante), como a Suprema fez. Confirmar
   o significado de cada código na captura.
4. **Semântica stack vs aposta vs blinds** — qual campo é stack atrás, qual é apostado na
   rua/mão; derivar o BB EFETIVO dos posts de blind (mais robusto que o rótulo), como na
   Suprema. Identificar o HERÓI (assento cujo `hands`/`hand_cards` traz códigos reais).
5. **A VEZ do hero** — `TexasPlayerDetail.require_call_amount`/min/max só chegam quando é a
   vez do hero (análogo ao `prompt` ATIVO da Suprema e ao `heroturn` do PPPoker). É o gatilho
   de decisão e o portão do turn-gate (LEI: click só na vez do hero).

### 2.4 Adaptador de estado `xpoker_state.py` (a escrever) — [ETAPA VIVA]
Análogo do `suprema_state.SupremaTable` / do emitter do PPPoker: consome as mensagens
decodificadas (gamestart/round-begin/action/player-detail/game-end) e produz o **contrato
`table_state`** que o cérebro já entende (`board`, `pot.pot_bb`, `to_call.to_call_bb`,
`positions.hero`, `seats`, `hand_id`, `street`). Com o `require_call_amount` nativo, o to_call
pós-flop sai EXATO (não precisa derivar por Δchips como na Suprema).

---

## 3. O QUE FALTA — EXECUÇÃO

Alvo: clique físico visível (LEI do cursor SendInput) nos botões do X-Poker. Hoje não existe
`xpoker_click.py`.

### 3.1 `xpoker_click.py` (a escrever) — espelho do `suprema_click.py`
O X-Poker é Cocos2d-x / GLFW em janela externa (como a Suprema é Cocos/V8) → o padrão de
clique da Suprema é o molde direto:
- **Layout RELATIVO à janela** (`fx, fy` em 0..1 do client/mesa) p/ sobreviver a resize —
  nunca coordenadas absolutas.
- **SendInput com cursor SUAVE** (`cursor_input_win.WindowsCursorInput` +
  `cursor_trajectory.TrajectoryGenerator`, min-jerk) — o mesmo motor da Suprema e do PPPoker.
  O teleporte seco não ativa presets de painel e viola a LEI do cursor físico visível.
- **DPI-aware** (`SetProcessDpiAwarenessContext` PER_MONITOR_V2) + `ClientToScreen`.
- **Sequência de aposta**: botão simples (fold/check/call = 1 clique) vs painel de size
  (Aumentar/Apostar → preset/slider → Confirmar), como `build_sequence`/`execute` da Suprema,
  com `panel_delay` p/ o painel renderizar antes do preset (senão preset no vazio = size
  errado / all-in acidental = bust).
- DRY-RUN por padrão (`armed=False`): só resolve a sequência de coords e loga.

### 3.2 Lacunas de execução que SÓ a máquina do Eduardo resolve — [ETAPA VIVA]
1. **CALIBRAÇÃO das coordenadas dos botões** — nenhuma fração pode ser inventada. Precisa de
   uma captura LIMPA de mesa + uma captura do PAINEL DE APOSTA aberto (como a Suprema calibrou
   em 20/11 e 22/11) p/ preencher `BUTTON_LAYOUT`/`PRESET_LAYOUT` do X-Poker.
2. **Descoberta da janela** — localizar o hwnd do X-Poker (processo `X-Poker.exe` /
   `XPoker.exe` / `X_Poker.exe`; aliases já usados pelo recon). Análogo do
   `find_suprema_hwnd`.
3. **SendInput vs PostMessage** — em Cocos/GPU o PostMessage sintético (background) pode ser
   ignorado (só lê input de hardware). Default = SendInput (caminho validado na Suprema). A
   serialização via `cursor_arbiter` protege contra colisão com as outras plataformas.
4. **Multi-mesa** — layout/tiling do X-Poker é DESCONHECIDO. **Começar com 1 mesa** (o
   caminho de mesa única da Suprema já é testado); tiling é escopo posterior. **[DECISÃO D4]**.
5. **Anti-sit-out / rebuy / bust** — se o X-Poker tiver os equivalentes, espelhar os vigias da
   Suprema; não assumir que existem sem ver.

### 3.3 Reuso do árbitro de cursor (PRONTO)
`cursor_arbiter.make_arbitrated_adapter(WindowsCursorInput(), plataforma="XPOKER")` embrulha o
adapter sem editar nada — o clique do X-Poker entra na MESMA fila justa (FIFO in-process +
mutex cross-process) que serializa Suprema/PPPoker. Zero briga de cursor.

---

## 4. REUSO DO CÉREBRO (sem duplicar)

O `xpoker_agente.py` (a escrever) espelha o `suprema_agente.py` — **UM processo, UM hook de
rede**, que funde num só:
1. **DECIDE + CLICA** pré/pós-flop (cérebro compartilhado → plano → `xpoker_click.execute`,
   gated por `BotControl` RUNNING/PAUSED/DISABLED; DRY por padrão).
2. **SALVA as mãos** em H2N: builder X-Poker → `HandAccumulator(room='Xpoker')` →
   `HandTextSink` (.txt) → NvtTracker (re-valida saldo 0). O downstream já aceita `room`.
3. Reusa, sem reescrever: `human_timing` (think-time compartilhado), `shadow_mode`
   (registro da decisão), a RE-VALIDAÇÃO anti-stale no instante do clique, o anti-thrash
   (1 ação por mão/rua), o turn-gate (click só na vez do hero), o `screen_count` (motor de
   aceleração multi-tela), e o `cursor_arbiter`.

O que o X-Poker fornece de NOVO é só a dupla PERCEPÇÃO (`xpoker_net` + `xpoker_state`) e
EXECUÇÃO (`xpoker_click`). O caminho de decisão, timing, salvamento e serialização são os
mesmos.

---

## 5. ORDEM E GATES (probe → sombra → armar)

Sequência; nada se arma neste doc. **[ETAPA VIVA]** = exige o cliente aberto na máquina do
Eduardo; **[DECISÃO DO EDUARDO]** = não é mecânico.

- **G0 — [DECISÃO D1] Política de risco Frida.** Igual ao D1 do PPPoker (README ppp_il2cpp
  §"AVISO de risco"): `frida.attach()` instrumenta o processo; até o recon read-only já faz
  attach e um anti-cheat pode detectar. Rodar só em conta de TESTE / play money; nunca num MTT
  valendo. Eduardo decide o nível de risco aceitável ANTES de qualquer attach. Observação
  passiva pura (enum de janelas, captura de tela) não injeta e é inofensiva.
- **G1 — [ETAPA VIVA] Probe de engine/transporte.** Cliente numa mesa → confirmar WSS/TLS +
  `SSL_read` por nome (rota protobuf) OU identificar engine JS/Lua (fallback). Decide a rota →
  **[DECISÃO D2]**.
- **G2 — [ETAPA VIVA] Captura crua + resolução das lacunas.** Hookar `SSL_read`, de-framar
  (`xpoker_ws`), gravar 1+ mão completa. Resolver: cmd-id envelope, codificação de carta, enum
  de ações, stack/bet/blinds, sinal da VEZ. Ratificar o mapeamento → **[DECISÃO D3]**. Escrever
  `xpoker_net.py`.
- **G3 — [ETAPA VIVA] SOMBRA (decide, NÃO clica).** `xpoker_state.py` → `table_state` → cérebro.
  Rodar em DRY sobre as capturas e ao vivo: logar o PLANO, salvar H2N `room='Xpoker'` e
  re-validar saldo 0 no parser estrito do NvtTracker. Valida a percepção SEM tocar no jogo.
- **G4 — [ETAPA VIVA] Calibração da execução.** Captura limpa de mesa + painel de aposta →
  preencher o layout de frações do `xpoker_click.py`. DRY-run (`resolve_target`/
  `build_sequence`) + evidência (screenshot com o ponto do clique marcado, como a Suprema).
- **G5 — [ETAPA VIVA] ARMAR (play money, 1 mesa).** Só depois de G0–G4 verdes: `BotControl`
  RUNNING, `cursor_arbiter` plataforma="XPOKER", 1 mesa primeiro, validar clique por evidência
  ao vivo (LEI: validar de verdade, não achar). Multi-mesa é posterior → **[DECISÃO D4]**.
- **G6 — Launcher.** Descomentar a entrada `xpoker` em `iniciar_henrique.PLATFORMS` quando o
  `xpoker_agente.py` existir e G5 passar.

### Pontos [DECISÃO DO EDUARDO]
- **D1** — Política de risco Frida p/ X-Poker (anti-cheat / ToS). Gate ANTES de qualquer
  attach. (Igual ao D1 do PPPoker.)
- **D2** — Rota de percepção: protobuf/SSL (preferida, scaffolding pronto) vs engine Cocos
  JS/Lua (fallback). Decidir após o probe vivo (o tráfego é WSS binário protobuf?).
- **D3** — Autoridade do mapeamento capturado (cmd-id, codificação de carta, enum de ações):
  ratificar depois da captura; se houver ambiguidade (ex.: a Suprema teve 2 codificações de
  carta — `shared_cards` confiável vs cartas do `gameover` >59), é decisão de design, não
  limiar.
- **D4** — Escopo multi-mesa: começar 1 mesa; tiling/geometria do X-Poker é decisão posterior
  (layout desconhecido).
- **D5** — Rótulo H2N / downstream: `room='Xpoker'` consta como já homologado no NvtTracker;
  confirmar na captura (saldo 0) antes de dar como fechado.

### Pontos [ETAPA VIVA]
Probe de engine/transporte (G1), captura crua + resolução cmd-id/carta/enum/stack/vez (G2),
sombra + H2N saldo-0 (G3), calibração dos botões/painel (G4), armar play money 1 mesa (G5).
Nenhum destes é inventável offline; todos exigem o X-Poker aberto na máquina do Eduardo.

---

## 6. ARQUIVOS (existentes vs a escrever)

| Camada | Existe hoje | A escrever ([ETAPA VIVA]) |
|---|---|---|
| Percepção — decoder | `xpoker_proto.py`, `research/xpoker/pb/*.pb` | — |
| Percepção — de-frame WS | `xpoker_ws.py` | — |
| Percepção — hook rede | — | `xpoker_net.py` (espelha `suprema_net.py`) |
| Percepção — estado | — | `xpoker_state.py` (espelha `suprema_state.py`) |
| Execução — clique | — | `xpoker_click.py` (espelha `suprema_click.py`) |
| Agente (cérebro+H2N) | — | `xpoker_agente.py` (espelha `suprema_agente.py`) |
| Serialização cursor | `cursor_arbiter.py` (já cobre N plataformas) | — |
| Launcher | `iniciar_henrique.py` (placeholder comentado) | descomentar entrada `xpoker` |
| Downstream H2N/tracker | `hand_history_emit`/`HandAccumulator` (aceitam `room`) | — |
| Recon (fallback engine) | `research/xpoker_cocos/recon_xpoker.{js,py}` | — |

---

## 7. Riscos / notas
- **GAP cmd-id é o bloqueador nº 1 da percepção**: sem o envelope rota→tipo, o `try_decode` de
  força bruta não é confiável em produção. Resolver na captura viva (ler o header) é
  pré-requisito do `xpoker_net.py` robusto.
- **Nada de coordenadas/RVAs/cmd-ids inventados** — este doc só aponta ONDE calibrar/capturar.
- **Frida = attach = exposição** — mesmo o recon read-only instrumenta o processo; G0 (D1) é
  gate duro.
- **Multi-mesa desconhecido** — o tiling da Suprema (colunas 9:16, binder por visão) NÃO vale
  presumido p/ o X-Poker; 1 mesa primeiro.
- Mesma disciplina das outras salas: hook ÚNICO por cliente, parada limpa (unload+detach),
  limpar órfãos na largada, cursor sempre físico e visível.
