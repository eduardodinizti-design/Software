"""Percepção AO VIVO do X-Poker (Cocos 32-bit, PonyTech) via protocolo de REDE -> MESMO cérebro.

O X-Poker fala por um socket PROPRIO (WSARecv) em JSON {proto_body:b64, proto_type, room_id,
msg_kind}; o proto_body é um protobuf `pk.*BRC` (de-riscado 04/12, 158/158 msgs reais decodificadas).
Este módulo INGERE o stream de eventos (um `feed(proto_type, room_id, msg)` por mensagem) e mantém o
estado da mão VIVA por mesa, convertendo-o no MESMO `entry` que `protobuf_state.advise_from_protobuf`
já consome (igual ao PPPoker) — logo decide pelo MESMO cérebro/roteamento/cobertura. READ-ONLY:
nada de clique. Análogo a suprema_state/protobuf_state.

FATOS confirmados em BYTE REAL (logs/xpoker_raw/diag_* e live_*):
  - carta int = ppp_cards: suit=code>>8 (1..4), rank=code&0xFF (2..14). (O recon dizia //16 — ERRADO
    p/ X-Poker; validado 268=Qc.. 1037=Ks.. contra board/showdown reais.)
  - TexasGameStartBRC: dealerSeatId/sbSeatId/bbSeatId + seatInfo[{seatId, chips}].
  - TEXAS_ACTION_* (SB/BB/ANTE/FOLD/CHECK/CALL/RAISE/BET/ALLIN) com actionChips + remainingChips.
  - BB post = big blind em fichas (ex. 160000) -> bb_chips.
  - ActionInfoBroadcastBRC(seatId, requireCallAmount, min/maximumRaiseAmount) = to_call/raise EXATOS
    do jogador DA VEZ (broadcast p/ todos).
  - TexasRoundBeginBRC.boardCards traz só as cartas NOVAS da rua (flop=3, turn/river=1) -> ACUMULAR.
  - TexasRoundEndBRC.pot = pote acumulado.

LACUNA HONESTA (hero seat): TexasSelfHandBRC traz as cartas do herói SEM seatId, e o stream da mão
não carrega seat<->uid. O assento do herói vem do handshake de entrada na mesa (perdido quando se
anexa no meio) — então aqui o assento do herói é APRENDIDO por correlação de showdown (as cartas do
SelfHand == as handCards reveladas de um assento no GameResult/ShowHandCard da MESMA mão) e cacheado
por mesa. Enquanto não aprendido, as decisões ABSTÊM (HERO_SEAT_UNKNOWN) — nunca chuta. set_hero_seat()
permite fixar manualmente (ex.: teste/prova, ou quando o handshake de entrada for capturado)."""
from __future__ import annotations

import protobuf_state as PB
from ppp_cards import decode_cards

# TEXAS_ACTION_* -> enum _actionType do protobuf_state (1=fold 2=check 3=call 7=bet/raise 8=postSB
# 9=postBB 10=postAnte). ALLIN tratado como bet/raise (7) — iniciativa/agressão corretas.
ACT_MAP = {
    "TEXAS_ACTION_FOLD": 1, "TEXAS_ACTION_CHECK": 2, "TEXAS_ACTION_CALL": 3,
    "TEXAS_ACTION_RAISE": 7, "TEXAS_ACTION_BET": 7, "TEXAS_ACTION_ALLIN": 7,
    "TEXAS_ACTION_SB": 8, "TEXAS_ACTION_BB": 9, "TEXAS_ACTION_ANTE": 10,
}


def _int(x, default=None):
    try:
        return int(x)
    except (TypeError, ValueError):
        return default


