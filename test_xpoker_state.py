"""Prova do LEITOR do X-Poker: frame REAL -> decode -> estado reconstruido -> cerebro compartilhado.

HONESTIDADE:
  - Os BYTES sao REAIS (logs/xpoker_raw/*.bin, capturados do X-Poker vivo do Eduardo 04/12).
  - O encoding de carta e a estrutura dos eventos sao validados contra esses bytes reais.
  - O ASSENTO DO HEROI e INJETADO na prova de decisao (o stream nao o carrega in-hand; so o
    handshake de entrada/olho de showdown o dao — lacuna documentada). Isso esta explicitamente
    marcado; tudo o mais (cartas do heroi, posicoes, board, to_call, pote) vem do byte real.
  - O teste de APRENDIZADO do assento usa mensagens montadas em codigo (SINTETICO) p/ exercitar a
    logica de correlacao de showdown de forma deterministica.

Pula o que depende de dump real se o .bin nao existir (captura e passo vivo, sequencial)."""
import glob
import os
import unittest

import xpoker_proto as X
import xpoker_state as XS
from ppp_cards import decode_cards

REPO = os.path.dirname(os.path.abspath(__file__))
BINS = sorted(glob.glob(os.path.join(REPO, "logs", "xpoker_raw", "*wsarecv*.bin"))
              + glob.glob(os.path.join(REPO, "logs", "xpoker_raw", "diag_WSARecv_*.bin")))
HAVE_PB = os.path.isdir(X.PB_DIR) and any(f.endswith(".pb") for f in os.listdir(X.PB_DIR))
_POS = {"UTG", "UTG+1", "UTG+2", "LJ", "HJ", "CO", "BTN", "SB", "BB"}

VALID_LABELS = _POS


@unittest.skipUnless(HAVE_PB, "schemas .pb do X-Poker ausentes")
class CardEncodingReal(unittest.TestCase):
    def test_encoding_bytes_reais(self):
        # ints REAIS vistos no wire (SELF/board/showdown). suit=code>>8(1..4), rank=code&0xFF.
        self.assertEqual(decode_cards([770, 1037]), ["2h", "Ks"])        # SELF real
        self.assertEqual(decode_cards([772, 1030, 526]), ["4h", "6s", "Ac"])  # flop real
        self.assertEqual(decode_cards([1033]), ["9s"])                   # river real
        self.assertEqual(decode_cards([781, 782]), ["Kh", "Ah"])         # showdown real


@unittest.skipUnless(HAVE_PB, "schemas .pb ausentes")
class HeroSeatLearning(unittest.TestCase):
    """SINTETICO: mensagens montadas em codigo p/ testar a correlacao de showdown deterministicamente."""
    def test_aprende_assento_por_showdown(self):
        t = XS.XPokerTable()
        room = "999"
        gs = X.get_class("pk.TexasGameStartBRC")(dealer_seat_id=0, sb_seat_id=1, bb_seat_id=2,
                                                 seat_info=[{"seat_id": s, "chips": 100000} for s in (0, 1, 2)])
        t.feed("pk.TexasGameStartBRC", room, gs)
        t.feed("pk.TexasSelfHandBRC", room, X.get_class("pk.TexasSelfHandBRC")(hands=[770, 1037]))
        self.assertIsNone(t.room(room).hero_seat)
        show = X.get_class("pk.ShowHandCardBRC")(seat_hands=[
            {"seat_id": 0, "card1": 523, "card2": 780},
            {"seat_id": 2, "card1": 770, "card2": 1037}])   # assento 2 = cartas do SELF
        t.feed("pk.ShowHandCardBRC", room, show)
        self.assertEqual(t.room(room).hero_seat, 2)


