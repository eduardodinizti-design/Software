"""TRAVA do dumper passivo (auto-captura na vez do hero). Offline: estado/captura/tela falsos, temp dir."""
import json
import os
import tempfile
import unittest

import numpy as np

import ppp_dump as D


def _blue(w=3840, h=1440):
    f = np.zeros((h, w, 3), np.uint8)
    f[:] = (28, 60, 150)      # azul = feltro PPPoker (passa no felt_check)
    return f


def _state(heroturn=True, cards=('6s', '8s'), board=(), tocall=0.5, rid='14846843'):
    return {rid: {'heroturn': heroturn, 'hero_cards_mt': list(cards), 'board': list(board),
                  'tocall': tocall, 'heroseat': 4}}


def _trivial_to_screen(box, *, window_rect, frame_size):
    x, y, w, h = box
    wx, wy = window_rect[0], window_rect[1]
    return (wx + x, wy + y, w, h)


class PureHelpers(unittest.TestCase):
    def test_hand_sig_muda_por_decisao(self):
        t = _state()['14846843']
        self.assertEqual(D.hand_sig('A', t), D.hand_sig('A', dict(t)))         # mesmo spot = mesma chave
        self.assertNotEqual(D.hand_sig('A', t), D.hand_sig('B', t))            # mesa difere
        t2 = dict(t, tocall=4.0)
        self.assertNotEqual(D.hand_sig('A', t), D.hand_sig('A', t2))           # aposta difere

    def test_hero_turn_tables_filtra(self):
        st = {'A': {'heroturn': True}, 'B': {'heroturn': False}, 'C': {'nope': 1}}
        self.assertEqual([r for r, _ in D.hero_turn_tables(st)], ['A'])

    def test_estrutura_aninhada_real(self):
        # estado REAL: heroturn/board/tocall vivem em t['table']; hero_cards_mt no topo do roomid
        st = {'14846843': {'ts': 1, 'room': {}, 'hero_cards_mt': ['Kh', '4c'],
                           'table': {'heroturn': True, 'tocall': 30000, 'board': [], 'heroseat': 5},
                           'players': []},
              '14839107': {'table': {'heroturn': False}, 'hero_cards_mt': []}}
        self.assertEqual([r for r, _ in D.hero_turn_tables(st)], ['14846843'])
        sig = D.hand_sig('14846843', st['14846843'])
        self.assertEqual(sig, ('14846843', ('Kh', '4c'), 0, 30000.0))     # lê de t['table']

    def test_chain_report_mapeia_botoes_e_resolve(self):
        view = {'crop': object(), 'origin': (100, 50), 'window_rect': (-1280, 0, 3840, 1440),
                'full_size': (3840, 1440), 'box': (100, 50, 700, 1300)}
        rb = lambda crop: {'status': 'EXPERIMENTAL_BUTTON_ROW',
                           'buttons': [{'label': 'FOLD', 'box': [10, 1000, 80, 40]},
                                       {'label': 'CALL', 'box': [110, 1000, 80, 40]}]}
        import ppp_execute
        decision = {'recommended': 'call', 'to_call_bb': 2.0, 'pos': 'BB', 'hero': ['6s', '8s']}
        entry = {'table': {'tocall': 2000, 'board': []}, 'hero_cards_mt': ['6s', '8s']}
        rep = D.chain_report('14846843', entry, decision, view,
                             read_buttons=rb, to_screen=_trivial_to_screen, resolve=ppp_execute.resolve_click)
        self.assertEqual(rep['buttons_status'], 'EXPERIMENTAL_BUTTON_ROW')
        self.assertEqual(rep['n_buttons'], 2)
        self.assertEqual(rep['recommended'], 'call')
        # FOLD: origin(100,50)+box(10,1000) -> frame(110,1050) -> tela(-1280+110, 1050) centro +(40,20)
        self.assertEqual(rep['buttons'][0]['screen_center'], [-1280 + 100 + 10 + 40, 1050 + 20])
        # resolve_click p/ 'call' c/ aposta -> botão do MEIO (CALL [110,..]) -> click no centro dele
        self.assertEqual(rep['resolve_action'], 'CALL')
        self.assertEqual(rep['click_screen'], [-1280 + 100 + 110 + 40, 1050 + 20])


