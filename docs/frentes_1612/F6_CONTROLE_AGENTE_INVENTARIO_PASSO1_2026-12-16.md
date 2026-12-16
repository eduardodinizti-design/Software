# F6 — Controle do Agente (Módulo 3) · Passo 1: inventário + spec (SEM código)

**Despacho:** Camille — F6 CONTROLE DO AGENTE (frente paralela, worktree própria; dono SÓ da **seção Controle do `painel_cockpit`**): UM iniciar só — some o segundo "iniciar" e a "operação do dia" como botão rival; armar continua gesto deliberado separado do Eduardo, dentro do mesmo controle; nasce PAUSED/DRY como hoje. Cerca: não toca os painéis do tracker (F2) nem o agente.

**Escopo/dono (Regra 9):** dono único = **seção Controle do `painel_cockpit`** — os botões/fluxo de iniciar/pausar/armar (card "Agente — Tempo Real" + card "Operação do Dia" na aba `#s-controle` do `painel_cockpit.html`, e os handlers HTTP correspondentes em `painel_cockpit.py`). **NÃO toca:** painéis do tracker (F2 — Visão/Grade/Desempenho/galeria), `suprema_agente`, `operar_mesa`, executor, autoridade ou clique.

**Este passo é SÓ inventário + spec. Nenhuma linha de código foi escrita.** Cockpit canônico inventariado = `d722815` (a branch não-mergeada `frente/f2-cockpit-tracker` foi ignorada).

---

## 1. Inventário do controle HOJE (todos os caminhos de iniciar/pausar/armar)

### 1.1 Barramento de comando (como o cockpit fala com o agente)
O cockpit **não controla processo direto**. Ele usa dois arquivos em `logs/`:

- **`logs/agent_cmd.json`** — fila de 1 comando com `seq` incremental, escrito atômico (`tmp`+`os.replace`) por `painel_cockpit._write_cmd(action, extra)`. Ações válidas: `_CMD_ACTIONS = ("start", "arm", "pause", "resume", "stop")` (`painel_cockpit.py:64`). O launcher `iniciar_henrique.py` lê via `poll_commands()` e executa só se o `seq` for NOVO (idempotente por seq — `iniciar_henrique.py:391`).
- **`logs/agent_pause.flag`** — escrito/removido DIRETO por `painel_cockpit._set_pause(on)` (`:259`) e também por `iniciar_henrique._set_pause_flag` (`:477`). É o gate que torna Pausar REAL mesmo no DUO: todo agente consulta `bot_control.execution_allowed()` → `pause_flag_present()` antes de **todo** clique.

### 1.2 Endpoints HTTP do controle (`painel_cockpit.py`)
- `GET  /api/agent` → `_agent()` (`:388`): status ao vivo (paused/health/conexão/última captura). **Só leitura.**
- `POST /api/agent/arm` → `_arm_day(body)` (`:344`): salva presets do dia + enfileira cmd **`arm`** (com presets embutidos) + `_set_pause(False)`. **ESTE É O CAMINHO ARMADO.**
- `POST /api/agent/{start|pause|resume|stop}` → `_control(action)` (`:284`): enfileira o cmd E aplica o efeito real da flag — `start/resume` removem a pausa; `pause` escreve a flag; `stop` remove a flag + toca o stop-file do DUO.
- `POST /api/day` → `_save_day_presets` (`:333`): só grava `logs/day_presets.json` (não sobe nada).
- `POST /api/launcher/gui` → `_open_launcher_gui()` (`:362`): faz `subprocess.Popen` de `iniciar_henrique.py --gui` (pythonw, sem console). **Único ponto que abre GUI — disparado por clique explícito do Eduardo.**

### 1.3 Semântica no launcher (`iniciar_henrique._run_command`, `:435`)
- `action == "start"` → `start_many(platforms, armed=False)` + guardião + `start_runner()` (runner DRY). **SEMPRE DRY** (comentário explícito `:441`: "o 'start' simples do cockpit nunca ARMA").
- `action == "arm"` → lê presets, `_apply_day_env`, `start_many(keys, armed=True)` + guardião + (se `arm_grade`) `start_runner_armed_grade()` (registra/entra sozinho). **ARMA os cliques e a grade.**
- `pause`/`resume` → cria/remove `agent_pause.flag`. `stop` → `stop_all()`.
- Base de segurança: `bot_control.BotControl` nasce **PAUSED** (`bot_control.py:46`); `execution_allowed()` só é True em RUNNING **e** sem a flag de pausa. Agentes nascem spawnados DRY (`armed=False`) a menos que o comando seja `arm`.

### 1.4 UI da seção Controle (`painel_cockpit.html`, aba `#s-controle`)

