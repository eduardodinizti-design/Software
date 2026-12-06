"""Regressão do SupremaHandBuilder: SIDE POTS. O builder antigo lia só allpots[0] e descartava os
potes laterais, gerando chip_imbalance em all-in multiway desigual (bug ao vivo 23/11, mão #111:
pote principal 249000 + side pot 43000, builder só via 249000 -> saldo -43000). _pot_total soma TODOS."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # Next, nunca Stable (isolamento)
from suprema_hand_builder import _pot_total


def test_mao_111_side_pot_fecha():
    # exatamente a mão #111: principal 249000 + lateral 43000 = 292000 (antes vinha 249000)
    assert _pot_total([249000, 43000], {}) == 292000


def test_multi_pote_soma_todos_os_potes():
    # dump real 21/11 (4 potes, amounts individuais, não-monotônico = não cumulativo)
    assert _pot_total([39185, 78272, 74973, 53728], {}) == 246158


def test_um_pote_identico_ao_antigo():
    # 1 pote: comportamento inalterado (não regride as mãos simples que já passavam)
    assert _pot_total([249000], {}) == 249000


def test_sem_allpots_cai_no_fallback_por_chips():
    latest_gs = {"a": {"chips": 1000}, "b": {"chips": 500}, "c": {"chips": 0}}
    assert _pot_total([], latest_gs) == 1500
    assert _pot_total(None, latest_gs) == 1500


def test_fallback_tolera_chips_ausente():
    assert _pot_total([], {"a": {}, "b": {"chips": 200}}) == 200


from suprema_hand_builder import SupremaHandBuilder, ROLE_SB, ROLE_BB   # noqa: E402


class _FakeAcc:
    """Accumulator falso: registra TODAS as chamadas de método (genérico via __getattr__)."""
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def rec(*a, **k):
            self.calls.append((name, a, k))
        return rec


def _feed_hand(b, counter, game_seat, prompt_uid=None):
    b.feed({"event": "gamestart",
            "data": {"game_info": {"game_counter": counter, "dealer_seat": 0}, "ts": 1000,
                     "game_seat": game_seat}})
    if prompt_uid is not None:
        b.feed({"event": "prompt", "uid": prompt_uid})
    b.feed({"event": "gameover", "data": {"game_result": {}}})


def _names(acc):
    return [name for (name, a, k) in acc.calls]


def _mark_hero_seats(acc):
    return [a[0] for (name, a, k) in acc.calls if name == "mark_hero"]


def test_hero_persiste_e_pos_bust_nao_tagueia_vilao():
    # MÃO 1: hero (uid 100, seat 0, 2 cartas) é PROMPTADO -> aprende hero_uid=100 e tagueia o hero.
    acc1 = _FakeAcc()
    b = SupremaHandBuilder(acc1)
    _feed_hand(b, 1,
               {"100": {"seat": 0, "cards": [30, 45], "coins": 1000, "chips": 5, "role": ROLE_SB},
                "200": {"seat": 1, "cards": [], "coins": 1000, "chips": 10, "role": ROLE_BB}},
               prompt_uid=100)
    assert b.hero_uid == 100
    assert 0 in _mark_hero_seats(acc1)          # marcou o hero (seat 0)

    # MÃO 2 (PÓS-BUST): hero (100) NÃO está na mão; o vilão 200 mostra 2 cartas no showdown, SEM prompt.
    # Antes do fix, o fallback "assento com 2 cartas" taguearia o VILÃO como hero (bug). Agora: hero_uid
    # persiste, o assento não casa -> hero_seat=None -> a mão (sem hero) é PULADA, nada de mark_hero.
    acc2 = _FakeAcc()
    b.acc = acc2
    _feed_hand(b, 2,
               {"200": {"seat": 0, "cards": [30, 45], "coins": 1000, "chips": 5, "role": ROLE_SB},
                "300": {"seat": 1, "cards": [], "coins": 1000, "chips": 10, "role": ROLE_BB}},
               prompt_uid=None)
    assert _mark_hero_seats(acc2) == []          # NÃO tagueou o vilão
    assert "on_dealer" not in _names(acc2)       # mão sem hero PULADA (não poluiu o H2N)
    assert b.hero_uid == 100                      # hero_uid persistido intacto


def test_datetime_do_header_e_UTC_nao_local():
    """BUG 02/12: o ts do jogo era renderizado em hora LOCAL (fromtimestamp sem tz) mas o cabeçalho
    H2N rotula ' UTC' -> header defasado do footer (_utc_stamp real). Agora é UTC. Compara contra a
    MESMA computação tz=utc (não hardcode) -> teste independe do fuso da máquina."""
    from datetime import datetime, timezone
    acc = _FakeAcc()
    b = SupremaHandBuilder(acc)
    ts_ms = 1764715801000
    b.feed({"event": "gamestart",
            "data": {"game_info": {"game_counter": 1, "dealer_seat": 0}, "ts": ts_ms,
                     "game_seat": {
                         "100": {"seat": 0, "cards": [30, 45], "coins": 1000, "chips": 5, "role": ROLE_SB},
                         "200": {"seat": 1, "cards": [], "coins": 1000, "chips": 10, "role": ROLE_BB}}}})
    b.feed({"event": "prompt", "uid": 100})
    b.feed({"event": "gameover", "data": {"game_result": {}}})
    rs = [k for (name, a, k) in acc.calls if name == "on_round_start"]
    assert rs, "on_round_start não chamado"
    esperado = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).strftime("%Y/%m/%d %H:%M:%S")
    assert rs[0].get("datetime") == esperado


def test_primeiras_maos_sem_prompt_ainda_usam_fallback():
    # ANTES do 1º prompt (hero_uid None), o fallback "assento com 2 cartas" resolve o hero normalmente.
    acc = _FakeAcc()
    b = SupremaHandBuilder(acc)
    _feed_hand(b, 1,
               {"100": {"seat": 0, "cards": [30, 45], "coins": 1000, "chips": 5, "role": ROLE_SB},
                "200": {"seat": 1, "cards": [], "coins": 1000, "chips": 10, "role": ROLE_BB}},
               prompt_uid=None)
    assert 0 in _mark_hero_seats(acc)            # sem prompt, mas aprendeu pelo assento com cartas


def test_mao_observada_vai_pro_acc_separado():
    # Fase 1 (Eduardo 30/11): com observed_acc, a mão PÓS-BUST (sem hero) é reconstruída no acc SEPARADO
    # (stats de vilão), SEM tocar o acc/H2N do hero.
    hero_acc = _FakeAcc()
    obs_acc = _FakeAcc()
    b = SupremaHandBuilder(hero_acc, observed_acc=obs_acc)
    _feed_hand(b, 1,                              # aprende o hero (uid 100) na mão 1
               {"100": {"seat": 0, "cards": [30, 45], "coins": 1000, "chips": 5, "role": ROLE_SB},
                "200": {"seat": 1, "cards": [], "coins": 1000, "chips": 10, "role": ROLE_BB}},
               prompt_uid=100)
    hero_acc.calls.clear()
    _feed_hand(b, 2,                              # mão 2 pós-bust: hero AUSENTE -> vai pro obs_acc
               {"200": {"seat": 0, "cards": [30, 45], "coins": 1000, "chips": 5, "role": ROLE_SB},
                "300": {"seat": 1, "cards": [], "coins": 1000, "chips": 10, "role": ROLE_BB}},
               prompt_uid=None)
    assert "on_dealer" in _names(obs_acc)        # reconstruída no acc OBSERVADO
    assert "on_hand_over" in _names(obs_acc)
    assert "on_dealer" not in _names(hero_acc)   # acc do hero INTACTO (nada da mão observada)
    assert _mark_hero_seats(obs_acc) == []       # mão observada não marca hero


def test_sem_observed_acc_mantem_descarte_antigo():
    # sem observed_acc, a mão pós-bust continua PULADA (preserva o comportamento legado).
    hero_acc = _FakeAcc()
    b = SupremaHandBuilder(hero_acc)             # observed_acc=None (default)
    _feed_hand(b, 1,
               {"100": {"seat": 0, "cards": [30, 45], "coins": 1000, "chips": 5, "role": ROLE_SB},
                "200": {"seat": 1, "cards": [], "coins": 1000, "chips": 10, "role": ROLE_BB}},
               prompt_uid=100)
    hero_acc.calls.clear()
    _feed_hand(b, 2,
               {"200": {"seat": 0, "cards": [30, 45], "coins": 1000, "chips": 5, "role": ROLE_SB},
                "300": {"seat": 1, "cards": [], "coins": 1000, "chips": 10, "role": ROLE_BB}},
               prompt_uid=None)
    assert "on_dealer" not in _names(hero_acc)   # pulada (comportamento antigo)


if __name__ == "__main__":
    for name in list(globals()):
        if name.startswith("test_"):
            globals()[name]()
            print("OK", name)
    print("TODOS PASSARAM")


def _feed_hand_showdown(b, counter, game_seat, result_seats, prompt_uid=None):
    """Como _feed_hand, mas o gameover carrega game_result.seats (cartas reveladas)."""
    b.feed({"event": "gamestart",
            "data": {"game_info": {"game_counter": counter, "dealer_seat": 0}, "ts": 1000,
                     "game_seat": game_seat}})
    if prompt_uid is not None:
        b.feed({"event": "prompt", "uid": prompt_uid})
    b.feed({"event": "gameover", "data": {"game_result": {"seats": result_seats}}})


def _showdown_calls(acc):
    return [(a, k) for (name, a, k) in acc.calls if name == "on_showdown"]


def test_builder_emite_cartas_de_vilao_no_showdown():
    # GAP #2: o builder decodifica game_result.seats e chama acc.on_showdown com as cartas do vilão.
    from suprema_state import decode_cards
    acc = _FakeAcc()
    b = SupremaHandBuilder(acc)
    _feed_hand_showdown(
        b, 1,
        {"100": {"seat": 0, "cards": [30, 45], "coins": 2000, "chips": 5, "role": ROLE_SB},
         "200": {"seat": 1, "cards": [44, 61], "coins": 0, "chips": 10, "role": ROLE_BB}},
        result_seats={"100": {"seat": 0, "cards": [30, 45], "coins": 2000},
                      "200": {"seat": 1, "cards": [44, 61], "coins": 0}},
        prompt_uid=100)
    calls = _showdown_calls(acc)
    assert calls, "builder nao chamou on_showdown"
    shown = calls[0][0][0]            # 1o arg posicional = lista shown
    by_seat = {d["seat"]: d["cards"] for d in shown}
    # vilao (seat 1) revelou -> cartas decodificadas presentes
    assert by_seat.get(1) == decode_cards([44, 61])
    assert len(by_seat[1]) == 2


def test_builder_omite_vilao_com_cartas_ocultas():
    # assento oculto ([0,0]) nao gera entrada em shown (nao inventa carta).
    acc = _FakeAcc()
    b = SupremaHandBuilder(acc)
    _feed_hand_showdown(
        b, 1,
        {"100": {"seat": 0, "cards": [30, 45], "coins": 2000, "chips": 5, "role": ROLE_SB},
         "200": {"seat": 1, "cards": [], "coins": 1000, "chips": 10, "role": ROLE_BB}},
        result_seats={"100": {"seat": 0, "cards": [30, 45], "coins": 2000},
                      "200": {"seat": 1, "cards": [0, 0], "coins": 1000}},
        prompt_uid=100)
    calls = _showdown_calls(acc)
    # pode ou nao chamar on_showdown (hero so), mas NUNCA deve listar o vilao oculto (seat 1)
    for (a, k) in calls:
        by_seat = {d["seat"]: d["cards"] for d in a[0]}
        assert 1 not in by_seat
