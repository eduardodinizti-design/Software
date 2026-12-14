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


# ---------------- bloco 2: MONOTONICIDADE dos splits de defesa ----------------
def test_continuation_freq_monotonicidade():
    # INVARIANTE (homolog. Camille): nenhuma classe mais fraca / posição pior pode continuar
    # MAIS que uma classe mais forte / posição melhor.
    # (a) monotônico em FORÇA, posição fixa
    for pos in mw.POSITION_ORDER:
        vals = [mw.continuation_freq(hc, pos) for hc in mw.HAND_STRENGTH_ORDER]
        assert vals == sorted(vals)
        assert all(0.0 <= v <= 1.0 for v in vals)
    # (b) monotônico em POSIÇÃO, classe fixa (meio <= oop <= ip)
    for hc in mw.HAND_STRENGTH_ORDER:
        vals = [mw.continuation_freq(hc, p) for p in mw.POSITION_ORDER]
        assert vals == sorted(vals)
    # (c) produto cruzado: a mais fraca na melhor posição não passa a mais forte na pior
    assert mw.continuation_freq(mw.HAND_AIR, mw.POS_IP) <= mw.continuation_freq(
        mw.HAND_VALUE_STRONG, mw.POS_MIDDLE)


def test_defense_split_respeita_monotonicidade_enfrentando_aposta():
    # ao enfrentar aposta, a continuação (1-fold) segue a ordem de força
    conts = []
    for hc in mw.HAND_STRENGTH_ORDER:
        d = mw._defense_split(0.0, hc, can_raise=True, facing_bet=True, position=mw.POS_OOP)
        conts.append(1.0 - d['fold'])
    assert conts == sorted(conts)


# ================= ITEM2 =================

# ---------------- §4 RAMOS ----------------
def test_vs_bb_donk_nao_blefa_raise():
    # ar folda (não ataca o donk como missed c-bet)
    assert mw.vs_bb_donk(mw.HAND_AIR, mw.TEX_LOW_CONNECTED)['fold'] == 1.0
    # topo faz raise, TP só call
    strong = mw.vs_bb_donk(mw.HAND_VALUE_STRONG, mw.TEX_LOW_CONNECTED)
    assert strong['raise'] > 0.0
    assert mw.vs_bb_donk(mw.HAND_VALUE_TP, mw.TEX_LOW_CONNECTED)['call'] == 1.0


def test_sanduiche_classe():
    assert mw.sandwich_class(mw.HAND_VALUE_STRONG) == mw.SANDWICH_CONTINUE
    assert mw.sandwich_class(mw.HAND_DRAW_STRONG) == mw.SANDWICH_CONTINUE
    assert mw.sandwich_class(mw.HAND_VALUE_TP) == mw.SANDWICH_FOLD
    assert mw.sandwich_class(mw.HAND_VALUE_TP, hero_ip_closing=True) == mw.SANDWICH_CONTINUE_THIN
    # no meio nem TP boa IP continua
    assert mw.sandwich_class(mw.HAND_VALUE_TP, hero_ip_closing=True, in_middle=True) == mw.SANDWICH_FOLD


def test_checkraise_mw_tp_folda_blefe_nunca():
    assert mw.vs_checkraise_mw(mw.HAND_VALUE_TP)['fold'] == 1.0          # TP folda
    assert mw.vs_checkraise_mw(mw.HAND_AIR)['fold'] == 1.0              # blefe nunca
    # 2P+ continua; combo draw com preço continua
    assert mw.vs_checkraise_mw(mw.HAND_VALUE_STRONG)['fold'] == 0.0
    assert mw.vs_checkraise_mw(mw.HAND_DRAW_STRONG, price_ok=True)['call'] == 1.0
    assert mw.vs_checkraise_mw(mw.HAND_DRAW_STRONG, price_ok=False)['fold'] == 1.0


def test_turn_apos_dois_calls_meio_desiste():
    assert mw.turn_after_two_calls(mw.HAND_VALUE_TP, in_middle=True)['check'] == 1.0
    assert mw.turn_after_two_calls(mw.HAND_VALUE_TP)['check'] == 1.0     # TP não é nuts (reg.4)
    assert mw.turn_after_two_calls(mw.HAND_VALUE_STRONG)['bet'] > 0.0


def test_overcall_vs_allin_bounty_disciplina():
    v = mw.overcall_vs_allin(mw.HAND_VALUE_STRONG, is_pko=True, third_can_enter_bigger=True)
    assert v['action'] == 'call' and v['bounty_discipline'] is True
    assert mw.overcall_vs_allin(mw.HAND_VALUE_MED)['action'] == 'fold'


