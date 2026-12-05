"""P3/P4 auditoria pós-flop (Eduardo 26/11), OFFLINE — os ramos MAIS DELICADOS. Gate CONSERVADOR:
só CAMPO MOLE + HU + iniciativa/c-bet simples + board adequado + aposta NÃO-grande. ZERO regressão:
NÃO reabre overfold vs RAISE real, proteção underpair, tetos anti-callstation nem NO_DONK.

(g) P3 — afrouxar over-fold SÓ p/ DONK-LEAD, nunca p/ RAISE: QJ/QT (top pair fraco) enfrentando um
    DONK-LEAD PEQUENO (<= ~1/2 pote) de station em campo mole PAGA; vs RAISE conhecida / aposta grande /
    campo duro continua FOLDando (overfold intacto).
(h) P3 (MAIS ARRISCADO) — semi-blefe RAISE com draw FORTE vs C-BET SIMPLES em campo mole + HU + board
    onde o draw é forte (combo/NFD/OESD) + SPR adequado + aposta não gigante; vs raise/multiway/campo
    duro/overbet segue FLAT (call/fold por odds).
(i) P4 — alargar VALOR FINO do barril de TURN (top pair bom kicker / 2º par forte) em campo mole +
    iniciativa + HU + board SECO, p/ a linha não ficar face-up; molhado/multiway/campo duro inalterados.
"""
import unittest

from postflop_advisor import advise_postflop


def st(pot, tocall, stack=200.0, hero='BTN', v='BB'):
    return dict(positions={'hero': hero, 'v': v},
                seats={'hero': {'stack_bb': stack, 'occupied': True},
                       'v': {'stack_bb': stack, 'occupied': True}},
                bets=[], to_call={'to_call_bb': tocall}, pot={'pot_bb': pot}, phase='mid')


# QJ/QT = top pair Q com kicker < Q (fraco) no board Q-alto seco.
BOARD_Q_DRY = ['Qh', '7d', '2c']
H_QJ = ['Qs', 'Jc']     # top pair Q, kicker J (< Q)
H_QT = ['Qs', 'Tc']     # top pair Q, kicker T (< Q)


class G_OverfoldDonkLead(unittest.TestCase):
    """(g) over-fold de top pair fraco: afrouxa vs DONK-LEAD pequeno/soft; mantém vs RAISE."""

    def test_qj_vs_donk_lead_pequeno_campo_mole_paga(self):
        # aggressor=='hero' + to_call>0 = vilão LIDERA no hero (donk-lead); villain_line=None (ambíguo);
        # aposta pequena (pot 12 / call 3 -> 1/4 pote, pot_odds 0.2 <= 0.25); campo mole -> CALL.
        a = advise_postflop(st(12, 3), H_QJ, BOARD_Q_DRY, street='FLOP',
                            aggressor='hero', soft_field=True)
        self.assertEqual(a['recommended'], 'call')
        self.assertIn('TOP_PAIR_FRACO_PAGA_DONK_LEAD_PEQUENO_CAMPO_MOLE', a['caveats'])

    def test_qt_vs_donk_lead_meio_pote_campo_mole_paga(self):
        # 1/2 pote exato (pot 12 / call 4 -> pot_odds 0.25) ainda conta como PEQUENO -> CALL.
        a = advise_postflop(st(12, 4), H_QT, BOARD_Q_DRY, street='FLOP',
                            aggressor='hero', soft_field=True)
        self.assertEqual(a['recommended'], 'call')
        self.assertIn('TOP_PAIR_FRACO_PAGA_DONK_LEAD_PEQUENO_CAMPO_MOLE', a['caveats'])

    def test_qj_vs_raise_conhecida_continua_fold(self):
        # villain_line = check_raise (RAISE conhecida) -> NÃO afrouxa; overfold intacto.
        a = advise_postflop(st(12, 3), H_QJ, BOARD_Q_DRY, street='FLOP',
                            aggressor='hero', soft_field=True, villain_line='check_raise')
        self.assertEqual(a['recommended'], 'fold')
        self.assertIn('OVERFOLD_TOP_PAIR_FRACO_VS_RAISE_FIELD_SUBBLEFA', a['caveats'])

    def test_qj_vs_cbet_raise_conhecida_continua_fold(self):
        a = advise_postflop(st(12, 3), H_QJ, BOARD_Q_DRY, street='FLOP',
                            aggressor='hero', soft_field=True, villain_line='cbet_raise')
        self.assertEqual(a['recommended'], 'fold')
        self.assertIn('OVERFOLD_TOP_PAIR_FRACO_VS_RAISE_FIELD_SUBBLEFA', a['caveats'])

    def test_qj_vs_aposta_grande_continua_fold(self):
        # lead GRANDE (> 1/2 pote: pot 10 / call 8 -> pot_odds 0.44 > 0.25) -> mantém o fold.
        a = advise_postflop(st(10, 8), H_QJ, BOARD_Q_DRY, street='FLOP',
                            aggressor='hero', soft_field=True)
        self.assertEqual(a['recommended'], 'fold')
        self.assertIn('OVERFOLD_TOP_PAIR_FRACO_VS_RAISE_FIELD_SUBBLEFA', a['caveats'])

    def test_qj_campo_duro_continua_fold(self):
        a = advise_postflop(st(12, 3), H_QJ, BOARD_Q_DRY, street='FLOP',
                            aggressor='hero', soft_field=False)
        self.assertEqual(a['recommended'], 'fold')
        self.assertIn('OVERFOLD_TOP_PAIR_FRACO_VS_RAISE_FIELD_SUBBLEFA', a['caveats'])


