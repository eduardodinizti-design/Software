"""TESTE DE FIAÇÃO PONTA A PONTA (offline, sem Frida, sem clique real) — PASSO 1 (T1) da ordem
do Eduardo, desenho no fecho da auditoria 8c87740
(docs/laudo_suprema_1512/AUDITORIA_PONTA_A_PONTA_SUPREMA_2026-12-15.md).

Exercita o CAMINHO REAL de produção:
    on_message (reconstruído: router.feed_json -> table -> on_state)
      -> make_on_state  (assistir_suprema)
      -> make_auto_emit (suprema_agente)  [decide + anti-thrash + ENFILEIRA]
      -> _click_worker  (suprema_agente)  [think->visão->roteio->CLIQUE]
com GRAVADOR DE CLIQUES no lugar do cursor, barra de visão sintética fixa, _human_delay->0, e
REPLAY frame a frame do FIXTURE DE OURO (evidence_fase5_2026-12-15/suprema_raw.jsonl) usando o
RELÓGIO VIRTUAL dos próprios frames (data.ts).

EIXOS (atualizado no Passo 2):
  - VEZ (V1+V2, morte pós-flop): VERDE após o Passo 2 — relógio consultivo, board ingerido do
    moveturn, spot-gate invalida na troca de rua, abstenção nomeada. (No Passo 1 este eixo provou o
    defeito REPROVANDO: ~46s sem engajamento no turn do 4dKd.)
  - RUA (V3, clique em rua stale): VERDE após o Passo 3 — a re-validação do _click_worker agora
    compara o board da decisão com o board vivo e ABORTA se a rua avançou.
  - SUBIDA (S1/S2, RECUSADO + limpeza cega ao frozen): VERMELHO de propósito — conserto no Passo 4
    (test_suprema_bringup_frozen.py).
"""
from __future__ import annotations

import json
import os
import queue
import threading
import time

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(_HERE, "docs", "laudo_suprema_1512",
                       "evidence_fase5_2026-12-15", "suprema_raw.jsonl")

VEZ_LATENCY_MAX_S = 10.0   # vez reconhecida em até 10s (pré-flop real: 1-5s). Turn morto: ~46s.


