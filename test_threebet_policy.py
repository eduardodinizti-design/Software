"""Testes da fundação da POLÍTICA DE 3BET (sombra). Cobre §1 (breakeven, comprometimento,
SPR), §2 (sizing), §3 (construção/composição/papéis), primitivas (sampler, overlay, icm) e o
contrato decide_3bet. Não toca o cérebro vivo."""
import threebet_policy as tp


# ---------------- §1.1 BREAKEVEN ----------------
def test_breakeven_pontos_exatos():
    assert tp.fold_needed(50) == 0.33
    assert tp.equity_to_call(100) == 0.33
    assert tp.fold_needed(33) == 0.25
    assert tp.equity_to_call(66) == 0.28


def test_breakeven_interpola_e_clampa():
    # entre 50 e 66 o fold necessário fica entre 0,33 e 0,40
    v = tp.fold_needed(58)
    assert 0.33 < v < 0.40
    # clamp nas bordas
    assert tp.fold_needed(10) == 0.25
    assert tp.fold_needed(200) == 0.50


def test_threebet_bluff_breakeven_guia():
    be = tp.THREEBET_BLUFF_BREAKEVEN
    assert be['source'] == 'guia'
    assert 0.65 <= be['fold_needed_pure'] <= 0.70
    assert be['fold_needed_with_equity'] == 0.55


# ---------------- §1.2 LEI DO COMPROMETIMENTO ----------------
def test_commitment_is_jam():
    # size 9bb em stack efetivo 20bb = 45% -> compromete
    assert tp.commitment_is_jam(9.0, 20.0) is True
    # size 8bb em 40bb = 20% -> não compromete
    assert tp.commitment_is_jam(8.0, 40.0) is False
    # borda exata 40%
    assert tp.commitment_is_jam(16.0, 40.0) is True
    assert tp.commitment_is_jam(None, None) is False


# ---------------- §1.3 SPR ----------------
def test_spr_3bet():
    assert tp.spr_3bet(25)['is_jam'] is True
    assert tp.spr_3bet(20)['is_jam'] is True
    a40 = tp.spr_3bet(40)
    assert 1.0 <= a40['spr'] <= 1.5
    assert a40['is_jam'] is False
    assert abs(tp.spr_3bet(100)['spr'] - 3.0) < 1e-9
    assert tp.spr_3bet(40)['pot_bb'] == 20.0


# ---------------- §2 SIZING ----------------
def test_threebet_size_ip_oop():
    # IP 3x, OOP 4x, deep o suficiente p/ não comprometer
    ip = tp.threebet_size(2.2, True, 100)
    oop = tp.threebet_size(2.2, False, 100)
    assert abs(ip['size_bb'] - 6.6) < 1e-9 and ip['is_jam'] is False
    assert abs(oop['size_bb'] - 8.8) < 1e-9 and oop['is_jam'] is False
    assert tp.threebet_size(2.5, True, 100)['size_bb'] == 7.5
    assert tp.threebet_size(2.5, False, 100)['size_bb'] == 10.0


def test_threebet_size_curto_vira_jam():
    # OOP 4x2,2=8,8 vs stack efetivo 20 = 44% -> lei 1.2 -> jam
    r = tp.threebet_size(2.2, False, 20)
    assert r['is_jam'] is True
    assert r['size_bb'] == 20.0


def test_fourbet_size():
    r = tp.fourbet_size(8.8, True, 100)      # IP mult mid 2,35
    assert abs(r['size_bb'] - 8.8 * 2.35) < 1e-9
    assert r['is_jam'] is False
    # 4bet que passa de 40% do efetivo -> all-in
    j = tp.fourbet_size(8.8, False, 40)
    assert j['is_jam'] is True and j['size_bb'] == 40.0


