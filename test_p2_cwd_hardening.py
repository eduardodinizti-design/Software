"""Testes do endurecimento de CWD (P-2).

Cobre o contrato das duas funções novas de `app_paths` e a ancoragem dos defaults
de caminho dos módulos de estado. Invariantes centrais (SPEC §3):

  - `app_home()` é uma RAIZ determinística: env `NVT_HOME` (se setado/não-vazio) ou
    `base_dir()` — NUNCA o CWD;
  - `anchor()` ancora um caminho RELATIVO em `app_home()`; um caminho ABSOLUTO ou
    VAZIO volta INTACTO (compat: testes/--args que já passam caminho próprio não mudam);
  - `anchor()` é idempotente (aplicar em caminho já absoluto não muda nada);
  - os `DEFAULT_*` dos módulos de estado são ABSOLUTOS e INDEPENDENTES do CWD.

OFFLINE, sem efeito colateral: não grava em disco; restaura `NVT_HOME` e o CWD.
"""
import os
import unittest

import app_paths


class AnchorIdentityTests(unittest.TestCase):
    """anchor(): absoluto/vazio volta intacto; relativo é ancorado; idempotente."""

    def test_absoluto_volta_intacto(self):
        abs_win = r"C:\dados\x\y.json"
        self.assertEqual(app_paths.anchor(abs_win), abs_win)
        abs_posix = "/var/data/z.json"
        # POSIX-abs é absoluto no POSIX; no Windows isabs('/x') também é True.
        self.assertEqual(app_paths.anchor(abs_posix), abs_posix)

    def test_vazio_e_none_voltam_intactos(self):
        self.assertEqual(app_paths.anchor(""), "")
        self.assertIsNone(app_paths.anchor(None))

    def test_relativo_e_ancorado_em_app_home(self):
        out = app_paths.anchor(os.path.join("logs", "grade.json"))
        self.assertTrue(os.path.isabs(out))
        self.assertEqual(
            os.path.normcase(os.path.normpath(out)),
            os.path.normcase(os.path.normpath(
                os.path.join(app_paths.app_home(), "logs", "grade.json"))),
        )

    def test_idempotente_em_caminho_ja_ancorado(self):
        once = app_paths.anchor(os.path.join("logs", "x.json"))
        twice = app_paths.anchor(once)   # once já é absoluto -> volta intacto
        self.assertEqual(twice, once)


class AppHomeTests(unittest.TestCase):
    """app_home(): NVT_HOME vence se setado; senão base_dir(); nunca o CWD."""

    def setUp(self):
        self._saved = os.environ.get("NVT_HOME")

    def tearDown(self):
        if self._saved is None:
            os.environ.pop("NVT_HOME", None)
        else:
            os.environ["NVT_HOME"] = self._saved

    def test_sem_env_usa_base_dir(self):
        os.environ.pop("NVT_HOME", None)
        self.assertEqual(app_paths.app_home(), app_paths.base_dir())

    def test_env_vazio_cai_para_base_dir(self):
        os.environ["NVT_HOME"] = "   "   # só espaço -> .strip() vazio -> ignora
        self.assertEqual(app_paths.app_home(), app_paths.base_dir())

    def test_env_setado_vence_e_e_absoluto(self):
        os.environ["NVT_HOME"] = r"C:\override\nvt"
        home = app_paths.app_home()
        self.assertTrue(os.path.isabs(home))
        self.assertEqual(os.path.normcase(os.path.normpath(home)),
                         os.path.normcase(os.path.normpath(r"C:\override\nvt")))

    def test_nao_e_o_cwd_quando_cwd_difere(self):
        # Rodando de um CWD != base_dir(), app_home() ignora o CWD.
        os.environ.pop("NVT_HOME", None)
        prev = os.getcwd()
        try:
            os.chdir(os.path.dirname(prev) or prev)   # sobe um nível
            self.assertEqual(app_paths.app_home(), app_paths.base_dir())
            self.assertNotEqual(
                os.path.normcase(os.path.normpath(app_paths.app_home())),
                os.path.normcase(os.path.normpath(os.getcwd())),
            )
        finally:
            os.chdir(prev)

    def test_anchor_independe_do_cwd(self):
        os.environ.pop("NVT_HOME", None)
        rel = os.path.join("logs", "estado.json")
        prev = os.getcwd()
        try:
            a = app_paths.anchor(rel)
            os.chdir(os.path.dirname(prev) or prev)
            b = app_paths.anchor(rel)
            self.assertEqual(a, b)   # mesmo resultado mudando o CWD
        finally:
            os.chdir(prev)