**Card "Agente — Tempo Real"** (controle 1-botão state-aware, `renderControle()` em `#ctl-primary`, `:618-627`):
- **Parado** → `[▶ Iniciar Henrique (armado)]` com `data-ctl="arm"` → chama `armDay()` → `POST /api/agent/arm`. (Mensagem manda o Eduardo "ajustar presets em Operação do Dia abaixo e clicar Iniciar".)
- **Operando** → `[⏸ Pausar]` + `[⏹ Parar]` (`data-act="pause"/"stop"`).
- **Pausado** → `[⏯ Retomar]` + `[⏹ Parar]` (`data-act="resume"/"stop"`).
- `<details>` "Avançado" (`:283-290`):
  - `[▶ Iniciar em modo observação (DRY — NÃO clica)]` `data-act="start"` → `agentAction("start")` → `POST /api/agent/start` (DRY).
  - `[🧰 Abrir launcher técnico (armar / avançado)]` `#open-launcher` → `POST /api/launcher/gui` (abre a tela Tkinter clássica).

**Card "▶ Operação do Dia"** (`:294-315`): formulário de presets (banca/orçamento/teto/moeda/plataformas/armar-grade/vilões) +
- `[Salvar presets]` `#day-save` → `saveDay()` → `POST /api/day`.
- `[▶ Iniciar Henrique (armado)]` `#day-arm` → `armDay()` → `POST /api/agent/arm`.

### 1.5 Fora da minha superfície (inventariado só para a cerca)
- **Launcher técnico `iniciar_henrique.py --gui`** (`:624-756`): janela Tkinter própria com checkbox por plataforma, checkbox **Armar**, botões **Iniciar/Parar**. É superfície do lançador, NÃO da seção Controle do cockpit. Acessível a partir do cockpit só pelo clique do Eduardo em "Abrir launcher técnico".
- **Hotkeys globais** `bot_control.HotkeyListener` (`:126`): Ctrl+Alt+P (pause) / R (resume) / D (disable). `resume` sobe um nível (DISABLED→PAUSED→RUNNING: nunca pula de desligado direto para operando). Não armam a autoridade de clique por si (isso é o flag `armed` do spawn + grade).

### 1.6 Os DOIS "iniciar" e o botão rival — achado central
Há **dois botões "Iniciar Henrique (armado)"**, ambos chamando a MESMA função `armDay()` → `POST /api/agent/arm`:
1. no card "Agente — Tempo Real" (estado Parado, `data-ctl="arm"`);
2. no card "Operação do Dia" (`#day-arm`).

O botão (1) ainda **remete** o Eduardo ao card "Operação do Dia" para clicar o botão (2) — ou seja, a "Operação do Dia" funciona como um **botão de iniciar rival** ao controle principal. Some-se a isso o 3º caminho de partida ("Iniciar em modo observação DRY", `data-act="start"`) escondido em "Avançado". Resultado: três gestos de partida, dois deles duplicados e o principal já ARMANDO direto.

**Problema de projeto vs. Regra 4:** o gesto de partida PRINCIPAL hoje é "Iniciar (armado)" (`/api/agent/arm`) — ou seja, **partir e armar estão fundidos no botão primário**, e a partida DRY/observação está relegada ao "Avançado". A Regra 4 pede o inverso: o agente **nasce PAUSED/DRY** e **armar é gesto deliberado SEPARADO**. O mecanismo já suporta isso (`start` = DRY; `arm` = armado); o que está errado é a **UI**, que promove o armado como o "Iniciar" normal e o duplica.

---

## 2. Spec do conserto — "UM iniciar só", armar separado (UI/fluxo final; NÃO implementar)

Alvo: a seção Controle passa a ter **um único gesto de partida** e o **Armar como segundo gesto deliberado, dentro do mesmo card**. Mecânica inalterada: continua `start`=DRY e `arm`=armado no barramento `agent_cmd.json`/`agent_pause.flag`; muda só o que a UI oferece e como.

### 2.1 Card único "Agente — Tempo Real" (state-aware, fluxo final)
1. **PARADO** → **`[▶ Iniciar Henrique]`** (único, primário). Clique → `POST /api/agent/start` (DRY). Mensagem: "Henrique sobe em **observação (DRY)** — observa, decide e loga, **não clica**. Armar é um passo à parte." **Não arma.**
2. **NO AR / DRY (observando, não armado)** → mostra, no MESMO card:
   - **`[🎯 Armar cliques]`** — gesto deliberado SEPARADO. Clique → **confirmação explícita** (diálogo que lista plataformas + armar-grade + vilões, lidos dos presets salvos) → `POST /api/agent/arm`. É o único caminho que arma.
   - `[⏸ Pausar]` + `[⏹ Parar]`.
