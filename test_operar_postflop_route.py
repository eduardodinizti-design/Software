"""Regressão do roteamento de APOSTA pós-flop (operar_mesa._postflop_bet_route).

Bug corrigido 27/11: um BET/RAISE pós-flop sem a tag adv['phase']=='postflop' caía no
sequenciador ×BB (target_multiplier=None -> "abstém") e a aposta SUMIA (act=None / sem_no
no shadow). Agora o pós-flop é detectado pelo BOARD (>=3 cartas) e a aposta vai ao painel
de fração. O comportamento com a tag phase='postflop' é PRESERVADO; shove e pré-flop NÃO
entram nessa rota."""
import operar_mesa as om

route = om._postflop_bet_route


def test_phase_tag_preservado():
    # comportamento original: com a tag, sempre roteia (board irrelevante)
    assert route({'phase': 'postflop', 'recommended': 'bet'}, {'cards': []}) is True
    assert route({'phase': 'postflop', 'recommended': 'raise'}, None) is True


def test_bet_sem_tag_detecta_pelo_board():
    # a correção: bet/raise pós-flop sem tag, detectado pelas cartas do board
    assert route({'recommended': 'bet'}, {'cards': ['Ah', 'Kd', '2c']}) is True
    assert route({'recommended': 'raise'}, {'cards': ['Ah', 'Kd', '2c', '7s']}) is True
    assert route({'recommended': 'bet'}, ['Ah', 'Kd', '2c']) is True   # board como lista tbm


def test_preflop_nunca_entra():
    assert route({'recommended': 'bet'}, {'cards': []}) is False
    assert route({'recommended': 'raise'}, {'cards': ['Ah', 'Kd']}) is False   # 2 cartas != pós-flop


def test_shove_nao_entra_na_fracao():
    # shove pós-flop segue o caminho do slider all-in (não o painel de fração)
    assert route({'recommended': 'all_in'}, {'cards': ['Ah', 'Kd', '2c']}) is False
    assert route({'recommended': 'shove'}, {'cards': ['Ah', 'Kd', '2c', '7s', '9d']}) is False


def test_acao_nao_sizing_nao_entra():
    assert route({'recommended': 'check'}, {'cards': ['Ah', 'Kd', '2c']}) is False
    assert route({'recommended': 'call'}, {'cards': ['Ah', 'Kd', '2c']}) is False
    assert route({'recommended': 'fold'}, {'cards': ['Ah', 'Kd', '2c']}) is False


def test_entrada_degenerada():
    assert route(None, None) is False
    assert route({}, {'cards': ['Ah', 'Kd', '2c']}) is False   # sem recommended
    assert route({'recommended': 'bet'}, None) is False
    assert route({'recommended': 'bet'}, 'lixo') is False
