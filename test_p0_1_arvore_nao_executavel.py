# -*- coding: utf-8 -*-
"""SPEC 1 v4 — E-P0-1 (árvore de referência NÃO é executável) + R-P0-2 (teto de distância).

Invariante central (P0-1): um conselho vindo de uma ÁRVORE DE ESTUDO/SOLVE offline
(origin='CONTEXTUAL_TREE_REFERENCE', validated=False, execution_allowed=False) TEM node_id,
mas NUNCA é autoridade de commit — antes do fix ganhava authority=REFERENCE só por has_node.
Depois do fix: decision_contract.evaluate() devolve authority=NONE com o blocker
REFERENCIA_ARVORE_CONSULTIVA_NAO_EXECUTAVEL, e commit_authority.commit_authorized() NÃO
libera via REFERENCE. O carve-out premium (TT+/AK/AQ) é preservado por DESENHO (P4 intacta):
premium commita pela LEI "premium sempre commita", não pela árvore.

Testes pack-free: contrato + TreeBook com registros sintéticos. T1–T8 e T11 aqui.
T9 (P4, 19 casos)  -> test_preflop_fallback_hand_aware.py (rodar COM packs).
T10 (P0.3, 42 casos) -> test_preflop_cold3bet_deep.py (rodar COM packs).
"""
import math
import unittest

import decision_contract as DC
import commit_authority as CA
from preflop_tree_book import TreeBook, MAX_CONTEXT_DISTANCE

BLOCKER = 'REFERENCIA_ARVORE_CONSULTIVA_NAO_EXECUTAVEL'

# mãos
P55 = ['5h', '5c']    # par baixo NÃO-premium
P76s = ['7h', '6h']   # conector suited NÃO-premium
JJ = ['Jh', 'Jc']     # premium (TT+)
TT = ['Th', 'Tc']     # premium (fronteira TT+)
AA = ['Ah', 'Ad']
KK = ['Kh', 'Kd']
QQ = ['Qh', 'Qd']
AKs = ['Ah', 'Kh']
AKo = ['Ah', 'Kd']
AQo = ['Ah', 'Qd']

# os 5 nós de árvore (famílias reais de preflop_study._family)
TREE_NODES = [
    'two_limps_BTN_50bb',
    'open_two_callers_BB_40bb',
    'CO_vs_SB_3bet_50bb',
    'SB_vs_CO_4bet_50bb',
    'SB_vs_CO_4bet_25bb',
]


def tree_advice(node_id, hero_cards, recommended='four_bet', **extra):
    """Emula o conselho que preflop_advisor._tree_answer emite (preflop_advisor.py:872-886):
    único produtor que seta origin='CONTEXTUAL_TREE_REFERENCE'."""
    return dict(status='ADVICE', recommended=recommended,
                origin='CONTEXTUAL_TREE_REFERENCE', node_id=node_id,
                hero_cards=list(hero_cards), validated=False,
                execution_allowed=False, **extra)


def ev(advice, cards, action='CALL'):
    return DC.evaluate(advice, action=action, hero_cards=list(cards),
                       action_available=True, call_margin=0.0)


