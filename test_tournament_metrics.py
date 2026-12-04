"""Registro de desempenho em torneios (métricas futuras)."""
import json
import os
import tempfile
import unittest

from tournament_metrics import parse_ranking, record_tournament_end


class ParseRankingTests(unittest.TestCase):
    def test_parses_place_and_field(self):
        self.assertEqual(parse_ranking('65/272'), (65, 272))

    def test_tolerates_spaces(self):
        self.assertEqual(parse_ranking('65 / 272'), (65, 272))

    def test_none_when_illegible(self):
        self.assertEqual(parse_ranking(None), (None, None))
        self.assertEqual(parse_ranking('???'), (None, None))


class RecordTests(unittest.TestCase):
    def _path(self):
        d = tempfile.mkdtemp()
        return os.path.join(d, 'sub', 'torneios.jsonl')      # testa criação do diretório

    def test_appends_json_line_with_parsed_fields(self):
        p = self._path()
        row = record_tournament_end(ranking='65/272', tournament='Karekas Yellow',
                                    closed=True, table_key='29x3', path=p,
                                    now=lambda: '2026-11-13T00:00:00+00:00')
        self.assertEqual((row['placed'], row['field']), (65, 272))
        self.assertEqual(row['result'], 'busted')
        self.assertTrue(row['closed'])
        with open(p, encoding='utf-8') as fh:
            lines = fh.read().strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])['tournament'], 'Karekas Yellow')

    def test_itm_flag(self):
        # 65/272 -> fora do dinheiro (65 > 272/5); 40/272 -> dentro.
        out = record_tournament_end(ranking='40/272', path=self._path(),
                                    now=lambda: 't')
        self.assertTrue(out['itm'])
        out2 = record_tournament_end(ranking='65/272', path=self._path(),
                                     now=lambda: 't')
        self.assertFalse(out2['itm'])

    def test_appends_not_overwrites(self):
        p = self._path()
        record_tournament_end(ranking='1/10', path=p, now=lambda: 't1')
        record_tournament_end(ranking='2/10', path=p, now=lambda: 't2')
        with open(p, encoding='utf-8') as fh:
            self.assertEqual(len(fh.read().strip().splitlines()), 2)


class RoiFieldsTests(unittest.TestCase):
    def _path(self):
        d = tempfile.mkdtemp()
        return os.path.join(d, 'sub', 'torneios.jsonl')

    def test_invested_consistent_even_without_prize(self):
        # Sem prêmio: prize/profit podem acender, mas invested/rebuys/addons SEMPRE consistentes.
        row = record_tournament_end(ranking='50/272', buyin=10, rebuys=1, rebuy_cost=10,
                                    addons=1, addon_cost=5, path=self._path(), now=lambda: 't')
        self.assertEqual(row['invested'], 25)          # 10 + 1*10 + 1*5
        self.assertEqual((row['rebuys'], row['addons']), (1, 1))
        self.assertEqual(row['prize'], None)
        self.assertEqual(row['profit'], -25)           # sem prêmio: perdeu o investido

    def test_null_money_keeps_null_but_counts_volume(self):
        row = record_tournament_end(ranking='50/272', path=self._path(), now=lambda: 't')
        self.assertIsNone(row['buyin'])
        self.assertIsNone(row['invested'])
        self.assertIsNone(row['prize'])
        self.assertIsNone(row['profit'])               # nada de $ -> None (não finge ROI)
        self.assertEqual((row['rebuys'], row['addons']), (0, 0))
        self.assertEqual(row['room'], 'PPPoker')

    def test_prize_and_profit(self):
        row = record_tournament_end(ranking='3/272', buyin=10, prize=100, bounty=20,
                                    path=self._path(), now=lambda: 't')
        self.assertEqual(row['prize'], 100)
        self.assertEqual(row['bounty'], 20)
        self.assertEqual(row['profit'], 110)           # (100+20) - 10

    def test_reuses_mtt_rank_info_percepcao_ft(self):
        # Reaproveita MttRankInfo (percepção de FT): preenche placed/field/places_paid/prize REAIS.
        from mtt_rank import MttRankInfo
        info = MttRankInfo.from_fields(rank=5, itm_player_num=27, total_player_num=272,
                                       alive_player_num=5, current_reward_ppcoins=1500)
        row = record_tournament_end(buyin=10, rank_info=info, path=self._path(), now=lambda: 't')
        self.assertEqual((row['placed'], row['rank']), (5, 5))
        self.assertEqual((row['field'], row['places_paid']), (272, 27))
        self.assertEqual(row['prize'], 1500)
        self.assertTrue(row['itm'])                    # 5 <= 27 lugares pagos
        self.assertEqual(row['profit'], 1490)          # 1500 - 10

    def test_explicit_value_wins_over_rank_info(self):
        from mtt_rank import MttRankInfo
        info = MttRankInfo.from_fields(rank=5, total_player_num=272, current_reward_ppcoins=1500)
        row = record_tournament_end(ranking='9/272', prize=9999, rank_info=info,
                                    path=self._path(), now=lambda: 't')
        self.assertEqual(row['placed'], 9)             # ranking explícito vence o rank_info
        self.assertEqual(row['prize'], 9999)           # prize explícito vence


if __name__ == '__main__':
    unittest.main()
