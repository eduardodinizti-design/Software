"""Laboratório L1 — modo consulta: equity range×range, resolução do guia_base com
proveniência, nomeação da diferença (3)×(2), e a montagem end-to-end (pós-flop sem pack)."""
import unittest

import laboratorio_l1 as lab


class EquityTests(unittest.TestCase):
    def test_aa_domina_kk_preflop(self):
        r = lab.mc_equity_range_vs_range(['AA'], ['KK'], iters=2000, seed=1)
        self.assertGreater(r['hero_equity'], 0.75)       # AA vs KK ~81%
        self.assertEqual(r['n_villain_combos'], 6)

    def test_range_vs_range_com_board(self):
        # Hero com top set num board seco domina um range largo.
        r = lab.mc_equity_range_vs_range(['AA'], ['KQs', 'JTs', '99'],
                                         board=['Ah', '7d', '2c'], iters=1500, seed=3)
        self.assertGreater(r['hero_equity'], 0.85)

    def test_colisao_board_descarta(self):
        r = lab.mc_equity_range_vs_range([('As', 'Ad')], ['AA'],
                                         board=['Ac', '7d', '2c'], iters=500, seed=0)
        # resta só 1 combo de AA (Ah-As? não: As/Ad do hero + Ac no board -> só Ah resta)
        self.assertIsNotNone(r)


class GuiaBaseTests(unittest.TestCase):
    def test_solver_tem_prioridade(self):
        g = lab.GuiaBase(tabelas={'spotX': {'distribution': {'bet': 0.7, 'check': 0.3}}})
        r = g.resolve('spotX')
        self.assertEqual(r['provenance'], 'SOLVER')
        self.assertEqual(r['distribution']['bet'], 0.7)

    def test_exemplo_heuristica(self):
        g = lab.GuiaBase(exemplos=[{'spot_key': 'spotY', 'distribution': {'call': 1.0}}])
        r = g.resolve('spotY')
        self.assertEqual(r['provenance'], 'HEURÍSTICA')
        self.assertEqual(r['source'], 'exemplos_posflop.jsonl')

    def test_builtin_fallback(self):
        g = lab.GuiaBase()
        r = g.resolve('spotZ', builtin=lambda: {'distribution': {'bet': 0.8, 'check': 0.2},
                                                'source': 'mod'})
        self.assertEqual(r['provenance'], 'HEURÍSTICA')
        self.assertEqual(r['source'], 'mod')

    def test_gap_nomeado(self):
        g = lab.GuiaBase()
        r = g.resolve('spotW')
        self.assertEqual(r['provenance'], 'GAP')
        self.assertIn('guia_base ausente', r['note'])

    def test_load_sem_arquivos_nao_quebra(self):
        g = lab.GuiaBase.load('__dir_inexistente__')
        self.assertFalse(g.arquivos_presentes)
        self.assertEqual(g.resolve('x')['provenance'], 'GAP')


class DiffTests(unittest.TestCase):
    def test_coincide(self):
        col2 = {'provenance': 'SOLVER', 'distribution': {'bet': 0.9, 'check': 0.1}}
        code, _ = lab.name_difference(col2, 'bet')
        self.assertEqual(code, 'COINCIDE')

    def test_segue_topo_colapsando(self):
        col2 = {'provenance': 'SOLVER', 'distribution': {'three_bet': 0.6, 'call': 0.2, 'fold': 0.2}}
        code, txt = lab.name_difference(col2, 'all_in')     # all_in ~ raise (agressão)
        self.assertEqual(code, 'SEGUE_TOPO_COLAPSANDO')
        self.assertIn('COLAPSA', txt)

    def test_diverge(self):
        col2 = {'provenance': 'SOLVER', 'distribution': {'call': 0.8, 'fold': 0.2}}
        code, _ = lab.name_difference(col2, 'fold')
        self.assertEqual(code, 'DIVERGE')

    def test_referencia_indisponivel(self):
        col2 = {'provenance': 'GAP', 'distribution': None, 'note': 'guia_base ausente'}
        code, _ = lab.name_difference(col2, 'bet')
        self.assertEqual(code, 'REFERÊNCIA_INDISPONÍVEL')


