"""Testes do sidecar de SOMBRA ICM/PKO pós-flop (F65/F25). Puro, read-only, fail-closed."""
import postflop_icm_pko_shadow as sc


# ---- derive_stage -------------------------------------------------------------------------

def test_derive_stage_bubble():
    d = sc.derive_stage({'players_left': 28, 'players_total': 165, 'places_paid': 25})
    assert d['stage'] == 'bubble'
    assert 0.0 <= d['field_fraction'] <= 1.0
    assert d['has_icm_context']


def test_derive_stage_final_table():
    d = sc.derive_stage({'players_left': 8, 'players_total': 500, 'places_paid': 60})
    assert d['stage'] == 'ft'


def test_derive_stage_mid_no_paid():
    d = sc.derive_stage({'players_left': 400, 'players_total': 500})
    assert d['stage'] == 'mid'
    assert d['field_fraction'] == 0.8


def test_derive_stage_empty():
    d = sc.derive_stage({})
    assert d['stage'] == 'mid'
    assert d['field_fraction'] is None
    assert d['has_icm_context'] is False


# ---- fail-closed: chip_ev e sem contexto -------------------------------------------------

def test_inert_chip_ev():
    o = sc.overlay(mode='chip_ev', stage='mid', field_fraction=0.5, made='top_pair',
                   hero_stack=30, villain_stack=20, pot_bb=10, to_call_bb=6)
    assert o['ruler_tag'] == 'INERT_CHIP_EV'
    assert o['shift'] == 'HOLD'
    assert o['rp'] == 0.0
    assert o['execution_allowed'] is False


def test_inert_no_icm_ctx():
    o = sc.overlay(mode='icm', stage='mid', field_fraction=None, made='second_pair',
                   hero_stack=30, villain_stack=20, pot_bb=10, to_call_bb=6)
    assert o['ruler_tag'] == 'INERT_NO_ICM_CTX'


# ---- régua: forte commita, marginal aperta, ar folda -------------------------------------

def test_strong_commits_under_icm():
    o = sc.overlay(mode='icm', stage='bubble', field_fraction=0.15, made='set',
                   hero_stack=20, villain_stack=20, pot_bb=10, to_call_bb=8)
    assert o['ruler_tag'] == 'COMMIT_STRONG'
    assert o['shift'] == 'HOLD'


def test_air_already_folds():
    o = sc.overlay(mode='icm', stage='bubble', field_fraction=0.15, made='air',
                   hero_stack=20, villain_stack=20, pot_bb=10, to_call_bb=8)
    assert o['ruler_tag'] == 'FOLD_ALREADY_AIR'


def test_marginal_tightens_on_bubble():
    o = sc.overlay(mode='icm', stage='bubble', field_fraction=0.12, made='top_pair',
                   hero_stack=20, villain_stack=20, pot_bb=10, to_call_bb=8,
                   baseline_action='call')
    assert o['applies'] is True
    assert o['rp'] > 0.0
    assert o['delta_req'] > 0.0
    assert o['shift'] == 'TIGHTEN_CALLOFF_TO_FOLD'
    assert o['ruler_tag'] == 'SOLVER_MARGINAL'


# ---- PKO fail-closed: sem calibração NUNCA afrouxa ---------------------------------------

def test_pko_uncalibrated_never_loosens():
    o = sc.overlay(mode='pko_icm', stage='ft', field_fraction=0.1, made='second_pair',
                   hero_stack=40, villain_stack=15, pot_bb=10, to_call_bb=8,
                   baseline_action='call', bounty_bb=12.0, scale_calibrated=False)
    assert 'SEM_CALIBRACAO_PKO' in o['notes']
    assert o['bounty_pot_fraction'] == 0.0
    assert o['delta_req'] >= 0.0            # jamais negativo (afrouxaria) sem calibração
    assert o['shift'] != 'LOOSEN_CALLOFF_PKO'


def test_pko_calibrated_can_loosen_vs_foldhappy():
    o = sc.overlay(mode='pko_icm', stage='ft', field_fraction=0.1, made='second_pair',
                   hero_stack=40, villain_stack=12, pot_bb=6, to_call_bb=10,
                   baseline_action='call', villain_profile='nit',
                   bounty_bb=20.0, scale_calibrated=True)
    assert o['bounty_pot_fraction'] > 0.0
    # desconto grande o suficiente deixa delta negativo -> afrouxa (vilão não-station)
    if o['delta_req'] < 0:
        assert o['shift'] == 'LOOSEN_CALLOFF_PKO'


def test_pko_calibrated_brakes_vs_station():
    o = sc.overlay(mode='pko_icm', stage='ft', field_fraction=0.1, made='second_pair',
                   hero_stack=40, villain_stack=12, pot_bb=6, to_call_bb=10,
                   baseline_action='call', villain_profile='station',
                   bounty_bb=20.0, scale_calibrated=True)
    # freio vs station: mesmo com desconto PKO, não afrouxa
    assert o['shift'] != 'LOOSEN_CALLOFF_PKO'


def test_no_extra_aggression_without_read():
    # overlay nunca propõe raise/blefe (agressão extra) sem portão de vilão
    o = sc.overlay(mode='icm', stage='bubble', field_fraction=0.12, made='top_pair',
                   hero_stack=20, villain_stack=20, pot_bb=10, to_call_bb=8,
                   baseline_action='call')
    assert o['shift'] in ('HOLD', 'TIGHTEN_CALLOFF_TO_FOLD')  # nunca RAISE/ATTACK


# ---- overlay_from_state ------------------------------------------------------------------

def test_overlay_from_state_smoke():
    state = {
        'seats': {'hero': {'stack_bb': 20.0}, 'seat1': {'stack_bb': 18.0}},
        'mtt': {'players_left': 28, 'players_total': 165, 'places_paid': 25},
        'pot': {'pot_bb': 10.0}, 'to_call': {'to_call_bb': 8.0},
    }
    advice = {'recommended': 'call', 'made': 'top_pair'}
    o = sc.overlay_from_state(state, advice)
    assert o['execution_allowed'] is False
    assert o['req_equity_chip'] is not None
