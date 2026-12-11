"""Testes do rascunho do Bloco 0 — `rescan_executor` (orquestrador de re-scan de produção).

Espelha o CONTRATO provado em `test_bloco0_rescan_battery.py` (Parte B), agora contra o MÓDULO REAL,
mais o orçamento por relógio e os callbacks de FALHA/attempt. Relógio/espera virtuais (não dorme)."""
import unittest

import rescan_executor as RE
import suprema_act as A


def _det(state):
    return {'state': state, 'boxes': [], 'targets': {}, 'confident': state == 'ACTION_BAR'}


class _Clock:
    def __init__(self):
        self.t = 0.0
    def now(self):
        return self.t
    def sleep(self, s):
        self.t += s


def _seq(states):
    seq = list(states)
    return lambda: (seq.pop(0) if len(seq) > 1 else seq[0])


def _turn(seq):
    q = list(seq)
    return lambda: (q.pop(0) if len(q) > 1 else q[0])


def _run(states, turns, action=A.FOLD, budget_s=8.0, on_fail=None, on_attempt=None):
    c = _Clock()
    return RE.rescan_until_actionable(
        _seq(states), _turn(turns), action, budget_s=budget_s,
        backoff=(0.15, 0.30, 0.60, 1.20), now=c.now, sleep=c.sleep,
        on_fail=on_fail, on_attempt=on_attempt)


class BudgetFromClock(unittest.TestCase):
    def test_vinte_segundos_da_oito(self):
        self.assertEqual(RE.budget_from_clock(20), 8.0)      # 40% de 20 = 8 (= cap)
    def test_cinco_segundos_da_dois(self):
        self.assertAlmostEqual(RE.budget_from_clock(5), 2.0)  # 40% de 5
    def test_sem_relogio_cai_no_piso(self):
        self.assertEqual(RE.budget_from_clock(None), RE.DEFAULT_BUDGET_FLOOR)
        self.assertEqual(RE.budget_from_clock(0), RE.DEFAULT_BUDGET_FLOOR)
    def test_nunca_passa_do_teto(self):
        self.assertEqual(RE.budget_from_clock(600), RE.DEFAULT_BUDGET_CAP)


class ContratoReScan(unittest.TestCase):
    def test_1_barra_na_primeira(self):
        out, _, _ = _run([_det('ACTION_BAR')], [True])
        self.assertEqual(out, RE.CLICK)

    def test_2_miss_depois_acha(self):
        out, _, det = _run([_det('NONE'), _det('NONE'), _det('ACTION_BAR')], [True])
        self.assertEqual(out, RE.CLICK)
        self.assertEqual(det['state'], 'ACTION_BAR')

    def test_3_nunca_acha_FALHA_com_causa_e_callback(self):
        chamado = {}
        def on_fail(why, det):
            chamado['why'] = why
        out, why, _ = _run([_det('NONE')], [True], on_fail=on_fail)
        self.assertEqual(out, RE.FALHA)
        self.assertEqual(why, 'ABSTAIN_NO_ACTION_UI')
        self.assertEqual(chamado.get('why'), 'ABSTAIN_NO_ACTION_UI')   # FALHA sinaliza (não silenciosa)

    def test_4_fora_da_vez_STOP(self):
        out, _, _ = _run([_det('ACTION_BAR')], [False])
        self.assertEqual(out, RE.STOP)

    def test_5_vez_cai_no_backoff_STOP(self):
        out, _, _ = _run([_det('NONE'), _det('ACTION_BAR')], [True, False])
        self.assertEqual(out, RE.STOP)

    def test_6_vez_cai_no_clique_ABORT(self):
        out, _, _ = _run([_det('ACTION_BAR')], [True, False])
        self.assertEqual(out, RE.ABORT)

    def test_7_painel_para_clique_unico_FALHA(self):
        out, why, _ = _run([_det('BET_PANEL')], [True], action=A.FOLD)
        self.assertEqual(out, RE.FALHA)
        self.assertEqual(why, 'ABSTAIN_PANEL_OPEN_FOR_SINGLE_CLICK')

    def test_8_on_attempt_conta_os_miss(self):
        tentativas = []
        _run([_det('NONE'), _det('NONE'), _det('ACTION_BAR')], [True],
             on_attempt=lambda i, why, det: tentativas.append(i))
        self.assertEqual(tentativas, [0, 1])    # dois miss antes do acerto

    def test_9_budget_curto_esgota_e_FALHA(self):
        # budget 0.1s < 1º backoff 0.15s: 1ª leitura NONE -> estourou -> FALHA (sem clicar errado)
        out, _, _ = _run([_det('NONE')], [True], budget_s=0.1)
        self.assertEqual(out, RE.FALHA)

    def test_metrica_cabeca_sem_abstain_silencioso(self):
        casos = [
            ([_det('ACTION_BAR')], [True]),
            ([_det('NONE'), _det('ACTION_BAR')], [True]),
            ([_det('NONE')], [True]),
            ([_det('ACTION_BAR')], [False]),
            ([_det('NONE'), _det('ACTION_BAR')], [True, False]),
            ([_det('ACTION_BAR')], [True, False]),
        ]
        for states, turns in casos:
            out, _, _ = _run(states, turns)
            self.assertIn(out, (RE.CLICK, RE.FALHA, RE.STOP, RE.ABORT))


if __name__ == '__main__':
    unittest.main(verbosity=2)
