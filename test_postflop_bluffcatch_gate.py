# -*- coding: utf-8 -*-
"""Regressão P1 (homolog. pós-flop Camille 15/12 — Lei do Field): o 2º/3º par de verdade
DEFENDE o barril SÓ vs BLUFFER CONHECIDO (profile.aggressive, com read). Sem read
(desconhecido) e vs station/passivo, o FOLD permanece (raise de passivo se acredita).
Travas: não underpair (protege o call-off), HU, não vs overbet/aposta grande de river.
Offline, não arma."""
import unittest

from postflop_advisor import advise_postflop

AGGRO = dict(vpip=28, pfr=24, cbet=70, foldcbet=40, threebet=10)   # lag+cbet_heavy = bluffer
STATION = dict(vpip=48, pfr=8, cbet=30, foldcbet=25)              # fish+station = passivo
GATE = 'BLUFFCATCH_DEFENDE_VS_BLUFFER_CONHECIDO'
FOLD_DEF = 'MARGINAL_BLUFFCATCH_FOLD_DEFAULT_EXPLOITABLE'


def st(pot, tocall, stack=40, hp='BB', vp='BTN'):
    return dict(pot=dict(pot_bb=pot), to_call=dict(to_call_bb=tocall),
                seats=dict(hero=dict(stack_bb=stack), v1=dict(stack_bb=stack, in_hand=True)),
                positions=dict(hero=hp, v1=vp))


def adv(hero, board, villain_stats=None, pot=8.8, tocall=3.3, **kw):
    base = dict(street='FLOP', aggressor='v1', pot_type='single_raised', villain_line=None)
    base.update(kw)
    if villain_stats is not None:
        base['villain_stats'] = villain_stats
    return advise_postflop(st(pot, tocall), hero, board, **base)


SEGUNDO_PAR = (['7h', '6d'], ['As', '7d', '2c'])   # 2º par (7) HU, c-bet 0.6x


class PortaoDoVilao(unittest.TestCase):
    def test_desconhecido_folda(self):
        a = adv(*SEGUNDO_PAR)                         # sem read
        self.assertEqual(a['recommended'], 'fold')
        self.assertIn(FOLD_DEF, a['caveats'])

    def test_bluffer_conhecido_defende(self):
        a = adv(*SEGUNDO_PAR, villain_stats=AGGRO)    # read = bluffer
        self.assertEqual(a['recommended'], 'call')
        self.assertIn(GATE, a['caveats'])

    def test_station_folda(self):
        a = adv(*SEGUNDO_PAR, villain_stats=STATION)  # read = passivo
        self.assertEqual(a['recommended'], 'fold')
        self.assertNotIn(GATE, a['caveats'])


class TravasDoPortao(unittest.TestCase):
    def test_underpair_folda_mesmo_vs_bluffer(self):
        a = adv(['4h', '4d'], ['As', 'Kd', '2c'], villain_stats=AGGRO)
        self.assertEqual(a['made'], 'underpair')
        self.assertEqual(a['recommended'], 'fold')     # protege o call-off

    def test_overbet_folda_mesmo_vs_bluffer(self):
        a = adv(*SEGUNDO_PAR, villain_stats=AGGRO, pot=10, tocall=13)  # overbet
        self.assertEqual(a['recommended'], 'fold')


if __name__ == '__main__':
    unittest.main()
