# -*- coding: utf-8 -*-
"""Regressão do P0 de homologação pós-flop (Camille 15/12): no c-bet IP vs BB em board
baixo CONECTADO, o VALOR CLARO (top_pair+) aposta por proteção+valor em vez de entrar no
check-range. O ar/overcards/2º par/marginal SEGUEM checando (freio do solver mantido =
fork: solver governa marginais). Consenso das 2 refs (guia+solver) medido no scorecard.
Offline, não arma nada."""
import unittest

from postflop_advisor import advise_postflop


def st(pot, tocall, stack=40):
    return dict(pot=dict(pot_bb=pot), to_call=dict(to_call_bb=tocall),
                hero=dict(stack_bb=stack), n_opponents=1)


LOWCONN = ['9c', '8d', '5h']   # board baixo conectado (classificado 'low_connected')
CR = 'CBET_VS_BB_CHECK_RANGE_LOW_CONNECTED'


class ValorApostaEmBoardConectado(unittest.TestCase):
    """O leak P0: valor claro NÃO entra no check-range (aposta por proteção)."""

    def _adv(self, hero):
        return advise_postflop(st(6, 0), hero, LOWCONN, aggressor='hero')

    def test_overpair_aposta(self):
        a = self._adv(['Tc', 'Td'])                 # TT overpair em 985
        self.assertEqual(a['made'], 'overpair')
        self.assertEqual(a['recommended'], 'bet')
        self.assertNotIn(CR, a['caveats'])

    def test_overpair_alto_aposta(self):
        a = self._adv(['Ac', 'Ad'])                 # AA overpair
        self.assertEqual(a['recommended'], 'bet')
        self.assertNotIn(CR, a['caveats'])

    def test_set_aposta(self):
        a = self._adv(['9s', '9h'])                 # set de 9
        self.assertEqual(a['made'], 'set')
        self.assertEqual(a['recommended'], 'bet')
        self.assertNotIn(CR, a['caveats'])


class MarginalEArSeguemChecando(unittest.TestCase):
    """O freio do fork (solver governa marginais) fica INTACTO: ar/2º par checam."""

    def _adv(self, hero):
        return advise_postflop(st(6, 0), hero, LOWCONN, aggressor='hero')

    def test_overcards_checa(self):
        a = self._adv(['Qd', 'Jc'])                 # QJ overcards (sem par)
        self.assertEqual(a['recommended'], 'check')
        self.assertIn(CR, a['caveats'])

    def test_segundo_par_checa(self):
        a = self._adv(['8s', '7c'])                 # 2º par (8) — marginal
        self.assertEqual(a['recommended'], 'check')
        self.assertIn(CR, a['caveats'])

    def test_air_rei_alto_checa(self):
        a = self._adv(['Kd', '2c'])                 # K-alto ar
        self.assertEqual(a['recommended'], 'check')
        self.assertIn(CR, a['caveats'])


if __name__ == '__main__':
    unittest.main()
