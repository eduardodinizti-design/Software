"""LAUNCHER ÚNICO do HENRIQUE (Eduardo 25/11) — um ponto de entrada p/ jogar VÁRIAS plataformas
(Suprema + PPPoker, extensível a X-Poker) AO MESMO TEMPO sem briga de cursor.

UM botão sobe os agentes das plataformas HABILITADAS, cada um no SEU processo. A serialização do clique
físico é GLOBAL e automática: todos os agentes compartilham o MESMO árbitro de cursor —
  - entre PROCESSOS, pelo mutex nomeado de `click_arbiter` (o mesmo que a Suprema já usa);
  - dentro de cada processo (várias mesas), pelo portão FIFO de `cursor_arbiter`.
Resultado: só UM clique físico por vez; o cursor nunca é arrancado no meio de uma ação. Ver
`cursor_arbiter.py` p/ o desenho e `INTEGRACAO` no fim deste arquivo p/ como cada agente se liga.

Uso:
  python iniciar_henrique.py                      -> abre a GUI (ou cai no modo texto se não houver Tk)
  python iniciar_henrique.py --gui                -> força a GUI
  python iniciar_henrique.py --suprema --pppoker  -> CLI: sobe as duas (DRY — observa, não clica)
  python iniciar_henrique.py --suprema --armar    -> sobe a Suprema ARMADA (clica). Pare com Ctrl+C.
  python iniciar_henrique.py --status             -> lista plataformas conhecidas e sai

DRY por padrão (observa/decide/salva, NÃO clica). Só clica com --armar (CLI) ou o checkbox Armar (GUI).
"""
from __future__ import annotations

import os
import sys
import json
import time
import signal
import argparse
import subprocess

REPO = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(REPO, "logs")

# ---- padrão NVT Suprema.exe (R1 atalho no Desktop, R2 zero console) ----
NEW_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
NO_WINDOW = 0x08000000
DETACHED = 0x00000008
ICON_ICO = os.environ.get("NVT_ICON", r"C:\Users\tacao\NvtVoz\nvttracker\nvt.ico")


def _find_pythonw():
    """pythonw.exe (SEM console) p/ a GUI. Cai p/ python.exe se não achar."""
    if os.name == "nt":
        cand = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if os.path.exists(cand):
            return cand
        import shutil
        return shutil.which("pythonw.exe") or sys.executable
    return sys.executable


def _ensure_desktop_shortcut():
    """R1: cria/atualiza 'NVT Henrique.lnk' na Área de Trabalho -> pythonw + este script --dashboard
    (NOVA TELA INICIAL: abre o Dashboard/cockpit direto), com o nosso ícone. Idempotente, SEM console
    (powershell hidden). Mesmo mecanismo do iniciar_suprema. O launcher técnico clássico continua
    acessível por `--gui` e pelo botão do dashboard — o atalho só troca a tela que ABRE."""
    if os.name != "nt":
        return False
    try:
        target = _find_pythonw()
        args = '"%s" --dashboard' % os.path.abspath(__file__)
        icon = ICON_ICO if os.path.exists(ICON_ICO) else target

        def q(s):
            return str(s).replace("'", "''")

        ps = (
            "$ws=New-Object -ComObject WScript.Shell;"
            "$d=[Environment]::GetFolderPath('Desktop');"
            "$l=$ws.CreateShortcut((Join-Path $d 'NVT Henrique.lnk'));"
            "$l.TargetPath='%s';$l.Arguments='%s';$l.WorkingDirectory='%s';"
            "$l.IconLocation='%s';$l.WindowStyle=1;"
            "$l.Description='NVT Henrique - launcher unico (Suprema + PPPoker, um cursor)';"
            "$l.Save()"
        ) % (q(target), q(args), q(REPO), q(icon))
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
                        "-Command", ps], creationflags=NO_WINDOW,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25)
        return True
    except Exception:
        return False


def _ensure_no_console(mode="--dashboard"):
    """R2: ZERO CMD na GUI/Dashboard. Se há console attachado, re-executa sob pythonw.exe DETACHED
    (sem janela) e encerra esta instância. `mode` = a tela a reabrir (`--dashboard` nova tela inicial
    ou `--gui` launcher técnico), preservada no re-exec. Guard por env p/ não recursar."""
    if os.name != "nt" or os.environ.get("NVT_HENRIQUE_GUI") == "1":
        return
    try:
        import ctypes
        has_console = ctypes.windll.kernel32.GetConsoleWindow() != 0
    except Exception:
        has_console = False
    if not has_console:
        os.environ["NVT_HENRIQUE_GUI"] = "1"
        return
    env = dict(os.environ, NVT_HENRIQUE_GUI="1")
    try:
        subprocess.Popen([_find_pythonw(), os.path.abspath(__file__), mode], cwd=REPO, env=env,
                         creationflags=DETACHED | NO_WINDOW | NEW_GROUP, close_fds=True)
    except Exception:
        os.environ["NVT_HENRIQUE_GUI"] = "1"
        return
    os._exit(0)


# =============================================================================================
# ESPECIFICAÇÃO DAS PLATAFORMAS — cada uma sabe montar o comando do seu agente e seu arquivo de parada.
# Acrescentar X-Poker no futuro = mais uma entrada aqui (o árbitro de cursor já cobre N plataformas).
# =============================================================================================
class PlatformSpec:
    def __init__(self, key, nome, script, *, armar_flag, extra_args=(), stop_file=None,
                 process_group=True):
        self.key = key
        self.nome = nome
        self.script = script              # script do agente, relativo ao REPO
        self.armar_flag = armar_flag      # flag que ARMA o clique (ex.: "--armed" / "--armar")
        self.extra_args = list(extra_args)
        self.stop_file = stop_file        # arquivo-gatilho de parada limpa (ou None)
        self.process_group = process_group

    def build_cmd(self, python_exe, armed):
        cmd = [python_exe, os.path.join(REPO, self.script), *self.extra_args]
        if armed:
            cmd.append(self.armar_flag)
        return cmd


