"""Testes do xpoker_state: decode de cartas (valores REAIS crackeados) + construção do modelo
a partir de mensagens; replay do material real capturado se presente."""
import os
import json
import base64

import pytest

import xpoker_state as xs


# -- decode de cartas (ranks validados do board real [771,524,514,517]) --------
def test_decode_card_ranks_reais():
    assert xs.decode_card(771)[0] == "3"    # 771 & 0xFF = 3
    assert xs.decode_card(524)[0] == "Q"    # 524 & 0xFF = 12 -> Q
    assert xs.decode_card(514)[0] == "2"    # 514 & 0xFF = 2
    assert xs.decode_card(517)[0] == "5"    # 517 & 0xFF = 5


def test_decode_card_naipe_index():
    # 524/514/517 sao do MESMO naipe (code>>8 == 2) -> board com flush draw (coerente com a mao real)
    assert xs.decode_card(524)[1] == xs.decode_card(514)[1] == xs.decode_card(517)[1]
    # 771 e de naipe diferente (code>>8 == 3)
    assert xs.decode_card(771)[1] != xs.decode_card(514)[1]


def test_decode_card_broadway():
    assert xs.decode_card((0 << 8) | 14) == "As"
    assert xs.decode_card((1 << 8) | 13) == "Kh"
    assert xs.decode_card((2 << 8) | 11) == "Jd"
    assert xs.decode_card((3 << 8) | 10) == "Tc"
    assert xs.decode_card((0 << 8) | 9) == "9s"


# -- construcao do modelo a partir de mensagens (valores reais observados) ------
def test_feed_constroi_mao():
    t = xs.XPokerTable()
    t.feed("pk.CompetitionBlindDetailBRC", {"detail": {"sb": "20000", "bb": "40000", "ante": "5000"}})
    t.feed("pk.TexasRoundBeginBRC", {"round": "TEXAS_BETTING_ROUND_FLOP", "board_cards": [771, 524, 514]})
    t.feed("pk.TexasGameActionBRC", {"hand_id": "H1", "action": "TEXAS_ACTION_CHECK",
                                     "action_chips": "0", "remaining_chips": "1539500", "seat_id": 3})
    t.feed("pk.ActionInfoBroadcastBRC", {"seat_id": 2, "require_call_amount": "0",
                                         "minimum_raise_amount": "30000", "maximum_raise_amount": "4531600"})
    t.feed("pk.TexasRoundEndBRC", {"pot": ["175000"]})
    t.feed("pk.TexasRoundBeginBRC", {"round": "TEXAS_BETTING_ROUND_TURN", "board_cards": [517]})

    s = t.snapshot()
    assert s["street"] == "turn"
    assert len(s["board"]) == 4                      # flop(3) + turn(1), sem duplicar
    assert s["board"][0][0] == "3" and s["board"][1][0] == "Q"
    assert s["blinds"] == {"sb": "20000", "bb": "40000", "ante": "5000"}
    assert s["pot"] == "175000"
    assert s["turn"]["seat"] == 2 and s["turn"]["min_raise"] == "30000"
    assert s["n_actions"] == 1


def test_game_start_reseta_mao():
    t = xs.XPokerTable()
    t.feed("pk.TexasRoundBeginBRC", {"round": "TEXAS_BETTING_ROUND_FLOP", "board_cards": [771, 524, 514]})
    t.feed("pk.TexasGameStartBRC", {"hand_id": "H2", "dealer_seat_id": 1, "sb_seat_id": 2,
                                    "bb_seat_id": 3, "seat_info": [{"seat_id": 1}, {"seat_id": 2}]})
    s = t.snapshot()
    assert s["hand_id"] == "H2" and s["board"] == [] and s["n_seats"] == 2


# -- replay do material REAL capturado (se presente) ---------------------------
_MAT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs", "xpoker_raw", "ws_7164.jsonl")


def _replay_material():
    import xpoker_proto
    from google.protobuf.json_format import MessageToDict
    t = xs.XPokerTable()
    n = 0
    for ln in open(_MAT, encoding="utf-8"):
        try:
            o = json.loads(ln)
            pt, body = o.get("proto_type"), o.get("proto_body")
            if not pt or not body:
                continue
            msg = xpoker_proto.decode(pt, base64.b64decode(body))
            t.feed(pt, MessageToDict(msg, preserving_proto_field_name=True))
            n += 1
        except Exception:
            continue
    return t, n