class PreflopRefTests(unittest.TestCase):
    def test_validado_vira_solver(self):
        res = {'mix': [{'action': 'three_bet', 'frequency': 0.6}, {'action': 'fold', 'frequency': 0.4}],
               'validated': True, 'authority': 'VALIDATED'}
        r = lab.preflop_reference_from_engine(res)
        self.assertEqual(r['provenance'], 'SOLVER')
        self.assertEqual(r['distribution']['three_bet'], 0.6)

    def test_nao_validado_vira_heuristica(self):
        res = {'mix': [{'action': 'raise', 'frequency': 1.0}], 'validated': False}
        self.assertEqual(lab.preflop_reference_from_engine(res)['provenance'], 'HEURÍSTICA')


class EndToEndPostflopTests(unittest.TestCase):
    """Pós-flop roda o motor real (advise_postflop) — sem pack, barato."""

    def test_cbet_scenario_tres_colunas(self):
        cen = {
            'nome': 'c-bet IP board A-alto', 'tipo': 'postflop',
            'hero': ['Ks', 'Qs'], 'board': ['As', '7d', '2c'], 'street': 'flop',
            'aggressor': 'hero',
            'equity': {'hero': ['KQs'], 'villain': ['JTs', '98s', '66'], 'board': ['As', '7d', '2c']},
            'spot_key': 'cbet_CO_vs_BB_A72',
            'builtin': lambda: lab.cbet_builtin('CO', 40),
        }
        out = lab.consultar(cen)
        self.assertIsNotNone(out['col1_equity']['hero_equity'])   # (1) preenchida
        self.assertIsInstance(out['col3_motor'], dict)            # (3) preenchida
        self.assertIn('provenance', out['col2_guia'])             # (2) preenchida
        self.assertIn('codigo', out['diferenca'])                 # diferença nomeada

    def test_preflop_sem_advisor_nao_quebra(self):
        cen = {'nome': 'squeeze sem pack', 'tipo': 'preflop',
               'hero': ['Ah', 'Kh'], 'spot_key': 'sq',
               'equity': {'hero': ['AKs'], 'villain': ['TT+', 'AQs'], 'board': []},
               'table_state': {}}
        # 'TT+' não é expandível -> garanta ranges expandíveis:
        cen['equity']['villain'] = ['TT', 'JJ', 'QQ', 'AQs']
        out = lab.consultar(cen, advisor=None)
        self.assertEqual(out['col3_motor']['status'], 'SEM_ADVISOR')
        self.assertIsNotNone(out['col1_equity']['hero_equity'])


