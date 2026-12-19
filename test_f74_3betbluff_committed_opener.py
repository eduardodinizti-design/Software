"""F74 — 3bet-BLEFE SUITED exige FOLD-EQUITY; contra um opener COMPROMETIDO por STACK
(<= VS3BET_JAM_MAX_BB = 25bb) não há FE -> o blefe é spew. ESPELHO da F61 na ponta do
STACK (não do perfil). A guarda `guard_3bet_bluff_vs_committed_opener`:
  • só toca `three_bet` de mão SUITED não-valor;
  • opener <= 25bb, BB  -> CALL;  opener <= 25bb, cold -> FOLD;
  • opener > 25bb / stack desconhecido -> NO-OP (há FE / não há commitment provado);
  • VALOR (QQ+/AK/AQs), offsuit e pares -> intactos.
TABELA ANTES/DEPOIS no fim (test_tabela_antes_depois)."""
import unittest

import preflop_exploit as px


def _adv(rec, hand, mix=None):
    return {'status': 'ADVICE', 'recommended': rec, 'hand': hand,
            'mix': [{'action': a, 'frequency': f} for a, f in (mix or [(rec, 1.0)])]}


G = px.guard_3bet_bluff_vs_committed_opener

SUITED_BLUFF = ['A2s', 'A5s', 'A9s', 'ATs', 'KQs', 'KJs', 'KTs', 'K9s', 'QJs', 'QTs',
                'JTs', 'T9s', '98s', '87s', '76s', '65s', '54s', '43s', 'T8s', '97s', '64s']
VALUE = ['AA', 'KK', 'QQ', 'AKs', 'AKo', 'AQs']
OFFSUIT = ['72o', '54o', 'Q7o', 'K5o', 'KQo', 'A9o', 'JTo']
PAIRS = ['55', '22', '99']


class LimiarAncorado(unittest.TestCase):
    def test_limiar_igual_ao_vs3bet_jam_max(self):
        # o limiar F74 é DELIBERADAMENTE == VS3BET_JAM_MAX_BB do motor (commit ao enfrentar 3bet).
        import preflop_advisor as pa
        self.assertEqual(px.F74_OPENER_COMMIT_MAX_BB, pa.VS3BET_JAM_MAX_BB)


class BarraBlefesSemFE(unittest.TestCase):
    def test_bb_opener_committed_vira_call(self):
        for hand in SUITED_BLUFF:
            for osb in (10, 12, 15, 18, 20, 22, 25):
                a = G(_adv('three_bet', hand), opener_stack_bb=osb, hero_position='BB')
                self.assertEqual(a['recommended'], 'call', (hand, osb))
                self.assertIn('EXPLOIT_PREFLOP_NO_3BET_BLUFF_VS_COMMITTED_OPENER_BB_FLAT',
                              a['caveats'])

    def test_cold_opener_committed_vira_fold(self):
        for hand in SUITED_BLUFF:
            for pos in ('SB', 'BTN', 'CO', 'HJ', 'LJ'):
                a = G(_adv('three_bet', hand), opener_stack_bb=18, hero_position=pos)
                self.assertEqual(a['recommended'], 'fold', (hand, pos))
                self.assertIn('EXPLOIT_PREFLOP_NO_3BET_BLUFF_VS_COMMITTED_OPENER_COLD_FOLD',
                              a['caveats'])


class NaoTocaOndeHaFE(unittest.TestCase):
    def test_opener_deep_intacto(self):
        for hand in SUITED_BLUFF:
            for osb in (26, 30, 40, 50, 60, 80, 100):
                for pos in ('BB', 'SB', 'BTN'):
                    a = G(_adv('three_bet', hand), opener_stack_bb=osb, hero_position=pos)
                    self.assertEqual(a['recommended'], 'three_bet', (hand, osb, pos))
                    self.assertNotIn('exploit', a)

    def test_opener_stack_desconhecido_intacto(self):
        for hand in SUITED_BLUFF:
            for pos in ('BB', 'BTN'):
                a = G(_adv('three_bet', hand), opener_stack_bb=None, hero_position=pos)
                self.assertEqual(a['recommended'], 'three_bet', (hand, pos))
                self.assertNotIn('exploit', a)


