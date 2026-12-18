"""ROTINA do Eduardo (02/12) ponta-a-ponta, OFFLINE: presets do dia -> Iniciar (ARMAR) -> bridge
sobe ARMADO + grade armada; e a grade anotada com reg_eta/entry_eta (time chip). Caminhos em tmp
(não toca o estado real) e watch_grade/spawn MOCKADOS (não sobe agente/clique)."""
import json
import os
import tempfile
import unittest

import painel_cockpit as PC
import iniciar_henrique as IH
import grade_runner as GR
import grade_store as GS


class _FakeProc:
    def poll(self): return None
    def wait(self, timeout=None): return 0
    def terminate(self): pass
    def kill(self): pass


class PresetsAndArmTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cmd = os.path.join(self.tmp, "agent_cmd.json")
        self.presets = os.path.join(self.tmp, "day_presets.json")
        self._save = (PC._CMD, PC._DAY_PRESETS)
        PC._CMD, PC._DAY_PRESETS = self.cmd, self.presets
        self._watch = GR.watch_grade
        self.watch_ran = []
        def fake_watch(*a, **k):
            self.watch_ran.append(k)
            stop = k.get("stop")
            if stop is not None:
                stop.wait(2.0)
        GR.watch_grade = fake_watch
        for e in ("NVT_BANKROLL_BI", "NVT_DAILY_BUDGET", "NVT_MAX_ENTRY", "NVT_CURRENCY", "NVT_VILLAIN_STATS"):
            os.environ.pop(e, None)

    def tearDown(self):
        PC._CMD, PC._DAY_PRESETS = self._save
        GR.watch_grade = self._watch

    def test_normalize_presets(self):
        p = PC._normalize_presets(dict(bankroll_bi="150", daily_budget="", max_entry="x",
                                       currency="", explore_villains=1, arm_grade=False,
                                       platforms=["pppoker", "lixo", "suprema"]))
        self.assertEqual(p["bankroll_bi"], 150.0)
        self.assertIsNone(p["daily_budget"])     # vazio -> None (nunca 0)
        self.assertIsNone(p["max_entry"])        # inválido -> None
        self.assertEqual(p["currency"], "FICHA")
        self.assertTrue(p["explore_villains"])
        self.assertFalse(p["arm_grade"])
        self.assertEqual(p["platforms"], ["pppoker", "suprema"])   # filtra desconhecida

    def test_save_read_round_trip(self):
        PC._save_day_presets(dict(bankroll_bi=120, platforms=["suprema_duo"]))
        got = PC._read_day_presets()
        self.assertEqual(got["bankroll_bi"], 120.0)
        self.assertEqual(got["platforms"], ["suprema_duo"])

    def test_arm_day_escreve_cmd_com_presets(self):
        out = PC._arm_day(dict(bankroll_bi=150, daily_budget=300, max_entry=50,
                               explore_villains=True, arm_grade=True,
                               platforms=["suprema_duo", "pppoker"]))
        self.assertTrue(out["ok"])
        cmd = json.load(open(self.cmd, encoding="utf-8"))
        self.assertEqual(cmd["action"], "arm")
        self.assertEqual(cmd["presets"]["platforms"], ["suprema_duo", "pppoker"])
        self.assertTrue(cmd["seq"] >= 1)

    def test_bridge_executa_arm_armado_e_grade_armada(self):
        # core nasce ANTES (baseline seq=0); o Dashboard enfileira o 'arm' DEPOIS -> seq novo executa.
        spawns = []
        core = IH.LauncherCore(spawn=lambda c: spawns.append(c) or _FakeProc(),
                               spawn_watcher=lambda c: _FakeProc(), python_exe="py",
                               sleep=lambda *a, **k: None, log=lambda *a, **k: None,
                               cmd_file=self.cmd)
        PC._arm_day(dict(bankroll_bi=150, daily_budget=300, max_entry=50, currency="FICHA",
                         explore_villains=True, arm_grade=True,
                         platforms=["suprema_duo", "pppoker"]))
        acted = core.poll_commands()
        try:
            self.assertEqual(acted, "arm")
            self.assertEqual(len(spawns), 1)                       # F50: cockpit arma SO suprema_duo (ignora presets)
            self.assertEqual(sorted(core._armed), ["suprema_duo"]) # so suprema_duo armada
            self.assertTrue(all(core._armed.values()))             # ARMADA
            self.assertEqual(os.environ.get("NVT_BANKROLL_BI"), "150.0")
            self.assertEqual(os.environ.get("NVT_MAX_ENTRY"), "50.0")
            self.assertEqual(os.environ.get("NVT_VILLAIN_STATS"), "armed")
            self.assertTrue(core.grade_armed())                    # runner da grade ARMADO
            self.assertTrue(self.watch_ran)                        # watch_grade (mock) rodou
            # o watch_grade recebeu armed=True
            self.assertTrue(self.watch_ran[0].get("armed"))
        finally:
            core.stop_all(grace_s=0.2)

    def test_disarm_resobe_plataformas_em_dry_sem_encerrar(self):
        # ARMA -> DESARMA: o launcher re-sobe as MESMAS plataformas em DRY (armed=False), sessão continua.
        spawns = []
        core = IH.LauncherCore(spawn=lambda c: spawns.append(c) or _FakeProc(),
                               spawn_watcher=lambda c: _FakeProc(), python_exe="py",
                               sleep=lambda *a, **k: None, log=lambda *a, **k: None,
                               cmd_file=self.cmd)
        core._pause_flag = os.path.join(self.tmp, "agent_pause.flag")
        PC._arm_day(dict(arm_grade=False, platforms=["pppoker"]))  # presets ignorados pela F50
        core.poll_commands()                                   # arm
        try:
            self.assertTrue(core._armed.get("suprema_duo"))    # F50: arma SO suprema_duo (ignora presets)
            PC._write_cmd("disarm")                            # cockpit enfileira 'disarm' (seq novo)
            core.poll_commands()                               # launcher processa o disarm
            self.assertTrue(core.is_running("suprema_duo"))    # sessão NÃO encerrou
            self.assertFalse(core._armed.get("suprema_duo"))   # voltou DRY (SEM --armed)
            self.assertFalse(core.grade_armed())               # grade não armada
            self.assertFalse(os.path.exists(core._pause_flag)) # DRY não precisa de pausa
        finally:
            core.stop_all(grace_s=0.2)

    def test_arm_sem_arm_grade_usa_runner_dry(self):
        spawns = []
        core = IH.LauncherCore(spawn=lambda c: spawns.append(c) or _FakeProc(),
                               spawn_watcher=lambda c: _FakeProc(), python_exe="py",
                               sleep=lambda *a, **k: None, log=lambda *a, **k: None,
                               cmd_file=self.cmd)
        PC._arm_day(dict(bankroll_bi=150, daily_budget=300, max_entry=50,
                         arm_grade=False, platforms=["pppoker"]))
        core.poll_commands()
        try:
            self.assertEqual(len(spawns), 1)
            self.assertFalse(core.grade_armed())                   # grade NÃO armada
            self.assertTrue(core.runner_running())                 # mas o runner DRY subiu
        finally:
            core.stop_all(grace_s=0.2)


class GradeAnnotateRouteTests(unittest.TestCase):
    """_grade_payload anota reg_eta/entry_eta via list_annotated (grade em tmp)."""
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.gpath = os.path.join(self.tmp, "grade.json")
        # GradeStore.load liga o default no import; p/ o teste, aponto o _grade_store do painel ao tmp.
        self._save = PC._grade_store
        PC._grade_store = lambda: GS.GradeStore.load(self.gpath)

    def tearDown(self):
        PC._grade_store = self._save

    def test_payload_tem_reg_eta_entry_eta(self):
        s = GS.GradeStore(path=self.gpath)
        tid = s.add(dict(name="TC", platform="Suprema", date="2026-12-02", time="20:00",
                         buyin=10, time_chip=True, reg_lead_min=15))
        s.save()
        pay = PC._grade_payload("2026-12-02")
        t = next(x for x in pay["tournaments"] if x["id"] == tid)
        self.assertEqual(t["reg_eta"], "19:45")
        self.assertEqual(t["entry_eta"], "20:05")


if __name__ == "__main__":
    unittest.main()
