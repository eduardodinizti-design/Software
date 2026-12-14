"""ADAPTER do motor TURN/RIVER para o auditor de replay GENÉRICO (`replay_auditor.py`).
O núcleo do auditor é IDÊNTICO entre as 7 famílias (byte-a-byte); só este adapter é específico.
Expõe: NAME, ACTIONS, sampler, fidelity_cells(), convergence_nodes(), ledger_entries().

FIDELIDADE: turn/river é majoritariamente CONSTRUÇÃO; o que é escalar e auditável contra solver
são os números do cap.1 do guia (matemática de cada size + SPR por stack). São 21 escalares com
contraparte (equity_to_call, mdf nos 9 sizes + 3 bandas de SPR -> papel do TP); o resto é
construção -> base=None (listado em CONSTRUCAO_SEM_CONTRAPARTE, preservado do laudo S1).

NOTA DE PRECISÃO (tolerância): o núcleo canônico declara FIDELITY_TOL=5e-4 e NÃO é afrouxado. O
guia publica em %INTEIRO (precisão da fonte = 0,01). As fórmulas b/(1+2b) e 1/(1+b) são contínuas
e batem com o guia a menos do arredondamento (~0,005). Para refletir a precisão REAL da fonte sem
mexer no tol global, a comparação é feita com o valor do motor JÁ ARREDONDADO ao mesmo nº de casas
do guia (2 casas / %inteiro) DENTRO do fidelity_cells. Assim a célula bate exatamente (delta 0)
quando o motor concorda com o guia na precisão em que o guia foi publicado.
"""
from __future__ import annotations

import json
import os
import re

import turn_river_lines as trl
import replay_auditor as ra

NAME = 'turn_river'
ACTIONS = trl.LINE_ACTIONS               # ('fold','check','call','bet_small','bet_big','raise','all_in')

# base do guia (S0) — worktree da S0 ou já mergeada no repo.
_GUIA_CANDIDATES = (
    r"C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json",
    os.path.join(os.path.dirname(__file__), "guia_base", "tabelas_solver.json"),
    os.path.join(os.path.dirname(__file__), "..", "wt-guia-base", "guia_base",
                 "tabelas_solver.json"),
)

# casas decimais da fonte (guia publica em %inteiro = 0,01 de fração).
_GUIA_DECIMALS = 2

# papel do TP por banda de SPR (os limiares da §6 que os números do guia devem respeitar):
# <=4 jam ; <=7 dois grandes ; >=13 catcher. Mapeamento p/ código inteiro (célula numérica).
_ROLE_CODE = {'value_jam': 3, 'value_two_big': 2, 'marginal': 1, 'catcher': 0}
# papel esperado por stack do guia (narrativa do cap.1 1.3).
_EXPECTED_SPR_ROLE = {'20-25bb': 'value_jam', '40bb': 'value_two_big', '100bb': 'catcher'}

# escalares SEM contraparte de solver (construção) — preservados do laudo S1.
CONSTRUCAO_SEM_CONTRAPARTE = (
    'TREE_LIMIT_DISCOUNT (0,5 — sem âncora; PENDENTE-S0)',
    'fatias das linhas §1–§7 (float/bet-vs-missed/probe/delayed/bet-check-bet/barril/river)',
    '_CATCH_CALL por tier (ordenação ratificada; valores construção sob teto MDF)',
    'magnitudes de overlay §9 (widen/shrink/accelerate/expand) e rampa de ICM §10 (neutras+log)',
    'banda 7<SPR<13 do TP (marginal — interpolação; sem stack de contraparte no guia)',
)


def sampler(dist, seed):
    acao, _rec = trl.sample_action(dist, seed=seed)
    return acao


def _find_guia(path=None):
    for p in ((path,) if path else _GUIA_CANDIDATES):
        if p and os.path.isfile(p):
            return p
    return None


def _num(s):
    """'20%' -> 20.0 ; '~6,5bb' -> 6.5 ; '' -> None. NÃO divide por 100."""
    s = (s or '').strip().replace('%', '').replace('bb', '').replace('~', '').replace(',', '.')
    s = s.strip()
    try:
        return float(s)
    except ValueError:
        return None


