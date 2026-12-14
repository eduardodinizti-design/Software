"""Testes da FUNDAÇÃO das linhas de turn/river (sombra). ITEM1 cobre §0 (preço/MDF/saúde/WWSF),
primitivas (sampler determinístico + convergência), desconto do limite da árvore, §1 float,
§2 bet vs missed c-bet, §3 probe, §4 delayed c-bet. Offline/puro — NÃO toca o cérebro vivo.
"""
import turn_river_lines as trl


# ---------------- primitivas ----------------
def test_sampler_deterministico_e_registro():
    dist = {'bet_small': 0.5, 'check': 0.5}
    a1, r1 = trl.sample_action(dist, seed=7)
    a2, _ = trl.sample_action(dist, seed=7)
    assert a1 == a2
    assert r1['seed'] == 7 and r1['action'] == a1
    assert abs(sum(r1['distribution'].values()) - 1.0) < 1e-9


def test_sampler_convergencia_30k():
    # §10: convergência ~30k ±0,02
    dist = {'bet_small': 0.80, 'check': 0.20}
    n = 30000
    hits = sum(1 for i in range(n) if trl.sample_action(dist, seed=i)[0] == 'bet_small')
    assert abs(hits / n - 0.80) < 0.02


def test_normalize_soma_1():
    out = trl._normalize({'bet_small': 2.0, 'check': 2.0})
    assert abs(sum(out.values()) - 1.0) < 1e-9
    assert abs(out['bet_small'] - 0.5) < 1e-9


# ---------------- §0 preço / MDF / saúde ----------------
def test_preco_ancoras_guia():
    # vs 33% -> 20%; vs 66% -> 28%; vs 75% -> 30% (âncoras exatas da spec)
    assert abs(trl.equity_to_call(33) - 0.20) < 0.01
    assert abs(trl.equity_to_call(66) - 0.28) < 0.01
    assert abs(trl.equity_to_call(75) - 0.30) < 1e-9


def test_mdf_teto():
    # vs 75% no river a defesa teórica é 57% (§8 regra 4)
    assert abs(trl.mdf(75) - 0.5714) < 0.001
    assert trl.mdf(100) == 0.5
    assert trl.HEALTH_RANGES['source'] == 'guia'


def test_wwsf_pressure():
    assert trl.wwsf_pressure('float') == 1
    assert trl.wwsf_pressure('probe') == 1
    assert trl.wwsf_pressure('third_barrel_vs_caller') == -1
    assert trl.wwsf_pressure('cbet_air_bad_board') == -1
    assert trl.wwsf_pressure('xyz') == 0


# ---------------- limite da árvore ----------------
def test_desconto_limite_arvore():
    base = {'bet_small': 1.0, 'check': 0.0}
    out = trl.apply_tree_limit_discount(base, 0.5)
    # metade da massa de aposta migra p/ check
    assert abs(out['bet_small'] - 0.5) < 1e-9
    assert abs(out['check'] - 0.5) < 1e-9
    # factor 0 = no-op
    same = trl.apply_tree_limit_discount(base, 0.0)
    assert same['bet_small'] == 1.0


# ---------------- §1 FLOAT ----------------
def test_float_flop_ip_board_ideal():
    # IP, board alto/seco + overcard -> float padrão (call domina)
    d = trl.float_flop(True, board_high=True, board_dry=True, has_overcard=True)
    assert d['call'] > d['fold']
    # IP sem razão nenhuma -> quase sempre fold
    d2 = trl.float_flop(True)
    assert d2['fold'] > 0.8


def test_float_flop_oop_so_vs_desistente():
    # OOP com backdoor mas vilão NÃO desiste -> fold domina
    d = trl.float_flop(False, has_backdoor=True, villain_gives_up_turn=False)
    assert d['fold'] > 0.8
    # OOP com overcard E vilão desiste no turn -> float sobe
    d2 = trl.float_flop(False, has_overcard=True, villain_gives_up_turn=True)
    assert d2['call'] > trl.float_flop(False, has_overcard=True)['call']


