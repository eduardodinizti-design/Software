"""Prova DRY do executor de clique do X-Poker (operar_xpoker). NENHUM clique real.

HONESTIDADE:
  - SINTETICO: os testes de plano (plan_xpoker_action), de geometria e dos GATES usam dados
    montados em codigo (marcados). Nenhum toca no SO (adapter = fake que so registra).
  - REAL: o teste end-to-end alimenta um dump de BYTES REAIS (logs/xpoker_raw/*.bin) pelo
    leitor + executor em DRY e prova que uma decisao real vira um PLANO com coordenadas, 0 cliques.
  - O ASSENTO do heroi e INJETADO (manual=deterministico) no teste real — mesma lacuna ja
    documentada no Milestone 1 (o stream nao carrega o assento in-hand).
  - CALIBRACAO viva PENDENTE: os pixels dos botoes sao PLACEHOLDER; os testes que exercitam o
    clique usam um layout calibrado SINTETICO (fracoes fabricadas), nunca os pixels reais.
"""
import unittest

import operar_xpoker as OX


# ---------------- fakes (SINTETICO; nenhum toca no SO) ----------------
class FakeControl:
    def __init__(self, allowed=True):
        self._a = allowed

    def execution_allowed(self):
        return self._a


class FakeAdapter:
    def __init__(self):
        self.clicks = []
        self.drags = []

    def click_once(self, x=None, y=None, **k):
        self.clicks.append((x, y))
        return dict(released=True, down_accepted=1, up_accepted=1)

    def drag(self, *a, **k):
        self.drags.append((a, k))
        return dict(released=True)


class _Room:
    def __init__(self, hero_seat, cur_actor, to_call, mn, mx, stack, board=0, bb=160000):
        self.hero_seat = hero_seat
        self.cur_actor = cur_actor
        self.to_call_chips = to_call
        self.min_raise_chips = mn
        self.max_raise_chips = mx
        self.bb_chips = bb
        self.board_ints = [0] * board
        self.seats = {hero_seat: {"stack": stack}}


class _Table:
    def __init__(self, room):
        self._r = room

    def room(self, _rid):
        return self._r


CALIB = {
    "calibrated": True,
    "buttons": {
        "fold": {"fx": 0.30, "fy": 0.90, "fw": 0.08, "fh": 0.05},
        "check": {"fx": 0.50, "fy": 0.90, "fw": 0.08, "fh": 0.05},
        "call": {"fx": 0.50, "fy": 0.90, "fw": 0.08, "fh": 0.05},
        "raise": {"fx": 0.70, "fy": 0.90, "fw": 0.08, "fh": 0.05},
        "allin": {"fx": 0.85, "fy": 0.90, "fw": 0.08, "fh": 0.05},
        "confirm": {"fx": 0.70, "fy": 0.80, "fw": 0.08, "fh": 0.05},
    },
    "raise_entry": {"method": "slider"},
    "timing_floors_s": {"preflop": 1.5, "flop": 3.0, "turn": 3.0, "river": 5.0},
}


def _rec(**kw):
    r = dict(room="1", hand="h1", hero_seat=2, hero_seat_src="manual", board=[],
             to_call_chips=0, min_raise_chips=None, max_raise_chips=None,
             hero_stack_chips=100000, state={"bb_chips": 160000}, decision={})
    r.update(kw)
    return r