@pytest.mark.skipif(not os.path.exists(_MAT), reason="material ws_7164.jsonl ausente")
def test_replay_material_real():
    t, n = _replay_material()
    assert n > 0
    s = t.snapshot()
    # o material real cobre flop/turn com board + pote + vez
    assert len(s["board"]) >= 3
    assert s["pot"] is not None
    assert s["turn"] is not None


# -- BRIDGE de cartas X-Poker -> PPPoker (rank CONFIRMADO; round-trip íntegro) --
def test_bridge_rank_confirmado_e_roundtrip():
    import ppp_cards
    # o inteiro PPPoker decodado pelo CÉREBRO == a carta que o X-Poker decodou (independe do naipe)
    for code in [771, 524, 514, 517]:
        assert ppp_cards.decode_card(xs.to_ppp_code(code)) == xs.decode_card(code)
    # rank explícito (confirmado do board real), seja qual for a letra de naipe
    assert ppp_cards.decode_card(xs.to_ppp_code(771))[0] == "3"
    assert ppp_cards.decode_card(xs.to_ppp_code(524))[0] == "Q"
    # cartas inválidas/ausentes viram 0 e são filtradas do board
    assert xs.board_to_ppp([0, 999999]) == []


# -- to_estado_mesa: nível de MESA a partir do material REAL (board/sb/pot/vez) --
@pytest.mark.skipif(not os.path.exists(_MAT), reason="material ws_7164.jsonl ausente")
def test_to_estado_mesa_material_real():
    import ppp_cards
    import protobuf_state as PB
    t, _ = _replay_material()
    entry = t.to_estado_mesa()
    tbl = entry["table"]
    assert tbl["sb"] == 20000
    assert ppp_cards.decode_cards(tbl["board"]) == ["3c", "Qd", "2d", "5d"]
    assert tbl["pot"] == 175000
    assert tbl["tocall"] == 87500
    assert tbl["actseat"] == 3
    # o material é MEIO-DE-MÃO (sem GameStart/GameDetail) -> sem assentos utilizáveis: o cérebro
    # abstém de forma HONESTA (não inventa players). Prova que a ponte não fabrica estado.
    state, reason = PB.build_table_state(entry)
    assert state is None and reason == "POUCOS_JOGADORES"


# -- to_estado_mesa: caminho COMPLETO via GameDetail construído do SCHEMA (.pb) --
def test_to_estado_mesa_full_via_gamedetail_schema():
    import xpoker_proto
    import protobuf_state as PB
    from google.protobuf.json_format import MessageToDict
    GD = xpoker_proto.get_class("pk.TexasGameDetail")
    m = GD()
    m.button_seat_id, m.sb_seat_id, m.bb_seat_id = 1, 2, 3
    m.sb, m.bb = 20000, 40000
    m.board_cards.extend([771, 524, 514])                     # flop 3c Qd 2d
    #        seat  uid  chips     cartas (só o HERÓI vê as próprias, igual PPPoker)
    specs = [(1, 111, 1000000, []),
             (2, 222, 1000000, []),
             (3, 333, 1000000, [(0 << 8) | 14, (0 << 8) | 13])]   # herói seat3: As Ks
    for sid, uid, chips, cards in specs:
        s = m.seat_detail.add()
        s.seat_id, s.playing_chips, s.is_playing = sid, chips, True
        s.player_info.uid = uid
        if cards:
            s.hand_cards.extend(cards)
    t = xs.XPokerTable()
    t.feed("pk.TexasGameDetail", MessageToDict(m, preserving_proto_field_name=True))
    t.feed("pk.ActionInfoBroadcastBRC", {"seat_id": 3, "require_call_amount": "0",
                                         "minimum_raise_amount": "40000", "maximum_raise_amount": "1000000"})
    entry = t.to_estado_mesa()
    # O CÉREBRO CONSOME a entry: constrói o estado, identifica o herói PELA CARTA e atribui posição.
    state, hero = PB.build_table_state(entry)
    assert state is not None, hero
    assert hero == ["As", "Ks"]
    assert state["positions"]["hero"] == "BB"            # dealer=1 -> s2 SB, s3 BB, s1 BTN
    assert set(state["positions"].values()) == {"SB", "BB", "BTN"}
    assert abs(state["seats"]["hero"]["stack_bb"] - 25.0) < 0.01   # 1.000.000 / 40.000
