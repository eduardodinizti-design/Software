"""TRAVA do Passo 2 do cockpit (F2 Tracker/HUD): leitores READ-ONLY + marcação LOCAL + endpoints.

Cobre, com fixtures em tmp (nada toca o disco real nem a base do agente):
  - MÃOS com ROTAS: agrupamento do decisoes.jsonl por mesa/cartas/gap; rota por rua; size_bb/pf;
    favorito do cockpit anexado; tolerância a arquivo ausente/linha-lixo.
  - JOGADORES: exploit_db lido SOMENTE p/ exibir; lei das cores; low_sample; marca do cockpit.
  - TORNEIOS: fase/queda a partir de rank/field/itm; flag PKO.
  - MARCAÇÃO: grava SÓ em cockpit_marks.json — PORTÃO: nunca escreve em exploit_db.json nem
    player_tags.json (asserção explícita de que esses arquivos não são criados/alterados).
  - ENDPOINTS: GET /api/{hands,players,hud,tournaments,marks}; POST/DELETE /api/marks/*.
"""
import http.client
import json
import os
import tempfile
import threading
import unittest

import cockpit_panels as cp
import painel_cockpit as pc


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


class MarksStoreCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.marks = os.path.join(self.tmp, "cockpit_marks.json")
        # arquivos que NUNCA podem ser tocados pela marcação do cockpit (base do agente)
        self.exploit = os.path.join(self.tmp, "exploit_db.json")
        self.ptags = os.path.join(self.tmp, "player_tags.json")

    def test_hand_mark_roundtrip(self):
        cp.set_hand_mark("abc123", fav=True, note="bluff bom", path=self.marks)
        d = cp.load_marks(self.marks)
        self.assertTrue(d["hands"]["abc123"]["fav"])
        self.assertEqual(d["hands"]["abc123"]["note"], "bluff bom")

    def test_player_mark_is_display_only_and_local(self):
        cp.set_player_mark("11592929", mark="bote", note="limp-reraise", path=self.marks)
        d = cp.load_marks(self.marks)
        self.assertEqual(d["players"]["11592929"]["mark"], "bote")
        self.assertTrue(d["players"]["11592929"]["_display_only"])
        # PORTÃO: a marcação NÃO cria/escreve na base do agente
        self.assertFalse(os.path.exists(self.exploit))
        self.assertFalse(os.path.exists(self.ptags))

    def test_remove_mark(self):
        cp.set_hand_mark("h1", fav=True, path=self.marks)
        out = cp.remove_mark("hand", "h1", path=self.marks)
        self.assertTrue(out["removed"])
        self.assertEqual(cp.load_marks(self.marks)["hands"], {})

    def test_missing_file_is_empty(self):
        self.assertEqual(cp.load_marks(os.path.join(self.tmp, "nope.json")),
                         {"hands": {}, "players": {}})

    def test_bad_ident_raises(self):
        with self.assertRaises(ValueError):
            cp.set_hand_mark("", path=self.marks)
        with self.assertRaises(ValueError):
            cp.set_player_mark("", path=self.marks)


class HandsRouteCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dec = os.path.join(self.tmp, "decisoes.jsonl")

    def test_absent_file_empty(self):
        out = cp.build_hands(decisoes_path=os.path.join(self.tmp, "x.jsonl"), marks={})
        self.assertEqual(out["n"], 0)
        self.assertEqual(out["hands"], [])

    def test_group_by_table_and_route_by_street(self):
        lines = [
            # mão 1 (mesa A): preflop raise -> flop bet executado
            {"ts": "2026-12-16T16:00:00", "table": "A", "hero_cards": "AsAd",
             "spot": "preflop_open", "node_id": "RFI_CO", "gto_recommended": "raise",
             "bot_action": "raise", "authority": "VALIDATED", "result_state": "EXECUTED",
             "verdict": "segue_gto", "stack_bb": 40},
            {"ts": "2026-12-16T16:00:20", "table": "A", "hero_cards": "AsAd",
             "spot": "flop_cbet", "node_id": "FLOP_cbet", "authority": "POSTFLOP_FRACTION",
             "bot_action": "bet", "result_state": "EXECUTED",
             "click_result": {"size_bb": 6.5, "postflop_fraction": 0.5}},
            # mão 2 (mesa A, cartas diferentes): nova mão
            {"ts": "2026-12-16T16:05:00", "table": "A", "hero_cards": "KhKs",
             "spot": "preflop_3bet", "bot_action": "raise", "result_state": "PLAN"},
        ]
        _write(self.dec, "\n".join(json.dumps(x) for x in lines) + "\n")
        out = cp.build_hands(decisoes_path=self.dec, marks={})
        self.assertEqual(out["n"], 2)
        # mais recente primeiro -> KhKs
        self.assertEqual(out["hands"][0]["hero_cards"], "KhKs")
        h1 = out["hands"][1]
        self.assertEqual(h1["hero_cards"], "AsAd")
        self.assertEqual([r["street"] for r in h1["route"]], ["preflop", "flop"])
        self.assertTrue(h1["executed"])
        # size_bb e postflop_fraction extraídos do click_result
        flop = h1["route"][1]
        self.assertEqual(flop["size_bb"], 6.5)
        self.assertEqual(flop["postflop_fraction"], 0.5)

    def test_time_gap_splits_hands(self):
        lines = [
            {"ts": "2026-12-16T16:00:00", "table": "B", "hero_cards": "7h7d",
             "spot": "preflop", "bot_action": "call"},
            {"ts": "2026-12-16T16:30:00", "table": "B", "hero_cards": "7h7d",
             "spot": "preflop", "bot_action": "fold"},
        ]
        _write(self.dec, "\n".join(json.dumps(x) for x in lines) + "\n")
        out = cp.build_hands(decisoes_path=self.dec, marks={}, limit=100)
        self.assertEqual(out["n"], 2)   # 30min > gap_s default (600)

    def test_bad_lines_skipped(self):
        _write(self.dec, '{"ts":"2026-12-16T16:00:00","table":"C","hero_cards":"QdQc"}\nLIXO\n\n')
        out = cp.build_hands(decisoes_path=self.dec, marks={})
        self.assertEqual(out["n"], 1)

    def test_fav_attached_from_marks(self):
        rec = {"ts": "2026-12-16T16:00:00", "table": "D", "hero_cards": "JsJd", "spot": "preflop"}
        _write(self.dec, json.dumps(rec) + "\n")
        hands = cp.group_hands(cp.read_decisoes(self.dec))
        hid = hands[0]["hand_id"]
        marks = {"hands": {hid: {"fav": True, "note": "n"}}, "players": {}}
        out = cp.build_hands(decisoes_path=self.dec, marks=marks)
        self.assertTrue(out["hands"][0]["fav"])
        self.assertEqual(out["hands"][0]["note"], "n")

    def test_hand_id_deterministic(self):
        rec = {"ts": "2026-12-16T16:00:00", "table": "E", "hero_cards": "5c5d", "spot": "preflop"}
        _write(self.dec, json.dumps(rec) + "\n")
        a = cp.group_hands(cp.read_decisoes(self.dec))[0]["hand_id"]
        b = cp.group_hands(cp.read_decisoes(self.dec))[0]["hand_id"]
        self.assertEqual(a, b)


class PlayersCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = os.path.join(self.tmp, "exploit_db.json")
        self.ptags = os.path.join(self.tmp, "player_tags.json")

    def test_absent_db_empty(self):
        out = cp.build_players(db_path=os.path.join(self.tmp, "no.json"),
                               tags_path=os.path.join(self.tmp, "no_tags.json"), marks={})
        self.assertEqual(out["n"], 0)
        self.assertFalse(out["db_available"])

    def test_color_law_and_low_sample(self):
        _write(self.db, json.dumps({
            "111": {"hands": 500, "stats": {"vpip": 55, "pfr": 5}, "category": "fish"},
            "222": {"hands": 3, "stats": {"vpip": 20, "pfr": 18}},
        }))
        _write(self.ptags, json.dumps({
            "111": {"tag": "bot", "source": "manual"},   # alias -> canônico 'bote' -> 🟡 amarelo
        }))
        out = cp.build_players(db_path=self.db, tags_path=self.ptags, marks={}, min_hands=30)
        self.assertEqual(out["n"], 2)
        by_pid = {p["pid"]: p for p in out["players"]}
        self.assertEqual(by_pid["111"]["manual_tag"], "bote")
        self.assertEqual(by_pid["111"]["color"], "yellow")
        self.assertFalse(by_pid["111"]["low_sample"])
        self.assertTrue(by_pid["222"]["low_sample"])
        self.assertIsNone(by_pid["222"]["color"])   # sem tag -> SEM COR (None)

    def test_cockpit_mark_is_shown_not_written_to_db(self):
        _write(self.db, json.dumps({"999": {"hands": 100, "stats": {"vpip": 30}}}))
        marks = {"players": {"999": {"mark": "bote"}}, "hands": {}}
        out = cp.build_players(db_path=self.db, tags_path=self.ptags, marks=marks)
        p = out["players"][0]
        self.assertEqual(p["cockpit_mark"], "bote")
        self.assertEqual(p["cockpit_mark_color"], "yellow")   # 🟡 bot
        # a base do agente permanece intacta (só a leitura)
        with open(self.db, encoding="utf-8") as fh:
            raw = json.load(fh)
        self.assertNotIn("mark", raw["999"])
        self.assertNotIn("tag", raw["999"])


class TournamentsCase(unittest.TestCase):
    def test_phase_outcome_and_pko(self):
        rows = [
            {"ts": "2026-12-16T10:00:00", "event": "WIN", "buyin": 100, "invested": 100,
             "prize": 1000, "profit": 900, "rank": 1, "field": 200, "itm": True},
            {"ts": "2026-12-16T11:00:00", "event": "FT", "buyin": 50, "invested": 50,
             "prize": 200, "profit": 150, "rank": 6, "field": 100, "itm": True},
            {"ts": "2026-12-16T12:00:00", "event": "BUST", "buyin": 75, "invested": 75,
             "prize": 0, "profit": -75, "rank": 80, "field": 120, "itm": False},
            {"ts": "2026-12-16T13:00:00", "event": "KO", "buyin": 150, "invested": 150,
             "rank": 40, "field": 116, "mode": "pko", "bounty": 25, "profit": -125, "itm": False},
        ]
        out = cp.build_tournaments(rows=rows)
        self.assertEqual(out["n"], 4)
        by_name = {t["name"]: t for t in out["tournaments"]}
        self.assertEqual(by_name["WIN"]["phase"], "winner")
        self.assertEqual(by_name["FT"]["phase"], "final_table")
        self.assertEqual(by_name["BUST"]["phase"], "busted")
        self.assertTrue(by_name["KO"]["is_pko"])
        self.assertEqual(by_name["WIN"]["roi"], 900.0)

    def test_empty_rows(self):
        out = cp.build_tournaments(rows=[])
        self.assertEqual(out["n"], 0)