class RoomState:
    """Estado de UMA mesa (room_id). Persiste hero_seat/blinds entre mãos; zera o resto a cada mão."""

    def __init__(self, room_id):
        self.room_id = room_id
        self.hero_seat = None            # SelfDetailRSP (determinístico) | showdown (fallback) | set_hero_seat
        self.hero_seat_src = None        # 'self_detail' | 'showdown' | 'manual'
        self.hero_uid = None
        self.seat_uid = {}               # seat -> uid (de TexasGameDetail/SelfDetailRSP; villain stats)
        self.sb_chips = None
        self.bb_chips = None
        self._new_hand(None)

    def _new_hand(self, hand_id):
        self.hand_id = hand_id
        self.dealer = self.sb_seat = self.bb_seat = None
        self.seats = {}                  # seat -> {stack, bet(street), act, hascard}
        self.board_ints = []
        self.hero_cards_ints = []
        self.hero_cards = []
        self.pot_chips = None
        self.to_call_chips = None
        self.min_raise_chips = None      # ActionInfoBroadcast.minimum_raise_amount (EXATO, p/ sizing)
        self.max_raise_chips = None      # ActionInfoBroadcast.maximum_raise_amount (EXATO, teto/all-in)
        self.cur_actor = None

    def _seat(self, s):
        return self.seats.setdefault(int(s), {"stack": None, "bet": 0, "act": None, "hascard": True})


