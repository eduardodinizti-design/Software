"""CAPTURADOR de material do X-POKER ao vivo — READ-ONLY (nenhum clique).

Liga o hook WSARecv (xpoker_net) ao cliente aberto, remonta o JSON e GRAVA cada envelope
`{"proto_type","proto_body"}` num .jsonl durável (o MATERIAL p/ construir/validar offline o
adaptador `xpoker_state`). Em paralelo, decoda por proto_type e mostra a contagem por tipo.

Uso:
    python -I capturar_xpoker_net.py --pid 7164 --seconds 180
    python -I capturar_xpoker_net.py                               # até Ctrl+C, maior RSS
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from datetime import datetime

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Capturador de material X-Poker (READ-ONLY, sem clique).")
    ap.add_argument("--process", default="X-Poker.exe")
    ap.add_argument("--pid", type=int, default=None, help="anexa na mesa/processo específico.")
    ap.add_argument("--seconds", type=float, default=0.0, help="0 = roda até Ctrl+C.")
    ap.add_argument("--out", default=None, help="jsonl do material (default logs/xpoker_raw/xpoker_env_<data>.jsonl).")
    args = ap.parse_args(argv)

    out = args.out or os.path.join(_HERE, "logs", "xpoker_raw",
                                   "xpoker_env_%s.jsonl" % datetime.now().strftime("%Y-%m-%d_%H%M%S"))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    fp = open(out, "a", encoding="utf-8")

    tally = Counter()
    counts = {"json": 0, "decoded": 0}
    hint = {"last": 0.0}

    def on_json(obj):
        counts["json"] += 1
        try:
            fp.write(json.dumps({"ts": time.time(), "proto_type": obj.get("proto_type"),
                                 "proto_body": obj.get("proto_body")}) + "\n")
            fp.flush()
        except Exception:
            pass

    def on_message(proto_type, msg, obj):
        counts["decoded"] += 1
        tally[proto_type] += 1
        now = time.time()
        if now - hint["last"] >= 3.0:
            hint["last"] = now
            top = " ".join("%s=%d" % (k.split('.')[-1], v) for k, v in tally.most_common(6))
            print("  [%s] json=%d decoded=%d | %s" % (
                datetime.now().strftime("%H:%M:%S"), counts["json"], counts["decoded"], top), flush=True)

    import xpoker_net
    print("[xpoker-cap] CAPTURA DE MATERIAL (READ-ONLY, nenhum clique).", flush=True)
    print("[xpoker-cap] material -> %s" % os.path.abspath(out), flush=True)
    print("[xpoker-cap] alvo: %s%s | Ctrl+C p/ sair." % (
        args.process, (" pid=%d" % args.pid) if args.pid else " (maior RSS)"), flush=True)
    try:
        xpoker_net.run_live(process=args.process, pid=args.pid,
                            on_json=on_json, on_message=on_message, seconds=args.seconds)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            fp.close()
        except Exception:
            pass

    print("\n[xpoker-cap] fim. json=%d decoded=%d | arquivo: %s"
          % (counts["json"], counts["decoded"], os.path.abspath(out)), flush=True)
    if tally:
        print("[xpoker-cap] tipos (proto_type):", flush=True)
        for name, n in tally.most_common():
            print("    %-30s %d" % (name, n), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
