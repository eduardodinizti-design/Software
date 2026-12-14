"""Testes da fundação da POLÍTICA DE C-BET EM POSIÇÃO (BTN×BB, sombra). Cobre §1 (SPR,
breakeven), §2 (regra-mãe por classe e por textura), §3 (ajustes por stack + resposta do BB),
primitivas (sampler) e o contrato decide_cbet. Não toca o cérebro vivo."""
import cbet_ip_policy as cp


# ---------------- §1 SPR / BREAKEVEN ----------------
def test_spr_single_raised():
    assert abs(cp.spr_single_raised(25) - 4.0) < 1e-9
    assert abs(cp.spr_single_raised(40) - 6.5) < 1e-9
    assert abs(cp.spr_single_raised(100) - 14.0) < 1e-9
    # interpola e clampa
    assert 4.0 < cp.spr_single_raised(32) < 6.5
    assert cp.spr_single_raised(10) == 4.0
    assert cp.spr_single_raised(200) == 14.0


def test_cbet_breakeven_pontos_e_interp():
    assert cp.cbet_bluff_breakeven(33) == 0.25
    assert cp.cbet_bluff_breakeven(66) == 0.40
    v = cp.cbet_bluff_breakeven(50)
    assert 0.25 < v < 0.40
    assert cp.cbet_bluff_breakeven(10) == 0.25     # clamp
    assert cp.cbet_bluff_breakeven(90) == 0.40


# ---------------- §2 REGRA-MÃE por CLASSE ----------------
def test_classe_40_valores_exatos():
    # transcricao LITERAL do solve na tabela crua (antes de normalizar as linhas que nao somam 1)
    assert cp.CLASS_TABLE_40['two_pair'] == dict(check=0.00, small=0.06, big=0.94)
    assert cp.CLASS_TABLE_40['overpair'] == dict(check=0.05, small=0.44, big=0.52)
    # two_pair soma 1 exato -> class_distribution bate exato
    d = cp.class_distribution('two_pair', 40)
    assert abs(d['check'] - 0.00) < 1e-9
    assert abs(d['small'] - 0.06) < 1e-9
    assert abs(d['big'] - 0.94) < 1e-9
    # overpair (linha 5/44/52=1,01) normaliza mas preserva o ordenamento small<big
    o = cp.class_distribution('overpair', 40)
    assert o['check'] < o['small'] < o['big']
    assert abs(o['small'] - 0.44 / 1.01) < 1e-9


def test_classe_soma_1_todas():
    for cls in cp.CLASS_TABLE_40:
        for s in (25, 33, 40, 70, 100, 150):
            d = cp.class_distribution(cls, s)
            assert abs(sum(d.values()) - 1.0) < 1e-9, (cls, s)


def test_ar_aposta_mais_que_par_medio():
    # §2: o ar aposta MAIS que o par médio (check do ar < check do par médio) a 40bb
    ar = cp.class_distribution('air', 40)
    pm = cp.class_distribution('mid_pair', 40)
    assert ar['check'] < pm['check']
    assert cp.total_cbet(ar) > cp.total_cbet(pm)


def test_valor_e_draw_quase_nunca_check():
    # §2: valor e draws quase nunca dão check
    for cls in ('straight_plus', 'set', 'two_pair', 'combo_draw', 'mid_pair_draw'):
        assert cp.class_distribution(cls, 40)['check'] <= 0.06, cls


def test_papel_das_classes():
    assert cp.class_role('set') == 'value'
    assert cp.class_role('flush_draw') == 'draw'
    assert cp.class_role('mid_pair') == 'middle'
    assert cp.class_is_bluff('air') is True
    assert cp.class_is_bluff('set') is False


# ---------------- §2 REGRA-MÃE por TEXTURA ----------------
def test_textura_40_valores_exatos():
    a = cp.texture_distribution('a_high', 40)
    assert abs(a['check'] - 0.03) < 1e-9 and abs(a['big'] - 0.71) < 1e-9
    # pareado = board do size pequeno (small domina)
    p = cp.texture_distribution('paired', 40)
    assert p['small'] > p['big'] and abs(p['small'] - 0.52) < 1e-9
    # monotone = quase so check ou big
    m = cp.texture_distribution('monotone', 40)
    assert m['small'] < 0.05 and m['big'] > 0.70


def test_textura_soma_1():
    for tx in cp.TEXTURE_TABLE_40:
        for s in (25, 40, 100):
            d = cp.texture_distribution(tx, s)
            assert abs(sum(d.values()) - 1.0) < 1e-9, (tx, s)


# ---------------- §3 AJUSTES POR STACK ----------------
def test_25bb_quase_sempre_33():
    # a 25bb a massa do `big` migra p/ `small` (quase sempre 33%) sem reduzir a c-bet total
    base = cp.class_distribution('set', 40)
    curto = cp.class_distribution('set', 25)
    assert curto['small'] > base['small']
    assert curto['big'] < base['big']
    assert abs(cp.total_cbet(curto) - cp.total_cbet(base)) < 1e-9   # c-bet total preservada


def test_100bb_meio_vai_pro_check():
    # a 100bb o MEIO da muito mais check; o valor NÃO
    pm40 = cp.class_distribution('mid_pair', 40)
    pm100 = cp.class_distribution('mid_pair', 100)
    assert pm100['check'] > pm40['check']
    set40 = cp.class_distribution('set', 40)
    set100 = cp.class_distribution('set', 100)
    assert abs(set100['check'] - set40['check']) < 1e-9     # valor intacto


def test_size_pct_por_stack():
    assert cp.size_pct(40, 'small') == 33
    assert cp.size_pct(40, 'big') == 55
    assert cp.size_pct(100, 'big') == 75          # dois sizes deep: 33% e 75%
    assert 55 < cp.size_pct(70, 'big') < 75       # interpola


