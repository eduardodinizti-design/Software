"""TRAVA do modo SERVIDOR do cockpit (painel_cockpit.serve / _CockpitHandler).

OFFLINE: sobe um ThreadingHTTPServer em porta efêmera (0) numa thread e bate nas rotas via
http.client. Cobre: GET / (HTML do template), GET /api/data e /api/agent (JSON do dado real),
GET /api/grade tolerante (grade_store ausente -> forma vazia; presente -> compute_states),
escrita (POST/PUT/DELETE + /window) chamando um GradeStore MOCK, 404 fora das rotas e 500 quando
o grade_store está indisponível. Não depende do grade_store real (import tolerante).
"""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest

import painel_cockpit as pc


class FakeStore:
    """GradeStore MOCK: registra as chamadas p/ a asserção; compute_states devolve um payload pronto."""

    def __init__(self):
        self.calls = []

    def compute_states(self, date, now):
        self.calls.append(("compute_states", date))
        return {"window": {"date": date, "start": "13:00", "end": "23:00"},
                "tournaments": [{"id": "t1", "name": "BOXING KO", "state": "scheduled"}],
                "summary": {"total": 1}}

    def add(self, t):
        self.calls.append(("add", t))
        return "newid"

    def update(self, tid, t):
        self.calls.append(("update", tid, t))
        return tid

    def remove(self, tid):
        self.calls.append(("remove", tid))
        return tid

    def set_window(self, date, start, end):
        self.calls.append(("set_window", date, start, end))

    def save(self):
        self.calls.append(("save",))


class ServerCase(unittest.TestCase):

    def setUp(self):
        self._orig_store = pc._grade_store
        self.httpd = pc.make_server(0)                       # porta efêmera
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        pc._grade_store = self._orig_store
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
        cache = resp.getheader("Cache-Control", "")
        conn.close()
        payload = json.loads(raw.decode("utf-8")) if ctype.startswith("application/json") else raw.decode("utf-8")
        return status, payload, ctype, cache

    # ---- SPA + dado real ----
    def test_root_serves_template_html(self):
        status, payload, ctype, _ = self._req("GET", "/")
        self.assertEqual(status, 200)
        self.assertTrue(ctype.startswith("text/html"))
        self.assertEqual(payload, pc._read_template())     # servido cru, SEM injetar dados

    def test_api_data_json(self):
        status, payload, ctype, cache = self._req("GET", "/api/data")
        self.assertEqual(status, 200)
        self.assertTrue(ctype.startswith("application/json"))
        self.assertIn("no-store", cache)
        self.assertIn("periods", payload)
        self.assertIn("agent", payload)
        for k in ("hoje", "7d", "30d"):
            self.assertIn(k, payload["periods"])

    def test_api_data_ignores_period_param(self):
        status, payload, _, _ = self._req("GET", "/api/data?period=hoje")
        self.assertEqual(status, 200)
        self.assertIn("periods", payload)                  # bundle inteiro; o front filtra

    def test_api_agent_json(self):
        status, payload, ctype, _ = self._req("GET", "/api/agent")
        self.assertEqual(status, 200)
        self.assertTrue(ctype.startswith("application/json"))
        self.assertIn("status", payload)

    # ---- grade: tolerante quando o módulo está ausente ----
    def test_api_grade_without_store_is_empty(self):
        pc._grade_store = lambda: None
        status, payload, ctype, _ = self._req("GET", "/api/grade?date=2026-11-26")
        self.assertEqual(status, 200)
        self.assertTrue(ctype.startswith("application/json"))
        self.assertEqual(payload, {"window": {}, "tournaments": [], "summary": {}})

    # ---- grade: leitura via compute_states do store ----
    def test_api_grade_reads_via_compute_states(self):
        store = FakeStore()
        pc._grade_store = lambda: store
        status, payload, _, _ = self._req("GET", "/api/grade?date=2026-11-26")
        self.assertEqual(status, 200)
        self.assertEqual(payload["window"]["date"], "2026-11-26")
        self.assertEqual(payload["tournaments"][0]["id"], "t1")
        self.assertEqual(payload["summary"]["total"], 1)
        self.assertIn(("compute_states", "2026-11-26"), store.calls)

    def test_api_grade_default_date_when_omitted(self):
        store = FakeStore()
        pc._grade_store = lambda: store
        status, _, _, _ = self._req("GET", "/api/grade")
        self.assertEqual(status, 200)
        self.assertTrue(any(c[0] == "compute_states" for c in store.calls))

    # ---- grade: escrita chama o store e salva ----
    def test_post_grade_adds_and_saves(self):
        store = FakeStore()
        pc._grade_store = lambda: store
        status, payload, _, _ = self._req("POST", "/api/grade", {"name": "MINI", "start": "14:00"})
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"id": "newid"})
        self.assertEqual(store.calls[0], ("add", {"name": "MINI", "start": "14:00"}))
        self.assertIn(("save",), store.calls)

    def test_put_grade_updates(self):
        store = FakeStore()
        pc._grade_store = lambda: store
        status, payload, _, _ = self._req("PUT", "/api/grade/t1", {"start": "15:00"})
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"id": "t1"})
        self.assertEqual(store.calls[0], ("update", "t1", {"start": "15:00"}))
        self.assertIn(("save",), store.calls)

    def test_delete_grade_removes(self):
        store = FakeStore()
        pc._grade_store = lambda: store
        status, payload, _, _ = self._req("DELETE", "/api/grade/t1")
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"id": "t1"})
        self.assertEqual(store.calls[0], ("remove", "t1"))
        self.assertIn(("save",), store.calls)

    def test_post_grade_window_sets_window(self):
        store = FakeStore()
        pc._grade_store = lambda: store
        body = {"date": "2026-11-26", "start": "13:00", "end": "23:00"}
        status, payload, _, _ = self._req("POST", "/api/grade/window", body)
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"ok": True})
        self.assertEqual(store.calls[0], ("set_window", "2026-11-26", "13:00", "23:00"))
        self.assertIn(("save",), store.calls)

    # ---- erros ----
    def test_unknown_path_404(self):
        status, payload, ctype, _ = self._req("GET", "/nope")
        self.assertEqual(status, 404)
        self.assertTrue(ctype.startswith("application/json"))
        self.assertIn("error", payload)

    def test_write_without_store_500(self):
        pc._grade_store = lambda: None
        status, payload, ctype, _ = self._req("POST", "/api/grade", {"name": "X"})
        self.assertEqual(status, 500)
        self.assertTrue(ctype.startswith("application/json"))
        self.assertIn("error", payload)


