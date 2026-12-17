"""COCKPIT — F17 Passo 2: LEITOR DE REPLAY (read-only, DISPLAY-ONLY).

Reconstrói UMA mão em MEMÓRIA pelo MESMO pipeline do F14 (SupremaHandBuilder ->
HandAccumulator -> emit_hand), junta a ROTA DO CÉREBRO (logs/shadow/decisoes.jsonl,
agrupada por cockpit_panels.group_hands) pela CHAVE COMPOSTA do Passo 1
(table==roomID + ts na janela [gamestart,gameover] + hero_cards) e devolve um PAYLOAD
de render com FLAGS DE PARCIALIDADE (degradação honesta — nunca inventa carta/ação/pote).

Cercas (Regra 9 — dono = cockpit/Tracker):
  * NÃO escreve NADA novo: a reconstrução coleta e DESCARTA o texto Hand2Note (on_hand),
    NÃO toca o watcher/banco/.txt. A única escrita do cockpit é a MARCAÇÃO local, que
    segue pelo portão EXISTENTE cockpit_panels.set_hand_mark -> logs/cockpit_marks.json.
  * NÃO toca suprema_agente/executor/clique/advisors nem o decisoes.jsonl (só LÊ).
  * Fontes ausentes/ilegíveis -> payload vazio honesto (o cockpit segue de pé).

Junção aceita APROXIMADA (decisão do Eduardo, F17): em colisão (mais de uma mão física
candidata na mesma mesa/janela/cartas) marca `associacao_provavel` e NÃO afirma a rota.
hand-id compartilhado + ts em ms são candidato FUTURO (não abertos aqui).
Rota pós-flop é LACUNA DECLARADA no payload (o agente só loga pré-flop hoje; pós-flop SHADOW).
"""
from __future__ import annotations

import glob
import json
import os
from datetime import datetime, timezone

import cockpit_panels as _cp

_HERE = os.path.dirname(os.path.abspath(__file__))
_RAW_DIR = os.path.join(_HERE, "logs", "suprema_raw")

# tolerância nas bordas da janela: um clique logado pode cair pouco antes do gamestart
# ou pouco depois do gameover (latência de captura). 2s, igual à medição de homologação.
_PAD_MS = 2000.0


def _norm_cards(cards):
    if not cards:
        return None
    try:
        return tuple(sorted(str(x) for x in cards))
    except Exception:
        return None


def _is_roomish(table):
    """O `table` da decisão é um roomID da Suprema (casável com o raw)? (ex. 14625_51256684_12).
    Table-tag curto legado do PPPoker (ex. '29x3') NÃO casa com o raw Suprema -> junção fraca."""
    return isinstance(table, str) and table.count("_") >= 2


# ---------------------------------------------------------------------------
def _reconstruct_room(room, *, raw_dir=None, max_lines=4_000_000):
    """Reconstrói EM MEMÓRIA todas as mãos de UMA sala (roomID), capturando a janela de
    ts(ms) [gamestart..gameover] por game_counter. READ-ONLY; nada é escrito.

    Pré-filtra por substring do roomID ANTES de json.loads (o raw é grande) — só paga o
    parse das linhas daquela mesa. Devolve {suprema_hand_id: (hand_dict, tmin_ms, tmax_ms)}."""
    from hand_accumulator import HandAccumulator
    from suprema_hand_builder import SupremaHandBuilder

    raw_dir = raw_dir or _RAW_DIR
    if not room or not os.path.isdir(raw_dir):
        return {}

    collected = {}

    def on_hand(text, hand):
        # guarda o dict E o texto Hand2Note (consumido só em memória para o render NVT; não é
        # persistido — nenhum .txt é escrito, o watcher/banco não são tocados).
        collected[str(hand.get("hand_id"))] = (hand, text)

    acc = HandAccumulator(room="SupremaPoker", tournament_id="0",
                          table_tag=str(room), max_seats=9, on_hand=on_hand)
    obs = HandAccumulator(room="SupremaPoker", tournament_id="0",
                          table_tag=str(room), max_seats=9, on_hand=on_hand)
    builder = SupremaHandBuilder(acc, observed_acc=obs)

    windows = {}  # suprema_hand_id -> [tmin_ms, tmax_ms]
    room_s = str(room)
    n = 0
    for fp in sorted(glob.glob(os.path.join(raw_dir, "*.jsonl"))):
        try:
            fh = open(fp, encoding="utf-8")
        except OSError:
            continue
        with fh:
            for ln in fh:
                if room_s not in ln:                         # gate barato antes do parse
                    continue
                n += 1
                if n > max_lines:
                    break
                try:
                    o = json.loads(ln)
                except Exception:
                    continue
                m = o.get("msg") or {}
                if not isinstance(m, dict):
                    continue
                d = m.get("data") or {}
                if not isinstance(d, dict) or d.get("roomID") != room:
                    continue
                gc = (d.get("game_info") or {}).get("game_counter")
                tms = d.get("ts")
                if gc is not None and isinstance(tms, (int, float)):
                    w = windows.setdefault(str(gc), [tms, tms])
                    w[0] = min(w[0], tms)
                    w[1] = max(w[1], tms)
                builder.feed(m)
    for a in (acc, obs):
        try:
            a.on_hand_over()
        except Exception:
            pass

    out = {}
    for hid, (hand, text) in collected.items():
        w = windows.get(hid, [None, None])
        out[hid] = (hand, text, w[0], w[1])
    return out


