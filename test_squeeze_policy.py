"""Prova da FUNDAÇÃO do squeeze v3 (política em frequência). Offline/pura: valida a
tabela-mãe + interpolação, o overlay do field (§5), o desconto de ICM (§8.4), o amostrador
determinístico + convergência (§8.3), os exemplos resolvidos (§4) e os papéis de combo (§2).
NÃO toca o cérebro vivo (o módulo é sombra).
"""
import squeeze_policy as sq


def test_tabela_mae_total_squeeze_bate_com_spec():
    # CO abre, BTN paga -> BB: total squeeze 20bb = 13,0% ; 100bb = 10,7%
    d20 = sq.interpolate_distribution(('CO', 'BTN', 'BB'), 20)
    assert abs(sq.total_squeeze(d20) - 0.130) < 1e-9
    d100 = sq.interpolate_distribution(('CO', 'BTN', 'BB'), 100)
    assert abs(sq.total_squeeze(d100) - 0.107) < 1e-9
    # vs UTG é ~metade do vs CO no mesmo stack (leitura (b) da spec)
    utg20 = sq.interpolate_distribution(('UTG', 'BTN', 'BB'), 20)
    assert sq.total_squeeze(utg20) < sq.total_squeeze(d20)


def test_interpolacao_por_stack():
    # 25bb = meio do caminho entre 20 e 30 (CO/BTN/BB: sized 0.030 -> 0.046)
    d25 = sq.interpolate_distribution(('CO', 'BTN', 'BB'), 25)
    assert abs(d25['sized'] - 0.038) < 1e-6
    # clamp: <=20 usa 20, >=100 usa 100
    assert sq.interpolate_distribution(('CO', 'BTN', 'BB'), 12) == \
        sq.interpolate_distribution(('CO', 'BTN', 'BB'), 20)
    assert sq.interpolate_distribution(('CO', 'BTN', 'BB'), 250) == \
        sq.interpolate_distribution(('CO', 'BTN', 'BB'), 100)


def test_spot_sem_solve_levanta():
    import pytest
    with pytest.raises(KeyError):
        sq.interpolate_distribution(('MP', 'CO', 'BB'), 40)


def test_overlay_field_zera_blefe_vs_station():
    base = dict(fold=0.70, call=0.0, sized=0.10, all_in=0.20)
    # combo de BLEFE (A4s) vs station -> squeeze migra (sem call -> vai p/ fold)
    out = sq.apply_field_overlay(base, sq.FIELD_STATION, combo_is_bluff=True, call_available=False)
    assert out['sized'] == 0.0 and out['all_in'] == 0.0
    assert abs(out['fold'] - 1.0) < 1e-9
    # mesmo blefe vs FOLDER (solve integral) -> inalterado (normalizado)
    keep = sq.apply_field_overlay(base, sq.FIELD_SOLVE, combo_is_bluff=True)
    assert abs(sq.total_squeeze(keep) - 0.30) < 1e-9
    # combo de VALOR vs station -> no-op (núcleo não muda)
    val = sq.apply_field_overlay(base, sq.FIELD_STATION, combo_is_bluff=False)
    assert abs(sq.total_squeeze(val) - 0.30) < 1e-9


def test_icm_encolhe_nunca_cresce():
    base = dict(fold=0.50, call=0.20, sized=0.10, all_in=0.20)
    full = sq.total_squeeze(base)
    out = sq.apply_icm_discount(base, 0.5)
    assert sq.total_squeeze(out) < full                       # encolheu
    zero = sq.apply_icm_discount(base, 1.0)
    assert sq.total_squeeze(zero) < 1e-9                       # discount=1 zera o squeeze
    same = sq.apply_icm_discount(base, 0.0)
    assert abs(sq.total_squeeze(same) - full) < 1e-9           # discount=0 não mexe


def test_amostrador_deterministico_e_converge():
    # determinismo por semente
    dist = dict(fold=0.25, call=0.25, sized=0.25, all_in=0.25)
    a1, _ = sq.sample_action(dist, seed=42)
    a2, _ = sq.sample_action(dist, seed=42)
    assert a1 == a2
    # §8.3 convergência: frequência realizada ~ política (tolerância estatística)
    dist = dict(fold=0.53, call=0.36, sized=0.107, all_in=0.0)
    N = 30000
    from collections import Counter
    c = Counter(sq.sample_action(dist, seed=i)[0] for i in range(N))
    assert abs(c['fold'] / N - 0.53) < 0.02
    assert abs(c['call'] / N - 0.36) < 0.02
    assert abs(c['sized'] / N - 0.107) < 0.02


