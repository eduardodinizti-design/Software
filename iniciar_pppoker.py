"""ENTRADA ÚNICA do PPPoker p/ o launcher do Henrique: sobe o EMITTER (protobuf Frida -> estado) + o
AGENTE (decide/clica), auto-detectando a instância PPPoker. --armar faz o agente CLICAR (cursor em
curva, arbitrado). Parada limpa via CTRL_BREAK (KeyboardInterrupt) -> derruba emitter + agente.

Usado pelo iniciar_henrique (launcher único) como o "script" da plataforma PPPoker — assim o launcher
sobe PPPoker e Suprema juntos, e o árbitro de cursor (mutex nomeado) serializa os cliques das duas.
"""
from __future__ import annotations

import os
import sys
import time
import signal
import argparse
import subprocess

REPO = os.path.dirname(os.path.abspath(__file__))
EMITTER = os.path.join(REPO, "research", "ppp_il2cpp", "emitir_seats.py")
AGENT = os.path.join(REPO, "pppoker_agente.py")
LIVE = os.path.join(REPO, "logs", "estado_mesa.json")   # P-2: ancorado em REPO (não no CWD)
NEW_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)


def _kill_stale_ppp_stacks(log=print):
    """Mata AGENTES e LAUNCHERS PPPoker já rodando antes de subir um novo — evita o acúmulo de stacks
    duplicados que, com 4 agentes armados + 4 hooks Frida no MESMO cliente, TRAVOU o PPPoker 26/11
    [[nvt-rotina-limpar-antes-de-iniciar]]. NÃO mata o emitter direto (matar o host Frida no osso deixa
    hooks IL2CPP pendurados -> crash): o ClientLock do emitir_seats já barra um 2º hook, e fechar o
    cliente encerra os emitters via 'detached'. Também fica o watchdog de parent (NVT_PARENT_PID) p/ o
    emitter desanexar limpo quando ESTE launcher morrer. Devolve quantos matou."""
    try:
        import psutil
    except Exception:
        log("[PPPoker] psutil ausente -> não limpo órfãos (cuidado com duplicatas).")
        return 0
    me = os.getpid()
    alvos = ("pppoker_agente.py", "iniciar_pppoker.py")
    mortos = 0
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            if p.info["pid"] == me:
                continue
            if "python" not in (p.info["name"] or "").lower():
                continue
            cmd = " ".join(p.info["cmdline"] or [])
            if any(a in cmd for a in alvos):
                p.kill()
                mortos += 1
                log("[PPPoker] limpei stack antigo pid=%s" % p.info["pid"])
        except Exception:
            pass
    if mortos:
        time.sleep(0.5)      # deixa o SO liberar antes de subir o novo
    return mortos


def _pppoker_pid_hwnd():
    """(pid, hwnd) da 1ª janela PPPoker, ou (None, None). Usa o discover já validado."""
    try:
        import ctypes
        import ctypes.wintypes as wt
        import operar_mesa
        wins = operar_mesa.discover_pppoker().get("windows", [])
        if not wins:
            return None, None
        hwnd = wins[0]["hwnd"]
        pid = wt.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value), int(hwnd)
    except Exception:
        return None, None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sobe EMITTER + AGENTE do PPPoker (entrada do launcher).")
    ap.add_argument("--armar", action="store_true", help="o agente CLICA de verdade (senão DRY).")
    ap.add_argument("--sizing", action="store_true", help="(com --armar) também clica RAISE/BET.")
    ap.add_argument("--no-addon", action="store_true",
                    help="DESLIGA o vigia de ADD-ON de torneio (LIGADO por padrão no launcher). "
                         "Também desligável por env NVT_PPP_NO_ADDON=1. O AGENTE mantém o gating: "
                         "o vigia só AGE com --armar (--addon + armado + execution_allowed).")
    ap.add_argument("--emitter-wait", type=float, default=4.0, help="s p/ o emitter anexar antes do agente.")
    args = ap.parse_args(argv)

    pid, hwnd = _pppoker_pid_hwnd()
    if pid is None:
        print("[PPPoker] nenhuma janela PPPoker aberta -> nada a subir.")
        return 1
    print("[PPPoker] instância pid=%s hwnd=%s | %s" % (pid, hwnd, "ARMADO" if args.armar else "DRY"))
    _kill_stale_ppp_stacks()                     # LIMPA órfãos ANTES de subir (anti-duplicação do crash)
    # NVT_PARENT_PID = este launcher: o emitter (watchdog _parent_gone) desanexa LIMPO se eu morrer de
    # qualquer jeito (kill/fechar GUI), sem deixar hook Frida pendurado -> sem fatal error no PPPoker.
    env = dict(os.environ, NVT_PPP_PID=str(pid), NVT_PARENT_PID=str(os.getpid()))
    procs = []
    try:
        # 1) EMITTER (protobuf -> logs/estado_mesa.json + tiles.json)
        procs.append(subprocess.Popen([sys.executable, EMITTER], cwd=REPO, env=env,
                                      creationflags=NEW_GROUP))
        time.sleep(max(0.0, args.emitter_wait))          # deixa anexar e escrever o 1º estado
        # 2) AGENTE (lê o estado, decide, clica se armado)
        cmd = [sys.executable, AGENT, "--live", LIVE, "--hwnd", str(hwnd)]
        if args.armar:
            cmd.append("--armar")
        if args.sizing:
            cmd.append("--sizing")
        # ADD-ON de torneio: LIGADO por padrão no caminho do launcher (rotina da casa) -> repassa
        # --addon ao agente. O AGENTE mantém o gating: o vigia (addon_runner) só sobe com --armar
        # (execute is not None) e os cliques seguem gated por execution_allowed. Desligável por
        # --no-addon ou env NVT_PPP_NO_ADDON=1. [[G-C8]] [[nvt-rotina-addon-torneio]]
        if not (args.no_addon or os.environ.get("NVT_PPP_NO_ADDON") == "1"):
            cmd.append("--addon")
        agent = subprocess.Popen(cmd, cwd=REPO, env=env, creationflags=NEW_GROUP)
        procs.append(agent)
        while agent.poll() is None:                       # vive enquanto o agente viver
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[PPPoker] parando emitter + agente...")
    finally:
        for p in procs:                                   # parada limpa (CTRL_BREAK -> desanexa Frida)
            try:
                p.send_signal(signal.CTRL_BREAK_EVENT)
            except Exception:
                pass
        for p in procs:
            try:
                p.wait(timeout=6)
            except Exception:
                try:
                    p.terminate()
                except Exception:
                    pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