def _entry(advice=True, cards=('6s', '8s'), board=(), tocall=0.5):
    """entry no formato do load_capture (tem 'players'); '_advice' só marca o que o decide falso retorna."""
    return {'table': {'board': list(board), 'tocall': tocall}, 'players': [],
            'hero_cards_mt': list(cards), '_advice': advice}


class RunLoop(unittest.TestCase):
    RENDER = [5760.0, 2160.0]
    TILES = {'14846843': [2626, 741, 3377, 2077]}     # projeta dentro de um frame 3840x1440

    def _run(self, outdir, ticks, *, once=True, keep=40):
        import threading
        it = iter(ticks)
        stop = threading.Event()

        def entries_source():
            try:
                return next(it)
            except StopIteration:
                stop.set()            # acabaram os ticks -> encerra o vigia (evita laço infinito no teste)
                return []

        def decide(rid, entry):       # cérebro falso: ADVICE sse a entry marca _advice
            if entry.get('_advice'):
                return {'status': 'ADVICE', 'recommended': 'check', 'to_call_bb': 0.0,
                        'pos': 'BB', 'hero': entry.get('hero_cards_mt')}
            return {'status': 'ABSTAIN', 'recommended': None}

        rb = lambda crop: {'status': 'EXPERIMENTAL_BUTTON_ROW',
                           'buttons': [{'label': 'CHECK', 'box': [300, 1200, 80, 40]}]}
        resolve = lambda rec, br, to_call_bb=None: {'kind': 'single', 'action': 'CHECK',
                                                    'box': [300, 1200, 80, 40]}
        n = D.run(entries_source=entries_source, decide=decide, capture=lambda wr: _blue(),
                  discover_rect=lambda: (-1280, 0, 3840, 1440),
                  tiles_source=lambda: (self.RENDER, self.TILES), read_buttons=rb,
                  to_screen=_trivial_to_screen, resolve=resolve, outdir=outdir, keep=keep, interval=0,
                  once=once, stop=stop, sleep=lambda s: None, log=lambda *a, **k: None)
        return n

    def test_grava_na_vez_do_hero(self):
        with tempfile.TemporaryDirectory() as d:
            n = self._run(d, [[('14846843', _entry(advice=True))]])
            self.assertEqual(n, 1)
            reps = [f for f in os.listdir(d) if f.endswith('.json')]
            self.assertEqual(len(reps), 1)
            rep = json.load(open(os.path.join(d, reps[0]), encoding='utf-8'))
            self.assertEqual(rep['resolve_action'], 'CHECK')
            self.assertIn('click_screen', rep)                 # coord do clique gravada

    def test_nao_grava_fora_da_vez(self):
        with tempfile.TemporaryDirectory() as d:
            n = self._run(d, [[('14846843', _entry(advice=False))]], once=False)
            self.assertEqual(n, 0)
            self.assertEqual([f for f in os.listdir(d) if f.endswith('.json')], [])

    def test_dedup_mesma_mao(self):
        with tempfile.TemporaryDirectory() as d:
            e = _entry(advice=True)
            n = self._run(d, [[('14846843', e)], [('14846843', e)]], once=False)
            self.assertEqual(n, 1)

    def test_prune_mantem_so_keep(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(5):
                open(os.path.join(d, '2026%02d_x.json' % i), 'w').close()
            D.prune_dumps(d, keep=2)
            self.assertEqual(len([f for f in os.listdir(d) if f.endswith('.json')]), 2)


if __name__ == '__main__':
    unittest.main()
