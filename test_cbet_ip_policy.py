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


# ---------------- §7 OVERLAY DO FIELD ----------------
def test_overlay_station_corta_blefe_de_ar():
    base = cp.class_distribution('air', 40)
    out = cp.apply_profile_overlay(base, cp.PROFILE_STATION,
                                   class_is_bluff=True, class_role='middle')
    assert out['small'] == 0.0 and out['big'] == 0.0
    assert abs(out['check'] - 1.0) < 1e-9
    assert cp.total_cbet(out) < cp.total_cbet(base)       # c-bet de ar cai


def test_overlay_nit_magnitude_neutra_com_log():
    # TRANSVERSAL (i): nit é MAGNITUDE -> efeito NEUTRO (zero), mas LOGA o pretendido (PENDENTE-S0)
    assert cp.NIT_BLUFF_EXPAND == 0.0
    base = cp.class_distribution('air', 40)
    log = {}
    nit = cp.apply_profile_overlay(base, cp.PROFILE_NIT, class_is_bluff=True,
                                   class_role='middle', texture_dry_high=True, log=log)
    for k in cp._ACTIONS:
        assert abs(nit[k] - base[k]) < 1e-9             # efeito ZERO
    assert log['overlay'] == 'nit_expand_bluff' and log['pending'] == 'S0'
    assert log['intended'] > 0.0                         # loga o que expandiria


def test_overlay_maniac_magnitude_neutra_mas_amplia_call_deterministico():
    # cbet: maniac é MAGNITUDE -> NEUTRO + log (PENDENTE-S0)
    assert cp.MANIAC_MID_TO_CHECK == 0.0
    base = cp.class_distribution('air', 40)
    log = {}
    man = cp.apply_profile_overlay(base, cp.PROFILE_MANIAC, class_is_bluff=True,
                                   class_role='middle', log=log)
    for k in cp._ACTIONS:
        assert abs(man[k] - base[k]) < 1e-9
    assert log['overlay'] == 'maniac_cut_bluff' and log['pending'] == 'S0'
    pm = cp.class_distribution('mid_pair', 40)
    log2 = {}
    man_pm = cp.apply_profile_overlay(pm, cp.PROFILE_MANIAC, class_is_bluff=False,
                                      class_role='middle', log=log2)
    for k in cp._ACTIONS:
        assert abs(man_pm[k] - pm[k]) < 1e-9             # meio NEUTRO
    assert log2['pending'] == 'S0'
    # amplia call vs check-raise = REGRA DETERMINÍSTICA (segue valendo)
    base_xr = cp.facing_checkraise('tp_weak_kicker', 40, board='dry', profile=cp.PROFILE_REG)
    man_xr = cp.facing_checkraise('tp_weak_kicker', 40, board='dry', profile=cp.PROFILE_MANIAC)
    assert base_xr['role'] == 'fold'
    assert man_xr['role'] == 'call_once' and man_xr['distribution']['call'] == 1.0


def test_overlay_unknown_eixo_blefe_station_eixo_valor_base():
    # TRANSVERSAL (iii): unknown corta o BLEFE (como station) e deixa o VALOR base
    base_bluff = cp.class_distribution('air', 40)
    unk_bluff = cp.apply_profile_overlay(base_bluff, cp.PROFILE_UNKNOWN,
                                         class_is_bluff=True, class_role='middle')
    assert unk_bluff['small'] == 0.0 and unk_bluff['big'] == 0.0     # blefe OFF
    base_val = cp.class_distribution('set', 40)
    unk_val = cp.apply_profile_overlay(base_val, cp.PROFILE_UNKNOWN,
                                       class_is_bluff=False, class_role='value')
    for k in cp._ACTIONS:
        assert abs(unk_val[k] - base_val[k]) < 1e-9     # valor base


def test_overlay_station_aperta_vs_checkraise():
    # station check-raise = valor puro -> call_once vira fold
    st = cp.facing_checkraise('tp_good_kicker', 40, board='wet', profile=cp.PROFILE_STATION)
    assert st['role'] == 'fold' and st['distribution']['fold'] == 1.0


def test_overlay_friend_sem_exploit():
    # friend = distribuição-base (nenhum delta); nao expande nem corta blefe
    base = cp.class_distribution('air', 40)
    fr = cp.apply_profile_overlay(base, cp.PROFILE_FRIEND, class_is_bluff=True,
                                  class_role='middle', texture_dry_high=True)
    assert abs(cp.total_cbet(fr) - cp.total_cbet(base)) < 1e-9
    for k in cp._ACTIONS:
        assert abs(fr[k] - base[k]) < 1e-9


