"""DIAGNOSTICO AUTONOMO do read-path do X-Poker. READ-ONLY. Anexa o capturar_xpoker_diag.js,
agrega bytes por CANAL (SSL_read / SSL_peek / BIO_read / recv / recvfrom / WSARecv), classifica
amostras reais (TLS record vs WS frame vs protobuf-ish vs outro) e tenta de-framar+decodificar.
Objetivo: onde o bulk de mesa e lido. Teardown seguro quiesce->drain->unload->detach (Cocos 32-bit).

Uso (autonomo, sem sinalizar o Eduardo):
  python -I capturar_xpoker_diag.py --pid 23604 --seconds 300
Dump bounded em logs/xpoker_raw/diag_*.bin + veredito impresso ao final.
"""
from __future__ import annotations

import os
import json
import time
import struct
import argparse

import xpoker_ws
import xpoker_proto

OUT = os.path.join("logs", "xpoker_raw")
_MAX_SAMPLE_BYTES = 4 << 20       # teto bounded total de amostras gravadas


def classify(b: bytes) -> str:
    """Heuristica do que e a amostra crua (primeiros bytes)."""
    if not b:
        return "vazio"
    c0 = b[0]
    # TLS record: content_type 0x14-0x17, version 0x03 0x01-0x04
    if c0 in (0x14, 0x15, 0x16, 0x17) and len(b) >= 3 and b[1] == 0x03 and b[2] in (0x00, 0x01, 0x02, 0x03, 0x04):
        return "tls_record"
    # WS frame (RFC6455): FIN+opcode; opcode binary=2/text=1/close=8/ping=9/pong=10
    op = c0 & 0x0F
    if (c0 & 0x70) == 0 and op in (0x0, 0x1, 0x2, 0x8, 0x9, 0xA):
        return "ws_frame(op=%d)" % op
    # protobuf-ish: primeiro byte = tag (field<<3|wiretype), wiretype 0-5
    if (c0 & 0x07) in (0, 1, 2, 5) and (c0 >> 3) >= 1:
        return "protobuf-ish"
    return "outro(0x%02x)" % c0


class Diag:
    def __init__(self, out_dir=OUT, stamp=None):
        os.makedirs(out_dir, exist_ok=True)
        self.stamp = stamp or time.strftime("%Y-%m-%d_%H%M%S")
        self.out_dir = out_dir
        self.totals = {}                 # canal -> dict acumulado (ultimo summary)
        self.samples = []                # (name, n, classe, decoded_types)
        self.sample_bytes = 0
        self.deframers = {}              # canal -> WSDeframer (p/ SSL_read/BIO_read/plaintext)
        self.decoded_real = {}           # tipo -> contagem (decode de BYTE REAL)
        self._bin = {}                   # canal -> file handle
        self.modules = []
        self.attached = []

    def _binf(self, name):
        if name not in self._bin:
            self._bin[name] = open(os.path.join(self.out_dir, "diag_%s_%s.bin" % (name, self.stamp)), "ab")
        return self._bin[name]

    def on_sample(self, name, n, data):
        cls = classify(data)
        decoded = []
        # p/ canais de TLS decifrado (SSL_read/BIO_read) e p/ qualquer amostra que pareca WS/protobuf,
        # tenta de-framar (WS) e decodificar com os .pb do X-Poker (BYTE REAL).
        try:
            df = self.deframers.setdefault(name, xpoker_ws.WSDeframer())
            for op, payload in df.feed(data):
                if op == 0x2:
                    for tn, _m in xpoker_proto.try_decode(payload):
                        decoded.append(tn)
                        self.decoded_real[tn] = self.decoded_real.get(tn, 0) + 1
        except Exception:
            pass
        # tambem tenta decode DIRETO (caso o SSL_read ja entregue o payload sem frame WS visivel)
        try:
            for tn, _m in xpoker_proto.try_decode(data):
                decoded.append("direct:" + tn)
                self.decoded_real[tn] = self.decoded_real.get(tn, 0) + 1
        except Exception:
            pass
        if self.sample_bytes < _MAX_SAMPLE_BYTES:
            self._binf(name).write(struct.pack("<I", len(data)))
            self._binf(name).write(data)
            self.sample_bytes += len(data)
        self.samples.append((name, n, cls, sorted(set(decoded))))

    def close(self):
        for f in self._bin.values():
            try:
                f.close()
            except Exception:
                pass

    def verdict(self):
        lines = ["", "===== VEREDITO DIAG X-Poker ====="]
        lines.append("modulos TLS/net carregados:")
        for m in self.modules:
            lines.append("  %-22s base=%s size=%d" % (m.get("name"), m.get("base"), m.get("size")))
        lines.append("hooks: %s" % ", ".join(self.attached))
        lines.append("")
        lines.append("BYTES POR CANAL (acumulado):")
        for name, d in sorted(self.totals.items(), key=lambda kv: -kv[1].get("bytes", 0)):
            lines.append("  %-10s count=%-7d bytes=%-9d max=%-6d ctx=%s"
                         % (name, d.get("count", 0), d.get("bytes", 0), d.get("max", 0), d.get("ctx", {})))
        lines.append("")
        lines.append("AMOSTRAS (classe dos primeiros bytes) %d:" % len(self.samples))
        by_cls = {}
        for _n, _sz, cls, _dec in self.samples:
            by_cls[cls] = by_cls.get(cls, 0) + 1
        for cls, c in sorted(by_cls.items(), key=lambda kv: -kv[1]):
            lines.append("  %-18s x%d" % (cls, c))
        lines.append("")
        lines.append("DECODE DE BYTE REAL (xpoker_proto): %s"
                     % (self.decoded_real if self.decoded_real else "NENHUM payload de mesa decodificado"))
        lines.append("================================")
        return "\n".join(lines)


