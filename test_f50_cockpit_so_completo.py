"""F50 (Eduardo 18/12) — TRAVA: o 1-clique do COCKPIT sobe SÓ o caminho completo (suprema_duo).

Causa-raiz consertada em iniciar_henrique._run_command:
  - 'start'  subia TODAS as plataformas (list(self._platforms)) -> incluía o agente PELADO
    (suprema -> suprema_agente.py SEM --pid/--hwnd/--base) e o pppoker;
  - 'arm'    tinha default = TODAS (presets.platforms OR list(self._platforms)).
Agora ambos usam _COCKPIT_AUTOSTART = ("suprema_duo",): o caminho que DESCOBRE as instâncias e
amarra 1 agente por janela (--pid/--hwnd/--base), e que funciona com 1 OU N contas. O pelado e o
pppoker NUNCA sobem pelo cockpit (seguem só no launcher técnico manual).

Tudo OFFLINE: spawn INJETADO no LauncherCore captura os comandos SEM abrir processo; guardião e
runner da grade são neutralizados (já cobertos por test_iniciar_henrique_guardiao/_grade). O trecho
do duo (1 janela -> 1 agente amarrado) roda iniciar_suprema_duo.main() com a detecção de instâncias
MOCKada (1 instância) e subprocess.Popen MOCKado, provando o cmd com --pid/--hwnd/--base.
"""
import os
import unittest
from unittest import mock

import iniciar_henrique as IH


PELADO = "suprema_agente.py"          # agente SEM amarração (nunca pelo cockpit)
DUO = "iniciar_suprema_duo.py"        # caminho completo (amarra 1 agente por janela)
PPPOKER = "iniciar_pppoker.py"


class _FakeProc:
    def poll(self):
        return None

    def wait(self, timeout=None):
        return 0

    def terminate(self):
        pass

    def kill(self):
        pass


class CockpitAutoStartTests(unittest.TestCase):
    def setUp(self):
        self.spawns = []            # cada item = lista do cmd que o cockpit mandou subir

    def _core(self):
        def spawn(cmd):
            self.spawns.append(list(cmd))
            return _FakeProc()
        core = IH.LauncherCore(spawn=spawn, spawn_watcher=lambda c: _FakeProc(),
                               python_exe="py", sleep=lambda *_a, **_k: None,
                               log=lambda *_a, **_k: None)
        # guardião/runner da grade não são o objeto desta frente -> neutralizados (cobertos alhures).
        core.start_guardiao = lambda *a, **k: None
        core.start_runner = lambda *a, **k: None
        core.start_runner_armed_grade = lambda *a, **k: None
        return core

    def _scripts(self):
        """Nomes de script (basename) de cada cmd lançado pelo cockpit."""
        return [os.path.basename(cmd[1]) for cmd in self.spawns]

    def _assert_so_duo(self):
        scripts = self._scripts()
        self.assertEqual(scripts, [DUO], "cockpit deveria subir SÓ o duo; subiu %r" % scripts)
        self.assertNotIn(PELADO, scripts, "cockpit NÃO pode subir o agente pelado")
        self.assertNotIn(PPPOKER, scripts, "cockpit NÃO pode subir o pppoker")

    # ---- 'start' ----
    def test_start_generico_sobe_so_duo(self):
        core = self._core()
        core._run_command("start", {})
        self._assert_so_duo()

    def test_start_via_poll_commands_sobe_so_duo(self):
        # caminho REAL do bridge (poll_commands -> _run_command) via arquivo de comando.
        import json
        import tempfile
        tmp = tempfile.mkdtemp()
        cmdf = os.path.join(tmp, "agent_cmd.json")

        def spawn(cmd):
            self.spawns.append(list(cmd))
            return _FakeProc()
        core = IH.LauncherCore(spawn=spawn, spawn_watcher=lambda c: _FakeProc(),
                               python_exe="py", sleep=lambda *_a, **_k: None,
                               log=lambda *_a, **_k: None, cmd_file=cmdf,
                               pause_flag=os.path.join(tmp, "p.flag"))
        core.start_guardiao = lambda *a, **k: None
        core.start_runner = lambda *a, **k: None
        with open(cmdf, "w", encoding="utf-8") as fh:
            json.dump({"action": "start", "ts": 0, "seq": 1}, fh)
        self.assertEqual(core.poll_commands(), "start")
        self._assert_so_duo()

    # ---- 'arm' ----
    def test_arm_sem_presets_sobe_so_duo(self):
        core = self._core()
        core._read_day_presets = lambda: {}          # sem presets no disco
        core._run_command("arm", {})
        self._assert_so_duo()
        self.assertTrue(core._armed.get("suprema_duo"), "arm deve nascer ARMADO (--armed)")

    def test_arm_com_presets_pedindo_pelado_e_pppoker_ignora_e_sobe_so_duo(self):
        # Os checkboxes da "Operação do Dia" pedem explicitamente suprema (pelado) + pppoker.
        # F50: a SELEÇÃO é FIXA -> o pedido é ignorado; sobe SÓ o duo.
        core = self._core()
        presets = {"platforms": ["suprema", "pppoker"], "arm_grade": False}
        core._run_command("arm", {"presets": presets})
        self._assert_so_duo()

    def test_arm_com_presets_so_pelado_nao_sobe_pelado(self):
        # Caso-limite: o preset pede SÓ o pelado -> F50 NÃO cai no pelado; sobe o duo.
        core = self._core()
        core._run_command("arm", {"presets": {"platforms": ["suprema"], "arm_grade": False}})
        self._assert_so_duo()

    # ---- invariante de classe ----
    def test_nenhum_caminho_do_cockpit_produz_pelado(self):
        for action, cmd in (("start", {}),
                            ("arm", {"presets": {"platforms": ["suprema", "pppoker"],
                                                 "arm_grade": False}}),
                            ("arm", {})):
            self.spawns = []
            core = self._core()
            core._read_day_presets = lambda: {}
            core._run_command(action, cmd)
            scripts = self._scripts()
            self.assertNotIn(PELADO, scripts,
                             "comando %r produziu o agente pelado: %r" % (action, scripts))
            self.assertNotIn(PPPOKER, scripts,
                             "comando %r produziu pppoker: %r" % (action, scripts))

    def test_constante_autostart_so_tem_duo(self):
        self.assertEqual(IH._COCKPIT_AUTOSTART, ("suprema_duo",))
        self.assertIn("suprema_duo", IH.PLATFORMS)
        # o pelado existe no PLATFORMS (launcher técnico), mas NÃO no autostart do cockpit.
        self.assertIn("suprema", IH.PLATFORMS)
        self.assertNotIn("suprema", IH._COCKPIT_AUTOSTART)
        self.assertNotIn("pppoker", IH._COCKPIT_AUTOSTART)