PLATFORMS = {
    "suprema": PlatformSpec(
        "suprema", "Suprema (1 conta)", "suprema_agente.py",
        armar_flag="--armed",
        stop_file=os.path.join(LOGS, "suprema_stop.flag"),
    ),
    # SUPREMA MULTI-CONTA (Eduardo 29/11): o iniciar_suprema_duo acha TODAS as instâncias abertas
    # (1 janela por conta) e sobe 1 agente por conta, árbitro de cursor serializando os cliques. DRY por
    # padrão (o checkbox Armar controla). Parada LIMPA pelo --stop-file (o duo toca o stop-file de cada
    # conta -> agentes desanexam o Frida). NÃO marcar junto com "Suprema (1 conta)" (conflito). O duo
    # também funciona com 1 conta só (sobe 1 agente). Ver nvt-suprema-duas-contas.
    "suprema_duo": PlatformSpec(
        "suprema_duo", "Suprema (2+ contas)", "iniciar_suprema_duo.py",
        armar_flag="--armed",
        extra_args=["--stop-file", os.path.join(LOGS, "suprema_duo_stop.flag")],
        stop_file=os.path.join(LOGS, "suprema_duo_stop.flag"),
    ),
    "pppoker": PlatformSpec(
        "pppoker", "PPPoker", "iniciar_pppoker.py",      # sobe EMITTER + AGENTE juntos
        armar_flag="--armar",
        extra_args=["--sizing"],                         # habilita RAISE/BET/SHOVE (só age quando ARMADO;
                                                         # em DRY não clica). 1ª calibração do painel ao vivo.
        stop_file=None,                                  # parada via CTRL_BREAK (derruba emitter+agente)
    ),
    # "xpoker": PlatformSpec("xpoker", "X-Poker", "xpoker_agente.py", armar_flag="--armar", ...),
}


# =============================================================================================
# F50 (Eduardo 18/12): AUTO-START DO COCKPIT = SOMENTE o caminho COMPLETO (suprema_duo).
# O 1-clique do cockpit (comandos 'start' e 'arm') sobe EXCLUSIVAMENTE o duo — o caminho que
# DESCOBRE as instâncias abertas e amarra 1 agente por janela (--pid/--hwnd/--base), e que
# funciona com 1 OU N contas. NUNCA sobe o agente "pelado" ("suprema" -> suprema_agente.py sem
# amarração) nem o pppoker pelo 1-clique: duplo-hook Frida no mesmo cliente = risco de crash
# (ver comentário em PLATFORMS["suprema_duo"]). 'suprema' e 'pppoker' seguem existindo SÓ no
# launcher técnico manual (--gui / CLI --suprema/--pppoker), que NÃO é tocado por esta frente.
# A topologia é DESCOBERTA pelo duo, não DECLARADA: os checkboxes de plataforma da "Operação do
# Dia" perdem efeito sobre o LANÇAMENTO (presets.platforms é ignorado na SELEÇÃO; o restante dos
# presets — financeiro/vilões/arm_grade — segue sendo lido).
_COCKPIT_AUTOSTART = ("suprema_duo",)


def _python_exe(prefer_windowless=False):
    """Interpretador p/ os subprocessos. pythonw (sem console) p/ GUI; python no CLI (mostra o log)."""
    if prefer_windowless and os.name == "nt":
        cand = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if os.path.exists(cand):
            return cand
    return sys.executable


