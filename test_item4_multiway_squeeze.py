"""ITEM 4 (Camille 11/12): o classificador de 3bet_shove EXCLUI multiway do shove de valor.

Leak: num squeeze, o nó 3bet_shove (validado HU vs o opener) era aplicado como JAM VALIDADO para
QUALQUER nº de callers. Com 2+ callers (pote MULTIWAY de verdade) a range HU é larga demais e spewa
especulativas (p.ex. 57s). Conserto ADITIVO (não reverte o ratificado):
  - 1 caller (squeeze quase-HU): JAM validado — regra ratificada do Eduardo 15/11 INTACTA.
  - 2+ callers (multiway): validated=False + multiway_approx -> authority NONE -> NÃO auto-executa
    (piso seguro), sem inventar range multiway.

Mão-teste = A5s (dentro da range do nó, NÃO premium -> não cai no carve-out SAFETY_PREMIUM, então o
gate de commit é um discriminador honesto). Arquivo LIMPO (sem insert pro clone stale)."""
import commit_authority as CA
import decision_contract as DC
from preflop_advisor import PreflopAdvisor, infer_live_spot
from test_preflop_advisor import pack_with_3bet_shove

A5s = ['Ad', '5d']          # em range, NÃO premium ('A5' ∉ {'AK','AQ'})
AQo = ['Ad', 'Qh']          # em range, VALUE (ratificado)
TRASH = ['7c', '2d']        # fora da range

_SEAT = lambda bb: dict(stack_bb=bb, occupied=True)


def _advisor():
    return PreflopAdvisor(pack_with_3bet_shove(['AQo', 'A5s'], hero='SB', vs=('LJ',), stack=12))


def _state_1caller():
    return dict(positions={'hero': 'SB', 's_lj': 'LJ', 's_btn': 'BTN'},
                seats={'hero': _SEAT(12), 's_lj': _SEAT(30), 's_btn': _SEAT(25)},
                bets=[dict(seat='s_lj', bet_bb=2.0), dict(seat='s_btn', bet_bb=2.0)])


def _state_2callers():
    return dict(positions={'hero': 'SB', 's_lj': 'LJ', 's_btn': 'BTN', 's_co': 'CO'},
                seats={'hero': _SEAT(12), 's_lj': _SEAT(30), 's_btn': _SEAT(25), 's_co': _SEAT(25)},
                bets=[dict(seat='s_lj', bet_bb=2.0), dict(seat='s_btn', bet_bb=2.0),
                      dict(seat='s_co', bet_bb=2.0)])


# ---------- a inferência enxerga 1 vs 2 callers ----------
def test_infer_conta_callers():
    assert infer_live_spot(_state_1caller()).get('callers') == 1
    sp2 = infer_live_spot(_state_2callers())
    assert sp2['spot'] == 'vs_open' and sp2['opener'] == 'LJ' and sp2.get('callers') == 2


# ---------- 1 caller: RATIFICADO intacto ----------
def test_1caller_squeeze_jam_validado_INTACTO():
    r = _advisor().advise_from_reading(_state_1caller(), A5s, mode='chip_ev')
    assert r['recommended'] == 'all_in'
    assert r['validated'] is True
    assert not r.get('multiway_approx')
    assert 'SQUEEZE_VIA_3BET_SHOVE_1C' in r.get('caveats', [])
    # autoridade de commit preservada (A5s não é premium -> é o nó validado que libera)
    assert DC.evaluate(r, action='ALL_IN', hero_cards=A5s)['authority'] == 'VALIDATED'
    assert CA.commit_authorized(r, to_call_bb=12.0, hero_cards=A5s) is True


def test_1caller_AQo_segue_jam_validado():
    r = _advisor().advise_from_reading(_state_1caller(), AQo, mode='chip_ev')
    assert r['recommended'] == 'all_in' and r['validated'] is True


# ---------- 2+ callers: MULTIWAY excluído do shove de valor ----------
def test_2callers_multiway_NAO_auto_executa():
    r = _advisor().advise_from_reading(_state_2callers(), A5s, mode='chip_ev')
    # o cérebro ainda QUER jamar, mas perde a autoridade validada (sem nó multiway)
    assert r['recommended'] == 'all_in'
    assert r['validated'] is False
    assert r.get('multiway_approx') is True
    assert 'MULTIWAY_SQUEEZE_2PLUS_CALLERS_HU_RANGE_APPROX' in r.get('caveats', [])
    # authority NONE -> NÃO comita (o leak do 57s fecha aqui)
    assert DC.evaluate(r, action='ALL_IN', hero_cards=A5s)['authority'] == 'NONE'
    assert CA.commit_authorized(r, to_call_bb=12.0, hero_cards=A5s) is False


def test_2callers_trash_folda():
    r = _advisor().advise_from_reading(_state_2callers(), TRASH, mode='chip_ev')
    assert r['recommended'] == 'fold'
