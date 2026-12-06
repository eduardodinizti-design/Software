"""2.6 — Testes da CORREÇÃO do pipeline_validator (F-9 + F-10). SOMBRA/OFFLINE.

Cobrem os cenários LISTADOS na SPEC_FASE2_CORRECAO_VALIDATION_2X_2026-12-06.md:
  F-9: validate() com jogador ausente do store não levanta KeyError/AttributeError e
       produz veredito limpo (NOT_VALIDATED); caminho feliz (jogador presente) inalterado.
  F-10 (opção A): o veredito vem das CHECAGENS (FAIL por severidade + checagens LIMITATION),
       não da lista `limitations` informativa — VALIDATED torna-se alcançável e os caveats
       estruturais seguem reportados sem rebaixar sozinhos o veredito.

Reutiliza os helpers do suite de integração 2.6 (observer REAL -> store).
"""
import unittest

import pipeline_validator as PV
from test_pipeline_2x_validation import NOW, STALEDT, _field, _store


class TestF9JogadorAusente(unittest.TestCase):
    def test_f9_1_jogador_ausente_sem_keyerror(self):
        # store SEM o jogador alvo: não pode estourar; veredito limpo NOT_VALIDATED (V1 é HIGH).
        report = PV.PipelineValidator(now=NOW).validate(
            store={"players": {}}, field=_field(), exploit_db={},
            player="AUSENTE", platform="PPPoker")
        self.assertIsInstance(report, dict)
        v1 = next(c for c in report["checks"] if c["id"] == "V1_integridade")
        self.assertEqual(v1["status"], "FAIL")
        self.assertEqual(report["verdict"], "NOT_VALIDATED")

    def test_f9_2_caminho_feliz_inalterado(self):
        # jogador presente + dados íntegros: comportamento preservado (V1 PASS, sem exceção).
        report = PV.PipelineValidator(now=NOW).validate(
            store=_store(small=True), field=_field(),
            exploit_db={"RAISER": {"category": "nit", "tags": ["station"]}},
            player="RAISER", platform="PPPoker",
            small_player="SMALL", stale_store=_store(dt=STALEDT))
        v1 = next(c for c in report["checks"] if c["id"] == "V1_integridade")
        self.assertEqual(v1["status"], "PASS")
        self.assertNotEqual(report["verdict"], "NOT_VALIDATED")


class TestF10VereditoPelasChecagens(unittest.TestCase):
    def test_f10_1_validated_alcancavel(self):
        # todas as checagens PASS, nenhuma FAIL, nenhuma LIMITATION, sem caveats -> VALIDATED.
        v = PV.PipelineValidator(now=NOW)
        v._add("V1_integridade", "ok", True, {})
        report = v._report([])
        self.assertEqual(report["verdict"], "VALIDATED")

    def test_f10_2_caveats_nao_rebaixam_sozinhos(self):
        # todas PASS + lista `limitations` não-vazia (caveats estruturais) -> ainda VALIDATED,
        # e os caveats seguem reportados.
        v = PV.PipelineValidator(now=NOW)
        v._add("V1_integridade", "ok", True, {})
        report = v._report(["caveat estrutural: field_stats não segmentado por plataforma"])
        self.assertEqual(report["verdict"], "VALIDATED")
        self.assertTrue(report["limitations"])

    def test_f10_3_limitation_de_checagem_rebaixa(self):
        # uma checagem com status LIMITATION, nenhum FAIL -> VALIDATED_WITH_LIMITATIONS.
        v = PV.PipelineValidator(now=NOW)
        v._add("V1_integridade", "ok", True, {})
        v._add("V5_conflito_ausente_stale", "limitacao", True, {}, limitation=True)
        report = v._report([])
        self.assertEqual(report["verdict"], "VALIDATED_WITH_LIMITATIONS")


if __name__ == "__main__":
    unittest.main()