# Board A-alto two-tone: o PFR (vilão) tem a vantagem de nuts (defensor NÃO) -> draw forte flatava.
BOARD_A_DRAW = ['Ah', 'Qc', '9h']   # hero com hearts + 9-T-J-Q = combo (FD + OESD)
H_COMBO = ['Th', 'Jh']


class H_SemiBluffRaiseDraw(unittest.TestCase):
    """(h) semi-blefe raise com draw forte vs c-bet simples no campo mole; FLAT fora do gate."""

    def test_combo_draw_vs_cbet_soft_hu_raise(self):
        a = advise_postflop(st(20, 6), H_COMBO, BOARD_A_DRAW, street='FLOP',
                            aggressor='v', soft_field=True, iters=400)
        self.assertEqual(a['recommended'], 'raise')
        self.assertIn('SEMI_BLUFF_RAISE_DRAW_FORTE_CAMPO_MOLE', a['caveats'])
        self.assertGreater(a['sizing']['size_bb'], 6.0)      # ~3x a aposta
        self.assertFalse(a.get('execution_allowed'))         # continua sombra

    def test_combo_draw_vs_raise_conhecida_flat(self):
        # villain_line check_raise (RAISE) -> não semi-blefe; segue call/fold por odds.
        a = advise_postflop(st(20, 6), H_COMBO, BOARD_A_DRAW, street='FLOP',
                            aggressor='v', soft_field=True, villain_line='check_raise', iters=400)
        self.assertNotEqual(a['recommended'], 'raise')
        self.assertNotIn('SEMI_BLUFF_RAISE_DRAW_FORTE_CAMPO_MOLE', a.get('caveats', []))

    def test_combo_draw_campo_duro_flat(self):
        a = advise_postflop(st(20, 6), H_COMBO, BOARD_A_DRAW, street='FLOP',
                            aggressor='v', soft_field=False, iters=400)
        self.assertNotEqual(a['recommended'], 'raise')
        self.assertNotIn('SEMI_BLUFF_RAISE_DRAW_FORTE_CAMPO_MOLE', a.get('caveats', []))

    def test_combo_draw_multiway_flat(self):
        a = advise_postflop(st(20, 6, v='CO'), H_COMBO, BOARD_A_DRAW, street='FLOP',
                            aggressor='v', soft_field=True, villains=2, iters=400)
        self.assertNotEqual(a['recommended'], 'raise')
        self.assertNotIn('SEMI_BLUFF_RAISE_DRAW_FORTE_CAMPO_MOLE', a.get('caveats', []))

    def test_combo_draw_overbet_flat(self):
        # overbet (pot_odds > _BIG_BET 0.40: pot 10 / call 30 -> 0.75) -> não raise.
        a = advise_postflop(st(10, 30), H_COMBO, BOARD_A_DRAW, street='FLOP',
                            aggressor='v', soft_field=True, iters=400)
        self.assertNotEqual(a['recommended'], 'raise')
        self.assertNotIn('SEMI_BLUFF_RAISE_DRAW_FORTE_CAMPO_MOLE', a.get('caveats', []))

    def test_hero_agressor_nao_semi_blefe(self):
        # aggressor='hero' + to_call>0 = foi re-raiseado (_facing_raise) e NÃO é defensor -> flat.
        a = advise_postflop(st(20, 6), H_COMBO, BOARD_A_DRAW, street='FLOP',
                            aggressor='hero', soft_field=True, iters=400)
        self.assertNotEqual(a['recommended'], 'raise')
        self.assertNotIn('SEMI_BLUFF_RAISE_DRAW_FORTE_CAMPO_MOLE', a.get('caveats', []))


# Turn SECO rainbow (sem flush, straightish < 3): K 8 3 2.
TURN_DRY = ['Kh', '8d', '3c', '2s']
TURN_WET = ['Kh', '8h', '3h', '2s']   # 3 copas -> flush possível
H_2P_FORTE = ['8h', 'Qc']             # 2º par (8), kicker Q (>= Q = forte)
H_2P_FRACO = ['8h', '4c']             # 2º par (8), kicker 4 (< Q)
H_TP_BOM = ['Kc', 'Qd']               # top pair K, kicker Q (>= Q = bom)