def test_float_turn_ramos():
    # ele checa o turn -> apostamos 33-50% (bet_small domina) mesmo com ar (linha quebrou)
    assert trl.float_turn_check('air')['bet_small'] > 0.5
    assert trl.float_turn_check('value')['bet_small'] > 0.7
    # ele barrelha: ar FOLDA; draw continua
    assert trl.float_turn_barrel('air')['fold'] == 1.0
    assert trl.float_turn_barrel('draw')['call'] > 0.5
    # check-raise: padrão fold; só strong continua
    assert trl.float_turn_check_raise('air')['fold'] > 0.8
    assert trl.float_turn_check_raise('strong')['call'] > 0.5


def test_float_check_raise_e_heuristica():
    assert trl.LINE_SOURCE['float_turn_check_raise'] == 'heuristica'


# ---------------- §2 BET VS MISSED C-BET ----------------
def test_bet_vs_missed_range_largo():
    # range LARGO 33-50% mesmo com ar
    assert trl.bet_vs_missed_cbet('air')['bet_small'] >= 0.8
    assert trl.bet_vs_missed_cbet('value')['bet_small'] >= 0.9


def test_bet_vs_missed_response():
    # paga + valor fino -> continua apostando; paga + ar -> desiste (check)
    assert trl.bet_vs_missed_response('call', 'thin_value')['bet_small'] > 0.5
    assert trl.bet_vs_missed_response('call', 'air')['check'] == 1.0
    # aumenta (raro/forte): 2P+/combo draw continua; ar folda
    assert trl.bet_vs_missed_response('raise', 'air')['fold'] == 1.0
    assert trl.bet_vs_missed_response('raise', 'value')['call'] > 0.5


# ---------------- §3 PROBE ----------------
def test_probe_turn_bom_vs_ruim():
    # draw em turn bom probe mais que em turn ruim
    bom = trl.probe_turn('draw', good_turn=True)
    ruim = trl.probe_turn('draw', good_turn=False)
    assert bom['bet_small'] > ruim['bet_small']
    # valor fino probe MAIS que ar em turn ruim
    assert trl.probe_turn('value')['bet_small'] > trl.probe_turn('air', good_turn=False)['bet_small']


def test_probe_desconto_arvore_aplicado():
    # sem desconto a freq de aposta é MAIOR (o solve 40bb infla)
    com = trl.probe_turn('value', apply_discount=True)['bet_small']
    sem = trl.probe_turn('value', apply_discount=False)['bet_small']
    assert sem > com


def test_probe_response():
    # aumenta -> valor/strong continua; ar folda
    assert trl.probe_response('raise', 'value')['call'] > 0.5
    assert trl.probe_response('raise', 'air')['fold'] == 1.0
    # paga -> river valor (bet_big) ou check
    assert trl.probe_response('call', 'strong')['bet_big'] > 0.4
    assert trl.probe_response('call', 'air')['check'] == 1.0


# ---------------- §4 DELAYED C-BET ----------------
def test_delayed_cbet_desconto():
    # delayed é do range MÉDIO; o desconto da árvore reduz a aposta inflada
    com = trl.delayed_cbet_turn('thin_value', apply_discount=True)['bet_small']
    sem = trl.delayed_cbet_turn('thin_value', apply_discount=False)['bet_small']
    assert sem > com
    assert sem > 0.8      # solve infla pra ~alto antes do desconto


def test_delayed_response():
    # paga + valor -> aposta river; paga + ar -> check-back
    assert trl.delayed_cbet_response('call', 'value')['bet_big'] > 0.5
    assert trl.delayed_cbet_response('call', 'air')['check'] == 1.0
    # aumenta -> catcher pelo preço
    assert trl.delayed_cbet_response('raise', 'air')['fold'] == 1.0
    assert trl.delayed_cbet_response('raise', 'value')['call'] > 0.5