class XPokerTable:
    """Acumulador multi-mesa + ponte pro cérebro. feed(proto_type, room_id, msg) por mensagem.
    Se advise=True, ao detectar a VEZ do herói (ActionInfoBroadcast.seatId == hero_seat) decide pelo
    cérebro compartilhado e chama on_decision(room_id, decision, state) (e loga)."""

    def __init__(self, advise=False, advisor=None, on_decision=None, log=None, mode="chip_ev", stage="mid"):
        self.rooms = {}
        self.advise = advise
        self._advisor = advisor
        self.on_decision = on_decision
        self.log = log or (lambda *a: None)
        self.mode = mode
        self.stage = stage
        self.decisions = []              # histórico (p/ teste/replay)

    # -- advisor lazy (cérebro compartilhado) --
    def advisor(self):
        if self._advisor is None:
            from assistir_suprema import load_advisor
            self._advisor = load_advisor()
        return self._advisor

    def room(self, room_id):
        rid = str(room_id)
        r = self.rooms.get(rid)
        if r is None:
            r = self.rooms[rid] = RoomState(rid)
        return r

    def set_hero_seat(self, room_id, seat, src="manual"):
        """Fixa o assento do herói (prova/teste, ou quando o handshake de entrada for capturado)."""
        r = self.room(room_id)
        r.hero_seat = _int(seat)
        r.hero_seat_src = src

    # -- ingestão --
    def feed(self, proto_type, room_id, msg):
        """Processa UMA mensagem decodificada. `msg` = objeto protobuf (xpoker_proto)."""
        r = self.room(room_id)
        pt = proto_type

        if pt == "pk.TexasGameStartBRC":
            r._new_hand(getattr(msg, "hand_id", None) or None)
            r.dealer = _int(getattr(msg, "dealer_seat_id", None))
            r.sb_seat = _int(getattr(msg, "sb_seat_id", None))
            r.bb_seat = _int(getattr(msg, "bb_seat_id", None))
            for si in getattr(msg, "seat_info", []):
                st = r._seat(si.seat_id)
                st["stack"] = _int(getattr(si, "chips", None))
                st["hascard"] = True

        elif pt == "pk.TexasSelfHandBRC":
            ints = [int(c) for c in getattr(msg, "hands", []) if int(c) > 0]
            r.hero_cards_ints = ints
            r.hero_cards = decode_cards(ints)

        elif pt == "pk.TexasGameActionBRC":
            seat = _int(getattr(msg, "seat_id", None))
            if seat is None:
                return
            act = getattr(msg, "action", None)
            act = act if isinstance(act, str) else _action_name(msg)
            chips = _int(getattr(msg, "action_chips", 0), 0) or 0
            remain = _int(getattr(msg, "remaining_chips", None))
            st = r._seat(seat)
            if remain is not None:
                st["stack"] = remain
            code = ACT_MAP.get(act)
            st["act"] = code
            if code == 8:                      # SB post -> small blind em fichas
                r.sb_chips = chips or r.sb_chips
            elif code == 9:                    # BB post -> big blind em fichas
                r.bb_chips = chips or r.bb_chips
            if code in (3, 7, 8, 9):           # call/raise/bet/blinds entram no bet da rua
                st["bet"] = (st["bet"] or 0) + chips
            # ANTE (10) nao conta como aposta de rua; FOLD/CHECK nao mexem no bet.

        elif pt == "pk.TexasRoundBeginBRC":
            new = [int(c) for c in getattr(msg, "board_cards", []) if int(c) > 0]
            r.board_ints += new               # ACUMULA (flop=3, turn/river=1)
            for st in r.seats.values():        # nova rua de apostas -> zera o bet da rua
                st["bet"] = 0

        elif pt == "pk.TexasRoundEndBRC":
            pots = [ _int(p) for p in getattr(msg, "pot", []) if _int(p) ]
            if pots:
                r.pot_chips = pots[-1]

        elif pt == "pk.ActionInfoBroadcastBRC":
            r.cur_actor = _int(getattr(msg, "seat_id", None))
            r.to_call_chips = _int(getattr(msg, "require_call_amount", None))
            r.min_raise_chips = _int(getattr(msg, "minimum_raise_amount", None))
            r.max_raise_chips = _int(getattr(msg, "maximum_raise_amount", None))
            if self.advise and r.cur_actor is not None and r.cur_actor == r.hero_seat:
                self._maybe_decide(r)

        elif pt == "pk.SelfDetailRSP":
            # HANDSHAKE SELF-SCOPED (enter/reconnect/troca de mesa): seat_detail é o ASSENTO DO HERÓI
            # (determinístico). Fixa hero_seat sem esperar showdown. Cross-check: as cartas do
            # texas_player_detail/seat_detail devem bater com o TexasSelfHandBRC.
            self._ingest_self_detail(r, msg)

        elif pt == "pk.TexasGameDetail":
            # SNAPSHOT completo (cold-attach/enter): mapa seat<->uid da mesa + button/sb/bb + blinds.
            # NÃO marca o herói (isso só vem do SelfDetailRSP).
            self._ingest_game_detail(r, msg)

        elif pt == "pk.SwitchTableRSP":
            # Resposta de TROCA DE MESA (MTT rebalance): embute game_detail (TexasGameDetail -> mapa
            # seat<->uid + button/sb/bb + blinds) e player_detail (self: cartas/to_call do herói).
            # NÃO carrega o seat_id do herói (só o SelfDetailRSP carrega) -> não fixa hero_seat aqui.
            if msg.HasField("game_detail"):
                self._ingest_game_detail(r, msg.game_detail)
            pd = getattr(msg, "player_detail", None)
            if pd is not None and msg.HasField("player_detail"):
                hc = [int(c) for c in getattr(pd, "hand_cards", []) if int(c) > 0]
                if hc and not r.hero_cards_ints:
                    r.hero_cards_ints = hc
                    r.hero_cards = decode_cards(hc)

        elif pt in ("pk.ShowHandCardBRC", "pk.GameResultBRC"):
            self._learn_hero_seat(r, pt, msg)
            self._learn_seat_uids(r, pt, msg)

    # -- handshake self-scoped: assento do herói DETERMINÍSTICO --
    def _ingest_self_detail(self, r, msg):
        sd = getattr(msg, "seat_detail", None)
        seat = None
        if sd is not None and msg.HasField("seat_detail"):
            seat = _int(getattr(sd, "seat_id", None))
        # cartas do herói do próprio snapshot self (texas_player_detail.hand_cards; fallback seat_detail)
        pd = getattr(msg, "texas_player_detail", None)
        pd_cards = [int(c) for c in getattr(pd, "hand_cards", [])] if pd is not None else []
        sd_cards = [int(c) for c in getattr(sd, "hand_cards", [])] if sd is not None else []
        self_cards = [c for c in (pd_cards or sd_cards) if c > 0]
        # CROSS-CHECK obrigatório: se já temos as cartas do TexasSelfHandBRC desta mão, têm que bater.
        if self_cards and r.hero_cards_ints:
            if sorted(self_cards) != sorted(r.hero_cards_ints):
                self.log("[xpoker_state] AVISO mesa %s: cartas SelfDetailRSP %s != SelfHandBRC %s "
                         "-> NÃO fixa hero_seat por este snapshot (inconsistente)"
                         % (r.room_id, self_cards, r.hero_cards_ints))
                return
        if seat is None:
            return
        r.hero_seat = seat
        r.hero_seat_src = "self_detail"
        if sd is not None and sd.HasField("player_info"):
            r.hero_uid = _int(getattr(sd.player_info, "uid", None))
            if r.hero_uid is not None:
                r.seat_uid[seat] = r.hero_uid
        if self_cards and not r.hero_cards_ints:        # semeia cartas se ainda não vieram do BRC
            r.hero_cards_ints = self_cards
            r.hero_cards = decode_cards(self_cards)
        self.log("[xpoker_state] HERO SEAT DETERMINÍSTICO mesa %s = assento %s (SelfDetailRSP; uid=%s; "
                 "cross-check cartas=%s)" % (r.room_id, seat, r.hero_uid, decode_cards(self_cards)))

    def _ingest_game_detail(self, r, msg):
        # mapa seat<->uid de TODA a mesa + button/sb/bb + blinds exatos (não marca herói).
        for sd in getattr(msg, "seat_detail", []):
            s = _int(getattr(sd, "seat_id", None))
            if s is None:
                continue
            if sd.HasField("player_info"):
                uid = _int(getattr(sd.player_info, "uid", None))
                if uid is not None:
                    r.seat_uid[s] = uid
        b = _int(getattr(msg, "button_seat_id", None))
        if b is not None:
            r.dealer = b
        sbs, bbs = _int(getattr(msg, "sb_seat_id", None)), _int(getattr(msg, "bb_seat_id", None))
        if sbs is not None:
            r.sb_seat = sbs
        if bbs is not None:
            r.bb_seat = bbs
        sb = _int(getattr(msg, "sb", None))
        bb = _int(getattr(msg, "bb", None))
        if sb:
            r.sb_chips = sb
        if bb:
            r.bb_chips = bb

    def _learn_seat_uids(self, r, pt, msg):
        """Acumula seat<->uid dos vencedores do GameResult (bônus villain stats)."""
        if pt != "pk.GameResultBRC":
            return
        for w in getattr(msg, "winner", []):
            s = _int(getattr(w, "seat_id", None))
            uid = _int(getattr(w, "uid", None))
            if s is not None and uid:
                r.seat_uid[s] = uid

    # -- aprendizado do assento do herói (correlação de showdown) --
    def _learn_hero_seat(self, r, pt, msg):
        if r.hero_seat is not None or not r.hero_cards_ints:
            return
        target = sorted(r.hero_cards_ints)
        pairs = []
        if pt == "pk.ShowHandCardBRC":
            for sh in getattr(msg, "seat_hands", []):
                pairs.append((_int(getattr(sh, "seat_id", None)),
                              [int(getattr(sh, "card1", 0)), int(getattr(sh, "card2", 0))]))
        else:  # GameResultBRC
            for w in getattr(msg, "result", []):
                hc = [int(c) for c in getattr(w, "hand_cards", []) if int(c) > 0]
                if hc:
                    pairs.append((_int(getattr(w, "seat_id", None)), hc))
        for seat, cards in pairs:
            if seat is not None and sorted(c for c in cards if c > 0) == target:
                r.hero_seat = seat
                r.hero_seat_src = "showdown"
                self.log("[xpoker_state] HERO SEAT aprendido (FALLBACK showdown) na mesa %s = assento %s "
                         "(cartas do SelfHand batem no showdown)" % (r.room_id, seat))
                return

    # -- ponte pro cérebro --
    def build_entry(self, r):
        """Monta o `entry` que protobuf_state.advise_from_protobuf consome (igual ao PPPoker), ou
        (None, motivo) se faltar dado essencial — sem chutar."""
        if r.hero_seat is None:
            return None, "HERO_SEAT_UNKNOWN"
        if not r.hero_cards_ints:
            return None, "HERO_CARDS_UNKNOWN"
        if not r.sb_chips:
            return None, "BLINDS_UNKNOWN"
        players = []
        for seat, st in sorted(r.seats.items()):
            players.append({
                "seat": seat,
                "uid": r.seat_uid.get(seat, 990000 + seat),   # uid REAL (GameDetail/SelfDetail) ou sintetico

                "name": "",
                "stack": st.get("stack"),
                "bet": st.get("bet") or 0,
                "act": st.get("act"),
                "hascard": bool(st.get("hascard")),
                "cards": (r.hero_cards_ints if seat == r.hero_seat else []),
            })
        table = {
            "dealer": r.dealer, "sbseat": r.sb_seat, "bbseat": r.bb_seat,
            "sb": r.sb_chips,                   # bb = 2*sb (protobuf_state.bb_chips)
            "board": list(r.board_ints),
            "tocall": r.to_call_chips,          # EXATO (ActionInfoBroadcast)
            "pot": r.pot_chips,
        }
        return {"room": r.room_id, "table": table, "players": players}, None

    def _maybe_decide(self, r):
        entry, reason = self.build_entry(r)
        if entry is None:
            self.log("[xpoker_state] mesa %s: ABSTÉM (%s)" % (r.room_id, reason))
            return
        # estado reconstruido (posicoes/to_call/board) p/ log e prova — mesmo que advise_from_protobuf
        # constroi internamente; aqui expomos p/ inspecao (nao muda a decisao).
        try:
            state, _hero = PB.build_table_state(entry, table_key=r.room_id)
        except Exception:
            state = None
        try:
            dec = PB.advise_from_protobuf(entry, self.advisor(), table_key=r.room_id,
                                          mode=self.mode, stage=self.stage)
        except Exception as e:                 # a ponte nunca derruba a captura
            self.log("[xpoker_state] mesa %s: erro no advisor: %s" % (r.room_id, e))
            return
        _pos = (state or {}).get("positions", {}).get("hero") if state else None
        _tc = ((state or {}).get("to_call") or {}).get("to_call_bb") if state else None
        _hero_stack = (r.seats.get(r.hero_seat) or {}).get("stack")
        rec = {"room": r.room_id, "hand": r.hand_id, "hero_seat": r.hero_seat,
               "hero_seat_src": r.hero_seat_src, "hero_cards": r.hero_cards,
               "board": decode_cards(r.board_ints),
               "to_call_chips": r.to_call_chips, "position": _pos, "to_call_bb": _tc,
               # fichas EXATAS p/ a camada de clique (operar_xpoker): sizing/legalidade.
               "min_raise_chips": r.min_raise_chips, "max_raise_chips": r.max_raise_chips,
               "hero_stack_chips": _hero_stack,
               "state": state, "decision": dec}
        self.decisions.append(rec)
        act = (dec or {}).get("action") or (dec or {}).get("status")
        self.log("[xpoker_state] DECISAO mesa %s hero=assento%s(%s) %s board=%s to_call=%sbb -> %s"
                 % (r.room_id, r.hero_seat, _pos, r.hero_cards, decode_cards(r.board_ints), _tc, act))
        if self.on_decision:
            try:
                self.on_decision(r.room_id, dec, rec)
            except Exception:
                pass
        return rec


