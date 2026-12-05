"""P2 auditoria pós-flop — ADICIONAR VALOR no campo MOLE (Eduardo 26/11), OFFLINE.

(d) THIN VALUE de 2º/3º par no RIVER: hoje o piso de thin value começa em top_pair, então
    2º/3º par caíam no RIVER_CHECK_PERDEU_VALOR_RELATIVO e CHECAVAM. No campo MOLE + board SECO +
    HU + com a INICIATIVA (lead, to_call==0) + NÃO-multiway -> bet pequeno (1/3). NUNCA em board
    molhado, multiway, vs aposta, nem em campo DURO.
(e) VALUE-RAISE de TOP PAIR FORTE (TPTK+) vs C-BET simples no campo MOLE: top pair só pagava;
    agora TPTK+ (kicker >= Q) AUMENTA por valor ~3x em board SECO + HU + vs c-bet (não raise).
    NUNCA vs raise, vs 2º par, board molhado, multiway, overbet nem river.

Gate CONSERVADOR por soft_field + textura + posição (sem stats de station individuais ao vivo —
isso afina quando o villain_stats entrar, follow-up b do P1). Default `check`/`call` preservado.
"""
import unittest

from postflop_advisor import advise_postflop


def _st(pot, tocall, stack=40.0, hero='BTN', v='BB'):
    return dict(positions={'hero': hero, 'v': v},
                seats={'hero': {'stack_bb': stack, 'occupied': True},
                       'v': {'stack_bb': stack, 'occupied': True}},
                bets=[], to_call={'to_call_bb': tocall}, pot={'pot_bb': pot}, phase='mid')


# --- Boards verificados (postflop_eval/postflop_river) --------------------------------
RIVER_DRY = ['Kh', '9c', '5d', '3s', '7h']      # K9573 -> seco (straightish 3, sem flush/seq)
RIVER_DRY_3RD = ['Kh', 'Qc', '9d', '4s', '7h']  # KQ947 -> 9 é o 3º par, seco
RIVER_WET = ['Kh', '9c', '8h', '7h', '3s']      # 3 copas -> flush possível (draw completo)
H_2ND = ['9s', 'Qd']                            # 2º par (9), kicker Q, sem copas
H_3RD = ['9s', 'Jd']                            # 3º par (9) no KQ947

FLOP_DRY = ['Ah', '7d', '2c']                   # seco
FLOP_WET = ['Ah', '8h', '7h']                   # 3 copas -> molhado
H_TPTK = ['Ad', 'Kc']                           # top pair A, kicker K (TPTK, >= Q)
H_TP_WEAK = ['Ad', '9c']                        # top pair A, kicker 9 (< Q)


class ThinValueRiver(unittest.TestCase):
    """(d) 2º/3º par river, campo mole + seco + HU + lead -> bet 1/3."""

    def test_2o_par_dry_soft_hu_lead_bet_um_terco(self):
        a = advise_postflop(_st(12, 0), H_2ND, RIVER_DRY, street='RIVER',
                            aggressor='hero', soft_field=True)
        self.assertEqual(a['recommended'], 'bet')
        self.assertIn('RIVER_THIN_VALUE_2O_3O_PAR_CAMPO_MOLE', a['caveats'])
        self.assertAlmostEqual(a['sizing']['fraction'], 0.33, places=2)

    def test_3o_par_dry_soft_hu_lead_bet(self):
        a = advise_postflop(_st(12, 0), H_3RD, RIVER_DRY_3RD, street='RIVER',
                            aggressor='hero', soft_field=True)
        self.assertEqual(a['recommended'], 'bet')
        self.assertIn('RIVER_THIN_VALUE_2O_3O_PAR_CAMPO_MOLE', a['caveats'])

    def test_campo_duro_continua_check(self):
        # soft_field=False (FT/ICM): NÃO thin value -> check (perdeu valor relativo).
        a = advise_postflop(_st(12, 0), H_2ND, RIVER_DRY, street='RIVER',
                            aggressor='hero', soft_field=False)
        self.assertEqual(a['recommended'], 'check')
        self.assertIn('RIVER_CHECK_PERDEU_VALOR_RELATIVO', a['caveats'])

    def test_board_molhado_continua_check(self):
        # board de flush (draw completo) -> 2º par perdeu valor relativo -> check mesmo no campo mole.
        a = advise_postflop(_st(12, 0), H_2ND, RIVER_WET, street='RIVER',
                            aggressor='hero', soft_field=True)
        self.assertEqual(a['recommended'], 'check')
        self.assertNotIn('RIVER_THIN_VALUE_2O_3O_PAR_CAMPO_MOLE', a.get('caveats', []))

    def test_multiway_continua_check(self):
        # multiway (n_opp>1): nunca thin value -> check (showdown/giveup).
        a = advise_postflop(_st(12, 0, v='CO'), H_2ND, RIVER_DRY, street='RIVER',
                            aggressor='hero', soft_field=True, villains=2)
        self.assertEqual(a['recommended'], 'check')
        self.assertNotIn('RIVER_THIN_VALUE_2O_3O_PAR_CAMPO_MOLE', a.get('caveats', []))

    def test_vs_aposta_continua_call(self):
        # enfrentando aposta (to_call>0): não lidera thin value; segue defendendo (call campo mole).
        a = advise_postflop(_st(10, 4), H_2ND, RIVER_DRY, street='RIVER',
                            aggressor='v', soft_field=True)
        self.assertEqual(a['recommended'], 'call')
        self.assertNotIn('RIVER_THIN_VALUE_2O_3O_PAR_CAMPO_MOLE', a.get('caveats', []))

    def test_sem_iniciativa_nao_thin_value(self):
        # hero NÃO é o agressor (sem iniciativa) -> _cbet_bb_spot False -> não thin value.
        a = advise_postflop(_st(12, 0), H_2ND, RIVER_DRY, street='RIVER',
                            aggressor='v', soft_field=True)
        self.assertNotEqual(a['recommended'], 'bet')
        self.assertNotIn('RIVER_THIN_VALUE_2O_3O_PAR_CAMPO_MOLE', a.get('caveats', []))


