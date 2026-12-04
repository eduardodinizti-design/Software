"""GUARDIÃO de clientes de poker — DETECTA queda do PPPoker / Suprema e AVISA.

Pedido do Eduardo (20/11): "os aplicativos estão caindo muito; preciso saber se é
o nosso agente ou o próprio cliente, mitigar ao máximo, e ter uma estrutura pronta
que quando cair já IDENTIFIQUE e reaja na hora."

Decisão do Eduardo: **SÓ DETECTAR + ALARME** (não reabre o cliente sozinho).

O que este guardião faz, a cada ~2s:
  1) VIGIA os processos do cliente (PPPoker.exe, SupremaPoker.exe).
  2) Na transição vivo->sumiu (crash ou fechamento), confirma com debounce
     (N leituras seguidas ausentes) pra não disparar em falso.
  3) REGISTRA a queda com a ASSINATURA WER (módulo/exceção/offset do crash) em
     logs/crashes.jsonl — é a EVIDÊNCIA que, acumulada, prova se a culpa é da
     nossa injeção (módulo `unknown`/`0xc0000409`) ou do próprio cliente.
  4) DESANEXA o nosso stack Frida de forma LIMPA (CTRL_BREAK -> unload+detach),
     pra (a) evitar o fatal-error em cascata e (b) deixar o próximo start limpo.
     Opcional via --no-stand-down.
  5) TOCA ALARME (reusa o som audível do alerta_ft) pra você assumir e reabrir.

NUNCA reabre o cliente, nunca re-registra, nunca clica. Só detecta, registra e avisa.

Uso:
    python -I guardiao.py                 # vigia PPPoker + Suprema até Ctrl+C
    python -I guardiao.py --no-stand-down # não mexe no nosso stack ao detectar queda
    python -I guardiao.py --interval 1.5  # período de verificação (default 2.0s)
    python -I guardiao.py --test          # toca o alarme de crash e sai
    python -I guardiao.py --status        # imprime o que está vivo agora e sai
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

_HERE = os.path.dirname(os.path.abspath(__file__))
_LOGDIR = os.path.join(_HERE, "logs")
_CRASHLOG = os.path.join(_LOGDIR, "crashes.jsonl")
# Estado VIVO do PPPoker (emitter Frida reescreve): fonte de FT/ITM/queda por mesa (table.mtt).
_ESTADO_MESA = os.path.join(_LOGDIR, "estado_mesa.json")
_ESTADO_SUPREMA = os.path.join(_LOGDIR, "estado_suprema.json")

# Clientes vigiados: rótulo -> nomes de processo (lower). Fácil de estender.
CLIENTS: dict[str, tuple[str, ...]] = {
    "PPPoker": ("pppoker.exe",),
    "Suprema": ("supremapoker.exe",),
}

# Scripts do NOSSO stack a desanexar na queda (hosts Frida primeiro = CTRL_BREAK).
_FRIDA_HOSTS = ("emitir_seats", "capturar_maos")
_OTHER_BOT = ("operar_mesa", "alerta_ft", "painel.py")


# ---------------------------------------------------------------------------
# NÚCLEO PURO (sem I/O) — testável offline
# ---------------------------------------------------------------------------
@dataclass
class CrashEvent:
    client: str
    when: float                      # epoch seconds


@dataclass
class HangEvent:
    """TRAVOU: processo VIVO mas a janela parou de responder (AppHang). Não é queda de processo."""
    client: str
    when: float                      # epoch seconds


@dataclass
class ClientMonitor:
    """Detecta transições vivo->ausente (QUEDA) e vivo-porém-travado (HANG) por cliente, com debounce.

    Puro: você injeta o 'present' (rótulo->vivo?) e o 'hung' (rótulo->não-responde?) a cada tick; ele
    devolve os CrashEvent / HangEvent confirmados. Não dispara para cliente que nunca apareceu (evita
    alarme antes de o jogo abrir) nem em ausências/travadas momentâneas (debounce).
    """
    confirm_ticks: int = 2           # leituras ausentes seguidas p/ confirmar QUEDA
    hang_confirm_ticks: int = 3      # leituras "não responde" seguidas p/ confirmar TRAVAMENTO
    _seen: set[str] = field(default_factory=set)      # já esteve vivo alguma vez
    _alive: set[str] = field(default_factory=set)     # vivo no último estado estável
    _absent_streak: dict[str, int] = field(default_factory=dict)
    _hung_streak: dict[str, int] = field(default_factory=dict)
    _hung_reported: set[str] = field(default_factory=set)   # já avisamos ESTE episódio de travada

    def update(self, present: dict[str, bool], now: float | None = None) -> list[CrashEvent]:
        now = time.time() if now is None else now
        events: list[CrashEvent] = []
        for client, is_present in present.items():
            if is_present:
                self._seen.add(client)
                self._alive.add(client)
                self._absent_streak[client] = 0
                continue
            # ausente agora
            if client not in self._seen or client not in self._alive:
                # nunca apareceu, ou já tínhamos contabilizado a queda
                self._absent_streak[client] = 0
                continue
            streak = self._absent_streak.get(client, 0) + 1
            self._absent_streak[client] = streak
            if streak >= self.confirm_ticks:
                self._alive.discard(client)          # queda confirmada (uma vez)
                self._absent_streak[client] = 0
                events.append(CrashEvent(client=client, when=now))
        return events

    def update_hang(self, hung: dict[str, bool], now: float | None = None) -> list[HangEvent]:
        """Confirma TRAVAMENTO (janela não responde) com debounce. Só p/ cliente VIVO; reporta UMA vez
        por episódio (rearma quando a janela volta a responder). 'hung' já deve ser present AND not-respond."""
        now = time.time() if now is None else now
        events: list[HangEvent] = []
        for client, is_hung in hung.items():
            if not is_hung:
                self._hung_streak[client] = 0
                self._hung_reported.discard(client)   # recuperou -> pode avisar de novo no futuro
                continue
            if client not in self._seen or client not in self._alive:
                continue                              # nunca apareceu / já caiu (crash trata)
            if client in self._hung_reported:
                continue                              # já avisamos este episódio de travada
            streak = self._hung_streak.get(client, 0) + 1
            self._hung_streak[client] = streak
            if streak >= self.hang_confirm_ticks:
                self._hung_reported.add(client)
                self._hung_streak[client] = 0
                events.append(HangEvent(client=client, when=now))
        return events


# ---------------------------------------------------------------------------
# Camada Windows (I/O) — tudo guardado p/ não quebrar em teste/Linux
# ---------------------------------------------------------------------------
def list_running() -> set[str]:
    """Nomes de processo vivos (lower). psutil; fallback tasklist."""
    try:
        import psutil
    except Exception:
        psutil = None
    names: set[str] = set()
    if psutil is not None:
        for p in psutil.process_iter(["name"]):
            try:
                n = (p.info.get("name") or "").lower()
                if n:
                    names.add(n)
            except Exception:
                continue
        return names
    # fallback sem psutil
    try:
        import subprocess
        out = subprocess.check_output(["tasklist", "/fo", "csv", "/nh"],
                                      stderr=subprocess.DEVNULL).decode("latin-1", "replace")
        for line in out.splitlines():
            if line.startswith('"'):
                names.add(line.split('","')[0].strip('"').lower())
    except Exception:
        pass
    return names


def present_map() -> dict[str, bool]:
    """Para cada cliente, True se ALGUM dos seus processos está vivo agora."""
    running = list_running()
    return {label: any(proc in running for proc in procs)
            for label, procs in CLIENTS.items()}


def _pids_for(procnames: tuple[str, ...]) -> set[int]:
    """PIDs vivos cujo nome (lower) está em procnames."""
    pids: set[int] = set()
    try:
        import psutil
    except Exception:
        return pids
    for p in psutil.process_iter(["pid", "name"]):
        try:
            if (p.info.get("name") or "").lower() in procnames:
                pids.add(p.info["pid"])
        except Exception:
            continue
    return pids


def _hung_windows_for(pids: set[int], timeout_ms: int = 5000) -> bool | None:
    """True se TODAS as janelas top-level VISÍVEIS (com título) desses PIDs estão TRAVADAS; False se ao
    menos uma responde; None se não há janela julgável (não dá p/ afirmar -> não alarma). Win32/ctypes.
    'Travada' = SendMessageTimeout(WM_NULL, SMTO_ABORTIFHUNG) estoura -> é o mesmo critério do Gerenciador
    de Tarefas p/ 'Não Responde'. Responsiva retorna em <1ms; só gasta o timeout quando REALMENTE travada."""
    if sys.platform != "win32" or not pids:
        return None
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        hwnds: list[int] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _enum(hwnd, _lparam):
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                pid = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value in pids and user32.GetWindowTextLengthW(hwnd) > 0:
                    hwnds.append(hwnd)
            except Exception:
                pass
            return True

        user32.EnumWindows(_enum, 0)
        if not hwnds:
            return None                               # sem janela com título -> não julga (não alarma)
        SMTO_ABORTIFHUNG, SMTO_BLOCK, WM_NULL = 0x0002, 0x0001, 0x0000
        res = ctypes.c_size_t(0)
        all_hung = True
        for h in hwnds:
            ok = user32.SendMessageTimeoutW(h, WM_NULL, 0, 0, SMTO_ABORTIFHUNG | SMTO_BLOCK,
                                            int(timeout_ms), ctypes.byref(res))
            if ok != 0:
                all_hung = False                      # ESTA janela respondeu -> cliente não está travado
                break
        return all_hung
    except Exception:
        return None                                   # erro na checagem -> nunca alarma em falso


def hung_map(timeout_ms: int = 5000) -> dict[str, bool]:
    """Para cada cliente VIVO, True se ele está TRAVADO (todas as janelas não respondem). Ausente ou
    não-julgável -> False (não alarma). Só tem efeito no Windows."""
    out: dict[str, bool] = {}
    for label, procs in CLIENTS.items():
        pids = _pids_for(procs)
        verdict = _hung_windows_for(pids, timeout_ms=timeout_ms) if pids else None
        out[label] = bool(verdict)                    # None/False -> False
    return out


def read_last_wer(exe_name: str, within_seconds: int = 120) -> dict | None:
    """Lê do Event Viewer (Application Error) a falha MAIS RECENTE do exe dado e
    devolve a assinatura (módulo/exceção/offset). Só Windows; None se nada."""
    if sys.platform != "win32":
        return None
    import subprocess
    ps = (
        "$ErrorActionPreference='SilentlyContinue';"
        "$ev=Get-WinEvent -FilterHashtable @{LogName='Application';"
        "ProviderName='Application Error';StartTime=(Get-Date).AddSeconds(-%d)}|"
        "Where-Object{$_.Message -match '%s'}|Sort-Object TimeCreated -Descending|"
        "Select-Object -First 1;"
        "if($ev){$ev.Message}"
    ) % (int(within_seconds), exe_name.replace(".", "\\."))
    try:
        out = subprocess.check_output(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                                      stderr=subprocess.DEVNULL, timeout=20).decode("latin-1", "replace")
    except Exception:
        return None
    msg = out.strip()
    if not msg:
        return None
    return _parse_wer(msg)


def _parse_wer(msg: str) -> dict:
    import re
    def g(*pats):
        for p in pats:
            m = re.search(p, msg)
            if m:
                return m.group(1).strip()
        return ""
    return {
        "app": g(r"Nome do aplicativo com falha:\s*([^\r\n,]+)", r"Faulting application name:\s*([^\r\n,]+)"),
        "modulo": g(r"Nome do m[oó]dulo com falha:\s*([^\r\n,]+)", r"Faulting module name:\s*([^\r\n,]+)"),
        "excecao": g(r"C[oó]digo de exce[cç][aã]o:\s*([^\r\n]+)", r"Exception code:\s*([^\r\n]+)"),
        "offset": g(r"Deslocamento de falha:\s*([^\r\n]+)", r"Fault offset:\s*([^\r\n]+)"),
    }


def classify(wer: dict | None) -> str:
    """Palpite de culpa a partir da assinatura (heurística — a prova vem do acúmulo)."""
    if not wer:
        return "sem_registro_wer (travou/fechado/encerrado — não gerou falha clássica)"
    mod = (wer.get("modulo") or "").lower()
    exc = (wer.get("excecao") or "").lower()
    if mod in ("unknown", "") or "0xc0000409" in exc:
        return "SUSPEITA_INJECAO_OU_JIT (módulo sem DLL / fail-fast — pode ser nossa injeção OU o JIT do Unity)"
    if "ntdll" in mod:
        return "corrupcao_de_heap (ntdll) — memória corrompida no processo"
    return "falha_no_cliente (módulo próprio: %s)" % mod


def stand_down_bot_stack(log=print) -> list[int]:
    """Desanexa o NOSSO stack de forma limpa (NÃO toca no cliente). Hosts Frida
    recebem CTRL_BREAK -> unload()+detach(); o resto leva terminate. Replica a
    disciplina do iniciar_bot._shutdown pra uso standalone."""
    killed: list[int] = []
    try:
        import psutil
    except Exception:
        log("[guardiao] psutil ausente: não desanexo o stack (só aviso).")
        return killed
    import signal
    brk = getattr(signal, "CTRL_BREAK_EVENT", None)
    me = os.getpid()
    targets = []
    for p in list(psutil.process_iter(["pid", "cmdline"])):
        try:
            if p.info["pid"] == me:
                continue
            cmd = " ".join(p.info.get("cmdline") or [])
            if cmd and any(s in cmd for s in (_FRIDA_HOSTS + _OTHER_BOT)):
                targets.append((p, cmd))
        except Exception:
            continue
    # 1) hosts Frida: CTRL_BREAK (detach limpo)
    for p, cmd in targets:
        is_frida = any(s in cmd for s in _FRIDA_HOSTS)
        try:
            if is_frida and brk is not None:
                os.kill(p.info["pid"], brk)
            else:
                p.terminate()
            killed.append(p.info["pid"])
        except Exception:
            try:
                p.terminate()
            except Exception:
                pass
    if killed:
        time.sleep(2.0)                           # tempo p/ unload()+detach()
        for p, _ in targets:
            try:
                if p.is_running():
                    p.kill()
            except Exception:
                pass
        log("[guardiao] stack desanexado/encerrado LIMPO: %s" % killed)
    return killed


def _alarme():
    """Som de CRASH/TRAVAMENTO (grave repetido, bem distinto dos demais). Crash e hang usam ESTE mesmo
    som (decisão do Eduardo). Centralizado em alarmes.alarme_crash (que reproduz nota por nota o som
    histórico); fallbacks locais preservados caso alarmes/alerta_ft não carreguem."""
    try:
        import alarmes  # type: ignore
        alarmes.alarme_crash()
        return
    except Exception:
        pass
    try:
        sys.path.insert(0, os.path.join(_HERE, "research", "ppp_il2cpp"))
        from alerta_ft import _beeps  # type: ignore
        _beeps([(300, 120), (300, 120), (300, 220)], repeticoes=3, pausa=0.25)
    except Exception:
        try:
            import winsound
            for _ in range(3):
                winsound.MessageBeep(-1); time.sleep(0.3)
        except Exception:
            for _ in range(3):
                sys.stdout.write("\a"); sys.stdout.flush(); time.sleep(0.3)


def log_crash(ev, wer: dict | None, verdict: str, tipo: str = "crash") -> None:
    rec = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "cliente": ev.client,
        "tipo": tipo,                    # 'crash' (processo sumiu) | 'hang' (travou, processo vivo)
        "wer": wer,
        "veredito": verdict,
    }
    try:
        os.makedirs(_LOGDIR, exist_ok=True)
        with open(_CRASHLOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# CLI / loop
# ---------------------------------------------------------------------------
def _handle_crash(ev: CrashEvent, stand_down: bool, log=print) -> None:
    exe = CLIENTS[ev.client][0]
    log("\n" + "!" * 62)
    log("[GUARDIÃO] QUEDA detectada: %s  (%s)" % (ev.client, datetime.now().strftime("%H:%M:%S")))
    wer = read_last_wer(exe)
    verdict = classify(wer)
    if wer:
        log("  WER: app=%s modulo=%s excecao=%s offset=%s"
            % (wer.get("app"), wer.get("modulo"), wer.get("excecao"), wer.get("offset")))
    log("  Veredito: %s" % verdict)
    log_crash(ev, wer, verdict)
    log("  registrado em logs/crashes.jsonl")
    if stand_down:
        stand_down_bot_stack(log=log)
    log("  >>> REABRA o %s na mão. (o guardião NÃO reabre sozinho) <<<" % ev.client)
    log("!" * 62 + "\n")
    _alarme()


def _handle_hang(ev: HangEvent, log=print) -> None:
    log("\n" + "!" * 62)
    log("[GUARDIÃO] TRAVOU (não respondendo): %s  (%s)" % (ev.client, datetime.now().strftime("%H:%M:%S")))
    log("  o processo está VIVO, mas a janela parou de responder (AppHang) — não é queda de processo.")
    log_crash(ev, None, "TRAVOU (não respondendo) — AppHang; processo vivo, janela não responde", tipo="hang")
    log("  registrado em logs/crashes.jsonl (tipo=hang)")
    log("  >>> o %s travou. Feche e reabra na mão. (o guardião NÃO reabre sozinho) <<<" % ev.client)
    log("!" * 62 + "\n")
    _alarme()


def _ler_estado_mesa(path: str = _ESTADO_MESA) -> dict:
    """Lê o estado_mesa.json vivo (escrito pelo emitter do PPPoker). Tolerante: {} se ausente/ilegível
    (arquivo meio-escrito num tick não pode derrubar a vigilância de crash)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _snap_todas(alarmes) -> dict:
    """Snapshot COMBINADO p/ o AlarmeWatcher: PPPoker (estado_mesa.json) + Suprema (arquivos POR CONTA
    estado_suprema_<pid>.json via snapshot_suprema_multi). Os tids da Suprema levam prefixo 'sup:<pid>:'
    p/ nunca colidir entre contas nem com o PPPoker — fim do grito de QUEDA/ITM do duo (clobber). Best-effort."""
    snap = alarmes.snapshot_de_estado_mesa(_ler_estado_mesa())
    try:
        snap.update(alarmes.snapshot_suprema_multi(_LOGDIR))
    except Exception:
        pass
    return snap


