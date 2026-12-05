"""OPERADOR (execucao gated) do X-Poker — clique EXTERNO (SendInput/cursor fisico), READ-ONLY na rede.

Fecha o ciclo do X-Poker igual ao PPPoker/Suprema, mas a PERCEPCAO vem 100% da REDE
(xpoker_state via WSARecv): nada de OCR p/ decidir nem p/ saber a vez. O clique continua
sendo INPUT REAL do SO sobre os botoes da mesa Cocos (nunca injecao de gameplay no Cocos —
nvt-hotkeys-politica / nvt-regra-cursor-fisico-visivel).

PIPELINE:
    capturar_xpoker_net.run_wsarecv (1 hook READ-ONLY) -> XPokerTable (xpoker_state)
      -> ao detectar a VEZ do heroi (ActionInfoBroadcast.seatId == hero_seat) decide pelo
         CEREBRO COMPARTILHADO (advise_from_protobuf) -> on_decision(room, dec, rec)
      -> XPokerExecutor: TURN-GATE + hero_seat DETERMINISTICO + timing + RE-VALIDA -> clique.

SEGURANCA (camadas, molde suprema_operar/operar_mesa):
  1) DRY-RUN por padrao: mostra o PLANO + as COORDENADAS que clicaria; NAO clica.
  2) hero_seat DETERMINISTICO obrigatorio: so age se hero_seat_src in {self_detail, manual}.
     Fallback de showdown serve p/ LER, NUNCA p/ clicar (LEI Milestone 1).
  3) LAYOUT CALIBRADO obrigatorio: enquanto xpoker_layout.json.calibrated==false, FORCA DRY
     (coordenadas sao PLACEHOLDER; clicar seria chutar pixel — proibido).
  4) ARM gate (bot_control): comeca PAUSADO; so clica RUNNING. --arm + Ctrl+Alt+R libera;
     Ctrl+Alt+P pausa (voce assume), Ctrl+Alt+D desabilita. Sempre revalida na hora do clique.
  5) TIMING: pos-flop >= 3s, river >= 5s (ate no fold). pre-flop com piso menor.
  6) RE-VALIDA imediatamente antes do clique: ainda e a vez do heroi (cur_actor==hero_seat)
     e a acao continua legal (require_call atual) — senao ABORTA (nao clica estado velho).
  7) Clique serializado pelo CursorArbiter (mesmo cursor fisico compartilhado com Suprema/PPPoker).

Uso (OFFLINE / DRY, prova sem clicar — replay de um dump real):
    python operar_xpoker.py --replay logs/xpoker_raw/xpoker_raw_wsarecv_2026-12-04_194446.bin --hero-seat 2
Uso (AO VIVO — precisa sessao viva do X-Poker; so clica com --arm + Ctrl+Alt+R + layout calibrado):
    python operar_xpoker.py --live --bb 160000 --arm
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# rotulos de acao do PLANO (espelham suprema_act; o executor mapeia p/ o botao do layout)
FOLD, CHECK, CALL, RAISE, ALL_IN, WAIT, ABSTAIN = \
    "fold", "check", "call", "raise", "all_in", "wait", "abstain"

_LAYOUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "research", "xpoker", "xpoker_layout.json")


# =============================================================================================
# LAYOUT (fracoes relativas ao client da janela; PLACEHOLDER ate calibrar ao vivo)
# =============================================================================================
class LayoutError(RuntimeError):
    pass


class XPokerLayout:
    """Le research/xpoker/xpoker_layout.json. Enquanto calibrated==false, `calibrated` e False
    e o executor FORCA DRY. button(name) devolve (fx,fy,fw,fh) ou None se ainda PLACEHOLDER."""

    def __init__(self, data):
        if not isinstance(data, dict):
            raise LayoutError("layout invalido")
        self.data = data
        self.calibrated = bool(data.get("calibrated"))
        self.raise_method = ((data.get("raise_entry") or {}).get("method")) or "slider"
        self.timing = dict(data.get("timing_floors_s") or {})

    @classmethod
    def load(cls, path=_LAYOUT_PATH):
        with open(path, "r", encoding="utf-8") as fh:
            return cls(json.load(fh))

    def button(self, name):
        """(fx,fy,fw,fh) do botao, ou None se qualquer coordenada ainda for PLACEHOLDER (null)."""
        b = (self.data.get("buttons") or {}).get(name)
        if not isinstance(b, dict):
            return None
        vals = [b.get("fx"), b.get("fy"), b.get("fw"), b.get("fh")]
        if any(v is None for v in vals):
            return None
        return tuple(float(v) for v in vals)

    def timing_floor(self, street):
        d = {"preflop": 1.5, "flop": 3.0, "turn": 3.0, "river": 5.0}
        d.update({k: v for k, v in self.timing.items() if isinstance(v, (int, float))})
        return float(d.get(street, 3.0))


# =============================================================================================
# GEOMETRIA (fracao do client -> coord de TELA). set_dpi_aware/client_rect_screen locais (molde
# suprema_click) p/ nao arrastar dependencias de OCR; so ctypes.
# =============================================================================================
def set_dpi_aware():
    import ctypes
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_V2
        return True
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
            return True
        except Exception:
            return False


def client_rect_screen(hwnd):
    """(left, top, width, height) do CLIENT em coords de TELA (fisicas se DPI-aware)."""
    import ctypes
    import ctypes.wintypes as wt
    u = ctypes.windll.user32
    r = wt.RECT()
    u.GetClientRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    pt = wt.POINT(0, 0)
    u.ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x, pt.y, w, h


def frac_center_to_screen(client_rect, frac):
    """(fx,fy,fw,fh) relativo ao client -> (sx,sy) do CENTRO do alvo em coord de TELA.
    PURO/testavel: recebe o client_rect (left,top,w,h) ja resolvido."""
    left, top, w, h = client_rect
    fx, fy, _fw, _fh = frac
    return int(round(left + fx * w)), int(round(top + fy * h))


def find_xpoker_instances(process="X-Poker.exe"):
    """[(pid, hwnd)] da janela PRINCIPAL (maior area de client) de cada instancia. Molde suprema_operar."""
    import ctypes
    import ctypes.wintypes as wt
    try:
        import psutil
        pids = {p.info["pid"] for p in psutil.process_iter(["pid", "name"])
                if (p.info.get("name") or "").lower() == process.lower()}
    except Exception:
        pids = set()
    if not pids:
        return []
    u = ctypes.windll.user32
    best = {}
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)

    def _cb(hwnd, _lp):
        if not u.IsWindowVisible(hwnd):
            return True
        pid = wt.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids:
            r = wt.RECT()
            u.GetClientRect(hwnd, ctypes.byref(r))
            area = (r.right - r.left) * (r.bottom - r.top)
            cur = best.get(pid.value)
            if cur is None or area > cur[0]:
                best[pid.value] = (area, hwnd)
        return True

    u.EnumWindows(WNDENUMPROC(_cb), 0)
    return [(pid, hw) for pid, (ar, hw) in best.items() if hw]


def find_xpoker_hwnd(process="X-Poker.exe"):
    inst = find_xpoker_instances(process)
    return inst[0][1] if inst else None


class HwndResolver:
    """Scaffold do binding room_id -> janela (HWND). HOJE: uma janela (a principal do X-Poker)
    p/ todas as mesas. MULTI-MESA (TODO calibracao viva): mapear cada room_id a um HWND/coluna,
    igual ao tiling da Suprema. `bind(room_id, hwnd)` registra; `resolve(room_id)` busca, caindo
    no default. Em DRY sem Windows, `default_rect` injeta um client_rect ficticio p/ teste."""

    def __init__(self, default_hwnd=None, default_rect=None):
        self._map = {}
        self.default_hwnd = default_hwnd
        self.default_rect = default_rect

    def bind(self, room_id, hwnd):
        self._map[str(room_id)] = hwnd

    def resolve(self, room_id):
        return self._map.get(str(room_id), self.default_hwnd)

    def client_rect(self, room_id):
        """(left,top,w,h) do client da mesa. Usa default_rect injetado (teste) ou mede o HWND."""
        if self.default_rect is not None:
            return self.default_rect
        hwnd = self.resolve(room_id)
        if hwnd is None:
            return None
        return client_rect_screen(hwnd)


# =============================================================================================
# PLANO DE ACAO (decisao do cerebro + fichas EXATAS da rede -> acao concreta). Molde suprema_act.
# =============================================================================================
_FAM_FOLD = frozenset({"fold"})
_FAM_CHECK = frozenset({"check"})
_FAM_CALL = frozenset({"call", "limp", "overlimp", "complete"})
_FAM_ALLIN = frozenset({"all_in", "allin", "open_shove", "shove", "jam"})
_FAM_RAISE = frozenset({"raise", "raises", "bet", "bets", "open_raise", "open", "min_raise",
                        "reraise", "3bet", "4bet", "5bet", "three_bet", "four_bet", "five_bet",
                        "squeeze", "isolate", "iso"})


def _rec_family(rec):
    r = (rec or "").lower().replace("-", "_")
    if r in _FAM_FOLD:
        return FOLD
    if r in _FAM_CHECK:
        return CHECK
    if r in _FAM_CALL:
        return CALL
    if r in _FAM_ALLIN:
        return ALL_IN
    if r in _FAM_RAISE:
        return RAISE
    if any(k in r for k in ("shove", "jam", "allin", "all_in")):
        return ALL_IN
    if any(k in r for k in ("raise", "bet", "squeeze", "iso")):
        return RAISE
    return None


def _pos_int(x):
    try:
        v = int(x)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


class Turn:
    """Fatos EXATOS da vez do heroi, lidos da REDE (ActionInfoBroadcast/room). Define a legalidade
    e o sizing sem OCR. require_call==0/None => CHECK de graca; >0 => CALL/FOLD; min/max_raise
    presentes => aumentar/apostar legal; max_raise = teto (all-in efetivo)."""

    def __init__(self, require_call=None, min_raise=None, max_raise=None, hero_stack=None,
                 bb_chips=None, street="preflop"):
        self.require_call = _pos_int(require_call) or 0
        self.min_raise = _pos_int(min_raise)
        self.max_raise = _pos_int(max_raise)
        self.hero_stack = _pos_int(hero_stack)
        self.bb_chips = _pos_int(bb_chips)
        self.street = street

    @property
    def check_free(self):
        return self.require_call <= 0

    @property
    def can_call(self):
        return self.require_call > 0

    @property
    def can_aggress(self):
        return self.max_raise is not None and self.max_raise > 0

    @classmethod
    def from_rec(cls, rec, street="preflop"):
        return cls(require_call=rec.get("to_call_chips"),
                   min_raise=rec.get("min_raise_chips"),
                   max_raise=rec.get("max_raise_chips"),
                   hero_stack=rec.get("hero_stack_chips"),
                   bb_chips=((rec.get("state") or {}).get("bb_chips")),
                   street=street)


def _target_chips_from_advice(dec, turn):
    """Fichas-alvo do aumento a partir do size do cerebro (sizing.size_bb x bb; senao multiplier).
    None => usa o min-raise da rede. Molde suprema_act._target_chips, mas bb vem da REDE (exato)."""
    sizing = (dec or {}).get("sizing") or {}
    size_bb = sizing.get("size_bb")
    if isinstance(size_bb, (int, float)) and turn.bb_chips:
        return float(size_bb) * turn.bb_chips
    mult = sizing.get("multiplier") or (dec or {}).get("target_multiplier")
    if isinstance(mult, (int, float)) and turn.bb_chips:
        return float(mult) * turn.bb_chips
    return None


def _clamp(chips, lo, hi):
    if isinstance(lo, (int, float)):
        chips = max(chips, lo)
    if isinstance(hi, (int, float)):
        chips = min(chips, hi)
    return chips


def plan_xpoker_action(dec, turn):
    """{action, chips?, reason}. `dec` = dict do cerebro (status/recommended/sizing); `turn` = Turn
    (fichas EXATAS da rede). Regras herdadas: NUNCA folda de graca (fold->check se check_free);
    RAISE sem agressao legal cai p/ CALL/CHECK; size clampado a [min,max]; >=max => all-in."""
    if not isinstance(dec, dict) or dec.get("status") not in ("ADVICE",):
        # xpoker_state usa advise_from_protobuf: sucesso vem com action/recommended; ABSTAIN tem status
        if isinstance(dec, dict) and dec.get("status") == "ABSTAIN":
            return dict(action=ABSTAIN, reason="CEREBRO_ABSTEM:%s" % dec.get("reason"))
        # aceita tambem o formato do advise_postflop/preflop (sem status=ADVICE) via 'recommended'/'action'
    rec_label = None
    if isinstance(dec, dict):
        rec_label = dec.get("recommended") or dec.get("action")
    fam = _rec_family(rec_label)
    if fam is None:
        return dict(action=ABSTAIN, reason="REC_DESCONHECIDO:%s" % rec_label)

    if fam == FOLD:
        if turn.check_free:
            return dict(action=CHECK, reason="FOLD->CHECK_GRATIS")
        return dict(action=FOLD, reason="fold")

    if fam == CHECK:
        if turn.check_free:
            return dict(action=CHECK, reason="check")
        if turn.can_call and turn.require_call <= 0:
            return dict(action=CALL, chips=0, reason="CHECK->CALL0")
        return dict(action=ABSTAIN, reason="CHECK_INDISPONIVEL")

    if fam == CALL:
        if turn.can_call:
            return dict(action=CALL, chips=turn.require_call, reason="call")
        if turn.check_free:
            return dict(action=CHECK, reason="CALL->CHECK")
        return dict(action=ABSTAIN, reason="CALL_INDISPONIVEL")

    want_jam = False
    if fam == ALL_IN:
        want_jam = True
        fam = RAISE

    if fam == RAISE:
        if turn.can_aggress:
            if want_jam:
                target = turn.max_raise
            else:
                target = _target_chips_from_advice(dec, turn)
                if target is None:
                    target = turn.min_raise
            if target is None:
                # agressao legal mas sem size lido -> EMITE raise sem chips (adapter resolve ao vivo).
                return dict(action=RAISE, chips=None,
                            reason=("jam_size_nao_lido" if want_jam else "RAISE_SIZE_NAO_LIDO"))
            chips = _clamp(float(target), turn.min_raise, turn.max_raise)
            if turn.max_raise is not None and chips >= turn.max_raise:
                return dict(action=ALL_IN, chips=turn.max_raise,
                            reason=("jam" if want_jam else "RAISE_NO_TETO->ALL_IN"))
            return dict(action=RAISE, chips=round(chips, 2), reason=("jam_slider" if want_jam else "raise"))
        # sem agressao legal: paga (nunca folda o premium) senao checa de graca
        if turn.can_call:
            return dict(action=CALL, chips=turn.require_call,
                        reason=("JAM_SEM_AUMENTO->CALL" if want_jam else "RAISE_SEM_BOTAO->CALL"))
        if turn.check_free:
            return dict(action=CHECK, reason="RAISE_SEM_BOTAO->CHECK")
        return dict(action=ABSTAIN, reason="RAISE_SEM_BOTAO_NEM_CALL")

    return dict(action=ABSTAIN, reason="SEM_MAPA")


# =============================================================================================
# ADAPTER de ENTRADA do size do aumento (barra / preset / digitar). Interface documentada;
# a mecanica real e a CALIBRACAO ficam p/ o vivo — ate la devolve NOT_CALIBRATED (DRY).
# =============================================================================================
class XPokerRaiseAdapter:
    """Interface do size de aumento. set_raise_size(target_chips, turn, client_rect, click) deve:
      - method 'slider': arrastar o handle do trilho ate a fracao alvo (require/min/max -> posicao);
      - method 'preset' : clicar o preset cujo rotulo casa o alvo;
      - method 'type'   : focar input_box e digitar o valor.
    Enquanto o layout NAO estiver calibrado (ou faltar o alvo do metodo), devolve
    {'ok': False, 'reason': 'NOT_CALIBRATED'} e NAO toca em nada. Calibrar ao vivo."""

    def __init__(self, layout):
        self.layout = layout

    def set_raise_size(self, target_chips, turn, client_rect, *, drag=None, click=None):
        if not self.layout.calibrated:
            return dict(ok=False, reason="NOT_CALIBRATED", method=self.layout.raise_method,
                        target_chips=target_chips)
        # Calibrado: a implementacao concreta de cada metodo entra AQUI (slider/preset/type),
        # usando drag()/click() arbitrados. Mantido como TODO explicito p/ nao chutar pixel.
        return dict(ok=False, reason="RAISE_ENTRY_TODO", method=self.layout.raise_method,
                    target_chips=target_chips)


# =============================================================================================
# EXECUTOR — orquestra decisao -> (gates) -> clique. Consome o on_decision do XPokerTable.
# =============================================================================================
def street_of(board_len):
    if board_len >= 5:
        return "river"
    if board_len == 4:
        return "turn"
    if board_len >= 3:
        return "flop"
    return "preflop"


_DETERMINISTIC_SRC = frozenset({"self_detail", "manual"})


class XPokerExecutor:
    """Liga a decisao do xpoker_state ao clique. DRY por padrao. So clica quando:
       hero_seat_src DETERMINISTICO + layout CALIBRADO + control RUNNING (armado) + re-valida OK.
    `adapter` = cursor arbitrado (move_to/click_once/drag); None em DRY/teste puro.
    `control` = bot_control.BotControl (gate de arme); None => sempre DRY.
    `table_ref()` devolve o XPokerTable (p/ re-ler o room na revalidacao)."""

    def __init__(self, layout, resolver, *, adapter=None, control=None, table_ref=None,
                 log=None, sleep=None, clock=None, think=True):
        self.layout = layout
        self.resolver = resolver
        self.adapter = adapter
        self.control = control
        self.table_ref = table_ref
        self.log = log or (lambda *a: None)
        import time as _t
        self._sleep = sleep or _t.sleep
        self._clock = clock or _t.monotonic
        self._think = think
        self.raise_adapter = XPokerRaiseAdapter(layout)
        self.actions = []        # historico de resultados (p/ teste/replay)

    # ---- gates ----
    def _armed(self):
        return self.control is not None and self.control.execution_allowed()

    def _room(self, room_id):
        t = self.table_ref() if self.table_ref else None
        return t.room(room_id) if t is not None else None

    def _revalidate(self, room_id, plan):
        """Imediatamente antes do clique: ainda e a vez do heroi + acao ainda legal. (room, Turn, ok)."""
        room = self._room(room_id)
        if room is None:
            return None, None, True   # sem table ref (teste de plano puro): nao bloqueia
        if room.hero_seat is None or room.cur_actor != room.hero_seat:
            return room, None, False
        turn = Turn(require_call=room.to_call_chips, min_raise=room.min_raise_chips,
                    max_raise=room.max_raise_chips,
                    hero_stack=(room.seats.get(room.hero_seat) or {}).get("stack"),
                    bb_chips=room.bb_chips, street=street_of(len(room.board_ints)))
        act = plan.get("action")
        if act == FOLD and turn.check_free:        # ficou de graca no meio -> nao folda
            return room, turn, False
        if act == CALL and not turn.can_call:
            return room, turn, False
        if act in (RAISE, ALL_IN) and not turn.can_aggress:
            return room, turn, False
        return room, turn, True

    # ---- callback do XPokerTable ----
    def handle_decision(self, room_id, dec, rec):
        """on_decision(room_id, decision, rec) do XPokerTable. Devolve o dict de resultado (tb logado)."""
        street = street_of(len(rec.get("board") or []))
        turn = Turn.from_rec(rec, street=street)
        plan = plan_xpoker_action(dec, turn)
        res = dict(room=room_id, hand=rec.get("hand"), hero_seat=rec.get("hero_seat"),
                   hero_seat_src=rec.get("hero_seat_src"), street=street, plan=plan,
                   decision=rec.get("decision"), clicked=False, reason=None, screen=None)

        # gate 1: acao nula
        if plan["action"] in (WAIT, ABSTAIN):
            res["reason"] = "SKIP:%s" % plan.get("reason")
            return self._finish(res, dry_reason="acao nula")

        # alvos de tela (coords que clicaria) — p/ o Eduardo validar mesmo em DRY
        res["screen"] = self._plan_screen(room_id, plan)

        # gate 2: hero_seat DETERMINISTICO (LEI M1) — fallback de showdown NAO autoriza clique
        if rec.get("hero_seat_src") not in _DETERMINISTIC_SRC:
            res["reason"] = "NAO_DETERMINISTICO:%s" % rec.get("hero_seat_src")
            return self._finish(res, dry_reason="hero_seat nao-deterministico")

        # gate 3: layout calibrado
        if not self.layout.calibrated:
            res["reason"] = "LAYOUT_NAO_CALIBRADO"
            return self._finish(res, dry_reason="layout placeholder")

        # gate 4: timing (pos-flop>=3s, river>=5s). So pensa de verdade quando pode clicar.
        floor = self.layout.timing_floor(street)
        res["think_floor_s"] = floor

        # gate 5: arme
        if not self._armed():
            res["reason"] = "NAO_ARMADO"
            return self._finish(res, dry_reason="control pausado/ausente")

        if self._think:
            self._sleep(floor)

        # gate 6: RE-VALIDA na hora do clique
        _room, _turn2, ok = self._revalidate(room_id, plan)
        if not ok:
            res["reason"] = "REVALIDACAO_FALHOU"
            return self._finish(res, dry_reason="vez/acao mudou")

        # CLIQUE
        res["reason"] = "CLICK"
        res["exec"] = self._execute(room_id, plan, _turn2 or turn)
        res["clicked"] = bool((res["exec"] or {}).get("ok"))
        self.actions.append(res)
        self.log("[operar_xpoker] CLIQUE mesa %s %s -> %s" % (room_id, plan, res["exec"]))
        return res

    def _finish(self, res, dry_reason):
        self.actions.append(res)
        self.log("[operar_xpoker] DRY mesa %s street=%s plan=%s coords=%s (%s)"
                 % (res["room"], res["street"], res["plan"], res.get("screen"), dry_reason))
        return res

    # ---- coords do plano (DRY mostra o que clicaria) ----
    def _plan_screen(self, room_id, plan):
        cr = None
        try:
            cr = self.resolver.client_rect(room_id)
        except Exception:
            cr = None
        if cr is None:
            return dict(note="SEM_JANELA/SEM_RECT")
        out = {}
        act = plan["action"]
        names = {FOLD: ["fold"], CHECK: ["check"], CALL: ["call"],
                 RAISE: ["raise", "confirm"], ALL_IN: ["allin"]}.get(act, [])
        for nm in names:
            fr = self.layout.button(nm)
            out[nm] = (frac_center_to_screen(cr, fr) if fr else "PLACEHOLDER")
        return out

    # ---- execucao do clique (via adapter arbitrado) ----
    def _execute(self, room_id, plan, turn):
        if self.adapter is None:
            return dict(ok=False, reason="SEM_ADAPTER")
        cr = self.resolver.client_rect(room_id)
        if cr is None:
            return dict(ok=False, reason="SEM_RECT")
        act = plan["action"]
        if act in (FOLD, CHECK, CALL, ALL_IN):
            btn = {FOLD: "fold", CHECK: "check", CALL: "call", ALL_IN: "allin"}[act]
            return self._click_button(btn, cr)
        if act == RAISE:
            # abre painel -> seta size (adapter) -> confirma
            open_res = self._click_button("raise", cr)
            if not open_res.get("ok"):
                return dict(ok=False, reason="RAISE_ABRIR_FALHOU", open=open_res)
            size_res = self.raise_adapter.set_raise_size(
                plan.get("chips"), turn, cr, drag=getattr(self.adapter, "drag", None),
                click=self._click_abs)
            if not size_res.get("ok"):
                return dict(ok=False, reason="RAISE_SIZE:%s" % size_res.get("reason"),
                            size=size_res, maybe_sent=True)
            conf_res = self._click_button("confirm", cr)
            return dict(ok=bool(conf_res.get("ok")), open=open_res, size=size_res, confirm=conf_res)
        return dict(ok=False, reason="ACAO_SEM_EXEC:%s" % act)

    def _click_button(self, name, client_rect):
        fr = self.layout.button(name)
        if fr is None:
            return dict(ok=False, reason="BOTAO_PLACEHOLDER:%s" % name)
        sx, sy = frac_center_to_screen(client_rect, fr)
        return self._click_abs(sx, sy)

    def _click_abs(self, sx, sy):
        rep = self.adapter.click_once(sx, sy)
        if rep.get("skipped"):
            return dict(ok=False, reason="CURSOR_OCUPADO", screen=(sx, sy))
        return dict(ok=bool(rep.get("released")), screen=(sx, sy), report=rep)


# =============================================================================================
# WIRING (offline replay / live). Live precisa de sessao viva do X-Poker.
# =============================================================================================
def build_table_and_executor(layout, resolver, *, advisor=None, adapter=None, control=None,
                             mode="chip_ev", stage="mid", log=print, think=True):
    """Monta XPokerTable(advise=True) + XPokerExecutor ligados pelo on_decision. Devolve (table, ex)."""
    import xpoker_state
    holder = {}
    ex = XPokerExecutor(layout, resolver, adapter=adapter, control=control,
                        table_ref=lambda: holder.get("table"), log=log, think=think)
    table = xpoker_state.XPokerTable(advise=True, advisor=advisor,
                                     on_decision=ex.handle_decision, log=log, mode=mode, stage=stage)
    holder["table"] = table
    return table, ex


def run_replay(path, *, hero_seat=None, room_id=None, mode="chip_ev", stage="mid", log=print):
    """OFFLINE/DRY: alimenta um dump real de frames, opcionalmente fixando o assento do heroi
    (manual=DETERMINISTICO) p/ exercitar o executor sem clique. Nunca clica (sem adapter/control)."""
    import xpoker_state
    layout = XPokerLayout.load()
    resolver = HwndResolver(default_rect=(0, 0, 1920, 1080))   # rect ficticio p/ mostrar coords em DRY
    table, ex = build_table_and_executor(layout, resolver, mode=mode, stage=stage, log=log, think=False)
    if hero_seat is not None:
        # precisa do room_id; se nao vier, descobre o 1o room dos frames
        frames = xpoker_state.iter_frames_bin(path)
        rid = room_id or next((rid for _pt, rid, _m in frames if rid is not None), None)
        if rid is not None:
            table.set_hero_seat(rid, hero_seat, src="manual")
        for pt, fr_rid, msg in frames:
            table.feed(pt, fr_rid, msg)
    else:
        xpoker_state.replay_bin(path, table)
    log("[operar_xpoker] replay: %d decisoes, %d acoes (cliques=%d)"
        % (len(table.decisions), len(ex.actions),
           sum(1 for a in ex.actions if a.get("clicked"))))
    return table, ex


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay", help="dump .bin p/ DRY offline")
    ap.add_argument("--hero-seat", type=int, default=None, help="fixa o assento do heroi (manual) no replay")
    ap.add_argument("--room-id", default=None)
    ap.add_argument("--live", action="store_true", help="ao vivo (precisa sessao X-Poker)")
    ap.add_argument("--bb", type=float, default=None, help="BB em fichas (so p/ log no vivo)")
    ap.add_argument("--process", default="X-Poker.exe")
    ap.add_argument("--mode", default="chip_ev")
    ap.add_argument("--stage", default="mid")
    ap.add_argument("--seconds", type=float, default=0.0)
    ap.add_argument("--arm", action="store_true", help="ARMA o clique (ainda precisa Ctrl+Alt+R). Sem isso=DRY.")
    args = ap.parse_args()

    if args.replay:
        run_replay(args.replay, hero_seat=args.hero_seat, room_id=args.room_id,
                   mode=args.mode, stage=args.stage)
        return

    if not args.live:
        print("[operar_xpoker] nada a fazer: use --replay <bin> (DRY offline) ou --live.")
        return

    # ---- AO VIVO ----
    set_dpi_aware()
    layout = XPokerLayout.load()
    hwnd = find_xpoker_hwnd(args.process)
    if not hwnd:
        print("[operar_xpoker] nao achei a janela do X-Poker (%s aberto numa mesa?)." % args.process)
        return
    resolver = HwndResolver(default_hwnd=hwnd)
    left, top, w, h = client_rect_screen(hwnd)
    print("[operar_xpoker] janela X-Poker hwnd=%s client=%dx%d @ (%d,%d) calibrado=%s"
          % (hwnd, w, h, left, top, layout.calibrated))

    # arme + hotkeys (Ctrl+Alt+R arma, P pausa, D desabilita) — molde bot_control
    import bot_control
    from cursor_input_win import WindowsCursorInput
    from cursor_arbiter import make_arbitrated_adapter
    control = bot_control.BotControl()
    if args.arm:
        control.resume()          # DISABLED->PAUSED; so RUNNING apos 2o resume (Ctrl+Alt+R)
    listener = bot_control.HotkeyListener(control)
    listener.start()
    adapter = make_arbitrated_adapter(WindowsCursorInput(), plataforma="XPOKER")

    advisor = None
    try:
        from assistir_suprema import load_advisor
        advisor = load_advisor()
    except Exception:
        pass
    table, ex = build_table_and_executor(layout, resolver, advisor=advisor, adapter=adapter,
                                         control=control, mode=args.mode, stage=args.stage)
    print("[operar_xpoker] %s. Ctrl+Alt+R arma, Ctrl+Alt+P pausa, Ctrl+Alt+D desabilita."
          % ("ARMADO (RUNNING apos Ctrl+Alt+R)" if args.arm else "DRY-RUN (nunca clica)"))
    if not layout.calibrated:
        print("[operar_xpoker] AVISO: layout.calibrated=false -> FORCA DRY (coordenadas sao PLACEHOLDER).")

    import capturar_xpoker_net
    capturar_xpoker_net.run_wsarecv(process=args.process, seconds=args.seconds,
                                    on_message=table.feed, table=None, log=print)
    listener.stop()
    print("[operar_xpoker] fim. cliques=%d" % sum(1 for a in ex.actions if a.get("clicked")))


if __name__ == "__main__":
    main()
