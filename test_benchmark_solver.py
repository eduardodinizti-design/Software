"""Testes do benchmark v1 (ferramenta de estudo offline). ISOLADOS e deterministas
(seguros sob pytest-randomly): não dependem de ordem de execução, de aleatoriedade, nem
tocam no caminho de decisão de produção (os advisors entram como fakes injetados). Há
alguns smoke-tests sobre os dados reais, pulados se o arquivo não existir."""
import json
import os

import pytest

import benchmark_solver as B
from preflop_study import hand_key

_HERE = os.path.dirname(os.path.abspath(__file__))


# ------------------------------------------------------------------ utilidades de mão
def test_representative_cards_roundtrip_via_hand_key():
    for label in ['AA', 'KK', 'AKs', 'AKo', '72o', 'T9s', '32o', '22']:
        cards = B.representative_cards(label)
        assert len(cards) == 2 and cards[0] != cards[1]
        assert hand_key(cards) == label


def test_combo_weight():
    assert B.combo_weight('AA') == 6          # par
    assert B.combo_weight('AKs') == 4         # suited
    assert B.combo_weight('AKo') == 12        # offsuit


# ------------------------------------------------------------------ solver coarse
def test_solver_coarse_decisive_and_mix():
    # [check, b33, b50, b70, allin]
    assert B._solver_coarse(['check', 'b33', 'b50', 'b70', 'allin'],
                            [0.9, 0.1, 0, 0, 0]) == ('check', 'check')
    assert B._solver_coarse(['check', 'b33', 'b50', 'b70', 'allin'],
                            [0.1, 0.5, 0.4, 0, 0]) == ('bet', 'bet')
    assert B._solver_coarse(['check', 'b33', 'b50', 'b70', 'allin'],
                            [0.5, 0.5, 0, 0, 0]) == ('check', 'mix')


# ------------------------------------------------------------------ fake advisor
class _FakeAdvisor:
    """Advisor mínimo: devolve a recomendação programada por classe de mão e um node_id
    controlável (p/ exercitar o split match/aprox). Nunca importa produção."""

    def __init__(self, rec_by_hand, node_id='N', status='ADVICE'):
        self.rec_by_hand = rec_by_hand
        self.node_id = node_id
        self.status = status

    def advise(self, *, hero_cards, hero_position, stack_bb, mode, table_format,
               stage, players, spot, vs, spread):
        label = hand_key(hero_cards)
        if label not in self.rec_by_hand:
            return {'status': 'ABSTAIN'}
        return {'status': self.status, 'recommended': self.rec_by_hand[label],
                'node_id': self.node_id}


def _mini_pack(hands, actions, freq, ev, *, spot='vs_open', unit='bb',
               node_id='N', vs=('CO',), stack=40):
    return {'hands': hands, 'nodes': [{
        'id': node_id, 'spot': spot, 'hero': 'BTN', 'vs': list(vs), 'spread': None,
        'evUnit': unit, 'actions': actions, 'freq': freq, 'ev': ev,
        'context': {'mode': 'chip_ev', 'format': 'regular', 'stage': 'mid',
                    'players': 9, 'stack': stack}}]}


# ------------------------------------------------------------------ preflop_benchmark math
def test_preflop_evloss_math_and_optimal_rate():
    hands = ['AA', 'AKo']
    actions = ['call', 'all_in', 'fold']
    # AA: cérebro FOLD (freq fold=1), mas EV ótima = call (+2 bb). AKo: cérebro call = ótima.
    freq = {'call': [0.0, 1.0], 'all_in': [0.0, 0.0], 'fold': [1.0, 0.0]}
    ev = {'call': [2.0, 1.0], 'all_in': [1.0, 0.5], 'fold': [0.0, 0.0]}
    pack = _mini_pack(hands, actions, freq, ev, node_id='N')
    advisor = _FakeAdvisor({'AA': 'fold', 'AKo': 'call'}, node_id='N')
    rep = B.preflop_benchmark(advisor, pack, eps=0.02)
    assert len(rep['by_spot']) == 1
    s = rep['by_spot'][0]
    # AA: loss=2.0 (w=6, par). AKo: loss=0.0 (w=12, offsuit).
    assert s['decisions'] == 2
    assert s['combos'] == 18
    assert s['mean_loss_combo_weighted'] == pytest.approx((2.0 * 6 + 0.0 * 12) / 18, abs=1e-4)
    # ação-ótima combo-ponderada: só AKo (12 de 18) <= eps
    assert s['optimal_action_rate'] == pytest.approx(12 / 18, abs=1e-4)
    assert s['matched_pct'] == 100.0                 # node_id bate -> tudo match
    # pior perda = AA fold->call = 2.0, tag match
    worst = rep['worst_by_unit']['bb']
    assert worst[0]['hand'] == 'AA' and worst[0]['brain'] == 'fold'
    assert worst[0]['optimal'] == 'call' and worst[0]['loss'] == 2.0
    assert worst[0]['node_match'] is True


