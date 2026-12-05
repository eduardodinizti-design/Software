"""TRAVA do pppoker_results: linha de resultado do PPPoker (room="PPPoker") no jsonl do painel, via
mtt_rank + reuso do suprema_results. VOLUME sempre conta; LUCRO em ppcoin (ou R$ com a taxa). Offline."""
import json
import os
import tempfile
import unittest

import pppoker_results as PR
import session_summary as S
from mtt_rank import MttRankInfo


def _info(rank=5, field=50, places=9, alive=8, prize=14640):
    return MttRankInfo.from_fields(rank=rank, itm_player_num=places, total_player_num=field,
                                   alive_player_num=alive, current_reward_ppcoins=prize)


class BuildRow(unittest.TestCase):
    def test_linha_pppoker_com_mttrank_real(self):
        r = PR.build_pppoker_row(session_id='2026-11-26#1', tournament_id='14846851', name='BOXING KO',
                                 buyin=1000, info=_info(rank=3, field=58, places=9, alive=3, prize=20000))
        self.assertEqual(r['room'], 'PPPoker')          # NÃO 'Suprema'
        self.assertEqual(r['event'], 'tournament_end')
        self.assertEqual((r['rank'], r['field']), (3, 58))
        self.assertEqual(r['prize'], 20000)             # ppcoins (default)
        self.assertEqual(r['currency'], 'ppcoin')
        self.assertEqual(r['buyin'], 1000)
        self.assertEqual(r['invested'], 1000)
        self.assertEqual(r['profit'], 19000)            # 20000 - 1000 (ppcoins)
        self.assertTrue(r['itm'])                        # rank 3 <= places 9
        self.assertEqual(r['prize_ppcoins'], 20000)      # bruto p/ auditoria
        self.assertEqual(r['alive_at_bust'], 3)

    def test_normaliza_ppcoin_para_rs_com_taxa(self):
        # taxa calibrada: 0.001 R$/ppcoin -> prize 20000 ppc = R$20,00; buyin 1000 ppc = R$1,00
        r = PR.build_pppoker_row(session_id='2026-11-26#1', tournament_id='t', buyin=1000,
                                 info=_info(prize=20000), ppcoin_to_rs=0.001)
        self.assertEqual(r['currency'], 'R$')
        self.assertEqual(r['prize'], 20.0)
        self.assertEqual(r['buyin'], 1.0)
        self.assertEqual(r['profit'], 19.0)
        self.assertEqual(r['prize_ppcoins'], 20000)      # bruto preservado

    def test_sem_info_grava_so_volume(self):
        # sem MttRankInfo (emitter ainda não expôs): VOLUME conta; rank/prize None; lucro pendente
        r = PR.build_pppoker_row(session_id='2026-11-26#1', tournament_id='t', buyin=500, info=None)
        self.assertEqual(r['room'], 'PPPoker')
        self.assertIsNone(r['rank'])
        self.assertIsNone(r['prize'])
        self.assertEqual(r['buyin'], 500)                # investimento conta
        self.assertNotIn('prize_ppcoins', r)


class RankFromEntry(unittest.TestCase):
    def test_extrai_nomes_do_broadcast(self):
        entry = {'mtt': dict(rank=4, total_player_num=60, itm_player_num=9,
                             alive_player_num=10, current_reward_ppcoins=5000)}
        info = PR.rank_from_entry('x', entry)
        self.assertIsNotNone(info)
        self.assertEqual((info.rank, info.total_player_num, info.current_reward_ppcoins), (4, 60, 5000))

    def test_extrai_nomes_curtos_na_table(self):
        entry = {'table': {'rank': {'rank': 2, 'field': 30, 'places_paid': 5, 'players_left': 2, 'prize': 999}}}
        info = PR.rank_from_entry('x', entry)
        self.assertEqual((info.rank, info.total_player_num, info.itm_player_num), (2, 30, 5))

    def test_ausente_devolve_none(self):
        self.assertIsNone(PR.rank_from_entry('x', {'table': {'board': []}, 'players': []}))
        self.assertIsNone(PR.rank_from_entry('x', None))


class BustRecorder(unittest.TestCase):
    def test_grava_uma_vez_e_dedup(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'r.jsonl')
            rec = PR.make_bust_recorder(session_id='2026-11-26#1', path=p,
                                        get_rank=lambda tk, e: _info(rank=7, field=40, prize=8000),
                                        get_buyin=lambda nm, tid: 1000)
            entry = {'room': 'Mystery KO', 'table': {}, 'players': []}
            r1 = rec('14846851', entry)
            r2 = rec('14846851', entry)          # mesmo torneio -> dedup
            self.assertIsNotNone(r1)
            self.assertIsNone(r2)
            lines = [json.loads(ln) for ln in open(p, encoding='utf-8') if ln.strip()]
            self.assertEqual(len(lines), 1)
            self.assertEqual(lines[0]['room'], 'PPPoker')
            self.assertEqual(lines[0]['name'], 'Mystery KO')   # nome do entry['room']
            self.assertEqual(lines[0]['tournament_id'], '14846851')

    def test_roundtrip_para_o_painel_volume_e_lucro(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'r.jsonl')
            # 2 torneios PPPoker: um +lucro, um busted cedo (prize 0)
            PR.make_bust_recorder(session_id='2026-11-26#1', tournament_id='A', path=p,
                                  get_rank=lambda tk, e: _info(rank=2, prize=30000), get_buyin=lambda n, t: 1000)('A', {})
            PR.make_bust_recorder(session_id='2026-11-26#1', tournament_id='B', path=p,
                                  get_rank=lambda tk, e: _info(rank=40, prize=0), get_buyin=lambda n, t: 1000)('B', {})
            rows = S.load_rows(p)
            s = S.summarize(rows, room='PPPoker')
            self.assertEqual(s.n, 2)                    # VOLUME
            self.assertEqual(s.profit, 28000)           # (30000-1000)+(0-1000) ppcoins -> LUCRO acumulado
            self.assertEqual(S.rooms(rows), ['PPPoker'])

    def test_recorder_nunca_lanca(self):
        # get_rank/get_buyin quebram -> on_bust não lança, grava com o que tiver (volume)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'r.jsonl')
            def boom(*a, **k): raise RuntimeError('x')
            rec = PR.make_bust_recorder(session_id='s#1', tournament_id='A', path=p,
                                        get_rank=boom, get_buyin=boom)
            r = rec('A', {'room': 'T'})
            self.assertIsNotNone(r)                      # gravou mesmo com as fontes falhando
            self.assertEqual(r['room'], 'PPPoker')


if __name__ == '__main__':
    unittest.main()
