"""Captura de REDE do X-Poker (Cocos2d-x / Lua, 32-bit, PonyTech) — READ-ONLY.

Cadeia: hook SSL_read em libssl-1_1.dll (TLS JA decifrado) -> bytes crus -> xpoker_ws.WSDeframer
(de-frame do WebSocket) -> payloads binarios (protobuf) -> xpoker_proto.try_decode -> DUMP BOUNDED
em logs/xpoker_raw/. Modelado no suprema_net._AGENT, com o MESMO teardown seguro
(quiesce -> drain -> unload -> detach) — critico porque o X-Poker e Cocos 32-bit e crasha em
teardown sujo (mesmo risco medido na Suprema).

ALVO CONFIRMADO ESTATICAMENTE (sem attach), 2026-12-04, no binario em disco
C:\\Program Files (x86)\\PonyTech\\X-Poker\\:
  - libssl-1_1.dll EXPORTA SSL_read (SSL_read_ex AUSENTE -> o agente so hooka SSL_read; tolera
    a ausencia, como o molde da Suprema ja faz).
  - websockets.dll (libwebsockets) + libssl/libcrypto-1_1 presentes -> TLS WebSocket.
  - PE machine 0x014c = x86 32-bit -> Cocos 32-bit (risco de teardown).
CAVEAT HONESTO: sem captura viva NAO esta provado que o payload WS e protobuf CRU (pode haver
permessage-deflate / compressao da extensao WS -> ai try_decode falha e o dump .bin guarda os bytes
p/ inspecao posterior). So a captura viva (etapa separada, com OK do Eduardo) confirma.

A PARTE TESTAVEL OFFLINE (XPokerFeed) e Frida-free: recebe chunks de bytes como o onLeave do
SSL_read entregaria, de-framea, decodifica e grava o dump bounded. run_live() so pluga o Frida
nisso. NADA e anexado ate run_live() ser chamado com um pid real.
"""
from __future__ import annotations

import os
import json
import time
import struct

import xpoker_ws
import xpoker_proto

DEFAULT_OUT = os.path.join("logs", "xpoker_raw")

# DUMP BOUNDED (LEI: nao escrever em loop infinito). Para de GRAVAR bytes crus ao atingir estes
# tetos (o de-frame/decode em memoria continua; so o disco fica limitado). Evita runaway no disco.
_MAX_DUMP_BYTES = 16 << 20   # 16 MiB de payloads crus no total
_MAX_DUMP_MSGS = 5000        # no maximo 5000 payloads gravados

_AGENT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "capturar_xpoker_net.js")


class BoundedRawSink:
    """Grava cada payload WS binario como registro [len u32 LE][bytes] em
    <out>/xpoker_raw_<ts>.bin, e uma linha de metadados por payload em
    <out>/xpoker_decoded_<ts>.jsonl (tipos que o try_decode identificou + hex dos 1os bytes).
    BOUNDED: para de gravar ao atingir max_bytes OU max_msgs (marca self.capped)."""

    def __init__(self, out_dir=DEFAULT_OUT, max_bytes=_MAX_DUMP_BYTES, max_msgs=_MAX_DUMP_MSGS,
                 stamp=None):
        self.out_dir = out_dir
        self.max_bytes = max_bytes
        self.max_msgs = max_msgs
        os.makedirs(out_dir, exist_ok=True)
        stamp = stamp or time.strftime("%Y-%m-%d_%H%M%S")
        self.bin_path = os.path.join(out_dir, "xpoker_raw_%s.bin" % stamp)
        self.jsonl_path = os.path.join(out_dir, "xpoker_decoded_%s.jsonl" % stamp)
        self.bytes_written = 0
        self.msgs_written = 0
        self.capped = False
        self._bin = None
        self._jsonl = None

    def _open(self):
        if self._bin is None:
            self._bin = open(self.bin_path, "ab")
            self._jsonl = open(self.jsonl_path, "a", encoding="utf-8")

    def write(self, payload, decoded_types):
        """Grava um payload se ainda couber nos tetos. Devolve True se gravou, False se capou."""
        if self.capped:
            return False
        if self.msgs_written >= self.max_msgs or self.bytes_written + len(payload) > self.max_bytes:
            self.capped = True
            return False
        self._open()
        self._bin.write(struct.pack("<I", len(payload)))
        self._bin.write(payload)
        self._bin.flush()
        rec = {"n": self.msgs_written, "len": len(payload),
               "types": list(decoded_types), "hex16": payload[:16].hex()}
        self._jsonl.write(json.dumps(rec) + "\n")
        self._jsonl.flush()
        self.bytes_written += len(payload)
        self.msgs_written += 1
        return True

    def close(self):
        for f in (self._bin, self._jsonl):
            try:
                if f:
                    f.close()
            except Exception:
                pass


