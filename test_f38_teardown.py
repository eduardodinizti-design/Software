# -*- coding: utf-8 -*-
"""F38 — PROVA OFFLINE do caminho de DESLIGAR seguro (Ctrl+Alt+D).

Regra do Eduardo: "Prova offline do caminho de off ANTES de qualquer pouso."

Este teste NÃO toca processo vivo, NÃO sobe GUI e NÃO importa frida. Ele homologa,
com MOCKS de sessão/script Frida e de lista de processos, a LÓGICA PROPOSTA de
teardown seguro da F38 — a implementação de referência vive AQUI (seção REFERÊNCIA
F38). O edit de verdade em suprema_net.py / suprema_agente.py entra DEPOIS do pouso
da F34 (REGRAS_PROJETO regra 9: dono único por superfície — esses dois arquivos são
da frente F34; a F38 só LÊ).

Prova:
  (1) QUIESCE -> drain determinístico -> unload ANTES de detach, nessa ordem.
  (2) Reverter o hook (unload) com leitura EM VOO é o crash: se o in-flight não
      drenar dentro do orçamento, o teardown NÃO força unload (detach-only) — espelha
      o fato vivo de que o Stop-Process (que nunca chama unload) deixou a Suprema viva.
  (3) O alvo do sinal é só o PID do PRÓPRIO agente, casado pela CMDLINE
      (`suprema_agente.py --pid X`), NUNCA o PID do cliente, NUNCA por NOME.
  (4) Falha de unload não impede o detach (robustez / try-except por passo).
  (5) Guarda de regressão sobre o CÓDIGO VIVO (suprema_net.py): unload precede
      detach e não há kill por nome/TerminateProcess no teardown.
"""
import os
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))


# ===========================================================================
# REFERÊNCIA F38 — teardown seguro PROPOSTO (homologação offline; porta p/ a F34)
# ===========================================================================
def safe_frida_teardown(script, session, *, drain_poll=0.01, drain_budget=0.5,
                        sleep=None, inflight=None):
    """QUIESCE -> drena in-flight -> unload -> detach, NESSA ORDEM.

    - `script.post({'type':'quiesce'})` vira os hooks em no-op (não tocam o buffer).
    - DRENO DETERMINÍSTICO: espera o contador de onLeave EM VOO zerar (polling), em
      vez do sleep cego de 60 ms. `inflight()` é lido do JS/mock.
    - Se o orçamento esgotar com leitura ainda EM VOO, NÃO chama unload (reverter o
      trampoline vivo é o crash do cliente 32-bit). Faz detach-only — o mesmo efeito
      seguro do hard-kill que deixou a Suprema viva.
    - unload SEMPRE antes de detach; cada passo em try/except (um falhar não trava o
      próximo).

    Retorna a lista ORDENADA de operações (prova verificável no teste).
    """
    import time as _t
    _sleep = sleep or _t.sleep
    ops = []
    if script is not None:
        try:
            script.post({'type': 'quiesce'})
            ops.append('post_quiesce')
        except Exception:
            ops.append('post_quiesce_failed')
        waited = 0.0
        while waited < drain_budget:
            try:
                cur = inflight() if inflight is not None else script.inflight()
            except Exception:
                cur = 0
            if cur <= 0:
                break
            _sleep(drain_poll)
            waited += drain_poll
        try:
            drained = (inflight() if inflight is not None else script.inflight()) <= 0
        except Exception:
            drained = True
        if drained:
            try:
                script.unload()
                ops.append('unload')
            except Exception:
                ops.append('unload_failed')
        else:
            ops.append('unload_skipped_inflight')  # NUNCA reverte hook vivo
    if session is not None:
        try:
            session.detach()
            ops.append('detach')
        except Exception:
            ops.append('detach_failed')
    # INVARIANTE DURA: detach jamais precede unload.
    if 'unload' in ops and 'detach' in ops:
        assert ops.index('unload') < ops.index('detach'), ops
    return ops