def test_todas_linhas_item1_tem_source():
    for ln in ('float_flop', 'bet_vs_missed_cbet', 'probe_turn', 'delayed_cbet_turn'):
        assert trl.LINE_SOURCE[ln] in ('guia', 'construcao', 'heuristica')


# ============================= ITEM2 =============================

# ---------------- §5 BET-CHECK-BET ----------------
def test_bet_check_bet_turn_controla():
    # mão média CONTROLA (check domina) no turn
    d = trl.bet_check_bet_turn('thin_value')
    assert d['check'] > 0.7
    # valor claro segue apostando (não é B-C-B)
    assert trl.bet_check_bet_turn('value')['bet_small'] > 0.5


def test_bet_check_bet_river():
    # ele checou atrás -> valor fino 33-50%
    assert trl.bet_check_bet_river('check', 'thin_value')['bet_small'] > 0.5
    # ele apostou turn -> river check (call/fold delega ao bluff_catch)
    assert trl.bet_check_bet_river('bet', 'thin_value')['check'] == 1.0


# ---------------- §6 TRÊS BARRIS ----------------
def test_spr_governa_papel_tp():
    assert trl.tp_barrel_role(4) == 'value_jam'
    assert trl.tp_barrel_role(6.5) == 'value_two_big'
    assert trl.tp_barrel_role(13) == 'catcher'
    assert trl.tp_barrel_role(10) == 'marginal'


def test_three_barrel_value_por_spr():
    # SPR baixo: TP barrilha (jam/big); SPR 13+: TP vira catcher (CHECK)
    low = trl.three_barrel_value(4, 'value')
    assert low['all_in'] + low['bet_big'] > 0.8
    high = trl.three_barrel_value(15, 'value')
    assert high['check'] == 1.0
    # strong sempre barrilha grande
    assert trl.three_barrel_value(10, 'strong')['bet_big'] > 0.5


def test_three_barrel_bluff_nunca_vs_pagador():
    # NUNCA blefa vs pagador [S0 gate]
    assert trl.three_barrel_bluff(has_blocker=True, villain_is_caller=True)['check'] == 1.0
    # com bloqueador e vilão não-pagador -> blefa
    assert trl.three_barrel_bluff(has_blocker=True, villain_is_caller=False)['bet_big'] > 0.5
    # sem bloqueador/equity -> não blefa
    assert trl.three_barrel_bluff(villain_is_caller=False)['check'] == 1.0


def test_three_barrel_vs_raise():
    # blefe folda; valor decide pelo SPR
    assert trl.three_barrel_vs_raise('air', 10)['fold'] == 1.0
    assert trl.three_barrel_vs_raise('strong', 10)['call'] + \
        trl.three_barrel_vs_raise('strong', 10)['all_in'] > 0.9
    # TP com SPR de valor continua mais que TP catcher
    cont_val = trl.three_barrel_vs_raise('value', 4)['call']
    cont_cat = trl.three_barrel_vs_raise('value', 15)['call']
    assert cont_val > cont_cat


# ---------------- §7 RIVER / WWSF ----------------
def test_river_value_sizes():
    # value aposta grande (66-100% = bet_big)
    assert trl.river_value('value')['bet_big'] > 0.7
    # valor fino aposta MAIS quando o check dele mostrou teto
    com = trl.river_value('thin_value', villain_showed_cap=True)['bet_small']
    sem = trl.river_value('thin_value', villain_showed_cap=False)['bet_small']
    assert com > sem


def test_river_bluff_gate():
    # blefe só com mão sem showdown + bloqueador do draw que falhou; size = escada do valor
    assert trl.river_bluff(no_showdown=True, has_failed_draw_blocker=True)['bet_big'] > 0.5
    # sem os requisitos -> check
    assert trl.river_bluff(no_showdown=True, has_failed_draw_blocker=False)['check'] == 1.0
    assert trl.river_bluff(no_showdown=False, has_failed_draw_blocker=True)['check'] == 1.0


