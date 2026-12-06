"""2.6 — Validação integrada da linha 2.x (SOMBRA). Monta o dataset via o observer REAL
(Observer -> store), roda o fluxo completo e verifica integridade, consistência, gates,
conflitos/ausências/stale/contextos, reprodutibilidade, isolamento e falhas. Afere o veredito."""
import sys
import types
import unittest
from datetime import datetime, timezone

import _fase2_isolation as ISO          # F-3 (ticket único de isolamento): aferição robusta à ordem
import observer_showdowns as OBS
import pipeline_validator as PV

NOW = datetime(2026, 12, 5, tzinfo=timezone.utc)
FRESHDT = "2026/12/03 10:00:00"          # formato do acumulador -> ts fresh
STALEDT = "2026/06/01 10:00:00"          # > 90 dias -> STALE

_SL = ("hands", "vpip", "pfr", "faced_raise", "threebet", "post_aggr", "post_call", "post_check",
       "steal_opp", "steal_att", "fold3bet_opp", "fold3bet_made", "cbet_opp", "cbet_made",
       "foldcbet_opp", "foldcbet_made", "limp_made", "limp_reraise_opp", "limp_reraise_made")


def P(**k):
    b = {s: 0 for s in _SL}
    b.update(k)
    return types.SimpleNamespace(**b)


def _field():
    return types.SimpleNamespace(players={
        "RAISER": P(hands=420, vpip=150, pfr=120, faced_raise=160, threebet=20, fold3bet_opp=90,
                    fold3bet_made=70, cbet_opp=200, cbet_made=160, foldcbet_opp=130, foldcbet_made=80,
                    steal_opp=110, steal_att=62, post_aggr=220, post_call=55),
        "NORM": P(hands=350, vpip=70, pfr=45, faced_raise=140, threebet=9, fold3bet_opp=90,
                  fold3bet_made=45, cbet_opp=200, cbet_made=100, foldcbet_opp=130, foldcbet_made=58,
                  steal_opp=110, steal_att=25, post_aggr=80, post_call=80),
        "SMALL": P(hands=9, vpip=4, pfr=3, faced_raise=3, threebet=1, cbet_opp=4, cbet_made=3),
    })


def _hand(hid, player, cards, dt=FRESHDT):
    """Mão no formato que o HandAccumulator emite (hero=None -> não-participação)."""
    return {"hand_id": hid, "hero": None, "room": "PPPoker", "bb": 20, "datetime": dt,
            "button_seat": 1, "board": {"flop": ["2c", "7d", "Jh"]},
            "seats": [{"seat": 1, "player": "D"}, {"seat": 3, "player": player}, {"seat": 5, "player": "E"}],
            "posts": [{"kind": "sb", "player": "D"}, {"kind": "bb", "player": "E"}],
            "shown": [{"player": player, "cards": cards}],
            "streets": {"preflop": [{"player": player, "action": "raises", "to": 260}]}}


def _store(player="RAISER", cards=("As", "Ah"), n=9, dt=FRESHDT, small=False):
    obs = OBS.ShowdownObserver(store_path="::mem::", autosave=False)
    for i in range(n):
        obs.observe(_hand(f"{player}{i}", player, list(cards), dt=dt))
    if small:
        obs.observe(_hand("SMALL0", "SMALL", ["Kd", "Qs"], dt=dt))
        obs.observe(_hand("SMALL1", "SMALL", ["7h", "2c"], dt=dt))
    return {"players": obs.players}


