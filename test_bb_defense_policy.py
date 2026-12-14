"""Testes da fundação da DEFESA DO BB vs c-bet (PARTE B, sombra). Cobre §B (tabela solver vs
35%, defesa construída vs 55%, sizes do raise, composição do raise), ramos B1/B2 e as
primitivas (sampler). Não toca o cérebro vivo. Overlay/ICM: test_cbet_oop_overlay.py."""
import bb_defense_policy as bp


# ---------------- §B tabela solver vs 35% (números exatos) ----------------
def test_defense_35_pontos_exatos():
    a = bp.defense_35(bp.TEX_A_HIGH)
    assert a == {'call': 0.33, 'raise': 0.13, 'fold': 0.54}
    assert bp.defense_35(bp.TEX_PAIRED) == {'call': 0.16, 'raise': 0.22, 'fold': 0.62}
    assert bp.defense_35(bp.TEX_MONOTONE) == {'call': 0.47, 'raise': 0.22, 'fold': 0.31}


def test_defense_35_soma_1():
    # os números são do solver COMO PUBLICADOS (ex.: K/Q-alto 38/17/44 = 0,99 por
    # arredondamento). NÃO corrigimos a fonte; toleramos o arredondamento do solve (o
    # sampler normaliza de todo modo).
    for t in (bp.TEX_A_HIGH, bp.TEX_KQ_HIGH, bp.TEX_JT_HIGH, bp.TEX_LOW,
              bp.TEX_PAIRED, bp.TEX_MONOTONE):
        d = bp.defense_35(t)
        assert abs(sum(d.values()) - 1.0) < 0.02


# ---------------- §B sizes do raise ----------------
def test_raise_mult():
    assert bp.raise_mult(35) == 4.0
    assert bp.raise_mult(55) == 3.3
    # interpola no meio, clampa fora
    assert 3.3 < bp.raise_mult(45) < 4.0
    assert bp.raise_mult(20) == 4.0
    assert bp.raise_mult(80) == 3.3


# ---------------- §B defesa vs 55% (construção: encolhe + proporção) ----------------
def test_defense_55_encolhe_e_soma_1():
    for t in (bp.TEX_A_HIGH, bp.TEX_LOW, bp.TEX_PAIRED):
        d35 = bp.defense_35(t)
        d55 = bp.defense_55(t)
        assert abs(sum(d55.values()) - 1.0) < 1e-9
        # defende MENOS vs size maior (mais fold)
        assert d55['fold'] > d35['fold']
        assert (d55['call'] + d55['raise']) < (d35['call'] + d35['raise'])


def test_defense_distribution_despacha():
    d35, m35 = bp.defense_distribution(bp.TEX_LOW, 35)
    d55, m55 = bp.defense_distribution(bp.TEX_LOW, 60)
    assert m35['source'] == 'solver'
    assert m55['source'] == 'construcao'
    assert m55['raise_mult'] == 3.3


def test_mdf_e_teto_defesa_abaixo_do_mdf():
    # o solve-35 já defende ABAIXO do MDF do size 35% (BB OOP under-defende) — MDF é teto
    cap = bp._mdf_cap(35)
    for t in (bp.TEX_A_HIGH, bp.TEX_KQ_HIGH):
        d = bp.defense_35(t)
        assert (d['call'] + d['raise']) < cap


# ---------------- §B composição do raise ----------------
def test_raise_composition():
    # valor sempre
    assert bp.raise_composition(bp.TEX_LOW, bp.C_SET) == 'value'
    assert bp.raise_composition(bp.TEX_A_HIGH, bp.C_STRAIGHT) == 'value'
    # draws fortes só em texturas drawy
    assert bp.raise_composition(bp.TEX_LOW, bp.C_COMBO_DRAW) == 'draw'
    assert bp.raise_composition(bp.TEX_A_HIGH, bp.C_COMBO_DRAW) is None
    # pareado = raise fino de valor, sem draws
    assert bp.raise_composition(bp.TEX_PAIRED, bp.C_THIN_VALUE) == 'thin_value'
    assert bp.raise_composition(bp.TEX_PAIRED, bp.C_COMBO_DRAW) is None


def test_straight_plus_raise_55():
    assert 0.91 <= bp.STRAIGHT_PLUS_RAISE_55 <= 1.0


# ---------------- ramo B1 (turn depois do call) ----------------
def test_b1_valor_e_draws_raiseiam_forte():
    assert bp.turn_after_call(bp.C_SET)['raise'] > 0.5
    assert bp.turn_after_call(bp.C_COMBO_DRAW)['raise'] > 0.0
    assert bp.turn_after_call(bp.C_TOP_PAIR)['call'] == 1.0


def test_b1_tp_fraco_catcher_decide_preco():
    # vs 2º barril grande o TP fraco decide pelo preço (cap.14)
    ok = bp.turn_after_call(bp.C_TOP_PAIR_WEAK, second_barrel_big=True, price_ok=True)
    bad = bp.turn_after_call(bp.C_TOP_PAIR_WEAK, second_barrel_big=True, price_ok=False)
    assert ok['call'] == 1.0
    assert bad['fold'] == 1.0


# ---------------- ramo B2 (depois do check-raise pago) ----------------
def test_b2_valor_barrela_blefe_depende_de_equity():
    assert bp.after_checkraise_called(bp.C_SET) == 'bet'
    assert bp.after_checkraise_called(bp.C_TOP_PAIR) == 'bet'
    assert bp.after_checkraise_called(bp.C_DRAW, turn_brought_equity=True) == 'bet'
    assert bp.after_checkraise_called(bp.C_DRAW, turn_brought_equity=False) == 'check'


def test_b2_jam_build_size_pelo_spr():
    assert bp.jam_build_size_pct(1.0) == 100
    assert bp.jam_build_size_pct(2.5) == 75
    assert bp.jam_build_size_pct(5.0) == 66


# ---------------- primitivas: sampler ----------------
def test_sample_deterministico_e_convergencia():
    dist = {'fold': 0.5, 'call': 0.3, 'raise': 0.2}
    a1, r1 = bp.sample_action(dist, seed=11)
    a2, _ = bp.sample_action(dist, seed=11)
    assert a1 == a2 and abs(sum(r1['distribution'].values()) - 1.0) < 1e-9
    n = 30000
    hits = sum(1 for i in range(n) if bp.sample_action(dist, seed=i)[0] == 'raise')
    assert abs(hits / n - 0.2) < 0.02


# ---------------- contrato decide_bb_defense (base, sem overlay) ----------------
def test_decide_base_solver():
    r = bp.decide_bb_defense(bp.TEX_LOW, 35, seed=3)
    assert r['action'] in ('fold', 'call', 'raise')
    assert r['source'] == 'solver'
    assert r['raise_mult'] == 4.0
    assert abs(sum(r['distribution'].values()) - 1.0) < 1e-9


def test_decide_base_55_construcao():
    r = bp.decide_bb_defense(bp.TEX_LOW, 60, seed=3)
    assert r['source'] == 'construcao'
    assert r['raise_mult'] == 3.3