def test_resposta_bb_a_33_a_25():
    r = cp.BB_RESPONSE_TO_33_AT_25
    assert r['source'] == 'solver'
    assert abs(r['call'] + r['raise'] + r['fold'] - 1.0) < 1e-9
    assert r['fold'] == 0.57 and r['call'] == 0.39 and r['raise'] == 0.04


def test_source_por_stack():
    assert cp.source_for_stack(40) == 'solver'
    assert cp.source_for_stack(25) == 'construcao'
    assert cp.source_for_stack(100) == 'heuristica'


# ---------------- primitivas: sampler ----------------
def test_sample_deterministico_e_registro():
    dist = {'check': 0.5, 'small': 0.0, 'big': 0.5}
    a1, r1 = cp.sample_action(dist, seed=7)
    a2, r2 = cp.sample_action(dist, seed=7)
    assert a1 == a2
    assert r1['seed'] == 7 and r1['action'] == a1
    assert abs(sum(r1['distribution'].values()) - 1.0) < 1e-9


def test_sampler_convergencia():
    dist = {'check': 0.5, 'small': 0.0, 'big': 0.5}
    n = 30000
    hits = sum(1 for i in range(n) if cp.sample_action(dist, seed=i)[0] == 'big')
    assert abs(hits / n - 0.5) < 0.02


# ---------------- CONTRATO decide_cbet ----------------
def test_decide_classe_so():
    r = cp.decide_cbet('two_pair', 40, seed=1)
    assert r['action'] in cp._ACTIONS
    assert r['role'] == 'value'
    assert r['source'] == 'solver'
    assert r['is_bluff'] is False


def test_decide_mistura_textura():
    r = cp.decide_cbet('air', 40, texture='a_high', seed=2)
    # a mistura com A-alto empurra p/ aposta (big alto); distribuicao soma 1
    assert abs(sum(r['distribution'].values()) - 1.0) < 1e-9
    assert r['texture'] == 'a_high'
    assert r['is_bluff'] is True


def test_decide_registra_size_pct():
    # forca uma classe quase so-big p/ pegar o size
    r = cp.decide_cbet('two_pair', 40, seed=0)
    if r['action'] == 'big':
        assert r['size_pct'] == 55
    elif r['action'] == 'small':
        assert r['size_pct'] == 33
    else:
        assert r['size_pct'] == 0.0


# ---------------- §4 ENFRENTANDO CHECK-RAISE ----------------
def test_bb_checkraise_freq_e_sizes():
    f = cp.BB_CHECKRAISE_FREQ
    assert f['source'] == 'solver'
    assert f['low'] == 0.13 and f['high'] == 0.22
    assert cp.BB_XR_SIZE_MULT[35] == 4.0 and cp.BB_XR_SIZE_MULT[55] == 3.3


def test_xr_valor_continua_e_curto_so_call():
    # valor a 25bb: check-raise é all-in -> so call-off (jam=0)
    r25 = cp.facing_checkraise('set', 25, seed=1)
    assert r25['role'] == 'value'
    assert r25['distribution']['jam'] == 0.0
    assert abs(r25['distribution']['call'] - 1.0) < 1e-9
    # deep: abre o jam
    r100 = cp.facing_checkraise('set', 100, seed=1)
    assert r100['distribution']['jam'] > 0.0


def test_xr_tp_fraco_folda_seco_paga_molhado():
    seco = cp.facing_checkraise('tp_weak_kicker', 40, board='dry', seed=2)
    molhado = cp.facing_checkraise('tp_weak_kicker', 40, board='wet', seed=2)
    assert seco['role'] == 'fold'
    assert seco['distribution']['fold'] == 1.0
    assert molhado['role'] == 'call_once'
    assert molhado['distribution']['call'] == 1.0


def test_xr_tp_bom_paga_uma_vez():
    r = cp.facing_checkraise('tp_good_kicker', 40, seed=3)
    assert r['role'] == 'call_once' and r['distribution']['call'] == 1.0


def test_xr_ar_e_par_baixo_foldam():
    for cls in ('air', 'a_high', 'two_overcards', 'gutshot', 'mid_pair', 'low_pair'):
        r = cp.facing_checkraise(cls, 40, seed=0)
        assert r['role'] == 'fold', cls
        assert r['distribution']['fold'] == 1.0


# ---------------- §5 ENFRENTANDO DONK ----------------
def test_donk_raise_topo_e_combo_draw():
    for cls in ('set', 'straight_plus', 'two_pair', 'combo_draw'):
        r = cp.facing_donk(cls, 40, seed=0)
        assert r['role'] == 'raise', cls
        assert r['distribution']['raise'] > r['distribution']['call']


def test_donk_call_tp_bom_e_draws():
    for cls in ('overpair', 'tp_good_kicker', 'flush_draw'):
        r = cp.facing_donk(cls, 40, seed=0)
        assert r['role'] == 'call', cls
        assert r['distribution']['call'] > r['distribution']['fold']


def test_donk_ar_folda():
    for cls in ('air', 'a_high', 'two_overcards', 'tp_weak_kicker'):
        r = cp.facing_donk(cls, 40, seed=0)
        assert r['role'] == 'fold', cls
        assert r['distribution']['fold'] == 1.0


def test_facing_distribuicoes_somam_1():
    for cls in cp.CLASS_TABLE_40:
        xr = cp.facing_checkraise(cls, 40, seed=0)
        dk = cp.facing_donk(cls, 40, seed=0)
        assert abs(sum(xr['distribution'].values()) - 1.0) < 1e-9, cls
        assert abs(sum(dk['distribution'].values()) - 1.0) < 1e-9, cls
