"""P0-1 (auditoria Camille): ÁRVORE DE REFERÊNCIA não pode receber autoridade de
EXECUÇÃO. Uma árvore de estudo/solve offline tem `node_id` e, por isso, ganhava
`authority=REFERENCE` no decision_contract só por `has_node` — virando EXECUTÁVEL
(pocket pairs 22-99 pagando um 3bet em CO vs SB 50bb).

Correção: a árvore (origin=CONTEXTUAL_TREE_REFERENCE) é CONSULTIVA e NUNCA é autoridade
de commit. A LEI premium (SAFETY_PREMIUM) segue commitando mão premium — independente
da árvore (P4 intacta). Lookup ganhou TETO de distância contextual (sem aproximação
arbitrária). Cobre TT, JJ, AQ, QQ, AA em 3-bet, incluindo CO vs SB 50bb.
"""
import unittest

import commit_authority as ca
import decision_contract as dc
from preflop_advisor import PreflopAdvisor
from test_preflop_advisor import pack_with_node

_CARDS = {'TT': ['Ts', 'Th'], 'JJ': ['Js', 'Jh'], 'QQ': ['Qs', 'Qh'],
          'AA': ['As', 'Ah'], 'AQ': ['As', 'Qh'],
          '22': ['2s', '2h'], 'A5s': ['As', '5s']}


class P01ArvoreNaoExecutavel(unittest.TestCase):
    def setUp(self):
        self.a = PreflopAdvisor(pack_with_node())

    def _tree(self, cards, stack=50.0):
        return self.a.advise(hero_cards=list(cards), hero_position='CO', stack_bb=stack,
                             scenario='vs_3bet', aggressor='SB',
                             effective_stack_bb=stack, to_beat=7.5, to_call=5.)

    # ---- invariante preservado: a árvore casa e é SEMPRE consultiva --------------
    def test_arvore_casa_mas_nunca_e_executavel(self):
        for lbl in ('TT', 'JJ', 'AQ', 'QQ', 'AA'):
            r = self._tree(_CARDS[lbl])
            self.assertEqual(r['origin'], 'CONTEXTUAL_TREE_REFERENCE', lbl)
            self.assertFalse(r['validated'], lbl)
            self.assertFalse(r['execution_allowed'], lbl)

    # ---- CORE: o contrato NÃO dá mais REFERENCE/VALIDATED a uma árvore -----------
    def test_contrato_nao_autoriza_arvore_em_call_nem_allin(self):
        for lbl in ('TT', 'JJ', 'AQ', 'QQ', 'AA', '22', 'A5s'):
            r = self._tree(_CARDS[lbl])
            for action in ('CALL', 'ALL_IN'):
                v = dc.evaluate(r, action=action, hero_cards=_CARDS[lbl])
                self.assertNotIn(v['authority'], ('REFERENCE', 'VALIDATED'),
                                 f'{lbl}/{action}: árvore virou autoridade de nó')
                self.assertFalse(v['execution_allowed'], f'{lbl}/{action}')
                self.assertIn('REFERENCIA_ARVORE_CONSULTIVA_NAO_EXECUTAVEL', v['blockers'],
                              f'{lbl}/{action}')

    # ---- P4 INTACTA: premium ainda commita — mas pela LEI, não pela árvore -------
    def test_premium_commita_por_safety_premium_nao_pela_arvore(self):
        for lbl in ('TT', 'JJ', 'AQ', 'QQ', 'AA'):
            r = self._tree(_CARDS[lbl])
            self.assertEqual(ca.commit_authority_label(r, to_call_bb=5., hero_cards=_CARDS[lbl]),
                             'SAFETY_PREMIUM', lbl)
            self.assertTrue(ca.commit_authorized(r, to_call_bb=5., hero_cards=_CARDS[lbl]), lbl)

    # ---- BYPASS FECHADO: não-premium perde a autoridade indevida da árvore -------
    def test_nao_premium_perde_autoridade_e_rebaixa(self):
        for lbl in ('22', 'A5s'):
            r = self._tree(_CARDS[lbl])
            self.assertEqual(r['origin'], 'CONTEXTUAL_TREE_REFERENCE', lbl)
            # antes do fix: commit_authorized=True (REFERENCE). Agora: rebaixa pro piso seguro.
            self.assertFalse(ca.commit_authorized(r, to_call_bb=5., hero_cards=_CARDS[lbl]), lbl)
            # label = autoridade do contrato: 'NONE' (não REFERENCE/VALIDATED/SAFETY_PREMIUM)
            self.assertEqual(ca.commit_authority_label(r, to_call_bb=5., hero_cards=_CARDS[lbl]),
                             'NONE', lbl)

    # ---- TETO de distância contextual: aproximação absurda cai no fluxo normal ----
    def test_limite_distancia_rejeita_aproximacao_arbitraria(self):
        # 1000bb está >3x acima do nó mais fundo (200) -> rejeitado -> fluxo normal.
        far = self.a.advise(hero_cards=['As', 'Ah'], hero_position='CO', stack_bb=1000,
                            scenario='vs_3bet', aggressor='SB', effective_stack_bb=1000.,
                            to_beat=7.5, to_call=5., reference_tree_study=True)
        self.assertNotEqual(far.get('origin'), 'CONTEXTUAL_TREE_REFERENCE')

    def test_limite_distancia_preserva_bucket_validado_500bb(self):
        # 500bb (ln 2.5 < ln 3) continua casando o nó 200 como referência bucketizada.
        near = self.a.advise(hero_cards=['As', 'Ah'], hero_position='CO', stack_bb=500,
                             scenario='vs_3bet', aggressor='SB', effective_stack_bb=500.,
                             to_beat=7.5, to_call=5., reference_tree_study=True)
        self.assertEqual(near['origin'], 'CONTEXTUAL_TREE_REFERENCE')
        self.assertTrue(near['bucketed'])
        self.assertFalse(near['execution_allowed'])

    # ---- regressão: sem scenario, nó VALIDADO normal segue funcionando -----------
    def test_no_validado_normal_inalterado(self):
        r = self.a.advise(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=25)
        self.assertEqual(r['status'], 'ADVICE')
        self.assertNotEqual(r.get('origin'), 'CONTEXTUAL_TREE_REFERENCE')
        v = dc.evaluate(r, action=r['recommended'].upper() if r.get('recommended') else 'CALL',
                        hero_cards=['As', 'Ac'])
        # um nó validado real mantém sua autoridade (não foi tocado pelo fix)
        self.assertIn(v['authority'], ('VALIDATED', 'REFERENCE', 'SAFETY_PREMIUM', 'CALL_OFF'))


if __name__ == '__main__':
    unittest.main()
