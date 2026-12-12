# MAPA DE FLUXOS E PROCESSOS — NVT Henrique (ponta a ponta)

- **Data:** 2026-12-11
- **Repo/branch:** `C:\NVT_NEXT\Henrique-Next` @ `next/fix-henrique2.0-1012` (HEAD inclui `f14a8c3`)
- **Natureza:** auditoria SOMENTE-LEITURA (nenhum `.py` alterado). Único artefato de escrita = este `.md`.
- **Foco:** árvore de processos/janelas por fluxo, dono de cada janela, pontos de DUPLICAÇÃO / VAZAMENTO (hook Frida) / TRAVA, e revisão dos commits `217673f` e `f14a8c3` (classe "painel abriu Nx").

> **Chave do bug FROZEN (repetida em todo o mapa):** no `.exe` (PyInstaller) **não existe `python.exe`** — `sys.executable` é o próprio `Henrique.exe`. O despachante `nvtbot_main.main()` só entende **SUBCOMANDOS** (`operar`, `emitir`, `suprema-agente`, `pppoker`, `guardiao`, `cockpit`, ...). Se um spawn passa um **caminho `.py` como `argv[1]`**, frozen o despachante recebe `sub = "C:\...\x.py"`, não casa com nenhum subcomando, cai no **`else` → `_detecta_e_sobe()` → `iniciar_henrique.run_dashboard()` → ABRE OUTRO COCKPIT**. No FONTE o mesmo `argv` roda o `.py` direto (correto). Portanto **todo spawn frozen que emite `.py` é um cockpit-fantasma em potencial** e nenhum hook/agente sobe.

---

## 0. Inventário dos pontos de spawn de processo (produção)

| Arquivo:linha | Spawna | Trata `frozen`? | Veredito frozen |
|---|---|---|---|
| `nvtbot_main.py:28-88` | despacho por subcomando (`else`→cockpit) | — (é o despachante) | OK |
| `iniciar_henrique.py:99` | re-exec `_ensure_no_console` `[pythonw, __file__, mode]` | só em `main()` (não alcançado frozen) + usa pythonw real | OK (ver nota) |
| `iniciar_henrique.py:157` `build_cmd`→`_agent_head:127` | agentes das plataformas | **SIM** (`_SCRIPT_SUBCMD`) | **OK (fix 217673f)** |
| `iniciar_henrique.py:262` `start_guardiao` | guardião | **SIM** (`_agent_head`, `-I` só fonte) | **OK (fix 217673f)** |
| `iniciar_henrique.py:785` `_cockpit_window_cmd:135` | janela cockpit (botão Resultados) | **SIM** | **OK (fix f14a8c3)** |
| `painel_cockpit.py:387` `_launcher_gui_cmd:369` | launcher técnico Tkinter | **SIM** | **OK (fix f14a8c3)** |
| `iniciar_multi.py:81,94` | suprema-agente / iniciar | **SIM** (`head` subcomando) | OK (já correto) |
| `iniciar_bot.py:207-224` `_spawn` | operar/emitir/capturar/alerta | **SIM** (`cmd=[exe, sub]`) | OK (já correto) |
| `iniciar_suprema.py:74` `_agent_cmd` | suprema-agente | **SIM** | OK |
| `iniciar_suprema.py:491,670` watcher/hud | `-m nvttracker.*` com `_find_python()` (python REAL) | **SIM** (não usa o exe) | OK |
| `iniciar_suprema_duo.py:127/144` agente | suprema-agente | **SIM** | OK |
| `iniciar_suprema_duo.py:171,185` watcher/hud | `-m nvttracker.*` com `_find_python()` (python REAL) | **SIM** | OK |
| **`iniciar_pppoker.py:93`** | **`[sys.executable, EMITTER]`** (`emitir_seats.py`) | **NÃO** | **❌ BUG (mesma classe)** |
| **`iniciar_pppoker.py:97→102`** | **`[sys.executable, AGENT, ...]`** (`pppoker_agente.py`) | **NÃO** | **❌ BUG (mesma classe)** |
| **`grade_runner.py:554→573/540`** | **`[sys.executable, 'registrar_armado.py', ...]`** | **NÃO** | **❌ BUG (mesma classe, gated)** |
| `guardiao.py:162,264` | `tasklist` / `powershell` (consulta) | n/a | OK (não relança Henrique) |

