"""TRAVA da LEI DAS CORES na FONTE CANÔNICA ÚNICA (tag_colors). Cobre o mapa INTEIRO, os apelidos,
a normalização (acento/caixa) e o SEM COR. Falha se alguém mudar uma cor da LEI.

MAPA (destino aprovado pelo Eduardo):
  🟡 bote (bot) · 🔵 bom (=reg) · 🔴 amigo (nvt apelido) · 🟣 fish (station apelido)
  🟠 maníaco (normaliza acento/caixa) · ⬜ nit (durinho apelido) · 🟢 verde RESERVADO
  sem tag / desconhecido -> SEM COR (None, distinto do nit ⬜).
"""
import unittest

import tag_colors as tc


class PaletteCase(unittest.TestCase):
    def test_mapa_inteiro_exato(self):
        self.assertEqual(tc.LEI_DAS_CORES, {
            "bote": "yellow",
            "bom": "blue",
            "amigo": "red",
            "fish": "purple",
            "maníaco": "orange",
            "nit": "white",
        })

    def test_cada_tag_canonica(self):
        self.assertEqual(tc.color_for_tag("bote"), "yellow")
        self.assertEqual(tc.color_for_tag("bom"), "blue")
        self.assertEqual(tc.color_for_tag("amigo"), "red")
        self.assertEqual(tc.color_for_tag("fish"), "purple")
        self.assertEqual(tc.color_for_tag("maníaco"), "orange")
        self.assertEqual(tc.color_for_tag("nit"), "white")

    def test_apelidos(self):
        # bot->bote, reg->bom (overlap com tag_plan) + os NOVOS: nvt->amigo, station->fish, durinho->nit
        self.assertEqual(tc.color_for_tag("bot"), "yellow")
        self.assertEqual(tc.color_for_tag("robô"), "yellow")
        self.assertEqual(tc.color_for_tag("reg"), "blue")
        self.assertEqual(tc.color_for_tag("forte"), "blue")
        self.assertEqual(tc.color_for_tag("nvt"), "red")
        self.assertEqual(tc.color_for_tag("parceiro"), "red")
        self.assertEqual(tc.color_for_tag("station"), "purple")
        self.assertEqual(tc.color_for_tag("paga_tudo"), "purple")
        self.assertEqual(tc.color_for_tag("durinho"), "white")

    def test_normalizacao_acento_e_caixa(self):
        for v in ("maniaco", "MANÍACO", "Maniaco", "  Maníaco  ", "MANIACO"):
            self.assertEqual(tc.color_for_tag(v), "orange", v)

    def test_normalize_devolve_canonica(self):
        self.assertEqual(tc.normalize("station"), "fish")
        self.assertEqual(tc.normalize("nvt"), "amigo")
        self.assertEqual(tc.normalize("MANIACO"), "maníaco")
        self.assertIsNone(tc.normalize("xyz"))
        self.assertIsNone(tc.normalize(None))

    def test_verde_reservado(self):
        self.assertNotIn("green", tc.LEI_DAS_CORES.values())

    def test_sem_cor(self):
        # sem tag / desconhecido -> None (SEM COR), != 'white' (nit) e != 'gray'
        for v in (None, "", "   ", "qualquer_coisa", "xyz", "peixe"):
            self.assertIsNone(tc.color_for_tag(v), repr(v))


if __name__ == "__main__":
    unittest.main()