class NaoTocaForaDaClasse(unittest.TestCase):
    def test_valor_suited_intacto(self):
        for hand in VALUE:
            for pos in ('BB', 'SB', 'BTN'):
                a = G(_adv('three_bet', hand), opener_stack_bb=15, hero_position=pos)
                self.assertEqual(a['recommended'], 'three_bet', (hand, pos))

    def test_offsuit_intacto(self):
        # offsuit é F61/F55, não F74 -> intacto mesmo com opener curto
        for hand in OFFSUIT:
            a = G(_adv('three_bet', hand), opener_stack_bb=15, hero_position='BB')
            self.assertEqual(a['recommended'], 'three_bet', hand)
            self.assertNotIn('exploit', a)

    def test_pares_intactos(self):
        for hand in PAIRS:
            a = G(_adv('three_bet', hand), opener_stack_bb=15, hero_position='BB')
            self.assertEqual(a['recommended'], 'three_bet', hand)

    def test_so_age_em_three_bet(self):
        for rec in ('fold', 'call', 'all_in', 'raise'):
            base = _adv(rec, '76s')
            self.assertEqual(G(base, opener_stack_bb=15, hero_position='BB'), base)

    def test_abstain_e_sem_hand_intactos(self):
        self.assertEqual(G({'status': 'ABSTAIN'}, opener_stack_bb=15, hero_position='BB'),
                         {'status': 'ABSTAIN'})
        a = G({'status': 'ADVICE', 'recommended': 'three_bet',
               'mix': [{'action': 'three_bet', 'frequency': 1.0}]},
              opener_stack_bb=15, hero_position='BB')
        self.assertEqual(a['recommended'], 'three_bet')
        self.assertNotIn('exploit', a)


class Helper(unittest.TestCase):
    def test_is_suited_bluff_hand(self):
        for h in SUITED_BLUFF:
            self.assertTrue(px._is_suited_bluff_hand(h), h)
        for h in ('AKs', 'AQs'):            # valor suited -> não é blefe
            self.assertFalse(px._is_suited_bluff_hand(h), h)
        for h in OFFSUIT + PAIRS:
            self.assertFalse(px._is_suited_bluff_hand(h), h)


class TabelaAntesDepois(unittest.TestCase):
    """Imprime a TABELA ANTES/DEPOIS sobre a grade de células (hero_pos × opener_stack ×
    classe de mão) e TRAVA o aceite: ZERO 3bet-blefe suited sobrevive em célula sem FE
    (opener <= 25); 100% preservado em célula com FE (opener > 25) e fora da classe."""

    def test_tabela_antes_depois(self):
        openers = [10, 12, 15, 18, 20, 22, 25, 26, 30, 40, 60, 100]
        positions = ['BB', 'SB', 'BTN', 'CO', 'HJ']
        classes = {'suited_bluff': SUITED_BLUFF, 'value': VALUE,
                   'offsuit': OFFSUIT, 'pairs': PAIRS}
        rows = []
        survive_no_fe_suited = 0   # DEVE ser 0
        preserved_fe_suited = 0
        preserved_fe_total = 0
        for cls, hands in classes.items():
            for pos in positions:
                for osb in openers:
                    for hand in hands:
                        a = G(_adv('three_bet', hand), opener_stack_bb=osb, hero_position=pos)
                        after = a['recommended']
                        committed = osb <= px.F74_OPENER_COMMIT_MAX_BB
                        if cls == 'suited_bluff' and committed and after == 'three_bet':
                            survive_no_fe_suited += 1
                        if cls == 'suited_bluff' and not committed and after == 'three_bet':
                            preserved_fe_suited += 1
                        if not (cls == 'suited_bluff' and committed) and after == 'three_bet':
                            preserved_fe_total += 1
            # aggregate per class for printing
            n_commit = sum(1 for pos in positions for osb in openers if osb <= 25
                           for _ in hands)
            n_deep = sum(1 for pos in positions for osb in openers if osb > 25
                         for _ in hands)
            after_commit_3bet = sum(
                1 for pos in positions for osb in openers if osb <= 25 for hand in hands
                if G(_adv('three_bet', hand), opener_stack_bb=osb,
                     hero_position=pos)['recommended'] == 'three_bet')
            after_deep_3bet = sum(
                1 for pos in positions for osb in openers if osb > 25 for hand in hands
                if G(_adv('three_bet', hand), opener_stack_bb=osb,
                     hero_position=pos)['recommended'] == 'three_bet')
            rows.append((cls, n_commit, after_commit_3bet, n_deep, after_deep_3bet))

        print('\n=== F74 TABELA ANTES/DEPOIS (entrada: three_bet em TODAS as células) ===')
        print('%-13s | opener<=25 (sem FE)      | opener>25 (com FE)' % 'classe')
        print('%-13s | 3bet ANTES -> 3bet DEPOIS | 3bet ANTES -> 3bet DEPOIS' % '')
        print('-' * 72)
        for cls, nc, ac, nd, ad in rows:
            print('%-13s |   %4d   ->   %4d        |   %4d   ->   %4d'
                  % (cls, nc, ac, nd, ad))
        print('-' * 72)
        print('ACEITE: 3bet-blefe SUITED sobrevivente em célula SEM FE (deve=0): %d'
              % survive_no_fe_suited)
        self.assertEqual(survive_no_fe_suited, 0)
        # célula COM FE e fora-da-classe: 100% preservado (nenhum 3bet suited deep perdido)
        expected_fe_suited = len(SUITED_BLUFF) * len(positions) * sum(
            1 for o in openers if o > 25)
        self.assertEqual(preserved_fe_suited, expected_fe_suited)


if __name__ == '__main__':
    unittest.main()
