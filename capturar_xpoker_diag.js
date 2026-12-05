'use strict';
// DIAGNOSTICO READ-ONLY do read-path do X-Poker (Cocos 32-bit). NAO envia nada ao jogo.
// Objetivo: descobrir ONDE o bulk de mesa e lido. Hooka, INDEPENDENTE de parecer WS:
//   - libssl-1_1.dll: SSL_read, SSL_peek (TLS decifrado)
//   - libcrypto-1_1.dll: BIO_read (camada abaixo do SSL)
//   - ws2_32.dll: recv, recvfrom (UDP), WSARecv (sincrono; overlapped/IOCP so conta)
// Acumula contadores por canal e envia um RESUMO periodico (1s). Amostra BOUNDED de leituras
// grandes (>=64B, ate 48 amostras) com os bytes crus p/ o Python tentar de-framar/decodificar.
// Teardown seguro: flag _q (recv 'quiesce') vira tudo em no-op antes do unload.

let _q = false;
recv('quiesce', function () { _q = true; });

const H = {};                       // canal -> {count, bytes, max, sslptrs:Set-like}
function bump(name, n, tag) {
  const h = H[name] || (H[name] = { count: 0, bytes: 0, max: 0, ctx: {} });
  h.count++; h.bytes += n; if (n > h.max) h.max = n;
  if (tag !== undefined && tag !== null) h.ctx[tag] = (h.ctx[tag] || 0) + 1;
}

let _samples = 0;
const _MAX_SAMPLES = 48;
function sample(name, ptr, n) {
  if (_q || _samples >= _MAX_SAMPLES || n < 64 || !ptr) return;
  try {
    const take = Math.min(n, 4096);
    _samples++;
    send({ sample: true, name: name, n: n }, ptr.readByteArray(take));
  } catch (e) {}
}

function listModules() {
  const re = /ssl|crypto|tls|ws2_32|winhttp|wininet|mswsock|uv|curl|cocos|lua|game|poker|net/i;
  return Process.enumerateModules()
    .filter(m => re.test(m.name))
    .map(m => ({ name: m.name, base: m.base.toString(), size: m.size }));
}

function tryAttachExport(modName, exp, make) {
  let mod = null;
  try { mod = Process.getModuleByName(modName); } catch (e) { return 'sem_modulo:' + modName; }
  const a = mod.findExportByName(exp);
  if (!a) return 'sem_export:' + modName + '!' + exp;
  try { Interceptor.attach(a, make()); return 'ok:' + modName + '!' + exp; }
  catch (e) { return 'falha_attach:' + modName + '!' + exp + ':' + e; }
}

const attached = [];

// ---- libssl: SSL_read(SSL* ssl, void* buf, int num) -> ret = nbytes ----
attached.push(tryAttachExport('libssl-1_1.dll', 'SSL_read', () => ({
  onEnter(args) { if (_q) return; this.buf = args[1]; this.ssl = args[0]; },
  onLeave(ret) {
    if (_q) return;
    try { const n = ret.toInt32(); if (n <= 0 || !this.buf) return;
      bump('SSL_read', n, this.ssl ? this.ssl.toString() : null); sample('SSL_read', this.buf, n);
    } catch (e) {}
  }
})));
// SSL_peek (mesma assinatura) — algumas libs espiam antes de ler
attached.push(tryAttachExport('libssl-1_1.dll', 'SSL_peek', () => ({
  onEnter(args) { if (_q) return; this.buf = args[1]; },
  onLeave(ret) { if (_q) return; try { const n = ret.toInt32(); if (n > 0) { bump('SSL_peek', n); } } catch (e) {} }
})));

// ---- libcrypto: BIO_read(BIO* b, void* buf, int len) -> ret = nbytes ----
attached.push(tryAttachExport('libcrypto-1_1.dll', 'BIO_read', () => ({
  onEnter(args) { if (_q) return; this.buf = args[1]; },
  onLeave(ret) {
    if (_q) return;
    try { const n = ret.toInt32(); if (n <= 0 || !this.buf) return; bump('BIO_read', n); sample('BIO_read', this.buf, n); } catch (e) {}
  }
})));

