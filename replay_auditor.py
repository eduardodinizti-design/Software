"""AUDITOR DE REPLAY — linhas de turn/river (passo S1, pré-requisito de qualquer arme).

OFFLINE / STANDALONE / SOMBRA: não toca o cérebro vivo nem arma nada. IMPACTO EM DECISÃO = ZERO.
Espelha `wt-squeeze-v3/replay_auditor.py`. Faz dois tipos de auditoria sobre `turn_river_lines`:

  (A) FIDELIDADE DE FONTE — turn/river é majoritariamente CONSTRUÇÃO / guia-heurístico; o que é
      de fato AUDITÁVEL são os ESCALARES do cap.1 do guia: a MATEMÁTICA de cada size (equity p/
      pagar e MDF por %pote) e o SPR por stack (que ancora os três barris). Comparamos
      `equity_to_call`/`mdf` e `tp_barrel_role` contra a base extraída INDEPENDENTEMENTE do PDF
      pela S0 (`guia_base/tabelas_solver.json` :: cap1_fundamentos). UNIDADE: os números do guia
      vêm em % (string) -> fração (/100). O guia arredonda a %inteiro, então a tolerância de
      fidelidade absorve o arredondamento (`FIDELITY_TOL`); além disso = DISCREPÂNCIA real a
      reportar (nunca "corrigir" sozinho). O que é construção (desconto 0,5 da árvore, fatias
      das linhas, magnitudes de overlay) é listado como "construção — sem contraparte de solver".

  (B) CONVERGÊNCIA DO AMOSTRADOR — por NÓ das distribuições de linha (as amostráveis): frequência
      REALIZADA × frequência da POLÍTICA, dentro de uma tolerância (0,02). Critério de aceite por
      volume do amostrador determinístico.

Uso: `python replay_auditor.py` imprime o laudo. `audit_all()` devolve o dicionário do laudo
(consumido pelo teste e pelo relatório). Passe `guia_path=` para fixar a base do guia.
"""
from __future__ import annotations

import json
import os
import re

import turn_river_lines as trl

# Tolerância da fidelidade: o guia arredonda a %inteiro; o pior resíduo de arredondamento das
# fórmulas b/(1+2b) e 1/(1+b) vs a tabela é ~0,005. Acima disso = divergência real.
FIDELITY_TOL = 0.006

# Onde a base do guia (S0) pode estar — worktree da S0 ou já mergeada no repo.
_GUIA_CANDIDATES = (
    r"C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json",
    os.path.join(os.path.dirname(__file__), "guia_base", "tabelas_solver.json"),
    os.path.join(os.path.dirname(__file__), "..", "wt-guia-base", "guia_base",
                 "tabelas_solver.json"),
)


def find_guia(guia_path=None):
    for p in ((guia_path,) if guia_path else _GUIA_CANDIDATES):
        if p and os.path.isfile(p):
            return p
    return None


def _num(s):
    """'20%' -> 20.0 ; '~6,5bb' -> 6.5 ; '' -> None. NÃO divide por 100 (quem chama decide)."""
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


# ------------------------------------------------------------------------------------
# (A) carga da base do guia — cap1_fundamentos
# ------------------------------------------------------------------------------------
def load_guia_cap1(guia_path=None):
    """Lê `cap1_fundamentos` da base da S0. Devolve dict:
      {'size_math': {bet_pct(float %): {'mdf': frac, 'equity': frac, 'fold_needed': frac}},
       'spr': [ {'stack': label, 'spr_lo': float, 'spr_hi': float}, ... ]}
    Percentuais já convertidos p/ fração (/100). None se a base não for encontrada."""
    path = find_guia(guia_path)
    if not path:
        return None
    t = json.load(open(path, encoding='utf-8'))
    c1 = t['cap1_fundamentos']

    sm = c1['1.2_matematica_de_cada_size']
    scols = {c: i for i, c in enumerate(sm['colunas'])}
    size_math = {}
    for row in sm['linhas']:
        bet = _num(row[scols['aposta_pct_do_pote']])
        if bet is None:
            continue
        size_math[bet] = dict(
            fold_needed=(_num(row[scols['o_blefe_precisa_de_fold_em']]) or 0.0) / 100.0,
            mdf=(_num(row[scols['defesa_minima_MDF']]) or 0.0) / 100.0,
            equity=(_num(row[scols['equity_para_pagar']]) or 0.0) / 100.0,
        )

    spr_tbl = c1['1.3_SPR_por_stack_em_pote_de_open_e_call']
    pcols = {c: i for i, c in enumerate(spr_tbl['colunas'])}
    spr = []
    for row in spr_tbl['linhas']:
        vals = _nums(row[pcols['SPR']])
        if not vals:
            continue
        spr.append(dict(stack=row[pcols['stack_efetivo']].strip(),
                        spr_lo=min(vals), spr_hi=max(vals)))
    return dict(size_math=size_math, spr=spr)