# ---------------- §5 SIZES ----------------
def test_sizes_faixas_e_slider():
    assert mw.recommend_size(mw.SIZE_PROTECTION_THIN)['faixa'] == (0.25, 0.33)
    assert mw.recommend_size(mw.SIZE_PROTECTION_THIN)['slider'] == '1/3'
    rv = mw.recommend_size(mw.SIZE_RIVER_VALUE)
    assert rv['faixa'] == (0.66, 1.00)
    assert rv['slider'] in ('2/3', 'pot')
    vd = mw.recommend_size(mw.SIZE_VALUE_DRAWS)
    assert 0.50 <= vd['mid'] <= 0.75


# ---------------- §6 SITUAÇÕES ----------------
def test_situacoes_a_e():
    a = mw.situation_profile('A')
    assert a['hero_middle'] == 'EP' and a['beneficiado'] == 'BTN'
    d = mw.situation_profile('D')
    assert 0.45 <= d['co_cbet_high_dry'] <= 0.55
    e = mw.situation_profile('E')
    assert e['tp_is_value'] is True and 0.33 <= e['bet_freq'] <= 0.50


# ---------------- §7 TORNEIO ----------------
def test_torneio_curto_commit():
    r = mw.tournament_short_commit(20, mw.HAND_VALUE_TP)
    assert r['commit'] is True
    assert mw.tournament_short_commit(20, mw.HAND_DRAW_WEAK)['decide_flop'] is True
    assert mw.tournament_short_commit(100, mw.HAND_VALUE_TP)['commit'] is False


def test_icm_prefere_check_call():
    assert mw.icm_prefers_check_call(mw.HAND_VALUE_TP) is True
    assert mw.icm_prefers_check_call(mw.HAND_VALUE_STRONG) is False
    assert mw.icm_prefers_check_call(mw.HAND_DRAW_STRONG, in_middle=True) is True


def test_pko_overcall_guard():
    g = mw.pko_overcall_guard(third_can_enter_bigger=True)
    assert g['pay_for_bounty_only'] is False


# ================= ITEM3 =================

def _dist_bet(f):
    return {'fold': 0.0, 'check': 1.0 - f, 'call': 0.0, 'bet': f, 'raise': 0.0}


# ---------------- §8 OVERLAY: STATION ----------------
def test_station_mata_blefe_valor_engrossa():
    base = _dist_bet(0.5)
    # blefe puro vs station: agressão morre, vira check
    d, meta = mw.apply_field_overlay(base, [mw.PROFILE_STATION], combo_is_bluff=True)
    assert d['bet'] == 0.0 and d['raise'] == 0.0
    assert d['check'] > 0.0
    # valor vs station: distribuição mantida mas valor engrossa (flag de size)
    d2, meta2 = mw.apply_field_overlay(base, [mw.PROFILE_STATION], hero_is_value=True)
    assert meta2['value_thicken'] is True
    assert abs(d2['bet'] - 0.5) < 1e-9


def test_um_station_mata_semiblefe_dois_vira_valor():
    base = _dist_bet(0.5)
    one, m1 = mw.apply_field_overlay(base, [mw.PROFILE_STATION], is_semibluff=True)
    assert one['bet'] == 0.0                              # 1 station: semiblefe-de-blefe morre
    assert m1['semibluff_becomes_value'] is False
    two, m2 = mw.apply_field_overlay(base, [mw.PROFILE_STATION, mw.PROFILE_STATION],
                                     is_semibluff=True)
    assert m2['semibluff_becomes_value'] is True          # 2 stations: vira valor puro
    assert abs(two['bet'] - 0.5) < 1e-9                    # mantém a aposta (como valor)


# ---------------- §8 OVERLAY: MANÍACO (bloco i: magnitude neutra + regra dura) ----------------
def test_maniaco_blefe_morto_e_magnitude_neutra():
    base = _dist_bet(0.4)
    d, meta = mw.apply_field_overlay(base, [mw.PROFILE_MANIAC], combo_is_bluff=True)
    assert d['bet'] == 0.0                                # REGRA DURA: blefe segue morto
    # valor defende mais largo = MAGNITUDE CONTÍNUA -> NEUTRA (efeito 0) + LOG PENDENTE-S0
    face = {'fold': 0.6, 'check': 0.0, 'call': 0.4, 'bet': 0.0, 'raise': 0.0}
    d2, m2 = mw.apply_field_overlay(face, [mw.PROFILE_MANIAC], hero_is_value=True)
    assert abs(d2['call'] - 0.4) < 1e-9 and abs(d2['fold'] - 0.6) < 1e-9   # efeito ZERO
    assert m2['value_defends_wider'] is True              # sinal direcional mantido
    logs = [p for p in m2['pending_s0'] if p['knob'] == 'maniac_value_defends_wider']
    assert logs and logs[0]['applied'] == 0.0 and logs[0]['status'] == 'PENDENTE-S0'
    assert logs[0]['would_move_fold_to_call'] > 0.0


