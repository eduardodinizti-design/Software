# -*- coding: utf-8 -*-
"""Testes do sidecar F23 — cbet_shadow_live (sombra comparativa de c-bet IP/OOP).

Foco: (1) INVARIANCIA (observe_live nunca muta o advice), (2) dominio correto (IP x OOP x
fora-de-dominio), (3) classificacao de divergencia, (4) kill-switch, (5) dedup do log,
(6) reproducao da medicao sobre o corpus. Nenhum teste arma nada nem toca decisao/clique.
"""
import copy
import json
import os
import tempfile

import cbet_shadow_live as cs


# --------------------------------------------------------------------------- fixtures
def _ip_advice_state(rec='bet', heur=None, made='air'):
    adv = dict(phase='postflop', recommended=rec, made=made, to_call_bb=0.0,
               hero_cards=['Ad', 'Kd'], sizing={'size_bb': 1.0},
               caveats=['CBET_VS_BB_FREQ_70'], plan={'action': rec})
    if heur is not None:
        adv['heuristic_recommended'] = heur
    st = {'board': ['8h', '2s', '2d'], 'to_call': {'to_call_bb': 0.0},
          'pot': {'pot_bb': 5.5}, 'positions': {'hero': 'BTN', 'v1': 'BB'},
          'seats': {'hero': {'stack_bb': 25.0}, 'v1': {'stack_bb': 25.0}}}
    return adv, st


def _oop_advice_state(rec='check', caveats=('CBET_OOP_CHECK_MARGINAL',), made='air'):
    adv = dict(phase='postflop', recommended=rec, made=made, to_call_bb=0.0,
               hero_cards=['9c', '8c'], sizing={'size_bb': 0.0},
               caveats=list(caveats), plan={'action': rec})
    st = {'board': ['Ks', '7d', '2c'], 'to_call': {'to_call_bb': 0.0},
          'pot': {'pot_bb': 5.5}, 'positions': {'hero': 'CO', 'v1': 'BTN'},
          'seats': {'hero': {'stack_bb': 40.0}, 'v1': {'stack_bb': 40.0}}}
    return adv, st


# --------------------------------------------------------------------------- invariancia
def test_observe_live_does_not_mutate_advice_ip():
    adv, st = _ip_advice_state(rec='bet', heur='check')
    before = json.dumps(adv, sort_keys=True, default=str)
    snap = copy.deepcopy(adv)
    cs.observe_live(adv, st, table='T', hand_id='H', log=cs.CbetShadowLog(path=os.devnull, dedup=False))
    assert json.dumps(adv, sort_keys=True, default=str) == before
    assert adv == snap
    # nenhum campo de sombra injetado no advice
    assert 'cbet_shadow' not in adv and 'solver_shadow' not in adv


def test_observe_live_does_not_mutate_advice_oop():
    adv, st = _oop_advice_state()
    before = json.dumps(adv, sort_keys=True, default=str)
    cs.observe_live(adv, st, log=cs.CbetShadowLog(path=os.devnull, dedup=False))
    assert json.dumps(adv, sort_keys=True, default=str) == before


def test_evaluate_is_pure():
    adv, st = _ip_advice_state()
    adv_snap, st_snap = copy.deepcopy(adv), copy.deepcopy(st)
    cs.evaluate(adv, st)
    assert adv == adv_snap and st == st_snap


# --------------------------------------------------------------------------- dominio
def test_ip_domain_fires_only_ip():
    adv, st = _ip_advice_state()
    recs = cs.evaluate(adv, st)
    fams = {r['family'] for r in recs}
    assert fams == {'cbet_ip'}
    r = recs[0]
    assert r['hero_pos'] == 'BTN' and r['decisao_real'] == 'bet'


def test_oop_domain_fires_only_oop():
    adv, st = _oop_advice_state()
    recs = cs.evaluate(adv, st)
    assert {r['family'] for r in recs} == {'cbet_oop'}


def test_facing_bet_is_not_a_cbet_node():
    adv, st = _ip_advice_state()
    adv['to_call_bb'] = 2.0
    st['to_call'] = {'to_call_bb': 2.0}
    assert cs.evaluate(adv, st) == []


def test_turn_is_not_flop_cbet_node():
    adv, st = _ip_advice_state()
    st['board'] = ['8h', '2s', '2d', 'Kd']           # 4 cartas = turn
    assert cs.evaluate(adv, st) == []


def test_preflop_advice_ignored():
    adv, st = _ip_advice_state()
    adv['phase'] = 'preflop'
    assert cs.evaluate(adv, st) == []