def resolve_agent_pids_by_cmdline(proc_list, *, own_signature='suprema_agente.py',
                                  client_names=('supremapoker.exe',), me_pid=None):
    """PIDs que o teardown PODE sinalizar: só processos cuja CMDLINE carrega a
    assinatura do agente. NUNCA o cliente (por nome), NUNCA o próprio PID (o agente
    para a si mesmo por interrupt_main, não por kill)."""
    targets = []
    for p in proc_list:
        pid = p['pid']
        name = (p.get('name') or '').lower()
        cmd = ' '.join(p.get('cmdline') or [])
        if me_pid is not None and pid == me_pid:
            continue
        if name in client_names:
            continue
        if own_signature in cmd:
            targets.append(pid)
    return targets


def authorize_signal(pid, cmdline, *, own_signature='suprema_agente.py', client_pids=()):
    """Portão de citação (REGRAS_PROJETO regras 1 e 7): sinal/kill só é autorizado
    quando a CMDLINE PROVA que é o nosso agente E o pid não é de um cliente conhecido.
    Caso contrário, RECUSA. Um pedido 'por nome' (sem cmdline-prova) cai aqui e é
    recusado."""
    if pid in client_pids:
        return False
    if not cmdline or own_signature not in cmdline:
        return False
    return True


# ===========================================================================
# MOCKS (sem frida, sem processo vivo)
# ===========================================================================
class FakeScript:
    def __init__(self, inflight_seq, unload_raises=False):
        self._seq = list(inflight_seq)
        self._unload_raises = unload_raises
        self.calls = []

    def post(self, msg):
        self.calls.append(('post', dict(msg)))

    def inflight(self):
        if len(self._seq) > 1:
            return self._seq.pop(0)
        return self._seq[0]

    def unload(self):
        self.calls.append(('unload',))
        if self._unload_raises:
            raise RuntimeError('unload boom')


class FakeSession:
    def __init__(self, detach_raises=False):
        self.calls = []
        self._detach_raises = detach_raises

    def detach(self):
        self.calls.append(('detach',))
        if self._detach_raises:
            raise RuntimeError('detach boom')


class FakeSleep:
    def __init__(self):
        self.count = 0
        self.total = 0.0

    def __call__(self, dt):
        self.count += 1
        self.total += dt


# ===========================================================================
# TESTES
# ===========================================================================
class TestOrderAndQuiesce(unittest.TestCase):
    def test_quiesce_then_unload_then_detach_in_order(self):
        s = FakeScript(inflight_seq=[0])
        sess = FakeSession()
        ops = safe_frida_teardown(s, sess, sleep=FakeSleep())
        self.assertEqual(ops, ['post_quiesce', 'unload', 'detach'])
        self.assertLess(ops.index('unload'), ops.index('detach'))

    def test_quiesce_posted_before_unload_on_script(self):
        s = FakeScript(inflight_seq=[0])
        safe_frida_teardown(s, FakeSession(), sleep=FakeSleep())
        names = [c[0] for c in s.calls]
        self.assertIn('post', names)
        self.assertIn('unload', names)
        self.assertLess(names.index('post'), names.index('unload'))
        self.assertEqual(s.calls[0], ('post', {'type': 'quiesce'}))


class TestDrain(unittest.TestCase):
    def test_drain_waits_until_inflight_zero_then_unloads(self):
        # 2 -> 1 -> 0: deve esperar (poll) e só então unload.
        s = FakeScript(inflight_seq=[2, 1, 0])
        slp = FakeSleep()
        ops = safe_frida_teardown(s, FakeSession(), drain_poll=0.01,
                                  drain_budget=1.0, sleep=slp)
        self.assertIn('unload', ops)
        self.assertGreaterEqual(slp.count, 2)  # esperou o dreno, não foi cego

    def test_inflight_never_drains_skips_unload_but_detaches(self):
        # in-flight preso em 1: NUNCA reverte o hook vivo. detach-only (= Stop-Process seguro).
        s = FakeScript(inflight_seq=[1])
        sess = FakeSession()
        ops = safe_frida_teardown(s, sess, drain_poll=0.01, drain_budget=0.05,
                                  sleep=FakeSleep())
        self.assertNotIn('unload', ops)
        self.assertIn('unload_skipped_inflight', ops)
        self.assertIn('detach', ops)
        self.assertEqual([c[0] for c in s.calls], ['post'])  # nunca chamou unload


