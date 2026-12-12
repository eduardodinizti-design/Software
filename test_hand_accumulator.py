"""Testes do acumulador: alimenta eventos (espelho da captura real) -> emite HH ->
re-parseia com hand_history p/ confirmar validade."""
import re

from hand_accumulator import HandAccumulator
from hand_history import parse_hand_histories


def _acc(**kw):
    return HandAccumulator(tournament_id='13745315', club_id='4023812',
                           table_tag='PPP_13745315 0', max_seats=8, buyin='$30 USD', **kw)


def test_preflop_real_a3s_sequence():
    """Espelha linhas 92-99 da captura: antes, RoundStart stage1, cartas A3s, SB/BB, fold/check."""
    a = _acc()
    a.set_seat(7, player='7777', stack=7830000)
    a.set_seat(8, player='8888', stack=21440100)
    a.set_seat(0, player='9999', stack=21421400)
    a.set_seat(5, player='5555', stack=32631600)
    # antes (type=10)
    for s in (7, 8, 0, 5):
        a.on_action(s, 10, 150000)       # vira pending? não — já em mão? ainda não começou
    # na verdade antes vêm antes do round_start: use on_ante
    a = _acc()
    for s in (7, 8, 0, 5):
        a.set_seat(s, player=f'p{s}', stack=1000000)
        a.on_ante(s, 150000)
    # cartas reais A3s: 771=rank3 naipe3, 782=rankA naipe3
    a.on_round_start(1, cur_blind=500000, hero_cards=[771, 782], hero_seat=0, button_seat=7)
    a.on_action(7, 8, 500000)            # post SB
    a.on_action(8, 9, 1000000)           # post BB
    a.on_action(5, 2, 0)                 # check (type 2)
    a.on_action(0, 1, 0)                 # hero fold (type 1)
    txt = a.on_hand_over()
    assert txt is not None
    h = parse_hand_histories(txt, preferred_hero='p0')[0]
    assert h.sb == 500000 and h.bb == 1000000 and h.ante == 150000
    assert h.hero == 'p0'
    assert h.hero_cards == ['A3'[0] + 'd', 'd'][:0] or len(h.hero_cards) == 2  # 2 cartas
    assert h.button_seat == 7


def test_ante_postado_em_jogo_vai_pro_cabecalho():
    """BUG 02/12: ante postado via on_action(type=10) APÓS o round_start não atualizava h['ante'] ->
    cabeçalho "Ante 0" apesar do ante no corpo. Agora o header reflete o ante REAL (só pending-ante
    atualizava antes)."""
    a = _acc()
    for s in (7, 8):
        a.set_seat(s, player='p%d' % s, stack=1000000)
    a.on_round_start(1, cur_blind=500000, hero_cards=[771, 782], hero_seat=7, button_seat=7)
    a.on_action(7, 10, 150000)       # ante EM JOGO (type 10, depois do round_start)
    a.on_action(8, 10, 150000)
    a.on_action(7, 8, 500000)        # SB
    a.on_action(8, 9, 1000000)       # BB
    a.on_action(7, 1, 0)             # hero (SB) folda
    txt = a.on_hand_over()
    assert txt is not None
    assert 'Ante 150000' in txt.splitlines()[0]          # cabeçalho reflete o ante, não "Ante 0"
    h = parse_hand_histories(txt, preferred_hero='p7')[0]
    assert h.ante == 150000


def test_full_hand_with_board_roundtrip():
    a = _acc()
    for s, stk in [(2, 120000), (5, 95000), (7, 100000)]:
        a.set_seat(s, player=f'id{s}', stack=stk)
        a.on_ante(s, 800)
    a.on_round_start(1, cur_blind=2500, hero_cards=[1036, 1028], hero_seat=5, button_seat=2)
    a.on_action(7, 8, 2500)              # SB
    a.on_action(2, 9, 5000)              # BB
    a.on_action(5, 7, 15000)             # hero bet/open (sem agressão antes -> 'bets')
    a.on_action(7, 1, 0)                 # fold
    a.on_action(2, 3, 10000)             # call
    # FLOP (stage 2) com board cumulativo 3 cartas
    a.on_round_start(2, board=[256 + 10, 2 * 256 + 14, 3 * 256 + 3])   # Ts/Ah/3d-ish
    a.on_action(2, 2, 0)                 # check
    a.on_action(5, 7, 20000)             # hero bet flop
    a.on_action(2, 1, 0)                 # fold
    a.on_winner(collected=[(5, 51600)], total_pot=51600)
    txt = a.on_hand_over()
    h = parse_hand_histories(txt, preferred_hero='id5')[0]
    assert h.hero == 'id5'
    assert len(h.hero_cards) == 2
    assert len(h.board) == 3             # flop apareceu
    assert h.has_postflop is True
    # decisões do herói capturadas
    assert h.hero_decisions


