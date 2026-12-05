"""Testes do wiring SHADOW de showdowns (Trilha 2) — shadow_showdown.attach.

Os 8 casos obrigatórios:
  1. Flag ausente/desabilitada: observer NÃO coleta.
  2. Flag habilitada: showdown revelado é registrado.
  3. Herói nunca é registrado como vilão.
  4. Reprocessar a mesma mão não duplica amostras.
  5. Callback original continua funcionando (sempre chamado).
  6. Múltiplas chamadas não duplicam registros (instância única; dedup por hand_id).
  7. Observer/wiring sem imports de advisor/decisão/commit_authority (estático + processo novo).
  8. Store vazio continua tratado corretamente (ausente -> carrega vazio, sem crash).

As mãos abaixo são FIXTURES de teste (dict no formato do HandAccumulator), não corpus real.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

import observer_showdowns as OBS
import shadow_showdown as SS

_HERE = os.path.dirname(os.path.abspath(__file__))


def _hand(hand_id, shown, hero="HeroX"):
    """Mão mínima no formato do HandAccumulator (dict) p/ extract_observations."""
    return {
        "hand_id": hand_id, "room": "SupremaPoker", "bb": 50,
        "hero": hero, "button_seat": 1,
        "board": {"flop": ["2c", "7d", "Jh"], "turn": ["Ks"], "river": ["3s"]},
        "seats": [{"player": "HeroX", "seat": 1}, {"player": "V1", "seat": 2},
                  {"player": "V2", "seat": 3}],
        "posts": [{"kind": "sb", "player": "V1"}, {"kind": "bb", "player": "V2"}],
        "streets": {"PREFLOP": [{"player": "V1", "action": "raises", "to": 150}],
                    "FLOP": [{"player": "V1", "action": "bets", "amount": 100}]},
        "shown": shown,
    }


class SpyObserver:
    """Observer falso: conta chamadas de observe, sem tocar disco."""
    def __init__(self):
        self.calls = []

    def observe(self, hand):
        self.calls.append(hand)
        return []


class SpyInner:
    def __init__(self):
        self.calls = []

    def __call__(self, text, hand):
        self.calls.append((text, hand))


class FlagGate(unittest.TestCase):
    def test_1_flag_desligada_observer_nao_coleta(self):
        spy, inner = SpyObserver(), SpyInner()
        for env in ({}, {"NVT_SHADOW_SHOWDOWN": "0"}, {"NVT_SHADOW_SHOWDOWN": "false"}):
            on_hand = SS.attach(inner, observer_factory=lambda: spy, env=env)
            on_hand("txt", _hand("h1", [{"player": "V1", "cards": ["As", "Kd"]}]))
        self.assertEqual(spy.calls, [])                 # observer nunca chamado
        self.assertEqual(len(inner.calls), 3)           # callback original sempre chamado

    def test_enabled_helper(self):
        self.assertFalse(SS.enabled(env={}))
        self.assertTrue(SS.enabled(env={"NVT_SHADOW_SHOWDOWN": "1"}))
        self.assertTrue(SS.enabled(env={"NVT_SHADOW_SHOWDOWN": "SIM"}))
        self.assertFalse(SS.enabled(env={"NVT_SHADOW_SHOWDOWN": "nope"}))


class CollectsWhenEnabled(unittest.TestCase):
    def _observer(self, store):
        return lambda: OBS.ShowdownObserver(store_path=store, autosave=True)

    def test_2_flag_ligada_registra_showdown_revelado(self):
        with tempfile.TemporaryDirectory() as d:
            store = os.path.join(d, "sk.json")
            on_hand = SS.attach(None, observer_factory=self._observer(store),
                                env={"NVT_SHADOW_SHOWDOWN": "1"})
            on_hand("txt", _hand("h1", [{"player": "V1", "cards": ["As", "Kd"]}]))
            data = json.load(open(store, encoding="utf-8"))
            self.assertIn("V1", data["players"])
            self.assertEqual(data["players"]["V1"]["showdowns"], 1)

    def test_3_heroi_nunca_vira_vilao(self):
        with tempfile.TemporaryDirectory() as d:
            store = os.path.join(d, "sk.json")
            on_hand = SS.attach(None, observer_factory=self._observer(store),
                                env={"NVT_SHADOW_SHOWDOWN": "1"})
            # shown inclui o herói E um vilão -> só o vilão entra
            on_hand("txt", _hand("h1", [{"player": "HeroX", "cards": ["Ah", "Ad"]},
                                        {"player": "V1", "cards": ["As", "Kd"]}]))
            data = json.load(open(store, encoding="utf-8"))
            self.assertIn("V1", data["players"])
            self.assertNotIn("HeroX", data["players"])

    def test_4_reprocessar_mesma_mao_nao_duplica(self):
        with tempfile.TemporaryDirectory() as d:
            store = os.path.join(d, "sk.json")
            on_hand = SS.attach(None, observer_factory=self._observer(store),
                                env={"NVT_SHADOW_SHOWDOWN": "1"})
            h = _hand("h1", [{"player": "V1", "cards": ["As", "Kd"]}])
            on_hand("txt", h)
            on_hand("txt", h)                           # mesma hand_id de novo
            data = json.load(open(store, encoding="utf-8"))
            self.assertEqual(data["players"]["V1"]["showdowns"], 1)
            self.assertEqual(len(data["players"]["V1"]["samples"]), 1)

    def test_6_multiplas_chamadas_instancia_unica_sem_duplicar(self):
        created = {"n": 0}
        spy = SpyObserver()

        def factory():
            created["n"] += 1
            return spy
        on_hand = SS.attach(None, observer_factory=factory, env={"NVT_SHADOW_SHOWDOWN": "1"})
        on_hand("t", _hand("h1", [{"player": "V1", "cards": ["As", "Kd"]}]))
        on_hand("t", _hand("h2", [{"player": "V1", "cards": ["Qh", "Qs"]}]))
        on_hand("t", _hand("h3", [{"player": "V2", "cards": ["7c", "7d"]}]))
        self.assertEqual(created["n"], 1)               # observer criado UMA vez (instância única)
        self.assertEqual(len(spy.calls), 3)             # cada mão repassada exatamente uma vez

    def test_8_store_vazio_ausente_e_tratado(self):
        with tempfile.TemporaryDirectory() as d:
            store = os.path.join(d, "nao_existe.json")   # ausente de propósito
            on_hand = SS.attach(None, observer_factory=self._observer(store),
                                env={"NVT_SHADOW_SHOWDOWN": "1"})
            # mão SEM showdown revelado -> nada a gravar, sem crash
            on_hand("txt", _hand("h0", []))
            # agora uma com showdown -> cria o store corretamente
            on_hand("txt", _hand("h1", [{"player": "V1", "cards": ["As", "Kd"]}]))
            data = json.load(open(store, encoding="utf-8"))
            self.assertEqual(data["players"]["V1"]["showdowns"], 1)


class OriginalCallbackPreserved(unittest.TestCase):
    def test_5_callback_original_sempre_chamado(self):
        inner = SpyInner()
        h = _hand("h1", [{"player": "V1", "cards": ["As", "Kd"]}])
        # desligado
        SS.attach(inner, observer_factory=SpyObserver, env={})("txt", h)
        # ligado
        SS.attach(inner, observer_factory=SpyObserver,
                  env={"NVT_SHADOW_SHOWDOWN": "1"})("txt", h)
        self.assertEqual(len(inner.calls), 2)
        self.assertEqual(inner.calls[0][0], "txt")
        self.assertIs(inner.calls[0][1], h)

    def test_excecao_do_observer_nao_sobe(self):
        class Boom:
            def observe(self, hand):
                raise RuntimeError("falha simulada do observer")
        inner = SpyInner()
        on_hand = SS.attach(inner, observer_factory=Boom, env={"NVT_SHADOW_SHOWDOWN": "1"})
        on_hand("txt", _hand("h1", [{"player": "V1", "cards": ["As", "Kd"]}]))  # não levanta
        self.assertEqual(len(inner.calls), 1)           # original ainda rodou


class Isolation(unittest.TestCase):
    def test_7a_fontes_sem_imports_proibidos(self):
        from pipeline_validator import FORBIDDEN_IMPORTS
        for fn in ("shadow_showdown.py", "observer_showdowns.py"):
            src = open(os.path.join(_HERE, fn), encoding="utf-8").read()
            for tok in FORBIDDEN_IMPORTS:
                self.assertFalse(re.search(rf"^\s*(import|from)\s+{re.escape(tok)}\b", src, re.M),
                                 "%s importa proibido: %s" % (fn, tok))

    def test_7b_import_processo_novo_nao_puxa_advisor_nem_commit_authority(self):
        code = ("import shadow_showdown, sys;"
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
