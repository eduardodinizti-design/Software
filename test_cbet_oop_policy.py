"""Testes da fundação da C-BET OOP (PARTE A, sombra). Cobre §1 (MDF/SPR), §A (tabela por
textura, papéis das classes, ajustes por stack), nó de c-bet, ramos A1/A2/A3 e as primitivas
(sampler). Não toca o cérebro vivo. O overlay de perfil/ICM tem testes próprios
(test_cbet_oop_overlay.py)."""
import cbet_oop_policy as cp


# ---------------- §1 MDF / equity (números exatos da spec) ----------------
def test_mdf_pontos_exatos():
    assert cp.mdf(33) == 0.75
    assert cp.equity_to_continue(33) == 0.20
    assert cp.mdf(66) == 0.60
    assert cp.equity_to_continue(66) == 0.28
    assert cp.mdf(75) == 0.57
    assert cp.equity_to_continue(75) == 0.30


def test_mdf_interpola_e_clampa():
    v = cp.mdf(45)                      # entre 33 (0,75) e 55 (0,60)
    assert 0.60 < v < 0.75
    assert cp.mdf(10) == 0.75           # clamp baixo
    assert cp.mdf(200) == 0.57          # clamp alto


def test_mdf_e_teto_defende_menos_vs_field_passivo():
    # cap.14: vs field que blefa pouco em size grande defende-se MENOS que o MDF
    cap = cp.mdf(75)
    eff = cp.effective_defense(75, field_bluffs_little=True)
    assert eff < cap
    # sem o flag, a defesa = teto
    assert cp.effective_defense(75, field_bluffs_little=False) == cap


# ---------------- §1 SPR decide o top pair ----------------
def test_spr_role():
    assert cp.spr_role(4, is_top_pair=True) == 'value_to_showdown'
    assert cp.spr_role(14, is_top_pair=True) == 'catcher'
    assert cp.spr_role(8, is_top_pair=True) == 'mixed'
    assert cp.spr_role(4, is_top_pair=False) is None


# ---------------- §A tabela por textura ----------------
def test_texture_cbet_size_e_freq():
    # HOMOLOG. Camille (decisão 1): freq = freq IP do solver (cap.2) x 0,8.
    akq = cp.texture_cbet(cp.TEX_AKQ_DRY)
    assert akq['size_pct'] == 33                      # size da spec (inalterado)
    # A/K/Q seco = média A-alto(0,97)+K/Q-alto(0,80) x 0,8 = 0,708
    assert abs(akq['bet_freq'] - 0.708) < 1e-6
    assert akq['source'] == 'construcao'              # não é mais 'heuristica'
    # cada freq OOP = freq IP (cap.2) x 0,8
    for t in (cp.TEX_JT_HIGH, cp.TEX_LOW, cp.TEX_MONOTONE, cp.TEX_PAIRED_HIGH):
        d = cp.texture_cbet(t)
        assert abs(d['bet_freq'] - d['ip_freq_cap2'] * cp.OOP_CBET_FACTOR) < 1e-6
    # J/T-alto: 0,76 x 0,8 = 0,608; monótono: 0,81 x 0,8 = 0,648
    assert abs(cp.texture_cbet(cp.TEX_JT_HIGH)['bet_freq'] - 0.608) < 1e-6
    assert abs(cp.texture_cbet(cp.TEX_MONOTONE)['bet_freq'] - 0.648) < 1e-6
    assert cp.texture_cbet(cp.TEX_HIGH_DRAWS)['size_pct'] == 70


# ---------------- §A papéis das classes ----------------
def test_roles_akq_dry():
    assert cp.class_role(cp.TEX_AKQ_DRY, cp.C_TOP_PAIR_GOOD) == 'bet'
    assert cp.class_role(cp.TEX_AKQ_DRY, cp.C_AIR_BACKDOOR) == 'bet'
    assert cp.class_role(cp.TEX_AKQ_DRY, cp.C_SECOND_PAIR) == 'check_call'
    assert cp.class_role(cp.TEX_AKQ_DRY, cp.C_AIR) == 'check_fold'


def test_roles_low_board_checkraise_e_overpair():
    assert cp.class_role(cp.TEX_LOW, cp.C_OVERPAIR_HIGH) == 'bet'      # QQ+ grande
    assert cp.class_role(cp.TEX_LOW, cp.C_SET) == 'check_raise'
    assert cp.class_role(cp.TEX_LOW, cp.C_COMBO_DRAW) == 'check_raise'
    assert cp.class_role(cp.TEX_LOW, cp.C_OVERPAIR_MID) == 'check_call'


def test_roles_paired_e_monotone():
    # pareado alto: aposta qualquer par; ar total checa
    assert cp.class_role(cp.TEX_PAIRED_HIGH, cp.C_SECOND_PAIR) == 'bet'
    assert cp.class_role(cp.TEX_PAIRED_HIGH, cp.C_AIR) == 'check_fold'
    # pareado baixo: trinca x/raise; AK/AQ (overcards) x/call
    assert cp.class_role(cp.TEX_PAIRED_LOW, cp.C_TRIPS) == 'check_raise'
    assert cp.class_role(cp.TEX_PAIRED_LOW, cp.C_TOP_PAIR_GOOD) == 'check_call'
    # monótono: flush feito aposta; resto checa
    assert cp.class_role(cp.TEX_MONOTONE, cp.C_MADE_FLUSH) == 'bet'
    assert cp.class_role(cp.TEX_MONOTONE, cp.C_SET) == 'check_call'


