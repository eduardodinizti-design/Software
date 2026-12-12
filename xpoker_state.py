"""ADAPTADOR de estado do X-POKER (offline, puro). Consome as mensagens protobuf DECODADAS
(ver xpoker_net / xpoker_proto) e mantém um MODELO NORMALIZADO da mão/mesa: hand_id, assentos,
board (cartas decodificadas), rua, pote, blinds, log de ações e a VEZ (assento + call/min/max).

É o passo entre o fio (envelope JSON {proto_type, proto_body}) e o formato `estado_mesa.json`
que o cérebro compartilhado consome (via pppoker_replay.load_capture -> protobuf_state.
build_table_state). `to_estado_mesa()` emite essa entry; o cérebro identifica o HERÓI PELA CARTA
(único assento com 2 cartas decodificáveis), então basta pôr as cartas do herói no `cards` do
assento dele e [] nos vilões — não há campo heroseat a inventar.

PURO: sem frida, sem rede, sem clique. `feed(proto_type, d)` onde d = MessageToDict(msg,
preserving_proto_field_name=True).

CARTAS (crackeado do board real [771,524,514,517]): code & 0xFF = rank (2..14), code>>8 = naipe
(0..3). A ORDEM das letras de naipe é PROVISÓRIA (validar num showdown). O BRIDGE p/ o cérebro
(to_ppp_code) re-codifica p/ o inteiro do PPPoker via ppp_cards.encode_card: o RANK está
confirmado e o round-trip é íntegro (independe de qual letra o naipe recebe).

PENDENTE ao vivo (o passo "perceber em DRY" — ver [[nvt-xpoker-net-recon-1211]]): confirmar num
GameDetail/SelfHand REAL que (a) só o assento do herói traz hand_cards face-up (igual PPPoker) e
(b) o mapa de naipe do X-Poker. Os NOMES de campo abaixo são autoritativos (descriptors .pb),
só os VALORES/semântica aguardam uma mão completa capturada.
"""
from __future__ import annotations

import ppp_cards

_RANK = {14: "A", 13: "K", 12: "Q", 11: "J", 10: "T"}
_SUITS = ["s", "h", "d", "c"]   # ordem PROVISÓRIA — validar em showdown


def decode_card(code):
    """Código inteiro do X-Poker -> string tipo 'Qh'. rank=code&0xFF (2..14), naipe=code>>8 (0..3)."""
    try:
        code = int(code)
    except Exception:
        return "?"
    rank = code & 0xFF
    suit = (code >> 8) & 0xFF
    r = _RANK.get(rank, str(rank))
    s = _SUITS[suit] if 0 <= suit < len(_SUITS) else "?"
    return r + s


def decode_cards(codes):
    return [decode_card(c) for c in (codes or [])]


def to_ppp_code(code):
    """BRIDGE X-Poker -> PPPoker: código do X-Poker -> inteiro de carta do PPPoker (que o cérebro
    lê nativamente via ppp_cards.decode_cards). Passa pela STRING ('Qd') e reusa ppp_cards.encode_card,
    então o RANK (confirmado) e o round-trip ficam íntegros; a letra de naipe é provisória. Carta
    inválida/ausente -> 0 (ppp_cards trata 0 como 'sem carta')."""
    s = decode_card(code)
    if not s or "?" in s:
        return 0
    try:
        return ppp_cards.encode_card(s)
    except Exception:
        return 0


def board_to_ppp(codes):
    """Lista de códigos X-Poker -> lista de inteiros PPPoker (pula inválidos -> 0 filtrado)."""
    out = []
    for c in (codes or []):
        v = to_ppp_code(c)
        if v:
            out.append(v)
    return out


def _int(x):
    """int64 do protobuf chega como STRING via MessageToDict -> coage p/ int (None se não der)."""
    if x is None:
        return None
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


_STREET = {
    "TEXAS_BETTING_ROUND_PREFLOP": "preflop",
    "TEXAS_BETTING_ROUND_FLOP": "flop",
    "TEXAS_BETTING_ROUND_TURN": "turn",
    "TEXAS_BETTING_ROUND_RIVER": "river",
}