# ---------------- §8 BLUFF CATCHER (5 regras) ----------------
def test_catcher_ordenacao_regra2_3():
    # TP (value) paga antes de 2º par (marginal)
    assert trl.catcher_priority('value') > trl.catcher_priority('marginal')
    # bloqueador de valor sobe a prioridade (regra 3)
    assert trl.catcher_priority('marginal', blocks_value=True) > trl.catcher_priority('marginal')


def test_catcher_nunca_aumenta_regra5():
    for hc in trl.HAND_CLASSES:
        out = trl.bluff_catch(66, hand_class=hc)
        assert out['raise'] == 0.0


def test_catcher_tier_puro_sem_magnitude_continua():
    # homolog. Camille: bluff_catch NÃO tem mais field_bluffs (magnitude contínua removida);
    # o call por tier é puro (ordenação ratificada). A governança de MDF/size é no range (clamp).
    import inspect
    sig = inspect.signature(trl.bluff_catch)
    assert 'field_bluffs' not in sig.parameters
    # call por tier = _CATCH_CALL (sem escala por size por combo)
    assert trl.bluff_catch(66, hand_class='marginal')['call'] == trl._CATCH_CALL[2]
    assert trl.bluff_catch(100, hand_class='marginal')['call'] == trl._CATCH_CALL[2]  # size não muda o combo


def test_catcher_size_governado_pelo_teto_mdf():
    # o size entra pela defesa SOMADA (decisão 3), não por combo: aposta maior -> teto menor
    catchers = [{'weight': 1, 'call': trl.bluff_catch(33, hand_class='marginal')['call']}]
    _, info_small = trl.clamp_defense_to_mdf(catchers, 33)
    _, info_big = trl.clamp_defense_to_mdf(catchers, 100)
    assert info_big['mdf_cap'] < info_small['mdf_cap']


def test_catcher_raise_de_river_encolhe_topo():
    # ramo raise de river: só o TOPO + bloqueador perfeito paga; resto folda
    assert trl.bluff_catch(66, hand_class='marginal', is_river_raise=True)['fold'] == 1.0
    topo = trl.bluff_catch(66, hand_class='value', blocks_value=True, is_river_raise=True)['call']
    topo_sem_bloq = trl.bluff_catch(66, hand_class='value', is_river_raise=True)['call']
    assert topo > topo_sem_bloq > 0.0


def test_regra1_forte_passivo():
    assert trl.strong_hand_goes_passive('strong') is True
    assert trl.strong_hand_goes_passive('marginal') is False


# ============================= ITEM3 (overlay §9 + ICM §10 + [S0]) =============================

def _bet_mass(d):
    return d['bet_small'] + d['bet_big']


# ---------------- §9 station ----------------
def test_station_mata_blefe_de_barril():
    # nossa linha de blefe (ex. três barris / river bluff) vs station -> aposta migra p/ check
    bluff = {'fold': 0.0, 'check': 0.35, 'bet_big': 0.65, 'bet_small': 0.0,
             'call': 0.0, 'raise': 0.0, 'all_in': 0.0}
    out = trl.apply_line_overlay(bluff, profile=trl.FIELD_STATION, line_kind='bluff')
    assert _bet_mass(out) < 1e-9
    assert abs(out['check'] - 1.0) < 1e-9


def test_station_alarga_catcher_neutro_mais_log():
    # homolog. transversal (i): magnitude NEUTRA (dist inalterada) + LOG da direção 'widen'
    catch = trl.bluff_catch(66, hand_class='marginal')
    log = []
    wide = trl.apply_catch_overlay(catch, profile=trl.FIELD_STATION, effect_log=log)
    assert abs(wide['call'] - catch['call']) < 1e-9       # NEUTRO (efeito zero)
    assert wide['raise'] == 0.0                           # regra 5 (determinístico)
    assert any(e['direction'] == 'widen' and not e['deterministic'] for e in log)
    assert all(e['magnitude'] == trl.CONTINUOUS_MAGNITUDE for e in log if not e['deterministic'])


