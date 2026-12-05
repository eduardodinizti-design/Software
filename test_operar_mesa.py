"""Testes da revalidação/verificação ao vivo do operador (updates.txt #1 e #2).

Cobrem os bloqueadores de execução: a revalidação RELÊ a mão (não ecoa a esperada)
e a verificação de efeito só confirma com evidência POSITIVA (um read limpo sem a
linha de ação), nunca por erro de OCR/captura.
"""
import unittest
from unittest.mock import patch

import numpy as np

import operar_mesa


class FakeIntent:
    def __init__(self, action, expected):
        self.action = action
        self.expected = expected
        self.source_key = None


class FakeEngine:
    def __init__(self, frame):
        self._frame = frame

    def capture_frame(self, hwnd=None):
        return self._frame, {}


WIN = {'hwnd': 1, 'x': 0, 'y': 0, 'w': 100, 'h': 100}
BTN_ROW = dict(status='EXPERIMENTAL_BUTTON_ROW',
               buttons=[dict(action='FOLD', box=[1, 1, 10, 10], amount=None, unit=None)])


class ValidatorRereadsHand(unittest.TestCase):
    def test_identity_uses_reread_hand_not_expected(self):
        frame = np.zeros((100, 100, 3), np.uint8)
        with patch.object(operar_mesa, 'discover_pppoker', return_value={'windows': [WIN]}), \
                patch.object(operar_mesa, '_find_table_by_key', return_value=(0, 0, 100, 100)), \
                patch.object(operar_mesa, 'read_action_buttons', return_value=BTN_ROW), \
                patch.object(operar_mesa, 'read_hand_id',
                             return_value=dict(hand_id='H2', hand_number=None)):
            v = operar_mesa.make_validator(FakeEngine(frame), 1, 6)
            out = v(FakeIntent('FOLD', dict(table_key='0x0', hand='H1')), 0.0)
        self.assertTrue(out['ok'])
        # identity = (table_key, hand, action, amount, unit): a mão vem do RE-READ (H2),
        # não da esperada (H1) -> uma mão nova faz a identidade divergir e cancela.
        self.assertEqual(out['identity'][1], 'H2')

    def test_button_gone_blocks(self):
        frame = np.zeros((100, 100, 3), np.uint8)
        with patch.object(operar_mesa, 'discover_pppoker', return_value={'windows': [WIN]}), \
                patch.object(operar_mesa, '_find_table_by_key', return_value=(0, 0, 100, 100)), \
                patch.object(operar_mesa, 'read_action_buttons',
                             return_value=dict(status='NO_BUTTON_ROW', buttons=[])):
            v = operar_mesa.make_validator(FakeEngine(frame), 1, 6)
            out = v(FakeIntent('FOLD', dict(table_key='0x0', hand='H1')), 0.0)
        self.assertFalse(out['ok'])
        self.assertIn('NAO_E_VEZ_DO_HERO', out['reasons'])


class VerifierPositiveEvidence(unittest.TestCase):
    def _verify(self, status):
        frame = np.zeros((100, 100, 3), np.uint8)
        with patch.object(operar_mesa.time, 'sleep', lambda *a, **k: None), \
                patch.object(operar_mesa, '_find_table_by_key', return_value=(0, 0, 100, 100)), \
                patch.object(operar_mesa, 'read_action_buttons',
                             return_value=dict(status=status, buttons=[])):
            vf = operar_mesa.make_verifier(FakeEngine(frame), 1, 6)
            return vf(FakeIntent('FOLD', dict(table_key='0x0')), 0.0)['confirmed']

    def test_clean_no_row_confirms(self):
        self.assertTrue(self._verify('NO_BUTTON_ROW'))
        self.assertTrue(self._verify('PRESELECTION_ROW'))

    def test_still_hero_turn_not_confirmed(self):
        self.assertFalse(self._verify('EXPERIMENTAL_BUTTON_ROW'))

    def test_read_error_does_not_confirm(self):
        # #2: erro de leitura NÃO é prova de que a ação ocorreu.
        self.assertFalse(self._verify('INVALID_CROP'))
        self.assertFalse(self._verify('CROP_TOO_SMALL'))


