"""Passo 4 (E-P0-3): política SEM range + caveat DECISION_NO_RANGE_DEFAULT_POLICY.

Pins comportamentais (reproduzidos contra o código aplicado antes de escritos):
- caveat emitido EXATAMENTE 1x numa decisão SEM range; 0x COM range (nunca no caminho com equity);
- D-P4-A: categoria forte SEM range nunca folda por dominação (não há range p/ aferir);
- D-P4-B: bluffcatch de top pair defende ao MDF (exceção villain_line='passive_turned_aggressive' -> fold);
- D-P4-C: chop travado NÃO-royal folda sem range (só o royal é reconhecido sem equity).

Defesa anti-sombra-Stable: ~38 arquivos Next fazem sys.path.insert(0, Stable); numa suíte completa o
import de postflop_advisor poderia resolver p/ o Stable (sem o patch). Forçamos ESTE diretório no
índice 0 e um SENTINELA (setUpClass) que falha se o módulo importado não tiver o caveat novo.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from postflop_advisor import advise_postflop  # noqa: E402

_CAVEAT = 'DECISION_NO_RANGE_DEFAULT_POLICY'


def _st(pot, to_call, stack=40.0):
    return dict(pot=dict(pot_bb=pot), to_call=dict(to_call_bb=to_call),
                seats=dict(hero=dict(stack_bb=stack, occupied=True)),
                positions=dict(hero='BTN'))


def _count(r, caveat=_CAVEAT):
    return sum(1 for c in (r.get('caveats') or []) if c == caveat)


class NoRangePolicyTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # SENTINELA: prova que importamos a versão COM o patch (não uma sombra do Stable).
        r = advise_postflop(_st(10, 3), ['As', 'Kc'], ['Ad', '9h', '3d'])
        assert _CAVEAT in (r.get('caveats') or []), (
            'postflop_advisor importado NÃO tem a política sem-range (sombra Stable?): %s' % r.get('caveats'))

    # ---- caveat: 1x sem range, 0x com range -------------------------------------------
    def test_caveat_emitido_uma_vez_sem_range(self):
        r = advise_postflop(_st(10, 3), ['As', 'Kc'], ['Ad', '9h', '3d'])
        self.assertEqual(_count(r), 1, r.get('caveats'))        # exatamente 1, sem duplicar

    def test_caveat_ausente_com_range(self):
        r = advise_postflop(_st(10, 3), ['As', 'Kc'], ['Ad', '9h', '3d'],
                            villain_range=['KK', 'QQ', 'AK'], seed=1)
        self.assertEqual(_count(r), 0, r.get('caveats'))        # COM range (equity) -> nunca emite
        self.assertIn('equity', r)                              # confirma que o caminho com equity rodou

    def test_caveat_em_decisao_nao_facing_bet(self):
        # to_call=0 (não enfrenta aposta) e DECIDE (check de ar em board seco) também é
        # decisão sem range -> marca 1x. (Abstenção não conta: usa BASE_CAVEATS fresco.)
        r = advise_postflop(_st(10, 0), ['7s', '4d'], ['Ah', '9h', '3d'])
        self.assertEqual(r['recommended'], 'check')
        self.assertEqual(_count(r), 1, r.get('caveats'))

    # ---- D-P4-A: forte sem range nunca folda por dominação -----------------------------
    def test_DP4A_forte_sem_range_nunca_folda(self):
        r = advise_postflop(_st(10, 3), ['9h', '9c'], ['9d', '5s', '2c'])   # set
        self.assertNotEqual(r['recommended'], 'fold')
        self.assertNotIn('STRONG_CATEGORY_BUT_DOMINATED_BY_RANGE', r.get('caveats') or [])
        self.assertEqual(_count(r), 1, r.get('caveats'))

    # ---- D-P4-B: top pair defende ao MDF; exceção passive->aggr folda ------------------
    def test_DP4B_top_pair_defende_mdf_sem_range(self):
        r = advise_postflop(_st(10, 3), ['As', 'Kc'], ['Ad', '9h', '3d'])
        self.assertEqual(r['recommended'], 'call')
        self.assertIn('BLUFFCATCH_DEFEND_TO_MDF', r.get('caveats') or [])

    def test_DP4B_passive_turned_aggressive_folda(self):
        r = advise_postflop(_st(10, 3), ['As', 'Kc'], ['Ad', '9h', '3d'],
                            villain_line='passive_turned_aggressive')
        self.assertEqual(r['recommended'], 'fold')
        self.assertIn('POOL_UNDERBLUFF_FOLD_TOP_PAIR', r.get('caveats') or [])
        self.assertEqual(_count(r), 1, r.get('caveats'))

    # ---- D-P4-C: chop não-royal folda sem range ---------------------------------------
    def test_DP4C_chop_nao_royal_folda_sem_range(self):
        # Board = sequência A-K-Q-J-T (não-flush) no river; hero joga o board (plays_board).
        # Sem range, só o royal é reconhecido como chop -> este folda.
        r = advise_postflop(_st(10, 3), ['2h', '3c'], ['Ad', 'Ks', 'Qd', 'Jc', 'Th'])
        self.assertEqual(r['made'], 'plays_board')
        self.assertEqual(r['recommended'], 'fold')
        self.assertNotIn('GUARANTEED_CHOP_LOCKED_EQUITY', r.get('caveats') or [])
        self.assertEqual(_count(r), 1, r.get('caveats'))


if __name__ == '__main__':
    unittest.main()
