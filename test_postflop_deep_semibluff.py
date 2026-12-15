"""FASE 1 (Eduardo 04/12, mãos Qd6d e AsQs BTN vs SB): draw FORTE barrila o TURN mesmo em carta que
PAREOU/scare (não desiste), e DEEP (SPR alto) polariza o size do semi-blefe (2/3+ p/ montar o shove
de river). Reproduz o turn que o Henrique 'morria' dando check. Draw é EQUIDADE -> barril +EV, não spew.
Ver [[nvt-suprema-duo-raise-visao-0412]] / [[nvt-posflop-rangebet-vantagem-de-range-0312]]."""
import sys
sys.path.insert(0, r"C:\Meus Projetos\Aplicativos\_repo_software")
from postflop_advisor import advise_postflop

# A MÃO do Eduardo: hero Qd6d; flop Kc8d3h (c-bet), TURN 3d = PAREOU a baixa (3) E trouxe o 2o diamante
# -> flush draw (4 diamantes: Qd 6d + 8d 3d). O give-up de turn pegava isso e dava CHECK ('morria').
QD6D = ['Qd', '6d']
BOARD_TURN = ['Kc', '8d', '3h', '3d']          # turn pareou o 3 (baixa) + flush draw do hero
AR_SEM_DRAW = ['Qc', 'Jc']                      # Q-alta SEM draw (clubs; board sem clubs) = give-up normal


def _st(stack_bb, pot_bb):
    return dict(positions={'hero': 'BTN', 'v': 'BB'},
                seats={'hero': {'stack_bb': stack_bb, 'occupied': True},
                       'v': {'stack_bb': stack_bb, 'occupied': True}},
                bets=[], to_call={'to_call_bb': 0.0}, pot={'pot_bb': pot_bb}, phase='mid')


def _rec(cards, stack_bb=100.0, pot_bb=8.0):
    return advise_postflop(_st(stack_bb, pot_bb), cards, BOARD_TURN, street='TURN',
                           aggressor='hero', pot_type='single_raised', soft_field=True)


def test_draw_forte_barrila_turn_que_pareou():
    # O FIX: flush draw em turn que pareou a baixa NÃO morre mais -> BARRILA (semi-blefe), campo mole.
    r = _rec(QD6D)
    assert r.get('recommended') == 'bet', r
    assert 'TURN_BARREL_CHECK_GIVE_UP' not in (r.get('caveats') or []), r


def test_deep_polariza_size_do_semibluff():
    # DEEP (SPR = 100/8 = 12.5 >= 3): o semi-blefe vs BB sobe de 1/3 p/ 2/3 (monta o shove de river).
    r = _rec(QD6D, stack_bb=100.0, pot_bb=8.0)
    cv = r.get('caveats') or []
    assert r.get('recommended') == 'bet', r
    assert 'SEMI_BLUFF_DEEP_POLAR_BIG' in cv, cv
    assert 'CBET_VS_BB_SIZE_1_3' not in cv, cv
    frac = (r.get('sizing') or {}).get('fraction')
    assert frac is not None and frac >= 0.6, r.get('sizing')   # ~2/3


def test_raso_mantem_1_3_range():
    # RASO (SPR = 12/8 = 1.5 < 3): mantém o c-bet 1/3 range mesclado vs BB (regressão, sem mudar o raso).
    r = _rec(QD6D, stack_bb=12.0, pot_bb=8.0)
    cv = r.get('caveats') or []
    assert r.get('recommended') == 'bet', r
    assert 'CBET_VS_BB_SIZE_1_3' in cv, cv
    assert 'SEMI_BLUFF_DEEP_POLAR_BIG' not in cv, cv


def test_sem_draw_ainda_desiste_give_up():
    # REGRESSÃO anti-spew: Q-alta SEM draw em turn que pareou a baixa segue DESISTINDO (give-up), campo
    # mole. O fix libera SÓ o lado de equidade (draw), não o ar puro (esse é o read de Fase 2).
    r = _rec(AR_SEM_DRAW)
    assert r.get('recommended') == 'check', r
    assert 'TURN_BARREL_CHECK_GIVE_UP' in (r.get('caveats') or []), r


if __name__ == '__main__':
    for n in list(globals()):
        if n.startswith('test_'):
            globals()[n](); print('OK', n)
    print('TODOS PASSARAM')