# ---------------- §8 OVERLAY: NIT NO MEIO (bloco i) ----------------
def test_nit_no_meio_magnitude_neutra_e_monstro_duro():
    base = _dist_bet(0.3)
    # nit no meio que NÃO continua: boost = MAGNITUDE CONTÍNUA -> NEUTRA (efeito 0) + LOG
    up, m_up = mw.apply_field_overlay(base, [mw.PROFILE_NIT], hero_is_value=True,
                                      nit_in_middle=True, nit_continues=False)
    assert abs(up['bet'] - 0.3) < 1e-9                    # efeito ZERO
    logs = [p for p in m_up['pending_s0'] if p['knob'] == 'nit_sandwich_boost']
    assert logs and logs[0]['applied'] == 0.0 and logs[0]['would_move_check_to_bet'] > 0.0
    # nit que CONTINUA no meio = monstro: REGRA DURA -> aperta (mata agressão não-forte)
    tight, _ = mw.apply_field_overlay(base, [mw.PROFILE_NIT], hero_is_value=False,
                                      nit_in_middle=True, nit_continues=True)
    assert tight['bet'] == 0.0


# ---------------- §8 OVERLAY: AMIGO ----------------
def test_amigo_suprema_anticolisao():
    base = _dist_bet(0.5)
    d, _ = mw.apply_field_overlay(base, [mw.PROFILE_FRIEND], combo_is_bluff=True, suprema=True)
    assert d['bet'] == 0.0 and d['raise'] == 0.0          # não ataca o amigo com blefe


# ---------------- bloco 3: UNKNOWN de DOIS EIXOS ----------------
def test_unknown_dois_eixos():
    base = _dist_bet(0.5)
    # eixo do BLEFE: unknown = station -> blefe puro OFF (agressão zerada)
    db, mb = mw.apply_field_overlay(base, [mw.PROFILE_UNKNOWN], combo_is_bluff=True)
    assert db['bet'] == 0.0 and db['raise'] == 0.0
    assert mb['unknown_bluff_axis_off'] is True
    # eixo do VALOR: unknown = base -> NO-OP (joga normal, sem value_thicken)
    dv, mv = mw.apply_field_overlay(base, [mw.PROFILE_UNKNOWN], hero_is_value=True)
    assert abs(dv['bet'] - 0.5) < 1e-9
    assert mv['value_thicken'] is False                   # base, não station no valor
    assert mv['unknown_bluff_axis_off'] is False


def test_unknown_valor_difere_de_station():
    base = _dist_bet(0.5)
    # station marca value_thicken; unknown (valor=base) NÃO
    _, m_station = mw.apply_field_overlay(base, [mw.PROFILE_STATION], hero_is_value=True)
    _, m_unknown = mw.apply_field_overlay(base, [mw.PROFILE_UNKNOWN], hero_is_value=True)
    assert m_station['value_thicken'] is True
    assert m_unknown['value_thicken'] is False


# ---------------- §0/§8: blefe puro só se produto dos folds >= breakeven ----------------
def test_blefe_puro_so_se_produto_folds_fecha():
    # dois stations ~ folds ~0 -> produto << breakeven -> blefe inviável
    viavel, _, _ = mw.pure_bluff_viable([0.05, 0.05], 0.5)
    assert viavel is False
    # e o overlay confirma matando a agressão de blefe
    d, _ = mw.apply_field_overlay(_dist_bet(0.5), [mw.PROFILE_STATION, mw.PROFILE_STATION],
                                  combo_is_bluff=True)
    assert d['bet'] == 0.0