# ---------------------------------------------------------------------------
def _reconstruct_rooms(rooms, *, raw_dir=None):
    """Como _reconstruct_room, mas para VÁRIAS salas num ÚNICO passe pelo raw (homologação).
    Devolve {room: {suprema_hand_id: (hand, tmin_ms, tmax_ms)}}. READ-ONLY."""
    from hand_accumulator import HandAccumulator
    from suprema_hand_builder import SupremaHandBuilder

    raw_dir = raw_dir or _RAW_DIR
    rooms = set(r for r in rooms if r)
    if not rooms or not os.path.isdir(raw_dir):
        return {}

    collected = {r: {} for r in rooms}
    windows = {r: {} for r in rooms}

    def mk(room):
        def _c(text, hand):
            collected[room][str(hand.get("hand_id"))] = (hand, text)
        return _c

    builders = {}
    for room in rooms:
        c = mk(room)
        acc = HandAccumulator(room="SupremaPoker", tournament_id="0",
                              table_tag=str(room), max_seats=9, on_hand=c)
        obs = HandAccumulator(room="SupremaPoker", tournament_id="0",
                              table_tag=str(room), max_seats=9, on_hand=c)
        builders[room] = SupremaHandBuilder(acc, observed_acc=obs)

    for fp in sorted(glob.glob(os.path.join(raw_dir, "*.jsonl"))):
        try:
            fh = open(fp, encoding="utf-8")
        except OSError:
            continue
        with fh:
            for ln in fh:
                try:
                    o = json.loads(ln)
                except Exception:
                    continue
                m = o.get("msg") or {}
                if not isinstance(m, dict):
                    continue
                d = m.get("data") or {}
                room = d.get("roomID") if isinstance(d, dict) else None
                if room not in builders:
                    continue
                gc = (d.get("game_info") or {}).get("game_counter")
                tms = d.get("ts")
                if gc is not None and isinstance(tms, (int, float)):
                    w = windows[room].setdefault(str(gc), [tms, tms])
                    w[0] = min(w[0], tms)
                    w[1] = max(w[1], tms)
                builders[room].feed(m)
    for room, b in builders.items():
        for a in (b.acc, b.observed_acc):
            try:
                a.on_hand_over()
            except Exception:
                pass

    out = {}
    for room in rooms:
        out[room] = {hid: (hand, text, *windows[room].get(hid, [None, None]))
                     for hid, (hand, text) in collected[room].items()}
    return out


def _positions(hand):
    """Rótulo de posição por assento a partir dos posts (SB/BB) + botão. Leve e honesto:
    BTN/SB/BB nomeados; demais ficam com o número do assento (sem chutar UTG/CO/HJ…)."""
    pos = {}
    btn = hand.get("button_seat")
    seat_of_player = {}
    for s in hand.get("seats", []):
        seat_of_player[str(s.get("player"))] = s.get("seat")
    for p in hand.get("posts", []):
        if p.get("kind") == "sb":
            pos[seat_of_player.get(str(p.get("player")))] = "SB"
        elif p.get("kind") == "bb":
            pos[seat_of_player.get(str(p.get("player")))] = "BB"
    if btn is not None:
        pos[btn] = "BTN"
    return pos


_STREET_ORDER = ("preflop", "flop", "turn", "river")


def _cumulative_board(board):
    """Board visível acumulado por rua: preflop=[] flop=3 turn=4 river=5."""
    flop = list(board.get("flop") or [])
    turn = list(board.get("turn") or [])
    river = list(board.get("river") or [])
    return {
        "preflop": [],
        "flop": flop,
        "turn": flop + turn,
        "river": flop + turn + river,
    }


