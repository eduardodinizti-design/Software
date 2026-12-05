"""Testes de `duo_avoid` — anotação em SOMBRA da retirada passiva do DUO.

Importa `nvt_policy` DE VERDADE (não mocka) para garantir que a integração está
certa. Prova central: `advice['recommended']` NUNCA é alterado pela sombra.
"""

import unittest

import duo_avoid
import nvt_policy  # importado de verdade: integração real


PARTNERS = [{'seat': 'seat_3', 'uid': 'uid_parceiro'}]


def base_advice(**over):
    adv = dict(status='ADVICE', recommended='raise', to_call=10,
               caveats=['CAVEAT_ORIGINAL_1', 'CAVEAT_ORIGINAL_2'],
               exploit='algum_exploit')
    adv.update(over)
    return adv


class WouldWithdrawTest(unittest.TestCase):
    def test_parceiro_agressor_to_call_positivo_diz_fold(self):
        adv = base_advice(to_call=10)
        w = duo_avoid.would_withdraw(adv, hero_was_first_aggressor=False, to_call=10)
        self.assertEqual(w['policy'], 'avoid')
        self.assertEqual(w['would_recommend'], 'fold')
        self.assertFalse(w['free'])
        # não mutou a entrada
        self.assertEqual(adv['recommended'], 'raise')
        self.assertNotIn('duo_avoid_shadow', adv)

    def test_de_graca_diz_check(self):
        adv = base_advice(to_call=0)
        w = duo_avoid.would_withdraw(adv, hero_was_first_aggressor=False, to_call=0)
        self.assertEqual(w['policy'], 'avoid')
        self.assertEqual(w['would_recommend'], 'check')
        self.assertTrue(w['free'])

    def test_nos_agressor_diz_honesto(self):
        adv = base_advice()
        w = duo_avoid.would_withdraw(adv, hero_was_first_aggressor=True)
        self.assertEqual(w['policy'], 'play_honest')
        # honesto = mantém a recomendação base (raise), sem exploit
        self.assertEqual(w['would_recommend'], 'raise')

    def test_status_nao_advice_noop(self):
        adv = dict(status='ABSTAIN', recommended='fold')
        self.assertIsNone(duo_avoid.would_withdraw(adv, hero_was_first_aggressor=False))

    def test_nao_dict_noop(self):
        self.assertIsNone(duo_avoid.would_withdraw(None, hero_was_first_aggressor=False))


class AttachAvoidShadowTest(unittest.TestCase):
    def test_sem_parceiros_advice_intacto(self):
        adv = base_advice()
        out = duo_avoid.attach_avoid_shadow(adv, partners_in_hand=[],
                                            hero_was_first_aggressor=False, to_call=10)
        self.assertIs(out, adv)
        self.assertNotIn('duo_avoid_shadow', out)
        self.assertEqual(out['recommended'], 'raise')
        self.assertEqual(out['caveats'], ['CAVEAT_ORIGINAL_1', 'CAVEAT_ORIGINAL_2'])

    def test_parceiro_agressor_to_call_positivo_sombra_fold_recommended_intacto(self):
        adv = base_advice(to_call=10)
        out = duo_avoid.attach_avoid_shadow(adv, partners_in_hand=PARTNERS,
                                            hero_was_first_aggressor=False, to_call=10)
        # SOMBRA diz FOLD...
        self.assertEqual(out['duo_avoid_shadow']['policy'], 'avoid')
        self.assertEqual(out['duo_avoid_shadow']['would_recommend'], 'fold')
        self.assertFalse(out['duo_avoid_shadow']['free'])
        self.assertEqual(out['duo_avoid_shadow']['partners'], PARTNERS)
        self.assertFalse(out['duo_avoid_shadow']['validated'])
        # ...mas o recommended ORIGINAL permanece (prova anti-colusão)
        self.assertEqual(out['recommended'], 'raise')

    def test_de_graca_sombra_check(self):
        adv = base_advice(to_call=0, recommended='bet')
        out = duo_avoid.attach_avoid_shadow(adv, partners_in_hand=PARTNERS,
                                            hero_was_first_aggressor=False, to_call=0)
        self.assertEqual(out['duo_avoid_shadow']['would_recommend'], 'check')
        self.assertTrue(out['duo_avoid_shadow']['free'])
        self.assertEqual(out['recommended'], 'bet')  # inalterado

    def test_nos_agressor_sombra_honesto_sem_exploit_keys(self):
        adv = base_advice()
        out = duo_avoid.attach_avoid_shadow(adv, partners_in_hand=PARTNERS,
                                            hero_was_first_aggressor=True)
        self.assertEqual(out['duo_avoid_shadow']['policy'], 'play_honest')
        self.assertEqual(out['duo_avoid_shadow']['would_recommend'], 'raise')
        # a sombra só reporta policy/would_recommend/free: não carrega exploit keys
        self.assertNotIn('exploit', out['duo_avoid_shadow'])
        self.assertNotIn('exploit_bot', out['duo_avoid_shadow'])
        self.assertEqual(out['recommended'], 'raise')

    def test_status_nao_advice_noop(self):
        adv = dict(status='ABSTAIN', recommended='fold', caveats=['X'])
        out = duo_avoid.attach_avoid_shadow(adv, partners_in_hand=PARTNERS,
                                            hero_was_first_aggressor=False, to_call=10)
        self.assertNotIn('duo_avoid_shadow', out)
        self.assertEqual(out['recommended'], 'fold')
        self.assertEqual(out['caveats'], ['X'])

    def test_nao_dict_noop(self):
        self.assertIsNone(duo_avoid.attach_avoid_shadow(
            None, partners_in_hand=PARTNERS, hero_was_first_aggressor=False))

    def test_caveats_preservados_e_acrescentado(self):
        adv = base_advice()
        out = duo_avoid.attach_avoid_shadow(adv, partners_in_hand=PARTNERS,
                                            hero_was_first_aggressor=False, to_call=10)
        self.assertEqual(out['caveats'],
                         ['CAVEAT_ORIGINAL_1', 'CAVEAT_ORIGINAL_2', 'DUO_AVOID_SHADOW'])

    def test_sem_caveats_originais_cria_lista(self):
        adv = dict(status='ADVICE', recommended='call', to_call=5)
        out = duo_avoid.attach_avoid_shadow(adv, partners_in_hand=PARTNERS,
                                            hero_was_first_aggressor=False, to_call=5)
        self.assertEqual(out['caveats'], ['DUO_AVOID_SHADOW'])
        self.assertEqual(out['recommended'], 'call')


if __name__ == '__main__':
    unittest.main()