---

## 1. BOOT — `Henrique.exe` (sem argumento)

```
Henrique.exe                      [PROC raiz; dono da JANELA do COCKPIT]
 └─ nvtbot_main.main()  (sub='')  -> else -> _detecta_e_sobe()
     └─ iniciar_henrique.run_dashboard()        [:821]
         ├─ LauncherCore(python_exe=pythonw)     (in-process; sobe/derruba agentes)
         ├─ thread 'cockpit-bridge' (daemon)     [:836] -> core.poll_commands() por seg
         │     └─ CommandExecutor.acquire()      [:840] (lock de dono do portão)
         └─ open_window() -> painel_cockpit.app("NVT Henrique")   [WebView2/pywebview]
```

- **Nunca nasce armado** (`_detecta_e_sobe` docstring, D-INST-2/3): o arme é sempre deliberado pelo cockpit.
- **Dono da janela:** o processo raiz `Henrique.exe`. O bridge roda **na mesma** processo (thread daemon), não é processo separado.
- Se o cockpit não carregar no bundle → é DEFEITO DE ENTREGA declarado (erro alto), **nunca** troca silenciosa pelo painel legado.

---

## 2. DESPACHANTE — `Henrique.exe <subcomando>` (`nvtbot_main.py`)

Cada subcomando chama `modulo.main()` **no mesmo processo** recém-criado (um `Henrique.exe` por subcomando):

```
operar       -> operar_mesa.main          [agente PPPoker headless]
emitir       -> emitir_seats.main         [emissor protobuf headless]
capturar     -> capturar_maos.main        [headless]
alerta       -> alerta_ft.main            [headless]
iniciar      -> iniciar_bot.main          [launcher PPPoker COMPLETO -> §6b]
suprema      -> iniciar_suprema.main      [Wizard Tkinter -> §6c]
suprema-agente -> suprema_agente.main     [AGENTE Suprema headless, 1 hook]
suprema-duo  -> iniciar_suprema_duo.main  [launcher multi-conta -> §6a]
pppoker      -> iniciar_pppoker.main      [launcher emitter+agente -> §6d  ❌]
guardiao     -> guardiao.main             [vigia headless -> §7]
launcher-gui -> iniciar_henrique.run_gui  [Tkinter técnico]
cockpit      -> painel_cockpit.main(['--app'])  [janela leve app()]
multi        -> iniciar_multi.main        [sobe Suprema+PPPoker -> §6e]
painel       -> run_dashboard (legado = cockpit)
(else)       -> _detecta_e_sobe = COCKPIT  <-- alvo de todo .py mal-passado
```

---

## 3. COCKPIT (`painel_cockpit.py`) + 4. BRIDGE + 5. CICLO DE SESSÃO

O cockpit **não spawna agentes diretamente**. Ele:
- serve o SPA + API JSON (dado real) na janela WebView2;
- enfileira comandos em `logs/agent_cmd.json` (seq monotônico) e `logs/agent_pause.flag`;
- o **bridge** (`run_dashboard._bridge`, in-process na raiz) lê e executa via `LauncherCore.poll_commands()`.

Único `Popen` do cockpit: `_open_launcher_gui` [:387] (botão "launcher técnico") → **fix f14a8c3** (`_launcher_gui_cmd` → `[exe,'launcher-gui']`).

**Ciclo start/pause/resume/stop** (tudo pelo `LauncherCore` em `iniciar_henrique.py`):

