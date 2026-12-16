"""Controle AO VIVO do cockpit: Pausar escreve a flag (agentes param de clicar JÁ), Retomar/Iniciar
limpam, Parar limpa a pausa e toca o stop-file canônico do DUO. (Fase 4, Eduardo 03/12.)"""
import json
import os
import tempfile
import unittest

import painel_cockpit as P


class ControlSideEffects(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self._save = (P._PAUSE_FLAG, P._DUO_STOP, P._CMD, P._ARMED_FLAG)
        P._PAUSE_FLAG = os.path.join(self.d, "agent_pause.flag")
        P._DUO_STOP = os.path.join(self.d, "suprema_duo_stop.flag")
        P._CMD = os.path.join(self.d, "agent_cmd.json")
        P._ARMED_FLAG = os.path.join(self.d, "agent_armed.flag")

    def tearDown(self):
        P._PAUSE_FLAG, P._DUO_STOP, P._CMD, P._ARMED_FLAG = self._save

    def test_pause_escreve_flag(self):
        P._control("pause")
        self.assertTrue(os.path.exists(P._PAUSE_FLAG))     # execution_allowed() -> agentes NÃO clicam

    def test_resume_limpa_flag(self):
        P._control("pause")
        P._control("resume")
        self.assertFalse(os.path.exists(P._PAUSE_FLAG))

    def test_stop_limpa_pausa_e_toca_duo_stop(self):
        P._control("pause")
        P._control("stop")
        self.assertFalse(os.path.exists(P._PAUSE_FLAG))
        self.assertTrue(os.path.exists(P._DUO_STOP))        # DUO observa e encerra limpo

    def test_contrato_resposta(self):
        self.assertEqual(P._control("pause"), {"ok": True})  # contrato estável p/ o front
        self.assertTrue(os.path.exists(P._CMD))              # também enfileira (legado iniciar_henrique)

    # --- F6 Passo 2: Armar × Desarmar (intenção de clique p/ o painel) + comando disarm ---
    def test_arm_marca_intencao_armado(self):
        P._arm_day(dict(platforms=["suprema_duo"]))          # Armar (gesto deliberado)
        self.assertTrue(os.path.exists(P._ARMED_FLAG))       # painel passa a oferecer Desarmar
        self.assertFalse(os.path.exists(P._PAUSE_FLAG))      # armado não nasce pausado

    def test_disarm_enfileira_cmd_e_volta_dry(self):
        P._arm_day(dict(platforms=["suprema_duo"]))
        out = P._control("disarm")
        self.assertEqual(out, {"ok": True})
        cmd = json.load(open(P._CMD, encoding="utf-8"))
        self.assertEqual(cmd["action"], "disarm")            # o launcher re-sobe DRY
        self.assertFalse(os.path.exists(P._ARMED_FLAG))      # intenção volta p/ DRY (painel oferece Armar)
        self.assertFalse(os.path.exists(P._PAUSE_FLAG))      # DRY não clica -> pausa redundante

    def test_start_e_stop_sao_dry(self):
        P._arm_day(dict(platforms=["pppoker"]))
        P._control("start")                                   # Iniciar é SEMPRE DRY
        self.assertFalse(os.path.exists(P._ARMED_FLAG))
        P._arm_day(dict(platforms=["pppoker"]))
        P._control("stop")                                    # Parar encerra -> intenção DRY
        self.assertFalse(os.path.exists(P._ARMED_FLAG))

    def test_pause_resume_nao_mexem_na_intencao_armado(self):
        P._arm_day(dict(platforms=["suprema_duo"]))           # armado
        P._control("pause")
        self.assertTrue(os.path.exists(P._ARMED_FLAG))        # pausa é ortogonal: segue armado
        P._control("resume")
        self.assertTrue(os.path.exists(P._ARMED_FLAG))        # retomar NÃO desarma

    def test_disarm_e_acao_valida(self):
        self.assertIn("disarm", P._CMD_ACTIONS)               # barramento conhece o comando


if __name__ == "__main__":
    unittest.main(verbosity=2)
