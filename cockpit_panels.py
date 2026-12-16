"""COCKPIT — Passo 2 (F2 Tracker/HUD): leitores READ-ONLY + marcação LOCAL do painel.

Esta é a camada de DISPLAY e MARCAÇÃO dos painéis do cockpit (Tracker/HUD). É dona do
`painel_cockpit` (Regra 9) e **não toca o caminho vivo**: só LÊ logs/métricas e grava a
marcação do operador num arquivo PRÓPRIO do cockpit.

Painéis (build_* abaixo):
  (a) MÃOS com ROTAS        — `logs/shadow/decisoes.jsonl` (rota do cérebro por rua) agrupado
                              em mãos + resumo do histórico H2N (henrique_stats, read-only).
  (b) JOGADORES             — `exploit_db.json` (via field_live.load_exploit_db, SOMENTE LEITURA)
                              + tag manual (player_tags, read-only) + plano (tag_plan) + a
                              "lei das cores" (convenção de DISPLAY do cockpit — ver LEI_DAS_CORES).
  (c) HUD central           — estado vivo + assentos->stats da NOSSA base + últimas decisões.
  (d) TORNEIOS coerentes    — buy-in -> posição/queda -> lucro, com fase e PKO (bounty).

PORTÃO ABSOLUTO (não ultrapassado aqui): ESCREVER tag de volta em `exploit_db.json` (a base que
o AGENTE lê) — e também em `logs/player_tags.json`, que o agente consome via tag_plan/bot_exploit —
é um SUB-PASSO SEPARADO com portão da Camille. A marcação do cockpit ("favoritar"/"marcar") é
estado LOCAL do painel, gravado em `logs/cockpit_marks.json` (arquivo PRÓPRIO do cockpit), NUNCA
nessas bases. `set_player_mark` abaixo grava SÓ nesse arquivo local.

Tudo é tolerante: fonte ausente/ilegível -> forma vazia (o servidor segue de pé, como na FASE 1).
Imports dos módulos de dado são LAZY (dentro das funções) p/ nunca derrubar o cockpit no import.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
_LOGS = os.path.join(_HERE, "logs")

# Fontes (todas SOMENTE LEITURA) -------------------------------------------------------------
_DECISOES = os.path.join(_LOGS, "shadow", "decisoes.jsonl")
_EXPLOIT_DB = os.path.join(_HERE, "exploit_db.json")
_PLAYER_TAGS = os.path.join(_LOGS, "player_tags.json")
_ESTADO = os.path.join(_LOGS, "estado_mesa.json")
_LIVE_SEATS = os.path.join(_LOGS, "live_seats.json")

# Marcação do cockpit — arquivo PRÓPRIO, NUNCA exploit_db.json / player_tags.json (ver PORTÃO).
_MARKS = os.path.join(_LOGS, "cockpit_marks.json")


# ======================================================================= lei das cores (DISPLAY)
# Convenção de cor do cockpit (o laudo confirma: NÃO há cor-por-tag no código do agente; a cor é
# uma camada de APRESENTAÇÃO, dona do cockpit). MAPA EXATO da LEI DAS CORES (Eduardo):
#   🟡 amarelo = bot   ·  🔴 vermelho = amigo  ·  🟣 roxo = fish  ·  🔵 azul = reg
#   🟠 laranja = maníaco  ·  ⬜ branco/cinza = nit / durinho  ·  🟢 verde = RESERVADO (nenhuma tag)
#
# As CHAVES abaixo são a tag CANÔNICA (tag_plan.canonical): 'bot'->'bote' e 'reg'->'bom' casam 1:1
# com o vocabulário canônico do tag_plan; os demais rótulos da LEI (amigo/fish/maníaco/nit/durinho)
# NÃO têm tag canônica no tag_plan — ficam com o próprio rótulo como chave (ponto de decisão do
# Eduardo, ver reporte). 'station' e 'nvt' (canônicos do tag_plan) NÃO estão na LEI -> cinza (default).
LEI_DAS_CORES = {
    "bote": "yellow",      # 🟡 bot  (canônico via alias bot->bote)
    "amigo": "red",        # 🔴 amigo (sem tag canônica no tag_plan)
    "fish": "purple",      # 🟣 fish  (sem tag canônica no tag_plan)
    "bom": "blue",         # 🔵 reg   (canônico via alias reg->bom)
    "maníaco": "orange",   # 🟠 maníaco (sem tag canônica no tag_plan)
    "nit": "white",        # ⬜ nit    (sem tag canônica no tag_plan)
    "durinho": "white",    # ⬜ durinho (sem tag canônica no tag_plan)
}
# 🟢 "green" é RESERVADO: nunca é valor de nenhuma tag nesta tabela.
_COLOR_DEFAULT = "gray"    # tag fora da LEI (ex.: station, nvt, custom) / sem tag


def color_for_tag(tag):
    """Cor de DISPLAY (lei das cores) p/ uma tag. Canonicaliza o alias (bot->bote, reg->bom) via
    tag_plan quando disponível; rótulo fora da LEI / None -> cinza. Verde é reservado (nunca sai aqui)."""
    if not tag:
        return _COLOR_DEFAULT
    canon = _canonical(tag) or str(tag).strip().lower()
    return LEI_DAS_CORES.get(canon, _COLOR_DEFAULT)


# ======================================================================= marcação (estado LOCAL)
_MARKS_EMPTY = {"hands": {}, "players": {}}


def load_marks(path=None):
    """Marcação local do cockpit {'hands':{id:{...}}, 'players':{pid:{...}}}. Ausente -> vazio."""
    try:
        with open(path or _MARKS, encoding="utf-8") as fh:
            d = json.load(fh)
        if not isinstance(d, dict):
            return dict(hands={}, players={})
        return {"hands": dict(d.get("hands") or {}), "players": dict(d.get("players") or {})}
    except Exception:
        return dict(hands={}, players={})


def _save_marks(data, path=None):
    """Grava a marcação local (atômico tmp+replace). SÓ no arquivo do cockpit (ver PORTÃO)."""
    p = path or _MARKS
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, p)
    return data


def set_hand_mark(hand_id, *, fav=None, note=None, path=None):
    """Favorita/marca uma MÃO (display local). fav/note opcionais; devolve o registro gravado."""
    hid = str(hand_id or "").strip()
    if not hid:
        raise ValueError("hand_id ausente")
    data = load_marks(path)
    rec = dict(data["hands"].get(hid) or {})
    if fav is not None:
        rec["fav"] = bool(fav)
    if note is not None:
        rec["note"] = str(note)
    rec["updated"] = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    data["hands"][hid] = rec
    _save_marks(data, path)
    return {"ok": True, "hand_id": hid, "mark": rec}


def set_player_mark(pid, *, mark=None, note=None, path=None):
    """Marca um JOGADOR no cockpit (DISPLAY LOCAL — NÃO é a tag do agente; ver PORTÃO ABSOLUTO).
    Grava só em `logs/cockpit_marks.json`; nunca em exploit_db.json / player_tags.json."""
    key = str(pid or "").strip()
    if not key:
        raise ValueError("pid ausente")
    data = load_marks(path)
    rec = dict(data["players"].get(key) or {})
    if mark is not None:
        rec["mark"] = str(mark).strip().lower()
    if note is not None:
        rec["note"] = str(note)
    rec["updated"] = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    rec["_display_only"] = True   # proveniência: marcação do cockpit, NÃO a base do agente
    data["players"][key] = rec
    _save_marks(data, path)
    return {"ok": True, "pid": key, "mark": rec}


def remove_mark(kind, ident, path=None):
    """Remove a marcação de uma mão ('hand') ou jogador ('player')."""
    bucket = "hands" if kind == "hand" else "players" if kind == "player" else None
    if bucket is None:
        raise ValueError("tipo de marcação desconhecido: %s" % kind)
    data = load_marks(path)
    existed = data[bucket].pop(str(ident or "").strip(), None) is not None
    _save_marks(data, path)
    return {"ok": True, "removed": existed}


# ======================================================================= (a) MÃOS com ROTAS
def _ts_of(rec):
    t = rec.get("ts")
    if not t:
        return None
    try:
        return datetime.fromisoformat(str(t).replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        return None


def _street_of(rec):
    """Rua da decisão (best-effort pelos campos spot/node_id/authority). Default 'preflop'.
    Atenção: 'preflop' CONTÉM 'flop' — por isso preflop/turn/river são testados ANTES do 'flop' seco."""
    blob = " ".join(str(rec.get(k) or "") for k in
                    ("spot", "node_id", "gto_status", "authority")).lower()
    if "river" in blob:
        return "river"
    if "turn" in blob:
        return "turn"
    if "preflop" in blob or "pre_flop" in blob or "pre-flop" in blob:
        return "preflop"
    if "flop" in blob:
        return "flop"
    if "postflop" in blob or "post_flop" in blob or rec.get("authority") == "POSTFLOP_FRACTION":
        return "postflop"
    return "preflop"


def _num(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _size_bb(rec):
    """Tamanho decidido em bb (instrumentação do Passo B): click_result.size_bb ou top-level."""
    cr = rec.get("click_result")
    if isinstance(cr, dict):
        for k in ("size_bb", "sizeBb", "decided_bb", "applied_bb", "size"):
            v = _num(cr.get(k))
            if v is not None:
                return round(v, 2)
    v = _num(rec.get("size_bb"))
    return round(v, 2) if v is not None else None


def _pf_fraction(rec):
    """POSTFLOP_FRACTION gravado pelo shadow (click_result ou top-level). None se ausente."""
    cr = rec.get("click_result") if isinstance(rec.get("click_result"), dict) else {}
    for src in (cr, rec):
        for k in ("postflop_fraction", "POSTFLOP_FRACTION", "fraction"):
            v = src.get(k)
            if isinstance(v, (int, float, str)) and v not in ("", None):
                return v
    return None


def read_decisoes(path=None, *, limit=4000):
    """Lê `logs/shadow/decisoes.jsonl` tolerante (linha a linha, pula lixo). Mais ANTIGAS primeiro
    (ordem de gravação). Devolve [] se o arquivo faltar. `limit` = últimas N linhas (teto de memória)."""
    p = path or _DECISOES
    out = []
    try:
        with open(p, encoding="utf-8") as fh:
            lines = fh.readlines()
    except Exception:
        return out
    for ln in lines[-int(limit):] if limit else lines:
        ln = ln.strip()
        if not ln:
            continue
        try:
            rec = json.loads(ln)
            if isinstance(rec, dict):
                out.append(rec)
        except Exception:
            continue
    return out


def _hand_id(table, first_ts, hero_cards):
    seed = "%s|%s|%s" % (table, first_ts, hero_cards)
    return hashlib.sha1(seed.encode("utf-8")).hexdigest()[:12]


def group_hands(records, *, gap_s=600):
    """Agrupa decisões consecutivas em MÃOS (best-effort, honesto): nova mão quando a mesa muda, as
    cartas do hero mudam, ou o intervalo entre decisões passa de `gap_s`. Cada mão carrega a ROTA por
    rua (ordenada). Sem hand_id na fonte, o id é derivado de (mesa, 1ª ts, cartas) — determinístico."""
    seq = sorted(records, key=lambda r: (_ts_of(r) or datetime.min))
    groups = []
    cur = None
    for rec in seq:
        t = _ts_of(rec)
        table = rec.get("table")
        hc = rec.get("hero_cards")
        new = cur is None
        if not new:
            last = cur["_recs"][-1]
            lt = _ts_of(last)
            gap = (t - lt).total_seconds() if (t and lt) else 0
            lhc = last.get("hero_cards")
            if (table != last.get("table")
                    or (hc and lhc and hc != lhc)
                    or (gap and gap > gap_s)):
                new = True
        if new:
            cur = {"_recs": []}
            groups.append(cur)
        cur["_recs"].append(rec)
    hands = []
    for g in groups:
        recs = g["_recs"]
        first = recs[0]
        ft = _ts_of(first)
        hid = _hand_id(first.get("table"), first.get("ts"), first.get("hero_cards"))
        route = []
        executed = False
        for r in recs:
            rs = r.get("result_state")
            if rs == "EXECUTED":
                executed = True
            route.append(dict(
                street=_street_of(r), spot=r.get("spot"), node_id=r.get("node_id"),
                gto_recommended=r.get("gto_recommended"), bot_action=r.get("bot_action"),
                authority=r.get("authority"), result_state=rs, verdict=r.get("verdict"),
                stack_bb=_num(r.get("stack_bb")), to_call_bb=_num(r.get("to_call_bb")),
                size_bb=_size_bb(r), postflop_fraction=_pf_fraction(r),
                ts=(_ts_of(r).strftime("%H:%M:%S") if _ts_of(r) else None)))
        hands.append(dict(
            hand_id=hid, table=first.get("table"), hero_cards=first.get("hero_cards"),
            position=first.get("position"), started=(ft.strftime("%d/%m %H:%M:%S") if ft else None),
            _sort=(ft or datetime.min), n_decisions=len(recs), executed=executed, route=route))
    hands.sort(key=lambda h: h["_sort"], reverse=True)
    for h in hands:
        h.pop("_sort", None)
    return hands


def _h2n_summary():
    """Resumo tolerante do histórico H2N (henrique_stats, read-only): contagem por sala. Ausente -> vazio."""
    try:
        import henrique_stats as hs
    except Exception:
        return {"available": False, "count": 0, "by_room": {}}
    try:
        hands = hs.load_h2n_hands()
    except Exception:
        return {"available": False, "count": 0, "by_room": {}}
    by_room = {}
    for h in hands or []:
        rm = (h or {}).get("room") or "?"
        by_room[rm] = by_room.get(rm, 0) + 1
    return {"available": bool(hands), "count": len(hands or []), "by_room": by_room}


def build_hands(*, decisoes_path=None, marks=None, limit=4000, max_hands=200):
    """Painel MÃOS com ROTAS: mãos agrupadas do decisoes.jsonl (rota por rua) + favorito do cockpit
    + resumo H2N. Tolerante: fonte ausente -> lista vazia."""
    marks = marks if marks is not None else load_marks()
    hand_marks = (marks or {}).get("hands") or {}
    hands = group_hands(read_decisoes(decisoes_path, limit=limit))[:max_hands]
    for h in hands:
        hm = hand_marks.get(h["hand_id"]) or {}
        h["fav"] = bool(hm.get("fav"))
        h["note"] = hm.get("note") or ""
    return dict(hands=hands, n=len(hands), h2n=_h2n_summary(),
                source="logs/shadow/decisoes.jsonl (+ H2N resumo)")


# ======================================================================= (b) JOGADORES (lei das cores)
def _canonical(tag):
    try:
        import tag_plan
        return tag_plan.canonical(tag)
    except Exception:
        return (str(tag).strip().lower() if tag else None)


def _plan_for(tag):
    try:
        import tag_plan
        return tag_plan.plan_for_tag(tag)
    except Exception:
        return None


def build_players(*, db_path=None, tags_path=None, marks=None, min_hands=None, limit=400):
    """Painel JOGADORES: lê exploit_db.json (SOMENTE LEITURA) + tag manual (player_tags, read-only)
    + plano (tag_plan) + cor (lei das cores) + marca do cockpit. NÃO escreve em base alguma."""
    marks = marks if marks is not None else load_marks()
    player_marks = (marks or {}).get("players") or {}
    try:
        import field_live
        db = field_live.load_exploit_db(db_path or _EXPLOIT_DB)
        min_h = field_live.MIN_HANDS if min_hands is None else min_hands
    except Exception:
        db, min_h = {}, (30 if min_hands is None else min_hands)
    # tag manual (read-only): player_tags.TagStore se disponível
    tag_of = lambda _pid: None  # noqa: E731
    try:
        import player_tags
        store = player_tags.TagStore.load(tags_path or _PLAYER_TAGS)
        tag_of = store.tag_of
    except Exception:
        pass
    players = []
    for pid, rec in (db.items() if isinstance(db, dict) else []):
        if not isinstance(rec, dict):
            continue
        stats = rec.get("stats") if isinstance(rec.get("stats"), dict) else {}
        hands = int(rec.get("hands", 0) or 0)
        manual = None
        try:
            manual = tag_of(pid)
        except Exception:
            manual = None
        canon = _canonical(manual) if manual else None
        plan = _plan_for(manual) if manual else None
        pm = player_marks.get(str(pid)) or {}
        players.append(dict(
            pid=str(pid), hands=hands, stats=stats,
            category=rec.get("category"), db_tags=rec.get("tags") or [],
            manual_tag=canon, plan=plan, color=color_for_tag(canon),
            low_sample=bool(hands < min_h),
            cockpit_mark=pm.get("mark"), cockpit_note=pm.get("note") or "",
            cockpit_mark_color=color_for_tag(_canonical(pm.get("mark")) if pm.get("mark") else None)))
    players.sort(key=lambda p: p["hands"], reverse=True)
    return dict(players=players[:limit], n=len(players), min_hands=min_h,
                lei_das_cores=dict(LEI_DAS_CORES, _default=_COLOR_DEFAULT),
                db_available=bool(db),
                note="exploit_db e player_tags lidos SOMENTE p/ exibir; marcação do cockpit é local "
                     "(logs/cockpit_marks.json), nunca escrita nessas bases (portão da Camille).")


# ======================================================================= (c) HUD central
def _read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def build_hud(*, estado_path=None, live_seats_path=None, db_path=None, decisoes_path=None,
              marks=None, recent_n=8):
    """HUD central: estado vivo das mesas + assentos->stats da NOSSA base (field_live) + as últimas
    decisões do cérebro (rota recente). Tudo best-effort/read-only; fonte ausente -> campos vazios."""
    marks = marks if marks is not None else load_marks()
    est = _read_json(estado_path or _ESTADO)
    fresh = False
    tables = []
    db = {}
    try:
        import field_live
        db = field_live.load_exploit_db(db_path or _EXPLOIT_DB)
    except Exception:
        db = {}
    seats_map = {}
    try:
        import field_live as _fl
        raw = _read_json(live_seats_path or _LIVE_SEATS)
        if isinstance(raw, dict):
            seats_map = raw
    except Exception:
        seats_map = {}
    try:
        ep = estado_path or _ESTADO
        if os.path.exists(ep):
            fresh = (time.time() - os.path.getmtime(ep)) < 90
    except Exception:
        fresh = False
    if isinstance(est, dict):
        for tkey, tbl in est.items():
            if not isinstance(tbl, dict):
                continue
            seat_to_id = {}
            s = seats_map.get(tkey) if isinstance(seats_map, dict) else None
            if isinstance(s, dict):
                seat_to_id = s
            hud = {}
            try:
                import field_live
                hud = field_live.hud_from_seats(seat_to_id, db)
            except Exception:
                hud = {}
            seats_out = []
            for seat, entry in (hud or {}).items():
                canon = _canonical((entry.get("tags") or [None])[0]) if entry.get("tags") else None
                seats_out.append(dict(seat=seat, stats=entry.get("stats"),
                                      category=entry.get("category"), tags=entry.get("tags"),
                                      hands=entry.get("hands"), color=color_for_tag(canon)))
            tables.append(dict(table=tkey, hero_cards=tbl.get("hero_cards_mt"),
                               seats=seats_out, n_seats_known=len(seats_out)))
    recent = group_hands(read_decisoes(decisoes_path, limit=400))
    recent_route = recent[0]["route"] if recent else []
    return dict(online=bool(fresh), tables=tables, n_tables=len(tables),
                current_hand=(recent[0] if recent else None),
                recent_route=recent_route[-recent_n:],
                note="HUD read-only: estado_mesa + nossa base (exploit_db) + rota recente do cérebro.")


# ======================================================================= (d) TORNEIOS coerentes
def _phase_outcome(rank, field, itm, mode):
    """Fase/queda COARSE a partir do resultado do torneio (rank/field/itm). Honesto sobre o que dá
    p/ inferir só do resumo da sessão (não há o feed vivo de vivos/pagos aqui)."""
    r = rank if isinstance(rank, int) and not isinstance(rank, bool) else None
    if r == 1:
        return "winner", "Campeão"
    if r is not None and r <= 9:
        return "final_table", "Mesa final (%dº)" % r
    if itm is True:
        return "itm", "No dinheiro" + (" (%dº)" % r if r else "")
    if r is not None and isinstance(field, int) and field:
        return "busted", "Queda %dº/%d" % (r, field)
    if r is not None:
        return "busted", "Queda %dº" % r
    return "unknown", "—"


def build_tournaments(*, rows=None, limit=200):
    """Painel TORNEIOS coerentes: buy-in -> posição/queda -> lucro, com fase e PKO. Usa o MESMO
    contrato session_summary da FASE 1 (read-only). + status do bounty vivo (bounty_reader)."""
    try:
        import session_summary as ss
    except Exception:
        ss = None
    if rows is None:
        try:
            import painel_cockpit as pc
            rows = pc._rows()
        except Exception:
            rows = []
    out = []

    def _n(x):
        return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None

    def _day(r):
        try:
            return ss.day_key(r) if ss else (r.get("date") or r.get("ts"))
        except Exception:
            return r.get("date")

    def _ts(r):
        t = r.get("ts") or r.get("date")
        try:
            return datetime.fromisoformat(str(t).replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            return datetime.min

    for r in sorted(rows or [], key=_ts, reverse=True)[:limit]:
        inv = None
        pf = None
        try:
            if ss:
                inv = ss.invested_of(r)
                pf = ss.profit_of(r)
        except Exception:
            pass
        if inv is None:
            inv = _n(r.get("invested")) or _n(r.get("buyin"))
        if pf is None:
            pf = _n(r.get("profit"))
        rank = r.get("rank")
        field = r.get("field")
        itm = r.get("itm")
        mode = (r.get("mode") or "").lower() or None
        bounty = _n(r.get("bounty"))
        is_pko = bool(mode in ("pko", "bounty") or (bounty is not None and bounty > 0))
        phase, outcome = _phase_outcome(rank, field, itm, mode)
        roi = round(pf / inv * 100, 1) if (pf is not None and inv) else None
        out.append(dict(
            name=str(r.get("event") or r.get("name") or r.get("tournament_id") or "—"),
            room=r.get("room") or "Suprema", account=r.get("account"), date=_day(r),
            buyin=_n(r.get("buyin")), invested=inv, field=field, rank=rank, itm=itm,
            bounty=bounty, prize=_n(r.get("prize")), profit=pf, roi=roi, mode=mode,
            is_pko=is_pko, phase=phase, outcome=outcome,
            closed=r.get("closed")))
    live_bounty = None
    try:
        import bounty_reader
        live_bounty = bounty_reader.status()
    except Exception:
        live_bounty = None
    return dict(tournaments=out, n=len(out), live_bounty=live_bounty,
                note="Fase/queda inferidas do resumo da sessão (rank/field/itm); PKO pelo mode/bounty.")