def _physical_payload(hand):
    """Monta o payload de render a partir do `hand` dict do HandAccumulator (read-only)."""
    pos = _positions(hand)
    btn = hand.get("button_seat")
    hero = hand.get("hero")
    seats = []
    for s in hand.get("seats", []):
        seats.append(dict(
            seat=s.get("seat"), player=s.get("player"), chips=s.get("chips"),
            pos=pos.get(s.get("seat")), is_button=(s.get("seat") == btn),
            is_hero=(hero is not None and str(s.get("player")) == str(hero))))

    boards = _cumulative_board(hand.get("board") or {})
    posts_total = sum(int(p.get("amount") or 0) for p in hand.get("posts", []))

    streets = []
    running = posts_total                                    # pote derivado: posts + fichas que entram
    for st in _STREET_ORDER:
        acts = hand.get("streets", {}).get(st)
        board_here = boards.get(st, [])
        # inclui a rua se houve AÇÃO nela OU se o board já mostra cartas dessa rua (runout de
        # all-in: board surge rua a rua mesmo sem aposta). Pré-flop entra sempre.
        if not acts and st != "preflop" and not board_here:
            continue
        rows = []
        for a in (acts or []):
            amt = int(a.get("amount") or 0)                  # 'amount' já é o INCREMENTO (delta) que vai ao pote
            if a.get("action") in ("calls", "bets", "raises", "all-in"):
                running += amt
            rows.append(dict(
                player=a.get("player"), action=a.get("action"), amount=(amt or None),
                to=a.get("to"), all_in=(a.get("action") == "all-in"),
                is_hero=(hero is not None and str(a.get("player")) == str(hero)),
                pot_after=running))
        streets.append(dict(street=st, board=boards.get(st, []), actions=rows,
                            pot_after=running))

    return dict(
        suprema_hand_id=hand.get("hand_id"), datetime=hand.get("datetime"),
        table=hand.get("table_tag") if hand.get("table_tag") else None,
        button_seat=btn, max_seats=hand.get("max_seats"),
        hero=hero, hero_cards=list(hand.get("hero_cards") or []),
        seats=seats, posts_total=posts_total, streets=streets,
        showdown=list(hand.get("shown") or []),
        total_pot=hand.get("total_pot"), collected=list(hand.get("collected") or []),
        uncalled=hand.get("uncalled"))


def _route_has_postflop(route):
    return any((r.get("street") in ("flop", "turn", "river")) for r in (route or []))


def _physical_has_postflop(physical):
    if not physical:
        return False
    return any(s.get("street") in ("flop", "turn", "river") and s.get("actions")
               for s in physical.get("streets", []))


