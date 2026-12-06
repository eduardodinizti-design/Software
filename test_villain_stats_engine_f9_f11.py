"""Testes das correções 2.3 (SOMBRA): F-9 (robustez do cálculo de `af` a
`post_aggr`/`post_call` ausentes, com regressão de identidade) e F-11 (docstring de
`players()` alinhada ao retorno real; união field NÃO aplicada).

Correspondem ao plano de testes LISTADO em SPEC_FASE2_CORRECAO_STATS_ENGINE_2026-12-06.md.
Camada sombra: zero decisão, zero EV."""
import types
import unittest
from datetime import datetime, timezone

import villain_stats_engine as ENG

NOW = datetime(2026, 12, 5, tzinfo=timezone.utc)

# Slots de um player de field, SEM post_aggr/post_call (caso F-9 de ausência).
_SLOTS_SEM_AF = ("hands", "vpip", "pfr", "faced_raise", "threebet", "post_check",
                 "steal_opp", "steal_att", "fold3bet_opp", "fold3bet_made",
                 "cbet_opp", "cbet_made", "foldcbet_opp", "foldcbet_made",
                 "limp_made", "limp_reraise_opp", "limp_reraise_made")


def _p_sem_af(**kw):
    """Player de field sem os atributos post_aggr/post_call."""
    base = {s: 0 for s in _SLOTS_SEM_AF}
    base.update(kw)
    return types.SimpleNamespace(**base)


def _p_com_af(post_aggr, post_call, **kw):
    """Player de field COM post_aggr/post_call definidos."""
    base = {s: 0 for s in _SLOTS_SEM_AF}
    base.update(kw)
    p = types.SimpleNamespace(**base)
    p.post_aggr = post_aggr
    p.post_call = post_call
    return p


def _engine(players):
    return ENG.VillainStatsEngine(field=types.SimpleNamespace(players=players),
                                  showdown_store={"players": {}}, now=NOW)


class TestF9RobustezAf(unittest.TestCase):
    def test_model_sem_post_aggr_post_call_nao_quebra(self):
        # F-9: `p` SEM os atributos -> antes AttributeError quebrava model();
        # agora _raw devolve 0 e o modelo é gerado normalmente.
        p = _p_sem_af(hands=10, vpip=3, pfr=2)
        self.assertFalse(hasattr(p, "post_aggr"))
        self.assertFalse(hasattr(p, "post_call"))
        m = _engine({"X": p}).model("X", "PPPoker")
        self.assertEqual(m["observed_stats"]["af"],
                         {"value": None, "post_aggr": 0, "post_call": 0})

    def test_regressao_identidade_valores_validos(self):
        # Entrada válida (contadores inteiros) -> comportamento IDÊNTICO ao pré-patch.
        p = _p_com_af(6, 3, hands=20)
        m = _engine({"X": p}).model("X", "PPPoker")
        self.assertEqual(m["observed_stats"]["af"],
                         {"value": round(6 / 3, 3), "post_aggr": 6, "post_call": 3})
        self.assertEqual(m["observed_stats"]["af"]["value"], 2.0)

    def test_borda_post_call_zero_post_aggr_positivo(self):
        # post_call == 0 e post_aggr > 0 -> ramo else: float(post_aggr).
        p = _p_com_af(4, 0, hands=20)
        m = _engine({"X": p}).model("X", "PPPoker")
        self.assertEqual(m["observed_stats"]["af"]["value"], 4.0)
        self.assertEqual(m["observed_stats"]["af"]["post_call"], 0)

    def test_borda_tudo_zero_value_none(self):
        # post_call == 0 e post_aggr == 0 -> value None.
        p = _p_com_af(0, 0, hands=20)
        m = _engine({"X": p}).model("X", "PPPoker")
        self.assertIsNone(m["observed_stats"]["af"]["value"])


def _sd(hid, cards):
    return {"hand_id": hid, "cards": cards, "line": "PFR", "board": [], "room": "PPPoker",
            "position": "CO", "ts": "2026-12-02T10:00:00+00:00", "bb": 20,
            "actions": [{"street": "preflop", "action": "raises", "amount": 240}]}


class TestF11PlayersDocstring(unittest.TestCase):
    def test_players_retorna_somente_showdowns(self):
        # Field tem jogadores SÓ-field (P2, BAD); store tem showdown p/ P1 e P3.
        field = types.SimpleNamespace(players={
            "P1": _p_com_af(50, 25, hands=100, vpip=30, pfr=24),
            "P2": _p_com_af(30, 30, hands=100, vpip=18, pfr=14),
            "BAD": _p_sem_af(hands=50, vpip=30, pfr=40),
        })
        store = {"players": {"P1": {"samples": [_sd("a1", ["As", "Ah"])]},
                             "P3": {"samples": [_sd("c1", ["Ks", "Kh"])]}}}
        e = ENG.VillainStatsEngine(field=field, showdown_store=store, now=NOW)
        keys = e.players()
        # Exatamente as chaves (jogador, plataforma) COM showdown, ordenadas.
        self.assertEqual(keys, [("P1", "PPPoker"), ("P3", "PPPoker")])
        # Nenhuma chave de field-only (P2/BAD) e nenhum (nome, "NA").
        nomes = {k[0] for k in keys}
        self.assertNotIn("P2", nomes)
        self.assertNotIn("BAD", nomes)
        self.assertTrue(all(k[1] != "NA" for k in keys))

    def test_docstring_bate_com_retorno_real(self):
        doc = ENG.VillainStatsEngine.players.__doc__ or ""
        # Descreve o comportamento real (só showdowns) e sinaliza a união como opção não aplicada.
        self.assertIn("showdown", doc.lower())
        self.assertIn("OPÇÃO", doc)
        self.assertIn("não aplicada", doc)


if __name__ == "__main__":
    unittest.main()
