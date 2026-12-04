"""Guard anti-spew pós-flop (Eduardo 03/12, mão 3933). O caso real DEVE disparar; mãos de
valor legítimo NÃO podem disparar (senão a regra viraria nit e passaria a largar valor)."""
import unittest

from postflop_eval import counterfeit_two_pair
import postflop_antispew as AS

# Mão real do Eduardo: turn 8d Js Tc Jh, hero 7s 8h (JJ do board + 88 de fundo).
HERO = ['7s', '8h']
TURN = ['8d', 'Js', 'Tc', 'Jh']


class Detector(unittest.TestCase):
    def test_mao_real_e_contrafeita(self):
        self.assertTrue(counterfeit_two_pair(HERO, TURN))

    def test_overpair_mais_board_NAO_e_contrafeito(self):
        # QQ em JJT8 = damas e valetes (Q>T): valor legítimo, não dispara.
        self.assertFalse(counterfeit_two_pair(['Qc', 'Qd'], TURN))

    def test_top_two_NAO_e_contrafeito(self):
        # AT em JJT8 = valetes e dezes (par próprio = topo não-pareado): não dispara.
        self.assertFalse(counterfeit_two_pair(['Ad', 'Tc'], ['8d', 'Js', '9c', 'Jh']))

    def test_dois_pares_reais_board_nao_pareado(self):
        # T8 em J-T-8 (board sem par): dois pares legítimos, não dispara.
        self.assertFalse(counterfeit_two_pair(['Th', '8c'], ['Jd', 'Ts', '8s']))

    def test_board_two_pair_hero_so_kicker(self):
        # board com DOIS pares (JJ88), hero A-high: é board_two_pair, não este caso.
        self.assertFalse(counterfeit_two_pair(['Ac', '2d'], ['8d', 'Js', '8c', 'Jh']))

    def test_par_simples_nao_dispara(self):
        self.assertFalse(counterfeit_two_pair(['Ac', 'Kd'], ['8d', 'Js', 'Tc']))


class Verdict(unittest.TestCase):
    def test_turn_raise_vira_cap(self):
        v = AS.antispew_verdict(HERO, TURN, action='raise', street='TURN')
        self.assertIsNotNone(v)
        self.assertEqual(v['would'], 'cap')
        self.assertEqual(v['severity'], 'medium')

    def test_all_in_vira_fold(self):
        v = AS.antispew_verdict(HERO, TURN, action='all_in', street='TURN')
        self.assertIsNotNone(v)
        self.assertEqual(v['would'], 'fold')
        self.assertEqual(v['severity'], 'high')

    def test_passivo_nunca_dispara(self):
        self.assertIsNone(AS.antispew_verdict(HERO, TURN, action='call', street='TURN'))
        self.assertIsNone(AS.antispew_verdict(HERO, TURN, action='check', street='TURN'))
        self.assertIsNone(AS.antispew_verdict(HERO, TURN, action='fold', street='TURN'))

    def test_valor_legitimo_nao_dispara(self):
        self.assertIsNone(AS.antispew_verdict(['Qc', 'Qd'], TURN, action='all_in', street='TURN'))


class Shadow(unittest.TestCase):
    def test_attach_nao_altera_recomendacao(self):
        adv = {'recommended': 'all_in', 'plano': 'all_in', 'extra': 1}
        out = AS.attach_shadow(adv, HERO, TURN, street='TURN')
        self.assertEqual(out['recommended'], 'all_in')          # intacto
        self.assertEqual(out['extra'], 1)
        self.assertTrue(out['antispew_shadow']['leak'])
        self.assertEqual(out['antispew_shadow']['would'], 'fold')

    def test_attach_valor_legitimo_nao_marca(self):
        adv = {'recommended': 'all_in'}
        out = AS.attach_shadow(adv, ['Qc', 'Qd'], TURN, street='TURN')
        self.assertNotIn('antispew_shadow', out)


if __name__ == '__main__':
    unittest.main(verbosity=2)
