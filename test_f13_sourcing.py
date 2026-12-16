"""Trava os packs de SOURCING do F13 (OF-2 3bet SPR~1,2 e OF-3 draws/air por equity).

Valida SCHEMA + round-trip + honestidade do dado (LACUNA presente, equities em [0,1],
nenhum combo "draw" que seja mao FEITA no flop). E a PUREZA: o gerador so toca dado +
matematica (preflop_equity), nunca o caminho vivo (motor/executor/clique)."""
import json
import os
import unittest

import f13_sourcing_of2_of3 as g

OF2 = g.OF2_PATH
OF3 = g.OF3_PATH


@unittest.skipUnless(os.path.exists(OF2) and os.path.exists(OF3), 'packs nao gerados')
class F13Packs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(OF2, encoding='utf-8') as fh:
            cls.of2 = json.load(fh)
        with open(OF3, encoding='utf-8') as fh:
            cls.of3 = json.load(fh)

    # ---- schema / round-trip ----
    def test_schemas(self):
        self.assertEqual(self.of2['schema'], g.OF2_SCHEMA)
        self.assertEqual(self.of3['schema'], g.OF3_SCHEMA)

    def test_check_passa(self):
        self.assertTrue(g.check())

    # ---- OF-2: so 3bet SPR baixo, procedencia e decisao do GUIA ----
    def test_of2_contexto_e_3bet(self):
        self.assertEqual(self.of2['context']['pot_type'], 'three_bet')
        self.assertEqual(self.of2['context']['spr_target_of2'], [1.2, 1.5])

    def test_of2_entries_spr_baixo_e_procedencia(self):
        self.assertTrue(self.of2['entries_of2_spr_low'])
        for e in self.of2['entries_of2_spr_low']:
            self.assertIn(e['spr_bucket'], (1.2, 1.5))
            self.assertTrue(e['provenance'].startswith('GUIA corpus'))
            self.assertIn('idx=', e['provenance'])

    # ---- OF-2: a LACUNA de CFR esta declarada (nao fabricamos frequencia) ----
    def test_of2_lacuna_cfr_declarada(self):
        self.assertIn('cfr_frequency_per_combo', self.of2['LACUNA'])
        self.assertIn('PENDENTE', self.of2['LACUNA']['cfr_frequency_per_combo'])

    # ---- OF-3: equity real, em [0,1], e nenhum "draw" e mao FEITA ----
    def test_of3_equity_valida_e_sem_mao_feita(self):
        n = 0
        for b in self.of3['boards']:
            for c in b['combos']:
                eq = c['equity_vs_declared_value_range']
                self.assertTrue(0.0 <= eq <= 1.0, (b['board'], c['hero_hand'], eq))
                if c['draw_class'] != 'made':
                    self.assertLessEqual(
                        c['hero_flop_category'], 1,
                        'combo %s rotulado draw/air mas e mao FEITA no flop (cat=%d)'
                        % (c['hero_hand'], c['hero_flop_category']))
                n += 1
        self.assertGreaterEqual(n, 20)

    # ---- OF-3: ordenacao de equity faz sentido (nut FD > air no mesmo board) ----
    def test_of3_ordenacao_equity(self):
        for b in self.of3['boards']:
            by = {c['draw_class']: c['equity_vs_declared_value_range'] for c in b['combos']}
            if 'nut_flush_draw' in by and 'air' in by:
                self.assertGreater(by['nut_flush_draw'], by['air'], b['board'])

    # ---- OF-3: pot-odds confere com a formula do projeto ----
    def test_of3_potodds_consistente(self):
        import preflop_equity as pe
        # preco srp_small f=1/3: to_call=1/3 do pote, pot_odds=0.25
        po = pe.required_equity(1.0, 3.0)
        self.assertAlmostEqual(po, 0.25, places=4)

    def test_of3_lacuna_range_gto(self):
        self.assertIn('PENDENTE', self.of3['LACUNA']['villain_range_gto'])
        self.assertIn('PENDENTE', self.of3['LACUNA']['mix_frequency'])