class TestValidacao26(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.field = _field()
        cls.store = _store(small=True)
        cls.stale = _store(dt=STALEDT)
        cls.exploit = {"RAISER": {"category": "nit", "tags": ["station"]}}
        # F-3: purga a poluição externa de sys.modules SÓ na janela do validate(), p/ a checagem
        # V7 (runtime) medir o isolamento do PRÓPRIO pipeline e não o que testes-irmãos importaram;
        # restaura logo após capturar o report (janela mínima, não perturba outros testes).
        with ISO.purged_decision_path():
            cls.report = PV.PipelineValidator(now=NOW).validate(
                store=cls.store, field=cls.field, exploit_db=cls.exploit,
                player="RAISER", platform="PPPoker", small_player="SMALL", stale_store=cls.stale)

    def _check(self, cid):
        return next(c for c in self.report["checks"] if c["id"] == cid)

    def test_observer_montou_store_sem_hero(self):
        # prova de não-participação: todas as mãos observadas sem o herói
        self.assertEqual(self.store["players"]["RAISER"]["showdowns"], 9)
        self.assertTrue(all(s["hero_in_hand"] is False
                            for s in self.store["players"]["RAISER"]["samples"]))

    def test_v1_integridade(self):
        self.assertEqual(self._check("V1_integridade")["status"], "PASS")

    def test_v2_consistencia(self):
        self.assertEqual(self._check("V2_consistencia")["status"], "PASS")

    def test_v3_sem_conclusao_fraca(self):
        self.assertEqual(self._check("V3_sem_conclusao_fraca")["status"], "PASS")

    def test_v4_gates(self):
        c = self._check("V4_gates")
        self.assertEqual(c["status"], "PASS")
        self.assertEqual(c["detail"]["robusto"], "CONFIRMED")
        self.assertEqual(c["detail"]["fraco"], "REJECTED")
        self.assertEqual(c["detail"]["insuficiente"], "INSUFFICIENT_DATA")

    def test_v5_conflito_ausente_stale(self):
        self.assertEqual(self._check("V5_conflito_ausente_stale")["status"], "PASS")

    def test_v6_reprodutibilidade(self):
        self.assertEqual(self._check("V6_reprodutibilidade")["status"], "PASS")

    def test_v7_isolamento(self):
        self.assertEqual(self._check("V7_isolamento")["status"], "PASS")
        self.assertEqual(self.report["isolation_evidence"]["forbidden_import_hits"], {})

    def test_v8_falhas(self):
        c = self._check("V8_falhas")
        self.assertEqual(c["status"], "PASS", c["detail"])
        self.assertTrue(c["detail"]["corrupcao"])
        self.assertTrue(c["detail"]["sem_historico"])
        self.assertTrue(c["detail"]["field_ausente"])
        self.assertTrue(c["detail"]["observer_none"])

    def test_veredito_sem_falhas_criticas(self):
        # F-10: sem falhas e sem checagens LIMITATION -> VALIDATED é ALCANÇÁVEL (antes era
        # inalcançável por construção, pois a lista `limitations` informativa é sempre não-vazia).
        # Os caveats estruturais honestos continuam reportados no campo `limitations`.
        self.assertEqual(self.report["failures"], [])
        self.assertEqual(self.report["verdict"], "VALIDATED")
        self.assertTrue(self.report["limitations"])          # caveats honestos seguem reportados

    def test_isolamento_runtime(self):
        # F-3: robusto à ordem. Re-importa o pipeline 2.x do zero (prova que o grafo de import DELE
        # não traz o caminho de decisão) com o caminho de decisão purgado; assevera; restaura.
        with ISO.purged_decision_path("observer_showdowns", "showdown_aggregator",
                                      "villain_profile", "villain_stats_engine", "villain_intel",
                                      "counter_hypotheses", "pipeline_validator"):
            for m in ISO.DECISION_PATH:
                self.assertNotIn(m, sys.modules, f"pipeline puxou {m}")


class TestVeredito(unittest.TestCase):
    """F-10: os 3 vereditos são alcançáveis (via _report). F-9: jogador ausente do store não
    levanta KeyError — curto-circuita com veredito limpo."""

    def _v(self):
        return PV.PipelineValidator(now=NOW)

    def test_validated_alcancavel_apesar_dos_caveats(self):
        v = self._v()
        v._add("V6_reprodutibilidade", "repro", True, {})
        rep = v._report(["caveat estrutural honesto (sempre presente)"])
        self.assertEqual(rep["verdict"], "VALIDATED")        # caveats informativos não rebaixam
        self.assertTrue(rep["limitations"])                  # ... mas seguem reportados

    def test_with_limitations_por_checagem_limitation(self):
        v = self._v()
        v._add("V5_conflito_ausente_stale", "lim", True, {}, limitation=True)
        self.assertEqual(v._report(["caveat"])["verdict"], "VALIDATED_WITH_LIMITATIONS")

    def test_with_limitations_por_falha_media(self):
        v = self._v()
        v._add("V5_conflito_ausente_stale", "falha media", False, {})   # MEDIUM
        self.assertEqual(v._report([])["verdict"], "VALIDATED_WITH_LIMITATIONS")

    def test_not_validated_por_falha_critica(self):
        v = self._v()
        v._add("V4_gates", "falha critica", False, {})                  # CRITICAL
        self.assertEqual(v._report([])["verdict"], "NOT_VALIDATED")

    def test_jogador_ausente_do_store_nao_quebra(self):
        rep = self._v().validate(store={"players": {}}, field=_field(), exploit_db={},
                                 player="FANTASMA", platform="PPPoker")
        self.assertEqual(rep["verdict"], "NOT_VALIDATED")    # V1 HIGH, sem KeyError
        self.assertTrue(any(c["id"] == "V1_integridade" and c["status"] == "FAIL"
                            for c in rep["checks"]))


if __name__ == "__main__":
    unittest.main()