# Papel esperado do TP por banda de SPR do guia (thresholds da spec/§6 que os números do guia
# devem respeitar): <=4 jam ; <=7 dois grandes ; >=13 catcher.
def _expected_tp_role(spr):
    return trl.tp_barrel_role(spr)


# Escalares que NÃO têm contraparte de solver (construção) — listados no laudo p/ honestidade.
CONSTRUCAO_SEM_CONTRAPARTE = (
    'TREE_LIMIT_DISCOUNT (0,5 — sem âncora; PENDENTE-S0)',
    'fatias das linhas §1–§7 (float/bet-vs-missed/probe/delayed/bet-check-bet/barril/river)',
    '_CATCH_CALL por tier (ordenação ratificada; valores construção sob teto MDF)',
    'magnitudes de overlay §9 (widen/shrink/accelerate/expand) e rampa de ICM §10 (neutras+log)',
    'banda 7<SPR<13 do TP (marginal — interpolação; sem stack de contraparte no guia)',
)


def audit_source_fidelity(guia=None, *, tol=FIDELITY_TOL, guia_path=None):
    """Compara os ESCALARES auditáveis (equity_to_call, mdf, tp_barrel_role) × base do guia
    (cap.1). Devolve dict com 'checked', 'mismatches', 'rows' (todas as comparações com delta) e
    'available' (False se a base não foi encontrada)."""
    guia = guia if guia is not None else load_guia_cap1(guia_path)
    if guia is None:
        return dict(available=False, checked=0, mismatches=[], rows=[],
                    construcao=list(CONSTRUCAO_SEM_CONTRAPARTE))
    checked, mism, rows = 0, [], []

    # (A.1) matemática de cada size: equity p/ pagar + MDF
    for bet, g in sorted(guia['size_math'].items()):
        for field, fn in (('equity', trl.equity_to_call), ('mdf', trl.mdf)):
            ours = float(fn(bet))
            theirs = float(g[field])
            delta = ours - theirs
            checked += 1
            ok = abs(delta) <= tol
            rows.append(dict(kind='size_math', bet_pct=bet, field=field, ours=round(ours, 4),
                             guia=round(theirs, 4), delta=round(delta, 4), ok=ok))
            if not ok:
                mism.append(dict(kind='size_math', bet_pct=bet, field=field,
                                 ours=round(ours, 4), guia=round(theirs, 4),
                                 delta=round(delta, 4)))

    # (A.2) SPR por stack -> papel do TP nos três barris (tp_barrel_role deve respeitar a banda)
    for s in guia['spr']:
        role_lo = trl.tp_barrel_role(s['spr_lo'])
        role_hi = trl.tp_barrel_role(s['spr_hi'])
        checked += 1
        # coerência: as pontas do intervalo do guia caem no MESMO papel (banda consistente)
        ok = role_lo == role_hi
        rows.append(dict(kind='spr', stack=s['stack'], spr_lo=s['spr_lo'], spr_hi=s['spr_hi'],
                         role_lo=role_lo, role_hi=role_hi, ok=ok))
        if not ok:
            mism.append(dict(kind='spr', stack=s['stack'], spr_lo=s['spr_lo'],
                             spr_hi=s['spr_hi'], role_lo=role_lo, role_hi=role_hi,
                             note='banda do guia cruza um limiar do tp_barrel_role'))

    worst = max((abs(r.get('delta', 0.0)) for r in rows if 'delta' in r), default=0.0)
    return dict(available=True, checked=checked, mismatches=mism, rows=rows,
                worst_delta=round(worst, 4), tol=tol, source=find_guia(guia_path),
                construcao=list(CONSTRUCAO_SEM_CONTRAPARTE))