# ---------------- ICM (bloco i: rampa neutra + log) ----------------
def test_icm_rampa_neutra_com_log():
    bluff = _dist_bet(0.4)
    # NEUTRO: a dist NÃO muda (rampa sem número homologado)
    b = mw.apply_icm_discount(bluff, 0.25, combo_is_bluff=True)
    assert abs(b['bet'] - 0.4) < 1e-9
    # mas o corte PRETENDIDO é logado quando se passa um sink
    log = []
    mw.apply_icm_discount(bluff, 0.25, combo_is_bluff=True, log=log)
    assert log and log[0]['knob'] == 'icm_ramp' and log[0]['applied'] == 0.0
    assert log[0]['status'] == 'PENDENTE-S0' and log[0]['would_cut_aggression'] > 0.0
    # discount 0 não loga nada
    log2 = []
    mw.apply_icm_discount(bluff, 0.0, combo_is_bluff=True, log=log2)
    assert log2 == []


# ---------------- §9 ERROS PROIBIDOS ----------------
def test_erros_proibidos_guardas():
    assert mw.err_auto_cbet_hu(is_multiway=True, bet_at_hu_freq=True) is True
    assert mw.err_tp_weak_kicker_three_streets(mw.HAND_VALUE_TP, 3) is True
    assert mw.err_call_sandwich_weak(mw.HAND_DRAW_WEAK, in_sandwich=True) is True
    assert mw.err_bluff_river_vs_two(n_opponents=2, is_bluff=True, street=mw.STREET_RIVER) is True
    assert mw.err_donk_to_see(is_donk=True, hand_class=mw.HAND_VALUE_TP) is True
    # não dispara quando legítimo
    assert mw.err_bluff_river_vs_two(n_opponents=1, is_bluff=True, street=mw.STREET_RIVER) is False
    assert mw.err_donk_to_see(is_donk=True, hand_class=mw.HAND_VALUE_STRONG) is False


def test_forbidden_errors_varre():
    ctx = dict(is_multiway=True, bet_at_hu_freq=True, hand_class=mw.HAND_VALUE_TP,
               streets_bet=3, in_sandwich=True, n_opponents=2, is_bluff=True,
               street=mw.STREET_RIVER, combo='88', texture=mw.TEX_MEDIUM, barreling_big=True,
               is_donk=False)
    errs = mw.forbidden_errors(ctx)
    for code in ('auto_cbet_hu', 'tp_weak_kicker_3streets', 'bluff_river_vs_two',
                 'ignore_caller_sets_medium'):
        assert code in errs


# ---------------- §9 CONTRATO decide_multiway ----------------
def test_decide_multiway_registro_e_sombra():
    r = mw.decide_multiway(mw.ROLE_OPENER, mw.STREET_FLOP, mw.HAND_VALUE_STRONG,
                           texture=mw.TEX_HIGH_DRY, combo='AA', seed=1,
                           villain_profiles=[mw.PROFILE_REG], hero_is_value=True)
    assert r['action'] in mw.ACTIONS
    assert r['source'] == 'heuristica'
    assert abs(sum(r['distribution'].values()) - 1.0) < 1e-9
    assert 'meta' in r and 'errors' in r


def test_decide_multiway_station_mata_blefe():
    r = mw.decide_multiway(mw.ROLE_OPENER, mw.STREET_FLOP, mw.HAND_DRAW_STRONG,
                           texture=mw.TEX_HIGH_DRY, combo='A4s', seed=2,
                           villain_profiles=[mw.PROFILE_STATION, mw.PROFILE_STATION],
                           combo_is_bluff=True)
    assert r['distribution']['bet'] == 0.0


def test_decide_multiway_icm_log_pendente_s0():
    # ICM neutro no contrato: não muda a dist, mas registra o pendente-S0 em meta
    r = mw.decide_multiway(mw.ROLE_OPENER, mw.STREET_FLOP, mw.HAND_VALUE_STRONG,
                           texture=mw.TEX_HIGH_DRY, combo='AA', seed=1,
                           villain_profiles=[mw.PROFILE_REG], combo_is_bluff=True,
                           icm_discount=0.5)
    icm = [p for p in r['meta']['pending_s0'] if p['knob'] == 'icm_ramp']
    assert icm and icm[0]['applied'] == 0.0 and icm[0]['status'] == 'PENDENTE-S0'


# ---------------- convergência do sampler sobre dist pós-overlay ----------------
def test_sampler_convergencia_pos_overlay():
    base = _dist_bet(0.6)
    d, _ = mw.apply_field_overlay(base, [mw.PROFILE_REG], hero_is_value=True)
    n = 30000
    hits = sum(1 for i in range(n) if mw.sample_action(d, seed=i)[0] == 'bet')
    assert abs(hits / n - d['bet']) < 0.02