class PortParsingCase(unittest.TestCase):

    def test_arg_port_space(self):
        self.assertEqual(pc._arg_port(["--serve", "--port", "9001"]), 9001)

    def test_arg_port_equals(self):
        self.assertEqual(pc._arg_port(["--port=9002"]), 9002)

    def test_arg_port_default(self):
        self.assertEqual(pc._arg_port(["--serve"]), 8777)

    def test_arg_port_invalid_falls_back(self):
        self.assertEqual(pc._arg_port(["--port", "abc"]), 8777)


class GradePayloadFallbackCase(unittest.TestCase):
    """Leitura por métodos alternativos quando compute_states não devolve o payload pronto."""

    def setUp(self):
        self._orig = pc._grade_store

    def tearDown(self):
        pc._grade_store = self._orig

    def test_methods_fallback(self):
        class S:
            def compute_states(self, date, now):
                return None
            def window(self, date):
                return {"date": date}
            def tournaments(self, date):
                return [{"id": "a"}]
            def summary(self, date):
                return {"n": 1}
        pc._grade_store = lambda: S()
        out = pc._grade_payload("2026-11-26")
        self.assertEqual(out["window"], {"date": "2026-11-26"})
        self.assertEqual(out["tournaments"], [{"id": "a"}])
        self.assertEqual(out["summary"], {"n": 1})

    def test_exception_in_store_is_empty(self):
        class Boom:
            def compute_states(self, date, now):
                raise ValueError("boom")
        pc._grade_store = lambda: Boom()
        self.assertEqual(pc._grade_payload("2026-11-26"),
                         {"window": {}, "tournaments": [], "summary": {}})


