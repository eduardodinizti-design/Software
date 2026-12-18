"""F39 — regressão: `preflop_coverage` lê `spread` como campo OPCIONAL por nó.

O pack validado vivo (`nvt-ranges-validados.json`) guarda `spread` por nó, mas nem
todo nó o carrega (1464 de 9552 não têm a chave) e, quando presente, pode ser None.
A ferramenta antes fazia `node['spread']` em `_ctx_key`/`query_grid` -> KeyError e
derrubava toda a auditoria de cobertura. Fix-raiz: `node.get('spread')`, tratando
"spread ausente" idêntico a `spread: None` (não se inventa spread).

Estes testes provam: (1) nó SEM a chave não quebra e cai no mesmo bucket de um nó
com `spread: None`; (2) se o pack real estiver presente, a cobertura roda limpa até
o fim sobre ele (não falha se o pack não existir neste ambiente)."""
import os
import unittest

import preflop_coverage as pc

_VAL = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'


def _node(spot, hero, vs=(), spread='__OMIT__', mode='chip_ev', stage='early', stack=25):
    """Nó mínimo. spread='__OMIT__' => a CHAVE spread NÃO é escrita (caso do bug)."""
    n = dict(context=dict(mode=mode, format='regular', stage=stage, players=9, stack=stack),
             spot=spot, hero=hero, vs=list(vs), validated=False)
    if spread != '__OMIT__':
        n['spread'] = spread
    return n


class SpreadOptionalTests(unittest.TestCase):
    def test_ctx_key_tolerates_missing_spread(self):
        """_ctx_key não pode levantar KeyError quando a chave 'spread' está ausente."""
        n = _node('open_raise', 'UTG')            # sem chave spread
        self.assertNotIn('spread', n)
        key = pc._ctx_key(n)                      # não deve lançar
        self.assertEqual(key[-1], None)           # ausente -> None

    def test_missing_key_and_explicit_none_share_bucket(self):
        """Nó sem a chave e nó com spread=None caem no MESMO contexto."""
        no_key = _node('open_raise', 'UTG')
        explicit_none = _node('open_raise', 'HJ', spread=None)
        self.assertEqual(pc._ctx_key(no_key), pc._ctx_key(explicit_none))

    def test_present_spread_behaves_as_before(self):
        """Nó COM spread continua separado por valor de spread (comportamento de hoje)."""
        a = _node('open_raise', 'UTG', spread='iguais')
        b = _node('open_raise', 'UTG', spread='curtos_ini')
        c = _node('open_raise', 'UTG', spread='iguais')
        self.assertEqual(pc._ctx_key(a), pc._ctx_key(c))
        self.assertNotEqual(pc._ctx_key(a), pc._ctx_key(b))

    def test_coverage_runs_on_mixed_pack(self):
        """Pack misturando nós COM e SEM spread roda coverage + summarize sem exceção."""
        nodes = [
            _node('open_raise', 'UTG'),                      # sem chave
            _node('open_raise', 'HJ', spread=None),          # None explícito
            _node('open_raise', 'CO', spread='iguais'),      # com valor
            _node('vs_open', 'BB', ('BTN',), spread='curtos_fim'),
            _node('vs_3bet', 'BTN', ('BB',)),                # sem chave
        ]
        pack = dict(nodes=nodes)
        rep = pc.coverage_by_context(pack)                   # não deve lançar
        s = pc.summarize(pack)                               # não deve lançar
        self.assertGreaterEqual(s['contexts'], 1)
        self.assertEqual(s['nodes_total'], len(nodes))

    def test_query_grid_tolerates_missing_spread(self):
        """query_grid também lê spread defensivamente (segundo call-site do bug)."""
        pack = dict(nodes=[_node('open_raise', 'UTG')])      # sem chave
        grid = pc.query_grid(pack, stacks=[25],
                             modes_stages=[('chip_ev', 'regular', 'early', None)],
                             spots=('open_raise',))
        self.assertEqual(grid[0]['kind'], 'solved')          # casou com o nó sem spread


class RealPackTests(unittest.TestCase):
    def test_real_validated_pack_runs_clean_to_end(self):
        """Prova sobre o pack REAL: a cobertura roda limpa até o fim (não falha se ausente)."""
        if not os.path.exists(_VAL):
            self.skipTest('pack validado não presente neste ambiente')
        import json
        with open(_VAL, encoding='utf-8') as fh:
            pack = json.loads(fh.read())
        # pré-condição do bug: o pack real tem nós SEM a chave spread
        missing = [n for n in pack['nodes'] if 'spread' not in n]
        self.assertTrue(missing, 'esperava nós sem a chave spread no pack real')
        s = pc.summarize(pack)                               # rodava para KeyError antes do fix
        self.assertEqual(s['nodes_total'], len(pack['nodes']))
        self.assertGreater(s['contexts'], 20)


if __name__ == '__main__':
    unittest.main()