# ---------------- §3 COMPOSIÇÃO ----------------
def test_composicao_soma_1_e_ancoras():
    for ip in (True, False):
        for s in (15, 20, 30, 40, 100, 150):
            c = tp.interpolate_composition(ip, s)
            assert abs(c['all_in'] + c['sized'] - 1.0) < 1e-9
    # ≤20 all-in puro
    assert tp.interpolate_composition(False, 20)['all_in'] == 1.0
    # 30bb jam ~70-85% (mid 0,775)
    assert abs(tp.interpolate_composition(False, 30)['all_in'] - 0.775) < 1e-9
    # ≥60 sized puro (ambos)
    assert tp.interpolate_composition(True, 100)['sized'] == 1.0
    assert tp.interpolate_composition(False, 100)['sized'] == 1.0
    # 40bb: IP 30/70 (ratificado); OOP 60/40 jam/sized (HOMOLOG Camille 13/12)
    assert abs(tp.interpolate_composition(True, 40)['all_in'] - 0.30) < 1e-9
    assert abs(tp.interpolate_composition(False, 40)['all_in'] - 0.60) < 1e-9
    assert abs(tp.interpolate_composition(False, 40)['sized'] - 0.40) < 1e-9


# ---------------- §3 PAPÉIS ----------------
def test_papeis_curto():
    # 25bb: 55+, AJo+, ATs+, KQs, AQ -> value; abaixo disso None
    assert tp.combo_role_3bet(25, 'CO', True, 'AA') == 'value'
    assert tp.combo_role_3bet(25, 'CO', True, '55') == 'value'
    assert tp.combo_role_3bet(25, 'CO', True, '44') is None
    assert tp.combo_role_3bet(25, 'CO', True, 'AJo') == 'value'
    assert tp.combo_role_3bet(25, 'CO', True, 'ATo') is None
    assert tp.combo_role_3bet(25, 'CO', True, 'KQs') == 'value'


def test_papeis_bluff_axs():
    for c in ('A2s', 'A3s', 'A4s', 'A5s'):
        assert tp.combo_role_3bet(40, 'CO', False, c) == 'bluff'
    # A6s não é blefe baixo
    assert tp.combo_role_3bet(40, 'CO', False, 'A6s') != 'bluff'


def test_papeis_deep_ip_polarizado():
    # deep IP: QQ+ value, pares médios call, suited jogáveis call, Kxs blocker bluff
    assert tp.combo_role_3bet(100, 'CO', True, 'QQ') == 'value'
    assert tp.combo_role_3bet(100, 'CO', True, '66') == 'call'
    assert tp.combo_role_3bet(100, 'CO', True, 'JTs') == 'call'
    assert tp.combo_role_3bet(100, 'CO', True, 'AKo') == 'value'
    assert tp.combo_role_3bet(100, 'CO', True, 'KJs') == 'bluff'


def test_papeis_deep_oop_linear():
    # deep OOP linear: TT+, AQ+, AJs, KQs value
    assert tp.combo_role_3bet(100, 'CO', False, 'TT') == 'value'
    assert tp.combo_role_3bet(100, 'CO', False, '99') is None
    assert tp.combo_role_3bet(100, 'CO', False, 'AJs') == 'value'
    assert tp.combo_role_3bet(100, 'CO', False, 'AJo') is None
    assert tp.combo_role_3bet(100, 'CO', False, 'KQs') == 'value'


def test_corte_de_valor_vs_utg():
    # HOMOLOG Camille 13/12 (dec. 3): TT e AJs deep OOP viram call vs UTG; QQ+/AK intocados
    assert tp.combo_role_3bet(100, 'UTG', False, 'TT') == 'call'
    assert tp.combo_role_3bet(100, 'UTG', False, 'AJs') == 'call'
    assert tp.combo_role_3bet(100, 'UTG', False, 'JJ') == 'value'      # JJ+ intocado
    assert tp.combo_role_3bet(100, 'UTG', False, 'AKo') == 'value'     # AK intocado
    assert tp.combo_role_3bet(100, 'UTG', False, 'AQs') == 'value'     # AQs intocado deep
    # AQ sai da classe jam a 40bb vs UTG -> call; AK intocado
    assert tp.combo_role_3bet(40, 'UTG', False, 'AQs') == 'call'
    assert tp.combo_role_3bet(40, 'UTG', False, 'AQo') == 'call'
    assert tp.combo_role_3bet(40, 'UTG', False, 'AKo') == 'value'
    # vs CO (não-UTG) nada muda
    assert tp.combo_role_3bet(100, 'CO', False, 'TT') == 'value'
    assert tp.combo_role_3bet(40, 'CO', False, 'AQo') == 'value'


