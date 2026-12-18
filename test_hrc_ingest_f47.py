"""F47 — conserto do limp-trap no ingestor HRC. Contratos (nos DOIS sentidos):

  (+) limp mapeado: o SB first-in vira um nó `open_raise:SB` canônico com a AÇÃO `limp`
      (completar o blind) e fold REAL — nunca o fold inflado do _derive_fold;
  (+) fold real preservado: mão que o solver realmente folda (limp.sb.fold=1) segue fold=1;
  (-) resíduo irreconciliável vira ERRO explícito (falha barulhenta), nunca fold mascarado:
        - rfi.SB diverge de limp.sb  -> SB_RECON_RAISE/SHOVE_DIVERGE
        - rfi.SB sem bloco limp.sb   -> SB_RFI_SEM_LIMP_BLOCK
        - limp.<outra_posicao>       -> LIMP_TRAP_NOVA_POSICAO
  (=) uma cópia canônica só: nenhum nó `sb_first_in` é emitido (absorvido no open_raise:SB);
  (regressão) o corpus HRC real inteiro ingere SEM erro e o advisor recomenda `limp`.
"""
import json
import os
import tempfile
import unittest
from pathlib import Path

import hrc_ingest as hi

HRC_DIR = (r'C:\Meus Projetos\Aplicativos'
           r'\range-coach-pro-356340d98ec068ef07fd3d6221bdc5c53bf4dff7\public\solver\hrc')


def _sb_hrc(name='hrc_preitm_iguais_icm_30', *, raise_aa=0.12, limp_aa=0.88, fold_aa=0.0,
            allin_aa=0.0, inject_recon_break=False, drop_limp_sb=False, extra_limp_pos=None):
    """HRC mínimo com rfi.SB + limp.sb consistentes (reconciliáveis), salvo quando um
    parâmetro de sabotagem é ligado p/ provar a falha barulhenta. Ordem embaralhada."""
    hands = list(reversed(hi.HANDS))
    iaa, i72 = hands.index('AA'), hands.index('72o')
    n = 169
    z = [0.0] * n

    def one(i, v):
        a = list(z)
        a[i] = v
        return a

    # rfi.SB: raise + shove (o resto é limp/fold, que vive em limp.sb)
    rfi_raise = one(iaa, raise_aa)
    rfi_shove = one(iaa, allin_aa)
    # limp.sb (fonte canônica): raise==rfi.raise, allin==rfi.shove, call=LIMP, fold=REAL.
    # Default p/ TODAS as 169 classes = fold real 1.0 (somam 1); AA e 72o são sobrescritos.
    lraise = one(iaa, 0.3 if inject_recon_break else raise_aa)      # sabota raise se pedido
    lallin = one(iaa, allin_aa)
    lcall = one(iaa, limp_aa)
    lfold = [1.0] * n                                              # fold real p/ o lixo todo
    lfold[iaa] = fold_aa                                           # AA: fold real = fold_aa (0)
    lfold[i72] = 1.0                                              # 72o: fold real = 1.0
    limp = {'bbVsLimp': {'check': {'freq': [1.0] * n, 'ev': z}, 'raise': {'freq': z, 'ev': z}}}
    if not drop_limp_sb:
        limp['sb'] = {'raise': {'freq': lraise, 'ev': z}, 'allin': {'freq': lallin, 'ev': z},
                      'call': {'freq': lcall, 'ev': z}, 'fold': {'freq': lfold, 'ev': z}}
    if extra_limp_pos:
        limp[extra_limp_pos] = {'call': {'freq': [1.0] * n, 'ev': z}}
    rfi = {'SB': {'raise': rfi_raise, 'shove': rfi_shove, 'ev': {'raise': [1.0] * n}}}
    if extra_limp_pos:
        # uma posição extra em rfi que casa com o bloco limp.<pos> injetado
        rfi[extra_limp_pos.upper()] = {'raise': one(iaa, 0.5), 'shove': z, 'ev': {'raise': [1.0] * n}}
    return {'format': 1, 'name': name, 'note': 'syn', 'unit': 'bb', 'version': 'syn',
            'source': 'TEST', 'stacks': [30.0] * 9, 'hands': hands,
            'rfi': rfi, 'resp': {}, 'opv3': {}, 'limp': limp}


def _write(d, obj):
    f = Path(d) / (obj['name'] + '.json')
    f.write_text(json.dumps(obj), encoding='utf-8')
    return f


class ActionMapTests(unittest.TestCase):
    def test_action_map_has_limp_and_complete(self):
        self.assertEqual(hi.ACTION_MAP.get('limp'), 'limp')
        self.assertEqual(hi.ACTION_MAP.get('complete'), 'limp')
        # 'call' continua sendo call (vs_open/vs_3bet = pagar aposta) — NÃO foi globalmente remapeado
        self.assertEqual(hi.ACTION_MAP.get('call'), 'call')


class LimpMappedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_sb_first_in_carries_limp_not_inflated_fold(self):
        nodes, _ = hi.nodes_from_file(_write(self.tmp, _sb_hrc()))
        sb = [n for n in nodes if n['spot'] == 'open_raise' and n['hero'] == 'SB']
        self.assertEqual(len(sb), 1)                               # uma cópia canônica
        n = sb[0]
        self.assertIn('limp', n['actions'])
        iaa = hi.HANDS.index('AA')
        self.assertAlmostEqual(n['freq']['limp'][iaa], 0.88, places=4)   # AA LIMPA 88%
        self.assertAlmostEqual(n['freq']['fold'][iaa], 0.0, places=4)    # AA NÃO folda
        self.assertAlmostEqual(n['freq']['raise'][iaa], 0.12, places=4)

    def test_real_fold_preserved(self):
        nodes, _ = hi.nodes_from_file(_write(self.tmp, _sb_hrc()))
        n = [x for x in nodes if x['spot'] == 'open_raise' and x['hero'] == 'SB'][0]
        i72 = hi.HANDS.index('72o')
        self.assertAlmostEqual(n['freq']['fold'][i72], 1.0, places=4)    # 72o fold REAL=1
        self.assertAlmostEqual(n['freq']['limp'][i72], 0.0, places=4)

    def test_no_sb_first_in_node_emitted(self):
        nodes, _ = hi.nodes_from_file(_write(self.tmp, _sb_hrc()))
        self.assertFalse(any(x['spot'] == 'sb_first_in' for x in nodes))  # absorvido

    def test_reconciled_origin_label(self):
        nodes, _ = hi.nodes_from_file(_write(self.tmp, _sb_hrc()))
        n = [x for x in nodes if x['spot'] == 'open_raise' and x['hero'] == 'SB'][0]
        self.assertEqual(n['origin'], 'HRC_sb_first_in_reconciled')
        self.assertFalse(n['validated'])                          # estudo até homologação


class NoisyFailureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_recon_divergence_raises(self):
        f = _write(self.tmp, _sb_hrc(inject_recon_break=True))
        with self.assertRaises(hi.IngestError) as cm:
            hi.nodes_from_file(f)
        self.assertIn('SB_RECON_RAISE_DIVERGE', str(cm.exception))

    def test_missing_limp_sb_raises(self):
        f = _write(self.tmp, _sb_hrc(drop_limp_sb=True))
        with self.assertRaises(hi.IngestError) as cm:
            hi.nodes_from_file(f)
        self.assertIn('SB_RFI_SEM_LIMP_BLOCK', str(cm.exception))

    def test_new_limp_position_raises(self):
        # bloco limp.co + rfi.CO => padrão resíduo->fold em NOVA posição -> erro explícito
        f = _write(self.tmp, _sb_hrc(extra_limp_pos='co'))
        with self.assertRaises(hi.IngestError) as cm:
            hi.nodes_from_file(f)
        self.assertIn('LIMP_TRAP_NOVA_POSICAO', str(cm.exception))


@unittest.skipUnless(os.path.isdir(HRC_DIR), 'corpus HRC bruto ausente')
class RegressionTests(unittest.TestCase):
    def test_full_corpus_ingests_without_error(self):
        import glob
        paths = sorted(p for p in glob.glob(os.path.join(HRC_DIR, '*.json'))
                       if os.path.basename(p) != 'manifest.json')
        pack = hi.build_pack(paths)                                # não levanta
        sb = [n for n in pack['nodes'] if n['spot'] == 'open_raise' and n['hero'] == 'SB']
        self.assertEqual(len(sb), 44)                             # 1 por arquivo
        self.assertTrue(all('limp' in n['actions'] for n in sb))
        self.assertFalse(any(n['spot'] == 'sb_first_in' for n in pack['nodes']))

    def test_advisor_recommends_limp_for_premium_sb_first_in(self):
        """Consumo end-to-end: nó reconciliado promovido -> advise_first_in(AA,SB,30bb,icm)
        recomenda LIMP (a ação mais frequente), não fold."""
        from preflop_advisor import PreflopAdvisor
        import promover_ranges as pr
        f = os.path.join(HRC_DIR, 'hrc_preitm_iguais_icm_30.json')
        pack = hi.build_pack([f])
        out, added, _ = pr.promote({'format': 'nvt-range-export', 'version': 1, 'nodes': [],
                                    'hands': list(hi.HANDS)}, pack, {'icm', 'pko_icm'})
        tmp = Path(tempfile.mkdtemp()) / 'cand.json'
        tmp.write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')
        adv = PreflopAdvisor.from_file(tmp, strict=False)
        r = adv.advise_first_in(hero_cards=['As', 'Ad'], hero_position='SB', stack_bb=30,
                                mode='icm', stage='mid', players=9, spread='iguais')
        self.assertEqual(r['status'], 'ADVICE')
        self.assertEqual(r['recommended'], 'limp')               # AA LIMPA, não folda


if __name__ == '__main__':
    unittest.main()