```
START  (Iniciar Sessão)
  bridge -> poll_commands -> p/ cada plataforma marcada:
     build_cmd(python, armed) = [*_agent_head(exe, script), *extra, (--armed/--armar)]
        _agent_head frozen:
          suprema_agente.py      -> [exe, 'suprema-agente']    OK
          iniciar_suprema_duo.py -> [exe, 'suprema-duo']       OK   -> §6a
          iniciar_pppoker.py     -> [exe, 'pppoker']           OK   -> §6d  (⚠ filho quebra)
     + start_guardiao -> [exe, 'guardiao']                     OK   -> §7
     (+ start_runner da grade, in-process, DRY por default)    -> §8
PAUSE/RESUME   -> logs/agent_pause.flag (instantâneo; vence o RUNNING)
STOP (Parar)   -> stop_all: toca stop-files (suprema_stop.flag, suprema_duo_stop.flag,
                  suprema_stop_c<i>.flag) e/ou CTRL_BREAK -> agentes DESANEXAM o Frida limpo
```

- **Anti-duplo-start:** `CommandExecutor.acquire()` [:840] garante que só o DONO do portão executa — o launcher técnico aberto junto NÃO starta em dobro.
- **Baseline de seq** [:228]: comando VELHO (sessão anterior) nunca re-executa ao abrir o launcher.

---

## 6. ÁRVORES DOS AGENTES (2º nível — o que cada launcher spawna)

### 6a. `suprema-duo` (`iniciar_suprema_duo.py`) — SEGURO
```
[exe, suprema-duo]
 ├─ p/ cada conta i:  [exe,'suprema-agente'] (frozen OK, :127) ... --stop-file suprema_stop_c<i>.flag
 ├─ watcher:  [python REAL, -m nvttracker.cli nvt-watch ...]   (:171, _find_python = python real)
 └─ hud c<i>: [python REAL, -m nvttracker.viz.hud_overlay ...] (:185)
```
Dono: o processo `suprema-duo`. Agentes e HUD são headless (`NO_WINDOW`). Frozen OK.

### 6b. `iniciar` (`iniciar_bot.py`) — SEGURO
```
[exe, iniciar]
 └─ _spawn (frozen -> [exe, <sub>], :211): operar / emitir / capturar / alerta
```
Watchdog `NVT_PARENT_PID` desanexa Frida se o pai morrer. Frozen OK.

### 6c. `suprema` (`iniciar_suprema.py`) — SEGURO
```
[exe, suprema] -> Wizard (Tkinter, janela própria)
 ├─ captura: _agent_cmd -> [exe,'suprema-agente'] (frozen OK, :74)
 ├─ watcher/hud: [python REAL, -m nvttracker.*]   (:546,:561 via _find_python)
 └─ fallback headless (_fallback_headless) idem
```
`_ensure_no_console:278` re-exec usa **pythonw real**, e só dispara com console anexado (exe windowed não tem) → não é a classe do bug.

### 6d. `pppoker` (`iniciar_pppoker.py`) — ❌ **BUG REMANESCENTE (mesma classe)**
```
[exe, pppoker]  (cockpit->build_cmd OK ATÉ AQUI)
 ├─ :93  subprocess.Popen([sys.executable, EMITTER])          EMITTER = research/ppp_il2cpp/emitir_seats.py
 │        frozen -> [Henrique.exe, "...emitir_seats.py"]  -> despachante else -> ABRE COCKPIT  ❌
 └─ :97  cmd=[sys.executable, AGENT, "--live",...]            AGENT = pppoker_agente.py
   :102  subprocess.Popen(cmd)
          frozen -> [Henrique.exe, "...pppoker_agente.py",...] -> despachante else -> ABRE COCKPIT  ❌
```
**Sem nenhuma referência a `frozen` no arquivo.** Reachable frozen: `PLATFORMS["pppoker"]` (`iniciar_henrique.py:180`) usa `script="iniciar_pppoker.py"`, então "Iniciar Sessão" com PPPoker marcado leva exatamente aqui. Resultado no `.exe`: **2 cockpits-fantasma, emitter+agente NUNCA sobem, nenhum hook PPPoker**. Agrava: `pppoker_agente` **não tem subcomando** no `nvtbot_main` (só `emitir` existe, mas o código passa o PATH, não a palavra) — o conserto exige subcomando novo + hiddenimport.

### 6e. `multi` (`iniciar_multi.py`) — SEGURO
```
[exe, multi]
 ├─ suprema: [exe,'suprema-agente'] (frozen OK, :81)
 └─ pppoker: [exe,'iniciar']        (frozen OK, :94)  <-- usa o iniciar_bot (6b), NÃO o iniciar_pppoker
```
> Nota: `multi` sobe PPPoker pelo caminho SEGURO (`iniciar`); só o caminho do **cockpit/PLATFORMS** usa `iniciar_pppoker` (o quebrado).

