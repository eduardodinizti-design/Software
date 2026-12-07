"""TRAVA do cartão do agente HONESTO do cockpit (painel_cockpit._agent) — O-4 / G-B1/G-B2.

Cada campo do cartão "Agente (Ao Vivo)" reflete uma FONTE REAL já existente; nada é inventado.
Os testes forjam as fontes num tempdir e monkeypatcham as constantes de caminho do módulo
(_ESTADO/_SHADOW_DEC/_SUPREMA_GLOB/_PPP_HANDS/_PAUSE_FLAG) + _grade_store. Cobrem os 7 casos da
SPEC_OP_O4_PAINEL_CARTAO_2026-12-06.md §4:

  1. platform reflete a PROCEDÊNCIA dos estados frescos (PPPoker / Suprema / ambos / nenhum).
  2. estado FRESCO vs OBSOLETO muda o valor (platform/current/conexao/status caem).
  3. current_tournament vem do `room` das mesas frescas; metachave "_" não conta.
  4. next_tournament vem de grade_store.next_due (name·time); sem store -> None.
  5. ultima_acao vem da última linha de decisoes.jsonl (bot_action); ausente -> None.
  6. `saude` ausente (número eliminado) e health mostra só os componentes reais.
  7. campo sem fonte NUNCA vira número/constante (tudo None).
"""
import json
import os
import tempfile
import time
import unittest

import painel_cockpit as pc


def _fresh(path, age=0.0):
    """Carimba mtime de `path` com `age` segundos no passado (0 = agora, fresco)."""
    t = time.time() - age
    os.utime(path, (t, t))


