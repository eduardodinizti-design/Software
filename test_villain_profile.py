"""Testes do perfil de adversário (2.2): identidade, agregação, persistência, tags
(com evidência), confiança, validade (STALE 90d), amostra insuficiente e separação
FATOS x HIPÓTESES. SOMBRA: sem advisor/commit_authority."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

import villain_profile as VP
from villain_profile import VillainProfileBook

NOW = datetime(2026, 12, 5, tzinfo=timezone.utc)
FRESH_TS = "2026-12-01T12:00:00+00:00"   # 4 dias
STALE_TS = "2026-07-01T12:00:00+00:00"   # ~157 dias


def _s(hid, cards, line, *, pos="CO", action="raises", amount=200, bb=20, ts=FRESH_TS,
       room="PPPoker", street="preflop"):
    return {"hand_id": hid, "cards": cards, "line": line, "board": [], "mucked": False,
            "hero_in_hand": False, "room": room, "position": pos, "ts": ts, "bb": bb,
            "actions": [{"street": street, "action": action, "amount": amount}]}


def _store():
    val = [_s(f"v{i}", ["As", "Ah"], "LR") for i in range(8)]          # big raise + AA -> VALUE_HEAVY
    blf = [_s(f"b{i}", ["7c", "2d"], "LB", action="bets", amount=300,  # big bet + 72o -> OVERBLUFFER
              street="flop") for i in range(8)]
    stale = [_s(f"s{i}", ["Kd", "Kh"], "LK", ts=STALE_TS) for i in range(8)]
    small = [_s(f"c{i}", ["Jh", "Td"], "LJ") for i in range(2)]        # amostra fina
    legacy = [{"hand_id": "L1", "cards": ["Qs", "Qh"], "line": "LQ", "board": [],
               "room": "PPPoker", "position": "BTN"}]                   # sem ts (store antigo)
    return {"players": {
        "VAL": {"samples": val}, "BLF": {"samples": blf}, "STALE": {"samples": stale},
        "SMALL": {"samples": small}, "LEGACY": {"samples": legacy},
    }}


class TestPerfil(unittest.TestCase):
    def setUp(self):
        self.book = VillainProfileBook.from_store(_store(), now=NOW)

    def test_identidade_e_plataforma(self):
        p = self.book.profile("VAL", "PPPoker")
        self.assertEqual(p.player, "VAL")
        self.assertEqual(p.platform, "PPPoker")
        self.assertEqual(p.to_dict()["identity"], {"player": "VAL", "platform": "PPPoker"})

    def test_agregacao_contagem(self):
        self.assertEqual(self.book.profile("VAL", "PPPoker").n, 8)
        self.assertEqual(self.book.profile("SMALL", "PPPoker").n, 2)

    def test_tag_value_heavy_com_evidencia(self):
        tags = {t["tag"]: t for t in self.book.profile("VAL", "PPPoker").tags}
        self.assertIn("VALUE_HEAVY", tags)
        self.assertEqual(tags["VALUE_HEAVY"]["evidence"], "EVIDENCIA")
        self.assertEqual(tags["VALUE_HEAVY"]["dimension"], "exploit")
        self.assertGreater(tags["VALUE_HEAVY"]["confidence"], 0.0)

    def test_tag_overbluffer_com_evidencia(self):
        tags = {t["tag"] for t in self.book.profile("BLF", "PPPoker").tags}
        self.assertIn("OVERBLUFFER", tags)

    def test_nenhuma_tag_sem_evidencia(self):
        # SMALL (2 obs) não gera nenhuma tag automática
        self.assertEqual(self.book.profile("SMALL", "PPPoker").tags, [])

    def test_set_tag_exige_evidencia(self):
        p = self.book.profile("VAL", "PPPoker")
        self.assertFalse(p.set_tag("NVT", evidence="NENHUMA", confidence=0.9, basis="x"))
        self.assertTrue(p.set_tag("NVT", evidence="EVIDENCIA", confidence=0.95, basis="id confiavel"))
        self.assertIn("NVT", {t["tag"] for t in p.tags})
        with self.assertRaises(ValueError):
            p.set_tag("INEXISTENTE", evidence="EVIDENCIA", confidence=0.5, basis="x")

    def test_validade_stale_fresh_unknown(self):
        self.assertEqual(self.book.last_observation("VAL", "PPPoker")["validity"], "FRESH")
        self.assertEqual(self.book.last_observation("STALE", "PPPoker")["validity"], "STALE")
        self.assertGreater(self.book.last_observation("STALE", "PPPoker")["age_days"], 90)
        self.assertEqual(self.book.last_observation("LEGACY", "PPPoker")["validity"], "UNKNOWN")

    def test_confianca_cresce_com_amostra(self):
        self.assertLess(self.book.profile("SMALL", "PPPoker").to_dict()["confidence"],
                        self.book.profile("VAL", "PPPoker").to_dict()["confidence"])

    def test_fatos_vs_hipoteses(self):
        p = self.book.profile("SMALL", "PPPoker")
        self.assertEqual(len(p.facts()), 2)          # FATOS existem mesmo com amostra fina
        self.assertEqual(p.tendencies(), [])         # nenhuma TENDÊNCIA comprovada
        # HIPÓTESES listam dimensões de tag ainda a testar (prep 2.5)
        dims = {h.get("dimension") for h in p.hypotheses() if h.get("kind") == "tag_dimension"}
        self.assertTrue({"aggression", "range_width", "player_type"}.issubset(dims))

    def test_showdown_nao_e_range_completo(self):
        self.assertIn("range completo", self.book.profile("VAL", "PPPoker").to_dict()["note"])


class TestPersistenciaConsultas(unittest.TestCase):
    def test_persistencia_from_file(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "k.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(_store(), fh)
        book = VillainProfileBook.from_file(path, now=NOW)
        self.assertEqual(book.profile("VAL", "PPPoker").n, 8)
        self.assertIn("VALUE_HEAVY", {t["tag"] for t in book.profile("VAL", "PPPoker").tags})

    def test_consultas(self):
        book = VillainProfileBook.from_store(_store(), now=NOW)
        self.assertIn("LR", book.lines("VAL", "PPPoker"))
        self.assertEqual(book.holdings_in("VAL", "PPPoker", "line", "LR")["dominant"], "AA")
        self.assertTrue(book.supported_tendencies("VAL", "PPPoker"))
        self.assertTrue(book.open_hypotheses("SMALL", "PPPoker"))

    def test_sem_import_advisor_commit(self):
        for m in ("preflop_advisor", "postflop_advisor", "commit_authority", "decision_contract"):
            self.assertNotIn(m, sys.modules, f"villain_profile puxou {m} (viola a sombra)")


if __name__ == "__main__":
    unittest.main()