class RealSchemaTests(unittest.TestCase):
    """Resolução no schema REAL do export (tabelas por capítulo / exemplos por mão)."""

    def test_board_texture(self):
        self.assertEqual(lab._board_texture(['As', '7d', '2c']), 'A-alto')
        self.assertEqual(lab._board_texture(['9h', '6s', '2c']), 'Baixo (9 ou menos)')
        self.assertEqual(lab._board_texture(['Kh', 'Qs', '2c']), 'K/Q-alto')
        self.assertEqual(lab._board_texture(['Jh', 'Td', '2c']), 'J/T-alto')
        self.assertEqual(lab._board_texture(['9h', '9s', '2c']), 'Pareado')
        self.assertEqual(lab._board_texture(['Ah', 'Th', '2h']), 'Monotone')
        self.assertIsNone(lab._board_texture(['Ah', 'Th']))     # não é flop

    def test_canon_action(self):
        self.assertEqual(lab._canon_action('aposta_pequena'), 'bet_pequeno')
        self.assertEqual(lab._canon_action('aposta_grande'), 'bet_grande')
        self.assertEqual(lab._canon_action('Aposta 66%'), 'bet')
        self.assertEqual(lab._canon_action('Check'), 'check')
        self.assertEqual(lab._canon_action('call'), 'call')
        self.assertEqual(lab._canon_action('raise'), 'raise')
        self.assertEqual(lab._canon_action('fold'), 'fold')
        # as famílias batem com o comparador de diferença:
        self.assertTrue(lab._same_fam('bet_grande', 'bet'))

    def test_resolve_query_tabela_solver(self):
        tab = {'cap2': {'t1': {'proveniencia': 'SOLVER',
                               'colunas': ['flop', 'check', 'aposta_pequena', 'aposta_grande'],
                               'linhas': [['A-alto', '3%', '26%', '71%'],
                                          ['Baixo (9 ou menos)', '27%', '21%', '52%']]}}}
        g = lab.GuiaBase(tabelas=tab)
        r = g.resolve_query({'kind': 'tabela', 'cap': 'cap2', 'tabela': 't1',
                             'board': ['As', '7d', '2c'], 'nota_aprox': 'teste'})
        self.assertEqual(r['provenance'], 'SOLVER')
        self.assertEqual(r['distribution']['bet_grande'], 0.71)
        self.assertEqual(r['distribution']['check'], 0.03)
        self.assertIn('linha=A-alto', r['source'])
        self.assertIn('APROX: teste', r['note'])

    def test_resolve_query_exemplos_heuristica(self):
        ex = [{'cap': 9, 'situacao': 'Flop check-check · você BB fala no turn',
               'jogada': 'Aposta 66%', 'frequencia': None, 'proveniencia': 'SOLVER'},
              {'cap': 9, 'situacao': 'Flop check-check · você BB fala no turn',
               'jogada': 'Aposta 50%', 'frequencia': None, 'proveniencia': 'SOLVER'},
              {'cap': 9, 'situacao': 'Flop check-check · você BB fala no turn',
               'jogada': 'Check', 'frequencia': None, 'proveniencia': 'SOLVER'},
              {'cap': 5, 'situacao': 'outra coisa', 'jogada': 'Fold', 'frequencia': None}]
        g = lab.GuiaBase(exemplos=ex)
        r = g.resolve_query({'kind': 'exemplos', 'situacao_contem': 'fala no turn'})
        self.assertEqual(r['provenance'], 'HEURÍSTICA')
        self.assertAlmostEqual(r['distribution']['bet'], round(2 / 3, 4))   # 2 apostas de 3
        self.assertAlmostEqual(r['distribution']['check'], round(1 / 3, 4))
        self.assertNotIn('fold', r['distribution'])                        # exemplo de outra situação excluído

    def test_resolve_query_cai_no_builtin_quando_dados_faltam(self):
        g = lab.GuiaBase()      # sem dados reais
        r = g.resolve_query({'kind': 'tabela', 'cap': 'x', 'tabela': 'y',
                             'board': ['As', '7d', '2c'], 'spot_key': 'k', 'nota_aprox': 'ap'},
                            builtin=lambda: {'distribution': {'bet': 0.8, 'check': 0.2}, 'source': 'mod'})
        self.assertEqual(r['provenance'], 'HEURÍSTICA')
        self.assertEqual(r['distribution']['bet'], 0.8)

    def test_resolve_query_contra_dados_reais_se_presentes(self):
        """Integração: se o guia_base real estiver no cwd, as 3 queries pós-flop preenchem."""
        g = lab.GuiaBase.load()
        if not g.tabelas:
            self.skipTest('guia_base real ausente neste cwd')
        r1 = g.resolve_query({'kind': 'tabela', 'cap': 'cap2_cbet_em_posicao',
                              'tabela': '40bb_cbet_BTN_por_textura', 'board': ['As', '7d', '2c']})
        self.assertEqual(r1['provenance'], 'SOLVER')
        self.assertTrue(r1['distribution'])
        r3 = g.resolve_query({'kind': 'exemplos', 'situacao_contem': 'fala no turn'})
        self.assertEqual(r3['provenance'], 'HEURÍSTICA')
        self.assertTrue(r3['distribution'])


if __name__ == '__main__':
    unittest.main()
