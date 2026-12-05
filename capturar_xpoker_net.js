'use strict';
// Agente Frida READ-ONLY do X-Poker (Cocos2d-x 32-bit, PonyTech). Modelado no suprema_net._AGENT.
// Hooka SSL_read em libssl-1_1.dll e manda os bytes JA DECIFRADOS (plaintext TLS = frames WS) ao
// Python, que de-framea (xpoker_ws) e decodifica (xpoker_proto). So OBSERVA; nao envia nada ao jogo.
//
// TEARDOWN SEGURO (critico em Cocos 32-bit): a flag _q (recv 'quiesce') vira os hooks em no-op ANTES
// do script.unload(). O unload reverte o trampoline do SSL_read; se um onLeave estiver EM VOO lendo o
// buffer nesse instante, o cliente 32-bit crasha ("fatal error ao fechar"). O Python posta
// {type:'quiesce'} e espera um drain curto -> novos reads so checam a flag e saem; os em voo terminam
// -> unload seguro.
//
// ALVO (confirmado estaticamente no binario, sem attach): libssl-1_1.dll EXPORTA SSL_read; SSL_read_ex
// NAO existe neste build (OpenSSL 1.1.0). So hookamos SSL_read; SSL_read_ex e tentado mas tolerado se
// ausente (so avisa). SSL_read(SSL*, void* buf, int num) -> ret = nbytes lidos; buffer em args[1].

let _q = false;
recv('quiesce', function () { _q = true; });

let _ssl = null;
try { _ssl = Process.getModuleByName('libssl-1_1.dll'); }
catch (e) { send({ err: 'sem libssl-1_1.dll: ' + e }); }

if (_ssl) {
  // SSL_read: ret = nbytes; buffer em args[1]. (cdecl, 32-bit)
  const a = _ssl.findExportByName('SSL_read');
  if (!a) {
    send({ err: 'sem SSL_read exportado' });
  } else {
    Interceptor.attach(a, {
      onEnter(args) { if (_q) return; this.buf = args[1]; },
      onLeave(ret) {
        if (_q) return;                                   // quiescing: nao toca o buffer no teardown
        try {
          const n = ret.toInt32();
          if (n <= 0 || !this.buf) return;
          const take = Math.min(n, 65536);
          send({ ssl: true, via: 'read' }, this.buf.readByteArray(take));
        } catch (e) {}
      }
    });
  }

  // SSL_read_ex: pode NAO existir neste build (confirmado ausente em disco). Hooka se existir, p/
  // robustez caso um update traga OpenSSL 1.1.1. int SSL_read_ex(SSL*, void* buf, size_t, size_t*).
  const b = _ssl.findExportByName('SSL_read_ex');
  if (!b) {
    send({ err: 'sem SSL_read_ex (esperado neste build OpenSSL 1.1.0) -> so SSL_read' });
  } else {
    Interceptor.attach(b, {
      onEnter(args) { if (_q) return; this.buf = args[1]; this.pn = args[3]; },
      onLeave(ret) {
        if (_q) return;
        try {
          if (ret.toInt32() !== 1 || !this.buf || this.pn.isNull()) return;
          const n = this.pn.readUInt();                   // *readbytes (size_t 32-bit)
          if (n <= 0) return;
          const take = Math.min(n, 65536);
          send({ ssl: true, via: 'read_ex' }, this.buf.readByteArray(take));
        } catch (e) {}
      }
    });
  }

  send({ ready: 'SSL_read hookado (read-only)' });
}