def test_preflop_node_match_split_counts_approx():
    hands = ['AA']
    actions = ['call', 'fold']
    freq = {'call': [0.0], 'fold': [1.0]}
    ev = {'call': [3.0], 'fold': [0.0]}
    pack = _mini_pack(hands, actions, freq, ev, node_id='GROUND')
    # advisor consultou um nó DIFERENTE (bucket/borrow) -> node_match False
    advisor = _FakeAdvisor({'AA': 'fold'}, node_id='OTHER')
    rep = B.preflop_benchmark(advisor, pack)
    s = rep['by_spot'][0]
    assert s['matched_decisions'] == 0
    assert s['matched_pct'] == 0.0
    assert s['matched_mean_loss_combo_weighted'] is None
    assert rep['worst_by_unit']['bb'][0]['node_match'] is False


def test_preflop_abstain_and_truncation_tallied_not_scored():
    hands = ['AA', 'KK']
    actions = ['call', 'fold']
    # KK sem massa (freq 0/0) -> truncado; AA com massa mas advisor ABSTÉM -> non_scored
    freq = {'call': [1.0, 0.0], 'fold': [0.0, 0.0]}
    ev = {'call': [1.0, 1.0], 'fold': [0.0, 0.0]}
    pack = _mini_pack(hands, actions, freq, ev)
    advisor = _FakeAdvisor({}, status='ABSTAIN')     # vazio -> sempre ABSTAIN
    rep = B.preflop_benchmark(advisor, pack)
    assert rep['truncated_no_mass'] == 1             # KK
    assert rep['non_scored'].get('ABSTAIN') == 1     # AA
    assert rep['by_spot'] == []                      # nada pontuado


def test_preflop_rec_not_in_node_is_skipped():
    hands = ['AA']
    actions = ['call', 'fold']
    freq = {'call': [1.0], 'fold': [0.0]}
    ev = {'call': [1.0], 'fold': [0.0]}
    pack = _mini_pack(hands, actions, freq, ev)
    advisor = _FakeAdvisor({'AA': 'all_in'})         # all_in não existe no nó
    rep = B.preflop_benchmark(advisor, pack)
    assert rep['non_scored'].get('REC_NOT_IN_NODE') == 1
    assert rep['by_spot'] == []


def test_preflop_determinism():
    hands = ['AA', 'AKo', 'QQ']
    actions = ['call', 'fold']
    freq = {'call': [0.0, 1.0, 1.0], 'fold': [1.0, 0.0, 0.0]}
    ev = {'call': [2.0, 1.0, 1.5], 'fold': [0.0, 0.0, 0.0]}
    pack = _mini_pack(hands, actions, freq, ev)
    advisor = _FakeAdvisor({'AA': 'fold', 'AKo': 'call', 'QQ': 'call'})
    r1 = B.preflop_benchmark(advisor, pack)
    r2 = B.preflop_benchmark(advisor, pack)
    assert json.dumps(r1, sort_keys=True) == json.dumps(r2, sort_keys=True)