@unittest.skipUnless(HAVE_PB and BINS, "sem dump real do X-Poker (captura viva)")
class RealHandToDecision(unittest.TestCase):
    """REAL: conduz um dump de BYTES REAIS pelo leitor ate o cerebro produzir uma decisao."""

    @classmethod
    def setUpClass(cls):
        # escolhe o 1o dump que contem UMA MAO COMPLETA (varios dumps = varios momentos da sessao)
        cls.path = None
        cls.frames = []
        for b in BINS:
            fr = XS.iter_frames_bin(b)
            if cls._first_complete(fr)[1] is not None:
                cls.path, cls.frames = b, fr
                break
        if cls.path is None and BINS:               # nenhum completo: usa o maior (so p/ o teste de decode)
            cls.path = max(BINS, key=lambda b: len(XS.iter_frames_bin(b)))
            cls.frames = XS.iter_frames_bin(cls.path)

    @staticmethod
    def _first_complete(frames):
        segs, cur = [], None
        for fr in frames:
            if fr[0] == "pk.TexasGameStartBRC":
                cur = [fr]; segs.append(cur)
            elif cur is not None:
                cur.append(fr)
        for seg in segs:
            pts = [p for p, _r, _m in seg]
            acts = [m for p, _r, m in seg if p == "pk.TexasGameActionBRC"]
            if ("pk.TexasSelfHandBRC" in pts and "pk.ActionInfoBroadcastBRC" in pts
                    and any(XS._action_name(m) == "TEXAS_ACTION_SB" for m in acts)
                    and any(XS._action_name(m) == "TEXAS_ACTION_BB" for m in acts)):
                return seg[0][1], seg
        return None, None

    def test_todos_os_frames_decodificam(self):
        self.assertGreater(len(self.frames), 10)
        types = {pt for pt, _r, _m in self.frames}
        self.assertIn("pk.TexasGameStartBRC", types)
        self.assertIn("pk.ActionInfoBroadcastBRC", types)

    def test_mao_real_reconstroi_e_cerebro_decide(self):
        room, seg = self._first_complete(self.frames)
        self.assertIsNotNone(seg, "nenhuma mao completa no dump real")
        # assento do heroi: INJETADO = 1o assento que recebe a vez (ActionInfoBroadcast) nesta mao.
        # (lacuna conhecida: o stream nao carrega o assento do heroi in-hand.)
        hero_seat = next(m.seat_id for p, _r, m in seg if p == "pk.ActionInfoBroadcastBRC")

        decisions = []
        t = XS.XPokerTable(advise=True, on_decision=lambda rid, dec, rec: decisions.append(rec))
        t.set_hero_seat(room, hero_seat)       # INJETADO (marcado)
        for pt, rid, msg in seg:
            t.feed(pt, rid, msg)

        self.assertGreaterEqual(len(decisions), 1, "o cerebro nao produziu decisao na vez do heroi")
        rec = decisions[0]
        # RECONSTRUCAO (tudo byte real exceto o assento injetado):
        self.assertEqual(len(rec["hero_cards"]), 2, "cartas do heroi (reais) devem reconstruir")
        self.assertIn(rec["position"], VALID_LABELS, "posicao reconstruida valida: %s" % rec["position"])
        self.assertIsNotNone(rec["to_call_bb"], "to_call em bb reconstruido (do requireCallAmount real)")
        self.assertIsInstance(rec["board"], list)
        # DECISAO do cerebro compartilhado:
        dec = rec["decision"]
        self.assertIsInstance(dec, dict)
        self.assertTrue(dec.get("action") or dec.get("status"), "decisao sem action/status: %s" % dec)
        print("\n[PROVA REAL] mesa=%s hero_seat(INJETADO)=%s cartas=%s pos=%s to_call=%sbb board=%s -> %s"
              % (room, hero_seat, rec["hero_cards"], rec["position"], rec["to_call_bb"], rec["board"],
                 dec.get("action") or dec.get("status")))


def _act_enum(name):
    f = X.get_class("pk.TexasGameActionBRC").DESCRIPTOR.fields_by_name["action"]
    return f.enum_type.values_by_name[name].number


