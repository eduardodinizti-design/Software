"""AGENTE X-Poker — OBSERVADOR DRY (fiação offline, 11/12). Lê um ESTADO DE MESA (formato
estado_mesa.json), DECIDE pelo cérebro COMPARTILHADO (pppoker_replay -> protobuf_state -> ranges)
e LOGA a decisão em disco. NÃO clica, NÃO arma, NÃO captura ao vivo.

Esta é SÓ a FIAÇÃO da plataforma (rota/launcher/painel + observador DRY). A CAPTURA do X-Poker
(hook SSL_read -> WebSocket -> protobuf, via xpoker_ws/xpoker_proto) e o ADAPTADOR
(xpoker_state: protobuf X-Poker -> estado normalizado) são a ETAPA SEGUINTE, com o cliente aberto
e material gravado — ordem do Eduardo (11/12): "só a fiação offline; não inventar captura ao vivo
nem clique". Enquanto o adaptador não existir, este agente consome um estado JÁ no formato
estado_mesa.json (sintético ou, no futuro, emitido pelo adaptador), prova que a cadeia
estado->cérebro->decisão->LOG funciona, e JAMAIS executa um clique.

LEI do clone humano (>=3s decisão->clique) NÃO se aplica aqui: não há clique. Quando a execução
entrar (etapa viva), ela reusa human_timing como Suprema/PPPoker.

Uso:
  python xpoker_agente.py --once <estado.json>                      # decide 1 vez e loga (DRY)
  python xpoker_agente.py --live <estado.json> [--interval 1.0] [--seconds N]
"""
from __future__ import annotations

import argparse
import os
import sys
import time

# Cérebro COMPARTILHADO (o MESMO de Suprema/PPPoker). Reusado sem duplicar lógica de decisão.
from pppoker_replay import load_capture, decide_entry, format_line

_PLATAFORMA = "XPoker"


class _TeeStdout:
    """Espelha stdout/stderr p/ um arquivo de log em disco (o .exe empacotado engole o console).
    Best-effort: nunca derruba o agente."""

    def __init__(self, stream, fh):
        self._stream = stream
        self._fh = fh

    def write(self, s):
        try:
            self._stream.write(s)
        except Exception:
            pass
        try:
            self._fh.write(s)
            self._fh.flush()
        except Exception:
            pass

    def flush(self):
        for t in (self._stream, self._fh):
            try:
                t.flush()
            except Exception:
                pass


def _install_disk_log(live_path):
    """Instala o TEE do stdout/stderr p/ logs/xpoker_agente_<data>.log (ao lado do estado).
    Mesma matéria-prima do pppoker_agente: na próxima sessão viva dá p/ ver SE/QUANDO decidiu."""
    try:
        import datetime as _dt
        base = (os.path.dirname(os.path.abspath(live_path)) if live_path
                else os.path.join(os.getcwd(), "logs"))
        os.makedirs(base, exist_ok=True)
        fname = "xpoker_agente_%s.log" % _dt.date.today().isoformat()
        fh = open(os.path.join(base, fname), "a", encoding="utf-8")
        sys.stdout = _TeeStdout(sys.stdout, fh)
        sys.stderr = _TeeStdout(sys.stderr, fh)
        print("[xpoker-agente] === log aberto %s (DRY, sem clique) ==="
              % _dt.datetime.now().isoformat(timespec="seconds"), flush=True)
    except Exception:
        pass  # log em disco é best-effort; o agente segue


def _load_advisor():
    """Cérebro COMPARTILHADO. Mesmo carregador de Suprema/PPPoker (assistir_suprema.load_advisor)."""
    from assistir_suprema import load_advisor
    return load_advisor()


def _xpoker_line(d):
    """format_line do cérebro, com rótulo X-Poker (o prefixo [PPP ...] é só cosmético)."""
    line = format_line(d)
    return ("[XPoker" + line[4:]) if line.startswith("[PPP") else line


def observe_once(path, advisor, *, mode="chip_ev", stage="mid", log=print):
    """Lê o estado de `path`, DECIDE cada mesa pelo cérebro e LOGA. DRY — nunca clica.
    Devolve a lista de decisões (dicts). Tolerante: arquivo ausente/ilegível -> [] + log."""
    if not path or not os.path.exists(path):
        log("[xpoker-agente] estado ausente: %s (etapa viva pendente; nada a observar)" % path)
        return []
    try:
        entries = load_capture(path)
    except Exception as e:
        log("[xpoker-agente] falha ao ler estado %s: %s" % (path, e))
        return []
    out = []
    for table_key, entry in entries:
        d = decide_entry(table_key, entry, advisor, mode=mode, stage=stage)
        log(_xpoker_line(d))
        out.append(d)
    return out


def run_live(path, advisor, *, interval=1.0, seconds=None, mode="chip_ev", stage="mid",
             should_stop=None, log=print, clock=time.time, sleep=time.sleep):
    """Laço DRY: relê o estado e LOGA a decisão a cada `interval`s. Para quando `should_stop()`
    devolver True (ex.: stop-file do painel), após `seconds`, ou no Ctrl-C (se ambos None, roda
    até Ctrl-C). NUNCA clica — o X-Poker ainda não tem execução (etapa viva)."""
    t0 = clock()
    while True:
        observe_once(path, advisor, mode=mode, stage=stage, log=log)
        if should_stop is not None and should_stop():
            log("[xpoker-agente] parada limpa (stop-file).")
            return
        if seconds is not None and (clock() - t0) >= seconds:
            return
        try:
            sleep(interval)
        except KeyboardInterrupt:
            log("[xpoker-agente] parada limpa (Ctrl-C).")
            return


def main(argv=None):
    ap = argparse.ArgumentParser(description="Agente X-Poker — OBSERVADOR DRY (sem clique).")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--once", metavar="ESTADO", help="decide 1 vez sobre o estado e loga (DRY).")
    g.add_argument("--live", metavar="ESTADO", help="relê o estado em laço e loga (DRY).")
    ap.add_argument("--interval", type=float, default=1.0, help="intervalo do laço --live (s).")
    ap.add_argument("--seconds", type=float, default=None, help="encerra o --live após N s.")
    ap.add_argument("--mode", default="chip_ev")
    ap.add_argument("--stage", default="mid")
    # --armar é ACEITO (o painel/launcher pode mandar) porém RECUSADO: X-Poker não executa nesta
    # etapa. Mantém o contrato do launcher sem jamais permitir um clique acidental.
    ap.add_argument("--armar", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--sizing", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    live_path = args.once or args.live
    _install_disk_log(live_path)

    if args.armar:
        print("[xpoker-agente] --armar IGNORADO: execução do X-Poker é a ETAPA VIVA "
              "(ainda sem clique). Seguindo DRY.", flush=True)

    advisor = _load_advisor()

    if args.once:
        observe_once(args.once, advisor, mode=args.mode, stage=args.stage)
        return
    if args.live:
        run_live(args.live, advisor, interval=args.interval, seconds=args.seconds,
                 mode=args.mode, stage=args.stage)
        return
    # sem --once/--live: nada a observar (fiação sem fonte de estado ainda).
    print("[xpoker-agente] sem --once/--live: nada a observar (adaptador/captura = etapa viva).",
          flush=True)


if __name__ == "__main__":
    main()
