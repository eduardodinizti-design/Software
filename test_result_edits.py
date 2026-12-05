"""Testes da camada de edição/confirmação de resultados (result_edits) + integração no agregador."""
import os
import tempfile
import unittest

import result_edits as RE
import session_summary as ss


def _row(**kw):
    base = dict(schema=1, event='tournament_end', room='Suprema', currency='R$',
                session_id='2026-12-03#1', tournament_id='020261203', account='c0',
                date='2026-12-03', buyin=None, prize=None, bounty=None, invested=None,
                profit=None, rank=None, field=None, itm=None, result='busted', closed=True)
    base.update(kw)
    return base


class ApplyEdits(unittest.TestCase):
    def test_edit_key_estavel(self):
        self.assertEqual(RE.edit_key(_row()), '2026-12-03#1|020261203|c0')

    def test_premio_digitado_acende_lucro_roi(self):
        # bruto sem $; edição confirma buy-in + prêmio -> agregador recalcula invested/profit/ROI
        rows = [_row(buyin=None, prize=None, rank=11, field=110)]
        edits = {RE.edit_key(rows[0]): {'buyin': 100.0, 'prize': 320.0}}
        merged = RE.apply_edits(rows, edits)
        s = ss.summarize(merged)
        self.assertEqual(s.invested, 100.0)
        self.assertEqual(s.prize, 320.0)
        self.assertEqual(s.profit, 220.0)             # 320 - 100
        self.assertAlmostEqual(s.roi, 2.2)            # 220/100
        self.assertEqual(s.abi, 100.0)

    def test_edicao_vence_bruto(self):
        rows = [_row(buyin=50.0, prize=None)]
        edits = {RE.edit_key(rows[0]): {'prize': 500.0, 'rank': 1}}
        merged = RE.apply_edits(rows, edits)
        self.assertEqual(merged[0]['prize'], 500.0)
        self.assertEqual(merged[0]['rank'], 1)
        self.assertEqual(merged[0]['buyin'], 50.0)    # não tocado

    def test_itm_recomputa_quando_rank_editado(self):
        rows = [_row(rank=None, field=100, itm=None)]
        merged = RE.apply_edits(rows, {RE.edit_key(rows[0]): {'rank': 9}})
        self.assertTrue(merged[0]['itm'])             # 9 <= 100//5=20
        merged2 = RE.apply_edits([_row(rank=None, field=100)], {RE.edit_key(rows[0]): {'rank': 80}})
        self.assertFalse(merged2[0]['itm'])

    def test_manual_adiciona_torneio_perdido(self):
        # o caso "joguei 2, apareceu 1": c1 não foi gravado -> edição _manual vira linha nova
        rows = [_row(account='c0')]
        key = '2026-12-03#5|120261203|c1'
        edits = {key: {'_manual': True, 'account': 'c1', 'buyin': 100.0, 'prize': 0.0,
                       'rank': 135, 'field': 229, 'date': '2026-12-03'}}
        merged = RE.apply_edits(rows, edits)
        self.assertEqual(len(merged), 2)
        c1 = [r for r in merged if r.get('account') == 'c1'][0]
        self.assertEqual(c1['buyin'], 100.0)
        self.assertEqual(c1['date'], '2026-12-03')
        self.assertEqual(ss.summarize(merged).n, 2)   # agora os DOIS contam

    def test_por_conta(self):
        rows = [_row(account='c0', buyin=100.0, prize=300.0),
                _row(account='c1', session_id='2026-12-03#2', buyin=100.0, prize=0.0)]
        bya = ss.summarize_by_account(rows)
        self.assertEqual(set(bya), {'c0', 'c1'})
        self.assertEqual(bya['c0'].profit, 200.0)
        self.assertEqual(bya['c1'].profit, -100.0)
        self.assertEqual(ss.accounts(rows), ['c0', 'c1'])


class RoundTripIO(unittest.TestCase):
    def test_save_load_delete(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, 'result_edits.json')
        RE.save_edit('k1', {'prize': 100.0, 'lixo_ignorado': 9}, path=p)
        ed = RE.load_edits(p)
        self.assertIn('k1', ed)
        self.assertEqual(ed['k1']['prize'], 100.0)
        self.assertNotIn('lixo_ignorado', ed['k1'])   # só campos EDITABLE entram
        self.assertIn('_ts', ed['k1'])
        self.assertTrue(RE.delete_edit('k1', path=p))
        self.assertEqual(RE.load_edits(p), {})

    def test_load_tolerante(self):
        self.assertEqual(RE.load_edits(os.path.join(tempfile.mkdtemp(), 'nao_existe.json')), {})

    def test_load_rows_mescla_edicoes(self):
        d = tempfile.mkdtemp()
        jsonl = os.path.join(d, 'torneios_suprema.jsonl')
        import json
        with open(jsonl, 'w', encoding='utf-8') as fh:
            fh.write(json.dumps(_row(buyin=None, prize=None, rank=11, field=110)) + '\n')
        RE.save_edit('2026-12-03#1|020261203|c0', {'buyin': 100.0, 'prize': 320.0},
                     path=os.path.join(d, 'result_edits.json'))
        rows = ss.load_rows(jsonl)                     # merge_edits=True por padrão
        s = ss.summarize(rows)
        self.assertEqual(s.profit, 220.0)
        raw = ss.load_rows(jsonl, merge_edits=False)   # bruto puro, sem edição
        self.assertIsNone(ss.summarize(raw).profit if ss.summarize(raw).n_with_money else None)


if __name__ == '__main__':
    unittest.main(verbosity=2)