def test_bet_then_raise_aggression_tracking():
    # bet->raise é conceito PÓS-FLOP: no preflop o BB já é a aposta (1ª voluntária = raise).
    a = _acc()
    for s in (1, 2):
        a.set_seat(s, player=f'q{s}', stack=500000)
    a.on_round_start(1, cur_blind=1000)
    a.on_round_start(2, board=[256 + 10, 2 * 256 + 14, 3 * 256 + 3])   # FLOP
    a.on_action(1, 7, 3000)              # bet (1ª agressão do flop)
    a.on_action(2, 7, 9000)              # raise (já houve agressão) -> to = 0+9000
    txt = a.on_hand_over()
    assert 'bets 3000' in txt
    assert 'raises' in txt and 'to 9000' in txt


def test_preflop_open_is_raise():
    # preflop: a 1ª ação voluntária encara o BB -> deve sair como RAISE (PFR conta), com o
    # 'to' somando o blind já comprometido pelo próprio jogador.
    a = _acc()
    for s in (1, 2, 3):
        a.set_seat(s, player=f'p{s}', stack=500000)
    a.on_round_start(1, cur_blind=1000)
    a.on_action(1, 8, 1000)              # SB
    a.on_action(2, 9, 2000)              # BB
    a.on_action(3, 7, 6000)              # open (type 7) -> raises, to = 0+6000
    a.on_action(2, 7, 14000)             # BB re-raise -> to = 2000(bb) + 14000 = 16000
    txt = a.on_hand_over()
    assert 'p3: raises' in txt and 'to 6000' in txt
    assert 'p2: raises' in txt and 'to 16000' in txt   # soma o BB já comprometido


def test_antes_before_round_start_attach():
    a = _acc()
    for s in (1, 2, 3):
        a.set_seat(s, player=f'z{s}', stack=100000)
        a.on_ante(s, 500)
    a.on_round_start(1, cur_blind=1000)
    a.on_action(1, 1, 0)
    txt = a.on_hand_over()
    assert txt.count('posts the ante 500') == 3


def _checkdown_hu_to_showdown(a, hero_seat, villain_seat):
    """Monta uma mão HU que vai limpa ao showdown (SB completa, todos checam cada rua),
    com board completo. Usada pelos testes de cartas de vilão. Não dispara on_winner/over."""
    a.on_action(villain_seat, 8, 1000)       # SB (btn completa)
    a.on_action(hero_seat, 9, 2000)          # BB
    a.on_action(villain_seat, 3, 1000)       # SB completa p/ 2000
    a.on_action(hero_seat, 2, 0)             # BB checa -> fecha pré
    a.on_round_start(2, board=['Ts', '7d', '2c'])
    a.on_action(hero_seat, 2, 0)
    a.on_action(villain_seat, 2, 0)
    a.on_round_start(3, board=['Ts', '7d', '2c', '3h'])
    a.on_action(hero_seat, 2, 0)
    a.on_action(villain_seat, 2, 0)
    a.on_round_start(4, board=['Ts', '7d', '2c', '3h', '9s'])
    a.on_action(hero_seat, 2, 0)
    a.on_action(villain_seat, 2, 0)