def test_tres_barris_blefe_zero_vs_pagador():
    # pela função direta (gate) e pelo overlay (station = pagador)
    assert trl.three_barrel_bluff(has_blocker=True, villain_is_caller=True)['check'] == 1.0
    base = trl.three_barrel_bluff(has_blocker=True, villain_is_caller=False)
    over = trl.apply_line_overlay(base, profile=trl.FIELD_STATION, line_kind='bluff')
    assert _bet_mass(over) < 1e-9


# ---------------- §9 nit ----------------
def test_nit_encolhe_catcher_neutro_mais_log():
    catch = trl.bluff_catch(66, hand_class='marginal')
    log = []
    tight = trl.apply_catch_overlay(catch, profile=trl.FIELD_NIT, effect_log=log)
    assert abs(tight['call'] - catch['call']) < 1e-9      # NEUTRO
    assert any(e['direction'] == 'shrink' and not e['deterministic'] for e in log)


def test_nit_expande_float_probe_neutro_mais_log():
    # §§1-3 expandem vs nit: direção 'expand' LOGADA, magnitude NEUTRA (dist inalterada)
    probe = trl.probe_turn('air', good_turn=True)
    log = []
    over = trl.apply_line_overlay(probe, profile=trl.FIELD_NIT, line_kind='bluff', effect_log=log)
    assert abs(_bet_mass(over) - _bet_mass(probe)) < 1e-9  # NEUTRO
    assert any(e['direction'] == 'expand' and not e['deterministic'] for e in log)


# ---------------- §9 maniac ----------------
def test_maniac_acelera_valor_neutro_mais_log():
    val = trl.river_value('thin_value', villain_showed_cap=False)
    log = []
    over = trl.apply_line_overlay(val, profile=trl.FIELD_MANIAC, line_kind='value', effect_log=log)
    assert abs(_bet_mass(over) - _bet_mass(val)) < 1e-9   # NEUTRO
    assert any(e['direction'] == 'accelerate' and not e['deterministic'] for e in log)


# ---------------- §9 bot MEDIDO = no-op até flag ----------------
def test_bot_sem_flag_noop():
    bluff = {'fold': 0.0, 'check': 0.35, 'bet_big': 0.65, 'bet_small': 0.0,
             'call': 0.0, 'raise': 0.0, 'all_in': 0.0}
    out = trl.apply_line_overlay(bluff, profile=trl.FIELD_BOT, line_kind='bluff',
                                 population_confirmed=False)
    assert abs(_bet_mass(out) - 0.65) < 1e-9       # inalterado
    catch = trl.bluff_catch(66, hand_class='marginal')
    co = trl.apply_catch_overlay(catch, profile=trl.FIELD_BOT, population_confirmed=False)
    assert abs(co['call'] - catch['call']) < 1e-9  # no-op


def test_bot_com_flag_neutro_mais_log():
    # bot segue NO-OP (magnitude contínua = neutra) mesmo com flag; só LOGA a direção 'extremo'
    catch = trl.bluff_catch(66, hand_class='marginal')
    log = []
    co = trl.apply_catch_overlay(catch, profile=trl.FIELD_BOT, population_confirmed=True,
                                 effect_log=log)
    assert abs(co['call'] - catch['call']) < 1e-9          # NEUTRO (sem magnitude inventada)
    assert any(e['direction'] == 'shrink_extreme' for e in log)


# ---------------- §9 friend sem exploit ----------------
def test_friend_sem_exploit():
    bluff = {'fold': 0.0, 'check': 0.35, 'bet_big': 0.65, 'bet_small': 0.0,
             'call': 0.0, 'raise': 0.0, 'all_in': 0.0}
    out = trl.apply_line_overlay(bluff, profile=trl.FIELD_FRIEND, line_kind='bluff')
    assert abs(_bet_mass(out) - 0.65) < 1e-9
    catch = trl.bluff_catch(66, hand_class='value')
    co = trl.apply_catch_overlay(catch, profile=trl.FIELD_FRIEND)
    assert abs(co['call'] - catch['call']) < 1e-9


