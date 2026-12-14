"""Testes da fundação da POLÍTICA DE POTES MULTIWAY (sombra). ITEM1: §0 (fold conjunto/SPR),
§1 (5 regras como guardas), §2 (perfis de range por papel HRC), §3 (distribuições por papel/
rua) e primitivas (sampler/parse). Não toca o cérebro vivo. Tudo heuristica/construcao."""
import multiway_policy as mw


# ---------------- primitivas ----------------
def test_parse_combo():
    assert mw.parse_combo('AA') == ('A', 'A', False, True)
    assert mw.parse_combo('AKs') == ('A', 'K', True, False)
    assert mw.parse_combo('KQo') == ('K', 'Q', False, False)
    assert mw.parse_combo('A4s') == ('A', '4', True, False)   # normaliza hi/lo


def test_sample_deterministico_e_registro():
    dist = {'fold': 0.5, 'check': 0.0, 'call': 0.0, 'bet': 0.5, 'raise': 0.0}
    a1, r1 = mw.sample_action(dist, seed=7)
    a2, r2 = mw.sample_action(dist, seed=7)
    assert a1 == a2
    assert r1['seed'] == 7 and r1['action'] == a1
    assert abs(sum(r1['distribution'].values()) - 1.0) < 1e-9


def test_sampler_convergencia():
    # bet deve sair ~50% em 30k amostras (±0,02)
    dist = {'fold': 0.5, 'check': 0.0, 'call': 0.0, 'bet': 0.5, 'raise': 0.0}
    n = 30000
    hits = sum(1 for i in range(n) if mw.sample_action(dist, seed=i)[0] == 'bet')
    assert abs(hits / n - 0.5) < 0.02


# ---------------- §0 MATEMÁTICA ----------------
def test_joint_fold_produto():
    assert abs(mw.joint_fold([0.5, 0.5]) - 0.25) < 1e-9      # dois a 50% -> 25%
    assert abs(mw.joint_fold([0.60, 0.70]) - 0.42) < 1e-9    # ex. da spec
    assert mw.joint_fold([0.5]) == 0.5


def test_bluff_breakeven():
    assert abs(mw.bluff_breakeven(0.5) - (1.0 / 3.0)) < 1e-9  # meio pote -> 1/3
    assert abs(mw.bluff_breakeven(1.0) - 0.5) < 1e-9          # pote cheio -> 1/2
    assert abs(mw.bluff_breakeven(0.75) - 0.75 / 1.75) < 1e-9


def test_pure_bluff_quase_nunca_fecha_multiway():
    # dois folds de 50% (jf=0,25) vs breakeven de meio pote (0,333) -> NÃO fecha
    viavel, jf, be = mw.pure_bluff_viable([0.5, 0.5], 0.5)
    assert viavel is False
    assert abs(jf - 0.25) < 1e-9 and abs(be - 1.0 / 3.0) < 1e-9
    # um folder enorme (0,8) e um médio (0,6): jf=0,48 vs 0,333 -> fecha
    viavel2, _, _ = mw.pure_bluff_viable([0.8, 0.6], 0.5)
    assert viavel2 is True


def test_spr_cai_em_multiway():
    hu = 6.0
    mwpot = mw.inflated_flop_pot(hu)
    assert abs(mwpot - 9.0) < 1e-9                   # ~50% maior
    r = mw.multiway_spr(25, mwpot)                   # 25bb stack, pote ~9 -> SPR ~2,8
    assert r['commit_early'] is True
    assert 2.0 <= r['spr'] <= 3.0
    assert mw.multiway_spr(100, 9.0)['commit_early'] is False


# ---------------- §1 AS 5 REGRAS ----------------
def test_regra1_motivo():
    assert mw.bet_has_reason(mw.HAND_VALUE_STRONG) is True
    assert mw.bet_has_reason(mw.HAND_VALUE_TP) is True       # proteção
    assert mw.bet_has_reason(mw.HAND_DRAW_STRONG) is True
    assert mw.bet_has_reason(mw.HAND_VALUE_MED) is False
    assert mw.bet_has_reason(mw.HAND_AIR) is False


def test_regra2_semiblefe_sim_blefe_nao():
    assert mw.bluff_allowed(mw.HAND_DRAW_STRONG) is True     # semiblefe
    assert mw.bluff_allowed(mw.HAND_AIR) is False            # blefe puro não
    assert mw.bluff_allowed(mw.HAND_DRAW_WEAK) is False


def test_regra3_meio_aperta():
    assert mw.middle_tightens(mw.ROLE_CALLER_MIDDLE) is True
    assert mw.middle_tightens(mw.ROLE_CALLER_IP) is False


def test_regra4_tp_nao_e_nuts():
    assert mw.top_pair_is_not_nuts(mw.HAND_VALUE_TP) is True
    assert mw.top_pair_is_not_nuts(mw.HAND_VALUE_STRONG) is False


