"""TRAVA do wiring do GUARDIÃO no launcher único (iniciar_henrique): sobe junto com a sessão, é
idempotente, e no stop_all é parado ANTES das plataformas (p/ não dar falso-alarme no desligamento)."""
import json
import os
import tempfile
import unittest

import iniciar_henrique as IH


class FakeProc:
    def __init__(self, pid, order, name):
        self.pid = pid
        self._order = order
        self._name = name
        self._exited = False
        self.killed = False

    def poll(self):
        return 0 if self._exited else None

    def wait(self, timeout=None):
        self._order.append(self._name)      # registra a ORDEM em que cada processo é esperado/parado
        self._exited = True
        return 0

    def terminate(self):
        self.killed = True
        self._exited = True

    def kill(self):
        self.killed = True
        self._exited = True


class GuardiaoWiring(unittest.TestCase):
    def _core(self):
        self.order = []
        self.platform_spawns = []
        self.watcher_spawns = []

        def spawn(cmd):
            p = FakeProc(1000 + len(self.platform_spawns), self.order, "plat%d" % len(self.platform_spawns))
            self.platform_spawns.append(p)
            return p

        def spawn_watcher(cmd):
            p = FakeProc(5000, self.order, "guardiao")
            self.watcher_spawns.append(p)
            return p

        return IH.LauncherCore(spawn=spawn, spawn_watcher=spawn_watcher, python_exe="py",
                               sleep=lambda *_a, **_k: None, log=lambda *_a, **_k: None)

    def test_start_many_nao_sobe_guardiao_sozinho(self):
        core = self._core()
        core.start_many(["suprema", "pppoker"])
        self.assertFalse(core.guardiao_running())     # guardião só sobe por start_guardiao()
        self.assertEqual(self.watcher_spawns, [])

    def test_start_guardiao_idempotente(self):
        core = self._core()
        core.start_guardiao()
        self.assertTrue(core.guardiao_running())
        g1 = self.watcher_spawns[0]
        core.start_guardiao()                          # 2ª chamada não respawna
        self.assertEqual(len(self.watcher_spawns), 1)
        self.assertIs(core._guardiao, g1)

    def test_stop_all_para_guardiao_ANTES_das_plataformas(self):
        core = self._core()
        core.start_many(["suprema", "pppoker"])
        core.start_guardiao()
        self.assertTrue(core.guardiao_running())
        core.stop_all(grace_s=0.1)
        self.assertFalse(core.guardiao_running())      # guardião parado
        self.assertEqual(self.order[0], "guardiao")    # e ANTES de qualquer plataforma
        self.assertIn("plat0", self.order)             # plataformas também pararam

    def test_stop_guardiao_sem_guardiao_nao_quebra(self):
        core = self._core()
        core.stop_guardiao()                           # nada a parar -> no-op
        self.assertFalse(core.guardiao_running())


class CommandBridge(unittest.TestCase):
    """PONTE do CONTROLE AO VIVO (item 3): o launcher lê agent_cmd.json e executa start/pause/resume/stop
    no seq NOVO. start = SEMPRE DRY (armed=False). Idempotente por seq. Flags criados/removidos p/ a pausa."""

    def _core(self, cmd_file, pause_flag):
        self.order = []
        self.platform_spawns = []
        self.watcher_spawns = []

        def spawn(cmd):
            p = FakeProc(1000 + len(self.platform_spawns), self.order, "plat%d" % len(self.platform_spawns))
            self.platform_spawns.append(p)
            return p

        def spawn_watcher(cmd):
            p = FakeProc(5000, self.order, "guardiao")
            self.watcher_spawns.append(p)
            return p

        return IH.LauncherCore(spawn=spawn, spawn_watcher=spawn_watcher, python_exe="py",
                               sleep=lambda *_a, **_k: None, log=lambda *_a, **_k: None,
                               cmd_file=cmd_file, pause_flag=pause_flag)

    def _write(self, path, action, seq):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"action": action, "ts": 0, "seq": seq}, fh)

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cmd = os.path.join(self.tmp, "agent_cmd.json")
        self.flag = os.path.join(self.tmp, "agent_pause.flag")

    def test_no_file_is_noop(self):
        core = self._core(self.cmd, self.flag)
        self.assertIsNone(core.poll_commands())

    def test_start_sobe_plataformas_DRY_e_guardiao(self):
        core = self._core(self.cmd, self.flag)
        self._write(self.cmd, "start", 1)
        self.assertEqual(core.poll_commands(), "start")
        self.assertEqual(len(self.platform_spawns), len(core._platforms))  # subiu as habilitadas
        self.assertTrue(core.guardiao_running())
        self.assertTrue(all(v is False for v in core._armed.values()))      # SEMPRE DRY

    def test_pause_cria_flag_resume_remove(self):
        core = self._core(self.cmd, self.flag)
        self._write(self.cmd, "pause", 1)
        self.assertEqual(core.poll_commands(), "pause")
        self.assertTrue(os.path.exists(self.flag))
        self._write(self.cmd, "resume", 2)
        self.assertEqual(core.poll_commands(), "resume")
        self.assertFalse(os.path.exists(self.flag))

    def test_stop_chama_stop_all(self):
        core = self._core(self.cmd, self.flag)
        self._write(self.cmd, "start", 1)
        core.poll_commands()
        self._write(self.cmd, "stop", 2)
        self.assertEqual(core.poll_commands(), "stop")
        self.assertFalse(any(core.is_running(k) for k in core._platforms))  # tudo parado
        self.assertFalse(core.guardiao_running())

    def test_idempotente_por_seq(self):
        core = self._core(self.cmd, self.flag)
        self._write(self.cmd, "start", 1)
        self.assertEqual(core.poll_commands(), "start")
        self.assertIsNone(core.poll_commands())                 # mesmo seq -> NÃO re-executa
        self.assertEqual(len(self.platform_spawns), len(core._platforms))

    def test_baseline_nao_reexecuta_comando_velho(self):
        # Arquivo de uma sessão ANTERIOR já no disco: ao nascer o launcher adota o seq e NÃO re-dispara.
        self._write(self.cmd, "start", 7)
        core = self._core(self.cmd, self.flag)
        self.assertIsNone(core.poll_commands())                 # seq 7 == baseline -> nada
        self.assertEqual(self.platform_spawns, [])
        self._write(self.cmd, "start", 8)                       # só um seq NOVO dispara
        self.assertEqual(core.poll_commands(), "start")

    def test_comando_invalido_nao_quebra(self):
        core = self._core(self.cmd, self.flag)
        self._write(self.cmd, "launch", 1)                      # ação desconhecida
        self.assertIsNone(core.poll_commands())                 # ignora, não derruba
        self.assertEqual(self.platform_spawns, [])


