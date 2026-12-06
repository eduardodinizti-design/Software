"""Testes do motor estatístico (2.3): denominadores/oportunidades, segmentação,
integração das 3 fontes, amostras pequenas, IC + encolhimento, recência, dados
ausentes/inconsistentes e separação fatos/tendências/hipóteses. SOMBRA."""
import sys
import types
import unittest
from datetime import datetime, timezone

import _fase2_isolation as ISO          # F-3 (ticket único de isolamento): aferição robusta à ordem
import villain_stats_engine as ENG

NOW = datetime(2026, 12, 5, tzinfo=timezone.utc)
FRESH = "2026-12-02T10:00:00+00:00"

_SLOTS = ("hands", "vpip", "pfr", "faced_raise", "threebet", "post_aggr", "post_call",
          "post_check", "steal_opp", "steal_att", "fold3bet_opp", "fold3bet_made",
          "cbet_opp", "cbet_made", "foldcbet_opp", "foldcbet_made",
          "limp_made", "limp_reraise_opp", "limp_reraise_made")


def mk_p(**kw):
    base = {s: 0 for s in _SLOTS}
    base.update(kw)
    return types.SimpleNamespace(**base)


def _field():
    # P1: cbet alto (45/60), amostra robusta; P2: normal (p/ o prior populacional)
    p1 = mk_p(hands=100, vpip=30, pfr=24, faced_raise=40, threebet=6,
              fold3bet_opp=20, fold3bet_made=12, cbet_opp=60, cbet_made=45,
              foldcbet_opp=50, foldcbet_made=20, steal_opp=30, steal_att=12,
              post_aggr=50, post_call=25, limp_made=5, limp_reraise_opp=4, limp_reraise_made=1)
    p2 = mk_p(hands=100, vpip=18, pfr=14, faced_raise=40, threebet=4,
              cbet_opp=60, cbet_made=18, foldcbet_opp=50, foldcbet_made=28,
              steal_opp=30, steal_att=8, post_aggr=30, post_call=30)
    bad = mk_p(hands=50, vpip=30, pfr=40, faced_raise=10, threebet=15)  # pfr>vpip e 3bet>faced
    return types.SimpleNamespace(players={"P1": p1, "P2": p2, "BAD": bad})


def _sd(hid, cards, line, pos="CO", action="raises", amount=240, bb=20, ts=FRESH, room="PPPoker"):
    return {"hand_id": hid, "cards": cards, "line": line, "board": [], "room": room,
            "position": pos, "ts": ts, "bb": bb,
            "actions": [{"street": "preflop", "action": action, "amount": amount}]}


def _store():
    p1 = [_sd(f"a{i}", ["As", "Ah"], "PFR") for i in range(8)]   # 8 showdowns AA (fresh)
    p3 = [_sd(f"c{i}", ["Ks", "Kh"], "PFR") for i in range(3)]   # só showdown, sem field
    return {"players": {"P1": {"samples": p1}, "P3": {"samples": p3}}}


def _engine():
    return ENG.VillainStatsEngine(field=_field(), showdown_store=_store(),
                                  exploit_db={"P1": {"category": "TAG", "tags": ["cbet_heavy"]}},
                                  now=NOW)