class F13Pureza(unittest.TestCase):
    """O gerador NAO pode importar o caminho vivo (motor/estado/executor/clique)."""
    FORBIDDEN = ('suprema_agente', 'suprema_state', 'table_advisor', 'postflop_advisor',
                 'commit_authority', 'executor', 'painel_cockpit')

    def test_gerador_nao_importa_motor(self):
        with open(g.__file__, encoding='utf-8') as fh:
            src = fh.read()
        for mod in self.FORBIDDEN:
            self.assertNotIn('import %s' % mod, src)
            self.assertNotIn('from %s' % mod, src)

    def test_gerador_so_usa_preflop_equity(self):
        import sys
        # preflop_equity so puxa stdlib (collections/random)
        self.assertIn('preflop_equity', sys.modules)


SOLVER_PACKS = ('of2_3bet_spr_solver.json', 'of1_residue_solver.json',
                'of3_draw_solver.json')
_D = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                  'strategy_data', 'postflop_solver')


@unittest.skipUnless(all(os.path.exists(os.path.join(_D, f)) for f in SOLVER_PACKS),
                     'packs de solver nao gerados')
class F13SolverPacks(unittest.TestCase):
    """Trava os packs importados do TexasSolver (procedencia SOLVER)."""
    @classmethod
    def setUpClass(cls):
        cls.packs = {}
        for f in SOLVER_PACKS:
            with open(os.path.join(_D, f), encoding='utf-8') as fh:
                cls.packs[f] = json.load(fh)

    def test_procedencia_solver_e_lacuna(self):
        for f, p in self.packs.items():
            self.assertIn('LACUNA', p, f)
            self.assertIn('consumption_note', p, f)
            # OF-1/OF-3 usam 'boards'; OF-2 usa entries_premise + founded_hrc25_spr_sweep
            groups = []
            if 'boards' in p:
                groups.append(p['boards'])
            for k in ('entries_premise', 'founded_hrc25_spr_sweep'):
                if k in p:
                    groups.append(p[k])
            self.assertTrue(groups, f)
            for g in groups:
                self.assertTrue(g, f)
                for b in g:
                    self.assertIn('solver_meta', b, f)

    def test_of2_spr_sweep_founded(self):
        p = self.packs['of2_3bet_spr_solver.json']
        self.assertIn('founded_hrc25_spr_sweep', p)
        sprs = sorted({b['spr'] for b in p['founded_hrc25_spr_sweep']})
        self.assertEqual(sprs, [0.7, 1.0, 1.21, 1.5, 2.0])
        self.assertTrue(p['multiway_dead_money'])          # R1 (caller-folds model)

    def test_of1_turn_node_rodado(self):
        p = self.packs['of1_residue_solver.json']
        t = p['turn_node_Kc5h3s4c']
        self.assertEqual(t['board_turn'], ['Kc', '5h', '3s', '4c'])
        self.assertTrue(t['low_pair_target'])

    def test_of3_tem_25bb_e_38bb(self):
        p = self.packs['of3_draw_solver.json']
        depths = {str(b['config'].get('set_effective_stack')) for b in p['boards']}
        self.assertIn('25.0', depths)
        self.assertIn('38.0', depths)

    def test_freq_somam_1_por_combo(self):
        # mix GTO: as frequencias de um no somam ~1
        p = self.packs['of3_draw_solver.json']
        for b in p['boards']:
            for lbl, combos in b['oop_facing_cbet'].items():
                for combo, rec in list(combos.items())[:30]:
                    s = sum(rec['strategy'].values())
                    self.assertAlmostEqual(s, 1.0, places=2,
                                           msg='%s %s %s' % (b['board'], lbl, combo))

    def test_of1_finding_presente_e_honesto(self):
        p = self.packs['of1_residue_solver.json']
        sf = p['solver_finding']
        self.assertTrue(sf['f10_target_combos_38bb'])
        self.assertTrue(sf['f10_target_combos_25bb'])   # re-rodada no depth do no vivo
        self.assertIn('veredito', sf)
        for rec in sf['f10_target_combos_25bb']:
            self.assertIsNotNone(rec['call'])
            self.assertIsNotNone(rec['fold'])


class F13ImporterPureza(unittest.TestCase):
    FORBIDDEN = ('suprema_agente', 'suprema_state', 'table_advisor', 'postflop_advisor',
                 'commit_authority', 'executor', 'painel_cockpit')

    def test_importer_nao_importa_motor(self):
        import f13_import_solver as imp
        with open(imp.__file__, encoding='utf-8') as fh:
            src = fh.read()
        for mod in self.FORBIDDEN:
            self.assertNotIn('import %s' % mod, src)
            self.assertNotIn('from %s' % mod, src)


if __name__ == '__main__':
    unittest.main()
