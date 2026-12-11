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


@pytest.mark.skipif(not os.path.exists(_MAT), reason="material ws_7164.jsonl ausente")
def test_replay_material_real():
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
    assert n > 0
    s = t.snapshot()
    # o material real cobre flop/turn com board + pote + vez
    assert len(s["board"]) >= 3
    assert s["pot"] is not None
    assert s["turn"] is not None
