# -*- coding: utf-8 -*-
"""Testes do sidecar F18 — OF-1 EM SOMBRA VIVA (of1_shadow_live).

Cobrem: a derivacao das entradas do advice+estado vivos; a decisao de divergencia
(p1, texture_gate OFF) coerente com o pacote homologado; a PUREZA (observe_live nao
muta o advice -> invariancia da decisao viva); o kill-switch; e o dedup do log."""
import copy
import json
import os

import of1_shadow_live as live
import postflop_overfold_shadow as of1


def _of1_node_advice():
    """Advice no no canonico OF-1 (2o par, flop, HU, enfrentando 1 aposta pagavel)."""
    return dict(phase='postflop', recommended='fold', made='second_pair', pot_odds=0.27,
                street='FLOP', opponents=1, to_call_bb=2.0,
                sizing={'size_bb': 0.0}, caveats=['BASE'], plan={'action': 'fold'})


def _state(board=('Ks', '7d', '2c'), to_call=2.0):
    return {'board': list(board), 'to_call': {'to_call_bb': to_call}}


# ---------- derivacao ----------

def test_derive_inputs_basic():
    inp = live.derive_inputs(_of1_node_advice(), _state())
    assert inp['recommended'] == 'fold'
    assert inp['made'] == 'second_pair'
    assert inp['street'] == 'FLOP'
    assert inp['n_opp'] == 1
    assert inp['facing'] is True
    assert inp['read_present'] is False          # sem profile/range/stats/hud


def test_facing_from_state_when_absent_in_advice():
    adv = _of1_node_advice()
    adv.pop('to_call_bb')
    assert live.derive_inputs(adv, _state(to_call=3.0))['facing'] is True
    assert live.derive_inputs(adv, _state(to_call=0))['facing'] is False


def test_read_present_signals():
    adv = _of1_node_advice()
    adv['profile'] = {'aggressive': True}
    ok, src = live._read_present(adv, {})
    assert ok and src == 'profile'
    adv2 = _of1_node_advice()
    ok2, src2 = live._read_present(adv2, {'hud': {'seat1': {}}})
    assert ok2 and src2 == 'hud'


# ---------- decisao de divergencia (p1) ----------

def test_evaluate_fires_on_of1_node():
    rec = live.evaluate(_of1_node_advice(), _state())
    assert rec is not None
    assert rec['of1_fired'] is True
    assert rec['variant'] == 'p1' and rec['texture_gate'] is False
    assert rec['decisao_real'] == 'fold'
    assert rec['decisao_of1'] == 'call'
    assert rec['divergence'] == 'of1_pagaria_onde_real_foldou'
    assert rec['mdf'] is not None


def test_evaluate_matches_homologated_package():
    # a decisao viva TEM de bater com would_defend (fonte homologada), mesmas entradas
    adv = _of1_node_advice()
    inp = live.derive_inputs(adv, _state())
    expected = of1.would_defend(
        recommended=inp['recommended'], made=inp['made'], pot_odds=inp['pot_odds'],
        street=inp['street'], n_opp=inp['n_opp'], facing=inp['facing'],
        villain_line=inp['villain_line'], pot_type=inp['pot_type'],
        villain_passive=inp['villain_passive'], texture_gate=False)
    assert live.evaluate(adv, _state())['of1_fired'] is expected


def test_evaluate_concorda_fold_outside_node():
    adv = _of1_node_advice()
    adv['made'] = 'underpair'                     # carve-out: nunca dispara
    rec = live.evaluate(adv, _state())
    assert rec['of1_fired'] is False
    assert rec['divergence'] == 'concorda_fold'
    assert rec['decisao_of1'] == 'fold'


def test_evaluate_concorda_on_non_fold():
    adv = _of1_node_advice()
    adv['recommended'] = 'bet'
    rec = live.evaluate(adv, _state())
    assert rec['of1_fired'] is False
    assert rec['divergence'] == 'concorda'


def test_evaluate_none_when_not_postflop_or_no_rec():
    assert live.evaluate(dict(phase='preflop', recommended='fold'), {}) is None
    assert live.evaluate(dict(phase='postflop', status='ABSTAIN', recommended=None), {}) is None


def test_texture_gate_is_fixed_off_p1():
    # board broadway-denso: com gate ON o pacote excluiria; o vivo e p1 (OFF) -> dispara
    adv = _of1_node_advice()
    rec = live.evaluate(adv, _state(board=('As', 'Ks', 'Qd')))
    assert rec['of1_fired'] is True              # p1: gate OFF, dispara mesmo em board alto


# ---------- pureza / invariancia ----------

def test_observe_live_does_not_mutate_advice():
    adv = _of1_node_advice()
    before = json.dumps(adv, sort_keys=True, default=str)
    snap = copy.deepcopy(adv)
    live.observe_live(adv, _state(), table='T', hand_id='H',
                      log=live.Of1ShadowLog(path=os.devnull, dedup=False))
    assert json.dumps(adv, sort_keys=True, default=str) == before
    assert adv == snap                            # nenhum campo novo, nenhum caveat novo
    assert 'of1_shadow' not in adv and 'overfold_shadow' not in adv


def test_kill_switch_disables():
    adv = _of1_node_advice()
    out = live.observe_live(adv, _state(), env={'NVT_OF1_SHADOW': 'off'},
                            log=live.Of1ShadowLog(path=os.devnull))
    assert out is None
    assert live.enabled({'NVT_OF1_SHADOW': 'off'}) is False
    assert live.enabled({}) is True               # default LIGADO


def test_observe_live_never_raises_on_garbage():
    assert live.observe_live(None, None, log=live.Of1ShadowLog(path=os.devnull)) is None
    assert live.observe_live({'phase': 'postflop', 'recommended': 'fold'}, None,
                             log=live.Of1ShadowLog(path=os.devnull)) is not None


# ---------- log proprio + dedup ----------

def test_log_writes_and_dedups(tmp_path):
    path = os.path.join(str(tmp_path), 'of1_shadow.jsonl')
    log = live.Of1ShadowLog(path=path)
    adv = _of1_node_advice()
    assert live.observe_live(adv, _state(), table='T', hand_id='H1', log=log) is not None
    # mesma mao/rua/decisao -> dedup (nao grava de novo)
    live.observe_live(adv, _state(), table='T', hand_id='H1', log=log)
    # outra mao -> grava
    live.observe_live(adv, _state(), table='T', hand_id='H2', log=log)
    with open(path, encoding='utf-8') as fh:
        lines = [json.loads(x) for x in fh if x.strip()]
    assert len(lines) == 2
    assert lines[0]['divergence'] == 'of1_pagaria_onde_real_foldou'
    assert lines[0]['hand_id'] == 'H1' and lines[1]['hand_id'] == 'H2'
    assert 'ts' in lines[0]
