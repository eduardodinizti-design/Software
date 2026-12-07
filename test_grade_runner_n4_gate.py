"""N4 — GATE PRÉ-REGISTRO (`GrindPlanner.should_stop`) no runner armado.

Cobre os 8 casos da §5 da SPEC_OP_N4_GRIND_GATE_2026-12-06.md. Tudo OFFLINE/injetado
(store/now/planner/ledger/registrar fakes; nenhum clique, nenhuma janela, nenhum pnl real):

  1. stop => registro DRY (via NORMAL) com reason; registrar NÃO chamado.
  2. stop => registro DRY (via TIME-CHIP, fase REGISTRAR) com reason.
  3. ENTRAR de torneio já inscrito NÃO é bloqueado pelo gate (fase enter segue ARMED).
  4. execution_allowed VENCE: gate pausado -> should_stop NEM é chamado (gate só com eff_armed).
  5. spent_bb vem de RegistrationLedger.committed() (confirmado+pendente); fronteira `>=`.
  6. DORMANT: planner=None -> comportamento inalterado (arma normal).
  7. STOP-LOSS PENDENTE: pnl_bb=0.0 fixo -> ramo STOP_LOSS nunca dispara por este caminho
     (prova que está INERTE, não que funciona).
  8. FALHA FECHADO: committed() levanta -> gate PARA por precaução (DRY).
"""
import os
import tempfile
import unittest
from decimal import Decimal

import grade_runner as R
from grade_store import GradeStore, EM_EXECUCAO, REGISTRADO, PROGRAMADO, MAX_TABLES
from grind_planner import GrindPlanner

DATE = '2026-12-06'


# --------------------------------------------------------------------------- #
# Fakes injetados                                                              #
# --------------------------------------------------------------------------- #
class _Ledger:
    """RegistrationLedger fake: committed() -> (confirmado, pendente, nº) em Decimal."""
    def __init__(self, confirmed=0.0, pending=0.0, raises=False):
        self._c, self._p, self._raises = confirmed, pending, raises

    def committed(self):
        if self._raises:
            raise RuntimeError('ledger down')
        return (Decimal(str(self._c)), Decimal(str(self._p)), 1)


class _SpyPlanner:
    """Planner espião: registra cada chamada a should_stop e devolve um veredito fixo."""
    def __init__(self, stop=False, reason=None):
        self.calls = []
        self._stop, self._reason = stop, reason

    def should_stop(self, *, spent_bb=0.0, pnl_bb=0.0):
        self.calls.append(dict(spent_bb=spent_bb, pnl_bb=pnl_bb))
        return (self._stop, self._reason)


class _PnlSpyPlanner:
    """Planner real de STOP-LOSS, mas espiando o pnl_bb que o runner lhe passa."""
    def __init__(self, stop_loss_bb=50.0):
        self.seen_pnl = []
        self._p = GrindPlanner(stop_loss_bb=stop_loss_bb)

    def should_stop(self, *, spent_bb=0.0, pnl_bb=0.0):
        self.seen_pnl.append(pnl_bb)
        return self._p.should_stop(spent_bb=spent_bb, pnl_bb=pnl_bb)


class _Reg:
    """Registrar fake: grava alvos e devolve um outcome fixo (não clica)."""
    def __init__(self, outcome=EM_EXECUCAO):
        self.calls = []
        self.outcome = outcome

    def __call__(self, alvo):
        self.calls.append(dict(alvo))
        return {'outcome': self.outcome, 'reason': 'fake'}


class _Gate:
    def __init__(self, allowed):
        self._allowed = allowed

    def execution_allowed(self):
        return self._allowed


def _path():
    fd, p = tempfile.mkstemp(suffix='.json')
    os.close(fd)
    return p


def _normal_store(path):
    """Grade com UM torneio NORMAL (não time-chip) às 20:00."""
    s = GradeStore(path=path)
    s.set_window(DATE, '08:00', '23:59')
    tid = s.add(dict(name='NORMAL', platform='PPPoker', date=DATE, time='20:00',
                     buyin=10.0, time_chip=False))
    s.save()
    return tid


def _timechip_store(path, **kw):
    """Grade com UM torneio TIME-CHIP (registro antecipado)."""
    s = GradeStore(path=path)
    s.set_window(DATE, '08:00', '23:59')
    base = dict(name='TC', platform='Suprema', date=DATE, time='20:00', buyin=10.0,
                fee=1.0, time_chip=True, reg_lead_min=15)
    base.update(kw)
    tid = s.add(base)
    s.save()
    return tid


