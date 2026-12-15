"""Testes do importador da grade online da Suprema (suprema_grade_online) — offline,
sobre o FIXTURE real da API pokerbyte (fixtures/suprema_mtt/mtt_2026-12-15.json)."""
import json
import os
import unittest

import suprema_grade_online as sg

_FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "fixtures", "suprema_mtt", "mtt_2026-12-15.json")


def _rows():
    with open(_FIX, encoding="utf-8") as f:
        return json.load(f)["data"]


class TestBand(unittest.TestCase):
    def test_limiares(self):
        self.assertEqual(sg.band_for(40), "MICRO")
        self.assertEqual(sg.band_for(40.0), "MICRO")
        self.assertEqual(sg.band_for(41), "LOW")
        self.assertEqual(sg.band_for(80), "LOW")
        self.assertEqual(sg.band_for(81), "ACIMA")
        self.assertEqual(sg.band_for("lixo"), "")

    def test_serie_prefixo(self):
        self.assertTrue(sg.is_serie({"name": "#FS Plus"}))
        self.assertFalse(sg.is_serie({"name": "Step SPT Foz"}))
        self.assertFalse(sg.is_serie({"name": ""}))


class TestNormalize(unittest.TestCase):
    def setUp(self):
        self.items, self.dropped = sg.normalize(_rows())
        self.by_name = {}
        for it in self.items:
            self.by_name.setdefault(it["name"], []).append(it)

    def test_conta_total(self):
        self.assertEqual(len(self.items), 83)
        self.assertEqual(self.dropped, [])

    def test_mapeamento_fs_bounty(self):
        b = [x for x in self.items if x["name"] == "#FS Bounty" and x["time"] == "11:00"]
        self.assertEqual(len(b), 1)
        t = b[0]
        self.assertEqual(t["platform"], "Suprema")
        self.assertEqual(t["time"], "11:00")          # 14:00Z -> 11:00 BRT
        self.assertEqual(t["late_reg"], "13:20")
        self.assertEqual(t["buyin"], 55.0)
        self.assertEqual(t["band"], "LOW")
        self.assertEqual(t["game"], "NLH")
        self.assertEqual(t["type"], "PKO")            # isKO=1
        self.assertTrue(t["serie"])
        self.assertTrue(t["imported"])
        self.assertFalse(t["auto_join"])              # importa em modo planejamento
        self.assertEqual(t["source"], "suprema_online")
        self.assertEqual(t["date"], "2026-12-15")
        self.assertTrue(t["tournament_id"])            # id da pokerbyte preservado

    def test_plo_marcado(self):
        plo = [x for x in self.items if str(x["game"]).startswith("PLO")]
        self.assertTrue(plo)
        self.assertTrue(all(x["game"] in ("PLO4", "PLO5") for x in plo))

    def test_mystery_type(self):
        mys = [x for x in self.items if "Mystery" in x["name"]]
        self.assertTrue(mys)
        self.assertTrue(any(x["type"] == "Mystery" for x in mys))

    def test_ordenacao_por_horario(self):
        times = [x["time"] for x in self.items]
        self.assertEqual(times, sorted(times))

    def test_descarte_sem_horario(self):
        rows = [{"name": "sem hora", "buyin": 5}, {"name": "ok", "buyin": 5,
                 "date": "2026-12-15T15:00:00.000Z", "type": "NLH"}]
        items, dropped = sg.normalize(rows)
        self.assertEqual(len(items), 1)
        self.assertEqual(len(dropped), 1)
        self.assertEqual(items[0]["name"], "ok")


class TestFetchBuild(unittest.TestCase):
    def test_fetch_raw_ok_injetado(self):
        payload = json.dumps({"data": _rows()})
        rows, err = sg.fetch_raw("2026-12-15", opener=lambda url, timeout=12: payload)
        self.assertEqual(err, "")
        self.assertEqual(len(rows), 83)

    def test_fetch_raw_url(self):
        captured = {}

        def opener(url, timeout=12):
            captured["url"] = url
            return '{"data":[]}'
        sg.fetch_raw("2026-12-15", opener=opener)
        self.assertEqual(captured["url"],
                         "https://api.pokerbyte.com.br/mtt/list/106/all/2026-12-15/guaranteed/desc")

    def test_fetch_raw_erro_rede_nao_explode(self):
        def boom(url, timeout=12):
            raise OSError("sem rede")
        rows, err = sg.fetch_raw("2026-12-15", opener=boom)
        self.assertEqual(rows, [])
        self.assertIn("sem rede", err)

    def test_fetch_raw_json_invalido(self):
        rows, err = sg.fetch_raw("2026-12-15", opener=lambda url, timeout=12: "nao-json")
        self.assertEqual(rows, [])
        self.assertTrue(err)

    def test_build_grade_ok(self):
        payload = json.dumps({"data": _rows()})
        res = sg.build_grade("2026-12-15", opener=lambda url, timeout=12: payload)
        self.assertTrue(res["ok"])
        self.assertEqual(res["counts"]["total"], 83)
        self.assertEqual(len(res["items"]), 83)

    def test_build_grade_erro(self):
        def boom(url, timeout=12):
            raise OSError("down")
        res = sg.build_grade("2026-12-15", opener=boom)
        self.assertFalse(res["ok"])
        self.assertEqual(res["items"], [])
        self.assertTrue(res["error"])


if __name__ == "__main__":
    unittest.main()
