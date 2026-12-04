"""ARM pós-flop (Eduardo 03/12): _apply_postflop_overrides reescreve recommended/sizing.
Anti-spew rebaixa (raise/all-in de dois pares contrafeitos -> fold/call); range-bet sobe
(check -> c-bet pequeno em A/K IP). Mão normal e kill-switch não mexem."""
import os
import unittest

import postflop_advisor as PA

ANTISPEW_HERO = ['7s', '8h']
ANTISPEW_BOARD = ['8d', 'Js', 'Tc', 'Jh']     # JJ(board)+88 contrafeito
RB_HERO = ['Js', 'Td']
RB_BOARD = ['Qc', '7c', 'As']                  # A-alto, board de range


def _info(**kw):
    base = dict(status='ADVICE', recommended='check', caveats=[], pot_bb=5.5)
    base.update(kw)
    return base


class Arm(unittest.TestCase):
    def setUp(self):
        os.environ.pop('NVT_POSFLOP_ARM', None)   # garante armado (default)

    def test_antispew_allin_vira_fold(self):
        out = PA._apply_postflop_overrides(
            _info(recommended='all_in', pot_bb=17.5), hero=ANTISPEW_HERO, board=ANTISPEW_BOARD,
            aggressor=None, to_call=11.55, hero_stack=30, hero_pos='BB', street='TURN')
        self.assertEqual(out['recommended'], 'fold')
        self.assertEqual(out['antispew_armed']['frm'], 'all_in')

    def test_antispew_raise_preco_alto_vira_fold(self):
        # 'cap' + preço ALTO (5.25 de pote 7.0 = 0.75 pote) -> larga a capada
        out = PA._apply_postflop_overrides(
            _info(recommended='raise', pot_bb=7.0), hero=ANTISPEW_HERO, board=ANTISPEW_BOARD,
            aggressor=None, to_call=5.25, hero_stack=30, hero_pos='BB', street='TURN')
        self.assertEqual(out['recommended'], 'fold')

    def test_antispew_raise_preco_barato_vira_call(self):
        # 'cap' + preço BARATO (1.0 de pote 10 = 0.1 pote) -> paga pelo showdown value
        out = PA._apply_postflop_overrides(
            _info(recommended='raise', pot_bb=10.0), hero=ANTISPEW_HERO, board=ANTISPEW_BOARD,
            aggressor=None, to_call=1.0, hero_stack=30, hero_pos='BB', street='TURN')
        self.assertEqual(out['recommended'], 'call')

    def test_rangebet_check_vira_bet(self):
        out = PA._apply_postflop_overrides(
            _info(recommended='check', pot_bb=5.5), hero=RB_HERO, board=RB_BOARD,
            aggressor='hero', to_call=0.0, hero_stack=40, hero_pos='CO', street='FLOP')
        self.assertEqual(out['recommended'], 'bet')
        self.assertAlmostEqual(out['sizing']['fraction'], 0.33, places=2)
        self.assertAlmostEqual(out['sizing']['size_bb'], round(5.5 * 0.33, 2), places=2)
        self.assertEqual(out['rangebet_armed']['to'], 'bet')

    def test_mao_normal_nao_muda(self):
        # AK top pair em A-7-2, aposta legítima -> nada a reescrever
        out = PA._apply_postflop_overrides(
            _info(recommended='bet', pot_bb=6.0), hero=['Ah', 'Kd'], board=['Ac', '7d', '2s'],
            aggressor='hero', to_call=0.0, hero_stack=40, hero_pos='CO', street='FLOP')
        self.assertEqual(out['recommended'], 'bet')
        self.assertNotIn('antispew_armed', out)
        self.assertNotIn('rangebet_armed', out)

    def test_kill_switch_desarma(self):
        os.environ['NVT_POSFLOP_ARM'] = '0'
        try:
            out = PA._apply_postflop_overrides(
                _info(recommended='all_in', pot_bb=17.5), hero=ANTISPEW_HERO, board=ANTISPEW_BOARD,
                aggressor=None, to_call=11.55, hero_stack=30, hero_pos='BB', street='TURN')
            self.assertEqual(out['recommended'], 'all_in')   # desarmado -> intacto
        finally:
            os.environ.pop('NVT_POSFLOP_ARM', None)

    def test_abstain_nao_mexe(self):
        out = PA._apply_postflop_overrides(
            dict(status='ABSTAIN', recommended=None), hero=ANTISPEW_HERO, board=ANTISPEW_BOARD,
            aggressor=None, to_call=11.55, hero_stack=30, hero_pos='BB', street='TURN')
        self.assertEqual(out['recommended'], None)


if __name__ == '__main__':
    unittest.main(verbosity=2)