class XPokerFeed:
    """Nucleo Frida-free. feed(data) recebe um chunk de bytes (fragmento do SSL_read), de-framea o
    WS (estado entre chunks no WSDeframer), e p/ cada payload BINARIO (opcode 2 = protobuf) chama
    xpoker_proto.try_decode e grava no sink bounded. on_decode(name, msg, payload) opcional.
    Testavel offline com bytes sinteticos. NAO importa frida."""

    def __init__(self, sink=None, on_decode=None, candidates=None, decode=True):
        self.deframer = xpoker_ws.WSDeframer()
        self.sink = sink
        self.on_decode = on_decode
        self.candidates = candidates
        self.decode = decode
        self.stats = {"chunks": 0, "payloads": 0, "binary": 0, "control": 0,
                      "decoded": 0, "undecoded": 0}

    def feed(self, data):
        """Processa um chunk; devolve lista (payload, [tipos]) dos payloads BINARIOS deste chunk."""
        self.stats["chunks"] += 1
        results = []
        for op, payload in self.deframer.feed(data):
            self.stats["payloads"] += 1
            if op != 0x2:                       # texto/controle: nao e protobuf de mesa
                self.stats["control"] += 1
                continue
            self.stats["binary"] += 1
            types = []
            if self.decode:
                try:
                    found = xpoker_proto.try_decode(payload, candidates=self.candidates)
                except Exception:
                    found = []
                types = [n for n, _ in found]
                self.stats["decoded" if types else "undecoded"] += 1
                for n, m in found:
                    if self.on_decode:
                        try:
                            self.on_decode(n, m, payload)
                        except Exception:
                            pass
            if self.sink is not None:
                self.sink.write(payload, types)
            results.append((payload, types))
        return results


# ---------------------------------------------------------------------------
# FIACAO AO VIVO (Frida) — NAO roda ate chamar run_live() com um pid real. READ-ONLY.
# Precisa de OK EXPLICITO do Eduardo (etapa separada). Mesmo teardown seguro do suprema_net.
# ---------------------------------------------------------------------------
def run_live(pid=None, seconds=0, process="X-Poker.exe", out_dir=DEFAULT_OUT, lock=True,
             on_decode=None, decode=True, log=print):
    """Anexa no cliente X-Poker, hooka SSL_read, de-framea o WS e decodifica, gravando dump bounded.
    READ-ONLY. Requer o cliente aberto. Prefira passar `pid` (ha 2 instancias). Teardown igual ao
    suprema_net: quiesce -> drain -> unload -> detach (Cocos 32-bit crasha em teardown sujo)."""
    import frida

    _lock = None
    if lock:
        from client_lock import ClientLock, ClientBusy
        _lock = ClientLock("%s_%s" % (process, pid) if pid is not None else process)
        try:
            _lock.acquire()
        except ClientBusy as e:
            raise RuntimeError(
                "RECUSADO: %s. Ja existe um hook Frida ativo nesse cliente; um 2o attach injetaria "
                "por cima (injecao dupla = risco de crash em Cocos 32-bit). Feche o outro antes, ou "
                "passe lock=False se tiver CERTEZA." % e) from None

    sink = BoundedRawSink(out_dir)
    feed = XPokerFeed(sink=sink, on_decode=on_decode, decode=decode)
    session = None
    script = None
    try:
        dev = frida.get_local_device()
        if pid is not None:
            session = dev.attach(int(pid))
        else:
            procs = [p for p in dev.enumerate_processes() if p.name.lower() == process.lower()]
            if not procs:
                raise RuntimeError("%s nao esta aberto" % process)
            try:
                import psutil
                procs.sort(key=lambda p: psutil.Process(p.pid).memory_info().rss, reverse=True)
            except Exception:
                pass
            last_err = None
            for p in procs:
                try:
                    session = dev.attach(p.pid)
                    break
                except Exception as e:
                    last_err = e
            if session is None:
                raise RuntimeError("nao consegui anexar em %s: %s" % (process, last_err))
        with open(_AGENT_PATH, encoding="utf-8") as fh:
            script = session.create_script(fh.read())

        _diag = {"read": 0, "rb": 0}

        def _on(m, data):
            if m.get("type") != "send":
                return
            p = m.get("payload") or {}
            if p.get("ready"):
                log("[xpoker-net] hook pronto: %s" % p.get("ready"))
                return
            if p.get("err"):
                log("[xpoker-net] AVISO do agente: %s" % p.get("err"))
                return
            if not p.get("ssl") or not data:
                return
            _diag["read"] += 1
            _diag["rb"] += len(data)
            feed.feed(bytes(data))

        script.on("message", _on)
        script.load()
        t0 = time.time()
        _last = time.time()
        while seconds == 0 or (time.time() - t0) < seconds:
            time.sleep(0.3)
            if time.time() - _last >= 5.0:
                s = feed.stats
                log("[NET-DIAG] read=%d/%.0fkb  payloads=%d bin=%d ctrl=%d  decoded=%d undecoded=%d  "
                    "dump=%d msgs/%.0fkb%s"
                    % (_diag["read"], _diag["rb"] / 1024, s["payloads"], s["binary"], s["control"],
                       s["decoded"], s["undecoded"], sink.msgs_written, sink.bytes_written / 1024,
                       " [CAPPED]" if sink.capped else ""))
                _diag["read"] = 0
                _diag["rb"] = 0
                _last = time.time()
    finally:
        # quiesce -> drain -> unload -> detach (NAO reverter o trampoline com onLeave em voo).
        if script is not None:
            try:
                script.post({"type": "quiesce"})
                time.sleep(0.06)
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
        if _lock is not None:
            _lock.release()
        sink.close()
    return feed, sink