# ---------------------------------------------------------------------------
def build_replay(hand_id, *, decisoes_path=None, raw_dir=None, limit=4000):
    """PAYLOAD de replay de UMA mão (clique na lista "Mãos & Rotas").

    `hand_id` = o id do cockpit (sha1 de table|1ª_ts|hero_cards, de group_hands). Caminho:
      1. reagrupa o decisoes.jsonl e acha a mão (rota do cérebro + table + janela + hero_cards);
      2. reconstrói EM MEMÓRIA as mãos daquela sala e junta pela chave composta;
      3. devolve {hand_id, matched, physical, route, flags}. Tolerante: parte ausente -> flag.
    """
    recs = _cp.read_decisoes(decisoes_path, limit=limit)
    groups = _cp.group_hands(recs)
    group = next((g for g in groups if g.get("hand_id") == str(hand_id)), None)
    if group is None:
        return dict(hand_id=str(hand_id), matched="sem_mao", physical=None, route=[],
                    flags=dict(mao_desconhecida=True),
                    source="logs/shadow/decisoes.jsonl (grupo não encontrado)")

    route = group.get("route") or []
    table = group.get("table")
    hero_cards = group.get("hero_cards")
    hc_norm = _norm_cards(hero_cards)

    # registros EXATOS desta mão (mesma segmentação de group_hands) -> game_counter(s) + janela.
    grecs = _group_records(str(hand_id), recs)
    frames_exact = _frames_of(grecs)          # {str(game_counter)} logado como `frame`
    span = _span_of(grecs)

    flags = dict(
        hero_cards_nd=False, hero_desconhecido=False,
        rota_posflop_ausente=False, associacao_provavel=False,
        sem_mao_fisica=False, table_nao_casavel=(not _is_roomish(table)))

    physical = None
    hand_text = None
    matched = "sem_mao"
    candidatos = 0
    join = None

    if _is_roomish(table):
        hands = _reconstruct_room(table, raw_dir=raw_dir)
        # ---- 1) CHAVE EXATA: frame == game_counter == hand_id da reconstrução (F21) ----
        # `frame` no decisoes.jsonl é state['hand_id'] (suprema_agente.py:493), que é o
        # game_counter da Suprema (suprema_state.py:648). Casa 1:1 por id, SEM janela.
        exact = {fr: hands[fr] for fr in frames_exact if fr in hands}
        if len(exact) == 1:
            fr, (hand, text, _wmin, _wmax) = next(iter(exact.items()))
            physical = _physical_payload(hand); hand_text = text
            matched = "1a1"; join = "game_counter"; candidatos = 1
        elif len(exact) > 1 and span is not None:
            # grupo com >1 game_counter (mãos fundidas): ancora no id, desempata por janela, SINALIZA.
            center = (span[0] + span[1]) / 2.0
            pick = min(exact.values(), key=lambda v: abs(((v[2] + v[3]) / 2.0) - center) if v[2] is not None else 1e18)
            physical = _physical_payload(pick[0]); hand_text = pick[1]
            matched = "provavel"; join = "game_counter"; candidatos = len(exact)
            flags["associacao_provavel"] = True
        elif span is not None:
            # ---- 2) FALLBACK aproximado (só quando falta o id): ts±2s + hero_cards ----
            # Rebaixado: SEMPRE `associacao_provavel` (não é id-exato -> associação, não certeza).
            tmin, tmax = span
            cands = []
            for hid, (hand, text, wmin, wmax) in hands.items():
                if wmin is None or wmax is None:
                    continue
                if (wmin - _PAD_MS) <= tmax and tmin <= (wmax + _PAD_MS):
                    cands.append((hid, hand, text, wmin, wmax))
            if hc_norm is not None:
                with_cards = [c for c in cands if _norm_cards(c[1].get("hero_cards")) == hc_norm]
                if with_cards:
                    cands = with_cards
            candidatos = len(cands)
            if candidatos >= 1:
                center = (tmin + tmax) / 2.0
                cands.sort(key=lambda c: abs(((c[3] + c[4]) / 2.0) - center))
                physical = _physical_payload(cands[0][1]); hand_text = cands[0][2]
                matched = "provavel"; join = "janela"
                flags["associacao_provavel"] = True
            else:
                flags["sem_mao_fisica"] = True
        else:
            flags["sem_mao_fisica"] = True
    else:
        flags["sem_mao_fisica"] = True

    # flags de parcialidade a partir do que a mão física revelou
    if physical is not None:
        if not physical.get("hero_cards"):
            flags["hero_cards_nd"] = True
        if not physical.get("hero"):
            flags["hero_desconhecido"] = True
        if _physical_has_postflop(physical) and not _route_has_postflop(route):
            flags["rota_posflop_ausente"] = True

    return dict(
        hand_id=str(hand_id), matched=matched, candidatos=candidatos,
        physical=physical, route=route, flags=flags,
        table=table, hero_cards=hero_cards, join=join,
        # hand_text = Hand2Note (emit_hand) da mão casada: a PONTE para o renderizador NVT
        # (NVTReplay.parseHand). Reconstruído em memória; não é persistido em lugar nenhum.
        hand_text=hand_text,
        source="logs/suprema_raw/*.jsonl (reconstrução em memória) + logs/shadow/decisoes.jsonl (rota)")


def _group_records(target_hand_id, recs, gap_s=600):
    """Registros do decisoes.jsonl que pertencem À MÃO `target_hand_id`, replicando EXATAMENTE a
    segmentação de cockpit_panels.group_hands (nova mão quando a mesa muda, as cartas do hero
    mudam, ou o intervalo passa de gap_s). Devolve a lista de registros crus da mão (ou [])."""
    from datetime import datetime as _dt
    seq = sorted(recs, key=lambda r: (_cp._ts_of(r) or _dt.min))
    groups = []
    cur = None
    for rec in seq:
        t = _cp._ts_of(rec)
        table = rec.get("table")
        hc = rec.get("hero_cards")
        new = cur is None
        if not new:
            last = cur[-1]
            lt = _cp._ts_of(last)
            gap = (t - lt).total_seconds() if (t and lt) else 0
            lhc = last.get("hero_cards")
            if (table != last.get("table")
                    or (hc and lhc and hc != lhc)
                    or (gap and gap > gap_s)):
                new = True
        if new:
            cur = []
            groups.append(cur)
        cur.append(rec)
    for g in groups:
        first = g[0]
        if _cp._hand_id(first.get("table"), first.get("ts"), first.get("hero_cards")) == str(target_hand_id):
            return g
    return []