@unittest.skipUnless(HAVE_PB, "schemas .pb ausentes")
class HeroSeatDeterministicoSintetico(unittest.TestCase):
    """SINTÉTICO (marcado): mensagens montadas em código p/ provar o caminho DETERMINÍSTICO do
    SelfDetailRSP. NÃO é byte real — a prova em byte real do SelfDetailRSP fica PENDENTE da próxima
    sessão viva do X-Poker (SelfDetailRSP só dispara em enter/reconnect/rebalance de mesa)."""

    def test_self_detail_fixa_assento_sem_showdown(self):
        t = XS.XPokerTable()
        room = "sd1"
        t.feed("pk.TexasSelfHandBRC", room, X.get_class("pk.TexasSelfHandBRC")(hands=[770, 1037]))
        self.assertIsNone(t.room(room).hero_seat)        # ainda não sabe
        sd = X.get_class("pk.SelfDetailRSP")()
        sd.seat_detail.seat_id = 4
        sd.seat_detail.hand_cards.extend([770, 1037])    # bate com o SelfHand
        sd.seat_detail.player_info.uid = 777
        sd.texas_player_detail.hand_cards.extend([770, 1037])
        t.feed("pk.SelfDetailRSP", room, sd)
        r = t.room(room)
        self.assertEqual(r.hero_seat, 4)
        self.assertEqual(r.hero_seat_src, "self_detail")
        self.assertEqual(r.hero_uid, 777)
        self.assertEqual(r.seat_uid.get(4), 777)

    def test_cross_check_cartas_divergentes_nao_fixa(self):
        t = XS.XPokerTable()
        room = "sd2"
        t.feed("pk.TexasSelfHandBRC", room, X.get_class("pk.TexasSelfHandBRC")(hands=[770, 1037]))
        sd = X.get_class("pk.SelfDetailRSP")()
        sd.seat_detail.seat_id = 5
        sd.seat_detail.hand_cards.extend([523, 780])     # DIVERGE do SelfHand -> não fixa
        sd.texas_player_detail.hand_cards.extend([523, 780])
        t.feed("pk.SelfDetailRSP", room, sd)
        self.assertIsNone(t.room(room).hero_seat)        # recusou (inconsistente) -> abstém

    def test_game_detail_mapa_seat_uid(self):
        t = XS.XPokerTable()
        room = "gd1"
        gd = X.get_class("pk.TexasGameDetail")()
        gd.button_seat_id, gd.sb_seat_id, gd.bb_seat_id = 0, 1, 3
        gd.sb, gd.bb = 80000, 160000
        for s, u in [(0, 100), (1, 101), (3, 103)]:
            sdt = gd.seat_detail.add()
            sdt.seat_id = s
            sdt.player_info.uid = u
        t.feed("pk.TexasGameDetail", room, gd)
        r = t.room(room)
        self.assertEqual(r.seat_uid, {0: 100, 1: 101, 3: 103})
        self.assertEqual((r.dealer, r.sb_seat, r.bb_seat), (0, 1, 3))
        self.assertEqual((r.sb_chips, r.bb_chips), (80000, 160000))
        self.assertIsNone(r.hero_seat)                   # GameDetail NÃO marca o herói

    def test_mao_sintetica_decide_desde_a_mao_1(self):
        """Mão SINTÉTICA montada em código: com SelfDetailRSP, o cérebro decide SEM esperar showdown."""
        decs = []
        t = XS.XPokerTable(advise=True, on_decision=lambda rid, d, rec: decs.append(rec))
        room = "hand1"
        gs = X.get_class("pk.TexasGameStartBRC")(dealer_seat_id=0, sb_seat_id=1, bb_seat_id=3,
            seat_info=[{"seat_id": s, "chips": 5000000} for s in (0, 1, 3, 4, 5)])
        t.feed("pk.TexasGameStartBRC", room, gs)
        A = X.get_class("pk.TexasGameActionBRC")
        t.feed("pk.TexasGameActionBRC", room, A(seat_id=1, action=_act_enum("TEXAS_ACTION_SB"),
                                                action_chips=80000, remaining_chips=4920000))
        t.feed("pk.TexasGameActionBRC", room, A(seat_id=3, action=_act_enum("TEXAS_ACTION_BB"),
                                                action_chips=160000, remaining_chips=4840000))
        t.feed("pk.TexasSelfHandBRC", room, X.get_class("pk.TexasSelfHandBRC")(hands=[770, 1037]))
        sd = X.get_class("pk.SelfDetailRSP")()
        sd.seat_detail.seat_id = 4
        sd.seat_detail.hand_cards.extend([770, 1037])
        sd.seat_detail.player_info.uid = 777
        t.feed("pk.SelfDetailRSP", room, sd)
        t.feed("pk.TexasRoundBeginBRC", room, X.get_class("pk.TexasRoundBeginBRC")(board_cards=[]))
        aib = X.get_class("pk.ActionInfoBroadcastBRC")(seat_id=4, require_call_amount=160000,
                                                       minimum_raise_amount=320000, maximum_raise_amount=4840000)
        t.feed("pk.ActionInfoBroadcastBRC", room, aib)
        self.assertEqual(t.room(room).hero_seat_src, "self_detail")   # determinístico, sem showdown
        self.assertGreaterEqual(len(decs), 1)
        rec = decs[0]
        self.assertEqual(rec["hero_cards"], ["2h", "Ks"])
        self.assertEqual(rec["position"], "HJ")
        self.assertEqual(rec["to_call_bb"], 1.0)
        self.assertIsInstance(rec["decision"], dict)
        self.assertTrue(rec["decision"].get("action") or rec["decision"].get("status"))


