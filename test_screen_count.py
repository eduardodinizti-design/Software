"""TRAVA do contador cross-plataforma de telas (motor de aceleração): report por plataforma + total
soma as frescas, ignora as paradas, nunca devolve 0."""
import os
import tempfile
import unittest

import screen_count as SC


class ScreenCount(unittest.TestCase):
    def test_report_e_total_soma_plataformas(self):
        with tempfile.TemporaryDirectory() as d:
            SC.report('SUPREMA', 2, dir=d, now=1000.0)
            SC.report('PPPOKER', 3, dir=d, now=1000.0)
            self.assertEqual(SC.total(dir=d, now=1000.0), 5)     # 2 + 3 telas

    def test_ignora_plataforma_parada(self):
        with tempfile.TemporaryDirectory() as d:
            SC.report('SUPREMA', 2, dir=d, now=1000.0)
            SC.report('PPPOKER', 3, dir=d, now=900.0)            # 100s velho -> parada
            self.assertEqual(SC.total(dir=d, now=1000.0, fresh_s=25.0), 2)  # só a Suprema conta

    def test_nunca_zero(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(SC.total(dir=d, now=1000.0), 1)     # vazio -> default 1 (nunca 0)
            SC.report('PPPOKER', 0, dir=d, now=1000.0)
            self.assertEqual(SC.total(dir=d, now=1000.0), 1)     # soma 0 -> default 1

    def test_report_atualiza_mesma_plataforma(self):
        with tempfile.TemporaryDirectory() as d:
            SC.report('PPPOKER', 4, dir=d, now=1000.0)
            SC.report('PPPOKER', 2, dir=d, now=1001.0)           # mesma plataforma -> sobrescreve
            self.assertEqual(SC.total(dir=d, now=1001.0), 2)

    def test_dir_ausente_nao_quebra(self):
        self.assertEqual(SC.total(dir=os.path.join('nao', 'existe'), now=1.0), 1)


if __name__ == '__main__':
    unittest.main()
