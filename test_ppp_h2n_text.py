"""TRAVA do HAND HISTORY H2N .txt do PPPoker (hospedado no emitter): RoomRouter (capturar_maos) ->
HandAccumulator(room="PPPoker") -> HandTextSink grava .txt no padrão Hand2Note. OFFLINE: eventos
sintéticos de uma mão completa (sem Frida); valida round-trip pelo parser hand_history.parse_hand_histories.
"""
import os
import sys
import tempfile
import unittest

# RoomRouter vive em research/ppp_il2cpp/capturar_maos.py
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'research', 'ppp_il2cpp'))

from hand_text_sink import HandTextSink
from hand_history import parse_hand_histories
from capturar_maos import RoomRouter


def _feed_one_hand(router, room=777):
    """Uma mão COMPLETA (3-handed) via os eventos que o capturar_maos.js emite (mesmos shapes)."""
    router.route({'t': 'dealer', 'room': room, 'button': 2, 'sb_seat': 0, 'bb_seat': 1,
                  'seats': [{'seat': 0, 'stack': 10000}, {'seat': 1, 'stack': 10000},
                            {'seat': 2, 'stack': 10000}]})
    router.route({'t': 'seat', 'room': room, 'seat': 0, 'uid': 100, 'nick': 'A', 'stack': 10000})
    router.route({'t': 'seat', 'room': room, 'seat': 1, 'uid': 200, 'nick': 'B', 'stack': 10000})
    router.route({'t': 'seat', 'room': room, 'seat': 2, 'uid': 300, 'nick': 'HERO', 'stack': 10000, 'hero': True})
    # PREFLOP: abre a mão (stage=1), posta SB/BB, cartas do herói, ações
    router.route({'t': 'round_start', 'room': room, 'stage': 1, 'cur_blind': 50})
    router.route({'t': 'action', 'room': room, 'seat': 0, 'atype': 8, 'chips': 50})   # SB
    router.route({'t': 'action', 'room': room, 'seat': 1, 'atype': 9, 'chips': 100})  # BB
    router.route({'t': 'hand_card', 'room': room, 'cards': ['As', 'Kd']})
    router.route({'t': 'action', 'room': room, 'seat': 2, 'atype': 7, 'chips': 300})  # herói agride (raise)
    router.route({'t': 'action', 'room': room, 'seat': 0, 'atype': 1})                # SB folda
    router.route({'t': 'action', 'room': room, 'seat': 1, 'atype': 3, 'chips': 200})  # BB paga
    # FLOP
    router.route({'t': 'round_start', 'room': room, 'stage': 2, 'board': ['Qh', '7c', '2d']})
    router.route({'t': 'action', 'room': room, 'seat': 1, 'atype': 2})                # check
    router.route({'t': 'action', 'room': room, 'seat': 2, 'atype': 7, 'chips': 400})  # bet
    router.route({'t': 'action', 'room': room, 'seat': 1, 'atype': 1})                # folda
    # WINNER (fim da mão)
    router.route({'t': 'winner', 'room': room, 'winners': [{'seat': 2, 'chips': 700}],
                  'seat_uids': [{'seat': 0, 'uid': 100}, {'seat': 1, 'uid': 200}, {'seat': 2, 'uid': 300}]})


class H2NTextoPPPoker(unittest.TestCase):
    def test_mao_sai_em_txt_valido_e_parseavel(self):
        with tempfile.TemporaryDirectory() as base:
            sink = HandTextSink(base=base)
            router = RoomRouter(sink, 'test_torneio')
            _feed_one_hand(router)
            router.close_all()                  # finaliza a mão aberta -> grava o .txt
            self.assertGreaterEqual(sink.count, 1, 'nenhuma mão gravada')
            path = sorted(sink.written)[0]
            self.assertTrue(path.endswith('.txt'))
            with open(path, encoding='utf-8') as _fh:
                text = _fh.read()
            # padrão Hand2Note/PokerStars
            self.assertIn('PPPoker', text)              # sala no cabeçalho
            self.assertIn('*** HOLE CARDS ***', text)
            self.assertIn('Dealt to', text)             # cartas do herói emitidas
            self.assertIn('*** SUMMARY ***', text)
            # ROUND-TRIP: o parser do NvtTracker ACEITA a mão (formato válido/completo)
            hands = parse_hand_histories(text)
            self.assertGreaterEqual(len(hands), 1, 'parser não reconheceu a mão (formato inválido)')

    def test_mesas_distintas_nao_se_misturam(self):
        with tempfile.TemporaryDirectory() as base:
            sink = HandTextSink(base=base)
            router = RoomRouter(sink, 'test')
            _feed_one_hand(router, room=111)
            _feed_one_hand(router, room=222)
            router.close_all()
            self.assertEqual(sink.count, 2)             # 1 mão por mesa
            self.assertEqual(len(sink.written), 2)      # arquivos distintos (table_tag por roomid)


if __name__ == '__main__':
    unittest.main()
