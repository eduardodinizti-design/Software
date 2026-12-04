# -*- coding: utf-8 -*-
"""Testes offline p/ duo_partner (puro + I/O isolado em tmpdir). unittest."""

import json
import os
import tempfile
import unittest

import duo_partner as dp


class RoundTripIO(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name
        self.path = os.path.join(self.dir, "logs", "duo_partners.json")

    def tearDown(self):
        self._tmp.cleanup()

    def test_publish_then_read_roundtrip(self):
        reg = dp.publish_identity("uidA", "roomX", pid=111, path=self.path, now=1000.0)
        self.assertEqual(reg["111"], {"hero_uid": "uidA", "room": "roomX", "ts": 1000.0})
        # o diretório logs/ foi criado
        self.assertTrue(os.path.isfile(self.path))
        back = dp.read_registry(self.path)
        self.assertEqual(back, {"111": {"hero_uid": "uidA", "room": "roomX", "ts": 1000.0}})

    def test_publish_updates_and_keeps_others(self):
        dp.publish_identity("uidA", "roomX", pid=111, path=self.path, now=1.0)
        dp.publish_identity("uidB", "roomX", pid=222, path=self.path, now=2.0)
        # atualiza 111 (nova room/ts), mantém 222
        dp.publish_identity("uidA", "roomY", pid=111, path=self.path, now=3.0)
        reg = dp.read_registry(self.path)
        self.assertEqual(reg["111"], {"hero_uid": "uidA", "room": "roomY", "ts": 3.0})
        self.assertEqual(reg["222"], {"hero_uid": "uidB", "room": "roomX", "ts": 2.0})

    def test_read_missing_file_is_empty(self):
        self.assertEqual(dp.read_registry(os.path.join(self.dir, "nope.json")), {})

    def test_corrupted_file_is_empty(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("{ isto nao eh json valido :::")
        self.assertEqual(dp.read_registry(self.path), {})

    def test_publish_over_corrupted_recovers(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("LIXO}}}")
        reg = dp.publish_identity("uidA", "roomX", pid=111, path=self.path, now=5.0)
        self.assertEqual(reg, {"111": {"hero_uid": "uidA", "room": "roomX", "ts": 5.0}})
        self.assertEqual(dp.read_registry(self.path), reg)

    def test_non_dict_json_is_empty(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump([1, 2, 3], fh)
        self.assertEqual(dp.read_registry(self.path), {})

    def test_no_temp_files_left_behind(self):
        dp.publish_identity("uidA", "roomX", pid=111, path=self.path, now=1.0)
        logs_dir = os.path.dirname(self.path)
        leftovers = [f for f in os.listdir(logs_dir) if f.startswith(".duo_partners_")]
        self.assertEqual(leftovers, [])


class PartnerHeroUids(unittest.TestCase):
    def test_excludes_own_pid(self):
        reg = {
            "111": {"hero_uid": "uidA", "room": "r", "ts": 1.0},
            "222": {"hero_uid": "uidB", "room": "r", "ts": 1.0},
        }
        self.assertEqual(dp.partner_hero_uids(reg, 111), {"uidB"})
        self.assertEqual(dp.partner_hero_uids(reg, "111"), {"uidB"})

    def test_normalizes_int_uid_to_str(self):
        reg = {
            "111": {"hero_uid": 100, "room": "r", "ts": 1.0},
            "222": {"hero_uid": 200, "room": "r", "ts": 1.0},
        }
        self.assertEqual(dp.partner_hero_uids(reg, 111), {"200"})

    def test_ignores_entry_without_uid(self):
        reg = {
            "111": {"hero_uid": "uidA", "room": "r", "ts": 1.0},
            "222": {"room": "r", "ts": 1.0},
        }
        self.assertEqual(dp.partner_hero_uids(reg, 111), set())


class DetectPartnersAtTable(unittest.TestCase):
    def test_finds_partner_on_seatN(self):
        seat_to_id = {"hero": "uidA", "seat3": "uidB", "seat5": "uidZ"}
        out = dp.detect_partners_at_table(seat_to_id, "uidA", {"uidB"})
        self.assertEqual(out, [{"seat": "seat3", "uid": "uidB"}])

    def test_ignores_own_hero_seat(self):
        # mesmo que o hero_uid esteja em partner_uids por acidente, 'hero' nunca conta
        seat_to_id = {"hero": "uidA", "seat2": "uidB"}
        out = dp.detect_partners_at_table(seat_to_id, "uidA", {"uidA", "uidB"})
        self.assertEqual(out, [{"seat": "seat2", "uid": "uidB"}])

    def test_ignores_unknown_villain(self):
        seat_to_id = {"hero": "uidA", "seat4": "uidX"}
        out = dp.detect_partners_at_table(seat_to_id, "uidA", {"uidB"})
        self.assertEqual(out, [])

    def test_uid_type_int_vs_str_matches(self):
        # estado vivo com uid int; partner_uids com str -> casa, preserva tipo original
        seat_to_id = {"hero": 100, "seat6": 200}
        out = dp.detect_partners_at_table(seat_to_id, 100, {"200"})
        self.assertEqual(out, [{"seat": "seat6", "uid": 200}])
        self.assertIsInstance(out[0]["uid"], int)

    def test_room_match_confirms(self):
        reg = {
            "111": {"hero_uid": "uidA", "room": "roomX", "ts": 1.0},
            "222": {"hero_uid": "uidB", "room": "roomX", "ts": 1.0},
        }
        seat_to_id = {"hero": "uidA", "seat3": "uidB"}
        out = dp.detect_partners_at_table(
            seat_to_id, "uidA", {"uidB"}, my_room="roomX", registry=reg
        )
        self.assertEqual(out, [{"seat": "seat3", "uid": "uidB"}])

    def test_room_mismatch_rejects(self):
        # parceiro registrado noutra room -> não conta (defesa extra)
        reg = {
            "111": {"hero_uid": "uidA", "room": "roomX", "ts": 1.0},
            "222": {"hero_uid": "uidB", "room": "roomY", "ts": 1.0},
        }
        seat_to_id = {"hero": "uidA", "seat3": "uidB"}
        out = dp.detect_partners_at_table(
            seat_to_id, "uidA", {"uidB"}, my_room="roomX", registry=reg
        )
        self.assertEqual(out, [])

    def test_empty_seat_map(self):
        self.assertEqual(dp.detect_partners_at_table({}, "uidA", {"uidB"}), [])


class StalePrune(unittest.TestCase):
    def test_removes_old_keeps_recent(self):
        reg = {
            "111": {"hero_uid": "uidA", "room": "r", "ts": 1000.0},  # antigo
            "222": {"hero_uid": "uidB", "room": "r", "ts": 1950.0},  # recente
        }
        out = dp.stale_prune(reg, max_age_s=120, now=2000.0)
        self.assertEqual(set(out), {"222"})

    def test_boundary_inclusive(self):
        reg = {"111": {"hero_uid": "uidA", "room": "r", "ts": 1880.0}}
        # exatamente 120s de idade -> mantém (<=)
        out = dp.stale_prune(reg, max_age_s=120, now=2000.0)
        self.assertEqual(set(out), {"111"})

    def test_entry_without_ts_is_dropped(self):
        reg = {"111": {"hero_uid": "uidA", "room": "r"}}
        self.assertEqual(dp.stale_prune(reg, now=2000.0), {})


if __name__ == "__main__":
    unittest.main()
