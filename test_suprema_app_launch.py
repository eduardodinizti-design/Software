"""F26 — testes de suprema_app_launch (abrir o app da Suprema do cockpit). NUNCA abre o app de
verdade: `launcher`/`running`/`resolver`/`sources` são injetados. Cobre a ordem de resolução,
o 'já aberto' (não reabre), o não-encontrado honesto e o caminho de abertura."""
import unittest

import suprema_app_launch as SAL


class ResolveTests(unittest.TestCase):
    def test_ordem_env_antes_de_registro_e_comum(self):
        got = SAL.resolve_suprema_exe(sources=[lambda: r"C:\env\S.exe",
                                               lambda: r"C:\reg\S.exe",
                                               lambda: SAL.COMMON])
        self.assertEqual(got, r"C:\env\S.exe")

    def test_pula_fonte_vazia_e_fonte_que_explode(self):
        def boom():
            raise RuntimeError("x")
        got = SAL.resolve_suprema_exe(sources=[lambda: None, boom, lambda: r"C:\reg\S.exe"])
        self.assertEqual(got, r"C:\reg\S.exe")

    def test_nada_resolve_devolve_none(self):
        self.assertIsNone(SAL.resolve_suprema_exe(sources=[lambda: None, lambda: None]))


class OpenTests(unittest.TestCase):
    def test_ja_aberto_nao_reabre(self):
        calls = []
        r = SAL.open_suprema(running=lambda: r"C:\Program Files (x86)\SupremaPoker\SupremaPoker.exe",
                             launcher=lambda p: calls.append(p))
        self.assertTrue(r["ok"])
        self.assertTrue(r["already_running"])
        self.assertEqual(calls, [])                      # NÃO reabriu

    def test_abre_quando_nao_esta_rodando(self):
        calls = []
        r = SAL.open_suprema(running=lambda: None,
                             resolver=lambda: r"C:\x\SupremaPoker.exe",
                             launcher=lambda p: calls.append(p))
        self.assertTrue(r["ok"])
        self.assertFalse(r["already_running"])
        self.assertEqual(calls, [r"C:\x\SupremaPoker.exe"])

    def test_nao_encontrado_erro_honesto_sem_abrir(self):
        calls = []
        r = SAL.open_suprema(running=lambda: None, resolver=lambda: None,
                             launcher=lambda p: calls.append(p))
        self.assertFalse(r["ok"])
        self.assertIn(SAL.ENV_VAR, r["error"])
        self.assertEqual(calls, [])

    def test_falha_do_launcher_nao_lanca(self):
        def boom(_p):
            raise OSError("sem permissão")
        r = SAL.open_suprema(running=lambda: None, resolver=lambda: r"C:\x\S.exe", launcher=boom)
        self.assertFalse(r["ok"])
        self.assertIn("falha ao abrir", r["error"])


if __name__ == "__main__":
    unittest.main()