# --------------------------------------------------------------------------- #
# 1) stop => DRY na via NORMAL                                                  #
# --------------------------------------------------------------------------- #
class StopViaNormalTests(unittest.TestCase):
    def test_stop_vira_dry_com_reason_e_nao_registra(self):
        p = _path()
        try:
            tid = _normal_store(p)
            reg = _Reg()
            planner = GrindPlanner(daily_budget_bb=10.0)      # orçamento 10
            ledger = _Ledger(confirmed=10.0, pending=0.0)     # spent 10 >= 10 -> PARA
            logs = []
            res = R.tick_from_path(p, DATE, '20:00', armed=True, registrar=reg,
                                   planner=planner, ledger=ledger, count_tables=lambda: 0,
                                   log=logs.append)
            self.assertEqual(res['action'], 'DRY')
            self.assertEqual(res.get('via'), 'normal')
            self.assertEqual(res.get('grind_stop'), 'ORCAMENTO_DIARIO_ATINGIDO')
            self.assertEqual(reg.calls, [])                   # NÃO registrou
            self.assertEqual(GradeStore.load(p).get(tid)['status'], PROGRAMADO)  # nada marcado
            self.assertTrue(any('GRIND' in m for m in logs))  # motivo logado
        finally:
            os.remove(p)


# --------------------------------------------------------------------------- #
# 2) stop => DRY na via TIME-CHIP (fase REGISTRAR)                              #
# --------------------------------------------------------------------------- #
class StopViaTimechipRegisterTests(unittest.TestCase):
    def test_registro_antecipado_suprimido(self):
        p = _path()
        try:
            tid = _timechip_store(p)                          # reg_eta 19:45
            reg = _Reg()
            planner = GrindPlanner(daily_budget_bb=5.0)
            ledger = _Ledger(confirmed=0.0, pending=8.0)      # spent 8 >= 5 -> PARA
            res = R.tick_from_path(p, DATE, '19:50', armed=True, registrar=reg,
                                   planner=planner, ledger=ledger, count_tables=lambda: 0)
            self.assertEqual(res['action'], 'DRY')
            self.assertEqual(res.get('via'), 'time_chip')
            self.assertEqual(res.get('phase'), 'register')
            self.assertEqual(res.get('grind_stop'), 'ORCAMENTO_DIARIO_ATINGIDO')
            self.assertTrue(str(res.get('reason', '')).startswith('grind-stop:'))
            self.assertEqual(reg.calls, [])
            self.assertEqual(GradeStore.load(p).get(tid)['status'], PROGRAMADO)
        finally:
            os.remove(p)


# --------------------------------------------------------------------------- #
# 3) ENTRAR NÃO é bloqueado pelo gate (torneio já inscrito)                     #
# --------------------------------------------------------------------------- #
class EnterNotBlockedTests(unittest.TestCase):
    def test_entrar_segue_mesmo_com_grind_stop(self):
        s = GradeStore()
        s.set_window(DATE, '08:00', '23:59')
        tid = s.add(dict(name='ENTRAR', platform='Suprema', date=DATE, time='20:00',
                         buyin=10.0, fee=1.0, time_chip=True, entry_time='20:05'))
        s.mark_registered(tid)                                # já inscrito -> fase ENTRAR
        reg = _Reg(outcome='ENTERED')
        # grind_stop setado (via run_timechip_tick direto): a fase ENTRAR deve IGNORÁ-LO.
        res = R.run_timechip_tick(s, DATE, '20:06', armed=True, registrar=reg,
                                  tables_active=0, max_tables=MAX_TABLES, save=False,
                                  grind_stop='ORCAMENTO_DIARIO_ATINGIDO')
        self.assertEqual(res['action'], 'ARMED')              # ENTRAR não é freado
        self.assertEqual(res['phase'], 'enter')
        self.assertEqual(reg.calls[0]['_phase'], 'enter')
        self.assertEqual(s.get(tid)['status'], EM_EXECUCAO)


# --------------------------------------------------------------------------- #
# 4) execution_allowed VENCE: gate só avaliado com eff_armed                    #
# --------------------------------------------------------------------------- #
class ExecutionAllowedWinsTests(unittest.TestCase):
    def test_pausa_nao_chega_a_avaliar_should_stop(self):
        p = _path()
        try:
            tid = _normal_store(p)
            reg = _Reg()
            spy = _SpyPlanner(stop=True, reason='ORCAMENTO_DIARIO_ATINGIDO')
            ledger = _Ledger(confirmed=99.0)
            res = R.tick_from_path(p, DATE, '20:00', armed=True, registrar=reg,
                                   bot_control=_Gate(False),   # PAUSADO
                                   planner=spy, ledger=ledger, count_tables=lambda: 0)
            self.assertEqual(res['action'], 'DRY')             # DRY pela PAUSA (não pelo gate)
            self.assertEqual(spy.calls, [])                    # should_stop NEM foi chamado
            self.assertEqual(reg.calls, [])
            self.assertEqual(GradeStore.load(p).get(tid)['status'], PROGRAMADO)
        finally:
            os.remove(p)