# ------------------------------------------------------------------------------------
# (B) convergência do amostrador — por NÓ das distribuições de linha
# ------------------------------------------------------------------------------------
def line_nodes():
    """Lista de (label, dist) com as distribuições AMOSTRÁVEIS das linhas §1–§8. Cobre cada §
    com argumentos representativos. Só distribuições (bluff_catch entra como {call,fold,raise})."""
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
    return nodes


def audit_sampler_convergence(*, n=30000, tol=0.02):
    """Frequência REALIZADA × POLÍTICA por nó de linha. Devolve a pior diferença e as linhas."""
    worst = 0.0
    rows = []
    for label, dist in line_nodes():
        policy = trl._normalize(dist)
        tally = {k: 0 for k in trl.LINE_ACTIONS}
        for seed in range(n):
            acao, _rec = trl.sample_action(dist, seed=seed)
            tally[acao] += 1
        realized = {k: tally[k] / n for k in trl.LINE_ACTIONS}
        dmax = max(abs(realized[k] - policy[k]) for k in trl.LINE_ACTIONS)
        worst = max(worst, dmax)
        rows.append(dict(node=label, max_delta=round(dmax, 4), ok=dmax <= tol))
    return dict(n=n, tol=tol, worst=round(worst, 4), rows=rows,
                all_ok=all(r['ok'] for r in rows))


def audit_all(*, guia_path=None, sampler_n=30000):
    return dict(
        fidelity=audit_source_fidelity(guia_path=guia_path),
        convergence=audit_sampler_convergence(n=sampler_n),
    )


def _fmt(report):
    out = []
    f = report['fidelity']
    out.append("== FIDELIDADE DE FONTE (escalares turn/river × base do guia S0, cap.1) ==")
    if not f['available']:
        out.append("  base do guia NÃO encontrada — auditoria de fidelidade PULADA.")
    else:
        out.append(f"  fonte: {f['source']}")
        out.append(f"  escalares conferidos: {f['checked']} | discrepâncias: {len(f['mismatches'])}"
                   f" | pior delta: {f['worst_delta']} (tol {f['tol']})")
        for r in f['rows']:
            if r['kind'] == 'size_math':
                out.append(f"  - size {r['bet_pct']:>4.0f}% {r['field']:>6}: "
                           f"nosso {r['ours']} vs guia {r['guia']} (Δ {r['delta']}) "
                           f"{'ok' if r['ok'] else 'DIVERGE'}")
            else:
                out.append(f"  - SPR {r['stack']}: [{r['spr_lo']}..{r['spr_hi']}] -> "
                           f"{r['role_lo']}/{r['role_hi']} {'ok' if r['ok'] else 'DIVERGE'}")
        for m in f['mismatches']:
            out.append(f"  ! DISCREPÂNCIA: {m}")
        if not f['mismatches']:
            out.append("  -> todos os escalares auditáveis batem (dentro do arredondamento do guia).")
        out.append("  construção — sem contraparte de solver:")
        for c in f['construcao']:
            out.append(f"    · {c}")
    c = report['convergence']
    out.append(f"== CONVERGÊNCIA DO AMOSTRADOR (n={c['n']}, tol={c['tol']}) ==")
    out.append(f"  nós: {len(c['rows'])} | pior |realizada - política|: {c['worst']} | "
               f"todos ok: {c['all_ok']}")
    for r in c['rows']:
        if not r['ok']:
            out.append(f"  ! {r['node']}: Δ {r['max_delta']}")
    return "\n".join(out)


if __name__ == '__main__':
    import sys
    try:
        sys.stdout.reconfigure(encoding='utf-8')   # o laudo usa Δ/·/× (console cp1252 falha)
    except Exception:
        pass
    print(_fmt(audit_all()))