class ArvoreNaoExecutavel(unittest.TestCase):
    """T1–T5: cada nó de árvore, mão NÃO-premium -> NONE + blocker; commit NÃO autorizado."""

    def _assert_nao_executavel(self, node_id, cards=P55):
        adv = tree_advice(node_id, cards)
        v = ev(adv, cards)
        self.assertNotEqual(v['authority'], 'REFERENCE',
                            '%s: árvore NÃO pode virar REFERENCE' % node_id)
        self.assertEqual(v['authority'], 'NONE', node_id)
        self.assertFalse(v['execution_allowed'], node_id)
        self.assertIn(BLOCKER, v['blockers'], node_id)
        self.assertFalse(CA.commit_authorized(adv, to_call_bb=10.0, hero_cards=cards),
                         '%s: commit_authorized NÃO pode liberar via árvore' % node_id)
        self.assertEqual(CA.commit_authority_label(adv, to_call_bb=10.0, hero_cards=cards),
                         'NONE', node_id)

    def test_T1_two_limps_BTN(self):
        self._assert_nao_executavel('two_limps_BTN_50bb')

    def test_T2_open_two_callers_BB(self):
        self._assert_nao_executavel('open_two_callers_BB_40bb')

    def test_T3_CO_vs_SB_3bet(self):
        self._assert_nao_executavel('CO_vs_SB_3bet_50bb')

    def test_T4_SB_vs_CO_4bet_50bb(self):
        self._assert_nao_executavel('SB_vs_CO_4bet_50bb')

    def test_T5_SB_vs_CO_4bet_25bb(self):
        self._assert_nao_executavel('SB_vs_CO_4bet_25bb')

    # §4.4 TOP-UP (teste novo T12 -> cenários T1–T5 da spec): os 5 nós EXECUTÁVEIS,
    # incluindo 80bb/200bb (ausentes antes). Mesma invariante forte, mão NÃO-premium (55) +
    # to_call_bb=10 (>=2bb, isola o carve-out de small-commit). CO_vs_SB_3bet (50/80) e
    # SB_vs_CO_4bet (50/80/200) NÃO viram REFERENCE e NÃO autorizam commit via REFERENCE.
    def test_T12_spec_T1_a_T5_cinco_nos_incl_80_200(self):
        for node_id in ('CO_vs_SB_3bet_50bb', 'CO_vs_SB_3bet_80bb',
                        'SB_vs_CO_4bet_50bb', 'SB_vs_CO_4bet_80bb', 'SB_vs_CO_4bet_200bb'):
            self._assert_nao_executavel(node_id)


class VsQuatroBetPremiumEInvarianteForte(unittest.TestCase):
    """T6: vs_4bet_or_more. A árvore JAMAIS vira REFERENCE, nem para JJ/TT; o commit de
    JJ/TT vem do CARVE-OUT premium (cards), não da árvore. Mão não-premium no mesmo spot
    = invariante forte (NONE + blocker + commit negado)."""

    def test_T6a_premium_nao_vira_reference_mas_commita_por_carveout(self):
        for cards in (JJ, TT):
            adv = tree_advice('SB_vs_CO_4bet_50bb', cards)
            v = ev(adv, cards)
            self.assertNotEqual(v['authority'], 'REFERENCE')   # árvore não é referência
            self.assertEqual(v['authority'], 'NONE')
            self.assertIn(BLOCKER, v['blockers'])
            # premium commita pela LEI "premium sempre commita" (carve-out em cards)
            self.assertTrue(CA.commit_authorized(adv, to_call_bb=12.0, hero_cards=cards))
            self.assertEqual(CA.commit_authority_label(adv, to_call_bb=12.0, hero_cards=cards),
                             'SAFETY_PREMIUM')

    def test_T6b_nao_premium_mesma_spot_invariante_forte(self):
        adv = tree_advice('SB_vs_CO_4bet_50bb', P76s)
        v = ev(adv, P76s)
        self.assertEqual(v['authority'], 'NONE')
        self.assertIn(BLOCKER, v['blockers'])
        self.assertFalse(CA.commit_authorized(adv, to_call_bb=12.0, hero_cards=P76s))


def _syn_node(node_id, eff, to_beat, hand='AA'):
    """Nó sintético mínimo aceito por TreeBook.lookup (sem revalidação no __init__)."""
    return dict(
        id=node_id, research_only=False,
        context=dict(scenario='vs_3bet', hero_position='CO', aggressor='SB',
                     limpers=[], callers=[], effective_stack_bb=float(eff),
                     to_beat=float(to_beat)),
        hands={hand: [dict(label='call', frequency=1.0)]},
        source=dict(model='test-model'),
    )


def _ctx(eff, to_beat):
    return dict(scenario='vs_3bet', hero_position='CO', aggressor='SB',
                limpers=[], callers=[], effective_stack_bb=float(eff),
                to_beat=float(to_beat))


