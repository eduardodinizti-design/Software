"""F43 — guarda do leak IRMAO do 4bet: all-in DEEP via cap em vs_open/vs_3bet.

Achado (F41): um no DEEP cuja acao e o 'all_in' GENERICO caia no cap de sizing.recommend_size
(cap=hero_stack) e JAMAVA o stack inteiro (~100bb) na linha viva — conversao SILENCIOSA que
escapa da guarda do four_bet da F41. Esta guarda (parte b): no DEEP (efetivo >= DEEP_ALLIN_MAX_BB)
o 'all_in' generico vira BLOQUEADO (size_bb=None, blocked=True) -> o planejador suprema_act cai em
FALLBACK SEM CLIQUE (ABSTAIN). CURTO (< 50bb) preservado (jam intacto). Os shoves EXPLICITOS
(open_shove/vs_open_shove/three_bet_shove/four_bet_shove) NAO sao conversao silenciosa -> seguem
jamando mesmo deep. Testes nos DOIS sentidos + regressao.
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sizing
from suprema_state import SupremaTable
import suprema_act as A

DEEP = sizing.DEEP_ALLIN_MAX_BB  # 50.0


# ---------------------------------------------------------------------------
# PARTE (b) — sizing.recommend_size: o defeito e a guarda, nos dois sentidos
# ---------------------------------------------------------------------------

def test_allin_deep_eh_bloqueado():
    """DEEP (100bb): 'all_in' generico NAO jama o stack -> blocked, sem sizing solved."""
    sz = sizing.recommend_size('all_in', hero_stack_bb=100.0)
    assert sz['blocked'] is True
    assert sz['deep'] is True
    assert sz['size_bb'] is None            # NUNCA mais cap=100 (o jam silencioso de ~100bb)
    assert sz['action'] == 'all_in'


def test_allin_na_fronteira_50_eh_bloqueado():
    """Fronteira = 50bb: efetivo >= 50 e DEEP (bloqueado)."""
    sz = sizing.recommend_size('all_in', hero_stack_bb=DEEP)
    assert sz.get('blocked') is True
    assert sz['size_bb'] is None


def test_allin_curto_jama_intacto():
    """CURTO (20bb): zona de commit/push-fold -> jam preservado (cap=stack), SEM blocked."""
    sz = sizing.recommend_size('all_in', hero_stack_bb=20.0)
    assert not sz.get('blocked')
    assert sz['size_bb'] == 20.0            # cap = stack inteiro do curto = jam
    assert sz['basis'] == 'all-in'


def test_allin_logo_abaixo_da_fronteira_jama():
    """49bb (< 50) ainda e CURTO -> jama."""
    sz = sizing.recommend_size('all_in', hero_stack_bb=49.0)
    assert not sz.get('blocked')
    assert sz['size_bb'] == 49.0


def test_shoves_explicitos_deep_nao_sao_bloqueados():
    """open_shove/vs_open_shove/three_bet_shove/four_bet_shove = push-fold deliberado:
    NAO sao conversao silenciosa -> jamam mesmo deep (fora do escopo da guarda)."""
    for act in ('open_shove', 'vs_open_shove', 'three_bet_shove', 'four_bet_shove'):
        sz = sizing.recommend_size(act, hero_stack_bb=100.0)
        assert not sz.get('blocked'), act
        assert sz['size_bb'] == 100.0, act


def test_allin_stack_desconhecido_nao_bloqueia():
    """Sem leitura de stack (None): nao da pra afirmar DEEP -> nao bloqueia (comportamento antigo)."""
    sz = sizing.recommend_size('all_in', hero_stack_bb=None)
    assert not sz.get('blocked')


def test_four_bet_deep_bloqueado_pela_f41():
    """Reconciliado (kick 18/12, adjudicacao Camille): com a F41 na arvore, o four_bet
    DEEP (>=50bb) e BLOQUEADO pela guarda 4bet deep -> sem all-in automatico (fallback
    sem clique). Era canario pre-F41 (cap=stack); agora afirma o comportamento novo."""
    sz = sizing.recommend_size('four_bet', hero_stack_bb=100.0)
    assert sz['action'] == 'four_bet'
    assert sz['size_bb'] is None
    assert sz.get('blocked') is True
    assert sz.get('deep') is True


def test_size_from_reading_deep_allin_bloqueia_ponta_a_ponta():
    """Integracao: um no vs_3bet DEEP (100bb) recomendando 'all_in' -> blocked pela leitura real."""
    ts = {
        'seats': {'hero': {'stack_bb': 100.0}},
        'positions': {'hero': 'CO', 's1': 'BTN'},
        'bets': [{'seat': 's1', 'bet_bb': 9.0}],
        'to_call': {'to_call_bb': 9.0},
    }
    sz = sizing.size_from_reading('all_in', ts, 'CO', opener_position='BTN')
    assert sz['blocked'] is True
    assert sz['size_bb'] is None


def test_size_from_reading_curto_allin_jama_ponta_a_ponta():
    """Integracao (sentido oposto): no CURTO (18bb) o 'all_in' jama normal."""
    ts = {
        'seats': {'hero': {'stack_bb': 18.0}},
        'positions': {'hero': 'CO', 's1': 'BTN'},
        'bets': [{'seat': 's1', 'bet_bb': 2.0}],
        'to_call': {'to_call_bb': 2.0},
    }
    sz = sizing.size_from_reading('all_in', ts, 'CO', opener_position='BTN')
    assert not sz.get('blocked')
    assert sz['size_bb'] == 18.0


# ---------------------------------------------------------------------------
# PARTE (b) — suprema_act.plan_action: blocked -> ABSTAIN (sem clique)
# ---------------------------------------------------------------------------

def _table(gamer_prompt, bb_chips=500, hero_chips=None):
    t = SupremaTable(bb_chips=bb_chips)
    t.feed_json({"event": "prompt", "data": {"gamer_prompt": gamer_prompt}})
    if hero_chips is not None:
        t.hero_seat = 2
        t.players[2] = {'chips': hero_chips}
    return t


# cenario da linha viva: botao All-in LEGAL e disponivel (o caminho que jamava ~100bb)
FACING_ALLIN = {"fold": True, "call": 5000, "raise": "range,10000,100000,2X,10000", "all_in": True}


def test_plan_action_allin_deep_blocked_vira_abstain():
    """DEEP bloqueado: mesmo com botao All-in LEGAL, NAO clica -> ABSTAIN (fallback sem clique)."""
    adv = dict(status='ADVICE', recommended='all_in',
               sizing=dict(blocked=True, deep=True, size_bb=None,
                           basis='all_in DEEP bloqueado (efetivo >= 50bb, sem sizing solved)'))
    p = A.plan_action(adv, _table(FACING_ALLIN))
    assert p['action'] == A.ABSTAIN
    assert p['reason'].startswith('ALLIN_DEEP_BLOQUEADO')


def test_plan_action_allin_curto_nao_blocked_jama():
    """CURTO (nao blocked): com botao All-in legal, segue jamando (sentido oposto)."""
    adv = dict(status='ADVICE', recommended='all_in',
               sizing=dict(size_bb=18.0, basis='all-in'))
    p = A.plan_action(adv, _table(FACING_ALLIN))
    assert p['action'] == A.ALL_IN
    assert p['reason'] == 'all_in'


def test_plan_action_allin_sem_sizing_continua_allin():
    """Regressao: all_in sem dict de sizing (ou sem blocked) nao e afetado -> all-in normal."""
    adv = dict(status='ADVICE', recommended='all_in')
    p = A.plan_action(adv, _table(FACING_ALLIN))
    assert p['action'] == A.ALL_IN


if __name__ == '__main__':
    fails = 0
    for n in list(globals()):
        if n.startswith('test_'):
            try:
                globals()[n]()
                print('PASS', n)
            except AssertionError as e:
                fails += 1
                print('FAIL', n, e)
    print('fails:', fails)
    sys.exit(1 if fails else 0)
