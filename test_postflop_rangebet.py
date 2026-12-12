"""Guard range-bet pós-flop (Eduardo 03/12, mão _101 JTo em AQ7). O spot real DEVE disparar;
não-PFR, facing-bet, board perigoso, turn, multiway e plano já-agressivo NÃO podem disparar."""
import unittest

import postflop_rangebet_shadow as RB
from postflop_cbet_bb import is_cbet_range_board
from postflop_eval import classify_board

AQ7 = ['Qc', '7c', 'As']          # board de vantagem de range (A-alto, não perigoso)
MONO = ['Kc', '9c', '4c']          # monotone deep = board de PERIGO


class Verdict(unittest.TestCase):
    def _fire(self, **kw):
        base = dict(board=AQ7, aggressor='hero', to_call=0.0, street='FLOP',
                    hero_pos='CO', hero_stack=40, planned_action='check')
        base.update(kw)
        return RB.rangebet_verdict(**base)

    def test_mao_real_dispara(self):
        v = self._fire()
        self.assertIsNotNone(v)
        self.assertEqual(v['would'], 'cbet_small')
        self.assertEqual(v['street'], 'FLOP')
        self.assertTrue(is_cbet_range_board(classify_board(AQ7), stack_bb=40))

    def test_facing_bet_nao_dispara(self):
        self.assertIsNone(self._fire(to_call=3.67))

    def test_nao_PFR_nao_dispara(self):
        self.assertIsNone(self._fire(aggressor='BB'))
        self.assertIsNone(self._fire(aggressor=None))

    def test_plano_ja_agressivo_nao_dispara(self):
        self.assertIsNone(self._fire(planned_action='bet'))
        self.assertIsNone(self._fire(planned_action='raise'))

    def test_board_perigo_nao_dispara(self):
        self.assertFalse(is_cbet_range_board(classify_board(MONO), stack_bb=100))
        self.assertIsNone(self._fire(board=MONO, hero_stack=100))

    def test_turn_nao_dispara(self):
        # street=None -> derivada do board (4 cartas = TURN); range-bet de abertura é só FLOP
        self.assertIsNone(self._fire(board=['Qc', '7c', 'As', '2d'], street=None))

    def test_multiway_claro_nao_dispara(self):
        self.assertIsNone(self._fire(n_active=3))
        self.assertIsNotNone(self._fire(n_active=2))     # HU ainda dispara

    def test_board_medio_nao_dispara(self):
        # 8-9-3: board de range p/ o módulo, mas carta alta < K -> vantagem NÃO é clara -> fora
        self.assertIsNone(self._fire(board=['8d', '9c', '3s']))
        # Q-alto também fica de fora (foco em A/K)
        self.assertIsNone(self._fire(board=['7s', 'Qd', '2d']))

    def test_blind_ou_3bet_OOP_nao_dispara(self):
        # da BB/SB a teoria c-bet vs BB não define freq (hero OOP/3bet) -> fora, mesmo em A/K-alto
        self.assertIsNone(self._fire(board=['Kc', 'Jh', 'As'], hero_pos='BB'))
        self.assertIsNone(self._fire(board=['Kc', 'Jh', 'As'], hero_pos='SB'))
        self.assertIsNotNone(self._fire(board=['Kc', 'Jh', 'As'], hero_pos='BTN'))  # IP opener dispara


class Shadow(unittest.TestCase):
    def test_attach_nao_altera_recomendacao(self):
        adv = {'recommended': 'check', 'plano': 'check', 'x': 9}
        out = RB.attach_shadow(adv, board=AQ7, aggressor='hero', to_call=0.0,
                               hero_pos='CO', hero_stack=40)
        self.assertEqual(out['recommended'], 'check')     # intacto
        self.assertEqual(out['x'], 9)
        self.assertTrue(out['rangebet_shadow']['leak'])
        self.assertEqual(out['rangebet_shadow']['would'], 'cbet_small')

    def test_attach_board_perigo_nao_marca(self):
        adv = {'recommended': 'check'}
        out = RB.attach_shadow(adv, board=MONO, aggressor='hero', to_call=0.0,
                               hero_pos='CO', hero_stack=100)
        self.assertNotIn('rangebet_shadow', out)


if __name__ == '__main__':
    unittest.main(verbosity=2)
