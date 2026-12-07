"""OP N4 ARMAÇÃO — feed VIVO de PnL + LivePnlGrindPlanner (o que ARMA o stop-loss).

Cobre a §5 da SPEC_OP_N4_ARMACAO_2026-12-06.md. Tudo OFFLINE/injetado (pnl_fn / load_rows /
summarize_today fakes; env via os.environ controlado; nenhum clique, nenhum jsonl real exigido):

  1. stop-loss ARMA: pnl < -stop_loss -> (True, 'STOP_LOSS_ATINGIDO') MESMO com pnl_bb=0.0 do gate.
  2. stop-loss NÃO dispara acima do limiar (perda pequena).
  3. via gate REAL (_grind_should_stop): o feed entra pelo planner, gate intacto.
  4. feed best-effort: arquivo ausente / erro -> 0.0 (não dispara, não levanta).
  5. fronteira de dia: só o lucro de HOJE (data LOCAL) conta.
  6. sinal do PnL: lucro POSITIVO nunca dispara stop-loss.
  7. ORÇAMENTO DORMANT: committed()=0 vs budget setado -> não para (segunda-rede dorme).
  8. env desligado: sem NVT_STOP_LOSS -> stop_loss_bb=None -> ramo nunca dispara.
  9. envs lidos: NVT_DAILY_BUDGET/NVT_STOP_LOSS do ambiente; em branco/ilegível/negativo -> None.
 10. build_ledger best-effort: caminho inválido -> None (runner segue com freio só de stop-loss).
"""
import os
import unittest

import grind_feed as GF
from grind_planner import GrindPlanner


# --------------------------------------------------------------------------- #
# 1-2) STOP-LOSS ARMA via feed vivo (ignora o pnl_bb=0.0 que o gate passa)      #
# --------------------------------------------------------------------------- #
class StopLossArmaTests(unittest.TestCase):
    def test_arma_quando_perda_cruza_o_limiar(self):
        p = GF.build_live_planner(stop_loss_bb=500.0, daily_budget_bb=None,
                                  pnl_fn=lambda: -600.0)
        # o gate SEMPRE passa pnl_bb=0.0; o LivePnl IGNORA e usa o feed (-600):
        self.assertEqual(p.should_stop(spent_bb=0.0, pnl_bb=0.0),
                         (True, 'STOP_LOSS_ATINGIDO'))

    def test_nao_dispara_perda_pequena(self):
        p = GF.build_live_planner(stop_loss_bb=500.0, daily_budget_bb=None,
                                  pnl_fn=lambda: -100.0)
        self.assertEqual(p.should_stop(spent_bb=0.0, pnl_bb=0.0), (False, None))

    def test_na_fronteira_exata_para(self):
        # should_stop dispara em pnl <= -abs(stop_loss): -500 <= -500 -> PARA
        p = GF.build_live_planner(stop_loss_bb=500.0, pnl_fn=lambda: -500.0)
        self.assertEqual(p.should_stop()[0], True)

    def test_feed_que_levanta_nao_derruba_nem_dispara(self):
        def _boom():
            raise RuntimeError('feed down')
        p = GF.build_live_planner(stop_loss_bb=10.0, pnl_fn=_boom)
        # erro no feed -> live=0.0 -> não dispara stop-loss, não levanta
        self.assertEqual(p.should_stop(spent_bb=0.0, pnl_bb=0.0), (False, None))


# --------------------------------------------------------------------------- #
# 3) via GATE REAL: o feed entra pelo planner, o gate fica intacto              #
# --------------------------------------------------------------------------- #
class ViaGateRealTests(unittest.TestCase):
    def test_grind_should_stop_arma_stop_loss_pelo_feed(self):
        import grade_runner as R
        logs = []
        p_big = GF.build_live_planner(stop_loss_bb=500.0, pnl_fn=lambda: -600.0)
        p_small = GF.build_live_planner(stop_loss_bb=500.0, pnl_fn=lambda: -100.0)
        # ledger=None -> spent_bb=0.0; o gate passa pnl_bb=0.0; o planner sobrepõe com o feed:
        self.assertEqual(R._grind_should_stop(p_big, None, logs.append),
                         'STOP_LOSS_ATINGIDO')
        self.assertIsNone(R._grind_should_stop(p_small, None, logs.append))