# ---------------- §A ajustes por stack ----------------
def test_ajuste_25bb():
    # TP fraco já é valor (aposta); x/raise vira all-in; combo draw aposta
    assert cp.adjust_role_for_stack('check_call', cp.C_TOP_PAIR_WEAK, 25) == 'bet'
    assert cp.adjust_role_for_stack('check_raise', cp.C_SET, 25) == 'all_in'
    assert cp.adjust_role_for_stack('check_raise', cp.C_COMBO_DRAW, 25) == 'bet'


def test_ajuste_100bb():
    # TP fraco e overpair médio viram x/call; blefe puro de aposta passa a checar
    assert cp.adjust_role_for_stack('bet', cp.C_TOP_PAIR_WEAK, 100) == 'check_call'
    assert cp.adjust_role_for_stack('bet', cp.C_OVERPAIR_MID, 100) == 'check_call'
    assert cp.adjust_role_for_stack('bet', cp.C_AIR_BACKDOOR, 100) == 'check_fold'
    # valor segue apostando
    assert cp.adjust_role_for_stack('bet', cp.C_SET, 100) == 'bet'


# ---------------- nó de c-bet ----------------
def test_cbet_distribution_valor_aposta_sempre():
    dist, meta = cp.cbet_distribution(cp.TEX_AKQ_DRY, cp.C_SET, 50)
    assert dist['bet'] == 1.0 and dist['check'] == 0.0     # valor puro não divide
    assert meta['size_pct'] == 33


def test_cbet_distribution_check_puro():
    dist, meta = cp.cbet_distribution(cp.TEX_AKQ_DRY, cp.C_AIR, 50)
    assert dist['bet'] == 0.0 and dist['check'] == 1.0
    assert meta['check_subtype'] == 'check_fold'


def test_cbet_distribution_blefe_segue_freq_agregada():
    # ar com backdoor aposta à freq agregada da textura (resto check)
    dist, meta = cp.cbet_distribution(cp.TEX_AKQ_DRY, cp.C_AIR_BACKDOOR, 50)
    f = cp.texture_cbet(cp.TEX_AKQ_DRY)['bet_freq']
    assert abs(dist['bet'] - f) < 1e-9


# ---------------- ramo A1 (enfrentando raise) ----------------
def test_a1_topo_continua_resto_folda():
    # 2P+/set continuam; TP bom só com draws; TP fraco/blefe foldam
    assert cp.face_raise_after_cbet(cp.C_SET)['fold'] == 0.0
    tpg_dry = cp.face_raise_after_cbet(cp.C_TOP_PAIR_GOOD, board_has_draws=False)
    assert tpg_dry['fold'] == 1.0
    tpg_wet = cp.face_raise_after_cbet(cp.C_TOP_PAIR_GOOD, board_has_draws=True)
    assert tpg_wet['call'] > 0.0
    assert cp.face_raise_after_cbet(cp.C_TOP_PAIR_WEAK)['fold'] == 1.0


def test_a1_combo_draw_curto_paga_allin():
    r = cp.face_raise_after_cbet(cp.C_COMBO_DRAW, stack_bb=25)
    assert r['fold'] == 0.0 and r['all_in'] > 0.0


# ---------------- ramo A2 (float) ----------------
def test_a2_turn_check_vs_float():
    assert cp.turn_check_vs_float(cp.C_TOP_PAIR_GOOD) == 'check_call'
    assert cp.turn_check_vs_float(cp.C_OVERPAIR_HIGH) == 'check_call'
    assert cp.turn_check_vs_float(cp.C_AIR) == 'check_fold'


# ---------------- ramo A3 (turn depois da c-bet paga) ----------------
def test_a3_barrela_valor_e_draws():
    assert cp.turn_after_cbet_called(cp.C_TWO_PAIR) == 'bet'
    assert cp.turn_after_cbet_called(cp.C_COMBO_DRAW) == 'bet'
    # meio: board que completa o vilão -> check; senão x/call
    assert cp.turn_after_cbet_called(cp.C_SECOND_PAIR, board_completes_villain=True) == 'check_fold'
    assert cp.turn_after_cbet_called(cp.C_SECOND_PAIR, board_completes_villain=False) == 'check_call'


# ---------------- primitivas: sampler ----------------
def test_sample_deterministico_e_registro():
    dist = {'check': 0.5, 'bet': 0.5}
    a1, r1 = cp.sample_action(dist, seed=7)
    a2, r2 = cp.sample_action(dist, seed=7)
    assert a1 == a2
    assert r1['seed'] == 7 and r1['action'] == a1
    assert abs(sum(r1['distribution'].values()) - 1.0) < 1e-9


def test_sampler_convergencia():
    dist = {'check': 0.3, 'bet': 0.7}
    n = 30000
    hits = sum(1 for i in range(n) if cp.sample_action(dist, seed=i)[0] == 'bet')
    assert abs(hits / n - 0.7) < 0.02


# ---------------- contrato decide_cbet_oop (base, sem overlay) ----------------
def test_decide_base_registra():
    r = cp.decide_cbet_oop(cp.TEX_AKQ_DRY, cp.C_SET, 50, seed=1)
    assert r['action'] == 'bet'
    assert r['texture'] == cp.TEX_AKQ_DRY and r['hand_class'] == cp.C_SET
    assert r['size_pct'] == 33
    assert abs(r['mdf_cap'] - 0.75) < 1e-9
    assert r['source'] == 'construcao'


def test_decide_air_checa():
    r = cp.decide_cbet_oop(cp.TEX_AKQ_DRY, cp.C_AIR, 50, seed=1)
    assert r['action'] == 'check'
    assert r['check_subtype'] == 'check_fold'