# ---------------- §10 ICM ----------------
def test_icm_neutro_mais_log():
    # homolog. transversal (i): ICM é magnitude CONTÍNUA -> NEUTRO (efeito zero) + LOG da direção
    bluff = {'fold': 0.0, 'check': 0.35, 'bet_big': 0.65, 'bet_small': 0.0,
             'call': 0.0, 'raise': 0.0, 'all_in': 0.0}
    log = []
    out = trl.apply_icm_turn_river(bluff, 0.5, line_kind='bluff', effect_log=log)
    assert abs(_bet_mass(out) - 0.65) < 1e-9        # NEUTRO (blefe NÃO sai de fato ainda)
    assert any(e['direction'] == 'bluff_exits' and e['pending'] == 'S0' for e in log)
    # catch: direção 'catch_shrinks' logada, dist inalterada
    catch = {'fold': 0.2, 'call': 0.8, 'raise': 0.0, 'check': 0.0, 'bet_small': 0.0,
             'bet_big': 0.0, 'all_in': 0.0}
    log2 = []
    out2 = trl.apply_icm_turn_river(catch, 0.5, line_kind='catch', effect_log=log2)
    assert abs(out2['call'] - 0.8) < 1e-9
    assert any(e['direction'] == 'catch_shrinks' for e in log2)
    # discount 0 = no-op sem log de efeito
    log3 = []
    trl.apply_icm_turn_river(bluff, 0.0, line_kind='bluff', effect_log=log3)
    assert log3 == []


# ---------------- [S0] hipóteses ----------------
def test_s0_default_off():
    assert not any(trl.S0_HYPOTHESES.values())
    assert trl.s0_armed('fold_to_turn_probe') is False
    assert trl.s0_armed('fold_to_turn_probe', confirmed=['fold_to_turn_probe']) is True


def test_s0_flag_desconhecida_levanta():
    import pytest
    with pytest.raises(KeyError):
        trl.s0_armed('inexistente')


# ---------------- contrato decide_line + convergência com overlay ----------------
def test_decide_line_registra():
    base = trl.river_value('value')
    r = trl.decide_line('river_value', base, line_kind='value', profile=trl.FIELD_REG, seed=1)
    assert r['line'] == 'river_value'
    assert r['source'] == 'guia'
    assert r['action'] in trl.LINE_ACTIONS
    assert abs(sum(r['distribution'].values()) - 1.0) < 1e-9


def test_decide_line_convergencia_30k():
    # a distribuição amostrada converge p/ a política (±0,02 em 30k)
    base = {'fold': 0.0, 'check': 0.30, 'bet_big': 0.0, 'bet_small': 0.70,
            'call': 0.0, 'raise': 0.0, 'all_in': 0.0}
    from collections import Counter
    n = 30000
    c = Counter(trl.sample_action(base, seed=i)[0] for i in range(n))
    assert abs(c['bet_small'] / n - 0.70) < 0.02
    assert abs(c['check'] / n - 0.30) < 0.02


# ============================= COMPLEMENTO (homologação Camille) =============================

# ---------------- Decisão 1: desconto da árvore = CONSTRUÇÃO (não guia) + PENDENTE-S0 --------
def test_decisao1_desconto_arvore_e_construcao():
    assert trl.TREE_LIMIT_DISCOUNT == 0.5           # fator MANTIDO
    assert trl.TREE_LIMIT_DISCOUNT_SOURCE == 'construcao'   # NÃO 'guia'
    assert trl.TREE_LIMIT_DISCOUNT_SOURCE != 'guia'
    assert trl.TREE_LIMIT_DISCOUNT_PENDING == 'S0'
    # o desconto ainda funciona (efeito mantido; só a proveniência mudou)
    out = trl.apply_tree_limit_discount({'bet_small': 1.0, 'check': 0.0}, 0.5)
    assert abs(out['bet_small'] - 0.5) < 1e-9


