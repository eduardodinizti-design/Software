"""TRAVA da NOVA TELA INICIAL (Eduardo 02/12): `run_dashboard` abre o Dashboard como janela principal
e roda o BRIDGE do Controle do Agente em background — o MESMO poll_commands do launcher — para o
start/pause/resume/stop do cockpit continuar funcionando SEM o Tkinter aberto.

Offline/injetado: a 'janela' (`open_window`) é um fake que só espera o bridge agir e retorna (sem
pywebview); o `core` usa spawn fake (sem subprocesso real); o `executor` é injetado. Cobre:
  - o bridge EXECUTA um comando que o cockpit enfileirou (start -> sobe plataformas DRY);
  - quando ESTE processo NÃO é o dono do portão (executor.acquire()==False), o bridge NÃO executa
    (evita subir agentes em dobro com o launcher técnico aberto);
  - fechar a janela PARA o bridge (thread encerra).
"""
import json
import os
import tempfile
import threading
import time
import unittest

import iniciar_henrique as IH


class _FakeProc:
    def __init__(self):
        self._exited = False

    def poll(self):
        return 0 if self._exited else None

    def wait(self, timeout=None):
        self._exited = True
        return 0

    def terminate(self):
        self._exited = True

    def kill(self):
        self._exited = True


class _Exec:
    """Executor injetado: acquire() devolve um valor fixo (dono / não-dono)."""
    def __init__(self, owner):
        self._owner = owner
        self.calls = 0

    def acquire(self):
        self.calls += 1
        return self._owner


class DashboardBridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cmd = os.path.join(self.tmp, "agent_cmd.json")
        self.flag = os.path.join(self.tmp, "agent_pause.flag")
        self.spawns = []

    def _core(self):
        def spawn(cmd):
            self.spawns.append(cmd)
            return _FakeProc()
        return IH.LauncherCore(spawn=spawn, spawn_watcher=lambda c: _FakeProc(),
                               python_exe="py", sleep=lambda *_a, **_k: None,
                               log=lambda *_a, **_k: None,
                               cmd_file=self.cmd, pause_flag=self.flag)

    def _enqueue(self, action, seq):
        with open(self.cmd, "w", encoding="utf-8") as fh:
            json.dump({"action": action, "ts": 0, "seq": seq}, fh)

    def test_bridge_executa_comando_do_cockpit(self):
        core = self._core()
        self._enqueue("start", 1)                     # seq 1 > baseline 0 -> deve executar
        started = threading.Event()

        def open_window():
            for _ in range(500):                      # espera o bridge subir as plataformas
                if any(core.is_running(k) for k in core._platforms):
                    started.set()
                    return
                time.sleep(0.005)

        IH.run_dashboard(core=core, open_window=open_window, executor=_Exec(True),
                         bridge_interval=0.01, stop_on_close=False)
        self.assertTrue(started.is_set(), "o bridge não executou o 'start' enfileirado")
        # F50: o 1-clique do cockpit sobe SÓ o caminho completo (suprema_duo), nunca todas.
        self.assertEqual(len(self.spawns), 1)
        self.assertIn("iniciar_suprema_duo.py", " ".join(str(a) for a in self.spawns[0]))

    def test_bridge_nao_executa_quando_nao_e_dono(self):
        core = self._core()
        self._enqueue("start", 1)
        ex = _Exec(False)                             # NÃO é o dono do portão

        def open_window():
            time.sleep(0.12)                          # dá tempo de o bridge rodar vários ciclos

        IH.run_dashboard(core=core, open_window=open_window, executor=ex,
                         bridge_interval=0.01, stop_on_close=False)
        self.assertGreaterEqual(ex.calls, 1)          # o bridge TENTOU o portão
        self.assertEqual(self.spawns, [])             # mas NÃO executou (sem start em dobro)
        self.assertFalse(any(core.is_running(k) for k in core._platforms))

    def test_fechar_janela_para_o_bridge(self):
        core = self._core()
        alive_after = {}

        def open_window():
            time.sleep(0.05)                          # janela 'aberta' brevemente

        IH.run_dashboard(core=core, open_window=open_window, executor=_Exec(True),
                         bridge_interval=0.01, stop_on_close=False)
        # após run_dashboard retornar, a thread do bridge deve ter encerrado
        time.sleep(0.05)
        names = [t.name for t in threading.enumerate()]
        alive_after["bridge"] = "cockpit-bridge" in names
        self.assertFalse(alive_after["bridge"], "o bridge não encerrou ao fechar a janela")

    def test_stop_on_close_faz_teardown(self):
        core = self._core()
        self._enqueue("start", 1)
        started = threading.Event()

        def open_window():
            for _ in range(500):
                if any(core.is_running(k) for k in core._platforms):
                    started.set()
                    return
                time.sleep(0.005)

        IH.run_dashboard(core=core, open_window=open_window, executor=_Exec(True),
                         bridge_interval=0.01, stop_on_close=True)
        self.assertTrue(started.is_set())
        # stop_on_close=True -> stop_all desligou tudo o que o bridge subiu
        self.assertFalse(any(core.is_running(k) for k in core._platforms))


if __name__ == "__main__":
    unittest.main()