class AgentControlCase(unittest.TestCase):
    """CONTROLE AO VIVO (item 3): os endpoints POST /api/agent/{start|pause|resume|stop} só ENFILEIRAM
    o comando em agent_cmd.json (seq++), e _agent() expõe paused/health/conexao/ultima_captura. O cockpit
    NÃO controla processo direto."""

    def setUp(self):
        self._tmp = tempfile.mkdtemp()
        self._orig_cmd = pc._CMD
        self._orig_pause = pc._PAUSE_FLAG
        pc._CMD = os.path.join(self._tmp, "agent_cmd.json")
        pc._PAUSE_FLAG = os.path.join(self._tmp, "agent_pause.flag")
        self.httpd = pc.make_server(0)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        pc._CMD = self._orig_cmd
        pc._PAUSE_FLAG = self._orig_pause
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _post(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", path)
        resp = conn.getresponse()
        payload = json.loads(resp.read().decode("utf-8"))
        status = resp.status
        conn.close()
        return status, payload

    def _cmd_file(self):
        with open(pc._CMD, encoding="utf-8") as fh:
            return json.load(fh)

    def test_start_enqueues_command(self):
        status, payload = self._post("/api/agent/start")
        self.assertEqual(status, 200)
        self.assertEqual(payload, {"ok": True})
        cmd = self._cmd_file()
        self.assertEqual(cmd["action"], "start")
        self.assertEqual(cmd["seq"], 1)
        self.assertIn("ts", cmd)

    def test_seq_increments_across_actions(self):
        seqs = []
        for action in ("start", "pause", "resume", "stop"):
            status, _ = self._post("/api/agent/%s" % action)
            self.assertEqual(status, 200)
            cmd = self._cmd_file()
            self.assertEqual(cmd["action"], action)
            seqs.append(cmd["seq"])
        self.assertEqual(seqs, [1, 2, 3, 4])            # monotônico, 1 por clique

    def test_unknown_agent_action_404(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/api/agent/launch")       # fora do conjunto -> não casa a rota
        resp = conn.getresponse()
        self.assertEqual(resp.status, 404)
        conn.close()

    def test_write_cmd_atomic_overwrites(self):
        pc._write_cmd("start")
        pc._write_cmd("stop")
        self.assertFalse(os.path.exists(pc._CMD + ".tmp"))   # sem lixo do tmp
        self.assertEqual(self._cmd_file()["seq"], 2)

    def test_agent_paused_reflects_flag(self):
        ag = pc._agent()
        self.assertFalse(ag["paused"])
        open(pc._PAUSE_FLAG, "w").close()
        self.assertTrue(pc._agent()["paused"])

    def test_agent_health_shape(self):
        ag = pc._agent()
        self.assertIn("health", ag)
        labels = [h["label"] for h in ag["health"]]
        self.assertEqual(labels, ["Captura de mesa", "Leitura de cartas",
                                  "Execução de ações", "Conexão"])
        for h in ag["health"]:
            self.assertIn(h["ok"], (True, False, None))   # bool best-effort ou None (sem base)
        self.assertIn("conexao", ag)
        self.assertIn("ultima_captura", ag)


class LauncherGuiFrozenSpawn(unittest.TestCase):
    """REGRESSÃO (bug 11/12): '/api/launcher/gui' (botão 'launcher técnico') spawnava
    [Henrique.exe, ...iniciar_henrique.py, --gui] no .exe; o despachante não entende caminho .py -> caía no
    else e abria OUTRO COCKPIT (dashboard duplicado), nunca o Tkinter. Frozen DEVE emitir SUBCOMANDO."""

    def setUp(self):
        self._had = hasattr(sys, "frozen")
        self._orig = getattr(sys, "frozen", None)

    def tearDown(self):
        if self._had:
            sys.frozen = self._orig
        elif hasattr(sys, "frozen"):
            del sys.frozen

    def test_frozen_usa_subcomando_nunca_py(self):
        sys.frozen = True
        cmd = pc._launcher_gui_cmd()
        self.assertEqual(cmd, [sys.executable, "launcher-gui"])
        self.assertFalse(any(str(c).endswith(".py") for c in cmd), cmd)

    def test_source_usa_py_gui(self):
        if hasattr(sys, "frozen"):
            del sys.frozen
        cmd = pc._launcher_gui_cmd()
        self.assertTrue(cmd[1].endswith("iniciar_henrique.py"))
        self.assertIn("--gui", cmd)


if __name__ == "__main__":
    unittest.main()
