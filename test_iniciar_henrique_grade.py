"""TRAVA do ARMAR A GRADE no launcher único (iniciar_henrique).

Offline/injetado: `grade_runner.watch_grade` é MOCKADO p/ capturar como o runner foi
iniciado (armed + que registrar foi plugado) SEM rodar o loop real, sem thread longa,
sem subprocesso, sem janela. Cobre:
  - caminho de rotina (start_runner) segue DRY + registrar SEM_EXECUTOR (inalterado);
  - start_runner_armed_grade SOBE armed=True + PlatformRegistrar REAL (entries PPPoker);
  - o registrar real é HONESTO sem financeiro (NAO_ENCONTRADO, não clica);
  - stop_runner reseta o estado ARMADO.
"""
import threading
import unittest

import grade_runner as GR
import iniciar_henrique as IH
from grade_store import FALHA, NAO_ENCONTRADO


class _WatchSpy:
    """Substitui grade_runner.watch_grade: registra kwargs, sinaliza que rodou e BLOQUEIA
    até ser liberado (assim runner_running() segue True durante as asserções; nada de loop
    real, subprocesso ou janela). O `stop` injetado libera no stop_runner do tearDown."""
    def __init__(self):
        self.calls = []
        self.ran = threading.Event()

    def __call__(self, *a, **kw):
        self.calls.append(kw)
        self.ran.set()
        stop = kw.get('stop')
        if stop is not None:
            stop.wait(5.0)      # liberado por stop_runner (Event.set) ou timeout de segurança
        return None


class ArmarGradeTests(unittest.TestCase):
    def setUp(self):
        self._orig = GR.watch_grade
        self.spy = _WatchSpy()
        GR.watch_grade = self.spy
        self.core = IH.LauncherCore(spawn=lambda c: None, spawn_watcher=lambda c: None,
                                    python_exe="py", sleep=lambda *_a, **_k: None,
                                    log=lambda *_a, **_k: None)

    def tearDown(self):
        GR.watch_grade = self._orig
        self.core.stop_runner(grace_s=0.5)

    def _kw(self):
        self.assertTrue(self.spy.ran.wait(2.0), "watch_grade não foi chamado")
        self.assertEqual(len(self.spy.calls), 1)
        return self.spy.calls[0]

    def test_rotina_segue_dry_e_sem_executor(self):
        self.core.start_runner()                       # caminho de rotina (inalterado)
        kw = self._kw()
        self.assertFalse(kw['armed'])                  # DRY
        self.assertFalse(self.core.grade_armed())
        # registrar default = SEM_EXECUTOR honesto (nunca clica)
        out = kw['registrar']({'platform': 'PPPoker', 'name': 'X'})
        self.assertEqual(GR._outcome_to_status(out['outcome']), FALHA)
        self.assertIn('SEM_EXECUTOR', out['reason'])

    def test_armar_grade_sobe_armado_com_registrar_real(self):
        self.core.start_runner_armed_grade()
        kw = self._kw()
        self.assertTrue(kw['armed'])                   # ARMADO
        self.assertTrue(self.core.grade_armed())
        self.assertIsInstance(kw['registrar'], GR.PlatformRegistrar)
        # bot_control injetado é RUNNING (respeita pausa, mas liberado por default)
        self.assertIsNotNone(kw['bot_control'])
        self.assertTrue(kw['bot_control'].execution_allowed())

    def test_registrar_armado_sem_financeiro_e_honesto(self):
        # Sem NVT_BANKROLL_BI/etc no ambiente -> params None -> NAO_ENCONTRADO (não clica).
        import os
        for k in ('NVT_BANKROLL_BI', 'NVT_DAILY_BUDGET', 'NVT_MAX_ENTRY'):
            os.environ.pop(k, None)
        self.core.start_runner_armed_grade()
        kw = self._kw()
        out = kw['registrar']({'platform': 'PPPoker', 'name': 'MINI', 'buyin': 10})
        self.assertEqual(out['outcome'], NAO_ENCONTRADO)   # honesto; sem clique
        self.assertNotIn('rc', out)                        # não chegou a disparar subprocess

    def test_stop_runner_reseta_armado(self):
        self.core.start_runner_armed_grade()
        self._kw()
        self.core.stop_runner(grace_s=0.5)
        self.assertFalse(self.core._grade_armed)
        self.assertFalse(self.core.grade_armed())


if __name__ == '__main__':
    unittest.main()