def test_unknown_position_no_ip_oop_split():
    adv, st = _ip_advice_state()
    st['positions'] = {'hero': 'ZZ', 'v1': 'YY'}      # posicoes desconhecidas -> hip None
    assert cs.evaluate(adv, st) == []


# --------------------------------------------------------------------------- divergencia
def test_theory_divergence_check_vs_bet():
    # board de PERIGO (monotone) -> teoria c-beta range? nao: cbet_check_category marca perigo
    adv, st = _ip_advice_state(rec='check')
    st['board'] = ['Ah', '7h', '2h']                 # A-high monotone (perigo) deep 40bb+
    st['seats']['hero']['stack_bb'] = 80.0
    r = cs.evaluate(adv, st)[0]
    assert r['theory_engine'] == 'check'             # perigo -> teoria concorda com o check
    assert r['div_theory_vs_live'] == 'concorda'


def test_solver_vs_live_classification():
    adv, st = _ip_advice_state(rec='check')          # advisor checa; solver no 822... pode apostar
    r = cs.evaluate(adv, st)[0]
    # com combo coberto, o div e 'concorda' ou 'X_vs_check'; sem cobertura, solver_engine None
    if r['solver_engine']:
        assert r['div_solver_vs_live'] in ('concorda', 'bet_vs_check', 'check_vs_check', 'check_vs_bet')


def test_oop_discipline_equals_live_and_naive_divergence():
    adv, st = _oop_advice_state(rec='check')
    r = cs.evaluate(adv, st)[0]
    assert r['discipline_engine'] == 'check'
    assert r['div_discipline_vs_live'] == 'concorda'   # disciplina = decisao do nucleo
    assert r['oop_check_marginal_fired'] is True
    # naive (pre-fix) apostaria (CO tem freq de c-bet) -> divergencia check_vs_bet
    assert r['naive_engine'] == 'bet'
    assert r['div_discipline_vs_naive'] == 'check_vs_bet'


def test_coarse_maps_aggression():
    assert cs._coarse('raise') == 'bet' and cs._coarse('all_in') == 'bet'
    assert cs._coarse('check') == 'check' and cs._coarse('fold') == 'fold'
    assert cs._coarse(None) is None


# --------------------------------------------------------------------------- kill-switch
def test_killswitch_off_returns_empty():
    adv, st = _ip_advice_state()
    assert cs.observe_live(adv, st, env={'NVT_CBET_SHADOW': 'off'},
                           log=cs.CbetShadowLog(path=os.devnull)) == []


def test_killswitch_default_on():
    assert cs.enabled({}) is True
    assert cs.enabled({'NVT_CBET_SHADOW': '1'}) is True
    assert cs.enabled({'NVT_CBET_SHADOW': '0'}) is False


# --------------------------------------------------------------------------- log
def test_log_writes_and_dedups():
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'cbet_shadow.jsonl')
        log = cs.CbetShadowLog(path=path)
        adv, st = _ip_advice_state()
        cs.observe_live(adv, st, table='T', hand_id='H1', log=log)
        cs.observe_live(adv, st, table='T', hand_id='H1', log=log)   # mesmo spot -> dedup
        with open(path, encoding='utf-8') as f:
            lines = [json.loads(x) for x in f if x.strip()]
        assert len(lines) == 1
        assert lines[0]['family'] == 'cbet_ip' and lines[0]['table'] == 'T'
        assert lines[0]['hand_id'] == 'H1' and 'ts' in lines[0]


def test_log_distinguishes_families_and_hands():
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'cbet_shadow.jsonl')
        log = cs.CbetShadowLog(path=path)
        cs.observe_live(*_ip_advice_state(), table='T', hand_id='H1', log=log)
        cs.observe_live(*_oop_advice_state(), table='T', hand_id='H2', log=log)
        with open(path, encoding='utf-8') as f:
            fams = {json.loads(x)['family'] for x in f if x.strip()}
        assert fams == {'cbet_ip', 'cbet_oop'}


# --------------------------------------------------------------------------- corpus
def test_corpus_measures_both_families():
    rows = cs._corpus_rows()
    ip = [r for (_, _, _, recs) in rows for r in recs if r['family'] == 'cbet_ip']
    oop = [r for (_, _, _, recs) in rows for r in recs if r['family'] == 'cbet_oop']
    assert len(ip) > 50 and len(oop) > 50
    # OOP: disciplina == live por construcao (nunca diverge da decisao viva)
    assert all(r['div_discipline_vs_live'] in (None, 'concorda') for r in oop)
    # solver engaja em ALGUNS spots IP (25bb BTN-vs-BB nos 100 flops)
    assert any(r['solver_covered'] for r in ip)


def test_invariance_cli_passes():
    assert cs._cmd_invariance() == 0