_ROTULO_ALARME = {"ft": "🏆 MESA FINAL", "itm": "💰 ITM (no dinheiro / bolha estourou)",
                  "queda": "⬇️ QUEDA DE TORNEIO (bust / mesa fechou)"}


def _handle_alarme_mtt(ev, log=print) -> None:
    """Dispara o som distinto do evento de torneio (FT/ITM/queda). NUNCA lança (não pode interferir
    na vigilância de crash)."""
    try:
        import alarmes  # type: ignore
        rotulo = _ROTULO_ALARME.get(ev.kind, ev.kind)
        log("[GUARDIÃO] %s  (torneio %s, %s)" % (rotulo, ev.tid, datetime.now().strftime("%H:%M:%S")))
        alarmes.disparar(ev.kind, background=True)    # não trava o laço de 2s
    except Exception:
        pass


def run(interval: float = 2.0, stand_down: bool = True, check_hang: bool = True,
        alarmes_mtt: bool = True, log=print) -> None:
    mon = ClientMonitor(confirm_ticks=2)
    aw = None
    if alarmes_mtt:                                   # watcher de FT/ITM/queda (lê o estado vivo; best-effort)
        try:
            import alarmes  # type: ignore
            aw = alarmes.AlarmeWatcher()
            aw.update(_snap_todas(alarmes))           # arma no estado atual (PPPoker+Suprema; sem disparar passado)
        except Exception:
            aw = None
    log("[guardiao] vigiando: %s  (intervalo %.1fs, stand-down=%s, hang=%s, alarmes_mtt=%s). Ctrl+C para sair."
        % (", ".join(CLIENTS), interval, stand_down, check_hang, bool(aw is not None)))
    # estado inicial
    pm = present_map()
    mon.update(pm)
    log("[guardiao] agora vivo: %s" % ", ".join(c for c, v in pm.items() if v) or "(nenhum)")
    try:
        while True:
            time.sleep(interval)
            for ev in mon.update(present_map()):
                _handle_crash(ev, stand_down, log=log)
            if check_hang:                            # TRAVAMENTO: processo vivo mas janela não responde
                for ev in mon.update_hang(hung_map()):
                    _handle_hang(ev, log=log)
            if aw is not None:                        # FT / ITM / QUEDA (PPPoker estado_mesa + Suprema estado_suprema)
                try:
                    import alarmes  # type: ignore
                    for ev in aw.update(_snap_todas(alarmes)):
                        _handle_alarme_mtt(ev, log=log)
                except Exception:
                    pass
    except KeyboardInterrupt:
        log("\n[guardiao] encerrado.")