class DuoUmaJanelaUmAgenteTests(unittest.TestCase):
    """O caminho completo: com 1 instância aberta, o duo monta 1 cmd AMARRADO (--pid/--hwnd/--base).
    Detecção de janelas e subprocess MOCKados (offline)."""

    def test_uma_instancia_gera_um_agente_amarrado(self):
        import iniciar_suprema_duo as DUOMOD

        captured = []

        class _P:
            def poll(self):
                return 0            # já 'saiu' -> main() não entra no loop de espera

            def terminate(self):
                pass

        def fake_popen(cmd, *a, **k):
            captured.append(list(cmd))
            return _P()

        with mock.patch("suprema_operar.find_suprema_instances", return_value=[(4321, 8765)]), \
             mock.patch.object(DUOMOD.subprocess, "Popen", side_effect=fake_popen):
            DUOMOD.main(["--no-hud"])        # --no-hud: sem DSN/overlay/watcher

        # 1 instância -> exatamente 1 agente lançado
        self.assertEqual(len(captured), 1, "esperava 1 agente p/ 1 janela; veio %d" % len(captured))
        cmd = captured[0]
        joined = " ".join(str(x) for x in cmd)
        self.assertIn(PELADO, joined)             # é o suprema_agente, mas AMARRADO (abaixo)
        # AMARRAÇÃO por instância: pid/hwnd/base da janela detectada
        self.assertIn("--pid", cmd)
        self.assertEqual(cmd[cmd.index("--pid") + 1], "4321")
        self.assertIn("--hwnd", cmd)
        self.assertEqual(cmd[cmd.index("--hwnd") + 1], "8765")
        self.assertIn("--base", cmd)              # dump/H2N separado por conta (base/c0...)

    def test_sem_instancia_nao_lanca_agente(self):
        import iniciar_suprema_duo as DUOMOD
        captured = []

        def fake_popen(cmd, *a, **k):
            captured.append(list(cmd))
            return None

        with mock.patch("suprema_operar.find_suprema_instances", return_value=[]), \
             mock.patch.object(DUOMOD.subprocess, "Popen", side_effect=fake_popen):
            DUOMOD.main(["--no-hud"])

        self.assertEqual(captured, [])            # nenhuma janela -> nenhum agente


if __name__ == "__main__":
    unittest.main()
