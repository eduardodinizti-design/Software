"""ENTRADA ÚNICA do X-Poker p/ o launcher do Henrique — ESQUELETO DRY (fiação offline, 11/12).

Diferente do PPPoker (que sobe EMITTER Frida + AGENTE), o X-Poker ainda NÃO tem captura ao vivo:
o hook SSL_read->WebSocket->protobuf e o ADAPTADOR (xpoker_state) são a ETAPA SEGUINTE, com o
cliente aberto e material gravado (ordem Eduardo 11/12: "só a fiação offline"). Aqui o launcher só
sobe o OBSERVADOR DRY (xpoker_agente) sobre um estado já no formato estado_mesa.json — reusa o
cérebro COMPARTILHADO, LOGA a decisão em disco e JAMAIS clica. --armar é aceito porém RECUSADO
(X-Poker não executa nesta etapa).

Usado pelo iniciar_henrique como "script" da plataforma 'xpoker' (frozen -> subcomando 'xpoker').
Parada limpa: --stop-file (o painel toca o arquivo) ou CTRL_BREAK/Ctrl-C.
"""
from __future__ import annotations

import os
import argparse

REPO = os.path.dirname(os.path.abspath(__file__))
DEFAULT_LIVE = os.path.join(REPO, "logs", "estado_mesa_xpoker.json")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Launcher X-Poker — OBSERVADOR DRY (sem clique).")
    ap.add_argument("--live", default=DEFAULT_LIVE, help="estado de mesa a observar (DRY).")
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--seconds", type=float, default=None)
    ap.add_argument("--armar", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--sizing", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--stop-file", dest="stop_file", default=None, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    import xpoker_agente
    xpoker_agente._install_disk_log(args.live)
    if args.armar:
        print("[iniciar-xpoker] --armar IGNORADO: X-Poker não executa nesta etapa (DRY).", flush=True)
    print("[iniciar-xpoker] observador DRY sobre %s (parada: stop-file/Ctrl-C)." % args.live,
          flush=True)

    stop = None
    if args.stop_file:
        _sf = args.stop_file
        stop = lambda: os.path.exists(_sf)  # noqa: E731 — predicado simples de parada limpa

    advisor = xpoker_agente._load_advisor()
    try:
        xpoker_agente.run_live(args.live, advisor, interval=args.interval, seconds=args.seconds,
                               should_stop=stop)
    except KeyboardInterrupt:
        print("[iniciar-xpoker] parada limpa (Ctrl-C).", flush=True)


if __name__ == "__main__":
    main()
