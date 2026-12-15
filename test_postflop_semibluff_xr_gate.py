# -*- coding: utf-8 -*-
"""Regressão: semi-bluff CHECK-RAISE só pelo PORTÃO DO VILÃO (homolog. Camille 15/12).
Condições: (1) só vs vilão CONHECIDO foldável (reg/lag), nunca station/passivo/desconhecido;
(2) só combo draw com equity real (underpair+FD / overcards+FD/OESD), sem air puro; (3) HU;
(4) sizing = o padrão do check-raise (min(to_call*3, cap)); shadow, não arma. Ancorado no
underpair+FD, que isola o gate novo (CHECK_RAISE_SEMIBLUFF_VS_FOLDAVEL)."""
import unittest

from postflop_advisor import advise_postflop

REG = dict(vpip=22, pfr=18, cbet=60, foldcbet=58, threebet=6)   # reg que folda a raise
STATION = dict(vpip=48, pfr=8, cbet=30, foldcbet=22)            # station (nunca folda)
XR = 'CHECK_RAISE_SEMIBLUFF_VS_FOLDAVEL'

UNDERPAIR_FD = (['4s', '4c'], ['Ac', 'Tc', '5c'])   # 44 underpair + flush draw (clubs)
AIR = (['Ad', '2h'], ['Ks', '9d', '4c'])            # air sem draw


def st(pot, tocall, stack=40, v2=False):
    s = dict(pot=dict(pot_bb=pot), to_call=dict(to_call_bb=tocall),
             seats=dict(hero=dict(stack_bb=stack), v1=dict(stack_bb=stack, in_hand=True)),
             positions=dict(hero='BB', v1='BTN'))
    if v2:
        s['seats']['v2'] = dict(stack_bb=stack, in_hand=True)
        s['positions']['v2'] = 'SB'
    return s


def adv(hero, board, villain_stats=None, v2=False):
    kw = dict(street='FLOP', aggressor='v1', pot_type='single_raised', villain_line=None)
    if villain_stats is not None:
        kw['villain_stats'] = villain_stats
    if v2:
        kw['villains'] = 2
    return advise_postflop(st(8.8, 3.3, v2=v2), hero, board, **kw)


class PortaoDoSemiBluffXR(unittest.TestCase):
    def test_foldavel_reg_check_raisa(self):
        a = adv(*UNDERPAIR_FD, villain_stats=REG)
        self.assertEqual(a['recommended'], 'raise')
        self.assertIn(XR, a['caveats'])

    def test_desconhecido_nao_blefa(self):
        a = adv(*UNDERPAIR_FD)                       # sem read
        self.assertNotEqual(a['recommended'], 'raise')
        self.assertNotIn(XR, a['caveats'])

    def test_station_nao_blefa(self):
        a = adv(*UNDERPAIR_FD, villain_stats=STATION)
        self.assertNotEqual(a['recommended'], 'raise')
        self.assertNotIn(XR, a['caveats'])


class TravasDoSemiBluffXR(unittest.TestCase):
    def test_multiway_nao_blefa_mesmo_vs_reg(self):   # HU only
        a = adv(*UNDERPAIR_FD, villain_stats=REG, v2=True)
        self.assertNotIn(XR, a['caveats'])

    def test_air_puro_nao_blefa_mesmo_vs_reg(self):   # sem draw real
        a = adv(*AIR, villain_stats=REG)
        self.assertNotIn(XR, a['caveats'])

    def test_sizing_e_o_padrao(self):                 # min(to_call*3, cap): sem tamanho novo inventado
        a = adv(*UNDERPAIR_FD, villain_stats=REG)
        self.assertGreater(a['sizing']['size_bb'], 0)
        self.assertLessEqual(a['sizing']['size_bb'], round(3.3 * 3, 1))   # <= to_call*3


if __name__ == '__main__':
    unittest.main()
