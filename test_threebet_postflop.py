"""Testes da heurística pós-flop em pote de 3bet (§6). Sombra."""
import threebet_postflop as pf

HIGH_DRY = dict(high=True, paired=False, connected=False, dry=True)
LOW_CONN = dict(high=False, paired=False, connected=True, dry=False)


def test_spr_bucket():
    assert pf.spr_bucket(40) == 'low'       # SPR ~1,25
    assert pf.spr_bucket(100) == 'mid'      # SPR ~3
    assert pf.spr_bucket(20) == 'low'       # jam/curto


def test_cbet_size_por_spr():
    r_low = pf.aggressor_flop(40, True, HIGH_DRY, 'top_pair')
    r_mid = pf.aggressor_flop(100, True, HIGH_DRY, 'top_pair')
    assert r_low['size_pct'] == 25
    assert r_mid['size_pct'] == 33


def test_aggressor_spr_baixo_forte_nunca_folda():
    for h in ('set', 'overpair', 'top_pair', 'mid_pair'):
        r = pf.aggressor_flop(40, True, HIGH_DRY, h)
        assert r['distribution']['bet'] == 1.0
        assert r['distribution']['fold'] == 0.0


def test_aggressor_board_baixo_ar_checa():
    r = pf.aggressor_flop(40, True, LOW_CONN, 'air')
    assert r['distribution']['check'] == 1.0


def test_aggressor_range_bet_board_alto_ip():
    r = pf.aggressor_flop(40, True, HIGH_DRY, 'air')
    assert r['distribution']['bet'] == 1.0     # range bet 25% IP


def test_aggressor_mid_spr_meio_checa():
    r = pf.aggressor_flop(100, True, HIGH_DRY, 'mid_pair')
    assert r['distribution']['check'] == 1.0


def test_aggressor_draw_forte_semiblefa():
    r = pf.aggressor_flop(100, True, LOW_CONN, 'strong_draw')
    assert r['distribution']['bet'] == 1.0


def test_caller_top_pair_jam_spr_baixo():
    r = pf.caller_flop(40, True, HIGH_DRY, 'top_pair')
    assert r['distribution']['jam'] == 1.0


def test_caller_par_draw_paga_vs_cbet_pequeno():
    assert pf.caller_flop(40, True, HIGH_DRY, 'mid_pair')['distribution']['call'] == 1.0
    assert pf.caller_flop(40, True, HIGH_DRY, 'strong_draw')['distribution']['call'] == 1.0


def test_caller_ar_nao_flutua():
    r = pf.caller_flop(100, True, HIGH_DRY, 'air')
    assert r['distribution']['fold'] == 1.0


def test_caller_backdoor_duplo_board_alto_seco():
    r = pf.caller_flop(100, True, HIGH_DRY, 'backdoor')
    assert r['distribution']['call'] == 1.0


def test_sampler_postflop_deterministico():
    dist = {'check': 0.5, 'bet': 0.5}
    a1, r1 = pf.sample_postflop(dist, seed=9)
    a2, _ = pf.sample_postflop(dist, seed=9)
    assert a1 == a2 and abs(sum(r1['distribution'].values()) - 1.0) < 1e-9
