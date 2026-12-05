"""Testes da persistência offline do field_stats (Trilha 2, opção i) — field_snapshot + wiring.

Cobre o exigido pela tarefa:
  1. Round-trip: build_field direto × load(snapshot(...)) — todos os contadores por jogador.
  2. Field.stats(nome) e model() do motor idênticos (num/den/oportunidades).
  3. SHA-256 dos arquivos-fonte + hash determinístico do conteúdo.
  4. Detecção de adulteração do JSON (contador/versão/schema/slot ausente).
  5. Determinismo do snapshot para o mesmo corpus.
  6. Corpus vazio e ausência de snapshot.
  7. Isolamento estático e em processo novo.
  8. (a preservação dos 77 + 7 roda na suíte, fora deste arquivo.)
Usa apenas o fixture sintético do repo; snapshots vão para diretório TEMPORÁRIO (nunca ao repo).
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone

import field_snapshot as FS
import intel_report as IR
import villain_stats_engine as ENG
from field_stats import build_field, read_hand_history

_HERE = os.path.dirname(os.path.abspath(__file__))
_CORPUS = os.path.join(_HERE, "fixtures", "pppoker_sample.txt")
_NOW = datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone.utc)
_NOW2 = datetime(2026, 12, 6, 9, 0, 0, tzinfo=timezone.utc)


def _direct_players():
    f = build_field(read_hand_history(_CORPUS))
    return f, {n: p for n, p in f.players.items() if p.hands > 0}


class RoundTrip(unittest.TestCase):
    def test_1_contadores_por_jogador_identicos(self):
        snap = FS.snapshot([_CORPUS], platform="PPPoker", now=_NOW)
        field_snap = FS.to_field(snap)
        _, direct = _direct_players()
        self.assertEqual(set(field_snap.players), set(direct), "conjunto de jogadores difere")
        for n, p in direct.items():
            for s in FS.SLOTS:
                self.assertEqual(getattr(field_snap.players[n], s), getattr(p, s),
                                 "contador %s difere em %s" % (s, n))

    def test_2_stats_e_model_identicos_num_den_oportunidades(self):
        snap = FS.snapshot([_CORPUS], platform="PPPoker", now=_NOW)
        field_snap = FS.to_field(snap)
        field_direct, direct = _direct_players()
        e1 = ENG.VillainStatsEngine(field=field_direct, showdown_store={"players": {}})
        e2 = ENG.VillainStatsEngine(field=field_snap, showdown_store={"players": {}})
        for n in direct:
            self.assertEqual(field_snap.stats(n), field_direct.stats(n), "Field.stats difere em %s" % n)
            m1 = e1.model(n, "PPPoker")["observed_stats"]
            m2 = e2.model(n, "PPPoker")["observed_stats"]
            self.assertEqual(m1, m2, "observed_stats (num/den/opp) difere em %s" % n)


class Hashes(unittest.TestCase):
    def test_3_sha256_fonte_e_hash_conteudo(self):
        snap = FS.snapshot([_CORPUS], platform="PPPoker", now=_NOW)
        srcs = snap["meta"]["source_files"]
        self.assertEqual(len(srcs), 1)
        self.assertRegex(srcs[0]["sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(snap["content_hash"], r"^[0-9a-f]{64}$")
        # content_hash confere na leitura (round-trip via disco)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "snap.json")
            FS.snapshot([_CORPUS], platform="PPPoker", out=out, now=_NOW)
            field, meta = FS.load(out)                      # não levanta => integridade ok
            self.assertEqual(meta["platform"], "PPPoker")
            self.assertTrue(field.players)


class Tamper(unittest.TestCase):
    def _write(self, d, snap):
        out = os.path.join(d, "snap.json")
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(snap, fh, ensure_ascii=False)
        return out

    def test_4a_contador_adulterado_e_rejeitado(self):
        snap = FS.snapshot([_CORPUS], platform="PPPoker", now=_NOW)
        name = next(iter(snap["players"]))
        snap["players"][name]["vpip"] += 7                 # adultera um contador
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FS.SnapshotError):
                FS.read(self._write(d, snap))

    def test_4b_versao_incompativel_rejeitada(self):
        snap = dict(FS.snapshot([_CORPUS], platform="PPPoker", now=_NOW), version=999)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FS.SnapshotError):
                FS.read(self._write(d, snap))

    def test_4c_schema_invalido_rejeitado(self):
        snap = dict(FS.snapshot([_CORPUS], platform="PPPoker", now=_NOW), schema="outra.coisa")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FS.SnapshotError):
                FS.read(self._write(d, snap))

    def test_4d_slot_ausente_rejeitado(self):
        snap = FS.snapshot([_CORPUS], platform="PPPoker", now=_NOW)
        name = next(iter(snap["players"]))
        del snap["players"][name]["cbet_opp"]              # remove um denominador
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FS.SnapshotError):
                FS.read(self._write(d, snap))


class Determinism(unittest.TestCase):
    def test_5_mesmo_corpus_mesmo_conteudo(self):
        s1 = FS.snapshot([_CORPUS], platform="PPPoker", now=_NOW)
        s2 = FS.snapshot([_CORPUS], platform="PPPoker", now=_NOW2)   # tempo diferente
        self.assertEqual(s1["content_hash"], s2["content_hash"])     # hash ignora tempo
        self.assertEqual(s1["players"], s2["players"])


class EmptyAndAbsent(unittest.TestCase):
    def test_6a_corpus_vazio_gera_zero_jogadores(self):
        with tempfile.TemporaryDirectory() as d:
            empty = os.path.join(d, "empty.txt")
            open(empty, "w", encoding="utf-8").close()
            snap = FS.snapshot([empty], platform="PPPoker", now=_NOW)
            self.assertEqual(snap["players"], {})
            self.assertEqual(snap["meta"]["players_count"], 0)
            self.assertEqual(FS.to_field(snap).players, {})

    def test_6b_requisitos_de_corpus_e_plataforma(self):
        with self.assertRaises(FS.SnapshotError):
            FS.snapshot([], platform="PPPoker")                      # corpus vazio
        with self.assertRaises(FS.SnapshotError):
            FS.snapshot([_CORPUS], platform="")                      # sem plataforma
        with self.assertRaises(FS.SnapshotError):
            FS.snapshot([_HERE], platform="PPPoker")                 # diretório (sem varredura)
        with self.assertRaises(FS.SnapshotError):
            FS.snapshot([os.path.join(_HERE, "__nao_existe__.txt")], platform="PPPoker")

    def test_6c_intel_report_sem_snapshot_mantem_field_none(self):
        r = IR.generate(showdown_store={"players": {}}, exploit_db={}, field_snapshot_path=None, now=_NOW)
        self.assertEqual(r["provenance"]["field_action_freqs"]["status"], "indisponivel_offline")
        self.assertEqual(r["villains_total"], 0)
        self.assertTrue(any("Frequências de ação" in l for l in r["limitations"]))

    def test_6d_intel_report_rejeita_snapshot_adulterado_sem_virar_stat(self):
        snap = FS.snapshot([_CORPUS], platform="PPPoker", now=_NOW)
        name = next(iter(snap["players"]))
        snap["players"][name]["pfr"] += 3
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "snap.json")
            json.dump(snap, open(out, "w", encoding="utf-8"))
            r = IR.generate(showdown_store={"players": {}}, field_snapshot_path=out, now=_NOW)
            self.assertEqual(r["provenance"]["field_action_freqs"]["status"], "rejeitado")
            self.assertEqual(r["villains_total"], 0)                 # não virou estatística


class IntelIntegration(unittest.TestCase):
    def test_consome_snapshot_valido_e_registra_proveniencia(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "snap.json")
            FS.snapshot([_CORPUS], platform="PPPoker", out=out, now=_NOW)
            r = IR.generate(showdown_store={"players": {}}, field_snapshot_path=out, now=_NOW)
            fa = r["provenance"]["field_action_freqs"]
            self.assertEqual(fa["status"], "ok")
            self.assertEqual(fa["platform"], "PPPoker")
            self.assertIn("opportunities", fa)
            _, direct = _direct_players()
            self.assertEqual(r["villains_total"], len(direct))       # jogadores do field aparecem
            # todos na plataforma do snapshot; ao menos um com sinais vindos da frequência
            self.assertTrue(all(v["identity"]["platform"] == "PPPoker" for v in r["villains"]))
            self.assertTrue(any(v["top_signals"] for v in r["villains"]))


class Isolation(unittest.TestCase):
    def test_fonte_sem_imports_proibidos(self):
        from pipeline_validator import FORBIDDEN_IMPORTS
        src = open(os.path.join(_HERE, "field_snapshot.py"), encoding="utf-8").read()
        for tok in FORBIDDEN_IMPORTS:
            self.assertFalse(re.search(rf"^\s*(import|from)\s+{re.escape(tok)}\b", src, re.M),
                             "field_snapshot importa proibido: %s" % tok)

    def test_import_processo_novo_nao_puxa_advisor_nem_commit_authority(self):
        code = ("import field_snapshot, sys;"
                "bad=[m for m in ('preflop_advisor','postflop_advisor','commit_authority',"
                "'decision_contract','room_router') if m in sys.modules];"
                "print(bad)")
        env = dict(os.environ, PYTHONPATH=_HERE)
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                             env=env, cwd=_HERE)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "[]", out.stdout + out.stderr)


if __name__ == "__main__":
    unittest.main()
