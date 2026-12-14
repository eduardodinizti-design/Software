"""Testes da heurística pós-flop do blind war (§6). Sombra. Cobre pote limpado (SB OOP check/
donk, BB IP ataca checks, vs aposta+call) e pote isolado (BB agressor c-bet por textura)."""
import blindwar_postflop as pf

LOW_DRY = dict(low=True, high=False, paired=False, connected=False, dry=True)
HIGH_DRY = dict(low=False, high=True, paired=False, connected=False, dry=True)
WET = dict(low=False, high=True, paired=False, connected=True, dry=False)


# ---------------- POTE LIMPADO: SB (OOP) ----------------
def test_sb_oop_check_padrao():
    # sem donk na maioria dos casos (LEI sem donk-bet)
    assert pf.limped_sb_oop(HIGH_DRY, 'top_pair')['distribution']['check'] == 1.0
    assert pf.limped_sb_oop(WET, 'air')['distribution']['check'] == 1.0


def test_sb_oop_donk_so_board_baixo_forte():
    # donk só 2P+/draw forte em board BAIXO
    assert pf.limped_sb_oop(LOW_DRY, 'two_pair_plus')['distribution']['bet'] == 1.0
    assert pf.limped_sb_oop(LOW_DRY, 'strong_draw')['distribution']['bet'] == 1.0
    # mesmo 2P+ NÃO donka em board alto
    assert pf.limped_sb_oop(HIGH_DRY, 'two_pair_plus')['distribution']['check'] == 1.0


# ---------------- POTE LIMPADO: BB (IP) ----------------
def test_bb_ip_ataca_checks():
    assert pf.limped_bb_ip(HIGH_DRY, 'top_pair')['distribution']['bet'] == 1.0
    assert pf.limped_bb_ip(HIGH_DRY, 'good_pair')['distribution']['bet'] == 1.0
    assert pf.limped_bb_ip(LOW_DRY, 'strong_draw')['distribution']['bet'] == 1.0


def test_bb_ip_par_fraco_check_atras():
    assert pf.limped_bb_ip(HIGH_DRY, 'weak_pair')['distribution']['check'] == 1.0


def test_bb_ip_ar_mistura():
    d = pf.limped_bb_ip(HIGH_DRY, 'air')['distribution']
    assert d['bet'] > 0 and d['check'] > 0


def test_bb_ip_s0_fold_to_bet():
    r = pf.limped_bb_ip(HIGH_DRY, 'top_pair', sb_checked=False)
    assert r['distribution']['fold'] == 1.0
    assert 'S0' in r['note']


def test_bb_ip_size_pequeno():
    assert pf.limped_bb_ip(HIGH_DRY, 'top_pair')['size_pct'] == 40


# ---------------- POTE LIMPADO: vs aposta+call ----------------
def test_limped_vs_bet_and_call():
    assert pf.limped_vs_bet_and_call('strong_draw')['distribution']['call'] == 1.0
    assert pf.limped_vs_bet_and_call('good_pair')['distribution']['call'] == 1.0
    assert pf.limped_vs_bet_and_call('weak_pair')['distribution']['fold'] == 1.0
    assert pf.limped_vs_bet_and_call('air')['distribution']['fold'] == 1.0


# ---------------- POTE ISOLADO: BB agressor ----------------
def test_iso_bb_valor_cbet():
    assert pf.isolated_bb_aggressor(HIGH_DRY, 'two_pair_plus')['distribution']['bet'] == 1.0
    assert pf.isolated_bb_aggressor(HIGH_DRY, 'top_pair')['distribution']['bet'] == 1.0
    assert pf.isolated_bb_aggressor(WET, 'strong_draw')['distribution']['bet'] == 1.0


def test_iso_bb_size_por_textura():
    assert pf.isolated_bb_aggressor(HIGH_DRY, 'top_pair')['size_pct'] == 33   # seco
    assert pf.isolated_bb_aggressor(WET, 'top_pair')['size_pct'] == 50        # molhado


def test_iso_bb_ar_desconta_range_pareado():
    # board molhado: ar checa (range do SB cheio de pares acerta)
    assert pf.isolated_bb_aggressor(WET, 'air')['distribution']['check'] == 1.0
    # board seco: ar mistura range bet fino
    d = pf.isolated_bb_aggressor(HIGH_DRY, 'air')['distribution']
    assert d['bet'] > 0 and d['check'] > 0


def test_iso_bb_par_fraco_checa():
    assert pf.isolated_bb_aggressor(WET, 'weak_pair')['distribution']['check'] == 1.0


def test_sampler_deterministico():
    dist = {'check': 0.5, 'bet': 0.5, 'call': 0.0, 'fold': 0.0}
    a1, r1 = pf.sample_postflop(dist, seed=9)
    a2, _ = pf.sample_postflop(dist, seed=9)
    assert a1 == a2 and abs(sum(r1['distribution'].values()) - 1.0) < 1e-9
