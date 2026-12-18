"""LAUNCHER de 2+ CONTAS da Suprema (Eduardo 24/11): acha TODAS as instâncias do cliente (2 contas = 2
SupremaPoker.exe = 2 janelas) e sobe UM agente POR CONTA, cada um mirando seu --pid/--hwnd específicos.
O ÁRBITRO DE CLIQUE (click_arbiter) serializa o cursor físico entre os agentes -> não brigam pelo mouse.
Cada conta grava H2N/dump SEPARADO (base/c0, base/c1...). Só o 1º agente escuta hotkeys/overlay (os
extras sobem --no-hotkeys --no-overlay p/ não duplicar atalho global nem empilhar badges).

    python iniciar_suprema_duo.py [--mode icm --stage bubble]
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime

REPO = os.path.dirname(os.path.abspath(__file__))
NO_WINDOW = 0x08000000
TRACKER_ROOT = os.environ.get("NVT_TRACKER_ROOT", r"C:\Users\tacao\NvtVoz\nvttracker")


def _find_python():
    """Python REAL do sistema p/ subir o HUD/watcher (nvttracker) via `-m`. Sob o .exe compilado,
    sys.executable é o Cash.exe (frozen) e NÃO roda `-m modulo` -> o overlay nunca subia (bug: HUD
    não aparecia no build deployado, só rodando da fonte). Mesma convenção de iniciar_suprema._find_python."""
    exe = sys.executable
    if exe and "nvt tracker" not in exe.lower() and not getattr(sys, "frozen", False):
        if os.path.basename(exe).lower() == "pythonw.exe":
            cand = os.path.join(os.path.dirname(exe), "python.exe")
            if os.path.exists(cand):
                return cand
        return exe
    for n in ("python.exe", "python3.exe"):
        p = shutil.which(n)
        if p and "nvt tracker" not in p.lower():
            return p
    for pat in (os.path.expandvars(r"%LOCALAPPDATA%\Programs\Python\Python3*\python.exe"),
                r"C:\Program Files\Python3*\python.exe"):
        g = sorted(glob.glob(pat))
        if g:
            return g[-1]
    return exe or "python"


def _resolve_dsn():
    """DSN do banco de stats (p/ HUD + watcher). Env primeiro; senão via nvttracker. '' se indisponível."""
    if os.environ.get("NVT_DATABASE_URL"):
        return os.environ["NVT_DATABASE_URL"]
    try:
        sys.path.insert(0, TRACKER_ROOT)
        from nvttracker.viz.hud import resolve_dsn
        return resolve_dsn(None) or ""
    except Exception:
        return ""


def _live_member(dsn):
    """member_id do banco (p/ o watcher ingerir .txt). '' se indisponível."""
    m = os.environ.get("NVT_LIVE_MEMBER")
    if m:
        return m
    if not dsn:
        return ""
    try:
        import psycopg
        with psycopg.connect(dsn, connect_timeout=8) as c:
            r = c.execute("SELECT member_id FROM nvt_members WHERE db_user=current_user LIMIT 1").fetchone()
            return r[0] if r else ""
    except Exception:
        return ""


class _AgentRec:
    """Um agente amarrado a UMA janela/instância da Suprema (1 conta = 1 processo = 1 janela = 1 agente)."""
    __slots__ = ('pid', 'hwnd', 'slot', 'name', 'proc', 'child_stop')

    def __init__(self, pid, hwnd, slot, name, proc, child_stop):
        self.pid, self.hwnd, self.slot = pid, hwnd, slot
        self.name, self.proc, self.child_stop = name, proc, child_stop


# =============================================================================================
# F50 PASSO 2 (Eduardo 18/12): DESCOBERTA CONTÍNUA DE TOPOLOGIA no caminho duo.
# O duo não descobre a topologia só no start: um SUPERVISOR re-varre as instâncias abertas e concilia:
#   • JANELA NOVA depois do start  -> ganha UM agente amarrado a ela, nascendo DRY/PAUSED (regra 4 do
#     projeto: agente nasce PAUSED/DRY; ARMAR é gesto deliberado do Eduardo, NUNCA por flag). Ou seja,
#     mesmo que o duo tenha subido --armed, a janela que aparece DEPOIS NÃO herda o armar — nasce DRY.
#   • JANELA FECHADA -> libera SÓ o agente DAQUELA janela (toca o stop-file DELE -> ele desanexa o SEU
#     Frida), SEM tocar nos sobreviventes. INCIDENTE GlóriaDeuss: derrubar um co-hook de um processo que
#     AINDA tem agente vivo reverte o trampolim e crasha. No duo cada conta é um PROCESSO separado, então
#     liberar 1 agente = sinalizar SÓ o stop-file dele + encerrar SÓ o Popen dele; nenhum outro é tocado.
# `spawn`/`discover`/`open_fn`/`sleep`/`clock` são INJETÁVEIS p/ teste OFFLINE (eventos de janela simulados,
# sem processo vivo). O supervisor NUNCA faz teardown global num evento de fechar — só o agente da janela.
# =============================================================================================
class DuoSupervisor:
    def __init__(self, *, py, frozen, liveroot, rawdir, logdir, day, mode=None, stage=None,
                 stats_armed=False, spawn=None, discover=None, open_fn=None,
                 sleep=time.sleep, clock=time.time, log=print, grace_s=6.0):
        self.py, self.frozen = py, frozen
        self.liveroot, self.rawdir, self.logdir, self.day = liveroot, rawdir, logdir, day
        self.mode, self.stage, self.stats_armed = mode, stage, stats_armed
        self._spawn = spawn or self._default_spawn
        self._discover = discover or (lambda: _default_discover())
        self._open = open_fn or open
        self._sleep, self._clock, self.log, self.grace_s = sleep, clock, log, grace_s
        self.agents = {}            # pid -> _AgentRec (a topologia VIVA, keyed por processo/janela)
        self._used_slots = set()    # slots c%d em uso (base/H2N/stop-file por conta)

    # ---- spawn real: 1 log por slot; env herda NVT_PARENT_PID (+ stats armados, se for o caso) ----
    def _default_spawn(self, cmd, slot):
        lf = open(os.path.join(self.logdir, 'suprema_c%d.log' % slot), 'a', encoding='utf-8', errors='replace')
        cenv = dict(os.environ, NVT_PARENT_PID=str(os.getpid()))
        if self.stats_armed:
            cenv['NVT_VILLAIN_STATS'] = 'armed'
        return subprocess.Popen(cmd, cwd=REPO, stdout=lf, stderr=subprocess.STDOUT,
                                creationflags=NO_WINDOW, env=cenv)

    def _lowest_free_slot(self):
        s = 0
        while s in self._used_slots:
            s += 1
        return s

    def _alive(self, rec):
        poll = getattr(rec.proc, 'poll', None)
        return True if poll is None else (poll() is None)

    def any_alive(self):
        return any(self._alive(r) for r in self.agents.values())

    def _build_cmd(self, pid, hwnd, slot, armed):
        base = os.path.join(self.liveroot, 'c%d' % slot)
        hud = os.path.join(base, '_live_suprema')
        os.makedirs(hud, exist_ok=True)
        child_stop = os.path.join(self.logdir, 'suprema_stop_c%d.flag' % slot)
        try:                                     # limpa stop-file velho: o agente não morre ao nascer
            if os.path.exists(child_stop):
                os.remove(child_stop)
        except OSError:
            pass
        head = [self.py, 'suprema-agente'] if self.frozen else [self.py, '-I', '-u', 'suprema_agente.py']
        cmd = head + ['--pid', str(pid), '--hwnd', str(hwnd), '--base', base, '--hud-dir', hud,
                      '--tournament', 'suprema_c%d_%s' % (slot, self.day),
                      '--dump-raw', os.path.join(self.rawdir, 'suprema_c%d_%s.jsonl' % (slot, self.day)),
                      '--stop-file', child_stop]
        if armed:                                # SÓ o start deliberado arma; a descoberta contínua NUNCA
            cmd.append('--armed')
        if slot > 0:                             # extras: sem hotkeys/overlay (evita atalho duplo + badges)
            cmd += ['--no-hotkeys', '--no-overlay']
        if self.mode:
            cmd += ['--mode', self.mode]
        if self.stage:
            cmd += ['--stage', self.stage]
        return cmd, base, child_stop

    def spawn_agent(self, pid, hwnd, *, armed):
        """Sobe UM agente amarrado à janela (pid/hwnd). `armed` SÓ é True no lote inicial do start
        deliberado; a descoberta contínua (reconcile) chama SEMPRE com armed=False (nasce DRY/PAUSED)."""
        if pid in self.agents:
            return self.agents[pid]
        slot = self._lowest_free_slot()
        cmd, base, child_stop = self._build_cmd(pid, hwnd, slot, armed)
        proc = self._spawn(cmd, slot)
        rec = _AgentRec(pid, hwnd, slot, 'c%d(pid %s)' % (slot, pid), proc, child_stop)
        self.agents[pid] = rec
        self._used_slots.add(slot)
        self.log('[DUO] agente slot c%d: pid=%s hwnd=%s %s -> logs/suprema_c%d.log'
                 % (slot, pid, hwnd, 'ARMADO (CLICA)' if armed else 'DRY/PAUSED (nasce sem clicar)', slot))
        return rec

    def release_agent(self, pid):
        """Libera SÓ o agente DESTA janela (GlóriaDeuss-safe): toca o stop-file DELE -> desanexa o SEU
        Frida; espera a saída limpa; só então encerra, se preciso. NENHUM outro agente é sinalizado."""
        rec = self.agents.pop(pid, None)
        if rec is None:
            return
        try:
            self._open(rec.child_stop, 'w').close()      # SÓ o stop-file deste agente
        except OSError:
            pass
        deadline = self._clock() + self.grace_s
        while self._clock() < deadline and self._alive(rec):
            self._sleep(0.2)
        if self._alive(rec):
            try:
                rec.proc.terminate()                     # encerra SÓ o Popen deste agente
            except Exception:
                pass
        self._used_slots.discard(rec.slot)
        self.log('[DUO] - janela fechada pid=%s -> liberei SÓ o agente slot c%d (sobreviventes intactos).'
                 % (pid, rec.slot))

    def reconcile(self):
        """Uma passada de descoberta: compara a topologia VIVA (discover) com os agentes atuais.
        ABRIR (pid novo) -> agente DRY/PAUSED. FECHAR (pid sumiu) -> libera SÓ o agente dele.
        Devolve (abertos, fechados) p/ log/teste."""
        current = list(self._discover())
        cur = {pid: hwnd for pid, hwnd in current}
        abertos, fechados = [], []
        for pid, hwnd in current:                        # ABRIR: janela nova -> agente DRY/PAUSED
            if pid not in self.agents:
                self.spawn_agent(pid, hwnd, armed=False)  # regra 4: descoberta NUNCA arma
                abertos.append(pid)
        for pid in [p for p in list(self.agents) if p not in cur]:   # FECHAR: janela sumiu
            self.release_agent(pid)
            fechados.append(pid)
        return abertos, fechados

    def shutdown(self, *, grace_s=None):
        """Parada LIMPA de TODOS os agentes (toca cada stop-file -> desanexam o Frida em paralelo; espera;
        encerra quem sobrar). Usada no fim da sessão (stop-file do painel / Ctrl+C) — NÃO num evento de
        fechar janela (esse libera só o agente da janela, ver release_agent)."""
        grace = self.grace_s if grace_s is None else grace_s
        recs = list(self.agents.values())
        for rec in recs:
            try:
                self._open(rec.child_stop, 'w').close()
            except OSError:
                pass
        deadline = self._clock() + grace
        while self._clock() < deadline and any(self._alive(r) for r in recs):
            self._sleep(0.2)
        for rec in recs:
            if self._alive(rec):
                try:
                    rec.proc.terminate()
                except Exception:
                    pass
        self.agents.clear()
        self._used_slots.clear()


def _default_discover():
    """Topologia VIVA: [(pid, hwnd), ...] das instâncias abertas (lazy import p/ não exigir Windows no teste)."""
    from suprema_operar import find_suprema_instances
    return find_suprema_instances()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', default=None, choices=(None, 'chip_ev', 'icm', 'pko', 'pko_icm'))
    ap.add_argument('--stage', default=None, choices=(None, 'pre_itm', 'bubble', 'ft', 'mid'))
    ap.add_argument('--armed', action='store_true',
                    help='CLICA de verdade (sem isto = DRY: observa/decide/salva, NÃO clica). No painel '
                         'GUI quem controla é o checkbox Armar.')
    ap.add_argument('--stop-file', default=None,
                    help='arquivo-gatilho de parada LIMPA (o LauncherCore do painel cria): ao aparecer, '
                         'toca o stop-file de cada conta (agentes desanexam o Frida) e encerra.')
    ap.add_argument('--no-hud', action='store_true',
                    help='NÃO sobe o HUD overlay nem o watcher de stats (default: sobe se houver DSN).')
    ap.add_argument('--stats-armed', action='store_true',
                    help='ARMA os stats de vilão (NVT_VILLAIN_STATS=armed): o cérebro passa a EXPLORAR '
                         'vilões com >=30 mãos na DB (ruído é filtrado). Default: shadow (stats só logam).')
    args = ap.parse_args(argv if argv is not None else sys.argv[1:])

    from suprema_operar import find_suprema_instances
    insts = find_suprema_instances()
    print('[DUO] instâncias Suprema: %d -> %s' % (len(insts), insts), flush=True)
    if not insts:
        print('[DUO] nenhuma Suprema aberta. Abra as contas (1 janela por conta) e rode de novo.', flush=True)
        return

    py = sys.executable
    frozen = getattr(sys, 'frozen', False)
    liveroot = os.path.join(os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'), 'NvtTracker', 'live')
    rawdir = os.path.join(REPO, 'logs', 'suprema_raw')
    logdir = os.path.join(REPO, 'logs')
    os.makedirs(rawdir, exist_ok=True)
    os.makedirs(logdir, exist_ok=True)
    # STOP canônico do painel: se ninguém passou --stop-file, observa logs/suprema_duo_stop.flag (o
    # cockpit cria no Parar). APAGA um stale no início p/ não morrer ao nascer (armadilha de relaunch).
    if not args.stop_file:
        args.stop_file = os.path.join(logdir, 'suprema_duo_stop.flag')
    try:
        if os.path.exists(args.stop_file):
            os.remove(args.stop_file)
    except OSError:
        pass
    d = datetime.now().strftime('%Y-%m-%d')

    # SUPERVISOR da TOPOLOGIA (F50 passo 2): descobre dinamicamente janelas que aparecem/fecham DEPOIS do
    # start. O LOTE INICIAL honra o start deliberado (armed=args.armed); tudo que o supervisor descobrir
    # DEPOIS nasce DRY/PAUSED (regra 4) e um fechar libera SÓ o agente daquela janela (ver DuoSupervisor).
    sup = DuoSupervisor(py=py, frozen=frozen, liveroot=liveroot, rawdir=rawdir, logdir=logdir, day=d,
                        mode=args.mode, stage=args.stage, stats_armed=args.stats_armed,
                        discover=find_suprema_instances)
    for pid, hwnd in insts:
        sup.spawn_agent(pid, hwnd, armed=args.armed)   # lote inicial: --armed só se o start foi deliberado
        print('[DUO] subiu conta pid=%s hwnd=%s %s'
              % (pid, hwnd, 'ARMADO' if args.armed else 'DRY'), flush=True)

    # HUD + WATCHER (Eduardo 30/11, Fase 1): o launcher novo NÃO subia o renderizador do HUD -> as caixas
    # de stats não apareciam na Suprema (só o agente gravava os snapshots, ninguém os desenhava). Aqui sobe
    # 1 `nvttracker.viz.hud_overlay` POR CONTA (cada um lê o --hud-dir da sua janela) + o watcher que ingere
    # o .txt no banco (alimenta os stats dos vilões). FAIL-SAFE: sem DSN/tracker, PULA limpo e os agentes
    # seguem normais. NOTA: render multi-janela depende do overlay EXTERNO (nvttracker) distinguir as 2
    # janelas Suprema -> precisa de validação AO VIVO (pode exigir um flag de janela/pid no hud_overlay).
    aux = []                                     # [(nome, proc)] processos auxiliares (HUD/watcher)
    if not args.no_hud:
        dsn = _resolve_dsn()
        if not dsn:
            print('[DUO] HUD: sem DSN de stats -> NÃO subo o overlay (as caixas viriam vazias). '
                  'Defina NVT_DATABASE_URL (ou NVT_TRACKER_ROOT) p/ ligar.', flush=True)
        else:
            henv = dict(os.environ, NVT_DATABASE_URL=dsn,
                        PYTHONPATH=TRACKER_ROOT + os.pathsep + os.environ.get('PYTHONPATH', ''))
            member = _live_member(dsn)
            hud_py = _find_python()              # FIX: python REAL (o Cash.exe frozen não roda `-m modulo`)
            hud_log = open(os.path.join(logdir, 'suprema_hud.log'), 'a', encoding='utf-8', errors='replace')
            print('[DUO] HUD interpretador=%s -> log em logs/suprema_hud.log' % hud_py, flush=True)
            if member:                           # watcher ingere os .txt das contas no banco (stats)
                try:
                    w = subprocess.Popen(
                        [hud_py, '-u', '-m', 'nvttracker.cli', 'nvt-watch', liveroot, '--member', member,
                         '--poll', '1', '--debounce', '1', '--rescan', '8'],
                        cwd=TRACKER_ROOT, env=henv, creationflags=NO_WINDOW,
                        stdout=hud_log, stderr=subprocess.STDOUT)
                    aux.append(('watcher', w))
                    print('[DUO] watcher de stats no ar (membro %s, raiz %s).' % (member, liveroot), flush=True)
                except Exception as e:
                    print('[DUO] watcher NÃO subiu: %s' % e, flush=True)
            else:
                print('[DUO] watcher: sem membro -> .txt guardado, stats não ingeridos.', flush=True)
            for i, (pid_i, hwnd_i) in enumerate(insts):  # 1 overlay POR CONTA, ancorado NA janela da conta
                hud_i = os.path.join(liveroot, 'c%d' % i, '_live_suprema')
                try:
                    h = subprocess.Popen(
                        [hud_py, '-u', '-m', 'nvttracker.viz.hud_overlay', '--process', 'suprema',
                         '--layout', 'suprema', '--live-only', '--live-dir', hud_i,
                         '--hwnd', str(hwnd_i),   # FIX multi-janela: cada overlay mira a janela da SUA conta
                         '--minutes', '180', '--refresh', '3'],
                        cwd=TRACKER_ROOT, env=henv, creationflags=NO_WINDOW,
                        stdout=hud_log, stderr=subprocess.STDOUT)
                    aux.append(('hud_c%d' % i, h))
                    print('[DUO] HUD overlay conta %d -> hwnd=%s dir=%s' % (i, hwnd_i, hud_i), flush=True)
                except Exception as e:
                    print('[DUO] HUD conta %d NÃO subiu: %s' % (i, e), flush=True)

    print('[DUO] ÁRBITRO DE CLIQUE serializa o cursor entre as %d conta(s); o SUPERVISOR descobre janelas '
          'novas/fechadas AO VIVO (nova=DRY/PAUSED; fechada=libera só a dela). Ctrl+C encerra todas.'
          % len(sup.agents), flush=True)

    def _shutdown():
        """Parada LIMPA de TODOS os agentes (desanexam o Frida) + derruba HUD/watcher. Isto é o teardown
        de FIM DE SESSÃO (stop-file do painel / Ctrl+C) — NÃO o de um fechar de janela (esse libera só o
        agente da janela, ver DuoSupervisor.release_agent)."""
        sup.shutdown()
        for _an, _ap in aux:                     # derruba HUD overlay(s) + watcher junto
            try:
                _ap.terminate()
            except Exception:
                pass

    try:
        while sup.any_alive():
            if args.stop_file and os.path.exists(args.stop_file):   # painel pediu parada -> encerra limpo
                print('[DUO] stop-file recebido -> encerrando...', flush=True)
                break
            sup.reconcile()                      # DESCOBERTA CONTÍNUA: janela nova->agente DRY; sumida->libera só a dela
            time.sleep(1.0)
    except KeyboardInterrupt:
        print('[DUO] Ctrl+C -> encerrando...', flush=True)
    finally:
        _shutdown()
        print('[DUO] encerrado.', flush=True)


if __name__ == '__main__':
    main()