def main(argv=None):
    p = argparse.ArgumentParser(description="Guardião de clientes de poker (detecta queda e avisa).")
    p.add_argument("--interval", type=float, default=2.0, help="período de verificação (s)")
    p.add_argument("--no-stand-down", dest="stand_down", action="store_false",
                   help="NÃO desanexa o nosso stack Frida ao detectar a queda")
    p.add_argument("--no-hang", dest="check_hang", action="store_false",
                   help="NÃO detecta travamento (janela não responde); só queda de processo")
    p.add_argument("--no-alarmes-mtt", dest="alarmes_mtt", action="store_false",
                   help="NÃO toca FT/ITM/queda a partir do estado_mesa.json (só crash/hang)")
    p.add_argument("--test", action="store_true", help="toca o alarme de crash e sai")
    p.add_argument("--status", action="store_true", help="imprime o que está vivo/travado agora e sai")
    args = p.parse_args(argv)
    if args.test:
        print("[guardiao] tocando alarme de crash de teste...")
        _alarme()
        return 0
    if args.status:
        pm = present_map()
        hm = hung_map()
        for c, v in pm.items():
            estado = "ausente" if not v else ("TRAVADO (não responde)" if hm.get(c) else "VIVO")
            print("  %-10s %s" % (c, estado))
        return 0
    run(interval=args.interval, stand_down=args.stand_down, check_hang=args.check_hang,
        alarmes_mtt=args.alarmes_mtt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