def test_overlay_valor_noop():
    base = cp.class_distribution('set', 40)
    for prof in (cp.PROFILE_STATION, cp.PROFILE_NIT, cp.PROFILE_MANIAC, cp.PROFILE_BOT):
        out = cp.apply_profile_overlay(base, prof, class_is_bluff=False, class_role='value')
        for k in cp._ACTIONS:
            assert abs(out[k] - base[k]) < 1e-9, prof


# ---------------- §8 ICM (TRANSVERSAL i: rampa NEUTRA + log) ----------------
def test_icm_rampa_neutra_com_log_do_pretendido():
    assert cp.ICM_RAMP_ACTIVE is False
    bluff = {'check': 0.20, 'small': 0.30, 'big': 0.50}
    log = {}
    b = cp.apply_icm_discount(bluff, 0.25, class_is_bluff=True, log=log)
    # efeito ZERO: distribuição inalterada
    for k in cp._ACTIONS:
        assert abs(b[k] - bluff[k]) < 1e-9
    # LOGA o corte pretendido pela rampa (blefe primeiro): frac=0,5 em 0,80 de c-bet = 0,40
    assert log['icm'] == 'neutral_pending' and log['pending'] == 'S0'
    assert abs(log['frac'] - 0.5) < 1e-9
    assert abs(log['intended_cut'] - 0.40) < 1e-9
    # valor com discount baixo: frac pretendido 0 (2*0,25-1<0)
    log2 = {}
    cp.apply_icm_discount({'check': 0.0, 'small': 0.1, 'big': 0.9}, 0.25,
                          class_is_bluff=False, log=log2)
    assert log2['frac'] == 0.0


def test_icm_zero_noop():
    base = cp.class_distribution('air', 40)
    log = {}
    out = cp.apply_icm_discount(base, 0.0, class_is_bluff=True, log=log)
    for k in cp._ACTIONS:
        assert abs(out[k] - base[k]) < 1e-9
    assert log['icm'] == 'noop'


# ---------------- CONVERGÊNCIA DO SAMPLER ~30k ±0,02 ----------------
def test_sampler_convergencia_30k_distribuicao_real():
    # roda o contrato e confere a freq observada bate a distribuição-alvo (±0,02)
    dist = cp.class_distribution('mid_pair', 40)      # tem massa nas 3 ações
    n = 30000
    counts = {'check': 0, 'small': 0, 'big': 0}
    for i in range(n):
        a, _ = cp.sample_action(dist, seed=i)
        counts[a] += 1
    for k in cp._ACTIONS:
        assert abs(counts[k] / n - dist[k]) < 0.02, k


# ---------------- decide_cbet com overlay + ICM ----------------
def test_decide_com_perfil_station_corta_blefe():
    # station = regra DETERMINÍSTICA (segue cortando blefe de ar)
    reg = cp.decide_cbet('air', 40, profile=cp.PROFILE_REG, seed=0)
    st = cp.decide_cbet('air', 40, profile=cp.PROFILE_STATION, seed=0)
    assert cp.total_cbet(st['distribution']) < cp.total_cbet(reg['distribution'])
    assert st['profile'] == 'station'


def test_decide_com_icm_neutro_mas_loga():
    # TRANSVERSAL (i): ICM NEUTRO -> distribuição igual à base, mas o icm_log registra o pretendido
    base = cp.decide_cbet('air', 40, icm_discount=0.0, seed=0)
    icm = cp.decide_cbet('air', 40, icm_discount=0.5, seed=0)
    assert abs(cp.total_cbet(icm['distribution']) - cp.total_cbet(base['distribution'])) < 1e-9
    assert icm['icm_discount'] == 0.5
    assert icm['icm_log']['pending'] == 'S0'
    assert icm['icm_log']['intended_cut'] > 0.0


def test_verbatim_linha_099_normaliza_no_uso():
    # TRANSVERSAL (ii): gutshot = 23/17/59 = 0,99 fica VERBATIM na tabela; normaliza no uso
    raw = cp.CLASS_TABLE_40['gutshot']
    assert raw == dict(check=0.23, small=0.17, big=0.59)       # verbatim (soma 0,99)
    assert abs(sum(raw.values()) - 0.99) < 1e-9
    d = cp.class_distribution('gutshot', 40)
    assert abs(sum(d.values()) - 1.0) < 1e-9                   # normalizado no uso