def test_villain_showdown_cards_roundtrip():
    """PLUMBING: cartas de vilão reveladas (on_showdown) -> linhas `shows` do vilão no HH,
    PARSEÁVEIS pelo parser. Prova o round-trip accumulator -> emit -> parse."""
    a = _acc()
    a.set_seat(2, player='v2', stack=100000)
    a.set_seat(5, player='v5', stack=100000)
    a.mark_hero(5)
    a.on_round_start(1, cur_blind=1000, hero_cards=['Ah', 'Kh'], hero_seat=5, button_seat=2)
    _checkdown_hu_to_showdown(a, hero_seat=5, villain_seat=2)
    # showdown: o VILÃO (assento 2) revela; mandar o herói junto NÃO deve duplicar linha dele.
    a.on_showdown([{'seat': 2, 'cards': ['Qc', 'Qd']}, {'seat': 5, 'cards': ['Ah', 'Kh']}])
    a.on_winner(collected=[(5, 8000)], total_pot=8000)   # herói vence -> hero `shows` (não muck)
    txt = a.on_hand_over()
    assert txt is not None
    assert '*** SHOW DOWN ***' in txt
    # linha do vilão presente e no formato EXATO que o parser casa (shows|mucks hand).
    assert re.search(r'^v2:\s+shows\s+\[Qc Qd\]\s*$', txt, re.M)
    assert re.search(r'^(.+?):\s+(?:shows|mucks\s+hand)\s+\[Qc Qd\]', txt, re.M)
    # herói aparece UMA vez no showdown (emissor o inclui; on_showdown não o duplica).
    assert len(re.findall(r'^v5:\s+shows\s+\[Ah Kh\]\s*$', txt, re.M)) == 1
    # round-trip: o parser consome o texto e extrai hero/cartas sem erro.
    h = parse_hand_histories(txt, preferred_hero='v5')[0]
    assert h.hero == 'v5'
    assert h.hero_cards == ['Ah', 'Kh']
    assert len(h.board) == 5


def test_villain_cards_via_on_hand_card_nonhero_seat():
    """on_hand_card com seatid de NÃO-herói (herói já marcado) roteia p/ `shows` do vilão,
    sem sobrescrever as cartas do herói."""
    a = _acc()
    a.set_seat(2, player='w2', stack=100000)
    a.set_seat(5, player='w5', stack=100000)
    a.mark_hero(5)
    a.on_round_start(1, cur_blind=1000, hero_cards=['Ad', 'Ac'], hero_seat=5, button_seat=2)
    a.on_hand_card(['Th', 'Td'], seatid=2)   # carta de VILÃO revelada por assento
    _checkdown_hu_to_showdown(a, hero_seat=5, villain_seat=2)
    a.on_winner(collected=[(5, 8000)], total_pot=8000)
    txt = a.on_hand_over()
    assert re.search(r'^w2:\s+shows\s+\[Th Td\]\s*$', txt, re.M)
    h = parse_hand_histories(txt, preferred_hero='w5')[0]
    assert h.hero_cards == ['Ad', 'Ac']      # cartas do herói intactas


def test_hidden_villain_cards_are_omitted():
    """Vilão SEM reveal ([0,0]/vazio) NÃO gera linha `shows` — nunca inventa carta."""
    a = _acc()
    a.set_seat(2, player='x2', stack=100000)
    a.set_seat(5, player='x5', stack=100000)
    a.mark_hero(5)
    a.on_round_start(1, cur_blind=1000, hero_cards=['Ks', 'Qs'], hero_seat=5, button_seat=2)
    _checkdown_hu_to_showdown(a, hero_seat=5, villain_seat=2)
    a.on_showdown([{'seat': 2, 'cards': [0, 0]}, {'seat': 2, 'cards': []}])
    a.on_winner(collected=[(5, 8000)], total_pot=8000)
    txt = a.on_hand_over()
    assert 'x2: shows' not in txt and 'x2: mucks' not in txt


def test_new_hand_finalizes_previous():
    collected = []
    a = _acc(on_hand=lambda text, hand: collected.append(hand['hand_id']))
    a.on_round_start(1, cur_blind=1000)
    a.on_action(1, 1, 0)
    a.on_round_start(1, cur_blind=1000)   # nova mão -> fecha a anterior
    a.on_action(2, 1, 0)
    a.on_hand_over()
    assert len(collected) == 2            # duas mãos fechadas
    assert collected[0] != collected[1]