def test_regra5_sanduiche():
    assert mw.sandwich_continue(mw.HAND_VALUE_STRONG) is True
    assert mw.sandwich_continue(mw.HAND_DRAW_STRONG) is True
    assert mw.sandwich_continue(mw.HAND_VALUE_TP) is False               # TP sem IP fechando: não
    assert mw.sandwich_continue(mw.HAND_VALUE_TP, hero_ip_closing=True) is True
    assert mw.sandwich_continue(mw.HAND_VALUE_MED) is False


# ---------------- §2 PERFIS DE RANGE ----------------
def test_caller_capado_sem_aa_kk_ak():
    for c in ('AA', 'KK', 'AKs', 'AKo'):
        assert mw.in_role_range(mw.ROLE_CALLER_IP, c) is False
    # o cold caller TEM pares médios e conectores
    assert mw.in_role_range(mw.ROLE_CALLER_IP, '88') is True
    assert mw.in_role_range(mw.ROLE_CALLER_IP, 'JTs') is True


def test_bb_mais_largo():
    for c in ('72o', '33', 'A2s', 'KK'):
        assert mw.in_role_range(mw.ROLE_BB, c) is True


def test_opener_forte_alto():
    assert mw.in_role_range(mw.ROLE_OPENER, 'AA') is True
    assert mw.in_role_range(mw.ROLE_OPENER, 'AQs') is True
    assert mw.in_role_range(mw.ROLE_OPENER, '72o') is False       # fraco em baixo solto


def test_caller_sets_em_board_medio():
    # erro proibido §9: ignorar os sets do cold caller em board médio
    assert mw.caller_has_nuts_potential('88', mw.TEX_MEDIUM) is True
    assert mw.caller_has_nuts_potential('88', mw.TEX_ACE_HIGH) is False


# ---------------- §3 DISTRIBUIÇÕES ----------------
def _soma1(d):
    return abs(sum(d.values()) - 1.0) < 1e-9


def test_opener_cbet_alto_seco_maior_que_medio():
    hi = mw.opener_distribution(mw.STREET_FLOP, mw.TEX_HIGH_DRY, mw.HAND_VALUE_TP)
    med = mw.opener_distribution(mw.STREET_FLOP, mw.TEX_MEDIUM, mw.HAND_VALUE_TP)
    assert hi['bet'] > med['bet']                    # c-bet muito mais em alto/seco
    assert _soma1(hi) and _soma1(med)
    # freq de alto/seco na faixa 40-55% (mid ~0,475)
    assert 0.40 <= hi['bet'] <= 0.55


def test_opener_nao_blefa_ar():
    d = mw.opener_distribution(mw.STREET_FLOP, mw.TEX_HIGH_DRY, mw.HAND_AIR)
    assert d['bet'] == 0.0                            # não blefa sem equity (reg.2)


def test_opener_river_tp_raro():
    strong = mw.opener_distribution(mw.STREET_RIVER, mw.TEX_HIGH_DRY, mw.HAND_VALUE_STRONG)
    tp = mw.opener_distribution(mw.STREET_RIVER, mw.TEX_HIGH_DRY, mw.HAND_VALUE_TP)
    assert strong['bet'] > tp['bet']                  # valor forte aposta; TP não é nuts (reg.4)


def test_caller_ip_ataca_quando_checam():
    chk = mw.caller_ip_distribution(mw.STREET_FLOP, mw.HAND_VALUE_TP, everyone_checked=True)
    face = mw.caller_ip_distribution(mw.STREET_FLOP, mw.HAND_VALUE_TP, everyone_checked=False)
    assert chk['bet'] > 0.0 and face['bet'] == 0.0
    assert 0.33 <= chk['bet'] <= 0.50


def test_caller_middle_mais_apertado():
    # TP boa no meio -> fold (nem TP boa sem draw)
    d = mw.caller_middle_distribution(mw.STREET_FLOP, mw.HAND_VALUE_TP)
    assert d['fold'] == 1.0
    # valor forte continua
    s = mw.caller_middle_distribution(mw.STREET_FLOP, mw.HAND_VALUE_STRONG)
    assert s['fold'] == 0.0 and (s['raise'] + s['call']) == 1.0


def test_bb_check_alto_e_donk_so_board_baixo():
    # BB com ar em board alto: muito check, nada de donk
    air = mw.bb_distribution(mw.STREET_FLOP, mw.TEX_HIGH_DRY, mw.HAND_AIR)
    assert air['bet'] == 0.0
    # donk 33% só em baixo conectado com mão forte
    strong_low = mw.bb_distribution(mw.STREET_FLOP, mw.TEX_LOW_CONNECTED, mw.HAND_VALUE_STRONG)
    assert abs(strong_low['bet'] - 0.33) < 1e-9
    strong_hi = mw.bb_distribution(mw.STREET_FLOP, mw.TEX_HIGH_DRY, mw.HAND_VALUE_STRONG)
    assert strong_hi['bet'] == 0.0                    # não faz donk em board alto


def test_role_distribution_despacha():
    for role in mw.ROLES:
        d = mw.role_distribution(role, mw.STREET_FLOP, mw.HAND_VALUE_STRONG,
                                 texture=mw.TEX_LOW_CONNECTED, everyone_checked=True)
        assert _soma1(d)