# ---------------- SINTETICO: plano de acao ----------------
class PlanoAcao(unittest.TestCase):
    def test_fold_enfrentando_aposta(self):
        t = OX.Turn(require_call=500, max_raise=10000)
        p = OX.plan_xpoker_action({"recommended": "fold"}, t)
        self.assertEqual(p["action"], OX.FOLD)

    def test_fold_de_graca_vira_check(self):
        t = OX.Turn(require_call=0)
        p = OX.plan_xpoker_action({"recommended": "fold"}, t)
        self.assertEqual(p["action"], OX.CHECK)   # NUNCA folda de graca

    def test_call_usa_require_call_exato(self):
        t = OX.Turn(require_call=750)
        p = OX.plan_xpoker_action({"recommended": "call"}, t)
        self.assertEqual((p["action"], p["chips"]), (OX.CALL, 750))

    def test_raise_size_clampado_ao_intervalo_da_rede(self):
        # size_bb=3 * bb(160000)=480000; min=200000 max=400000 -> clampa no teto -> ALL_IN
        t = OX.Turn(min_raise=200000, max_raise=400000, bb_chips=160000)
        p = OX.plan_xpoker_action({"recommended": "raise", "sizing": {"size_bb": 3}}, t)
        self.assertEqual(p["action"], OX.ALL_IN)
        self.assertEqual(p["chips"], 400000)

    def test_raise_size_dentro_do_intervalo(self):
        t = OX.Turn(min_raise=200000, max_raise=2000000, bb_chips=160000)
        p = OX.plan_xpoker_action({"recommended": "raise", "sizing": {"size_bb": 3}}, t)
        self.assertEqual(p["action"], OX.RAISE)
        self.assertEqual(p["chips"], 480000.0)

    def test_allin_vai_ao_teto(self):
        t = OX.Turn(min_raise=200000, max_raise=900000, bb_chips=160000)
        p = OX.plan_xpoker_action({"recommended": "shove"}, t)
        self.assertEqual((p["action"], p["chips"]), (OX.ALL_IN, 900000))

    def test_raise_sem_size_sem_min_emite_sem_chips(self):
        t = OX.Turn(max_raise=900000)   # agressao legal, mas sem min nem size -> chips None
        p = OX.plan_xpoker_action({"recommended": "bet"}, t)
        self.assertEqual(p["action"], OX.RAISE)
        self.assertIsNone(p["chips"])

    def test_raise_sem_botao_cai_para_call(self):
        t = OX.Turn(require_call=300)   # sem max_raise => nao pode agredir -> paga (nao folda premium)
        p = OX.plan_xpoker_action({"recommended": "raise"}, t)
        self.assertEqual((p["action"], p["chips"]), (OX.CALL, 300))

    def test_cerebro_abstem(self):
        p = OX.plan_xpoker_action({"status": "ABSTAIN", "reason": "HERO_SEAT_UNKNOWN"}, OX.Turn())
        self.assertEqual(p["action"], OX.ABSTAIN)


# ---------------- SINTETICO: geometria + layout ----------------
class Geometria(unittest.TestCase):
    def test_centro_da_fracao_para_tela(self):
        self.assertEqual(OX.frac_center_to_screen((0, 0, 1920, 1080), (0.5, 0.5, 0.1, 0.05)),
                         (960, 540))

    def test_offset_de_tela(self):
        self.assertEqual(OX.frac_center_to_screen((100, 200, 1000, 1000), (0.3, 0.4, 0, 0)),
                         (400, 600))


class LayoutReal(unittest.TestCase):
    def test_layout_do_disco_e_placeholder(self):
        lay = OX.XPokerLayout.load()
        self.assertFalse(lay.calibrated, "o layout versionado DEVE vir calibrated=false")
        self.assertIsNone(lay.button("fold"), "botao PLACEHOLDER deve devolver None")

    def test_timing_floors_lei(self):
        lay = OX.XPokerLayout.load()
        self.assertGreaterEqual(lay.timing_floor("river"), 5.0)
        self.assertGreaterEqual(lay.timing_floor("flop"), 3.0)


# ---------------- SINTETICO: gates do executor ----------------
def _exec(layout_data=CALIB, control=None, adapter=None, table_ref=None):
    lay = OX.XPokerLayout(layout_data)
    resolver = OX.HwndResolver(default_rect=(0, 0, 1920, 1080))
    return OX.XPokerExecutor(lay, resolver, adapter=adapter, control=control,
                             table_ref=table_ref, think=False)