# ---------------- primitivas: sampler ----------------
def test_sample_deterministico_e_registro():
    dist = {'fold': 0.5, 'call': 0.0, 'sized': 0.0, 'all_in': 0.5}
    a1, r1 = tp.sample_action(dist, seed=7)
    a2, r2 = tp.sample_action(dist, seed=7)
    assert a1 == a2
    assert r1['seed'] == 7 and r1['action'] == a1
    assert abs(sum(r1['distribution'].values()) - 1.0) < 1e-9


def test_sampler_convergencia():
    # all_in deve sair ~50% em 30k amostras (±0,02)
    dist = {'fold': 0.5, 'call': 0.0, 'sized': 0.0, 'all_in': 0.5}
    n = 30000
    hits = sum(1 for i in range(n) if tp.sample_action(dist, seed=i)[0] == 'all_in')
    assert abs(hits / n - 0.5) < 0.02


# ---------------- §7 OVERLAY ----------------
def test_overlay_station_zera_blefe():
    base = {'fold': 0.85, 'call': 0.0, 'sized': 0.05, 'all_in': 0.10}
    out = tp.apply_field_overlay(base, tp.FIELD_STATION, combo_is_bluff=True)
    assert out['sized'] == 0.0 and out['all_in'] == 0.0
    assert abs(out['fold'] - 1.0) < 1e-9


def test_overlay_bot_overfolder_NEUTRO_e_loga():
    # TRANSVERSAL (i): a EXPANSÃO do blefe é magnitude contínua -> NEUTRA (efeito zero).
    # bot_overfolder == reg na distribuição; o would-be é LOGADO (PENDENTE-S0).
    base = {'fold': 0.85, 'call': 0.0, 'sized': 0.05, 'all_in': 0.10}
    reg = tp.apply_field_overlay(base, tp.FIELD_REG, combo_is_bluff=True)
    log = []
    over = tp.apply_field_overlay(base, tp.FIELD_BOT_OVERFOLDER, combo_is_bluff=True,
                                  effect_log=log)
    assert abs((over['sized'] + over['all_in']) - (reg['sized'] + reg['all_in'])) < 1e-9
    assert any(e['kind'] == 'bluff_expand_suppressed' and e['status'] == 'PENDENTE-S0'
               for e in log)
    # regra DURA segue valendo mesmo com magnitude neutra:
    out = tp.apply_field_overlay(base, tp.FIELD_STATION, combo_is_bluff=True)
    assert out['sized'] + out['all_in'] == 0.0


def test_overlay_friend_sem_3bet():
    base = {'fold': 0.0, 'call': 0.0, 'sized': 0.4, 'all_in': 0.6}
    out = tp.apply_field_overlay(base, tp.FIELD_FRIEND, combo_is_bluff=False,
                                 combo_is_value=True)
    assert out['fold'] == 1.0
    assert out['sized'] == 0.0 and out['all_in'] == 0.0


def test_overlay_valor_noop_reg():
    base = {'fold': 0.0, 'call': 0.0, 'sized': 0.4, 'all_in': 0.6}
    out = tp.apply_field_overlay(base, tp.FIELD_REG, combo_is_bluff=False,
                                 combo_is_value=True)
    assert abs(out['sized'] - 0.4) < 1e-9 and abs(out['all_in'] - 0.6) < 1e-9


def test_lei_do_field_unknown():
    # TRANSVERSAL (iii): unknown no eixo do BLEFE = station (blefe OFF)...
    bluff = {'fold': 0.85, 'call': 0.0, 'sized': 0.05, 'all_in': 0.10}
    ob = tp.apply_field_overlay(bluff, tp.FIELD_UNKNOWN, combo_is_bluff=True)
    assert ob['sized'] + ob['all_in'] == 0.0
    # ...e no eixo do VALOR = base (combo de valor intocado vs unknown)
    val = {'fold': 0.0, 'call': 0.0, 'sized': 0.4, 'all_in': 0.6}
    ov = tp.apply_field_overlay(val, tp.FIELD_UNKNOWN, combo_is_bluff=False,
                                combo_is_value=True)
    assert abs(ov['sized'] - 0.4) < 1e-9 and abs(ov['all_in'] - 0.6) < 1e-9
    # no contrato: blefe vs unknown -> fold puro
    r = tp.decide_3bet('CO', False, 100, 'A4s', field=tp.FIELD_UNKNOWN, seed=0,
                       eff_stack_bb=100)
    assert r['distribution']['sized'] + r['distribution']['all_in'] == 0.0


