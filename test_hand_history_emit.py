"""Round-trip do emissor: emit_hand(mão) -> texto -> parse_hand_histories -> confere.
Garante que o que emitimos é Hand2Note válido e re-parseável pelo nosso parser."""
from hand_history_emit import emit_hand
from hand_history import parse_hand_histories


def _hand():
    return dict(
        hand_id='137453150000433', tournament_id='13745315', buyin='$30 USD',
        sb=2500, bb=5000, ante=800, datetime='2026/11/18 0:47:13',
        club_id='4023812', table_tag='PPP_13745315 0', max_seats=8, button_seat=2,
        seats=[
            {'seat': 1, 'player': '12357153', 'chips': 87500},
            {'seat': 2, 'player': '13094516', 'chips': 120000},
            {'seat': 5, 'player': '13797173', 'chips': 95000},   # herói
        ],
        hero='13797173', hero_cards=['Qh', '6h'],
        posts=[
            {'player': '12357153', 'kind': 'ante', 'amount': 800},
            {'player': '13094516', 'kind': 'ante', 'amount': 800},
            {'player': '13797173', 'kind': 'ante', 'amount': 800},
            {'player': '13094516', 'kind': 'sb', 'amount': 2500},
            {'player': '13797173', 'kind': 'bb', 'amount': 5000},
        ],
        streets={
            'preflop': [
                {'player': '12357153', 'action': 'raises', 'amount': 10000, 'to': 15000},
                {'player': '13094516', 'action': 'folds'},
                {'player': '13797173', 'action': 'calls', 'amount': 10000},
            ],
            'flop': [
                {'player': '13797173', 'action': 'checks'},
                {'player': '12357153', 'action': 'bets', 'amount': 12000},
                {'player': '13797173', 'action': 'calls', 'amount': 12000},
            ],
            'turn': [
                {'player': '13797173', 'action': 'checks'},
                {'player': '12357153', 'action': 'checks'},
            ],
            'river': [
                {'player': '13797173', 'action': 'bets', 'amount': 20000},
                {'player': '12357153', 'action': 'folds'},
            ],
        },
        board={'flop': ['Tc', 'Ac', '3h'], 'turn': ['Qd'], 'river': ['2s']},
        uncalled=(20000, '13797173'),
        collected=[{'player': '13797173', 'amount': 61400}],
        total_pot=61400, rake=0, end_datetime='2026/11/18 0:48:27',
    )


def test_emit_produces_text():
    txt = emit_hand(_hand())
    assert 'PPPoker Hand #137453150000433' in txt
    assert 'Dealt to 13797173 [Qh 6h]' in txt
    assert '*** FLOP *** [Tc Ac 3h]' in txt
    assert '*** TURN *** [Tc Ac 3h] [Qd]' in txt
    assert '*** RIVER *** [Tc Ac 3h Qd] [2s]' in txt
    assert '*** SUMMARY ***' in txt


def test_roundtrip_header_and_blinds():
    hands = parse_hand_histories(emit_hand(_hand()))
    assert len(hands) == 1
    h = hands[0]
    assert h.id == '#137453150000433'
    assert h.sb == 2500 and h.bb == 5000 and h.ante == 800
    assert h.button_seat == 2


def test_roundtrip_hero_and_cards():
    h = parse_hand_histories(emit_hand(_hand()), preferred_hero='13797173')[0]
    assert h.hero == '13797173'
    assert h.hero_cards == ['Qh', '6h']


def test_roundtrip_players_and_stacks():
    h = parse_hand_histories(emit_hand(_hand()))[0]
    assert set(h.players) == {'12357153', '13094516', '13797173'}
    assert h.players['12357153']['seat'] == 1
    assert h.players['12357153']['stack'] == 87500
    assert h.players['13797173']['seat'] == 5


def test_roundtrip_board():
    h = parse_hand_histories(emit_hand(_hand()))[0]
    assert h.board == ['Tc', 'Ac', '3h', 'Qd', '2s']
    assert h.has_postflop is True


def test_roundtrip_hero_decisions():
    h = parse_hand_histories(emit_hand(_hand()), preferred_hero='13797173')[0]
    acts = [(d.get('action'), d.get('street')) for d in h.hero_decisions] \
        if h.hero_decisions and isinstance(h.hero_decisions[0], dict) else None
    # hero_decisions pode ser lista de dicts ou objetos; valide que capturou ações do herói
    assert h.hero_decisions, "nenhuma decisão do herói parseada"


def test_board_only_to_reached_street():
    hand = _hand()
    hand['board'] = {'flop': ['Tc', 'Ac', '3h']}   # mão parou no flop
    hand['streets'] = {'preflop': hand['streets']['preflop'],
                       'flop': [{'player': '13797173', 'action': 'folds'}]}
    txt = emit_hand(hand)
    assert '*** FLOP ***' in txt
    assert '*** TURN ***' not in txt
    assert '*** RIVER ***' not in txt


# --------- Showdown / WTSD (seções novas do emissor) ---------
import re


