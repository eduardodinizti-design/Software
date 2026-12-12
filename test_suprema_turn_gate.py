"""TURN-GATE da Suprema (bug 29/11, 1º teste 2 contas ao vivo): o `prompt` do herói ficava STALE —
o servidor nem sempre manda o prompt-vazio de limpeza, então legal_actions() seguia CHEIO por dezenas
de `moveturn` de vilão -> o agente re-decidia/re-clicava FORA DA VEZ, caindo no CHAT (canto inf. esq.,
sem botão de ação). FIX: hero_turn_active, pilotado por `countdown.seat` (assento no relógio) + prompt
real. Reproduzido no dump real suprema_c1_2026-11-29.jsonl (39 eventos cheios/seq 22 -> 18/seq 5)."""
from suprema_state import SupremaTable


def _prompt(gp, uid=1):
    return {'event': 'prompt', 'uid': uid, 'data': {'gamer_prompt': gp}}


def _moveturn(seat):
    return {'event': 'moveturn', 'data': {'countdown': {'seat': seat, 'sec': 20}, 'game_seat': {}}}


def test_prompt_real_liga_a_vez():
    t = SupremaTable(bb_chips=800)
    t.hero_seat = 0
    t.feed_json(_prompt({'fold': True, 'call': True, 'raise': None, 'all_in': True}))
    assert t.hero_turn_active is True
    assert t.legal_actions()                      # é a vez do herói -> ações disponíveis


def test_relogio_em_vilao_desliga_a_vez_prompt_stale_nao_vale():
    t = SupremaTable(bb_chips=800)
    t.hero_seat = 0
    t.feed_json(_prompt({'fold': True, 'call': True, 'all_in': True}))
    assert t.legal_actions()                      # vez do herói
    # o relógio vai pra um VILÃO: NÃO é mais a vez, mesmo com o prompt ainda setado (stale)
    t.feed_json(_moveturn(1))
    assert t.hero_turn_active is False
    assert t.legal_actions() == set()             # <<< ANTES: seguia cheio -> clique no chat
    # mais moveturns de vilão -> continua fora da vez (a corrida de 22 stale do dump)
    t.feed_json(_moveturn(3))
    t.feed_json(_moveturn(5))
    assert t.legal_actions() == set()


def test_vez_volta_ao_herterminado_com_novo_prompt():
    t = SupremaTable(bb_chips=800)
    t.hero_seat = 0
    t.feed_json(_prompt({'fold': True, 'call': True, 'all_in': True}))
    t.feed_json(_moveturn(1))
    assert t.legal_actions() == set()
    # relógio volta pro herói + novo prompt (ele enfrenta um 3bet) -> vez de novo
    t.feed_json(_moveturn(0))
    t.feed_json(_prompt({'fold': True, 'call': True, 'raise': 'range,3200,35250', 'all_in': True}))
    assert t.hero_turn_active is True
    assert t.legal_actions()


def test_countdown_menos1_nao_derruba_a_vez():
    """countdown.seat == -1 (sem relógio) é AMBÍGUO -> NÃO desliga a vez (msg 51 do dump era prompt
    real com countdown -1; derrubar nele perderia a vez do herói)."""
    t = SupremaTable(bb_chips=800)
    t.hero_seat = 0
    t.feed_json(_prompt({'fold': True, 'check': True}))
    assert t.legal_actions()
    t.feed_json(_moveturn(-1))
    assert t.legal_actions()                      # -1 não derruba


def test_prompt_preacao_com_relogio_em_vilao_nao_liga_a_vez():
    """BUG 'clique ANTES da vez' (Eduardo 02/12): a Suprema manda um `prompt` com ações de PRÉ-AÇÃO
    (deixar Fold/Pagar marcado) ANTES da vez, enquanto o relógio ainda está num VILÃO. Ligar a vez nesse
    prompt fazia o agente DECIDIR+CLICAR cedo (replay dos dumps: 5 ativações com o relógio no vilão).
    Agora o prompt só liga a vez se o relógio autoritativo NÃO aponta p/ um vilão."""
    t = SupremaTable(bb_chips=800)
    t.hero_seat = 0
    t.feed_json(_moveturn(3))                         # relógio num VILÃO (assento 3)
    assert t.hero_turn_active is False
    # prompt de PRÉ-AÇÃO chega enquanto o vilão ainda está na vez -> NÃO pode ligar a vez do herói
    t.feed_json(_prompt({'fold': True, 'call': True, 'all_in': True}))
    assert t.hero_turn_active is False                # <<< ANTES: ligava -> clique antes da vez
    assert t.legal_actions() == set()
    # quando o relógio ENFIM chega no herói, aí sim é a vez (mesmo prompt ainda setado)
    t.feed_json(_moveturn(0))
    assert t.hero_turn_active is True
    assert t.legal_actions()


def test_fim_de_mao_zera_a_vez():
    t = SupremaTable(bb_chips=800)
    t.hero_seat = 0
    t.feed_json(_prompt({'fold': True, 'call': True}))
    assert t.legal_actions()
    t.feed_json({'event': 'gameover', 'data': {}})
    assert t.hero_turn_active is False
    assert t.legal_actions() == set()
