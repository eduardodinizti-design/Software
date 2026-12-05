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
    procs = []                                   # [(name, proc, child_stop_file)]

    for i, (pid, hwnd) in enumerate(insts):
        base = os.path.join(liveroot, 'c%d' % i)
        hud = os.path.join(base, '_live_suprema')
        os.makedirs(hud, exist_ok=True)
        child_stop = os.path.join(logdir, 'suprema_stop_c%d.flag' % i)
        try:                                     # limpa stop-file velho: o agente não morre ao nascer
            if os.path.exists(child_stop):
                os.remove(child_stop)
        except OSError:
            pass
        head = [py, 'suprema-agente'] if frozen else [py, '-I', '-u', 'suprema_agente.py']
        cmd = head + ['--pid', str(pid), '--hwnd', str(hwnd), '--base', base, '--hud-dir', hud,
                      '--tournament', 'suprema_c%d_%s' % (i, d),
                      '--dump-raw', os.path.join(rawdir, 'suprema_c%d_%s.jsonl' % (i, d)),
                      '--stop-file', child_stop]
        if args.armed:                           # DRY por padrão; só clica com --armed (ou o checkbox Armar)
            cmd.append('--armed')
        if i > 0:                                # extras: sem hotkeys/overlay (evita atalho duplo + badges)
            cmd += ['--no-hotkeys', '--no-overlay']
        if args.mode:
            cmd += ['--mode', args.mode]
        if args.stage:
            cmd += ['--stage', args.stage]
        lf = open(os.path.join(logdir, 'suprema_c%d.log' % i), 'a', encoding='utf-8', errors='replace')
        _cenv = dict(os.environ, NVT_PARENT_PID=str(os.getpid()))
        if args.stats_armed:                     # ARMA os stats de vilão nos agentes (senão = shadow)
            _cenv['NVT_VILLAIN_STATS'] = 'armed'
        p = subprocess.Popen(cmd, cwd=REPO, stdout=lf, stderr=subprocess.STDOUT, creationflags=NO_WINDOW,
                             env=_cenv)
        procs.append(('c%d(pid %s)' % (i, pid), p, child_stop))
        print('[DUO] subiu conta %d: pid=%s hwnd=%s %s -> logs/suprema_c%d.log'
              % (i, pid, hwnd, 'ARMADO' if args.armed else 'DRY', i), flush=True)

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

    print('[DUO] ÁRBITRO DE CLIQUE serializa o cursor entre as %d conta(s). Ctrl+C encerra todas.'
          % len(procs), flush=True)

    def _shutdown():
        """Parada LIMPA: toca o stop-file de CADA conta (os agentes desanexam o Frida), espera, e encerra
        quem sobrar. Nunca deixa hook pendurado (o p.terminate seco não deixa o Frida sair limpo)."""
        for _name, _p, csf in procs:
            try:
                open(csf, 'w').close()
            except OSError:
                pass
        t_end = time.time() + 6.0
        while time.time() < t_end and any(pp.poll() is None for _n, pp, _c in procs):
            time.sleep(0.2)
        for _name, pp, _c in procs:
            if pp.poll() is None:
                try:
                    pp.terminate()
                except Exception:
                    pass
        for _an, _ap in aux:                     # derruba HUD overlay(s) + watcher junto
            try:
                _ap.terminate()
            except Exception:
                pass

    try:
        while any(pp.poll() is None for _n, pp, _c in procs):
            if args.stop_file and os.path.exists(args.stop_file):   # painel pediu parada -> encerra limpo
                print('[DUO] stop-file recebido -> encerrando...', flush=True)
                break
            time.sleep(1.0)
    except KeyboardInterrupt:
        print('[DUO] Ctrl+C -> encerrando...', flush=True)
    finally:
        _shutdown()
        print('[DUO] encerrado.', flush=True)


if __name__ == '__main__':
    main()
