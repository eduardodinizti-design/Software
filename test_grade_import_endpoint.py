"""TRAVA e2e do endpoint POST /api/grade/import — sobe o cockpit em porta efêmera e importa a
grade do dia da Suprema OFFLINE (opener injetado serve o fixture real). Prova a fiação completa:
servidor -> _grade_import -> suprema_grade_online -> GradeStore.import_day -> persistência."""
import http.client
import json
import os
import tempfile
import threading
import unittest

import painel_cockpit as pc
import grade_store as gs
import suprema_grade_online as sg

_FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "fixtures", "suprema_mtt", "mtt_2026-12-15.json")
DATE = "2026-12-15"


class ImportEndpointCase(unittest.TestCase):
    def setUp(self):
        self._orig_store = pc._grade_store
        self._orig_opener = sg._default_opener
        self._tmp = tempfile.mkdtemp()
        self._store = gs.GradeStore(path=os.path.join(self._tmp, "grade.json"))
        pc._grade_store = lambda: self._store
        with open(_FIX, encoding="utf-8") as f:
            self._payload = f.read()
        self.httpd = pc.make_server(0)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        pc._grade_store = self._orig_store
        sg._default_opener = self._orig_opener
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _post(self, path, body):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        data = json.dumps(body).encode("utf-8")
        conn.request("POST", path, body=data, headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        payload = json.loads(resp.read().decode("utf-8"))
        conn.close()
        return resp.status, payload

    def test_import_ok_popula_grade(self):
        sg._default_opener = lambda url, timeout=12: self._payload
        status, p = self._post("/api/grade/import", {"date": DATE})
        self.assertEqual(status, 200)
        self.assertTrue(p["ok"])
        self.assertEqual(p["counts"]["total"], 83)
        self.assertEqual(p["added"], 83)
        self.assertEqual(len(self._store.list(DATE)), 83)
        # reimport: nada duplica
        _, p2 = self._post("/api/grade/import", {"date": DATE})
        self.assertEqual(p2["added"], 0)
        self.assertEqual(p2["kept"], 83)
        self.assertEqual(len(self._store.list(DATE)), 83)

    def test_import_erro_rede_nao_quebra(self):
        def boom(url, timeout=12):
            raise OSError("sem rede")
        sg._default_opener = boom
        status, p = self._post("/api/grade/import", {"date": DATE})
        self.assertEqual(status, 200)          # 200 com ok:false (não 500) — cockpit segue de pé
        self.assertFalse(p["ok"])
        self.assertTrue(p["error"])
        self.assertEqual(len(self._store.list(DATE)), 0)


if __name__ == "__main__":
    unittest.main()
