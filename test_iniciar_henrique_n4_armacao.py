"""OP N4 ARMAÇÃO — injeção do freio no launcher (iniciar_henrique).

Offline/injetado: `grade_runner.watch_grade` é MOCKADO (sem loop real, thread longa,
subprocesso ou janela); `grind_feed.build_ledger` é STUBADO (sem SQLite em disco). Cobre a §5
(casos 9-10) da SPEC_OP_N4_ARMACAO:

  - start_runner_armed_grade injeta planner (LivePnlGrindPlanner) + ledger QUANDO o watch_grade
    SUPORTA os kwargs (gate N4 aplicado — caso de produção em 0ab4724);
  - DEGRADE-SAFE: watch_grade SEM os kwargs (simula pré-gate) -> planner é IGNORADO (guarda por
    inspect.signature), runner sobe INALTERADO e loga o aviso;
  - caminho DRY/rotina (start_runner sem planner) segue sem planner/ledger (inalterado).
"""
import inspect
import threading
import unittest

import grade_runner as GR
import grind_feed as GF
import iniciar_henrique as IH


_SENTINEL_LEDGER = object()


class _SpyBase:
    def __init__(self):
        self.calls = []
        self.ran = threading.Event()

    def _record_and_block(self, kw):
        self.calls.append(kw)
        self.ran.set()
        stop = kw.get('stop')
        if stop is not None:
            stop.wait(5.0)
        return None


class _WatchSpyGate(_SpyBase):
    """watch_grade COM suporte ao gate N4 (assinatura tem planner/ledger)."""
    def __call__(self, *, store_path=None, armed=False, registrar=None, bot_control=None,
                 count_tables=None, max_tables=None, interval=20.0, stop=None, log=None,
                 planner=None, ledger=None, **extra):
        return self._record_and_block(dict(armed=armed, registrar=registrar,
                                           bot_control=bot_control, planner=planner,
                                           ledger=ledger, stop=stop, extra=extra))


class _WatchSpyNoGate(_SpyBase):
    """watch_grade SEM o gate N4 (assinatura pré-gate; **extra captura o que vazar)."""
    def __call__(self, *, store_path=None, armed=False, registrar=None, bot_control=None,
                 interval=20.0, stop=None, log=None, **extra):
        return self._record_and_block(dict(armed=armed, registrar=registrar,
                                           bot_control=bot_control, stop=stop, extra=extra))


class _ArmacaoBase(unittest.TestCase):
    def setUp(self):
        self._orig_watch = GR.watch_grade
        self._orig_build_ledger = GF.build_ledger
        GF.build_ledger = lambda _p: _SENTINEL_LEDGER     # sem SQLite em disco
        self.logs = []
        self.core = IH.LauncherCore(spawn=lambda c: None, spawn_watcher=lambda c: None,
                                    python_exe="py", sleep=lambda *_a, **_k: None,
                                    log=self.logs.append)

    def tearDown(self):
        GR.watch_grade = self._orig_watch
        GF.build_ledger = self._orig_build_ledger
        self.core.stop_runner(grace_s=0.5)

    def _kw(self, spy):
        self.assertTrue(spy.ran.wait(2.0), "watch_grade não foi chamado")
        self.assertEqual(len(spy.calls), 1)
        return spy.calls[0]


class InjecaoComGateTests(_ArmacaoBase):
    def test_arma_injeta_planner_e_ledger_quando_watch_suporta(self):
        spy = _WatchSpyGate()
        GR.watch_grade = spy
        self.assertIn('planner', inspect.signature(spy).parameters)   # pré-condição: gate presente
        self.core.start_runner_armed_grade()
        kw = self._kw(spy)
        self.assertTrue(kw['armed'])
        self.assertIsInstance(kw['planner'], GF.LivePnlGrindPlanner)   # freio injetado
        self.assertIs(kw['ledger'], _SENTINEL_LEDGER)
        self.assertTrue(any('freio N4 wired' in m for m in self.logs))

    def test_rotina_dry_nao_injeta_freio(self):
        spy = _WatchSpyGate()
        GR.watch_grade = spy
        self.core.start_runner()                      # caminho DRY/cockpit (sem planner)
        kw = self._kw(spy)
        self.assertFalse(kw['armed'])
        self.assertIsNone(kw['planner'])              # DRY não arma freio
        self.assertIsNone(kw['ledger'])


class DegradeSafeSemGateTests(_ArmacaoBase):
    def test_sem_suporte_no_watch_ignora_planner_e_sobe_inalterado(self):
        spy = _WatchSpyNoGate()
        GR.watch_grade = spy
        self.assertNotIn('planner', inspect.signature(spy).parameters)  # simula pré-gate
        self.core.start_runner_armed_grade()
        kw = self._kw(spy)
        self.assertTrue(kw['armed'])                  # runner SOBE normalmente
        self.assertEqual(kw['extra'], {})             # NADA de planner/ledger vazou
        self.assertTrue(self.core.grade_armed())
        self.assertTrue(any('freio N4 ignorado' in m for m in self.logs))


if __name__ == '__main__':
    unittest.main()
