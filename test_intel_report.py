"""Testes do runner de inspeção offline (Trilha 2, P1) — intel_report.

Cobre o previsto no diagnóstico:
  • DETERMINÍSTICO: mesmo store + mesmo `now` -> relatório byte-idêntico; estrutura estável.
  • ISOLAMENTO: intel_report NÃO importa advisor/commit_authority/decision_contract/room_router
    (varredura estática da fonte + import em processo NOVO).
  • STORE VAZIO: sem corpus -> corpus_present=False, 0 vilões, limitações explícitas, sem crash.
Não cria dado artificial para simular resultado REAL: o store abaixo é FIXTURE de teste, não um
corpus de produção; o relatório de produção carrega apenas arquivos reais de disco.
"""
import json
import os
import subprocess
import sys
import unittest
from datetime import datetime, timezone

import intel_report as IR
from pipeline_validator import FORBIDDEN_IMPORTS

_NOW = datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone.utc)

_FIXTURE_STORE = {
    "shadow": True,
    "hands_observed": 3,
    "hands_observed_without_hero": 3,
    "players": {
        "Villain1": {
            "showdowns": 2, "last_hand_id": "h2", "last_seen": "2026-12-04T10:00:00+00:00",
            "samples": [
                {"hand_id": "h1", "cards": ["As", "Kd"], "line": "preflop:raises->60 | flop:bets 100",
                 "board": ["2c", "7d", "Jh"], "mucked": False, "hero_in_hand": False,
                 "room": "PPPoker", "position": "BTN",
                 "actions": [{"street": "flop", "action": "bets", "amount": 100}],
                 "bb": 50, "ts": "2026-12-03T10:00:00+00:00"},
                {"hand_id": "h2", "cards": ["Qh", "Qs"], "line": "preflop:raises->60 | flop:bets 150",
                 "board": ["Qd", "7d", "Jh"], "mucked": False, "hero_in_hand": False,
                 "room": "PPPoker", "position": "CO",
                 "actions": [{"street": "flop", "action": "bets", "amount": 150}],
                 "bb": 50, "ts": "2026-12-04T10:00:00+00:00"},
            ],
        },
    },
}


class Deterministic(unittest.TestCase):
    def test_mesmo_store_e_now_gera_relatorio_identico(self):
        r1 = IR.generate(showdown_store=_FIXTURE_STORE, exploit_db={}, now=_NOW)
        r2 = IR.generate(showdown_store=_FIXTURE_STORE, exploit_db={}, now=_NOW)
        self.assertEqual(json.dumps(r1, sort_keys=True, default=str),
                         json.dumps(r2, sort_keys=True, default=str))

    def test_estrutura_e_conteudo_do_fixture(self):
        r = IR.generate(showdown_store=_FIXTURE_STORE, exploit_db={}, now=_NOW)
        self.assertEqual(r["kind"], "intel_inspection_report")
        self.assertTrue(r["shadow"] and r["read_only"])
        self.assertTrue(r["corpus_present"])
        self.assertEqual(r["villains_total"], 1)
        v = r["villains"][0]
        self.assertEqual(v["identity"], {"player": "Villain1", "platform": "PPPoker"})
        self.assertIsInstance(v["counter_hypotheses"], list)
        self.assertIn("governance", r)
        # render de texto não quebra
        self.assertIn("RELATÓRIO DE INSPEÇÃO", IR.render_text(r))

    def test_sem_field_as_freqs_de_acao_ficam_indisponiveis(self):
        # offline, field=None: não há stats de frequência -> limitação declarada, sem invenção
        r = IR.generate(showdown_store=_FIXTURE_STORE, exploit_db={}, now=_NOW)
        self.assertEqual(r["provenance"]["field_action_freqs"]["status"], "indisponivel_offline")
        self.assertTrue(any("Frequências de ação" in l for l in r["limitations"]))


class EmptyStore(unittest.TestCase):
    def test_store_vazio_nao_quebra_e_declara_ausencia(self):
        r = IR.generate(showdown_store={"players": {}}, exploit_db={}, now=_NOW)
        self.assertFalse(r["corpus_present"])
        self.assertEqual(r["villains_total"], 0)
        self.assertEqual(r["villains_analyzed_with_real_data"], 0)
        self.assertTrue(any("SEM corpus real" in l for l in r["limitations"]))
        self.assertIn("nenhum adversário observado", IR.render_text(r))

    def test_corpus_ausente_em_disco_e_reportado(self):
        # caminho inexistente -> status 'ausente', sem crash
        r = IR.generate(showdown_path=os.path.join(os.path.dirname(__file__), "__nao_existe__.json"),
                        exploit_db_path=os.path.join(os.path.dirname(__file__), "__nao_existe_edb__.json"),
                        now=_NOW)
        self.assertEqual(r["provenance"]["showdown_corpus"]["status"], "ausente")
        self.assertFalse(r["corpus_present"])
        self.assertEqual(r["villains_total"], 0)


class Isolation(unittest.TestCase):
    def test_fonte_nao_tem_imports_proibidos(self):
        src = open(os.path.join(os.path.dirname(__file__), "intel_report.py"), encoding="utf-8").read()
        import re
        for tok in FORBIDDEN_IMPORTS:
            self.assertFalse(re.search(rf"^\s*(import|from)\s+{re.escape(tok)}\b", src, re.M),
                             "intel_report importa proibido: %s" % tok)

    def test_import_em_processo_novo_nao_puxa_advisor_nem_commit_authority(self):
        code = ("import intel_report, sys;"
                "bad=[m for m in ('preflop_advisor','postflop_advisor','commit_authority',"
                "'decision_contract','room_router') if m in sys.modules];"
                "print(bad)")
        env = dict(os.environ, PYTHONPATH=os.path.dirname(os.path.abspath(__file__)))
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                             env=env, cwd=os.path.dirname(os.path.abspath(__file__)))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "[]", out.stdout + out.stderr)


if __name__ == "__main__":
    unittest.main()