# ---------------------------------------------------------------------------
# PRODUTOR CONTINUO via WSARecv (canal REAL de jogo do X-Poker, de-riscado 04/12). READ-ONLY.
# Framing confirmado em byte real: JSON {proto_body:b64, proto_type, room_id, msg_kind}, bare,
# concatenados sem delimitador -> de-frame por chaves balanceadas (suprema_net.JsonFrameExtractor,
# ja testado). Pipeline: json -> b64decode(proto_body) -> xpoker_proto.decode(proto_type, bytes).
# ---------------------------------------------------------------------------
_WSARECV_AGENT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "capturar_xpoker_wsarecv.js")


def run_wsarecv(pid=None, seconds=0, process="X-Poker.exe", out_dir=DEFAULT_OUT, lock=True,
                on_message=None, table=None, max_msgs=20000, log=print):
    """Captura continua do canal WSARecv. Para cada envelope JSON: decodifica o protobuf e
    (a) grava um jsonl bounded com {proto_type, room_id, fields}; (b) chama on_message(proto_type,
    room_id, msg) e, se `table` (XPokerTable) dado, table.feed(proto_type, room_id, msg). READ-ONLY.
    Teardown seguro quiesce->drain->unload->detach. Devolve (tally, paths)."""
    import frida
    import base64
    from google.protobuf import json_format
    from suprema_net import JsonFrameExtractor

    _lock = None
    if lock:
        from client_lock import ClientLock, ClientBusy
        _lock = ClientLock("%s_%s" % (process, pid) if pid is not None else process)
        try:
            _lock.acquire()
        except ClientBusy as e:
            raise RuntimeError("RECUSADO (lock): %s" % e) from None

    os.makedirs(out_dir, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    jsonl_path = os.path.join(out_dir, "live_%s.jsonl" % stamp)
    raw = BoundedRawSink(out_dir, stamp="wsarecv_" + stamp)      # frames JSON crus (bounded)
    ex = JsonFrameExtractor()
    tally = {"frames": 0, "decoded": 0, "undecoded": 0, "types": {}}
    jf = open(jsonl_path, "a", encoding="utf-8")
    session = None
    script = None
    try:
        dev = frida.get_local_device()
        session = dev.attach(int(pid)) if pid is not None else dev.attach(
            [p for p in dev.enumerate_processes() if p.name.lower() == process.lower()][0].pid)
        with open(_WSARECV_AGENT_PATH, encoding="utf-8") as fh:
            script = session.create_script(fh.read())

        def _on(m, data):
            if m.get("type") != "send":
                if m.get("type") == "error":
                    log("[wsarecv-JS-erro] %s" % m.get("description"))
                return
            p = m.get("payload") or {}
            if p.get("ready"):
                log("[wsarecv] %s | %s" % (p.get("ready"), p.get("attached")))
                return
            if not p.get("wsarecv") or not data:
                return
            text = bytes(data).decode("latin-1")
            for env in ex.feed(text):
                if not isinstance(env, dict) or "proto_body" not in env:
                    continue
                tally["frames"] += 1
                pt = env.get("proto_type")
                rid = env.get("room_id")
                tally["types"][pt] = tally["types"].get(pt, 0) + 1
                if tally["frames"] <= max_msgs:
                    raw.write(json.dumps(env).encode("utf-8"), [pt])
                try:
                    body = base64.b64decode(env["proto_body"])
                    msg = xpoker_proto.decode(pt, body)
                    tally["decoded"] += 1
                except Exception:
                    tally["undecoded"] += 1
                    continue
                if tally["decoded"] <= max_msgs:
                    try:
                        jf.write(json.dumps({"pt": pt, "room": rid,
                                             "f": json_format.MessageToDict(msg)}, ensure_ascii=False) + "\n")
                        jf.flush()
                    except Exception:
                        pass
                if on_message:
                    try:
                        on_message(pt, rid, msg)
                    except Exception:
                        pass
                if table is not None:
                    try:
                        table.feed(pt, rid, msg)
                    except Exception:
                        pass

        script.on("message", _on)
        script.load()
        t0 = time.time()
        _last = time.time()
        while seconds == 0 or (time.time() - t0) < seconds:
            time.sleep(0.3)
            if time.time() - _last >= 5.0:
                top = dict(sorted(tally["types"].items(), key=lambda kv: -kv[1])[:6])
                log("[WSARECV] frames=%d decoded=%d undec=%d | %s"
                    % (tally["frames"], tally["decoded"], tally["undecoded"], top))
                _last = time.time()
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
        if _lock is not None:
            _lock.release()
        raw.close()
        try:
            jf.close()
        except Exception:
            pass
        log("[wsarecv] fim. jsonl=%s | tally=%s" % (jsonl_path, tally))
    return tally, {"jsonl": jsonl_path, "raw": raw.bin_path}


def main():
    import argparse
    ap = argparse.ArgumentParser(description="Captura de rede READ-ONLY do X-Poker (dump bounded).")
    ap.add_argument("--pid", type=int, default=None, help="PID do X-Poker.exe (ha 2 instancias; prefira isto)")
    ap.add_argument("--process", default="X-Poker.exe")
    ap.add_argument("--seconds", type=float, default=0.0, help="0 = ate Ctrl+C")
    ap.add_argument("--out", default=DEFAULT_OUT, help="pasta do dump (default logs/xpoker_raw)")
    ap.add_argument("--mode", choices=["wsarecv", "ssl"], default="wsarecv",
                    help="wsarecv = canal de jogo real (default); ssl = canal WSS (so ping/pong)")
    ap.add_argument("--no-decode", action="store_true", help="(modo ssl) so dump cru, sem try_decode")
    ap.add_argument("--advise", action="store_true", help="feed XPokerTable e logar decisao do advisor")
    args = ap.parse_args()
    print("[xpoker-net] CAPTURA READ-ONLY (mode=%s). ANEXA Frida no X-Poker (Cocos 32-bit). "
          "Ctrl+C p/ sair (teardown seguro quiesce/drain/unload)." % args.mode)
    if args.mode == "ssl":
        run_live(pid=args.pid, seconds=args.seconds, process=args.process, out_dir=args.out,
                 decode=not args.no_decode)
    else:
        tbl = None
        if args.advise:
            import xpoker_state
            tbl = xpoker_state.XPokerTable(advise=True, log=print)
        run_wsarecv(pid=args.pid, seconds=args.seconds, process=args.process, out_dir=args.out, table=tbl)


if __name__ == "__main__":
    main()