# ---------------- Decisão 3: teto MDF sobre a defesa SOMADA por size --------------------------
def test_decisao3_mdf_teto_clamp_verificavel():
    # range que defende DEMAIS vs 100% (MDF=0,5): soma passa do teto -> escala p/ <= teto
    catchers = [{'weight': 1, 'call': 0.9}, {'weight': 1, 'call': 0.9}, {'weight': 1, 'call': 0.9}]
    assert abs(trl.summed_defense(catchers) - 0.9) < 1e-9
    out, info = trl.clamp_defense_to_mdf(catchers, 100)    # mdf(100)=0,5
    assert info['clamped'] is True
    assert info['defense_after'] <= info['mdf_cap'] + 1e-9  # VERIFICÁVEL: <= teto
    assert abs(info['defense_after'] - trl.mdf(100)) < 1e-9
    # a ordenação relativa se mantém (todos escalados pelo MESMO fator)
    assert abs(out[0]['call'] - 0.9 * info['scale']) < 1e-9


def test_decisao3_abaixo_do_teto_noop():
    # field que sub-blefa: defesa somada já abaixo do teto -> no-op (fica ABAIXO do MDF)
    catchers = [{'weight': 1, 'call': 0.2}, {'weight': 1, 'call': 0.1}]
    out, info = trl.clamp_defense_to_mdf(catchers, 33)     # mdf(33)=0,75
    assert info['clamped'] is False
    assert info['defense_after'] < info['mdf_cap']
    assert out[0]['call'] == 0.2


def test_decisao3_aposta_maior_teto_menor():
    # aposta maior -> MDF menor -> teto mais apertado -> menos defesa somada permitida
    catchers = [{'weight': 1, 'call': 1.0}, {'weight': 1, 'call': 1.0}]
    _, small = trl.clamp_defense_to_mdf(catchers, 33)      # mdf 0,75
    _, big = trl.clamp_defense_to_mdf(catchers, 100)       # mdf 0,50
    assert big['defense_after'] < small['defense_after']


# ---------------- Transversal (i): neutro + log; regras duras intactas ----------------
def test_transversal_i_decide_line_carrega_effect_log():
    base = trl.river_value('thin_value', villain_showed_cap=False)
    r = trl.decide_line('river_value', base, line_kind='value', profile=trl.FIELD_MANIAC,
                        icm_discount=0.4, seed=1)
    assert 'effect_log' in r
    dirs = [e['direction'] for e in r['effect_log']]
    assert 'accelerate' in dirs           # overlay logado
    assert 'value_holds' in dirs          # icm logado
    # magnitudes contínuas = neutras (PENDENTE-S0)
    for e in r['effect_log']:
        if not e['deterministic']:
            assert e['magnitude'] == trl.CONTINUOUS_MAGNITUDE


def test_transversal_i_regras_duras_intactas():
    # blefe=0 vs pagador continua DETERMINÍSTICO
    bluff = {'fold': 0.0, 'check': 0.35, 'bet_big': 0.65, 'bet_small': 0.0,
             'call': 0.0, 'raise': 0.0, 'all_in': 0.0}
    out = trl.apply_line_overlay(bluff, profile=trl.FIELD_STATION, line_kind='bluff')
    assert out['bet_big'] + out['bet_small'] < 1e-9
    # regra 5: catcher nunca aumenta (determinístico)
    co = trl.apply_catch_overlay({'call': 0.5, 'fold': 0.3, 'raise': 0.2}, profile=trl.FIELD_MANIAC)
    assert co['raise'] == 0.0


# ---------------- Decisão 2: split bet×raise no overlay de catch ----------------
def test_decisao2_station_bet_vs_raise_split():
    catch = trl.bluff_catch(66, hand_class='marginal')
    # vs APOSTA do station -> direção 'widen' (catcher LARGO)
    log_bet = []
    trl.apply_catch_overlay(catch, profile=trl.FIELD_STATION, villain_action='bet',
                            effect_log=log_bet)
    assert any(e['direction'] == 'widen' for e in log_bet)
    assert not any(e['direction'] == 'shrink_to_top' for e in log_bet)
    # vs RAISE do station (passivo = valor) -> direção 'shrink_to_top'
    log_raise = []
    trl.apply_catch_overlay(catch, profile=trl.FIELD_STATION, villain_action='raise',
                            effect_log=log_raise)
    assert any(e['direction'] == 'shrink_to_top' for e in log_raise)
    assert not any(e['direction'] == 'widen' for e in log_raise)