# ---------------- §8 ICM (TRANSVERSAL i: NEUTRO + loga) ----------------
def test_icm_neutro_e_loga_would_be():
    bluff = {'fold': 0.85, 'call': 0.0, 'sized': 0.0, 'all_in': 0.15}
    val = {'fold': 0.0, 'call': 0.0, 'sized': 0.0, 'all_in': 1.0}
    # NEUTRO: a distribuição NÃO muda (magnitude da rampa -> S0)
    lb, lv = [], []
    b = tp.apply_icm_discount(bluff, 0.25, combo_is_bluff=True, call_available=False,
                              effect_log=lb)
    v = tp.apply_icm_discount(val, 0.25, combo_is_bluff=False, call_available=False,
                              effect_log=lv)
    assert abs(b['all_in'] - 0.15) < 1e-9        # intacto
    assert abs(v['all_in'] - 1.0) < 1e-9         # intacto
    # mas LOGA o would-be: blefe sai primeiro (would_cut>0 a 0,25); valor ainda não (=0)
    assert lb[0]['kind'] == 'icm_cut_suppressed' and lb[0]['would_cut'] > 0
    assert lv[0]['would_cut'] == 0.0
    # discount alto: o would-be de valor passa a ser >0 (loga), distribuição segue intacta
    lv2 = []
    v2 = tp.apply_icm_discount(val, 0.75, combo_is_bluff=False, call_available=False,
                               effect_log=lv2)
    assert abs(v2['all_in'] - 1.0) < 1e-9
    assert lv2[0]['would_cut'] > 0


# ---------------- CONTRATO decide_3bet ----------------
def test_decide_curto_value_vira_jam():
    r = tp.decide_3bet('CO', True, 18, 'AA', seed=1, eff_stack_bb=18, open_to_bb=2.2)
    assert r['action'] == 'all_in'
    assert r['role'] == 'value'
    assert r['source'] == 'construcao'


def test_decide_bluff_vs_utg_some():
    # vs UTG o blefe some (gate 0) -> fold puro
    r = tp.decide_3bet('UTG', False, 100, 'A4s', seed=3, eff_stack_bb=100)
    assert r['distribution']['sized'] == 0.0 and r['distribution']['all_in'] == 0.0
    assert r['is_bluff'] is True


def test_decide_bluff_overfolder_neutro_mas_loga():
    # TRANSVERSAL (i): overfolder NÃO muda a distribuição (neutro) mas registra o efeito
    reg = tp.decide_3bet('CO', False, 100, 'A4s', field=tp.FIELD_REG, seed=0,
                         eff_stack_bb=100)
    over = tp.decide_3bet('CO', False, 100, 'A4s', field=tp.FIELD_BOT_OVERFOLDER,
                          seed=0, eff_stack_bb=100)
    tb_reg = reg['distribution']['sized'] + reg['distribution']['all_in']
    tb_over = over['distribution']['sized'] + over['distribution']['all_in']
    assert abs(tb_over - tb_reg) < 1e-9
    assert any(e['kind'] == 'bluff_expand_suppressed' for e in over['overlay_effects'])


def test_decide_friend_nunca_3beta():
    r = tp.decide_3bet('CO', False, 100, 'AA', field=tp.FIELD_FRIEND, seed=0,
                       eff_stack_bb=100)
    assert r['distribution']['fold'] == 1.0


def test_decide_deep_ip_miolo_call():
    r = tp.decide_3bet('CO', True, 100, '66', seed=0, eff_stack_bb=100)
    assert r['role'] == 'call'
    assert r['distribution']['call'] == 1.0


def test_decide_commitment_colapsa_sized():
    # OOP 40bb, QQ (value) teria sized; 4x2,2=8,8 vs eff 20 compromete -> colapsa p/ all_in
    r = tp.decide_3bet('CO', False, 40, 'QQ', seed=0, eff_stack_bb=20, open_to_bb=2.2)
    assert r['commitment_jam'] is True
    assert r['distribution']['sized'] == 0.0