def _nums(s):
    """Todos os floats de uma string ('~3,5-4' -> [3.5, 4.0]; '~14' -> [14.0])."""
    txt = (s or '').replace(',', '.')
    return [float(x) for x in re.findall(r'\d+(?:\.\d+)?', txt)]


def load_guia_cap1(path=None):
    """Lê `cap1_fundamentos` da base da S0. Devolve dict:
      {'size_math': {bet_pct(%): {'mdf': frac, 'equity': frac}}, 'spr': [{stack, spr_lo, spr_hi}]}.
    Percentuais já em fração (/100). None se a base não for encontrada."""
    p = _find_guia(path)
    if not p:
        return None
    t = json.load(open(p, encoding='utf-8'))
    c1 = t['cap1_fundamentos']
    sm = c1['1.2_matematica_de_cada_size']
    sc = {c: i for i, c in enumerate(sm['colunas'])}
    size_math = {}
    for row in sm['linhas']:
        bet = _num(row[sc['aposta_pct_do_pote']])
        if bet is None:
            continue
        size_math[bet] = dict(
            mdf=(_num(row[sc['defesa_minima_MDF']]) or 0.0) / 100.0,
            equity=(_num(row[sc['equity_para_pagar']]) or 0.0) / 100.0,
        )
    sp = c1['1.3_SPR_por_stack_em_pote_de_open_e_call']
    pc = {c: i for i, c in enumerate(sp['colunas'])}
    spr = []
    for row in sp['linhas']:
        vals = _nums(row[pc['SPR']])
        if not vals:
            continue
        spr.append(dict(stack=row[pc['stack_efetivo']].strip(),
                        spr_lo=min(vals), spr_hi=max(vals)))
    return dict(size_math=size_math, spr=spr)


def fidelity_cells():
    """21 escalares do cap.1 com contraparte de solver + os de construção (base=None).
    Para os de size_math a comparação é com o valor do motor ARREDONDADO à precisão do guia
    (%inteiro), para não afrouxar o tol global (ver NOTA DE PRECISÃO no cabeçalho)."""
    guia = load_guia_cap1()
    sm = (guia or {}).get('size_math', {})
    spr = (guia or {}).get('spr', [])

    # (A.1) matemática de cada size: equity_to_call e mdf, por %pote
    for bet in sorted(sm) if sm else []:
        g = sm[bet]
        yield dict(id=f"size/{bet:.0f}%/equity",
                   ours=round(float(trl.equity_to_call(bet)), _GUIA_DECIMALS),
                   base=float(g['equity']))
        yield dict(id=f"size/{bet:.0f}%/mdf",
                   ours=round(float(trl.mdf(bet)), _GUIA_DECIMALS),
                   base=float(g['mdf']))
    if not sm:                                   # base ausente -> tudo sem contraparte
        for bet in (25, 33, 50, 66, 75, 100, 125, 150, 200):
            for field in ('equity', 'mdf'):
                yield dict(id=f"size/{bet}%/{field}", ours=None, base=None)

    # (A.2) SPR por stack -> papel do TP (célula numérica: código do papel). Uma por banda.
    if spr:
        for s in spr:
            expected = _EXPECTED_SPR_ROLE.get(s['stack'])
            if expected is None:
                continue
            role_lo = trl.tp_barrel_role(s['spr_lo'])
            role_hi = trl.tp_barrel_role(s['spr_hi'])
            # banda consistente (não cruza limiar) -> código do papel; senão força discrepância.
            ours = _ROLE_CODE[role_hi] if role_lo == role_hi else -99
            yield dict(id=f"spr/{s['stack']}/tp_role",
                       ours=ours, base=_ROLE_CODE[expected])
    else:
        for stack in _EXPECTED_SPR_ROLE:
            yield dict(id=f"spr/{stack}/tp_role", ours=None, base=None)

    # (resto) construção — sem contraparte de solver (base=None, preservado do laudo S1)
    for i, nome in enumerate(CONSTRUCAO_SEM_CONTRAPARTE):
        yield dict(id=f"construcao/{i}", ours=None, base=None, note=nome)