// ---- ws2_32: recv(SOCKET s, char* buf, int len, int flags) -> ret = nbytes ----
attached.push(tryAttachExport('ws2_32.dll', 'recv', () => ({
  onEnter(args) { if (_q) return; this.buf = args[1]; this.sock = args[0]; },
  onLeave(ret) {
    if (_q) return;
    try { const n = ret.toInt32(); if (n <= 0 || !this.buf) return;
      bump('recv', n, this.sock ? this.sock.toString() : null); sample('recv', this.buf, n);
    } catch (e) {}
  }
})));
// recvfrom (UDP) — jogos Cocos as vezes usam KCP/UDP
attached.push(tryAttachExport('ws2_32.dll', 'recvfrom', () => ({
  onEnter(args) { if (_q) return; this.buf = args[1]; },
  onLeave(ret) {
    if (_q) return;
    try { const n = ret.toInt32(); if (n <= 0 || !this.buf) return; bump('recvfrom', n); sample('recvfrom', this.buf, n); } catch (e) {}
  }
})));
// ---- OVERLAPPED / IOCP (X-Poker.exe faz WSARecv proprio com WSASocketW+MSWSOCK = overlapped).
// Em overlapped o WSARecv RETORNA antes dos bytes chegarem; a conclusao vem via
// WSAGetOverlappedResult ou GetQueuedCompletionStatus. Correlacionamos lpOverlapped -> WSABUF.buf
// guardado no onEnter do WSARecv, e lemos o buffer na CONCLUSAO. UNTESTED ao vivo (attach bloqueado
// pelo classificador) — segue o padrao-padrao de captura IOCP; validar quando um attach for liberado.
const OVL = {};                 // lpOverlapped(str) -> {buf, sock}
attached.push(tryAttachExport('ws2_32.dll', 'WSARecv', () => ({
  onEnter(args) {
    if (_q) return;
    this.pbuf = args[1]; this.precvd = args[3]; this.ovl = args[5];
    try {
      if (this.ovl && !this.ovl.isNull() && this.pbuf && !this.pbuf.isNull()) {
        OVL[this.ovl.toString()] = { buf: this.pbuf.add(4).readPointer(), sock: args[0].toString() };
      }
    } catch (e) {}
  },
  onLeave(ret) {
    if (_q) return;
    try {
      const r = ret.toInt32();
      if (r === 0 && this.precvd && !this.precvd.isNull()) {     // conclusao SINCRONA
        const n = this.precvd.readUInt();
        bump('WSARecv', n, 'sync');
        if (n > 0 && this.pbuf && !this.pbuf.isNull()) sample('WSARecv', this.pbuf.add(4).readPointer(), n);
        if (this.ovl && !this.ovl.isNull()) delete OVL[this.ovl.toString()];
      } else {
        bump('WSARecv', 0, 'overlapped/pending');                // bytes chegam via completion
      }
    } catch (e) {}
  }
})));
// WSAGetOverlappedResult(s, lpOverlapped, lpcbTransfer, fWait, lpdwFlags) -> BOOL
attached.push(tryAttachExport('ws2_32.dll', 'WSAGetOverlappedResult', () => ({
  onEnter(args) { if (_q) return; this.ovl = args[1]; this.pcb = args[2]; },
  onLeave(ret) {
    if (_q) return;
    try {
      if (ret.toInt32() === 0 || !this.ovl || this.ovl.isNull() || this.pcb.isNull()) return;
      const n = this.pcb.readUInt();
      const rec = OVL[this.ovl.toString()];
      if (rec && n > 0) { bump('WSARecv_ovl', n, 'getresult'); sample('WSARecv_ovl', rec.buf, n); delete OVL[this.ovl.toString()]; }
    } catch (e) {}
  }
})));
// GetQueuedCompletionStatus(hPort, lpNumberOfBytes, lpCompletionKey, lpOverlapped, dwMs) -> BOOL (IOCP)
attached.push(tryAttachExport('kernel32.dll', 'GetQueuedCompletionStatus', () => ({
  onEnter(args) { if (_q) return; this.pn = args[1]; this.povl = args[3]; },
  onLeave(ret) {
    if (_q) return;
    try {
      if (ret.toInt32() === 0 || !this.pn || this.pn.isNull() || !this.povl || this.povl.isNull()) return;
      const n = this.pn.readUInt();
      const ovl = this.povl.readPointer();
      const rec = OVL[ovl.toString()];
      if (rec && n > 0) { bump('WSARecv_iocp', n, 'gqcs'); sample('WSARecv_iocp', rec.buf, n); delete OVL[ovl.toString()]; }
    } catch (e) {}
  }
})));

send({ modules: listModules(), attached: attached });

// resumo periodico (1s): some os contadores e manda; zera? nao — manda ACUMULADO (o Python mostra delta).
const _t = setInterval(function () {
  if (_q) { clearInterval(_t); return; }
  const snap = {};
  for (const k in H) snap[k] = { count: H[k].count, bytes: H[k].bytes, max: H[k].max, ctx: H[k].ctx };
  send({ summary: snap, samples: _samples });
}, 1000);

send({ ready: 'diag hooks ' + attached.filter(x => x.indexOf('ok:') === 0).length + '/' + attached.length });