class ShoveExecutionWiring(unittest.TestCase):
    """O operador PRECISA shovar (push/fold). O conselho 'all_in' é RAISE multi-etapa
    com o caveat ALL_IN; como all-in não tem multiplicador de sizing, o operador usa
    um alvo-sentinela que roteia o sequenciador pro SHOVE (slider all-in). Sem isso
    ele abstinha (caía no fold/check) e nunca jammava A3s 8bb."""

    def test_all_in_e_raise_multietapa_com_caveat_allin(self):
        from action_coordinator import map_advice_to_action
        action, caveats = map_advice_to_action('all_in')
        self.assertEqual(action, 'RAISE')
        self.assertIn('REQUIRES_SIZING_MULTISTEP', caveats)   # dispara o sequenciador
        self.assertIn('ALL_IN', caveats)                      # sinaliza o shove

    def test_alvo_sentinela_roteia_plan_raise_pro_shove(self):
        from raise_plan import plan_raise
        presets = [dict(mult=2.0, label='2x', box=[0, 0, 10, 10]),
                   dict(mult=3.0, label='3x', box=[0, 0, 10, 10])]
        plan = plan_raise(operar_mesa._SHOVE_TARGET_MULT, presets)
        self.assertEqual(plan['kind'], 'SHOVE')               # slider all-in, não preset


class BustRecordsRankInfo(unittest.TestCase):
    """GAP #4 (auditoria 28/11): no bust o operador deve PASSAR a percepção de FT
    (MttRankInfo) p/ o record_tournament_end, p/ placed/field/places_paid saírem REAIS
    no torneios.jsonl (ROI acumula). Sem percepção -> null preservado (não inventa)."""

    def test_rank_info_from_percepcao_ocr(self):
        # rastreio por mesa (OCR read_tournament): 'Lugares pagos'=27, min vivos=40.
        track = dict(name='Daily', min_left=40, itm=False, paid=27)
        tr = dict(hero_rank=65, players_left=272, paid=27, in_money=False)
        ri = operar_mesa._rank_info_from(track, tr)
        self.assertIsNotNone(ri)
        self.assertEqual(ri.rank, 65)
        self.assertEqual(ri.itm_player_num, 27)       # places_paid REAL (vinha None no legado)
        self.assertEqual(ri.current_reward_ppcoins, 0)  # OCR não lê prêmio -> fica 0

    def test_bust_grava_placed_field_places_paid(self):
        # Simula o call site do bust: ranking do pop-up + rank_info da percepção.
        import tempfile, os as _os, json as _json
        from tournament_metrics import record_tournament_end
        track = dict(name='Daily', min_left=12, itm=True, paid=27)
        ri = operar_mesa._rank_info_from(track, ranking='65/272')
        with tempfile.TemporaryDirectory() as d:
            p = _os.path.join(d, 't.jsonl')
            row = record_tournament_end(ranking='65/272', buyin=10.0, rank_info=ri,
                                        table_key='k', path=p)
        self.assertEqual(row['placed'], 65)           # da ranking (explícito)
        self.assertEqual(row['field'], 272)
        self.assertEqual(row['places_paid'], 27)      # do rank_info (percepção OCR)
        self.assertEqual(row['itm'], False)           # 65 <= 27? não -> ITM exato
        self.assertIsNone(row['prize'])               # prêmio não percebido -> null (não inventa)
        self.assertEqual(row['invested'], 10.0)

    def test_sem_percepcao_mantem_null(self):
        # Nada percebido (track vazio, sem tr, sem ranking) -> rank_info None, campos null.
        import tempfile, os as _os
        from tournament_metrics import record_tournament_end
        ri = operar_mesa._rank_info_from(None)
        self.assertIsNone(ri)
        with tempfile.TemporaryDirectory() as d:
            p = _os.path.join(d, 't.jsonl')
            row = record_tournament_end(ranking=None, rank_info=ri, path=p)
        self.assertIsNone(row['placed'])
        self.assertIsNone(row['field'])
        self.assertIsNone(row['places_paid'])
        self.assertIsNone(row['prize'])


if __name__ == '__main__':
    unittest.main()