@unittest.skipUnless(HAVE_PB and BINS, "sem dump real")
class SelfDetailEmByteReal(unittest.TestCase):
    """Marca EXPLÍCITA do que falta: varre os dumps reais por SelfDetailRSP/TexasGameDetail. Hoje (04/12)
    os dumps foram capturados com o cliente JÁ dentro da mesa (anexo no meio) -> essas mensagens de
    HANDSHAKE não aparecem. A prova do caminho determinístico EM BYTE REAL fica PENDENTE de uma sessão
    viva com enter/reconnect/rebalance de mesa. Este teste documenta a ausência (não falha)."""

    def test_self_detail_rsp_pendente_em_byte_real(self):
        self_detail = embedded_gd = False
        for b in BINS:
            for pt, _r, m in XS.iter_frames_bin(b):
                if pt == "pk.SelfDetailRSP":
                    self_detail = True
                if pt == "pk.TexasGameDetail" or (pt == "pk.SwitchTableRSP" and m.HasField("game_detail")):
                    embedded_gd = True
        # TexasGameDetail JÁ validado em byte real (embutido num SwitchTableRSP real) -> ver GameDetailEmByteReal.
        self.assertTrue(embedded_gd, "esperava um TexasGameDetail real (via SwitchTableRSP) nos dumps")
        # SelfDetailRSP (a ÚNICA fonte self-scoped do ASSENTO do herói) ainda NÃO em byte real:
        if self_detail:
            print("\n[BYTE REAL] SelfDetailRSP capturado -> validar hero_seat determinístico em byte real")
        else:
            print("\n[PENDENTE AO VIVO] SelfDetailRSP (fonte self-scoped do assento do herói) NÃO está nos "
                  "dumps atuais (anexamos no meio da mesa; o SwitchTableRSP capturado traz game_detail/mapa "
                  "seat<->uid mas NÃO o seat_id do herói). Caminho determinístico validado SINTETICAMENTE; "
                  "a prova EM BYTE REAL fica PENDENTE de enter/reconnect na próxima sessão viva do X-Poker.")
        self.assertFalse(self_detail, "(hoje) SelfDetailRSP ausente — se passar a existir, trocar p/ prova real")


@unittest.skipUnless(HAVE_PB and BINS, "sem dump real")
class GameDetailEmByteReal(unittest.TestCase):
    """REAL: valida o ingest de TexasGameDetail (mapa seat<->uid + button/sb/bb + blinds) contra
    BYTES REAIS. O game_detail chegou embutido num SwitchTableRSP real (troca de mesa de MTT)."""

    def _find_game_detail(self):
        for b in BINS:
            for pt, rid, m in XS.iter_frames_bin(b):
                if pt == "pk.SwitchTableRSP" and m.HasField("game_detail"):
                    return rid, m.game_detail
                if pt == "pk.TexasGameDetail":
                    return rid, m
        return None, None

    def test_game_detail_real_popula_mapa_e_blinds(self):
        rid, gd = self._find_game_detail()
        if gd is None:
            self.skipTest("nenhum TexasGameDetail/SwitchTableRSP nos dumps atuais")
        t = XS.XPokerTable()
        r = t.room(rid)
        t._ingest_game_detail(r, gd)
        self.assertGreaterEqual(len(r.seat_uid), 2, "mapa seat<->uid de byte real")
        self.assertTrue(r.sb_chips and r.bb_chips, "blinds de byte real")
        self.assertIsNotNone(r.dealer)
        self.assertIsNone(r.hero_seat, "GameDetail NAO marca o heroi (so SelfDetailRSP)")
        print("\n[BYTE REAL] TexasGameDetail: seats=%s blinds sb/bb=%s/%s button=%s"
              % (sorted(r.seat_uid), r.sb_chips, r.bb_chips, r.dealer))


if __name__ == "__main__":
    unittest.main(verbosity=2)