class DefaultsAncoradosTests(unittest.TestCase):
    """Os DEFAULT_* dos módulos de estado são absolutos e dentro de app_home()."""

    def _assert_anchored(self, value):
        self.assertTrue(os.path.isabs(value), f"esperado absoluto: {value!r}")
        home = os.path.normcase(os.path.normpath(app_paths.app_home()))
        self.assertTrue(
            os.path.normcase(os.path.normpath(value)).startswith(home),
            f"esperado dentro de app_home() ({home}): {value!r}",
        )

    def test_grade_store_default_path(self):
        import grade_store
        self._assert_anchored(grade_store.DEFAULT_PATH)

    def test_shadow_mode_default_log(self):
        import shadow_mode
        self._assert_anchored(shadow_mode.DEFAULT_LOG)

    def test_hand_recorder_default_log(self):
        import hand_recorder
        self._assert_anchored(hand_recorder.DEFAULT_LOG)

    def test_tournament_metrics_default_log(self):
        import tournament_metrics
        self._assert_anchored(tournament_metrics.DEFAULT_LOG)

    def test_session_summary_default_log(self):
        import session_summary
        self._assert_anchored(session_summary.DEFAULT_LOG)

    def test_player_tags_default_path(self):
        import player_tags
        self._assert_anchored(player_tags.DEFAULT_PATH)

    def test_result_edits_default_path(self):
        import result_edits
        self._assert_anchored(result_edits.DEFAULT_PATH)

    def test_duo_partner_default_path(self):
        import duo_partner
        self._assert_anchored(duo_partner._DEFAULT_PATH)

    def test_ppp_h2n_default_dir(self):
        import ppp_h2n
        self._assert_anchored(ppp_h2n.DEFAULT_DIR)

    def test_ppp_dump_dumps(self):
        import ppp_dump
        self._assert_anchored(ppp_dump.DUMPS)

    def test_suprema_results_session_state(self):
        import suprema_results
        self._assert_anchored(suprema_results._SESSION_STATE)

    def test_villain_stats_shadow_default_log(self):
        import villain_stats_shadow
        self._assert_anchored(villain_stats_shadow._DEFAULT_LOG)

    def test_iniciar_pppoker_live_ancorado_em_repo(self):
        import iniciar_pppoker
        self.assertTrue(os.path.isabs(iniciar_pppoker.LIVE))
        self.assertEqual(
            os.path.normcase(os.path.normpath(iniciar_pppoker.LIVE)),
            os.path.normcase(os.path.normpath(
                os.path.join(iniciar_pppoker.REPO, "logs", "estado_mesa.json"))),
        )


class CompatCaminhoExplicitoTests(unittest.TestCase):
    """Compat: quem passa caminho explícito/absoluto não é afetado pela ancoragem."""

    def test_grade_store_respeita_path_explicito(self):
        import tempfile
        from grade_store import GradeStore
        with tempfile.TemporaryDirectory() as d:
            explicit = os.path.join(d, "minha_grade.json")
            s = GradeStore(path=explicit)
            s.save()
            self.assertTrue(os.path.exists(explicit))
            # o default NÃO foi tocado nem usado:
            import grade_store
            self.assertNotEqual(
                os.path.normcase(os.path.normpath(explicit)),
                os.path.normcase(os.path.normpath(grade_store.DEFAULT_PATH)),
            )

    def test_anchor_preserva_caminho_de_tmp_absoluto(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.jsonl")
            self.assertEqual(app_paths.anchor(p), p)


if __name__ == "__main__":
    unittest.main()