### 7. `guardiao` (`guardiao.py`) — SEGURO
Headless. Só consulta `tasklist`/`powershell` (`:162`,`:264`) para detectar queda/AppHang; **não relança processos Henrique** (nenhum `Popen` de agente). Sem risco da classe.

### 8. RUNNER DA GRADE (`grade_runner.py`, in-process) — ❌ **BUG REMANESCENTE (gated)**
`LauncherCore.start_runner` roda a grade numa thread. DRY/SEM_EXECUTOR por default. Quando ARMADO explicitamente (`start_runner_armed_grade` / `--armar-grade`), o `entry()` real spawna:
```
grade_runner.py:554  cmd=[sys.executable, 'registrar_armado.py', '--hwnd',...]
           :573/540  _spawn(cmd) = subprocess.Popen(cmd)
   frozen -> [Henrique.exe, "registrar_armado.py", ...] -> despachante else -> ABRE COCKPIT  ❌
```
`registrar_armado` **não é subcomando** do `nvtbot_main`. Gated atrás do arme explícito da grade (play money), mas é a MESMA classe e está **fora** do conjunto auditado pelos 2 commits.

---

## Tabela DONO-DE-JANELA

| Janela / processo | Dono (quem a criou) | Como sobe | Visível? |
|---|---|---|---|
| **Cockpit (WebView2)** — tela principal | processo raiz `Henrique.exe` (sem arg) | `run_dashboard→painel_cockpit.app()` | sim |
| Cockpit leve `app()` — botão "📊 Resultados" | subcomando `cockpit` (spawn do launcher técnico, `iniciar_henrique:785`) | `[exe,'cockpit']` (fix f14a8c3) | sim |
| **Launcher técnico (Tkinter)** — botão "launcher técnico" | subcomando `launcher-gui` (spawn do cockpit, `painel_cockpit:387`) | `[exe,'launcher-gui']` (fix f14a8c3) | sim |
| **Wizard Suprema (Tkinter)** | subcomando `suprema` | `[exe,'suprema']` | sim |
| Agentes: `suprema_agente`, `operar_mesa`, `emitir_seats`, `pppoker_agente`, filhos do `iniciar_bot` | o launcher pai (duo/multi/bot/pppoker) ou o bridge | `Popen(..., CREATE_NO_WINDOW)` | **headless** |
| Guardião | bridge (`start_guardiao`) | `[exe,'guardiao']`, `NO_WINDOW` | headless |
| HUD overlay / watcher nvttracker | `suprema` / `suprema-duo` | `python REAL -m nvttracker.*` | overlay sobre o cliente |
| **Cockpit-fantasma** (indevido) | **qualquer `.py` mal-passado frozen** | `else`→`_detecta_e_sobe` | sim (indesejado) |

---

## Pontos de DUPLICAÇÃO / VAZAMENTO / TRAVA

**DUPLICAÇÃO (cockpit-fantasma, classe do bug) — ABERTOS:**
1. `iniciar_pppoker.py:93` — EMITTER `.py` frozen → cockpit. (ALTO: no caminho "Iniciar Sessão" com PPPoker.)
2. `iniciar_pppoker.py:97/102` — AGENT `.py` frozen → cockpit. (ALTO.)
3. `grade_runner.py:554` — `registrar_armado.py` frozen → cockpit. (MÉDIO: só com grade ARMADA.)

**DUPLICAÇÃO (clientes/hooks) — já protegidos:**
- `iniciar_pppoker._kill_stale_ppp_stacks` (:24), `iniciar_bot._cleanup_stale` (:166), `iniciar_suprema._cleanup_stale` (:513) matam órfãos antes de subir (anti stack duplicado / crash de 4 hooks).
- `CommandExecutor.acquire` (`iniciar_henrique:840`) evita start em dobro cockpit × launcher técnico.
- baseline de `seq` (`iniciar_henrique:228`) evita re-executar comando velho ao abrir.