class XPokerTable:
    """Modelo normalizado da mesa/mão X-Poker, alimentado pelas mensagens decodadas."""

    def __init__(self):
        self.reset_hand()
        self.blinds = {}        # sb/bb/ante (persistem entre mãos)

    def reset_hand(self):
        self.hand_id = None
        self.dealer_seat = None
        self.sb_seat = None
        self.bb_seat = None
        self.seats = {}         # seat_id -> info (de GameStart seat_info)
        self.seat_detail = {}   # seat_id -> {uid, stack, bet, hascard, cards(codes)} (GameDetail/SeatDetail)
        self.hero_cards = []    # de SelfHand (strings decodificadas)
        self.street = "preflop"
        self.board = []         # cartas decodificadas (strings)
        self.board_codes = []   # códigos crus (p/ o bridge to_ppp)
        self.pot = None
        self.actions = []       # [{seat, action, chips, remaining}]
        self.turn = None        # {'seat', 'to_call', 'min_raise', 'max_raise'}

    # -- dispatch ----------------------------------------------------------
    def feed(self, proto_type, d):
        """d = dict (MessageToDict, preserving_proto_field_name=True)."""
        h = getattr(self, "_on_" + proto_type.split(".")[-1], None)
        if h:
            h(d)

    def _seat_row(self, sid):
        return self.seat_detail.setdefault(sid, {"uid": None, "stack": None, "bet": 0,
                                                  "hascard": False, "cards": []})

    def _on_TexasGameStartBRC(self, d):
        self.reset_hand()
        self.hand_id = d.get("hand_id")
        self.dealer_seat = d.get("dealer_seat_id")
        self.sb_seat = d.get("sb_seat_id")
        self.bb_seat = d.get("bb_seat_id")
        for si in (d.get("seat_info") or []):
            sid = si.get("seat_id")
            if sid is not None:
                self.seats[sid] = si
                # SeatInfo = {seat_id, chips, ko_bonus}: dá o STACK, mas NÃO traz uid/cartas ->
                # sozinho não basta p/ o cérebro (precisa uid+hascard). Complementa no GameDetail.
                self._seat_row(sid)["stack"] = si.get("chips")

    def _on_TexasSelfHandBRC(self, d):
        self.hero_cards = decode_cards(d.get("hands"))

    def _on_TexasRoundBeginBRC(self, d):
        self.street = _STREET.get(d.get("round"), d.get("round"))
        bc = d.get("board_cards") or []
        # RoundBegin do FLOP traz 3 cartas; TURN/RIVER trazem a nova -> acumula sem duplicar
        new = decode_cards(bc)
        if self.street == "flop":
            self.board = new
            self.board_codes = list(bc)
        else:
            for c, raw in zip(new, bc):
                if c not in self.board:
                    self.board.append(c)
                    self.board_codes.append(raw)

    def _on_TexasGameActionBRC(self, d):
        self.actions.append({
            "seat": d.get("seat_id"),
            "action": d.get("action"),
            "chips": d.get("action_chips"),
            "remaining": d.get("remaining_chips"),
        })

    def _on_TexasRoundEndBRC(self, d):
        pot = d.get("pot")
        self.pot = pot[0] if isinstance(pot, list) and pot else pot

    def _on_ActionInfoBroadcastBRC(self, d):
        self.turn = {
            "seat": d.get("seat_id"),
            "to_call": d.get("require_call_amount"),
            "min_raise": d.get("minimum_raise_amount"),
            "max_raise": d.get("maximum_raise_amount"),
        }

    def _on_TexasPlayerDetail(self, d):
        """A VEZ pela ótica do SELF (snapshot da decisão): nomes de campo != ActionInfoBroadcast.
        Traz também o relógio da ação (remaining/total_action_seconds) e as cartas do herói."""
        if d.get("action_seat_id") is not None or d.get("require_call_amount") is not None:
            self.turn = {
                "seat": d.get("action_seat_id"),
                "to_call": d.get("require_call_amount"),
                "min_raise": d.get("minimum_bet_amount"),
                "max_raise": d.get("maximum_bet_amount"),
                "left_s": d.get("remaining_action_seconds"),
                "total_s": d.get("total_action_seconds"),
            }
        hc = d.get("hand_cards")
        if hc:
            self.hero_cards = decode_cards(hc)

    def _on_CompetitionBlindDetailBRC(self, d):
        det = d.get("detail") or {}
        self.blinds = {"sb": det.get("sb"), "bb": det.get("bb"), "ante": det.get("ante")}

    def _on_TexasSeatDetail(self, d):
        """Detalhe de UM assento (também vem dentro do GameDetail.seat_detail[])."""
        sid = d.get("seat_id")
        if sid is None:
            return
        row = self._seat_row(sid)
        pi = d.get("player_info") or {}
        if pi.get("uid") is not None:
            row["uid"] = pi.get("uid")
        if d.get("playing_chips") is not None:
            row["stack"] = d.get("playing_chips")
        if d.get("is_playing") is not None:
            row["hascard"] = bool(d.get("is_playing"))
        hc = d.get("hand_cards")
        if hc:
            row["cards"] = list(hc)

    def _on_TexasGameDetail(self, d):
        """Snapshot COMPLETO (cold-attach): posições, blinds, board, pote e seat_detail[]."""
        if d.get("button_seat_id") is not None:
            self.dealer_seat = d.get("button_seat_id")
        if d.get("sb_seat_id") is not None:
            self.sb_seat = d.get("sb_seat_id")
        if d.get("bb_seat_id") is not None:
            self.bb_seat = d.get("bb_seat_id")
        if d.get("hand_id") is not None:
            self.hand_id = d.get("hand_id")
        blinds = {"sb": d.get("sb"), "bb": d.get("bb"), "ante": d.get("ante")}
        if any(v is not None for v in blinds.values()):
            self.blinds = blinds
        self.street = _STREET.get(d.get("curr_round"), self.street)
        bc = d.get("board_cards") or []
        if bc:
            self.board = decode_cards(bc)
            self.board_codes = list(bc)
        pots = d.get("table_pots")
        if isinstance(pots, list) and pots:
            tot = sum(v for v in (_int(p) for p in pots) if v is not None)
            self.pot = str(tot)
        elif pots is not None:
            self.pot = pots
        for sd in (d.get("seat_detail") or []):
            self._on_TexasSeatDetail(sd)

    # -- leitura -----------------------------------------------------------
    def snapshot(self):
        return {
            "hand_id": self.hand_id,
            "street": self.street,
            "board": list(self.board),
            "hero_cards": list(self.hero_cards),
            "pot": self.pot,
            "blinds": dict(self.blinds),
            "turn": dict(self.turn) if self.turn else None,
            "n_actions": len(self.actions),
            "dealer_seat": self.dealer_seat,
            "sb_seat": self.sb_seat,
            "bb_seat": self.bb_seat,
            "n_seats": len(self.seats),
        }

    def to_estado_mesa(self, room="xpoker", ts=None):
        """Emite a entry no formato PPPoker estado_mesa.json (o que o cérebro consome). O HERÓI é
        identificado pelo cérebro VIA CARTA (único assento com 2 cartas decodificáveis), logo as 2
        cartas do herói entram no `cards` do assento dele (bridge -> inteiros PPPoker) e os vilões
        ficam com []. int64 vem como STRING -> coagido p/ int. Players vêm do seat_detail (GameDetail
        cold-attach / SeatDetail): precisa uid+hascard, que o GameStart sozinho não dá."""
        import time as _t
        tbl = {}
        sb = _int((self.blinds or {}).get("sb"))
        if sb:
            tbl["sb"] = sb
        tbl["board"] = board_to_ppp(self.board_codes)
        pot = _int(self.pot)
        if pot is not None:
            tbl["pot"] = pot
        if self.dealer_seat is not None:
            tbl["dealer"] = self.dealer_seat
        if self.sb_seat is not None:
            tbl["sbseat"] = self.sb_seat
        if self.bb_seat is not None:
            tbl["bbseat"] = self.bb_seat
        if self.turn:
            if self.turn.get("seat") is not None:
                tbl["actseat"] = self.turn.get("seat")
            tc = _int(self.turn.get("to_call"))
            if tc is not None:
                tbl["tocall"] = tc
        players = []
        for sid, info in sorted(self.seat_detail.items()):
            players.append({
                "seat": sid,
                "uid": info.get("uid"),
                "stack": _int(info.get("stack")),
                "bet": _int(info.get("bet")) or 0,
                "hascard": 1 if info.get("hascard") else 0,
                "cards": board_to_ppp(info.get("cards") or []),
            })
        return {"room": room, "ts": ts if ts is not None else _t.time(),
                "table": tbl, "players": players}