class FrozenSpawnsBySubcommand(unittest.TestCase):
    """REGRESSÃO (bug 11/12): no .exe, o cockpit spawnava [Henrique.exe, ...iniciar_suprema_duo.py, --armed];
    o despachante (nvtbot_main) não entende caminho .py -> caía no else e abria OUTRO COCKPIT (vários painéis
    no 'Iniciar Sessão'), nunca o agente. Frozen DEVE emitir SUBCOMANDO; fonte segue com o .py."""

    def setUp(self):
        self._orig = IH._FROZEN

    def tearDown(self):
        IH._FROZEN = self._orig

    def test_source_usa_caminho_py(self):
        IH._FROZEN = False
        cmd = IH.PLATFORMS["suprema_duo"].build_cmd("py", armed=False)
        self.assertTrue(cmd[1].endswith("iniciar_suprema_duo.py"))

    def test_frozen_usa_subcomando_nunca_py(self):
        IH._FROZEN = True
        for key, sub in (("suprema", "suprema-agente"), ("suprema_duo", "suprema-duo"), ("pppoker", "pppoker")):
            cmd = IH.PLATFORMS[key].build_cmd("Henrique.exe", armed=False)
            self.assertEqual(cmd[:2], ["Henrique.exe", sub], key)
            self.assertFalse(any(str(c).endswith(".py") for c in cmd), "frozen não pode passar .py: %s" % cmd)

    def test_frozen_preserva_armar_e_extra_args(self):
        IH._FROZEN = True
        cmd = IH.PLATFORMS["pppoker"].build_cmd("Henrique.exe", armed=True)
        self.assertEqual(cmd[:2], ["Henrique.exe", "pppoker"])
        self.assertIn("--armar", cmd)        # armar_flag preservado (depois do subcomando)
        self.assertIn("--sizing", cmd)       # extra_args preservado

    def test_guardiao_head_frozen_vs_source(self):
        IH._FROZEN = True
        self.assertEqual(IH._agent_head("Henrique.exe", "guardiao.py"), ["Henrique.exe", "guardiao"])
        IH._FROZEN = False
        head = IH._agent_head("py", "guardiao.py")
        self.assertTrue(head[1].endswith("guardiao.py"))

    def test_cockpit_window_cmd_frozen_usa_subcomando(self):
        # botão '📊 Resultados' do launcher técnico: frozen DEVE emitir [exe, 'cockpit'], nunca o .py
        # (senão o despachante cai no else -> run_dashboard, mesma classe do bug 'painel abriu').
        IH._FROZEN = True
        cmd = IH._cockpit_window_cmd("Henrique.exe")
        self.assertEqual(cmd, ["Henrique.exe", "cockpit"])
        self.assertFalse(any(str(c).endswith(".py") for c in cmd), cmd)

    def test_cockpit_window_cmd_source_usa_py_app(self):
        IH._FROZEN = False
        cmd = IH._cockpit_window_cmd("py")
        self.assertTrue(cmd[1].endswith("painel_cockpit.py"))
        self.assertIn("--app", cmd)


if __name__ == "__main__":
    unittest.main()