class GatesExecutor(unittest.TestCase):
    def test_layout_placeholder_forca_dry(self):
        # layout do DISCO (nao calibrado) + armado + deterministico -> NAO clica
        lay = OX.XPokerLayout.load()
        ex = OX.XPokerExecutor(lay, OX.HwndResolver(default_rect=(0, 0, 1920, 1080)),
                               adapter=FakeAdapter(), control=FakeControl(True), think=False)
        res = ex.handle_decision("1", {"recommended": "fold"}, _rec(to_call_chips=500))
        self.assertFalse(res["clicked"])
        self.assertEqual(res["reason"], "LAYOUT_NAO_CALIBRADO")

    def test_hero_seat_nao_deterministico_nao_clica(self):
        ad = FakeAdapter()
        ex = _exec(control=FakeControl(True), adapter=ad)
        res = ex.handle_decision("1", {"recommended": "fold"},
                                 _rec(hero_seat_src="showdown", to_call_chips=500))
        self.assertFalse(res["clicked"])
        self.assertTrue(res["reason"].startswith("NAO_DETERMINISTICO"))
        self.assertEqual(ad.clicks, [])

    def test_nao_armado_nao_clica(self):
        ad = FakeAdapter()
        ex = _exec(control=FakeControl(False), adapter=ad)
        res = ex.handle_decision("1", {"recommended": "fold"}, _rec(to_call_chips=500))
        self.assertFalse(res["clicked"])
        self.assertEqual(res["reason"], "NAO_ARMADO")
        self.assertEqual(ad.clicks, [])

    def test_armado_calibrado_deterministico_CLICA_fold(self):
        ad = FakeAdapter()
        ex = _exec(control=FakeControl(True), adapter=ad)   # table_ref=None -> revalidacao passa
        res = ex.handle_decision("1", {"recommended": "fold"}, _rec(to_call_chips=500))
        self.assertTrue(res["clicked"], res)
        self.assertEqual(res["reason"], "CLICK")
        # clicou no centro do botao fold: fx0.30*1920=576, fy0.90*1080=972
        self.assertEqual(ad.clicks, [(576, 972)])

    def test_revalidacao_falha_quando_vez_muda(self):
        ad = FakeAdapter()
        room = _Room(hero_seat=2, cur_actor=5, to_call=500, mn=None, mx=10000, stack=100000)
        ex = _exec(control=FakeControl(True), adapter=ad, table_ref=lambda: _Table(room))
        res = ex.handle_decision("1", {"recommended": "fold"}, _rec(to_call_chips=500))
        self.assertFalse(res["clicked"])
        self.assertEqual(res["reason"], "REVALIDACAO_FALHOU")
        self.assertEqual(ad.clicks, [])

    def test_raise_calibrado_abre_mas_size_todo(self):
        # RAISE: abre painel (clica raise) mas o adapter de size e NOT calibrado p/ slider real
        ad = FakeAdapter()
        ex = _exec(control=FakeControl(True), adapter=ad)
        res = ex.handle_decision("1", {"recommended": "raise", "sizing": {"size_bb": 3}},
                                 _rec(to_call_chips=0, min_raise_chips=320000, max_raise_chips=2000000))
        # abriu o painel (1 clique no raise) mas NAO confirmou (size TODO) -> nao concluiu
        self.assertFalse(res["clicked"])
        self.assertIn("RAISE_SIZE", res["exec"]["reason"])


# ---------------- REAL: dump de bytes reais -> plano, 0 cliques (DRY) ----------------
try:
    import test_xpoker_state as TXS
    _HAVE_REAL = bool(TXS.HAVE_PB and TXS.BINS)
except Exception:
    _HAVE_REAL = False


@unittest.skipUnless(_HAVE_REAL, "sem dump real do X-Poker (captura viva)")
class RealDryEndToEnd(unittest.TestCase):
    def test_mao_real_vira_plano_sem_clicar(self):
        XS = TXS.XS
        # acha a 1a mao completa num dump real
        path = seg = room = None
        for b in TXS.BINS:
            fr = XS.iter_frames_bin(b)
            rid, s = TXS.RealHandToDecision._first_complete(fr)
            if s is not None:
                path, seg, room = b, s, rid
                break
        self.assertIsNotNone(seg, "nenhuma mao completa nos dumps reais")
        hero_seat = next(m.seat_id for p, _r, m in seg if p == "pk.ActionInfoBroadcastBRC")

        lay = OX.XPokerLayout.load()                       # PLACEHOLDER (calibrated=false)
        resolver = OX.HwndResolver(default_rect=(0, 0, 1920, 1080))
        table, ex = OX.build_table_and_executor(lay, resolver, think=False, log=lambda *a: None)
        table.set_hero_seat(room, hero_seat, src="manual")  # INJETADO (deterministico, marcado)
        for pt, rid, msg in seg:
            table.feed(pt, rid, msg)

        self.assertGreaterEqual(len(ex.actions), 1, "o executor nao recebeu nenhuma decisao real")
        a = ex.actions[0]
        self.assertIn(a["plan"]["action"], (OX.FOLD, OX.CHECK, OX.CALL, OX.RAISE, OX.ALL_IN,
                                            OX.WAIT, OX.ABSTAIN))
        # DRY garantido: layout placeholder -> nenhum clique, mesmo com decisao real
        self.assertEqual(sum(1 for x in ex.actions if x.get("clicked")), 0)
        if a["plan"]["action"] not in (OX.WAIT, OX.ABSTAIN):
            self.assertEqual(a["reason"], "LAYOUT_NAO_CALIBRADO")


if __name__ == "__main__":
    unittest.main(verbosity=2)