# --------------------------------------------------------------------------- #
# 4-6) daily_pnl_bb: fonte real session_summary, best-effort, dia LOCAL, sinal  #
# --------------------------------------------------------------------------- #
class DailyPnlTests(unittest.TestCase):
    def test_arquivo_ausente_zero(self):
        self.assertEqual(GF.daily_pnl_bb(path='no_such_file_xyz.jsonl'), 0.0)

    def test_load_rows_que_levanta_vira_zero(self):
        def _boom(_p=None):
            raise IOError('nope')
        self.assertEqual(GF.daily_pnl_bb(path='x', load_rows=_boom), 0.0)

    def test_soma_o_profit_do_dia_via_summarize_today(self):
        # usa o summarize_today REAL de session_summary + linhas fake de HOJE e ONTEM.
        rows = [
            dict(event='tournament_end', date='2026-12-06', currency='R$',
                 invested=100.0, prize=0.0),      # hoje: -100
            dict(event='tournament_end', date='2026-12-06', currency='R$',
                 invested=50.0, prize=0.0),       # hoje: -50
            dict(event='tournament_end', date='2026-12-05', currency='R$',
                 invested=999.0, prize=0.0),      # ONTEM: ignorado
        ]
        pnl = GF.daily_pnl_bb(path='ignored', today='2026-12-06',
                              load_rows=lambda _p: rows)
        self.assertAlmostEqual(pnl, -150.0)

    def test_fronteira_de_dia_ignora_ontem(self):
        rows = [dict(event='tournament_end', date='2026-12-05', currency='R$',
                     invested=999.0, prize=0.0)]
        self.assertAlmostEqual(
            GF.daily_pnl_bb(path='x', today='2026-12-06', load_rows=lambda _p: rows), 0.0)

    def test_lucro_positivo_nunca_dispara_stop_loss(self):
        rows = [dict(event='tournament_end', date='2026-12-06', currency='R$',
                     invested=100.0, prize=500.0)]   # +400
        p = GF.build_live_planner(stop_loss_bb=50.0, today='2026-12-06',
                                  pnl_fn=lambda: GF.daily_pnl_bb(
                                      path='x', today='2026-12-06', load_rows=lambda _p: rows))
        self.assertEqual(p.should_stop(spent_bb=0.0, pnl_bb=0.0), (False, None))


# --------------------------------------------------------------------------- #
# 7) ORÇAMENTO DORMANT: committed()=0 vs budget -> não para (2ª-rede dorme)      #
# --------------------------------------------------------------------------- #
class OrcamentoDormantTests(unittest.TestCase):
    def test_budget_setado_mas_gasto_zero_nao_para(self):
        p = GF.build_live_planner(daily_budget_bb=500.0, stop_loss_bb=None,
                                  pnl_fn=lambda: 0.0)
        # committed()≈0 em produção -> spent_bb=0 < 500 -> não dispara orçamento
        self.assertEqual(p.should_stop(spent_bb=0.0, pnl_bb=0.0), (False, None))
        # e o ramo orçamento EXISTE (funcional): spent >= budget PARARIA
        self.assertEqual(p.should_stop(spent_bb=500.0, pnl_bb=0.0),
                         (True, 'ORCAMENTO_DIARIO_ATINGIDO'))


# --------------------------------------------------------------------------- #
# 8-9) envs: NVT_STOP_LOSS / NVT_DAILY_BUDGET (operador); em branco -> None      #
# --------------------------------------------------------------------------- #
class EnvTests(unittest.TestCase):
    def setUp(self):
        self._saved = {k: os.environ.get(k) for k in ('NVT_DAILY_BUDGET', 'NVT_STOP_LOSS')}

    def tearDown(self):
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_sem_env_stop_loss_desligado(self):
        os.environ.pop('NVT_STOP_LOSS', None)
        os.environ.pop('NVT_DAILY_BUDGET', None)
        p = GF.build_live_planner(pnl_fn=lambda: -9999.0)   # perda enorme
        self.assertIsNone(p.stop_loss_bb)
        self.assertIsNone(p.daily_budget_bb)
        # sem limiar -> NUNCA dispara, mesmo com perda gigante (freio DESLIGADO = correto)
        self.assertEqual(p.should_stop(spent_bb=0.0, pnl_bb=0.0), (False, None))

    def test_env_lido_do_ambiente(self):
        os.environ['NVT_STOP_LOSS'] = '300'
        os.environ['NVT_DAILY_BUDGET'] = '800'
        p = GF.build_live_planner(pnl_fn=lambda: -350.0)
        self.assertEqual(p.stop_loss_bb, 300.0)
        self.assertEqual(p.daily_budget_bb, 800.0)
        self.assertEqual(p.should_stop(spent_bb=0.0, pnl_bb=0.0),
                         (True, 'STOP_LOSS_ATINGIDO'))

    def test_env_ilegivel_ou_negativo_vira_none(self):
        for bad in ('', 'abc', '-5'):
            os.environ['NVT_STOP_LOSS'] = bad
            self.assertIsNone(GF._envf('NVT_STOP_LOSS'), 'bad=%r' % bad)


# --------------------------------------------------------------------------- #
# 10) build_ledger best-effort                                                  #
# --------------------------------------------------------------------------- #
class BuildLedgerTests(unittest.TestCase):
    def test_caminho_invalido_vira_none(self):
        # diretório impossível de criar (caractere nulo) -> None, sem levantar
        self.assertIsNone(GF.build_ledger('bad\x00path/ledger.db'))

    def test_memory_ok(self):
        led = GF.build_ledger(':memory:')
        self.assertIsNotNone(led)
        self.assertEqual(led.committed(), led.committed())   # não levanta
        led.close()


if __name__ == '__main__':
    unittest.main()