def _load_fixture():
    rows = []
    with open(FIXTURE, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                pass
    return rows


def _patch_click_layer(mp):
    """Substitui a CAMADA DE CLIQUE/VISÃO por gravadores (nunca mexe no cursor nem na tela).
    Barra de ação SINTÉTICA fixa -> route_click_screen devolve uma coord conhecida."""
    import suprema_agente as AG
    import suprema_click as C
    import suprema_action_vision as AV
    import suprema_lobby_guard as LG
    import suprema_evidence as EV
    import screen_count as SCN
    import contextlib

    clicks = []   # cada clique REAL que a camada executaria (gravado, não clicado)

    def _rec_sendinput(x, y, speed_factor=None):
        clicks.append({"kind": "sendinput", "x": int(x), "y": int(y), "t": time.time()})

    def _rec_execute(plan, hwnd, **kw):
        act = (plan or {}).get("action")
        clicks.append({"kind": "execute", "action": act, "t": time.time()})
        return {"action": act, "clicked": True, "reason": "REC_EXECUTE"}

    mp.setattr(AG, "_human_delay", lambda *a, **k: 0.0, raising=False)
    mp.setattr(AG, "click_lock", lambda *a, **k: contextlib.nullcontext(), raising=False)
    mp.setattr(C, "_click_sendinput", _rec_sendinput, raising=False)
    mp.setattr(C, "execute", _rec_execute, raising=False)
    mp.setattr(C, "client_rect_screen", lambda hwnd: (0, 0, 0, 0), raising=False)   # pula ImageGrab
    mp.setattr(AV, "window_detect", lambda *a, **k: {"synthetic": True}, raising=False)
    mp.setattr(AV, "window_detect_columns", lambda *a, **k: [], raising=False)
    mp.setattr(AV, "preclick_allows", lambda action, det: (True, ""), raising=False)
    mp.setattr(AV, "route_click_screen", lambda det, action: (100, 200), raising=False)
    mp.setattr(LG, "window_is_clean_table", lambda *a, **k: True, raising=False)
    mp.setattr(EV, "save_click_shot", lambda *a, **k: None, raising=False)
    mp.setattr(EV, "save_abstain_shot", lambda *a, **k: None, raising=False)
    mp.setattr(SCN, "total", lambda *a, **k: 1, raising=False)
    mp.setattr(SCN, "report", lambda *a, **k: None, raising=False)
    return clicks


def _replay(mp):
    """Roda o caminho real sobre o fixture. Devolve (timeline, enqueues, clicks).
    timeline: por frame -> {i, ts, event, cd_seat, has_actions, hand_id, board_len, hero_turn_active}
    enqueues: cada auto_emit->click_q.put -> {ts, hand_id, act, board_len}
    """
    import suprema_multi as SM
    import suprema_agente as AG
    from assistir_suprema import load_advisor, make_on_state
    from bot_control import BotControl

    clicks = _patch_click_layer(mp)
    rows = _load_fixture()
    assert rows, "fixture de ouro vazio/não encontrado: %s" % FIXTURE

    ROOM_SENTINEL = {}     # resolvido no 1º frame com sala
    router = SM.SupremaRouter(bb_chips=600)
    order = SM.RoomOrder()
    control = BotControl()
    control.resume()       # RUNNING (arma o enfileiramento)
    advisor = load_advisor()

    enqueues = []
    _cur_board_len = {"n": 0}
    _cur_frame_i = {"v": -1}

    class _RecQ(queue.Queue):
        def put(self, item, *a, **k):
            try:
                act = item[6]
                hand_id = item[10][1] if (len(item) > 10 and item[10]) else None
            except Exception:
                act, hand_id = None, None
            enqueues.append({"ts": _cur_frame_ts["v"], "i": _cur_frame_i["v"],
                             "hand_id": hand_id, "act": act, "board_len": _cur_board_len["n"]})
            super().put(item, *a, **k)

    click_q = _RecQ()
    _cur_frame_ts = {"v": 0.0}
    stop = threading.Event()
    stats = {"acoes": 0}
    threading.Thread(target=AG._click_worker, args=(click_q, stats, stop), daemon=True).start()

    # ENGAJAMENTO do cérebro por frame: a vez do hero é HONRADA se produzir OU uma DECISÃO (auto_emit
    # chamado — inclui FOLD, que NÃO enfileira clique) OU uma ABSTENÇÃO NOMEADA (V2a: on_state loga o
    # motivo e espera, "sem inventar estado"). A MORTE era o SILÊNCIO (nem uma nem outra). Datado por
    # frame i.
    engagements = []

    # on_state POR SALA (produção cria 1 por sala; o fixture é 1 mesa só)
    on_states = {}

    def _get_on_state(room):
        os_ = on_states.get(room)
        if os_ is None:
            auto = AG.make_auto_emit(
                1, armed=True, delay=0.0, stats=stats, room=room,
                room_index_fn=(lambda: 0), n_rooms_fn=(lambda: 1),
                control=control, overlay=None, click_q=click_q, shadow=None,
                revalidate_fn=(lambda r=room: _live_snap(r)),
                tile_index_fn=(lambda: 0), tile_count_fn=(lambda: 1))

            def _rec_emit(state, advice, plan, hero, _auto=auto):
                engagements.append({"i": _cur_frame_i["v"], "ts": _cur_frame_ts["v"],
                                    "kind": "decisao", "act": (plan or {}).get("action")})
                return _auto(state, advice, plan, hero)

            os_ = make_on_state(advisor, emit=_rec_emit, stats=stats)
            on_states[room] = os_
        return os_

    def _live_snap(room):
        t = router.table(room)
        if t is None:
            return None
        st, _r = t.to_table_state()
        if st is None:
            return None
        return (st.get("hand_id"), (st.get("to_call") or {}).get("to_call_bb"))

    timeline = []
    last_cd_seat = {"v": None}      # relógio AUTORITATIVO corrente (= _turn_seat da produção)
    for i, d in enumerate(rows):
        msg = d.get("msg") or {}
        room = SM.room_of(msg)
        data = msg.get("data") or {}
        ev = msg.get("event")
        cd = data.get("countdown")
        cd_seat = cd.get("seat") if isinstance(cd, dict) else None
        if isinstance(cd_seat, int):
            last_cd_seat["v"] = cd_seat     # mesma regra de suprema_state.py:222-223
        gp = data.get("gamer_prompt")
        has_actions = bool(gp) and any(v for v in (gp or {}).values())
        _cur_frame_ts["v"] = SM.event_ts(msg) or (float(d.get("ts")) if d.get("ts") else 0.0)
        if room is None:
            continue
        order.touch(room, SM.event_ts(msg))
        router.feed_json(msg)
        t = router.table(room)
        if t is None:
            continue
        _cur_board_len["n"] = len(t.board)
        _cur_frame_i["v"] = i
        hid = None
        try:
            st, _r = t.to_table_state()
            hid = st.get("hand_id") if st else None
        except Exception:
            hid = None
        timeline.append({"i": i, "ts": _cur_frame_ts["v"], "event": ev, "cd_seat": cd_seat,
                         "clock_seat": last_cd_seat["v"],
                         "has_actions": has_actions, "hand_id": hid,
                         "board_len": len(t.board), "hero_seat": t.hero_seat,
                         "hero_turn_active": bool(getattr(t, "hero_turn_active", False))})
        _before_abst = stats.get("abstencao_nomeada", 0)
        _get_on_state(room)(t)
        if stats.get("abstencao_nomeada", 0) > _before_abst:
            engagements.append({"i": i, "ts": _cur_frame_ts["v"], "kind": "espera_nomeada",
                                "act": None})

    # drena o worker (think=0; sem IO real)
    deadline = time.time() + 10.0
    while not click_q.empty() and time.time() < deadline:
        time.sleep(0.02)
    time.sleep(0.2)
    stop.set()
    return timeline, enqueues, clicks, engagements


def _live_turn_spans(timeline):
    """SPANS de vez do hero pela VERDADE DA PRODUÇÃO: trechos contíguos em que o flag
    `hero_turn_active` está True (= a produção reconheceu a vez; ligado por um prompt real com
    ações, suprema_state.py:224-234). Um span que ABRE com um prompt real e FECHA (o flag volta a
    False, tipicamente por um countdown.seat de vilão, :235-236) representa uma vez do hero que o
    sistema teve na mão. Datado por board_len na abertura. Não usa to_table_state (None no defeito)
    nem o relógio ambíguo (evita pré-ação e cross-hand)."""
    spans = []
    cur = None
    for e in timeline:
        if e["hero_turn_active"]:
            if cur is None:
                cur = {"i0": e["i"], "i1": e["i"], "ts": e["ts"],
                       "board_len": e["board_len"], "had_prompt": e["has_actions"]}
            else:
                cur["i1"] = e["i"]
                cur["had_prompt"] = cur["had_prompt"] or e["has_actions"]
        else:
            if cur is not None:
                spans.append(cur)
                cur = None
    if cur is not None:
        spans.append(cur)
    # só vezes REAIS: o span foi aberto/sustentado por um prompt com ações (não um flag stale).
    return [s for s in spans if s["had_prompt"]]


def test_e2e_vez_do_hero_nunca_fica_sem_decisao(monkeypatch):
    """VEZ (V1+V2 — morte pós-flop): toda vez REAL do hero (hero_turn_active=True, aberta por prompt
    com ações) tem de produzir ENGAJAMENTO do cérebro em até VEZ_LATENCY_MAX_S — uma DECISÃO
    (auto_emit; inclui FOLD, que não enfileira clique) OU uma ABSTENÇÃO NOMEADA (V2a: loga o motivo e
    espera, sem inventar estado). A MORTE era o SILÊNCIO: o turn do 4dKd ficava ~46s sem engajamento.
    VERDE após o Passo 2 (relógio consultivo + board do moveturn + spot-gate por rua + abstenção
    nomeada). Era este o eixo que o Passo 1 provou REPROVANDO."""
    timeline, enqueues, clicks, engagements = _replay(monkeypatch)
    spans = _live_turn_spans(timeline)
    assert spans, "o fixture não expôs nenhuma vez do hero (replay quebrado)"
    print("[e2e] spans de vez=%d | engajamentos=%d (decisões+esperas) | enfileiradas=%d | cliques=%d"
          % (len(spans), len(engagements), len(enqueues), len(clicks)))

    # CONSTRAINT GÊMEA (não regredir 29/11): nenhum CLIQUE enfileirado FORA de um span de vez.
    span_frames = set()
    for s in spans:
        span_frames.update(range(s["i0"], s["i1"] + 1))
    fora_da_vez = [q["i"] for q in enqueues if q["i"] not in span_frames]
    assert not fora_da_vez, (
        "CLIQUE enfileirado FORA da vez do hero (frames %s) -- regressão 29/11 (clique fora da vez). "
        "A vez só liga por prompt real (relógio não-vilão) e só desliga por prova positiva." % fora_da_vez)

    # VEZ HONRADA: entre ABRIR a vez (span) e a PRÓXIMA vez reconhecida, o 1º engajamento tem de sair
    # em até VEZ_LATENCY_MAX_S (relógio do fixture). Janela = [abertura_k, abertura_{k+1}) -> não cruza
    # mãos. Sem engajamento na janela OU latência alta = vez MORTA (silêncio) = o defeito.
    STREET = {0: "PRE", 3: "FLOP", 4: "TURN", 5: "RIVER"}
    spans = sorted(spans, key=lambda s: s["i0"])
    violations = []
    for k, s in enumerate(spans):
        nxt = spans[k + 1]["ts"] if k + 1 < len(spans) else float("inf")
        cand = [e["ts"] for e in engagements if e["i"] >= s["i0"] and e["ts"] < nxt]
        lat = (min(cand) - s["ts"]) if cand else float("inf")
        if lat > VEZ_LATENCY_MAX_S:
            violations.append((s["i0"], STREET.get(s["board_len"], "?"),
                               ("inf" if lat == float("inf") else round(lat, 1))))
    assert not violations, (
        "VEZ do hero SEM ENGAJAMENTO — (frame_abertura, rua, latência_s até 1º engajamento): %s "
        "-- morte pós-flop: a produção reconheceu a vez do hero mas o cérebro ficou calado (nem "
        "decisão nem abstenção nomeada) por mais de %ss. Esperado VERDE após o Passo 2: relógio "
        "consultivo (suprema_state.py turn-gate), board ingerido do moveturn (board defasado), "
        "spot-gate invalida na troca de rua (assistir_suprema.py _SpotGate) e abstenção nomeada "
        "(assistir_suprema.py on_state)." % (violations, VEZ_LATENCY_MAX_S))


def test_e2e_rua_worker_aborta_troca_de_rua_stale(monkeypatch):
    """RUA (V3): o _click_worker re-valida CALL/CHECK/RAISE/ALL_IN por (hand_id, to_call) E AGORA pela
    RUA (board). Enfileira uma decisão de CHECK do TURN (board=4) e, no instante do clique, a mão JÁ
    está no RIVER (mesma hand_id, to_call 0, board=5). O worker tem de ABORTAR (rua avançou), sem
    clicar e sem re-enfileirar. VERDE após o Passo 3. (No Passo 1/2 este eixo REPROVAVA: clicava a rua
    velha.)"""
    import suprema_agente as AG
    import suprema_act as A
    clicks = _patch_click_layer(monkeypatch)

    q = queue.Queue()
    stop = threading.Event()
    stats = {"acoes": 0}
    HAND = 999001
    # revalidate devolve o VIVO: mesma mão, nada a pagar, MAS board=5 (river) — a rua avançou desde a
    # decisão (board=4, turn). O contrato V3 (3-tupla) carrega a rua e o worker aborta.
    revalidate_fn = lambda: (HAND, 0.0, 5)
    plan = {"action": A.CHECK, "chips": None, "preset": None}
    # tupla IDÊNTICA à que auto_emit enfileira (suprema_agente.py): 11º campo = (fn, mão, board_decidido)
    item = (time.time(), plan, 1, 0, 1, True, A.CHECK, 0.0, 0.0, "[e2e]",
            (revalidate_fn, HAND, 4), 0, 1)

    th = threading.Thread(target=AG._click_worker, args=(q, stats, stop), daemon=True)
    th.start()
    q.put(item)
    deadline = time.time() + 5.0
    while q.unfinished_tasks and time.time() < deadline:
        time.sleep(0.02)
    time.sleep(0.3)
    stop.set()

    assert not clicks, (
        "worker CLICOU um CHECK do turn com a mão já no river (cliques=%s) -- V3: a re-validação "
        "anti-stale precisa ABORTAR quando a rua avança (board decidido=4 < board vivo=5)." % clicks)