def iter_frames_bin(path):
    """Lê um dump [len u32 LE][json-envelope] (diag_WSARecv_*.bin ou xpoker_raw_wsarecv_*.bin) e
    devolve (proto_type, room_id, msg) por frame, decodificando o protobuf. READ-ONLY / offline.
    De-frama por JSON balanceado (robusto a frame partido/múltiplo)."""
    import struct
    import json
    import base64
    import xpoker_proto
    from suprema_net import JsonFrameExtractor
    data = open(path, "rb").read()
    ex = JsonFrameExtractor()
    off = 0
    out = []
    while off + 4 <= len(data):
        ln = struct.unpack_from("<I", data, off)[0]
        off += 4
        body = data[off:off + ln]
        off += ln
        for env in ex.feed(body.decode("latin-1")):
            if not isinstance(env, dict) or "proto_body" not in env:
                continue
            pt = env.get("proto_type")
            rid = env.get("room_id")
            try:
                msg = xpoker_proto.decode(pt, base64.b64decode(env["proto_body"]))
            except Exception:
                continue
            out.append((pt, rid, msg))
    return out


def replay_bin(path, table):
    """Alimenta um dump real de frames no XPokerTable (offline). Devolve a lista de frames lidos."""
    frames = iter_frames_bin(path)
    for pt, rid, msg in frames:
        table.feed(pt, rid, msg)
    return frames


def _action_name(msg):
    """Nome do enum `action` quando o MessageToX não devolveu string (robustez)."""
    try:
        f = msg.DESCRIPTOR.fields_by_name["action"]
        return f.enum_type.values_by_number[msg.action].name
    except Exception:
        return None
