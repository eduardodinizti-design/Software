"""Testes do módulo TURN/RIVER de c-bet IP (§6, heurística, sombra). Não toca o cérebro vivo."""
import cbet_ip_turnriver as tr


# ---------------- §6 TURN ----------------
def test_turn_valor_barrila():
    for cls in ('two_pair', 'set', 'overpair', 'straight_plus'):
        r = tr.turn_second_barrel(cls, seed=0)
        assert r['role'] == 'barrel'
        assert r['distribution']['bet'] == 1.0
        assert r['size_pct'] == 60


def test_turn_tp_bom_barrila_em_branco_checa_scare():
    branco = tr.turn_second_barrel('tp_good_kicker', turn_changes_board=False, seed=1)
    scare = tr.turn_second_barrel('tp_good_kicker', turn_changes_board=True, seed=1)
    assert branco['distribution']['bet'] == 1.0
    assert scare['distribution']['check'] == 1.0


def test_turn_blefe_so_na_carta_que_muda():
    semcarta = tr.turn_second_barrel('air', turn_changes_board=False, seed=2)
    comcarta = tr.turn_second_barrel('air', turn_changes_board=True, seed=2)
    assert semcarta['distribution']['check'] == 1.0
    assert comcarta['distribution']['bet'] == 1.0
    assert comcarta['role'] == 'barrel_if_change'


def test_turn_meio_da_check():
    for cls in ('mid_pair', 'low_pair', 'gutshot', 'tp_weak_kicker'):
        r = tr.turn_second_barrel(cls, seed=0)
        assert r['role'] == 'check'
        assert r['distribution']['check'] == 1.0


def test_turn_draw_semibarrila():
    for cls in ('flush_draw', 'combo_draw'):
        r = tr.turn_second_barrel(cls, seed=0)
        assert r['role'] == 'barrel' and r['distribution']['bet'] == 1.0


# ---------------- §6 RIVER ----------------
def test_river_valor_aposta():
    for cls in ('two_pair', 'set', 'straight_plus', 'overpair'):
        r = tr.river_bet(cls, seed=0)
        assert r['role'] == 'value' and r['distribution']['bet'] == 1.0


def test_river_tp_bom_valor_fino_seletivo():
    r = tr.river_bet('tp_good_kicker', seed=0)
    assert r['role'] == 'thin_value'
    assert 0.0 < r['distribution']['bet'] < 1.0        # SELETIVO, não sempre


def test_river_blefe_so_com_bloqueador():
    sem = tr.river_bet('air', draw_failed_blocker=False, seed=3)
    com = tr.river_bet('air', draw_failed_blocker=True, seed=3)
    assert sem['role'] == 'check' and sem['distribution']['check'] == 1.0
    assert com['role'] == 'bluff_if_blocker' and com['distribution']['bet'] == 1.0


def test_river_meio_checa():
    for cls in ('mid_pair', 'low_pair', 'two_overcards'):
        r = tr.river_bet(cls, draw_failed_blocker=False, seed=0)
        assert r['role'] == 'check'


# ---------------- §6 CHECK-RAISE NO TURN ----------------
def test_price_to_continue():
    assert abs(tr.price_to_continue(5, 10) - (5 / 15)) < 1e-9
    assert tr.price_to_continue(0, 0) == 1.0


def test_xr_turn_valor_continua():
    r = tr.turn_checkraise_response('set', price=0.5, seed=0)
    assert r['role'] == 'continue'
    assert r['distribution']['fold'] == 0.0
    assert r['distribution']['call'] + r['distribution']['raise'] == 1.0


def test_xr_turn_tp_equity_pendente_sem_numero_ratificado():
    # DECISÃO 3 (Camille): equity do TP NÃO ratificada -> default None -> PENDENTE (neutro 50/50)
    assert tr.TP_BLUFFCATCH_EQUITY is None
    r = tr.turn_checkraise_response('tp_good_kicker', price=0.25, seed=0)
    assert r['role'] == 'bluffcatch_pending'
    assert r['pending'] is True and r['pending_tag'] == 'S3_lab_TP_equity'
    assert r['tp_equity'] is None
    assert r['distribution']['call'] == 0.5 and r['distribution']['fold'] == 0.5


def test_xr_turn_tp_pelo_preco_so_com_hipotese_explicita():
    # só decide pelo preço se o chamador passa uma HIPÓTESE de equity (não é ratificado)
    barato = tr.turn_checkraise_response('tp_good_kicker', price=0.25, tp_equity=0.30, seed=0)
    caro = tr.turn_checkraise_response('tp_good_kicker', price=0.45, tp_equity=0.30, seed=0)
    assert barato['role'] == 'bluffcatch' and barato['distribution']['call'] == 1.0
    assert caro['distribution']['fold'] == 1.0


def test_xr_turn_preco_derivado_de_pote():
    # com hipótese de equity 0,30: to_call 3 em pote 9 -> preço 0,25 <= 0,30 -> TP paga
    r = tr.turn_checkraise_response('tp_good_kicker', to_call_bb=3, pot_before_call_bb=9,
                                    tp_equity=0.30, seed=0)
    assert abs(r['price'] - 0.25) < 1e-9
    assert r['distribution']['call'] == 1.0


def test_xr_turn_ar_folda():
    for cls in ('air', 'a_high', 'mid_pair'):
        r = tr.turn_checkraise_response(cls, price=0.2, seed=0)
        assert r['role'] == 'fold' and r['distribution']['fold'] == 1.0


def test_distribuicoes_turn_river_somam_1():
    for cls in ('set', 'two_pair', 'tp_good_kicker', 'air', 'mid_pair', 'flush_draw'):
        assert abs(sum(tr.turn_second_barrel(cls, seed=0)['distribution'].values()) - 1.0) < 1e-9
        assert abs(sum(tr.river_bet(cls, seed=0)['distribution'].values()) - 1.0) < 1e-9
        assert abs(sum(tr.turn_checkraise_response(cls, price=0.3, seed=0)['distribution'].values()) - 1.0) < 1e-9