class TestMotor(unittest.TestCase):
    def setUp(self):
        self.e = _engine()
        self.m = self.e.model("P1", "PPPoker")

    def test_numerador_denominador_oportunidades(self):
        v = self.m["observed_stats"]["vpip"]
        self.assertEqual((v["num"], v["den"], v["opportunities"]), (30, 100, 100))
        self.assertEqual(v["pct"], 30.0)
        c = self.m["observed_stats"]["cbet"]
        self.assertEqual((c["num"], c["den"]), (45, 60))

    def test_segmentacao_contextual(self):
        se = self.m["showdown_evidence"]
        self.assertIn("CO", se["by_position"])
        self.assertIn("PFR", se["by_line"])
        self.assertTrue(se["by_sizing"])

    def test_integra_tres_fontes(self):
        ev = self.m["evidence_used"]
        self.assertIn("field_stats(action_freqs)", ev)
        self.assertIn("showdown_aggregator(holdings)", ev)
        self.assertIn("villain_profile(tendencies/tags)", ev)
        self.assertIn("exploit_db(tags/category)", ev)
        self.assertEqual(self.m["category"], "TAG")

    def test_amostra_pequena_insuficiente(self):
        # limp_reraise opp=4 -> INSUFICIENTE; aparece em insufficient
        self.assertEqual(self.m["observed_stats"]["limp_reraise"]["evidence"], "INSUFICIENTE")
        self.assertIn("limp_reraise", self.m["insufficient"])

    def test_intervalo_e_encolhimento(self):
        lr = self.m["observed_stats"]["limp_reraise"]        # 1/4, prior ~0.02
        self.assertIsNotNone(lr["ci95"][0])
        self.assertIsNotNone(lr["ci95"][1])
        # encolhido fica ENTRE o prior e a frequência crua (amostra fina puxa p/ o prior)
        self.assertLess(lr["prior"], lr["shrunk"])
        self.assertLess(lr["shrunk"], lr["freq"])

    def test_recencia(self):
        self.assertEqual(self.m["validity"], "FRESH")
        self.assertEqual(self.m["last_update"], FRESH)

    def test_dados_ausentes_field(self):
        m3 = self.e.model("P3", "PPPoker")               # só showdown, sem field
        self.assertEqual(m3["observed_stats"], {})
        self.assertIn("action_freqs:field_ausente", m3["insufficient"])
        self.assertEqual(m3["sample"]["showdowns"], 3)

    def test_inconsistencias(self):
        mb = self.e.model("BAD", "PPPoker")
        self.assertIn("pfr>vpip", mb["inconsistencies"])
        self.assertIn("threebet>faced_raise", mb["inconsistencies"])

    def test_fatos_tendencias_hipoteses(self):
        # TENDÊNCIA sustentada: cbet alto (EVIDÊNCIA, desvia do prior)
        stats_in_tend = {t.get("stat") for t in self.m["tendencies"] if t["kind"] == "action_freq"}
        self.assertIn("cbet", stats_in_tend)
        # HIPÓTESES incluem stats fracos e segmentações indisponíveis
        kinds = {h["kind"] for h in self.m["hypotheses"]}
        self.assertIn("unavailable_segmentation", kinds)
        # showdown não é range completo (nota honesta)
        self.assertIn("showdown != range completo", self.m["notes"])

    def test_saida_completa_para_2x(self):
        for k in ("identity", "sample", "observed_stats", "tendencies", "hypotheses",
                  "evidence_used", "confidence", "sample_size", "last_update",
                  "validity", "insufficient"):
            self.assertIn(k, self.m)


class TestF9F11(unittest.TestCase):
    def setUp(self):
        self.e = _engine()

    def test_f9_af_sem_atributos_posflop_nao_quebra(self):
        # p SEM os atributos post_aggr/post_call: antes model() acessava p.post_aggr/p.post_call
        # diretos (AttributeError); agora via _raw (getattr defensivo) -> af.value None, sem crash.
        class BareP:
            hands = 80; vpip = 20; pfr = 15; faced_raise = 30; threebet = 3
            cbet_opp = 40; cbet_made = 25; foldcbet_opp = 30; foldcbet_made = 12
            steal_opp = 20; steal_att = 6; fold3bet_opp = 10; fold3bet_made = 5
            limp_made = 2; limp_reraise_opp = 1; limp_reraise_made = 0
            # SEM post_aggr / post_call / post_check
        f = types.SimpleNamespace(players={"BARE": BareP()})
        e = ENG.VillainStatsEngine(field=f, showdown_store={"players": {}}, exploit_db={}, now=NOW)
        m = e.model("BARE", "PPPoker")                       # não deve levantar AttributeError
        af = m["observed_stats"]["af"]
        self.assertIsNone(af["value"])                       # sem ações pós-flop -> None
        self.assertEqual((af["post_aggr"], af["post_call"]), (0, 0))

    def test_f11_players_retorna_so_showdowns(self):
        # F-11: players() devolve as chaves (jogador, plataforma) COM showdown (do book), NÃO uma
        # união com o field. _store() tem showdowns de P1 e P3; P2/BAD estão só no field.
        keys = self.e.players()
        self.assertIn(("P1", "PPPoker"), keys)
        self.assertIn(("P3", "PPPoker"), keys)
        self.assertNotIn(("P2", "PPPoker"), keys)            # field-only não entra (comportamento real)
        self.assertTrue(all(isinstance(k, tuple) and len(k) == 2 for k in keys))


class TestPureza(unittest.TestCase):
    def test_sem_advisor_commit(self):
        # F-3: robusto à ordem (ver _fase2_isolation) — re-importa 2.3 do zero e assevera isolamento.
        ISO.assert_shadow_isolated(self, "villain_stats_engine")


if __name__ == "__main__":
    unittest.main()