class ValueRaiseTopPair(unittest.TestCase):
    """(e) TPTK+ vs c-bet simples, campo mole + seco + HU -> raise por valor."""

    def test_tptk_vs_cbet_soft_dry_hu_raise(self):
        a = advise_postflop(_st(10, 4), H_TPTK, FLOP_DRY, street='FLOP',
                            aggressor='BB', soft_field=True)
        self.assertEqual(a['recommended'], 'raise')
        self.assertIn('VALUE_RAISE_TOP_PAIR_TPTK_CAMPO_MOLE', a['caveats'])
        self.assertGreater(a['sizing']['size_bb'], 4.0)   # ~3x a aposta

    def test_tptk_vs_cbet_campo_duro_call(self):
        a = advise_postflop(_st(10, 4), H_TPTK, FLOP_DRY, street='FLOP',
                            aggressor='BB', soft_field=False)
        self.assertEqual(a['recommended'], 'call')
        self.assertNotIn('VALUE_RAISE_TOP_PAIR_TPTK_CAMPO_MOLE', a.get('caveats', []))

    def test_tp_kicker_fraco_continua_call(self):
        # kicker < Q -> não é TPTK -> não raise por valor (segue call/defende).
        a = advise_postflop(_st(10, 4), H_TP_WEAK, FLOP_DRY, street='FLOP',
                            aggressor='BB', soft_field=True)
        self.assertEqual(a['recommended'], 'call')
        self.assertNotIn('VALUE_RAISE_TOP_PAIR_TPTK_CAMPO_MOLE', a.get('caveats', []))

    def test_board_molhado_continua_call(self):
        a = advise_postflop(_st(10, 4), H_TPTK, FLOP_WET, street='FLOP',
                            aggressor='BB', soft_field=True)
        self.assertEqual(a['recommended'], 'call')
        self.assertNotIn('VALUE_RAISE_TOP_PAIR_TPTK_CAMPO_MOLE', a.get('caveats', []))

    def test_vs_raise_continua_call(self):
        # aggressor=hero + to_call>0 -> foi RE-RAISEADO (_facing_raise) -> nunca raise vs raise; TPTK call.
        a = advise_postflop(_st(10, 4), H_TPTK, FLOP_DRY, street='FLOP',
                            aggressor='hero', soft_field=True)
        self.assertEqual(a['recommended'], 'call')
        self.assertNotIn('VALUE_RAISE_TOP_PAIR_TPTK_CAMPO_MOLE', a.get('caveats', []))

    def test_segundo_par_continua_call(self):
        # 2º par (não top pair) vs c-bet campo mole dry -> defende (call), não raise.
        a = advise_postflop(_st(10, 4), ['7s', 'Qd'], FLOP_DRY, street='FLOP',
                            aggressor='BB', soft_field=True)
        self.assertEqual(a['recommended'], 'call')
        self.assertNotIn('VALUE_RAISE_TOP_PAIR_TPTK_CAMPO_MOLE', a.get('caveats', []))

    def test_multiway_continua_call(self):
        a = advise_postflop(_st(10, 4, v='CO'), H_TPTK, FLOP_DRY, street='FLOP',
                            aggressor='BB', soft_field=True, villains=2)
        self.assertEqual(a['recommended'], 'call')
        self.assertNotIn('VALUE_RAISE_TOP_PAIR_TPTK_CAMPO_MOLE', a.get('caveats', []))

    def test_river_tptk_nao_raise(self):
        # river fora do escopo (fold-seguro/pool-underbluff/hero-call próprios) -> não value-raise.
        # hero AQ (top pair A, kicker Q) no board seco: TPTK mas RIVER -> (e) não dispara.
        a = advise_postflop(_st(10, 4), ['Ad', 'Qc'], ['Ah', '7d', '2c', 'Ks', '3h'], street='RIVER',
                            aggressor='BB', soft_field=True)
        self.assertNotEqual(a['recommended'], 'raise')
        self.assertNotIn('VALUE_RAISE_TOP_PAIR_TPTK_CAMPO_MOLE', a.get('caveats', []))

    def test_overbet_tptk_nao_raise(self):
        # overbet (pot_odds > _BIG_BET) não é c-bet simples -> cai no bluffcatch, não raise.
        a = advise_postflop(_st(10, 30), H_TPTK, FLOP_DRY, street='FLOP',
                            aggressor='BB', soft_field=True)
        self.assertNotEqual(a['recommended'], 'raise')
        self.assertNotIn('VALUE_RAISE_TOP_PAIR_TPTK_CAMPO_MOLE', a.get('caveats', []))


if __name__ == '__main__':
    unittest.main()