class TetoDistanciaContextual(unittest.TestCase):
    """T7–T8 (R-P0-2): TETO MAX_CONTEXT_DISTANCE=ln(3). Dentro do teto -> devolve o nó;
    aproximação longe demais -> None (o advise segue o fluxo normal, sem inventar referência)."""

    def test_T7_dentro_do_teto_devolve_no(self):
        book = TreeBook(records=[_syn_node('N50', 50, 9.0)])
        # observado == referência: score 0 <= ln(3) -> devolve o nó
        res = book.lookup(['As', 'Ad'], _ctx(50, 9.0))
        self.assertIsNotNone(res)
        self.assertEqual(res['id'], 'N50')
        # ~2x profundidade + to_beat igual: ln(2)=0.693 <= ln(3) -> ainda devolve
        res2 = book.lookup(['As', 'Ad'], _ctx(100, 9.0))
        self.assertIsNotNone(res2)

    def test_T8_longe_demais_devolve_none(self):
        book = TreeBook(records=[_syn_node('N50', 50, 9.0)])
        # 200bb vs 50bb: ln(4)=1.386 > ln(3)=1.0986 -> None
        self.assertGreater(abs(math.log(200 / 50.0)), MAX_CONTEXT_DISTANCE)
        self.assertIsNone(book.lookup(['As', 'Ad'], _ctx(200, 9.0)))
        # soma: 2.5x prof (ln2.5=0.916) + to_beat 1.5x (ln1.5=0.405) = 1.321 > ln(3) -> None
        self.assertIsNone(book.lookup(['As', 'Ad'], _ctx(125, 13.5)))


class PremiumPreservado(unittest.TestCase):
    """T11: AA/KK/QQ/AK (e TT, AQ) seguem autorizados a commitar MESMO vindo de árvore —
    carve-out premium (P4) intacto. Avaliado no nível de commit_authority (a autoridade real)."""

    def test_T11_premium_commita_via_carveout(self):
        for cards in (AA, KK, QQ, JJ, TT, AKs, AKo, AQo):
            adv = tree_advice('CO_vs_SB_3bet_50bb', cards, recommended='all_in')
            self.assertTrue(CA.commit_authorized(adv, to_call_bb=20.0, hero_cards=cards),
                            'premium %s deve commitar' % cards)
            self.assertEqual(CA.commit_authority_label(adv, to_call_bb=20.0, hero_cards=cards),
                             'SAFETY_PREMIUM', 'premium %s' % cards)


# --- §4.4 TOP-UP (teste novo T13 -> cenários T7+T8 da spec): TETO enumerado -----------------
def _syn_node_scn(node_id, scenario, hero, aggr, eff, to_beat, research_only=False, hand='AA'):
    """Nó sintético por CENÁRIO (vs_3bet/vs_4bet), opcionalmente research_only."""
    return dict(
        id=node_id, research_only=research_only,
        context=dict(scenario=scenario, hero_position=hero, aggressor=aggr,
                     limpers=[], callers=[], effective_stack_bb=float(eff),
                     to_beat=float(to_beat)),
        hands={hand: [dict(label='call', frequency=1.0)]},
        source=dict(model='test-model'),
    )


def _ctx_scn(scenario, hero, aggr, eff, to_beat, **extra):
    return dict(scenario=scenario, hero_position=hero, aggressor=aggr,
                limpers=[], callers=[], effective_stack_bb=float(eff),
                to_beat=float(to_beat), **extra)