class I_TurnThinValueWiden(unittest.TestCase):
    """(i) P4 valor fino do barril de turn: alarga top pair bom kicker / 2º par forte no campo mole."""

    def test_2o_par_forte_turn_seco_soft_hu_bet(self):
        a = advise_postflop(st(10, 0), H_2P_FORTE, TURN_DRY, street='TURN',
                            aggressor='hero', soft_field=True)
        self.assertEqual(a['recommended'], 'bet')
        self.assertIn('TURN_VALUE_BARREL_WIDEN_L3', a['caveats'])
        self.assertAlmostEqual(a['sizing']['fraction'], 0.33, places=2)

    def test_top_pair_bom_kicker_turn_seco_soft_bet(self):
        a = advise_postflop(st(10, 0), H_TP_BOM, TURN_DRY, street='TURN',
                            aggressor='hero', soft_field=True)
        self.assertEqual(a['recommended'], 'bet')
        self.assertIn('TURN_VALUE_BARREL_WIDEN_L3', a['caveats'])

    def test_2o_par_kicker_fraco_continua_check(self):
        a = advise_postflop(st(10, 0), H_2P_FRACO, TURN_DRY, street='TURN',
                            aggressor='hero', soft_field=True)
        self.assertEqual(a['recommended'], 'check')
        self.assertNotIn('TURN_VALUE_BARREL_WIDEN_L3', a.get('caveats', []))

    def test_board_molhado_continua_check(self):
        a = advise_postflop(st(10, 0), ['8c', 'Qd'], TURN_WET, street='TURN',
                            aggressor='hero', soft_field=True)
        self.assertEqual(a['recommended'], 'check')
        self.assertNotIn('TURN_VALUE_BARREL_WIDEN_L3', a.get('caveats', []))

    def test_campo_duro_agora_valor_barrel_L3(self):
        # L3 (Eduardo 30/11): o valor-barril agora vale em TODO campo (antes checava em campo duro).
        a = advise_postflop(st(10, 0), H_2P_FORTE, TURN_DRY, street='TURN',
                            aggressor='hero', soft_field=False)
        self.assertEqual(a['recommended'], 'bet')
        self.assertIn('TURN_VALUE_BARREL_WIDEN_L3', a['caveats'])

    def test_multiway_continua_check(self):
        a = advise_postflop(st(10, 0, v='CO'), H_2P_FORTE, TURN_DRY, street='TURN',
                            aggressor='hero', soft_field=True, villains=2)
        self.assertEqual(a['recommended'], 'check')
        self.assertNotIn('TURN_VALUE_BARREL_WIDEN_L3', a.get('caveats', []))

    def test_sem_iniciativa_nao_widen(self):
        # hero NÃO é agressor -> _cbet_bb_spot False -> não alarga valor fino.
        a = advise_postflop(st(10, 0), H_2P_FORTE, TURN_DRY, street='TURN',
                            aggressor='v', soft_field=True)
        self.assertNotIn('TURN_VALUE_BARREL_WIDEN_L3', a.get('caveats', []))


class L3_GiveUpEScareBluff(unittest.TestCase):
    """L3 (Eduardo 30/11): (2) top pair BOM kicker não dá give-up de turn ao pareamento baixo/médio;
    (3) ar/overcards barrelam carta de SCARE representada SÓ em campo duro + vilão não-passivo."""

    def test_top_pair_bom_nao_give_up_no_pareamento(self):
        # Flop K-8-3, turn 8 (pareia o 8 = give_up): KQ (top pair K, kicker Q) agora BARRELA valor,
        # não dá mais o check de give-up.
        a = advise_postflop(st(10, 0), ['Kc', 'Qd'], ['Kh', '8d', '3c', '8s'], street='TURN',
                            aggressor='hero', soft_field=False)
        self.assertEqual(a['recommended'], 'bet')
        self.assertNotIn('TURN_BARREL_CHECK_GIVE_UP', a.get('caveats', []))

    def test_scare_bluff_campo_duro_barrela(self):
        # Flop K-7-2 two-tone (copas), turn Qh completa o flush: ar/overcards + campo DURO + vilão não
        # passivo + hero range-betou o flop -> barril de blefe representando o flush.
        a = advise_postflop(st(10, 0), ['Ac', 'Jc'], ['Kh', '7h', '2d', 'Qh'], street='TURN',
                            aggressor='hero', soft_field=False)
        self.assertEqual(a['recommended'], 'bet')
        self.assertIn('TURN_BARREL_SCARE_BLUFF_CAMPO_DURO_L3', a['caveats'])

    def test_scare_bluff_campo_mole_NAO_barrela(self):
        # Mesmo spot em CAMPO MOLE -> NÃO blefa o scare (station paga) -> volta ao give-up/check.
        a = advise_postflop(st(10, 0), ['Ac', 'Jc'], ['Kh', '7h', '2d', 'Qh'], street='TURN',
                            aggressor='hero', soft_field=True)
        self.assertNotIn('TURN_BARREL_SCARE_BLUFF_CAMPO_DURO_L3', a.get('caveats', []))


if __name__ == '__main__':
    unittest.main()