class LeiDasCoresCase(unittest.TestCase):
    """TRAVA da paleta via o cockpit (que CONSOME a fonte canônica única `tag_colors`).
    🟡 bote(bot) · 🔵 bom(reg) · 🔴 amigo(nvt) · 🟣 fish(station) · 🟠 maníaco · ⬜ nit(durinho)
    · 🟢 verde RESERVADO · sem tag/desconhecido = SEM COR (None, != nit)."""

    def test_cockpit_consumes_single_source(self):
        import tag_colors
        self.assertIs(cp.LEI_DAS_CORES, tag_colors.LEI_DAS_CORES)       # mesma referência: sem cópia
        self.assertIs(cp.color_for_tag, tag_colors.color_for_tag)

    def test_palette_exact_map(self):
        self.assertEqual(cp.LEI_DAS_CORES, {
            "bote": "yellow",
            "bom": "blue",
            "amigo": "red",
            "fish": "purple",
            "maníaco": "orange",
            "nit": "white",
        })

    def test_each_canonical_lei_color(self):
        self.assertEqual(cp.color_for_tag("bote"), "yellow")
        self.assertEqual(cp.color_for_tag("bom"), "blue")
        self.assertEqual(cp.color_for_tag("amigo"), "red")
        self.assertEqual(cp.color_for_tag("fish"), "purple")
        self.assertEqual(cp.color_for_tag("maníaco"), "orange")
        self.assertEqual(cp.color_for_tag("nit"), "white")

    def test_aliases(self):
        self.assertEqual(cp.color_for_tag("bot"), "yellow")    # bot -> bote
        self.assertEqual(cp.color_for_tag("reg"), "blue")      # reg -> bom
        self.assertEqual(cp.color_for_tag("nvt"), "red")       # nvt -> amigo
        self.assertEqual(cp.color_for_tag("station"), "purple")  # station -> fish
        self.assertEqual(cp.color_for_tag("durinho"), "white")  # durinho -> nit

    def test_normalizacao_acento_e_caixa(self):
        self.assertEqual(cp.color_for_tag("maniaco"), "orange")   # sem acento
        self.assertEqual(cp.color_for_tag("MANÍACO"), "orange")   # caixa alta + acento
        self.assertEqual(cp.color_for_tag("Maniaco"), "orange")

    def test_green_is_reserved(self):
        self.assertNotIn("green", cp.LEI_DAS_CORES.values())

    def test_sem_cor_nao_e_cinza_nem_nit(self):
        # sem tag / desconhecido -> SEM COR (None), explicitamente != 'white' (nit) e != 'gray'
        for v in (None, "", "qualquer_coisa", "xyz"):
            self.assertIsNone(cp.color_for_tag(v))


class EndpointsCase(unittest.TestCase):
    """Endpoints do Passo 2 no servidor real (porta efêmera). Marcação redirecionada p/ tmp."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._orig_marks = cp._MARKS
        cp._MARKS = os.path.join(self.tmp, "cockpit_marks.json")
        self.httpd = pc.make_server(0)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        cp._MARKS = self._orig_marks
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _req(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        data, headers = None, {}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        conn.request(method, path, body=data, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        status, ctype = resp.status, resp.getheader("Content-Type", "")
        conn.close()
        payload = json.loads(raw.decode("utf-8")) if ctype.startswith("application/json") else raw
        return status, payload

    def test_get_panels_ok(self):
        for path, key in (("/api/hands", "hands"), ("/api/players", "players"),
                          ("/api/hud", "tables"), ("/api/tournaments", "tournaments"),
                          ("/api/marks", "hands")):
            status, payload = self._req("GET", path)
            self.assertEqual(status, 200, path)
            self.assertIn(key, payload, path)

    def test_post_and_delete_hand_mark(self):
        status, payload = self._req("POST", "/api/marks/hand",
                                    {"hand_id": "zzz", "fav": True, "note": "boa"})
        self.assertEqual(status, 200)
        self.assertTrue(payload["mark"]["fav"])
        status, marks = self._req("GET", "/api/marks")
        self.assertTrue(marks["hands"]["zzz"]["fav"])
        status, _ = self._req("DELETE", "/api/marks/hand?id=zzz")
        self.assertEqual(status, 200)
        status, marks = self._req("GET", "/api/marks")
        self.assertNotIn("zzz", marks["hands"])

    def test_post_player_mark_display_only(self):
        status, payload = self._req("POST", "/api/marks/player",
                                    {"pid": "42", "mark": "station"})
        self.assertEqual(status, 200)
        self.assertEqual(payload["mark"]["mark"], "station")
        self.assertTrue(payload["mark"]["_display_only"])


if __name__ == "__main__":
    unittest.main()