class _AgentCase(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="o4agent_")
        # Preserva e redireciona TODAS as fontes de caminho que _agent() lê.
        self._orig = {k: getattr(pc, k) for k in
                      ("_ESTADO", "_SHADOW_DEC", "_SUPREMA_GLOB", "_PPP_HANDS", "_PAUSE_FLAG")}
        self._orig_store = pc._grade_store
        pc._ESTADO = os.path.join(self.tmp, "estado_mesa.json")
        pc._SHADOW_DEC = os.path.join(self.tmp, "shadow", "decisoes.jsonl")
        pc._SUPREMA_GLOB = os.path.join(self.tmp, "estado_suprema*.json")
        pc._PPP_HANDS = os.path.join(self.tmp, "no_hands.jsonl")
        pc._PAUSE_FLAG = os.path.join(self.tmp, "agent_pause.flag")
        pc._grade_store = lambda: None            # sem grade por padrão (next_tournament None)

    def tearDown(self):
        for k, v in self._orig.items():
            setattr(pc, k, v)
        pc._grade_store = self._orig_store

    # --------------------------------------------------------------- helpers
    def _write_estado(self, obj, age=0.0):
        with open(pc._ESTADO, "w", encoding="utf-8") as fh:
            json.dump(obj, fh)
        _fresh(pc._ESTADO, age)

    def _write_suprema(self, pid=111, age=0.0):
        p = os.path.join(self.tmp, "estado_suprema_%d.json" % pid)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump({"sup:%d:1" % pid: {"table": {}}}, fh)
        _fresh(p, age)
        return p

    def _write_decisoes(self, recs):
        os.makedirs(os.path.dirname(pc._SHADOW_DEC), exist_ok=True)
        with open(pc._SHADOW_DEC, "w", encoding="utf-8") as fh:
            for r in recs:
                fh.write(json.dumps(r) + "\n")

    # --------------------------------------------------------------- 1
    def test_1_platform_reflete_procedencia(self):
        # só PPPoker fresco
        self._write_estado({"991": {"room": "BINGO", "players": []}})
        self.assertEqual(pc._agent()["platform"], "PPPoker")
        # + Suprema fresca -> "PPPoker + Suprema"
        self._write_suprema()
        self.assertEqual(pc._agent()["platform"], "PPPoker + Suprema")
        # nenhum estado fresco -> None
        os.remove(pc._ESTADO)
        for p in (os.path.join(self.tmp, f) for f in os.listdir(self.tmp)):
            if os.path.basename(p).startswith("estado_suprema"):
                os.remove(p)
        self.assertIsNone(pc._agent()["platform"])

    def test_1b_suprema_obsoleta_nao_conta(self):
        self._write_suprema(age=200)                     # Suprema OBSOLETA (>90s)
        a = pc._agent()
        self.assertIsNone(a["platform"])                 # não há estado fresco

    # --------------------------------------------------------------- 2
    def test_2_fresco_vs_obsoleto(self):
        self._write_estado({"991": {"room": "BINGO", "players": []}}, age=0.0)
        fresh = pc._agent()
        self.assertEqual(fresh["status"], "ONLINE")
        self.assertEqual(fresh["platform"], "PPPoker")
        self.assertEqual(fresh["current_tournament"], "BINGO")
        self.assertIs(fresh["conexao"], True)
        # mesmo arquivo, agora OBSOLETO (>90s)
        _fresh(pc._ESTADO, age=200)
        stale = pc._agent()
        self.assertEqual(stale["status"], "OFFLINE")
        self.assertIsNone(stale["platform"])
        self.assertIsNone(stale["current_tournament"])
        self.assertIs(stale["conexao"], False)

    # --------------------------------------------------------------- 3
    def test_3_current_tournament_de_room(self):
        # 1 mesa -> nome puro
        self._write_estado({"991": {"room": "BINGO", "players": []}})
        a = pc._agent()
        self.assertEqual(a["current_tournament"], "BINGO")
        self.assertEqual(a["torneios_detectados"], 1)
        # 2 mesas + metachave "_hero_turn" -> "<1º> (+1)" e metachave NÃO conta
        self._write_estado({"_hero_turn": True,
                            "991": {"room": "BINGO", "players": []},
                            "992": {"room": "MICRO", "players": []}})
        a = pc._agent()
        self.assertEqual(a["current_tournament"], "BINGO (+1)")
        self.assertEqual(a["torneios_detectados"], 2)

    # --------------------------------------------------------------- 4
    def test_4_next_tournament_de_next_due(self):
        self._write_estado({"991": {"room": "BINGO", "players": []}})

        class _Store:
            def next_due(self, date, now):
                return {"name": "BOXING KO", "time": "20:00"}

        pc._grade_store = lambda: _Store()
        self.assertEqual(pc._agent()["next_tournament"], "BOXING KO · 20:00")
        # sem store -> None (tolerante)
        pc._grade_store = lambda: None
        self.assertIsNone(pc._agent()["next_tournament"])

    def test_4b_next_due_sem_time(self):
        self._write_estado({"991": {"room": "BINGO", "players": []}})

        class _Store:
            def next_due(self, date, now):
                return {"name": "SÓ NOME"}

        pc._grade_store = lambda: _Store()
        self.assertEqual(pc._agent()["next_tournament"], "SÓ NOME")

    # --------------------------------------------------------------- 5
    def test_5_ultima_acao_de_decisoes(self):
        self._write_decisoes([
            {"ts": "2026-12-06T18:00:00+00:00", "bot_action": "fold"},
            {"ts": "2026-12-06T18:40:05+00:00", "bot_action": "raise", "spot": "rfi"},
        ])
        a = pc._agent()
        self.assertIsNotNone(a["ultima_acao"])
        self.assertTrue(a["ultima_acao"].startswith("raise"))   # ÚLTIMA linha (não a 1ª)
        self.assertNotIn("fold", a["ultima_acao"])
        # arquivo ausente -> None
        os.remove(pc._SHADOW_DEC)
        self.assertIsNone(pc._agent()["ultima_acao"])

    # --------------------------------------------------------------- 6
    def test_6_saude_ausente_e_componentes(self):
        self._write_estado({"991": {"room": "BINGO", "players": [], "hero_cards_mt": ["As", "Ks"]}})
        a = pc._agent()
        self.assertNotIn("saude", a)                             # número eliminado
        labels = [h["label"] for h in a["health"]]
        self.assertEqual(labels, ["Captura de mesa", "Leitura de cartas", "Conexão"])
        self.assertNotIn("Execução de ações", labels)            # indicador sem fonte removido
        # componentes refletem sinais reais: captura/conexão OK (fresco) e leitura OK (hero_cards_mt)
        by = {h["label"]: h["ok"] for h in a["health"]}
        self.assertIs(by["Captura de mesa"], True)
        self.assertIs(by["Leitura de cartas"], True)
        self.assertIs(by["Conexão"], True)

    def test_6b_componentes_sem_base_sao_none(self):
        # sem nenhum estado: captura/conexão None (sem base), leitura None (sem cartas)
        a = pc._agent()
        by = {h["label"]: h["ok"] for h in a["health"]}
        self.assertIsNone(by["Captura de mesa"])
        self.assertIsNone(by["Leitura de cartas"])
        self.assertIsNone(by["Conexão"])

    # --------------------------------------------------------------- 7
    def test_7_campo_sem_fonte_nunca_vira_numero(self):
        # nenhuma fonte forjada -> todos os campos de conteúdo = None (nunca constante)
        a = pc._agent()
        for campo in ("platform", "current_tournament", "next_tournament", "ultima_acao"):
            self.assertIsNone(a[campo], "%s deveria ser None sem fonte" % campo)
        self.assertNotIn("saude", a)
        self.assertEqual(a["status"], "OFFLINE")


if __name__ == "__main__":
    unittest.main()
