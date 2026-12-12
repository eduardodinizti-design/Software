"""Ponte de REDE do X-POKER: hook WS2_32!WSARecv (dado de jogo chega PLAINTEXT por aqui) ->
JsonFrameExtractor (remonta o JSON fragmentado) -> cada mensagem é um envelope JSON
`{"proto_type":"pk.XxxBRC","proto_body":"<base64(protobuf)>"}` -> decode DETERMINÍSTICO por
`proto_type` (o nome exato da mensagem). READ-ONLY (observa; JAMAIS envia nada ao jogo).

Descoberto ao vivo 11/12 (ver [[nvt-xpoker-net-recon-1211]]): o X-Poker (PonyTech, Cocos 32-bit)
NÃO lê por SSL_read (0 bytes) — o plaintext aparece no WSARecv (Winsock overlapped). O `proto_type`
é o ENVELOPE cmd-id->tipo que faltava nos descriptors, então NÃO se usa try_decode (ambíguo):
`xpoker_proto.decode(proto_type, b64decode(proto_body))` casa direto.

Teardown QUIESCE->drain->unload (igual à Suprema) p/ não crashar o cliente 32-bit frágil.

Callbacks (nenhum clica):
  on_json(obj)                  -> cada envelope JSON cru (dict proto_type/proto_body);
  on_message(proto_type, msg, obj) -> mensagem protobuf DECODADA (msg) por proto_type;
  on_read(nbytes)               -> bytes crus chegaram (watchdog hook-vivo).
"""
from __future__ import annotations

import base64
import time

# JS: hooka WSARecv e manda os bytes crus do buffer completado p/ o Python. QUIESCE = no-op
# seguro antes do unload (o onLeave pode estar em voo lendo o buffer no teardown).
_AGENT = r"""
'use strict';
let _q = false;
recv('quiesce', function () { _q = true; });
const ws = Process.getModuleByName('WS2_32.dll');
const a = ws.findExportByName('WSARecv');
if (!a) { send({err: 'sem WSARecv'}); }
else Interceptor.attach(a, {
  // int WSARecv(s, LPWSABUF lpBuffers, dwCount, LPDWORD lpNumberOfBytesRecvd, lpFlags, lpOverlapped,...)
  onEnter(args) { if (_q) return; this.lpBuffers = args[1]; this.lpN = args[3]; },
  onLeave(ret) {
    if (_q) return;
    try {
      if (ret.toInt32() !== 0) return;                 // 0 = sucesso imediato (dado no buffer agora)
      if (this.lpN.isNull() || this.lpBuffers.isNull()) return;
      const n = this.lpN.readU32(); if (n <= 0) return;
      const bufptr = this.lpBuffers.add(Process.pointerSize).readPointer();  // WSABUF{u_long len; char* buf}
      if (bufptr.isNull()) return;
      const take = Math.min(n, 262144);
      send({rx: true}, bufptr.readByteArray(take));
    } catch (e) {}
  }
});
send({ready: true});
"""


def run_live(process='X-Poker.exe', pid=None, on_message=None, on_json=None, on_read=None,
             seconds=0, lock=True):
    """Anexa no cliente X-Poker, hooka WSARecv, remonta o JSON e entrega as mensagens decodadas.
    READ-ONLY. `pid` dado -> anexa nesse processo (X-Poker roda 1 processo por mesa)."""
    import frida
    from suprema_net import JsonFrameExtractor   # reusa o remontador de JSON fragmentado
    import xpoker_proto

    _lock = None
    if lock:
        from client_lock import ClientLock, ClientBusy
        _lock = ClientLock('%s_%s' % (process, pid) if pid is not None else process)
        try:
            _lock.acquire()
        except ClientBusy as e:
            raise RuntimeError(
                "RECUSADO: %s. Já existe um hook Frida ativo nesse cliente X-Poker; 2º attach "
                "injetaria por cima (risco de crash). Feche o outro, ou lock=False." % e) from None

    ex = JsonFrameExtractor()
    session = None
    script = None
    try:
        dev = frida.get_local_device()
        if pid is not None:
            session = dev.attach(int(pid))
        else:
            procs = [p for p in dev.enumerate_processes() if p.name.lower() == process.lower()]
            if not procs:
                raise RuntimeError('%s não está aberto' % process)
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
                raise RuntimeError('não consegui anexar em %s: %s' % (process, last_err))
        script = session.create_script(_AGENT)
        _diag = {'rx': 0, 'rb': 0, 'json': 0, 'decoded': 0}

        def _on(m, data):
            if m.get('type') != 'send':
                return
            p = m.get('payload') or {}
            if not p.get('rx') or not data:
                return
            _diag['rx'] += 1
            _diag['rb'] += len(data)
            if on_read:
                try:
                    on_read(len(data))
                except Exception:
                    pass
            for obj in ex.feed(bytes(data).decode('latin-1', 'replace')):
                if not isinstance(obj, dict):
                    continue
                _diag['json'] += 1
                if on_json:
                    try:
                        on_json(obj)
                    except Exception:
                        pass
                if on_message:
                    pt = obj.get('proto_type')
                    body = obj.get('proto_body')
                    if not pt or not body:
                        continue
                    try:
                        msg = xpoker_proto.decode(pt, base64.b64decode(body))
                    except Exception:
                        continue
                    _diag['decoded'] += 1
                    try:
                        on_message(pt, msg, obj)
                    except Exception:
                        pass

        script.on('message', _on)
        script.load()
        t0 = time.time()
        _last_diag = time.time()
        while seconds == 0 or (time.time() - t0) < seconds:
            time.sleep(0.3)
            if time.time() - _last_diag >= 5.0:
                print('[XNET-DIAG] rx=%d/%.0fkb  json=%d  decoded=%d'
                      % (_diag['rx'], _diag['rb'] / 1024, _diag['json'], _diag['decoded']), flush=True)
                for _k in _diag:
                    _diag[_k] = 0
                _last_diag = time.time()
    finally:
        if script is not None:
            try:
                script.post({'type': 'quiesce'})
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