# ================= COMPLEMENTO Camille — DECISÃO 1 (classe × textura empírica) =================
def test_cell_empirical_cobertura():
    # 56 células com cobertura empírica da base minerada
    assert len(cp.CBET_CELL_EMPIRICAL) == 56
    assert cp.cell_covered('tp_good_kicker', 'a_high') is True
    assert cp.cell_covered('set', 'monotone') is False      # sem cobertura -> fallback


def test_combined_usa_empirico_onde_coberto():
    d, src, n = cp.combined_distribution('tp_good_kicker', 'a_high', 40)
    assert src == 'guia_empirico' and n == 5
    assert abs(sum(d.values()) - 1.0) < 1e-9
    # bate o empírico minerado (small domina em A-alto p/ TP bom)
    assert d['small'] > d['big'] and d['check'] == 0.0


def test_combined_fallback_5050_onde_nao_coberto():
    d, src, n = cp.combined_distribution('set', 'monotone', 40)
    assert src == 'fallback_5050' and n == 0
    cl = cp.class_distribution('set', 40)
    tx = cp.texture_distribution('monotone', 40)
    for k in cp._ACTIONS:
        assert abs(d[k] - (0.5 * cl[k] + 0.5 * tx[k]) / (sum(0.5*cl[j]+0.5*tx[j] for j in cp._ACTIONS))) < 1e-6


def test_combined_sem_textura_usa_classe():
    d, src, n = cp.combined_distribution('air', None, 40)
    assert n is None
    base = cp.class_distribution('air', 40)
    for k in cp._ACTIONS:
        assert abs(d[k] - base[k]) < 1e-9


def test_decide_registra_cell_source_e_logs():
    r = cp.decide_cbet('tp_good_kicker', 40, texture='a_high', seed=1)
    assert r['cell_source'] == 'guia_empirico' and r['cell_n'] == 5
    assert 'overlay_log' in r and 'icm_log' in r
    r2 = cp.decide_cbet('set', 40, texture='monotone', seed=1)
    assert r2['cell_source'] == 'fallback_5050'


# ================= COMPLEMENTO Camille — DECISÃO 2 (25bb por classe empírico) =================
def test_25bb_empirico_substitui_coluna():
    # classe coberta: a coluna 25bb agora é o empírico (nao o transform big->small)
    assert cp.stack25_source('tp_good_kicker') == ('guia_empirico', 6)
    d25 = cp.class_distribution('tp_good_kicker', 25)
    emp = cp.CBET_25_EMPIRICAL['tp_good_kicker']
    tot = sum(emp[k] for k in cp._ACTIONS)
    for k in cp._ACTIONS:
        assert abs(d25[k] - emp[k] / tot) < 1e-6


def test_25bb_classe_sem_cobertura_usa_transform():
    # two_pair/flush_draw/mid_pair_draw sem cobertura -> fallback transform (nao empírico)
    for cls in ('two_pair', 'flush_draw', 'mid_pair_draw'):
        assert cp.stack25_source(cls) == ('construcao_transform', 0)
    # transform big->small preserva a c-bet total da classe a 25bb
    base40 = cp.class_distribution('two_pair', 40)
    d25 = cp.class_distribution('two_pair', 25)
    assert d25['small'] >= base40['small']       # big migrou p/ small


def test_25bb_cobertura_contagem():
    covered = [c for c in cp.CLASS_TABLE_40 if cp.stack25_source(c)[0] == 'guia_empirico']
    assert len(covered) == 12


# ================= COMPLEMENTO Camille — DECISÃO 3 (100bb) =================
def test_100bb_size_grande_75_ratificado():
    assert cp.SIZE_PCT_BY_STACK[100]['big'] == 75
    assert cp.size_pct(100, 'big') == 75


def test_100bb_meio_check_placeholder_mantido():
    # placeholder de construção mantido e marcado (nao ratificado), efeito segue presente
    assert cp.MID_TO_CHECK_100 == 0.30
    pm40 = cp.class_distribution('mid_pair', 40)
    pm100 = cp.class_distribution('mid_pair', 100)
    assert pm100['check'] > pm40['check']
