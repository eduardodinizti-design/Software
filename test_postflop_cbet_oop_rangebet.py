# -*- coding: utf-8 -*-
"""Regressão cbet_oop (homolog. Camille 15/12): o override de range-bet (rangebet_shadow,
declarado "PFR EM POSIÇÃO") vazava p/ OOP e pisava o check OOP do núcleo -> sobre-agressão
(pior família do scorecard, 57%). Fix: o override só range-beta quando NÃO está provadamente
OOP. OOP air/marginal volta a CHECAR; IP e posição desconhecida seguem podendo range-betar.
Offline, não arma."""
import unittest

from postflop_advisor import advise_postflop

RB = 'RANGEBET_CBET_SMALL'


def lead(hp, vp, board, hero, pot=5.5, stack=40):
    ts = dict(pot=dict(pot_bb=pot), to_call=dict(to_call_bb=0.0),
              seats=dict(hero=dict(stack_bb=stack), v1=dict(stack_bb=stack, in_hand=True)),
              positions=dict(hero=hp, v1=vp))
    return advise_postflop(ts, hero, board, street='FLOP', aggressor='hero',
                           pot_type='single_raised')


class RangeBetNaoVazaOOP(unittest.TestCase):
    def test_oop_air_board_molhado_checa(self):          # CO (OOP) vs BTN
        a = lead('CO', 'BTN', ['Kh', '9h', '6c'], ['As', '3s'])   # air, board molhado
        self.assertEqual(a['recommended'], 'check')
        self.assertNotIn(RB, a['caveats'])

    def test_oop_underpair_checa(self):
        a = lead('CO', 'BTN', ['As', 'Qd', '9c'], ['8s', '8c'])   # underpair OOP
        self.assertEqual(a['recommended'], 'check')
        self.assertNotIn(RB, a['caveats'])


class RangeBetPreservadoIP(unittest.TestCase):
    def test_ip_air_ainda_aposta(self):                  # BTN (IP) vs BB
        a = lead('BTN', 'BB', ['Qc', 'Jd', '5h'], ['Ah', '8h'])   # air IP em board pró-PFR
        self.assertEqual(a['recommended'], 'bet')         # c-beta normalmente IP


if __name__ == '__main__':
    unittest.main()