def run(pid=None, seconds=60, process="X-Poker.exe", out_dir=OUT, log=print):
    import frida
    from client_lock import ClientLock, ClientBusy

    _lock = ClientLock("%s_%s" % (process, pid) if pid is not None else process)
    try:
        _lock.acquire()
    except ClientBusy as e:
        raise RuntimeError("RECUSADO (lock): %s" % e) from None

    diag = Diag(out_dir)
    session = None
    script = None
    try:
        dev = frida.get_local_device()
        if pid is not None:
            session = dev.attach(int(pid))
        else:
            procs = [p for p in dev.enumerate_processes() if p.name.lower() == process.lower()]
            if not procs:
                raise RuntimeError("%s nao aberto" % process)
            session = dev.attach(procs[0].pid)
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "capturar_xpoker_diag.js"), encoding="utf-8") as fh:
            script = session.create_script(fh.read())

        def _on(m, data):
            if m.get("type") != "send":
                if m.get("type") == "error":
                    log("[diag-JS-erro] %s" % m.get("description"))
                return
            p = m.get("payload") or {}
            if "modules" in p:
                diag.modules = p.get("modules", [])
                diag.attached = p.get("attached", [])
                log("[diag] hooks: %s" % diag.attached)
                return
            if p.get("ready"):
                log("[diag] %s" % p.get("ready"))
                return
            if p.get("sample") and data:
                diag.on_sample(p.get("name"), p.get("n"), bytes(data))
                return
            if "summary" in p:
                diag.totals = p["summary"]
                row = "  ".join("%s=%d/%dB" % (k, v.get("count", 0), v.get("bytes", 0))
                                for k, v in sorted(p["summary"].items()))
                log("[NET-DIAG] %s | amostras=%d" % (row or "(nada ainda)", p.get("samples", 0)))

        script.on("message", _on)
        script.load()
        t0 = time.time()
        while time.time() - t0 < seconds:
            time.sleep(1.0)
    finally:
        if script is not None:
            try:
                script.post({"type": "quiesce"})
                time.sleep(0.1)
            except Exception:
                pass
            try:
                script.unload()
            except Exception:
                pass
        if session is not None:
            try:
                session.detach()
            except Exception:
                pass
        _lock.release()
        log(diag.verdict())
        diag.close()
    return diag


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int, default=None)
    ap.add_argument("--process", default="X-Poker.exe")
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()
    run(pid=args.pid, seconds=args.seconds, process=args.process, out_dir=args.out)


if __name__ == "__main__":
    main()