def test_exemplos_resolvidos_sao_solve():
    # §4: 20bb CO/BTN->BB A4s = all-in 69% / call 31% (resto fold=0)
    r = sq.decide('CO', 'BTN', 'BB', 20, 'A4s', seed=1)
    assert r['source'] == 'solve'
    d = r['distribution']
    assert abs(d['all_in'] - 0.69) < 1e-9 and abs(d['call'] - 0.31) < 1e-9
    # §4: 30bb UTG/HJ->BB AQo = squeeze(sized) 65% / call 26% / fold 9%
    r2 = sq.decide('UTG', 'HJ', 'BB', 30, 'AQo', seed=1)
    assert r2['source'] == 'solve'
    assert abs(r2['distribution']['sized'] - 0.65) < 1e-9
    assert abs(r2['distribution']['fold'] - 0.09) < 1e-9


def test_decide_spot_agregado_marca_construcao():
    # combo sem exemplo resolvido no spot da tabela-mãe -> distribuição agregada + construcao
    r = sq.decide('CO', 'BTN', 'BB', 40, 'KQs', seed=7)
    assert r['source'] == 'construcao'
    assert r['role'] == 'value'               # KQs é núcleo
    assert r['action'] in sq._COLS


def test_papeis_de_combo():
    assert sq.combo_is_bluff('A4s') and sq.combo_is_bluff('A5s')
    assert not sq.combo_is_bluff('AKs')
    # núcleo de valor curto (<=35): 55+ , AJo+, ATs+, KQs
    assert sq.combo_role(20, '55') == 'value'
    assert sq.combo_role(20, 'AJo') == 'value'
    assert sq.combo_role(20, 'ATs') == 'value'
    assert sq.combo_role(20, 'KQs') == 'value'
    assert sq.combo_role(20, '44') is None            # abaixo do 55 no núcleo curto padrão
    # deep (>=60): 77+ par, AQo+, AJs+, broadways suited
    assert sq.combo_role(100, '77') == 'value'
    assert sq.combo_role(100, 'AJs') == 'value'
    assert sq.combo_role(100, 'QTs') == 'value'
    # lixo nunca é núcleo; QTo (a mão do Eduardo) não mora no squeeze por construção
    assert sq.combo_role(100, '72o') is None
    assert sq.combo_role(100, 'QTo') is None
    assert sq.combo_role(40, 'QJo') is None


def test_size_base_jogo_real():
    assert sq.ip_base_mult('BTN') == 3        # IP
    assert sq.ip_base_mult('BB') == 4         # OOP
    assert sq.ip_base_mult('SB') == 4


# ===== COMPLEMENTO v3 — blocos A/B/C =====

def test_bloco_a_matematica():
    # A.1 breakeven do fold CONJUNTO: size 11, hero já tem 1 (BB), morto 5,9 -> ~0,63
    be = sq.squeeze_bluff_breakeven(11, 1, sq.dead_money_bb(2.2, 2.2, 1.5))
    assert abs(be - 0.629) < 0.01
    assert abs(sq.joint_fold(0.60, 0.70) - 0.42) < 1e-9
    # A.2 lei do comprometimento: usa o stack MAIS CURTO entre quem pode aumentar
    assert sq.squeeze_commitment_is_jam(9.0, [40, 20]) is True     # 9 >= 40% de 20
    assert sq.squeeze_commitment_is_jam(7.0, [40, 20]) is False    # 7 < 8
    assert abs(sq.price_to_continue(10, 20) - (10 / 30)) < 1e-9


def test_bloco_b_enfrentar_4bet_jam():
    assert sq.squeeze_continuation('A4s', 40, raiser=sq.RAISER_OPENER_4BET) == dict(fold=1.0)
    assert sq.squeeze_continuation('AA', 40, raiser=sq.RAISER_OPENER_4BET).get('fold', 0.0) == 0.0
    # valor médio continua MAIS LARGO vs jam do caller (range capado) que vs 4bet do opener
    mid_vs_jam = sq.squeeze_continuation('99', 40, raiser=sq.RAISER_CALLER_JAM)
    mid_vs_4b = sq.squeeze_continuation('99', 40, raiser=sq.RAISER_OPENER_4BET)
    cont = lambda d: d.get('all_in', 0.0) + d.get('call', 0.0)
    assert cont(mid_vs_jam) > cont(mid_vs_4b)