# --------------------------------------------------------------------------- #
# 5) spent_bb vem do ledger.committed() (conf+pend); fronteira `>=`             #
# --------------------------------------------------------------------------- #
class SpentFromLedgerTests(unittest.TestCase):
    def _run(self, confirmed, pending):
        p = _path()
        try:
            _normal_store(p)
            reg = _Reg(outcome=EM_EXECUCAO)
            planner = GrindPlanner(daily_budget_bb=20.0)
            ledger = _Ledger(confirmed=confirmed, pending=pending)
            return R.tick_from_path(p, DATE, '20:00', armed=True, registrar=reg,
                                    planner=planner, ledger=ledger,
                                    count_tables=lambda: 0), reg
        finally:
            os.remove(p)

    def test_abaixo_do_orcamento_registra(self):
        res, reg = self._run(confirmed=15.0, pending=4.0)      # 19.0 < 20 -> segue
        self.assertEqual(res['action'], 'ARMED')
        self.assertEqual(len(reg.calls), 1)

    def test_na_fronteira_para(self):
        res, reg = self._run(confirmed=15.0, pending=5.0)      # 20.0 >= 20 -> PARA
        self.assertEqual(res['action'], 'DRY')
        self.assertEqual(res.get('grind_stop'), 'ORCAMENTO_DIARIO_ATINGIDO')
        self.assertEqual(reg.calls, [])


# --------------------------------------------------------------------------- #
# 6) DORMANT: planner=None -> comportamento inalterado                          #
# --------------------------------------------------------------------------- #
class DormantTests(unittest.TestCase):
    def test_sem_planner_arma_normal(self):
        p = _path()
        try:
            _normal_store(p)
            reg = _Reg(outcome=EM_EXECUCAO)
            res = R.tick_from_path(p, DATE, '20:00', armed=True, registrar=reg,
                                   count_tables=lambda: 0)     # planner/ledger default None
            self.assertEqual(res['action'], 'ARMED')           # gate DORMANT, arma normal
            self.assertEqual(len(reg.calls), 1)
            self.assertNotIn('grind_stop', res)
        finally:
            os.remove(p)


# --------------------------------------------------------------------------- #
# 7) STOP-LOSS PENDENTE: pnl_bb=0.0 fixo -> ramo nunca dispara (INERTE)          #
# --------------------------------------------------------------------------- #
class StopLossPendingTests(unittest.TestCase):
    def test_stop_loss_inerte_por_falta_de_feed(self):
        p = _path()
        try:
            _normal_store(p)
            reg = _Reg(outcome=EM_EXECUCAO)
            spy = _PnlSpyPlanner(stop_loss_bb=50.0)            # SÓ stop-loss (sem orçamento)
            ledger = _Ledger(confirmed=0.0, pending=0.0)
            res = R.tick_from_path(p, DATE, '20:00', armed=True, registrar=reg,
                                   planner=spy, ledger=ledger, count_tables=lambda: 0)
            # O runner SEMPRE passa pnl_bb=0.0 (não há feed de PnL cabeado):
            self.assertEqual(spy.seen_pnl, [0.0])
            # Logo o ramo STOP_LOSS NÃO dispara e o tick arma normalmente:
            self.assertEqual(res['action'], 'ARMED')
            self.assertEqual(len(reg.calls), 1)
            # Prova de que o ramo EXISTE (funcional em isolamento) — só está INERTE por falta
            # de feed: com um pnl_bb negativo real, PARARIA (mas o runner nunca o fornece).
            self.assertEqual(spy._p.should_stop(spent_bb=0.0, pnl_bb=-100.0),
                             (True, 'STOP_LOSS_ATINGIDO'))
        finally:
            os.remove(p)


# --------------------------------------------------------------------------- #
# 8) FALHA FECHADO: committed() levanta -> PARA por precaução                    #
# --------------------------------------------------------------------------- #
class FailClosedTests(unittest.TestCase):
    def test_ledger_quebrado_para_o_registro(self):
        p = _path()
        try:
            tid = _normal_store(p)
            reg = _Reg()
            planner = GrindPlanner(daily_budget_bb=10.0)
            ledger = _Ledger(raises=True)                      # committed() explode
            logs = []
            res = R.tick_from_path(p, DATE, '20:00', armed=True, registrar=reg,
                                   planner=planner, ledger=ledger, count_tables=lambda: 0,
                                   log=logs.append)
            self.assertEqual(res['action'], 'DRY')             # falhou FECHADO
            self.assertEqual(res.get('grind_stop'), 'GRIND_GATE_ERRO')
            self.assertEqual(reg.calls, [])
            self.assertEqual(GradeStore.load(p).get(tid)['status'], PROGRAMADO)
        finally:
            os.remove(p)


if __name__ == '__main__':
    unittest.main()