class TetoDistanciaEnumerado(unittest.TestCase):
    """T13 = T7 (fora do teto -> None) + T8 (dentro -> casa), casos ENUMERADOS do §4.4.
    Book: vs_3bet 50/80 (ao vivo) + vs_3bet 200 (estudo/research_only) + vs_4bet 200 (ao vivo)."""

    def _book(self):
        return TreeBook(records=[
            _syn_node_scn('N3b50', 'vs_3bet', 'CO', 'SB', 50, 9.0),
            _syn_node_scn('N3b80', 'vs_3bet', 'CO', 'SB', 80, 9.0),
            _syn_node_scn('N3b200study', 'vs_3bet', 'CO', 'SB', 200, 9.0, research_only=True),
            _syn_node_scn('N4b200', 'vs_4bet', 'SB', 'CO', 200, 9.0),
        ])

    def test_T13_spec_T7_fora_do_teto_None(self):
        book = self._book()
        AA = ['As', 'Ad']
        # 15bb ao vivo vs_3bet -> casa 50 (score 1,2040 < 1,674 do 80) -> None
        self.assertAlmostEqual(abs(math.log(15 / 50.0)), 1.2040, places=4)
        self.assertIsNone(book.lookup(AA, _ctx_scn('vs_3bet', 'CO', 'SB', 15, 9.0)))
        # 500bb ao vivo vs_3bet -> casa 80 (1,8326 < 2,3026 do 50) -> None
        self.assertAlmostEqual(abs(math.log(500 / 80.0)), 1.8326, places=4)
        self.assertIsNone(book.lookup(AA, _ctx_scn('vs_3bet', 'CO', 'SB', 500, 9.0)))
        # 1000bb ao vivo vs_3bet -> casa 80 (2,5257) -> None
        self.assertAlmostEqual(abs(math.log(1000 / 80.0)), 2.5257, places=4)
        self.assertIsNone(book.lookup(AA, _ctx_scn('vs_3bet', 'CO', 'SB', 1000, 9.0)))
        # >600bb vs_4bet -> None (700 vs 200: ln3.5=1,2528 > ln3)
        self.assertGreater(abs(math.log(700 / 200.0)), MAX_CONTEXT_DISTANCE)
        self.assertIsNone(book.lookup(AA, _ctx_scn('vs_4bet', 'SB', 'CO', 700, 9.0)))

    def test_T13_spec_T8_dentro_do_teto_casa(self):
        book = self._book()
        AA = ['As', 'Ad']
        # 500->200 casa (ln2.5 = 0,9163 <= ln3) SÓ onde o nó 200 é alcançável:
        self.assertAlmostEqual(abs(math.log(500 / 200.0)), 0.9163, places=4)
        # (a) ao vivo em vs_4bet (nó 200 não é research) -> casa N4b200
        r4 = book.lookup(AA, _ctx_scn('vs_4bet', 'SB', 'CO', 500, 9.0))
        self.assertIsNotNone(r4)
        self.assertEqual(r4['id'], 'N4b200')
        # (b) NÃO ao vivo em vs_3bet: o 200 é research_only -> sobra o 80 (1,8326) -> None
        self.assertIsNone(book.lookup(AA, _ctx_scn('vs_3bet', 'CO', 'SB', 500, 9.0)))
        # (c) SÓ em estudo (reference_tree_study=True) o 200 de vs_3bet entra -> casa N3b200study
        r3 = book.lookup(AA, _ctx_scn('vs_3bet', 'CO', 'SB', 500, 9.0, reference_tree_study=True))
        self.assertIsNotNone(r3)
        self.assertEqual(r3['id'], 'N3b200study')
        # (d) contraprova: razão to_beat 1,5 (13,5 vs 9,0) -> 0,9163 + ln1.5 = 1,3218 > ln3 -> None
        self.assertAlmostEqual(0.9163 + abs(math.log(1.5)), 1.3218, places=4)
        self.assertIsNone(book.lookup(AA, _ctx_scn('vs_4bet', 'SB', 'CO', 500, 13.5)))
        # (e) fronteira INCLUSIVA: 600 vs 200 = ln3 exato -> casa (best>MAX é ESTRITO)
        self.assertEqual(abs(math.log(600 / 200.0)), MAX_CONTEXT_DISTANCE)
        rb = book.lookup(AA, _ctx_scn('vs_4bet', 'SB', 'CO', 600, 9.0))
        self.assertIsNotNone(rb)
        self.assertEqual(rb['id'], 'N4b200')


if __name__ == '__main__':
    unittest.main()