def convergence_nodes():
    """Nós AMOSTRÁVEIS das linhas §1–§8 (argumentos representativos por §)."""
    nodes = [
        ('float_flop/ip_ideal', trl.float_flop(True, board_high=True, board_dry=True,
                                               has_overcard=True)),
        ('float_turn_check/air', trl.float_turn_check('air')),
        ('float_turn_barrel/draw', trl.float_turn_barrel('draw')),
        ('float_turn_check_raise/value', trl.float_turn_check_raise('value')),
        ('bet_vs_missed/air', trl.bet_vs_missed_cbet('air')),
        ('bet_vs_missed_resp/call_thin', trl.bet_vs_missed_response('call', 'thin_value')),
        ('probe_turn/draw_good', trl.probe_turn('draw', good_turn=True)),
        ('probe_resp/raise_value', trl.probe_response('raise', 'value')),
        ('delayed_cbet/thin', trl.delayed_cbet_turn('thin_value')),
        ('delayed_resp/call_value', trl.delayed_cbet_response('call', 'value')),
        ('bet_check_bet_turn/thin', trl.bet_check_bet_turn('thin_value')),
        ('bet_check_bet_river/check_thin', trl.bet_check_bet_river('check', 'thin_value')),
        ('three_barrel_value/spr4_value', trl.three_barrel_value(4, 'value')),
        ('three_barrel_value/spr6_value', trl.three_barrel_value(6, 'value')),
        ('three_barrel_bluff/blocker', trl.three_barrel_bluff(has_blocker=True,
                                                             villain_is_caller=False)),
        ('three_barrel_vs_raise/strong', trl.three_barrel_vs_raise('strong', 10)),
        ('river_value/value', trl.river_value('value')),
        ('river_value/thin_cap', trl.river_value('thin_value', villain_showed_cap=True)),
        ('river_bluff/gated', trl.river_bluff(no_showdown=True, has_failed_draw_blocker=True)),
        ('bluff_catch/marginal', trl.bluff_catch(66, hand_class='marginal')),
        ('bluff_catch/value', trl.bluff_catch(66, hand_class='value')),
    ]
    for label, dist in nodes:
        yield dict(id=label, dist=trl._normalize(dist))


def ledger_entries():
    """Exercita os caminhos de magnitude PENDENTE-S0 (overlay §9 + rampa de ICM §10) e devolve o
    LOG estruturado — reconstruível p/ a calibração S0 (critério 3). Só as entradas NEUTRAS
    (não-determinísticas): as regras duras não são magnitude a calibrar."""
    log = []
    bluff = {'fold': 0.0, 'check': 0.35, 'bet_big': 0.65, 'bet_small': 0.0,
             'call': 0.0, 'raise': 0.0, 'all_in': 0.0}
    val = trl.river_value('thin_value', villain_showed_cap=False)
    catch = trl.bluff_catch(66, hand_class='marginal')
    # overlay §9 — linhas (nit expande; valor acelera) e defesa (widen/shrink/shrink_to_top/bot)
    trl.apply_line_overlay(bluff, profile=trl.FIELD_NIT, line_kind='bluff', effect_log=log)
    trl.apply_line_overlay(val, profile=trl.FIELD_MANIAC, line_kind='value', effect_log=log)
    trl.apply_catch_overlay(catch, profile=trl.FIELD_STATION, villain_action='bet', effect_log=log)
    trl.apply_catch_overlay(catch, profile=trl.FIELD_STATION, villain_action='raise', effect_log=log)
    trl.apply_catch_overlay(catch, profile=trl.FIELD_NIT, villain_action='bet', effect_log=log)
    trl.apply_catch_overlay(catch, profile=trl.FIELD_BOT, population_confirmed=True, effect_log=log)
    # ICM §10 — rampa (blefe sai / catcher encolhe / valor mantém)
    trl.apply_icm_turn_river(bluff, 0.5, line_kind='bluff', effect_log=log)
    trl.apply_icm_turn_river(catch, 0.5, line_kind='catch', effect_log=log)
    trl.apply_icm_turn_river(val, 0.5, line_kind='value', effect_log=log)
    # só as magnitudes NEUTRAS/PENDENTE-S0 (as determinísticas não são calibráveis)
    return [e for e in log if not e.get('deterministic')]


if __name__ == '__main__':
    print(ra.format_report(ra.run(__import__(__name__))))