def test_decisao2_shrink_real_vive_no_bluff_catch():
    # o ENCOLHIMENTO real pro topo vs raise é determinístico em bluff_catch(is_river_raise)
    assert trl.bluff_catch(66, hand_class='marginal', is_river_raise=True)['fold'] == 1.0
    assert trl.bluff_catch(66, hand_class='value', is_river_raise=True)['call'] > 0.0


def test_decisao2_nit_raise_tambem_encolhe_topo():
    catch = trl.bluff_catch(66, hand_class='marginal')
    log = []
    trl.apply_catch_overlay(catch, profile=trl.FIELD_NIT, villain_action='raise', effect_log=log)
    assert any(e['direction'] == 'shrink_to_top' for e in log)


def test_decisao2_decide_line_passa_villain_action():
    base = trl.bluff_catch(66, hand_class='marginal')
    r = trl.decide_line('bluff_catch', base, line_kind='catch', profile=trl.FIELD_STATION,
                        villain_action='raise', seed=0)
    assert any(e['direction'] == 'shrink_to_top' for e in r['effect_log'])


# ---------------- Transversal (ii): linha de solver 0,99 VERBATIM ----------------
def test_transversal_ii_solver_099_verbatim():
    # a linha do solver soma 0,99 -> fica VERBATIM (não pré-normalizada)
    line = {'bet_big': 0.59, 'check': 0.40}      # soma 0,99
    v = trl.verbatim_solver_line(line)
    assert abs(sum(v.values()) - 0.99) < 1e-9     # preservada tal-e-qual
    # o amostrador NORMALIZA no sorteio -> proporções corretas (±0,02 em 30k)
    n = 30000
    hits = sum(1 for i in range(n) if trl.sample_action(line, seed=i)[0] == 'bet_big')
    assert abs(hits / n - 0.59 / 0.99) < 0.02


# ---------------- Transversal (iii): UNKNOWN = Lei do Field (eixo blefe / eixo valor) ----------
def test_transversal_iii_unknown_blefe_off():
    # eixo do BLEFE = station -> blefe de barril/river OFF vs desconhecido (determinístico)
    bluff = {'fold': 0.0, 'check': 0.35, 'bet_big': 0.65, 'bet_small': 0.0,
             'call': 0.0, 'raise': 0.0, 'all_in': 0.0}
    out = trl.apply_line_overlay(bluff, profile=trl.FIELD_UNKNOWN, line_kind='bluff')
    assert _bet_mass(out) < 1e-9                   # blefe morto vs unknown


def test_transversal_iii_unknown_valor_base():
    # eixo do VALOR = base -> unknown NÃO acelera valor (dist inalterada; sem 'accelerate')
    val = trl.river_value('thin_value', villain_showed_cap=False)
    log = []
    out = trl.apply_line_overlay(val, profile=trl.FIELD_UNKNOWN, line_kind='value', effect_log=log)
    assert abs(_bet_mass(out) - _bet_mass(val)) < 1e-9
    assert not any(e['direction'] == 'accelerate' for e in log)


def test_transversal_iii_unknown_catch_nao_encolhe_por_raise():
    # vs desconhecido o catcher NÃO encolhe por raise sem leitura -> regra geral (base), log 'no_read'
    catch = trl.bluff_catch(66, hand_class='marginal')
    log = []
    out = trl.apply_catch_overlay(catch, profile=trl.FIELD_UNKNOWN, villain_action='raise',
                                  effect_log=log)
    assert abs(out['call'] - catch['call']) < 1e-9
    assert any(e['direction'] == 'no_read' for e in log)
    assert not any(e['direction'] == 'shrink_to_top' for e in log)