def test_bloco_c_overlay_2_lados():
    base = dict(fold=0.70, call=0.0, sized=0.10, all_in=0.20)   # combo de blefe (A4s)
    PR = sq
    # reg/reg -> base (blefe mantém)
    reg = sq.apply_squeeze_overlay(base, opener_profile=PR.PROFILE_REG,
                                   caller_profile=PR.PROFILE_REG, combo='A4s')
    assert abs(sq.total_squeeze(reg) - 0.30) < 1e-9
    # caller station -> blefe ZERA
    stn = sq.apply_squeeze_overlay(base, opener_profile=PR.PROFILE_REG,
                                   caller_profile=PR.PROFILE_STATION, combo='A4s')
    assert sq.total_squeeze(stn) < 1e-9
    # bot opener overfolder -> magnitude NEUTRA (== reg) mas o efeito pendente é LOGADO (S0)
    sq.OVERLAY_EFFECT_LOG.clear()
    bot = sq.apply_squeeze_overlay(base, opener_profile=PR.PROFILE_BOT,
                                   caller_profile=PR.PROFILE_REG, combo='A4s')
    assert abs(sq.total_squeeze(bot) - sq.total_squeeze(reg)) < 1e-9
    assert any(e['kind'] == 'bot_overfolder_expand' and e['boost_neutral'] == 0.0
               and e['boost_pending'] > 0 for e in sq.OVERLAY_EFFECT_LOG)
    # maníaco opener -> magnitude NEUTRA (== reg) + log do corte pendente
    sq.OVERLAY_EFFECT_LOG.clear()
    man = sq.apply_squeeze_overlay(base, opener_profile=PR.PROFILE_MANIAC,
                                   caller_profile=PR.PROFILE_REG, combo='A4s')
    assert abs(sq.total_squeeze(man) - sq.total_squeeze(reg)) < 1e-9
    assert any(e['kind'] == 'maniac_bluff_cut' and e['cut_neutral'] == 0.0
               and e['cut_pending'] > 0 for e in sq.OVERLAY_EFFECT_LOG)
    # 🔴 amigo/NVT na Suprema -> NÃO existe squeeze (nem p/ valor)
    val = dict(fold=0.40, call=0.20, sized=0.20, all_in=0.20)
    fr = sq.apply_squeeze_overlay(val, opener_profile=PR.PROFILE_FRIEND,
                                  caller_profile=PR.PROFILE_REG, combo='AKs', suprema=True)
    assert sq.total_squeeze(fr) < 1e-9


def test_bloco_c_icm_corta_blefe_primeiro():
    d = dict(fold=0.70, call=0.0, sized=0.10, all_in=0.20)
    # magnitude NEUTRA (ICM_BLUFF_MULT=1.0): o blefe corta na MESMA taxa do valor...
    sq.OVERLAY_EFFECT_LOG.clear()
    bluff = sq.apply_icm_discount(d, 0.5, combo_is_bluff=True)
    val = sq.apply_icm_discount(d, 0.5, combo_is_bluff=False)
    assert abs(sq.total_squeeze(bluff) - sq.total_squeeze(val)) < 1e-9
    assert abs(sq.total_squeeze(val) - 0.15) < 1e-9
    # ...mas o viés blefe-primeiro (mult PENDENTE 2x) é LOGADO p/ a S0, não aplicado
    assert any(e['kind'] == 'icm_bluff_first' and e['f_pending'] > e['f_neutral']
               for e in sq.OVERLAY_EFFECT_LOG)


def test_unknown_dois_eixos():
    # UNKNOWN (Lei do Field portada): no eixo do BLEFE = station -> blefe OFF vs desconhecido
    base_bluff = dict(fold=0.70, call=0.0, sized=0.10, all_in=0.20)
    unk_op = sq.apply_squeeze_overlay(base_bluff, opener_profile=sq.PROFILE_UNKNOWN,
                                      caller_profile=sq.PROFILE_REG, combo='A4s')
    assert sq.total_squeeze(unk_op) < 1e-9
    unk_ca = sq.apply_squeeze_overlay(base_bluff, opener_profile=sq.PROFILE_REG,
                                      caller_profile=sq.PROFILE_UNKNOWN, combo='A4s')
    assert sq.total_squeeze(unk_ca) < 1e-9
    # ...mas no eixo do VALOR = base (não zera nada)
    base_val = dict(fold=0.40, call=0.20, sized=0.20, all_in=0.20)
    unk_val = sq.apply_squeeze_overlay(base_val, opener_profile=sq.PROFILE_UNKNOWN,
                                       caller_profile=sq.PROFILE_UNKNOWN, combo='AKs')
    assert abs(sq.total_squeeze(unk_val) - 0.40) < 1e-9


def test_decide_com_perfis():
    # decide roteando pelo overlay de 2 lados; registra os perfis
    r = sq.decide('CO', 'BTN', 'BB', 40, 'A4s', opener_profile=sq.PROFILE_STATION,
                  caller_profile=sq.PROFILE_STATION, seed=3)
    assert r['opener_profile'] == 'station'
    assert r['distribution']['sized'] == 0.0 and r['distribution']['all_in'] == 0.0
