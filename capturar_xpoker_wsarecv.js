'use strict';
// Produtor STREAMING READ-ONLY do canal de jogo do X-Poker: WSARecv (socket proprio do
// X-Poker.exe, overlapped/IOCP). Envia TODO buffer recebido ao Python, que de-framea o JSON.
// Confirmado estaticamente: o bulk de mesa vem por WSARecv (nao por SSL_read). Teardown seguro:
// flag _q (recv 'quiesce') vira os hooks em no-op antes do unload (Cocos 32-bit crasha em teardown sujo).

let _q = false;
recv('quiesce', function () { _q = true; });

function tryAttach(modName, exp, make) {
  let mod = null;
  try { mod = Process.getModuleByName(modName); } catch (e) { return 'sem_modulo:' + modName; }
  const a = mod.findExportByName(exp);
  if (!a) return 'sem_export:' + modName + '!' + exp;
  try { Interceptor.attach(a, make()); return 'ok:' + exp; }
  catch (e) { return 'falha:' + exp + ':' + e; }
}

const attached = [];
const OVL = {};                       // lpOverlapped(str) -> WSABUF.buf (char*)

function emit(ptr, n) {
  if (_q || n <= 0 || !ptr || ptr.isNull()) return;
  try { send({ wsarecv: true, n: n }, ptr.readByteArray(Math.min(n, 262144))); } catch (e) {}
}

// WSARecv(SOCKET, LPWSABUF lpBuffers, dwBufferCount, LPDWORD lpRecvd, LPDWORD lpFlags, LPWSAOVERLAPPED, ...)
// WSABUF (32-bit): {ULONG len @0; char* buf @4}.
attached.push(tryAttach('ws2_32.dll', 'WSARecv', () => ({
  onEnter(args) {
    if (_q) return;
    this.pbuf = args[1]; this.precvd = args[3]; this.ovl = args[5];
    try {
      if (this.ovl && !this.ovl.isNull() && this.pbuf && !this.pbuf.isNull())
        OVL[this.ovl.toString()] = this.pbuf.add(4).readPointer();
    } catch (e) {}
  },
  onLeave(ret) {
    if (_q) return;
    try {
      if (ret.toInt32() === 0 && this.precvd && !this.precvd.isNull()) {   // conclusao sincrona
        const n = this.precvd.readUInt();
        if (n > 0 && this.pbuf && !this.pbuf.isNull()) emit(this.pbuf.add(4).readPointer(), n);
        if (this.ovl && !this.ovl.isNull()) delete OVL[this.ovl.toString()];
      }
    } catch (e) {}
  }
})));
// conclusao OVERLAPPED via WSAGetOverlappedResult(s, lpOverlapped, lpcbTransfer, fWait, lpdwFlags)
attached.push(tryAttach('ws2_32.dll', 'WSAGetOverlappedResult', () => ({
  onEnter(args) { if (_q) return; this.ovl = args[1]; this.pcb = args[2]; },
  onLeave(ret) {
    if (_q) return;
    try {
      if (ret.toInt32() === 0 || !this.ovl || this.ovl.isNull() || this.pcb.isNull()) return;
      const n = this.pcb.readUInt();
      const buf = OVL[this.ovl.toString()];
      if (buf && n > 0) { emit(buf, n); delete OVL[this.ovl.toString()]; }
    } catch (e) {}
  }
})));
// conclusao IOCP via GetQueuedCompletionStatus(hPort, lpNumberOfBytes, lpKey, lpOverlapped, dwMs)
attached.push(tryAttach('kernel32.dll', 'GetQueuedCompletionStatus', () => ({
  onEnter(args) { if (_q) return; this.pn = args[1]; this.povl = args[3]; },
  onLeave(ret) {
    if (_q) return;
    try {
      if (ret.toInt32() === 0 || !this.pn || this.pn.isNull() || !this.povl || this.povl.isNull()) return;
      const n = this.pn.readUInt();
      const ovl = this.povl.readPointer();
      const buf = OVL[ovl.toString()];
      if (buf && n > 0) { emit(buf, n); delete OVL[ovl.toString()]; }
    } catch (e) {}
  }
})));

send({ ready: 'wsarecv stream ' + attached.filter(x => x.indexOf('ok:') === 0).length + '/' + attached.length, attached: attached });