# =============================================================================================
# NÚCLEO — sobe/derruba os agentes. `spawn`/`clock`/`sleep` são injetáveis p/ teste offline (sem abrir
# processo de verdade). Cada agente sobe no SEU processo; a arbitragem do cursor é compartilhada por
# fora (mutex nomeado), então o núcleo NÃO precisa injetar nada nos subprocessos.
# =============================================================================================
class LauncherCore:
    def __init__(self, *, platforms=None, spawn=None, spawn_watcher=None, python_exe=None,
                 clock=time.monotonic, sleep=time.sleep, log=print,
                 cmd_file=None, pause_flag=None):
        self._platforms = platforms if platforms is not None else PLATFORMS
        self._spawn = spawn if spawn is not None else self._default_spawn
        self._spawn_watcher = spawn_watcher if spawn_watcher is not None else self._default_spawn_watcher
        self._python = python_exe or _python_exe()
        self._clock = clock
        self._sleep = sleep
        self._log = log
        self._procs = {}                 # key -> handle do processo
        self._armed = {}                 # key -> bool (como foi iniciado)
        self._guardiao = None            # vigia (queda+travamento dos clientes); sobe junto, não é plataforma
        self._runner_thread = None       # RUNNER DA GRADE (in-process, DRY por default)
        self._runner_stop = None         # threading.Event p/ parada limpa do runner
        self._grade_armed = False        # RUNNER DA GRADE ARMADO? (flag explícito; default DRY)
        self._grade_path = os.path.join(LOGS, "grade.json")
        # PONTE do CONTROLE AO VIVO (item 3): lê os comandos que o cockpit enfileira e os executa.
        self._cmd_file = cmd_file or os.path.join(LOGS, "agent_cmd.json")
        self._pause_flag = pause_flag or os.path.join(LOGS, "agent_pause.flag")
        # BASELINE: adota o seq que já está no arquivo ao nascer -> um comando VELHO (sessão anterior)
        # NUNCA é re-executado ao abrir o launcher. Só seq ESTRITAMENTE maior é executado (idempotente).
        self._cmd_seq = self._read_cmd_seq()

    # ---- spawn real (Windows: grupo próprio p/ CTRL_BREAK de parada limpa) ----
    def _default_spawn(self, cmd):
        kwargs = {"cwd": REPO}
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        return subprocess.Popen(cmd, **kwargs)

    # ---- spawn do GUARDIÃO: stdout/stderr -> logs/guardiao.log (sob pythonw NÃO há console; print p/ None
    #      derrubaria o guardião — o redirect protege E deixa registro). Grupo próprio p/ CTRL_BREAK. ----
    def _default_spawn_watcher(self, cmd):
        kwargs = {"cwd": REPO}
        try:
            os.makedirs(LOGS, exist_ok=True)
            logf = open(os.path.join(LOGS, "guardiao.log"), "a", encoding="utf-8")
            logf.write("\n===== guardião start %s =====\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
            logf.flush()
            kwargs["stdout"] = logf
            kwargs["stderr"] = subprocess.STDOUT
        except Exception:
            pass
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | NO_WINDOW
        return subprocess.Popen(cmd, **kwargs)

    def guardiao_running(self):
        p = self._guardiao
        return p is not None and (getattr(p, "poll", lambda: 0)() is None)

    def start_guardiao(self):
        """Sobe o GUARDIÃO junto com a sessão (vigia PPPoker+Suprema: QUEDA e TRAVAMENTO/AppHang). Idempotente."""
        if self.guardiao_running():
            return self._guardiao
        cmd = [self._python, "-I", os.path.join(REPO, "guardiao.py")]
        try:
            self._guardiao = self._spawn_watcher(cmd)
            self._log("[HENRIQUE] guardião no ar (vigia queda+travamento; logs/guardiao.log).")
        except Exception as e:
            self._guardiao = None
            self._log("[HENRIQUE] guardião NÃO subiu (%s) -> seguimos sem vigia." % e)
        return self._guardiao

    def stop_guardiao(self, *, grace_s=4.0):
        p = self._guardiao
        if p is None:
            return
        self._signal_break(p)
        if not self._wait(p, grace_s):
            for meth in ("terminate", "kill"):
                fn = getattr(p, meth, None)
                if fn:
                    try:
                        fn()
                    except Exception:
                        pass
                    if self._wait(p, 2.0):
                        break
        self._guardiao = None
        self._log("[HENRIQUE] guardião parado.")

    # ---- RUNNER DA GRADE (item 4): executa a grade programada sozinho ----
    def runner_running(self):
        t = self._runner_thread
        return t is not None and getattr(t, "is_alive", lambda: False)()

    def start_runner(self, *, armed=False, bot_control=None, registrar=None):
        """Sobe o RUNNER DA GRADE numa thread (in-process; não precisa de HWND em DRY).
        DRY por DEFAULT: observa a grade e só LOGA "faria REGISTRO". Clique real de
        inscrição só com armed=True E um `registrar` real ligado (ver start_runner_armed_grade).
        Sem `registrar`, usa o dispatcher SEGURO `default_registrar` (SEM_EXECUTOR honesto):
        mesmo armed=True NÃO clica. NADA auto-arma: os callers de rotina (cockpit/GUI/CLI)
        chamam isto SEMPRE em DRY; armar o runner é passo EXPLÍCITO (start_runner_armed_grade).
        Best-effort/idempotente: um erro vira log, nunca derruba a sessão."""
        if self.runner_running():
            return self._runner_thread
        try:
            import threading as _th
            import grade_runner as _gr
            self._runner_stop = _th.Event()
            # registrar real SEGURO por default: dispatcher SEM primitivas vivas (SEM_EXECUTOR
            # honesto). Só o caminho ARMADO EXPLÍCITO injeta o registrar PPPoker real.
            if registrar is None:
                registrar = _gr.default_registrar(bot_control=bot_control, log=self._log)
                self._grade_armed = False
            self._runner_thread = _th.Thread(
                target=_gr.watch_grade, name="grade-runner", daemon=True,
                kwargs=dict(store_path=self._grade_path, armed=bool(armed),
                            registrar=registrar, bot_control=bot_control,
                            interval=20.0, stop=self._runner_stop, log=self._log))
            self._runner_thread.start()
            self._log("[HENRIQUE] runner da grade no ar (%s)."
                      % ("ARMADO (REGISTRA)" if (armed and self._grade_armed)
                         else "ARMADO porém SEM_EXECUTOR" if armed
                         else "DRY — só loga 'faria'"))
        except Exception as e:
            self._runner_thread = None
            self._runner_stop = None
            self._grade_armed = False
            self._log("[HENRIQUE] runner da grade NÃO subiu (%s) -> seguimos sem ele." % e)
        return self._runner_thread

    def _build_grade_registrar(self, bot_control):
        """Monta o registrar REAL da GRADE p/ PPPoker: COMPÕE `registrar_armado.py` via
        `make_pppoker_entry` + o `params_provider` da POLÍTICA (não reinventa nada). O
        financeiro do perfil do Eduardo vem por ENV (lido no acionamento, não hard-coded):
            NVT_BANKROLL_BI  -> banca em buy-ins (POLÍTICA §2.1)
            NVT_DAILY_BUDGET -> orçamento diário de inscrição (POLÍTICA §3.1)
            NVT_MAX_ENTRY    -> teto por inscrição (POLÍTICA §2.2)
            NVT_CURRENCY     -> moeda explícita (default play-money PPPoker)
        Qualquer financeiro em branco/inválido -> params None -> NAO_ENCONTRADO honesto
        (o runner NÃO clica às cegas). A janela de lobby é resolvida AO VIVO no acionamento."""
        import grade_runner as _gr

        def _envf(name):
            v = os.environ.get(name)
            if v in (None, ""):
                return None
            try:
                return float(v)
            except (TypeError, ValueError):
                return None

        provider = _gr.make_pppoker_params_provider(
            bankroll_bi=_envf("NVT_BANKROLL_BI"),
            daily_budget=_envf("NVT_DAILY_BUDGET"),
            max_entry=_envf("NVT_MAX_ENTRY"),
            currency=(os.environ.get("NVT_CURRENCY") or _gr.PPPOKER_PLAY_CURRENCY),
            log=self._log)
        entry = _gr.make_pppoker_entry(provider, arm=True, log=self._log)
        # SUPREMA (Eduardo 26/11): MESMO registrar_armado apontado p/ a janela da Suprema
        # (find_suprema_hwnd). OCR tunado no PPPoker -> validar ao vivo no lobby da Suprema.
        sup_provider = _gr.make_suprema_params_provider(
            bankroll_bi=_envf("NVT_BANKROLL_BI"),
            daily_budget=_envf("NVT_DAILY_BUDGET"),
            max_entry=_envf("NVT_MAX_ENTRY"),
            currency=(os.environ.get("NVT_CURRENCY") or _gr.SUPREMA_PLAY_CURRENCY),
            log=self._log)
        sup_entry = _gr.make_pppoker_entry(sup_provider, arm=True, log=self._log, label="Suprema")
        return _gr.PlatformRegistrar(bot_control=bot_control,
                                     entries={"PPPoker": entry, "Suprema": sup_entry}, log=self._log)

    def start_runner_armed_grade(self):
        """ARMA o RUNNER DA GRADE — passo EXPLÍCITO do Eduardo (play money), SEPARADO do
        Armar das plataformas. Sobe um BotControl RUNNING que respeita a PAUSA do cockpit
        (execution_allowed = RUNNING E sem agent_pause.flag; pausa é instantânea e vence) e
        injeta o registrar PPPoker REAL. Sem este caminho, o runner segue DRY/SEM_EXECUTOR
        (inalterado). Idempotente: se já há runner no ar, não sobe outro."""
        if self.runner_running():
            self._log("[HENRIQUE] runner já no ar -> não re-armo (pare e reinicie p/ trocar).")
            return self._runner_thread
        try:
            from bot_control import BotControl
            bc = BotControl()
            bc.resume()                 # PAUSED -> RUNNING (respeita o agent_pause.flag do cockpit)
            registrar = self._build_grade_registrar(bc)
            self._grade_armed = True
            self._log("[HENRIQUE] GRADE ARMADA (registro REAL PPPoker sob gate/pausa). "
                      "Financeiro por env NVT_BANKROLL_BI/NVT_DAILY_BUDGET/NVT_MAX_ENTRY.")
            return self.start_runner(armed=True, bot_control=bc, registrar=registrar)
        except Exception as e:
            self._grade_armed = False
            self._log("[HENRIQUE] NÃO consegui armar a grade (%s) -> caio p/ DRY seguro." % e)
            return self.start_runner(armed=False)

    def grade_armed(self):
        """True se o runner da grade está no ar E ARMADO (registra). Para o status do GUI/log."""
        return bool(self._grade_armed) and self.runner_running()

    def stop_runner(self, *, grace_s=3.0):
        if self._runner_stop is not None:
            try:
                self._runner_stop.set()
            except Exception:
                pass
        t = self._runner_thread
        if t is not None:
            try:
                t.join(timeout=grace_s)
            except Exception:
                pass
        self._runner_thread = None
        self._runner_stop = None
        self._grade_armed = False

    # ---- PONTE do controle ao vivo (cockpit -> launcher) ----
    def _read_cmd_seq(self):
        """Lê o seq corrente de agent_cmd.json (0 se ausente/ilegível). Best-effort, nunca lança."""
        try:
            with open(self._cmd_file, encoding="utf-8") as fh:
                cmd = json.load(fh)
            if isinstance(cmd, dict):
                return int(cmd.get("seq") or 0)
        except Exception:
            pass
        return 0

    def poll_commands(self):
        """Lê agent_cmd.json e executa o comando se o `seq` for NOVO (> o último executado). Idempotente
        por seq (nunca re-executa o mesmo), best-effort, NUNCA derruba o GUI. Devolve a ação executada
        (ou None). start = SEMPRE DRY (armar continua só pelo checkbox do launcher)."""
        try:
            with open(self._cmd_file, encoding="utf-8") as fh:
                cmd = json.load(fh)
        except Exception:
            return None
        if not isinstance(cmd, dict):
            return None
        try:
            seq = int(cmd.get("seq"))
        except (TypeError, ValueError):
            return None
        if seq <= self._cmd_seq:
            return None
        self._cmd_seq = seq
        return self._run_command(cmd.get("action"), cmd)

    def _read_day_presets(self):
        """Lê os PRESETS DO DIA que o Dashboard gravou (logs/day_presets.json). Tolerante: ausente/
        ilegível -> {}. São: financeiro (bankroll_bi/daily_budget/max_entry/currency), explorar vilões,
        plataformas habilitadas e armar-grade. Usados pelo comando 'arm' (Iniciar no Dashboard)."""
        path = os.path.join(LOGS, "day_presets.json")
        try:
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def _apply_day_env(self, presets):
        """Aplica os presets do dia no AMBIENTE deste processo ANTES de subir os agentes (os filhos
        herdam): financeiro da grade (NVT_BANKROLL_BI/NVT_DAILY_BUDGET/NVT_MAX_ENTRY/NVT_CURRENCY) e
        exploração de vilões (NVT_VILLAIN_STATS). Só seta o que veio preenchido (não inventa número)."""
        fin = {"bankroll_bi": "NVT_BANKROLL_BI", "daily_budget": "NVT_DAILY_BUDGET",
               "max_entry": "NVT_MAX_ENTRY", "currency": "NVT_CURRENCY"}
        for k, env in fin.items():
            v = presets.get(k)
            if v not in (None, ""):
                os.environ[env] = str(v)
        os.environ["NVT_VILLAIN_STATS"] = "armed" if presets.get("explore_villains") else "shadow"

    def _run_command(self, action, cmd=None):
        """Executa UM comando do cockpit/Dashboard. Best-effort: um erro vira log, nunca derruba a GUI.
        `cmd` é o dict completo (p/ o 'arm' ler presets/plataformas, se vierem embutidos)."""
        cmd = cmd or {}
        try:
            if action == "start":
                # SEMPRE DRY (armed=False): o 'start' simples do cockpit nunca ARMA (legado seguro).
                # F50: SÓ o caminho completo (suprema_duo) — nunca o agente pelado nem pppoker.
                self.start_many([k for k in _COCKPIT_AUTOSTART if k in self._platforms], armed=False)
                self.start_guardiao()
                self.start_runner()             # runner da grade SEMPRE DRY pelo cockpit
            elif action == "arm":
                # NOVA ROTINA (Eduardo 02/12): "Iniciar" no DASHBOARD = AUTONOMIA ARMADA. Lê os presets
                # do dia (financeiro/vilões/plataformas/armar-grade), aplica o env e sobe os agentes
                # ARMADOS + guardião + RUNNER DA GRADE ARMADO (registra/entra sozinho: time chip).
                presets = cmd.get("presets") if isinstance(cmd.get("presets"), dict) else self._read_day_presets()
                presets = presets or {}
                self._apply_day_env(presets)        # financeiro/vilões do dia -> env (filhos herdam)
                # F50: a SELEÇÃO de plataforma do cockpit é FIXA (_COCKPIT_AUTOSTART = só o duo).
                # presets.platforms (checkboxes da "Operação do Dia") é DELIBERADAMENTE ignorado aqui:
                # a topologia é descoberta pelo duo, não declarada -> nunca sobe pelado/pppoker pelo
                # 1-clique. Os demais presets (financeiro/vilões/arm_grade) seguem sendo lidos acima/abaixo.
                keys = [k for k in _COCKPIT_AUTOSTART if k in self._platforms]
                self.start_many(keys, armed=True)
                self.start_guardiao()
                if presets.get("arm_grade", True):
                    self.start_runner_armed_grade()   # grade ARMADA: registra/entra os programados
                else:
                    self.start_runner()
                self._log("[HENRIQUE] ARMADO pelo Dashboard: plataformas=%s armar_grade=%s vilões=%s."
                          % (keys, presets.get("arm_grade", True), bool(presets.get("explore_villains"))))
            elif action == "disarm":
                # DESARMAR AO VIVO (autorizado Eduardo 16/12): volta o Henrique p/ DRY SEM encerrar a
                # operação. 'armed' é flag de NASCIMENTO do agente (--armed), então desarmar = parar os
                # agentes/grade ARMADOS e re-subi-los em DRY (observa/decide/loga, NÃO clica). NÃO é pausa
                # (temporária, Retomar reclica): remove a AUTORIDADE de clique; rearmar exige o gesto 'arm'
                # deliberado (com confirmação). NADA auto-arma. No-op seguro se já está DRY/parado.
                running = [k for k in list(self._platforms) if self.is_running(k)]
                if not running and not self.runner_running():
                    self._log("[HENRIQUE] desarmar sem sessão armada no ar -> nada a fazer (já DRY).")
                else:
                    self.stop_all()
                    self._set_pause_flag(False)       # DRY já não clica -> pausa seria redundante
                    if running:
                        self.start_many(running, armed=False)
                    self.start_guardiao()
                    self.start_runner()               # runner volta DRY
                    self._log("[HENRIQUE] DESARMADO: Henrique voltou a observar/decidir/logar (DRY). "
                              "Rearmar só pelo gesto 'arm' (Armar, com confirmação).")
            elif action == "pause":
                self._set_pause_flag(True)
            elif action == "resume":
                self._set_pause_flag(False)
            elif action == "stop":
                self.stop_all()
            else:
                self._log("[HENRIQUE] comando desconhecido do cockpit: %r (ignoro)." % (action,))
                return None
            self._log("[HENRIQUE] comando do cockpit executado: %s." % action)
            return action
        except Exception as e:
            self._log("[HENRIQUE] comando '%s' falhou (%s) -> sigo de pé." % (action, e))
            return None

    def _set_pause_flag(self, on):
        """PAUSAR/RETOMAR ao vivo: cria/remove o flag que os agentes observam em execution_allowed().
        Pausado = observa/decide/loga mas NÃO clica (DRY temporário) — sem matar a sessão."""
        try:
            if on:
                os.makedirs(os.path.dirname(self._pause_flag), exist_ok=True)
                open(self._pause_flag, "w").close()
                self._log("[HENRIQUE] PAUSA ao vivo: agentes observam/decidem mas NÃO clicam.")
            elif os.path.exists(self._pause_flag):
                os.remove(self._pause_flag)
                self._log("[HENRIQUE] RETOMADO: cliques liberados (respeitando o Armar).")
        except OSError as e:
            self._log("[HENRIQUE] não consegui %s a pausa (%s)." % ("criar" if on else "remover", e))

    # ---- API ----
    def is_running(self, key):
        p = self._procs.get(key)
        if p is None:
            return False
        poll = getattr(p, "poll", None)
        return poll is None or poll() is None

    def start(self, key, *, armed=False):
        if key not in self._platforms:
            raise KeyError("plataforma desconhecida: %s" % key)
        if self.is_running(key):
            self._log("[HENRIQUE] %s já está rodando -> ignoro." % self._platforms[key].nome)
            return self._procs[key]
        spec = self._platforms[key]
        # limpa um stop-file velho p/ o agente não morrer ao nascer
        if spec.stop_file:
            try:
                os.makedirs(os.path.dirname(spec.stop_file), exist_ok=True)
                if os.path.exists(spec.stop_file):
                    os.remove(spec.stop_file)
            except OSError:
                pass
        cmd = spec.build_cmd(self._python, armed)
        self._log("[HENRIQUE] subindo %s %s: %s"
                  % (spec.nome, "ARMADO (CLICA)" if armed else "DRY (observa)", " ".join(cmd)))
        p = self._spawn(cmd)
        self._procs[key] = p
        self._armed[key] = armed
        return p

    def start_many(self, keys, *, armed=False):
        return {k: self.start(k, armed=armed) for k in keys}

    def stop(self, key, *, grace_s=6.0):
        """Parada LIMPA: cria o stop-file (Suprema desanexa o Frida), manda CTRL_BREAK ao grupo, espera
        `grace_s` e, se ainda vivo, encerra. Nunca deixa hook pendurado."""
        p = self._procs.get(key)
        if p is None:
            return
        spec = self._platforms[key]
        if spec.stop_file:
            try:
                open(spec.stop_file, "w").close()
            except OSError:
                pass
        self._signal_break(p)
        if not self._wait(p, grace_s):
            self._log("[HENRIQUE] %s não saiu em %.0fs -> encerro." % (spec.nome, grace_s))
            for meth in ("terminate", "kill"):
                fn = getattr(p, meth, None)
                if fn:
                    try:
                        fn()
                    except Exception:
                        pass
                    if self._wait(p, 2.0):
                        break
        self._procs.pop(key, None)
        self._armed.pop(key, None)
        self._log("[HENRIQUE] %s parado." % spec.nome)

    def stop_all(self, *, grace_s=6.0):
        """Parada LIMPA de TODAS em PARALELO: sinaliza TODAS primeiro (stop-file + CTRL_BREAK) -> cada uma
        desanexa o Frida CONCORRENTEMENTE; depois espera com um deadline ÚNICO (total ~= grace_s, NÃO a
        soma). Antes era em série (Suprema 6s + PPPoker 6s = até 12s de travada ao fechar o GUI)."""
        self.stop_runner()                                 # para o runner da grade (thread in-process)
        self.stop_guardiao()                               # PRIMEIRO: para o vigia p/ não alarmar no desligamento
        keys = [k for k in list(self._procs.keys()) if self._procs.get(k) is not None]
        for key in keys:                                   # 1) sinaliza TODAS primeiro (limpam em paralelo)
            spec = self._platforms[key]
            if spec.stop_file:
                try:
                    open(spec.stop_file, "w").close()
                except OSError:
                    pass
            self._signal_break(self._procs[key])
        deadline = self._clock() + grace_s                 # 2) espera concorrente (deadline compartilhado)
        for key in keys:
            p = self._procs.get(key)
            if p is None:
                continue
            spec = self._platforms[key]
            if not self._wait(p, max(0.2, deadline - self._clock())):
                self._log("[HENRIQUE] %s não saiu em %.0fs -> encerro." % (spec.nome, grace_s))
                for meth in ("terminate", "kill"):
                    fn = getattr(p, meth, None)
                    if fn:
                        try:
                            fn()
                        except Exception:
                            pass
                        if self._wait(p, 2.0):
                            break
            self._procs.pop(key, None)
            self._armed.pop(key, None)
            self._log("[HENRIQUE] %s parado." % spec.nome)

    def status(self):
        return {k: ("rodando" if self.is_running(k) else "parado") for k in self._platforms}

    # ---- helpers ----
    def _signal_break(self, p):
        pid = getattr(p, "pid", None)
        try:
            if os.name == "nt" and pid:
                os.kill(pid, signal.CTRL_BREAK_EVENT)   # grupo próprio -> vira KeyboardInterrupt no agente
            else:
                send = getattr(p, "send_signal", None)
                if send:
                    send(signal.SIGINT)
        except Exception:
            pass

    def _wait(self, p, timeout_s):
        wait = getattr(p, "wait", None)
        if wait is not None:
            try:
                wait(timeout=timeout_s)
                return True
            except TypeError:
                pass
            except Exception:
                return getattr(p, "poll", lambda: 0)() is not None
        deadline = self._clock() + timeout_s
        while self._clock() < deadline:
            if getattr(p, "poll", lambda: 0)() is not None:
                return True
            self._sleep(0.1)
        return getattr(p, "poll", lambda: None)() is not None


# =============================================================================================
# GUI (Tkinter) — checkbox por plataforma (habilitar), checkbox Armar, Iniciar/Parar, status.
# =============================================================================================
def run_gui(core=None):
    try:
        import tkinter as tk
        from tkinter import ttk
    except Exception as e:                       # sem Tk -> cai no texto
        print("[HENRIQUE] Tkinter indisponível (%s) -> use o modo CLI (--suprema/--pppoker)." % e)
        return 2

    core = core or LauncherCore(python_exe=_python_exe(prefer_windowless=True))
    # EXECUTOR ÚNICO de comandos (nova tela inicial): se o Dashboard já estiver aberto e dono do portão,
    # o launcher técnico NÃO re-executa os comandos enfileirados pelo cockpit (evita subir agentes em
    # dobro). Os botões diretos daqui (Iniciar/Parar/Armar) seguem agindo normalmente. Best-effort.
    try:
        from cmd_executor_lock import CommandExecutor
        _cmd_exec = CommandExecutor()
    except Exception:
        _cmd_exec = None
    BG, FG, GOLD, GREEN, RED = "#0e1512", "#eaf2ee", "#d4af37", "#2ecc71", "#e06c5a"
    root = tk.Tk()
    root.title("Henrique — Launcher único")
    root.configure(bg=BG)
    root.geometry("460x360")

    tk.Label(root, text="HENRIQUE", bg=BG, fg=GOLD,
             font=("Segoe UI", 20, "bold")).pack(pady=(14, 0))
    tk.Label(root, text="Um launcher, várias plataformas, um só cursor",
             bg=BG, fg=FG, font=("Segoe UI", 9)).pack()

    enable = {}
    frame = tk.Frame(root, bg=BG)
    frame.pack(pady=12)

    def _on_toggle(key):
        # DESMARCAR uma plataforma que está RODANDO -> PARA ela DE VERDADE (parada limpa). Antes a
        # checkbox só escolhia o que INICIAR da próxima vez, então o agente CONTINUAVA clicando mesmo
        # desmarcado (bug visto ao vivo 26/11). Re-marcar NÃO inicia sozinho -> use "Iniciar".
        if not enable[key].get() and core.is_running(key):
            try:
                root.title("Henrique — parando %s…" % core._platforms[key].nome)
                root.update()
            except Exception:
                pass
            core.stop(key)
            try:
                root.title("Henrique — Launcher único")
            except Exception:
                pass

    for key, spec in core._platforms.items():
        v = tk.BooleanVar(value=True)
        enable[key] = v
        tk.Checkbutton(frame, text=spec.nome, variable=v, command=lambda k=key: _on_toggle(k),
                       bg=BG, fg=FG, selectcolor="#16241d",
                       activebackground=BG, activeforeground=GOLD,
                       font=("Segoe UI", 12)).pack(anchor="w")

    armed_var = tk.BooleanVar(value=False)
    tk.Checkbutton(root, text="Armar (CLICA de verdade) — sem isto é DRY (observa)",
                   variable=armed_var, bg=BG, fg=RED, selectcolor="#16241d",
                   activebackground=BG, activeforeground=RED,
                   font=("Segoe UI", 10, "bold")).pack()

    # Armar a GRADE é um passo SEPARADO do Armar das plataformas: aqui o runner
    # REGISTRA sozinho os torneios programados (clube->Registrar->Entrar via registrar_armado).
    grade_armed_var = tk.BooleanVar(value=False)
    tk.Checkbutton(root, text="Armar Grade (REGISTRA torneios programados) — sem isto a grade é DRY",
                   variable=grade_armed_var, bg=BG, fg=RED, selectcolor="#16241d",
                   activebackground=BG, activeforeground=RED,
                   font=("Segoe UI", 10, "bold")).pack()

    # EXPLORAR VILÕES (Eduardo 30/11): liga NVT_VILLAIN_STATS=armed -> o cérebro EXPLORA vilões conhecidos
    # (>=30 mãos na DB) pré e pós-flop. Sem isto = shadow (stats só logam). Os filhos herdam o env.
    stats_var = tk.BooleanVar(value=False)
    tk.Checkbutton(root, text="Explorar vilões (stats ARMADOS) — só afeta vilão com ≥30 mãos na base",
                   variable=stats_var, bg=BG, fg=GOLD, selectcolor="#16241d",
                   activebackground=BG, activeforeground=GOLD,
                   font=("Segoe UI", 10, "bold")).pack()

    status = tk.Label(root, text="", bg=BG, fg=GREEN, font=("Consolas", 9), justify="left")
    status.pack(pady=8)

    def refresh():
        if _cmd_exec is None or _cmd_exec.acquire():
            core.poll_commands()                   # PONTE: executa comandos que o cockpit enfileirou
        st = core.status()
        linhas = ["%-10s %s" % (core._platforms[k].nome, v) for k, v in st.items()]
        linhas.append("%-10s %s" % ("Guardião", "vigiando" if core.guardiao_running() else "parado"))
        linhas.append("%-10s %s" % ("Grade",
                      ("ARMADA (registra)" if core.grade_armed()
                       else "rodando (DRY)" if core.runner_running() else "parado")))
        try:
            paused = os.path.exists(core._pause_flag)
        except Exception:
            paused = False
        linhas.append("%-10s %s" % ("Cliques", "PAUSADOS" if paused else "liberados"))
        status.config(text="\n".join(linhas))
        root.after(1000, refresh)

    def do_start():
        keys = [k for k, v in enable.items() if v.get()]
        if not keys:
            status.config(text="Marque ao menos uma plataforma.")
            return
        # EXPLORAR VILÕES: seta o env ANTES de subir -> os agentes (1 conta e duo) herdam. shadow = legado.
        os.environ['NVT_VILLAIN_STATS'] = 'armed' if stats_var.get() else 'shadow'
        core.start_many(keys, armed=armed_var.get())
        core.start_guardiao()                    # vigia queda+travamento dos clientes junto com a sessão
        if grade_armed_var.get():
            core.start_runner_armed_grade()      # GRADE ARMADA: registra torneios programados (gated/pausa)
        else:
            core.start_runner()                  # runner da grade (DRY: só loga 'faria REGISTRO')

    def do_stop():
        core.stop_all()

    def do_painel():
        # abre o COCKPIT numa JANELA NATIVA do app (painel_cockpit.py --app: pywebview/WebView2 mostrando o
        # MESMO SPA + API JSON do dado real, servido por um servidor local interno) — SEM navegador/aba, SEM
        # console. Visão Geral + Grade/agenda + Histórico + Carreira + Controle do Agente. Fallback interno:
        # se a webview não subir (WebView2 ausente), o próprio --app cai no navegador.
        try:
            pyw = _python_exe(prefer_windowless=True)
            flags = subprocess.CREATE_NO_WINDOW if (os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW")) else 0
            subprocess.Popen([pyw, os.path.join(REPO, "painel_cockpit.py"), "--app"],
                             cwd=REPO, creationflags=flags)
        except Exception as e:
            status.config(text="cockpit não abriu: %s" % e)

    btns = tk.Frame(root, bg=BG)
    btns.pack(pady=6)
    tk.Button(btns, text="Iniciar", command=do_start, bg=GREEN, fg="#0e1512",
              font=("Segoe UI", 11, "bold"), width=12).pack(side="left", padx=6)
    tk.Button(btns, text="Parar tudo", command=do_stop, bg=RED, fg="#0e1512",
              font=("Segoe UI", 11, "bold"), width=12).pack(side="left", padx=6)
    tk.Button(btns, text="📊 Resultados do dia", command=do_painel, bg=GOLD, fg="#0e1512",
              font=("Segoe UI", 11, "bold"), width=18).pack(side="left", padx=6)

    def on_close():
        # feedback visível: a parada desanexa o Frida (alguns segundos) — mostra "parando" em vez de
        # parecer travado, e força o repaint ANTES do stop_all bloquear a thread do GUI.
        try:
            root.title("NVT Henrique — parando (desanexando Frida)…")
            root.update()
        except Exception:
            pass
        core.stop_all()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    refresh()
    root.mainloop()
    return 0


# =============================================================================================
# DASHBOARD (nova tela inicial, Eduardo 02/12) — abre o COCKPIT como janela principal do app e roda,
# em BACKGROUND, o MESMO bridge do Controle do Agente (poll_commands). Assim o start/pause/resume/stop
# do cockpit continua funcionando SEM o Tkinter aberto. NÃO muda a lógica de controle (reusa o core);
# o launcher técnico (run_gui) segue intacto e acessível por --gui e pelo botão do dashboard.
# =============================================================================================
def run_dashboard(core=None, *, open_window=None, executor=None, bridge_interval=1.0,
                  stop_on_close=True):
    """Sobe o bridge de comandos (thread daemon) e abre a janela do Dashboard (bloqueia até fechar).
    `open_window`/`executor` são injetáveis p/ teste (sem abrir janela/mutex real). `stop_on_close`
    faz o teardown limpo (stop_all) do que o bridge subiu ao fechar a janela."""
    import threading
    core = core or LauncherCore(python_exe=_python_exe(prefer_windowless=True))
    if executor is None:
        try:
            from cmd_executor_lock import CommandExecutor
            executor = CommandExecutor()
        except Exception:
            executor = None
    stop = threading.Event()

    def _bridge():
        # PONTE: só o DONO do portão executa (evita start em dobro c/ o launcher técnico aberto).
        while not stop.is_set():
            try:
                if executor is None or executor.acquire():
                    core.poll_commands()
            except Exception:
                pass
            stop.wait(bridge_interval)

    t = threading.Thread(target=_bridge, name="cockpit-bridge", daemon=True)
    t.start()

    if open_window is None:
        def open_window():
            # JANELA NATIVA do cockpit (pywebview/WebView2) — SEM navegador/aba, SEM console; serve o
            # MESMO SPA + API JSON do dado real. Fallback interno p/ navegador se a webview não subir.
            import painel_cockpit
            painel_cockpit.app(title="NVT Henrique")

    try:
        open_window()                        # bloqueia até a janela do Dashboard fechar
    finally:
        stop.set()
        try:
            t.join(timeout=max(2.0, bridge_interval + 0.5))
        except Exception:
            pass
        if stop_on_close:
            try:
                core.stop_all()              # teardown limpo do que o bridge subiu (desanexa Frida)
            except Exception:
                pass
    return 0


# =============================================================================================
# CLI
# =============================================================================================
def main(argv=None):
    ap = argparse.ArgumentParser(description="Launcher único do Henrique (multi-plataforma, um cursor).")
    for key, spec in PLATFORMS.items():
        ap.add_argument("--%s" % key, action="store_true", help="habilita a plataforma %s" % spec.nome)
    ap.add_argument("--armar", action="store_true",
                    help="ARMA o clique em TODAS as plataformas habilitadas (sem isto = DRY).")
    ap.add_argument("--armar-grade", dest="armar_grade", action="store_true",
                    help="ARMA o RUNNER DA GRADE: registra os torneios programados sozinho "
                         "(clube->Registrar->Entrar). Passo EXPLÍCITO e separado do --armar. "
                         "Financeiro por env NVT_BANKROLL_BI/NVT_DAILY_BUDGET/NVT_MAX_ENTRY/NVT_CURRENCY. "
                         "Sem isto a grade segue DRY (só loga 'faria REGISTRO').")
    ap.add_argument("--dashboard", action="store_true",
                    help="abre o DASHBOARD (cockpit) como TELA PRINCIPAL + bridge do Controle do Agente. "
                         "É o DEFAULT ao abrir o app (atalho do Desktop) e quando não há argumentos.")
    ap.add_argument("--gui", action="store_true",
                    help="abre o LAUNCHER TÉCNICO clássico (Tkinter: checkboxes/Armar). Fica acessível "
                         "pelo botão do dashboard; é onde se ARMA o clique.")
    ap.add_argument("--no-shadow", dest="shadow", action="store_false",
                    help="DESLIGA o registro Shadow Mode (logs/shadow/decisoes.jsonl). Default LIGADO: "
                         "a instrumentação arma em TODA sessão, em Suprema e PPPoker. Kill-switch = "
                         "env NVT_SHADOW (ver shadow_mode.monitor_enabled); esta flag só o propaga aos agentes.")
    ap.add_argument("--status", action="store_true", help="lista as plataformas conhecidas e sai.")
    args = ap.parse_args(argv)

    # SHADOW MODE armado por PADRÃO em toda sessão: os agentes (Suprema/PPPoker) leem o kill-switch
    # NVT_SHADOW do ambiente que herdam deste launcher. --no-shadow propaga o DESLIGAMENTO; sem ela o
    # default grava (só é preciso agir p/ DESLIGAR, nunca p/ ligar).
    if not args.shadow:
        os.environ["NVT_SHADOW"] = "0"
        print("[HENRIQUE] Shadow Mode DESLIGADO (--no-shadow): agentes não gravarão decisoes.jsonl.")
    else:
        os.environ.setdefault("NVT_SHADOW", "1")   # explícito p/ os filhos; não sobrescreve um off já exportado
        print("[HENRIQUE] Shadow Mode ARMADO (padrão): Suprema + PPPoker gravam logs/shadow/decisoes.jsonl.")

    if args.status:
        for key, spec in PLATFORMS.items():
            print("%-10s script=%s armar=%s" % (spec.nome, spec.script, spec.armar_flag))
        return 0

    selected = [k for k in PLATFORMS if getattr(args, k)]
    if args.gui:                      # LAUNCHER TÉCNICO clássico (intacto; onde se ARMA)
        _ensure_no_console("--gui")   # R2: nunca CMD ao fundo (re-exec sob pythonw se preciso)
        _ensure_desktop_shortcut()    # R1: atalho na Área de Trabalho (padrão NVT Suprema)
        return run_gui()
    if args.dashboard or (not selected and not args.status):   # NOVA TELA INICIAL (default do app)
        _ensure_no_console("--dashboard")
        _ensure_desktop_shortcut()
        return run_dashboard()

    core = LauncherCore()
    core.start_many(selected, armed=args.armar)
    core.start_guardiao()                    # vigia queda+travamento dos clientes junto com a sessão
    if args.armar_grade:
        core.start_runner_armed_grade()      # GRADE ARMADA: registra torneios programados (gated/pausa)
    else:
        core.start_runner()                  # runner da grade (DRY: só loga 'faria REGISTRO')
    print("[HENRIQUE] %d plataforma(s) no ar (%s) + guardião + grade (%s). Ctrl+C p/ parada limpa de todas."
          % (len(selected), "ARMADO" if args.armar else "DRY",
             "ARMADA" if args.armar_grade else "DRY"))
    try:
        while any(core.is_running(k) for k in selected):
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[HENRIQUE] parando tudo...")
    finally:
        core.stop_all()
    return 0


# =============================================================================================
# INTEGRACAO — como o agente principal liga CADA agente ao árbitro de cursor (feito FORA deste arquivo;
# os agentes não são editados aqui). Ver cursor_arbiter.py.
#
#   SUPREMA (suprema_agente.py): JÁ arbitrado. O _click_worker envolve C.execute(...) em
#     `with click_lock(): ...` (click_arbiter), que é o MESMO mutex nomeado. Nada a fazer.
#     [Opcional] p/ ganhar também a fila FIFO in-process entre mesas, trocar
#       `from click_arbiter import click_lock, ClickBusy`  ->  usar `cursor_arbiter.cursor_turn`:
#       `with cursor_turn("SUPREMA"): res = C.execute(...)`  (captura CursorBusy no lugar de ClickBusy).
#
#   PPPOKER (pppoker_agente.py): liga injetando o ADAPTER ARBITRADO no build_live_execute, que já
#     aceita `adapter=`. No ponto onde hoje faz `execute = build_live_execute(hwnd, control=control,
#     enable_sizing=args.sizing)`, passar:
#       from cursor_input_win import WindowsCursorInput
#       from cursor_arbiter import make_arbitrated_adapter
#       adapter = make_arbitrated_adapter(WindowsCursorInput(), plataforma="PPPOKER")
#       execute = build_live_execute(hwnd, control=control, enable_sizing=args.sizing, adapter=adapter)
#     Assim todo move_to/click_once/drag do PPPoker (single-click E sizing) passa pelo árbitro global,
#     SEM editar ppp_execute/ppp_sizing.
# =============================================================================================
if __name__ == "__main__":
    raise SystemExit(main())
