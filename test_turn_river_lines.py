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