def _showdown_hand(hero_wins=True):
    """Mão heads-up que VAI AO SHOWDOWN (ninguém folda no fim): hero paga o river."""
    return dict(
        hand_id='137453150000777', tournament_id='13745315', buyin='$30 USD',
        sb=100, bb=200, ante=0, datetime='2026/11/18 1:03:29',
        club_id='4023812', table_tag='PPP_13745315 0', max_seats=8, button_seat=2,
        seats=[
            {'seat': 2, 'player': '13797173', 'chips': 18500},   # herói
            {'seat': 4, 'player': '12357153', 'chips': 15400},
        ],
        hero='13797173', hero_cards=['Ks', '7s'],
        posts=[{'player': '13797173', 'kind': 'bb', 'amount': 200}],
        streets={
            'preflop': [
                {'player': '12357153', 'action': 'calls', 'amount': 200},
                {'player': '13797173', 'action': 'checks'},
            ],
            'flop': [
                {'player': '13797173', 'action': 'bets', 'amount': 300},
                {'player': '12357153', 'action': 'calls', 'amount': 300},
            ],
            'turn': [
                {'player': '13797173', 'action': 'checks'},
                {'player': '12357153', 'action': 'checks'},
            ],
            'river': [
                {'player': '12357153', 'action': 'bets', 'amount': 680},
                {'player': '13797173', 'action': 'calls', 'amount': 680},
            ],
        },
        board={'flop': ['Kd', 'Qs', '3h'], 'turn': ['2c'], 'river': ['Jh']},
        uncalled=None,
        collected=[{'player': '13797173' if hero_wins else '12357153', 'amount': 2360}],
        total_pot=2360, rake=0, end_datetime='2026/11/18 1:04:00',
    )


def _went_to_showdown_text(txt, hero):
    """Extrai WTSD do hero a partir do TEXTO emitido, usando os MESMOS tokens que o
    parser reconhece (marcador de showdown + linha shows/mucks do hero)."""
    if '*** SHOW DOWN ***' not in txt:
        return False
    return bool(re.search(r'^%s:\s+(?:shows|mucks\s+hand)\s+\[' % re.escape(hero),
                          txt, re.M))


def _collected_from_text(txt):
    return {m.group(1): float(m.group(2))
            for m in re.finditer(r'^(.+?) collected ([\d.]+) from pot', txt, re.M)}


def test_showdown_section_emitted_with_hero_cards():
    txt = emit_hand(_showdown_hand(hero_wins=True))
    assert '*** SHOW DOWN ***' in txt
    assert '13797173: shows [Ks 7s]' in txt          # hero venceu -> shows
    assert '13797173 collected 2360 from pot' in txt


def test_showdown_roundtrip_preserves_players_and_board():
    txt = emit_hand(_showdown_hand())
    h = parse_hand_histories(txt, preferred_hero='13797173')[0]
    assert set(h.players) == {'13797173', '12357153'}
    assert h.players['13797173']['stack'] == 18500   # SHOW DOWN não corrompe stacks
    assert h.players['12357153']['stack'] == 15400
    assert h.board == ['Kd', 'Qs', '3h', '2c', 'Jh']
    assert h.hero_cards == ['Ks', '7s']


def test_wtsd_extractable_showdown_vs_foldout():
    sd = emit_hand(_showdown_hand())
    fo = emit_hand(_hand())                           # termina em fold -> sem showdown
    assert _went_to_showdown_text(sd, '13797173') is True
    assert _went_to_showdown_text(fo, '13797173') is False
    assert '*** SHOW DOWN ***' not in fo
    # resultado realizado (collected) permanece extraível em ambos
    assert _collected_from_text(sd)['13797173'] == 2360
    assert _collected_from_text(fo)['13797173'] == 61400


def test_hero_cards_recovered_from_showdown_without_dealt_to():
    # Export que só revela cartas no showdown (sem 'Dealt to') ainda recupera WTSD/cartas.
    txt = emit_hand(_showdown_hand())
    txt = '\n'.join(ln for ln in txt.splitlines() if not ln.startswith('Dealt to'))
    assert 'Dealt to' not in txt
    h = parse_hand_histories(txt, preferred_hero='13797173')[0]
    assert h.hero_cards == ['Ks', '7s']               # veio da linha '... shows [Ks 7s]'


def test_hero_mucks_when_losing_showdown():
    txt = emit_hand(_showdown_hand(hero_wins=False))
    assert '13797173: mucks hand [Ks 7s]' in txt      # hero perdeu -> mucks (com cartas)
    assert '12357153 collected 2360 from pot' in txt


def test_villain_shown_cards_emitted_unknown_omitted():
    hand = _showdown_hand()
    hand['shown'] = [{'player': '12357153', 'cards': ['Tc', '9c'], 'desc': 'a straight'}]
    txt = emit_hand(hand)
    assert '12357153: shows [Tc 9c] (a straight)' in txt
    # round-trip não corrompe
    h = parse_hand_histories(txt, preferred_hero='13797173')[0]
    assert h.players['12357153']['stack'] == 15400


def test_explicit_showdown_flag_overrides_inference():
    hand = _hand()                                    # foldout
    hand['showdown'] = True                           # força showdown
    txt = emit_hand(hand)
    assert '*** SHOW DOWN ***' in txt                 # hero tem cartas -> linha sai
    assert '13797173: shows [Qh 6h]' in txt