**VAZAMENTO (hook Frida pendurado):**
- Mitigado por `NVT_PARENT_PID` (watchdog de pai desanexa) + stop-files/`CTRL_BREAK` no `stop_all`/`_shutdown`.
- Observação sobre a classe do bug: nos 3 pontos ❌ acima o agente/emitter **nem chega a anexar** (vira cockpit), então não deixam hook pendurado — o dano é **sessão que não sobe + janelas fantasma**, não leak de Frida. O leak real continua governado pelos watchdogs, intactos.

**TRAVA:**
- `iniciar_bot.py:171` `input("Enter para sair...")` se PPPoker não encontrado — pode **travar headless** (sem console) esperando stdin; frozen o `iniciar` é spawnado com `NO_WINDOW` → stdin ausente. Não é da classe do bug, mas é um ponto de trava potencial no caminho PPPoker-complete. (Pré-existente, fora do escopo dos 2 commits.)
- Guardião vigia AppHang dos clientes (mitiga trava do cliente).

---

## VEREDITO — revisão de `217673f` e `f14a8c3`

**O que cada commit fez (confirmado por `git show`):**
- `217673f`: criou `_agent_head` + `_SCRIPT_SUBCMD` em `iniciar_henrique` (plataformas + guardião emitem subcomando frozen), adicionou subcomandos `suprema-duo`/`pppoker`/`guardiao` ao `nvtbot_main`, ajustou o `.spec`. +4 testes.
- `f14a8c3`: fechou os 2 spawns restantes **dentro do conjunto auditado** — `painel_cockpit._open_launcher_gui` (`_launcher_gui_cmd`→`launcher-gui`) e `iniciar_henrique.run_gui`→janela cockpit (`_cockpit_window_cmd`→`cockpit`); +subcomandos `launcher-gui`/`cockpit`. +4 testes.

**Fecharam a classe? PARCIALMENTE.** Dentro do escopo que o próprio `f14a8c3` declara ter auditado — **`iniciar_henrique`, `painel_cockpit`, `nvtbot_main`, `iniciar_multi`** — **sim, todos os spawns frozen agora emitem subcomando** e os testes de regressão cobrem cada um. O sintoma reportado ao vivo (Iniciar Sessão abrindo vários cockpits via suprema-duo/pppoker/guardião HEAD) está corrigido no 1º nível.

**SOBRA (fora do conjunto auditado, mesma classe, NÃO coberto):**
- **`iniciar_pppoker.py:93` e `:97/102`** — 2º nível do fluxo PPPoker. O cockpit chega corretamente em `[exe,'pppoker']`, mas `iniciar_pppoker` spawna `emitir_seats.py` e `pppoker_agente.py` como `.py` **sem ramo frozen** → 2 cockpits-fantasma e nenhum hook. Reachable por "Iniciar Sessão" com PPPoker (`PLATFORMS["pppoker"]`).
- **`grade_runner.py:554`** — `registrar_armado.py` como `.py` sem ramo frozen → cockpit; atrás do arme explícito da grade.

**Causa-raiz do vazamento de escopo:** a auditoria estática de `f14a8c3` limitou-se a 4 arquivos (os de 1º nível). A classe é "qualquer `Popen([sys.executable, <algo>.py], ...)` alcançável frozen". Os launchers de 2º nível `iniciar_pppoker` e `grade_runner` (ambos tocados por último em `69cecef`/`4ccaa7f`, **antes** dos fixes) não entraram na varredura.

**Recomendação (sem implementar — somente leitura):**
1. `iniciar_pppoker`: espelhar `iniciar_bot._spawn`/`iniciar_multi` — ramo `frozen` emitindo `emitir` para o emitter e um **novo subcomando** (ex. `pppoker-agente`→`pppoker_agente.main`) + hiddenimport para o agente.
2. `grade_runner.entry`: ramo frozen com subcomando `registrar-armado` (+ import no despachante e no `.spec`).
3. Generalizar o teste de regressão para varrer **todos** os `subprocess.Popen` do repo que usam `sys.executable` e assertar que, frozen, `argv[1]` nunca termina em `.py`.