# ------------------------------------------------------------------ postflop_benchmark
def test_postflop_benchmark_agreement(tmp_path):
    # pack sintético: 1 flop, 2 combos. actions check/bet. solver aposta em ambos.
    pack = {'spot': 'mini', 'pot_bb': 5.5, 'stack_bb': 40.0,
            'our_sizes': ['check', 't33', 't50'],
            'flops': [{'flop': 'Kd7h2c', 'agg_actions': ['check', 't33', 't50'],
                       'agg': {'AsQs': [0.1, 0.8, 0.1],      # solver BET
                               'JhTh': [0.9, 0.05, 0.05]}}]}  # solver CHECK
    p = tmp_path / 'mini.json'
    p.write_text(json.dumps(pack), encoding='utf-8')

    def fake_advise(state, hero, board, **k):
        # cérebro aposta com AsQs (bate c/ solver), checa com JhTh (bate c/ solver)
        return {'recommended': 'bet' if hero == ['As', 'Qs'] else 'check'}

    out = B.postflop_benchmark([str(p)], advise_fn=fake_advise,
                               hand_strength_fn=lambda h, b: {'made': 'x'})
    assert len(out) == 1
    r = out[0]
    assert r['spot'] == 'mini'
    assert r['decisions'] == 2
    assert r['agreement_pct'] == 100.0
    assert r['leak_passivo_brain_check_solver_bet'] == {}
    assert r['leak_agressivo_brain_bet_solver_check'] == {}


def test_postflop_benchmark_leak_categorized(tmp_path):
    pack = {'spot': 'mini', 'pot_bb': 5.5, 'stack_bb': 25.0,
            'flops': [{'flop': 'Kd7h2c', 'agg_actions': ['check', 'b33', 'b50', 'b70', 'allin'],
                       'agg': {'AsQs': [0.05, 0.8, 0.1, 0.05, 0.0]}}]}   # solver BET
    p = tmp_path / 'mini.json'
    p.write_text(json.dumps(pack), encoding='utf-8')
    # cérebro CHECK -> leak passivo, categoria 'overcards'
    out = B.postflop_benchmark([str(p)], advise_fn=lambda *a, **k: {'recommended': 'check'},
                               hand_strength_fn=lambda h, b: {'made': 'overcards'})
    r = out[0]
    assert r['agreement_pct'] == 0.0
    assert r['leak_passivo_brain_check_solver_bet'] == {'overcards': 1}


def test_postflop_missing_source_reported(tmp_path):
    out = B.postflop_benchmark([str(tmp_path / 'nao_existe.json')],
                               advise_fn=lambda *a, **k: {'recommended': 'check'})
    assert out[0]['error'] == 'FONTE_AUSENTE'


# ------------------------------------------------------------------ relatório
def test_format_report_minimal_no_crash():
    rep = {'eps': 0.02,
           'preflop': {'source': 'x', 'nodes_scored': 1, 'by_spot': [
               {'spot': 'vs_open', 'unit': 'bb', 'decisions': 1, 'combos': 6,
                'mean_loss_combo_weighted': 0.0, 'optimal_action_rate': 1.0,
                'matched_pct': 100.0, 'matched_mean_loss_combo_weighted': 0.0,
                'matched_optimal_action_rate': 1.0, 'modes': {'chip_ev': 1}}],
               'worst_by_unit': {'bb': []}, 'non_scored': {}, 'truncated_no_mass': 0},
           'postflop': [], 'pendencies': ['x']}
    txt = B.format_report(rep)
    assert 'PRE-FLOP' in txt and 'vs_open' in txt


# ------------------------------------------------------------------ smoke sobre dados reais
@pytest.mark.skipif(not os.path.exists(B.PREFLOP_HRC), reason='pack HRC real ausente')
def test_smoke_real_preflop_small():
    from preflop_advisor import PreflopAdvisor
    pack = json.loads(open(B.PREFLOP_HRC, encoding='utf-8').read())
    advisor = PreflopAdvisor.from_file(B.PREFLOP_HRC, strict=False)
    rep = B.preflop_benchmark(advisor, pack, limit=40)
    assert rep['nodes_scored'] == 40
    # ao menos um spot pontuado, todas as perdas >= 0
    for s in rep['by_spot']:
        assert s['mean_loss_combo_weighted'] >= 0
    for unit, rows in rep['worst_by_unit'].items():
        assert all(d['loss'] >= 0 for d in rows)


@pytest.mark.skipif(not all(os.path.exists(p) for p in B.POSTFLOP_SRP),
                    reason='packs SRP reais ausentes')
def test_smoke_real_postflop():
    out = B.postflop_benchmark(B.POSTFLOP_SRP[:1])    # só o 25bb p/ ser rápido
    assert out and out[0]['decisions'] > 0
    assert 0 <= out[0]['agreement_pct'] <= 100