class TestRobustness(unittest.TestCase):
    def test_unload_failure_still_detaches(self):
        s = FakeScript(inflight_seq=[0], unload_raises=True)
        sess = FakeSession()
        ops = safe_frida_teardown(s, sess, sleep=FakeSleep())
        self.assertIn(('unload',), s.calls)   # unload foi TENTADO (e lançou)
        self.assertIn('unload_failed', ops)   # a falha foi registrada, não propagada
        self.assertIn('detach', ops)          # e mesmo assim detach rodou
        self.assertEqual(sess.calls, [('detach',)])

    def test_none_script_still_detaches(self):
        sess = FakeSession()
        ops = safe_frida_teardown(None, sess, sleep=FakeSleep())
        self.assertEqual(ops, ['detach'])


class TestTargetingByCmdline(unittest.TestCase):
    def _procs(self):
        return [
            {'pid': 1001, 'name': 'python.exe',
             'cmdline': ['python', 'suprema_agente.py', '--pid', '3076']},
            {'pid': 3076, 'name': 'SupremaPoker.exe',
             'cmdline': ['C:/.../SupremaPoker.exe']},
            {'pid': 1002, 'name': 'python.exe',
             'cmdline': ['python', 'pppoker_agente.py']},
            {'pid': 4242, 'name': 'python.exe',           # eu mesmo (teardown)
             'cmdline': ['python', 'suprema_agente.py', '--pid', '3076']},
        ]

    def test_target_only_own_agent_by_cmdline(self):
        got = resolve_agent_pids_by_cmdline(self._procs(), me_pid=4242)
        self.assertEqual(got, [1001])        # só o agente da conta; não o cliente, não o eu, não o ppp

    def test_client_pid_is_never_a_target(self):
        got = resolve_agent_pids_by_cmdline(self._procs(), me_pid=4242)
        self.assertNotIn(3076, got)

    def test_authorize_signal_accepts_agent_refuses_client_and_name(self):
        clients = {3076}
        # agente provado pela cmdline -> autorizado
        self.assertTrue(authorize_signal(
            1001, 'python suprema_agente.py --pid 3076', client_pids=clients))
        # pid do cliente -> RECUSADO mesmo que a cmdline fosse colada
        self.assertFalse(authorize_signal(
            3076, 'SupremaPoker.exe', client_pids=clients))
        # "kill por NOME" (sem cmdline-prova do agente) -> RECUSADO
        self.assertFalse(authorize_signal(3076, '', client_pids=clients))
        self.assertFalse(authorize_signal(9999, 'supremapoker.exe', client_pids=clients))


class TestLiveSourceGuard(unittest.TestCase):
    """Guarda de regressão sobre o CÓDIGO VIVO (read-only): o teardown atual de
    suprema_net.py mantém unload ANTES de detach e não introduz kill por nome."""

    def _net_src(self):
        with open(os.path.join(_HERE, 'suprema_net.py'), encoding='utf-8') as fh:
            return fh.read()

    def test_unload_precedes_detach_in_net(self):
        src = self._net_src()
        self.assertIn('script.unload()', src)
        self.assertIn('session.detach()', src)
        self.assertLess(src.index('script.unload()'), src.index('session.detach()'))

    def test_no_name_kill_in_net_teardown(self):
        src = self._net_src()
        for forbidden in ('taskkill', 'TerminateProcess', '/IM ', 'Stop-Process'):
            self.assertNotIn(forbidden, src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
