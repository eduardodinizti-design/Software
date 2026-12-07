"""Alimentação VIVA do freio N4 (OP N4 — ARMAÇÃO). Fontes REAIS do dia + fábrica do planner.

Este módulo é a metade que FALTAVA para o freio do N4 (`GrindPlanner.should_stop`) EXISTIR na
produção. Ele NÃO toca no gate (`grade_runner._grind_should_stop`) nem no `grind_planner`: o
gate do N4 continua chamando `planner.should_stop(spent_bb=committed, pnl_bb=0.0)` exatamente
como no DIFF_OP_N4_GRIND_GATE. A ARMAÇÃO entra por um `GrindPlanner` ESPECIALIZADO
(`LivePnlGrindPlanner`) cujo `should_stop` IGNORA o `pnl_bb=0.0` que o gate passa (feed ainda
não cabeado lá) e usa um FEED VIVO de PnL do dia. Assim o STOP-LOSS passa a ARMAR sem alterar
uma linha do gate.

FONTES (reais, já existentes — nada inventado):
  - PnL do dia  : `session_summary.summarize_today(load_rows(log)).profit` — lucro LÍQUIDO
                  realizado do dia (negativo = perda), em R$ play-money (ver schema de
                  `session_summary.py`). Fronteira de dia = data LOCAL (`datetime.now`), a MESMA
                  que `grade_runner._today_str` usa (`time.strftime('%Y-%m-%d')`).
  - Orçamento   : env `NVT_DAILY_BUDGET` (o MESMO já consumido no ponto de clique pelo
                  params_provider -> registrar_armado). Unidade = CUSTO de inscrição (play-money).
  - Stop-loss   : env `NVT_STOP_LOSS` (magnitude POSITIVA da perda diária tolerada; em branco ->
                  None -> ramo stop-loss DESLIGADO). Mesmo padrão de leitura do NVT_DAILY_BUDGET.

PENDÊNCIAS declaradas (ver SPEC_OP_N4_ARMACAO_2026-12-06.md §4):
  1. MOEDA: o jsonl de resultados é compartilhado (Suprema em R$, PPPoker em ppcoin OU em R$ se
     a taxa `ppcoin_to_rs` do Eduardo foi aplicada na gravação). O agregado (room=None) MISTURA
     moeda se houver PPPoker em ppcoin sem a taxa. Por isso `room` é parametrizável: escolha uma
     sala de MOEDA ÚNICA para um PnL honesto. NÃO inventamos taxa de conversão.
  2. LEDGER/ORÇAMENTO: o registrar roda em SUBPROCESSO com `--db ':memory:'` (default do
     `registrar_armado`), então `committed()` de um ledger construído aqui NÃO reflete o gasto
     real até o registrar passar `--db <mesmo arquivo>` (follow-up). Logo a metade ORÇAMENTO do
     `should_stop` fica DORMANT; o freio REAL deste wiring é o STOP-LOSS por PnL.

Puro/testável: todas as fontes são injetáveis (load_rows/summarize_today/pnl_fn).
"""
from __future__ import annotations

import os

from grind_planner import GrindPlanner


def _envf(name):
    """Env numérica não-negativa, ou None quando ausente/ilegível (ausência NUNCA vira zero)."""
    v = os.environ.get(name)
    if v in (None, ""):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f >= 0 else None


def daily_pnl_bb(*, path=None, today=None, room=None, load_rows=None, summarize_today=None):
    """PnL REALIZADO do dia (lucro líquido; negativo = perda), na unidade da fonte
    (session_summary = R$ play-money). Fronteira de dia = data LOCAL (a MESMA do grade_runner).

    BEST-EFFORT: qualquer erro/ausência -> 0.0. "Sem dado" NÃO é perda: nunca dispara o stop-loss
    por engano e nunca levanta (não vira GRIND_GATE_ERRO no gate). `room` filtra por sala de moeda
    única; None = agregado (ver PENDÊNCIA de moeda no cabeçalho)."""
    try:
        import session_summary as _ss
        _load = load_rows or _ss.load_rows
        _sum = summarize_today or _ss.summarize_today
        rows = _load(path) if path is not None else _load()
        summ = _sum(rows, today=today, room=room)
        pnl = getattr(summ, 'profit', 0.0)
        return float(pnl) if isinstance(pnl, (int, float)) and not isinstance(pnl, bool) else 0.0
    except Exception:
        return 0.0


class LivePnlGrindPlanner(GrindPlanner):
    """GrindPlanner cujo `should_stop` IGNORA o `pnl_bb` recebido do gate (hoje fixo 0.0) e usa um
    FEED VIVO de PnL do dia. É o que ARMA o STOP-LOSS sem tocar no gate do N4. `pnl_fn()` (callable
    sem argumentos) devolve o PnL do dia; injetável p/ teste. O ramo ORÇAMENTO herda inalterado de
    GrindPlanner (compara `spent_bb` do gate vs `daily_budget_bb`)."""

    def __init__(self, *, pnl_fn, **kw):
        super().__init__(**kw)
        self._pnl_fn = pnl_fn

    def should_stop(self, *, spent_bb=0.0, pnl_bb=0.0):
        try:
            live = float(self._pnl_fn())
        except Exception:
            live = 0.0
        return super().should_stop(spent_bb=spent_bb, pnl_bb=live)


def build_live_planner(*, metrics_log=None, room=None, today=None,
                       daily_budget_bb=None, stop_loss_bb=None,
                       reg_lead_min=60, max_simultaneous=4, pnl_fn=None):
    """Monta o `LivePnlGrindPlanner` de produção. `daily_budget_bb` default = `NVT_DAILY_BUDGET`;
    `stop_loss_bb` default = `NVT_STOP_LOSS` (ambos ENV do operador; em branco -> None -> aquele
    ramo fica DESLIGADO; NUNCA inventamos limiar). O feed de PnL default lê `session_summary`
    (sala `room`, log `metrics_log`); injetável via `pnl_fn`."""
    budget = daily_budget_bb if daily_budget_bb is not None else _envf('NVT_DAILY_BUDGET')
    sloss = stop_loss_bb if stop_loss_bb is not None else _envf('NVT_STOP_LOSS')
    if pnl_fn is None:
        def pnl_fn():
            return daily_pnl_bb(path=metrics_log, today=today, room=room)
    return LivePnlGrindPlanner(pnl_fn=pnl_fn, daily_budget_bb=budget, stop_loss_bb=sloss,
                               reg_lead_min=reg_lead_min, max_simultaneous=max_simultaneous)


def build_ledger(db_path):
    """RegistrationLedger PERSISTENTE em `db_path` (arquivo). PENDÊNCIA (ver cabeçalho/§4): o
    registrar de produção roda em SUBPROCESSO com `--db ':memory:'`, então `committed()` daqui
    ainda NÃO reflete o gasto real até o registrar passar `--db <db_path>` (follow-up). Mantido
    para o mecanismo ficar wired e a metade ORÇAMENTO entrar como 2ª-rede quando o `--db` for
    cabeado. Em erro devolve None (best-effort; o runner segue com freio só de stop-loss)."""
    try:
        from registration_ledger import RegistrationLedger
        d = os.path.dirname(db_path)
        if d and not os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
        return RegistrationLedger(db_path)
    except Exception:
        return None