3. **ARMADO / operando** → status "Operando (ARMADO)" + `[⏸ Pausar]` + `[⏹ Parar]` (opcional `[Desarmar]` = volta a DRY; se não implementado, Parar+Iniciar). 
4. **PAUSADO** → `[⏯ Retomar]` + `[⏹ Parar]` (inalterado).

Observação de redundância: o botão DRY de "Avançado" (`data-act="start"`) deixa de existir como item separado, pois a partida DRY vira o botão primário. "Avançado" guarda só o `[🧰 Abrir launcher técnico]` (sem mudança de comportamento; Eduardo é quem clica).

### 2.2 "Operação do Dia" vira presets-only (o botão rival some)
- **Remover** o botão `[▶ Iniciar Henrique (armado)]` (`#day-arm`) do card "Operação do Dia".
- O card mantém o formulário de presets e o `[Salvar presets]` (`POST /api/day`). Os presets salvos são consumidos pelo gesto **Armar** do card de controle (que já lê `day_presets.json` no `arm`). Assim "Operação do Dia" deixa de ser um ponto de partida rival e passa a ser só **configuração**.
- Na função `armDay()`/`renderControle()`, o único acionador de `/api/agent/arm` passa a ser o botão **Armar** do card único (estado DRY). O `data-ctl="arm"` do estado PARADO é substituído pelo `[▶ Iniciar Henrique]` (start DRY).

### 2.3 Resumo do mapa de gestos (final)
| Estado | Botão(ões) | Endpoint | Efeito |
|---|---|---|---|
| Parado | ▶ Iniciar Henrique | `/api/agent/start` | sobe DRY (nasce PAUSED/DRY) |
| No ar DRY | 🎯 Armar cliques (confirma) · ⏸ Pausar · ⏹ Parar | `/api/agent/arm` (só o Armar) | arma cliques/grade só por gesto deliberado |
| Armado | ⏸ Pausar · ⏹ Parar | `/api/agent/pause\|stop` | — |
| Pausado | ⏯ Retomar · ⏹ Parar | `/api/agent/resume\|stop` | — |
| Config | (Operação do Dia) Salvar presets | `/api/day` | só grava presets; não parte, não arma |

**Um único "Iniciar"** (start DRY). **Um único "Armar"** (deliberado, com confirmação, no mesmo card). Nenhum segundo "iniciar"; "Operação do Dia" sem botão de partida.

### 2.4 Garantias pedidas no despacho (Regras 3 e 4)
- **Regra 4 (nasce PAUSED/DRY; armar deliberado, nunca por flag/argumento/atalho/por conta própria):** o fluxo garante por construção —
  - a partida (`start`) é **sempre DRY** (`armed=False`, `iniciar_henrique.py:441`); `BotControl` nasce PAUSED; nenhum caminho da UI arma na partida;
  - armar exige **clique explícito no botão Armar + confirmação**; não há autostart, auto-arm por flag/env/atalho nem `arm` disparado por carregamento de página ou por refresh;
  - o auto-refresh de 15 s (`setInterval` `:822`) e o `renderControle()` são **somente leitura/render** — não enfileiram comando; isso deve ser mantido.
- **Regra 3 (nunca lançar GUI por conta própria):** o conserto **não** adiciona nenhum `subprocess.Popen`/abertura de janela. O único spawn de GUI existente (`/api/launcher/gui`) permanece atrás do clique explícito do Eduardo e **não** é chamado pelo novo botão "Iniciar". O cockpit em si não é aberto pelo conserto (quem abre é o Eduardo pelo lançador).

### 2.5 Fora de escopo / portão do Eduardo
- A **decisão de projeto** "qual é o rótulo final e se existe botão Desarmar" é do Eduardo — a spec propõe os rótulos acima, mas **a mudança de UI só é implementada após OK do Eduardo** (Passo 2, commit separado, portão de homologação — Regras 6 e 8).
- A cerca de F2 (demais painéis do cockpit) e a do agente permanecem intocadas. Qualquer necessidade de mexer fora da seção Controle → **PARA e reporta** (Regra 9).

---

## 3. Pendências / honestidade
- **Spec, não código** — nada implementado (Passo 1). A implementação do card único + remoção do `#day-arm` + inversão start/arm é Passo 2, sob OK do Eduardo.
- **"Desarmar" (voltar DRY sem parar)** não existe hoje no barramento (`_CMD_ACTIONS` não tem `disarm`); proposto como opcional — decisão do Eduardo se vale criar a ação ou se "Parar+Iniciar" basta.
- Testes atuais a preservar quando o Passo 2 rodar: `test_cockpit_control.py` (efeitos de flag/stop-file), `test_dashboard_arm_e2e.py`, `test_iniciar_henrique_dashboard.py`. A troca de UI mexe no HTML/handlers; os efeitos de `_control`/`_arm_day` no servidor devem seguir idênticos.
- O **churn do guardião** (33 relançamentos) é frente F4, fora daqui.