def _frames_of(records):
    """Conjunto de game_counters (str) das decisões — o campo `frame` é state['hand_id'] ==
    game_counter (suprema_agente.py:493 / suprema_state.py:648). Casa 1:1 com hand_id da reconstrução."""
    out = set()
    for r in records:
        fr = r.get("frame")
        if fr is not None:
            out.add(str(fr))
    return out


def _span_of(records):
    """Intervalo [tmin_ms, tmax_ms] (ms) das decisões — fallback aproximado quando falta o id."""
    ts_list = []
    for r in records:
        t = _cp._ts_of(r)
        if t is not None:
            ts_list.append(t.replace(tzinfo=timezone.utc).timestamp() * 1000.0)
    if not ts_list:
        return None
    return (min(ts_list), max(ts_list))


# ---------------------------------------------------------------------------
def measure_join(*, decisoes_path=None, raw_dir=None, limit=None, verbose=False):
    """HOMOLOGAÇÃO: mede a taxa de junção em dados REAIS da mesma sessão (decisoes x raw).
    Devolve {total, casou_1a1, assoc_provavel, sem_casar, sala_sem_raw, colisao_pct}.
    READ-ONLY; nada é escrito. Reconstrói só as salas roomID-style presentes no decisoes."""
    import collections
    recs = _cp.read_decisoes(decisoes_path, limit=limit or 10_000_000)
    rooms = set(r.get("table") for r in recs if _is_roomish(r.get("table")))
    # reconstrói todas as salas roomID-style num ÚNICO passe pelo raw
    room_hands = _reconstruct_rooms(rooms, raw_dir=raw_dir)

    stat = collections.Counter()
    for o in recs:
        room = o.get("table")
        if not _is_roomish(room):
            continue
        hands = room_hands.get(room) or {}
        if not hands:
            stat["sala_sem_raw"] += 1
            continue
        # ---- 1) CHAVE EXATA: frame (== game_counter == hand_id) presente na reconstrução ----
        fr = o.get("frame")
        if fr is not None and str(fr) in hands:
            stat["casou_exato"] += 1
            continue
        # ---- 2) FALLBACK aproximado (só quando falta o id): ts±2s + hero_cards ----
        t = _cp._ts_of(o)
        if t is None:
            stat["decisao_sem_ts"] += 1
            continue
        dms = t.replace(tzinfo=timezone.utc).timestamp() * 1000.0
        dc = _norm_cards(o.get("hero_cards"))
        inwin = [(hid, h) for hid, (h, _txt, wmin, wmax) in hands.items()
                 if wmin is not None and (wmin - _PAD_MS) <= dms <= (wmax + _PAD_MS)]
        if dc is not None:
            wc = [(hid, h) for hid, h in inwin if _norm_cards(h.get("hero_cards")) == dc]
            if wc:
                inwin = wc
        n = len(inwin)
        # fallback é SEMPRE associação provável (não é id-exato); sem candidato = sem casar.
        stat["assoc_provavel" if n >= 1 else "sem_casar"] += 1

    casadas = stat["casou_exato"] + stat["assoc_provavel"]
    rep = dict(stat)
    rep["total"] = sum(stat.values())
    rep["exato_pct"] = round(100.0 * stat["casou_exato"] / casadas, 2) if casadas else None
    rep["provavel_pct"] = round(100.0 * stat["assoc_provavel"] / casadas, 2) if casadas else None
    if verbose:
        for k, v in rep.items():
            print("  %-16s %s" % (k, v))
    return rep


if __name__ == "__main__":  # python replay_reader.py  -> roda a medição de homologação
    import argparse
    ap = argparse.ArgumentParser(description="F17 replay reader — medição de junção (read-only).")
    ap.add_argument("--decisoes", default=None)
    ap.add_argument("--raw", default=None)
    a = ap.parse_args()
    print("=== F17 medição de junção (mesma sessão, read-only) ===")
    measure_join(decisoes_path=a.decisoes, raw_dir=a.raw, verbose=True)
