"""ADAPTER do motor SQUEEZE para o auditor de replay GENÉRICO (`replay_auditor.py`).
O núcleo do auditor é idêntico entre as 7 famílias; só este adapter é específico do squeeze.
Expõe: NAME, ACTIONS, sampler, fidelity_cells(), convergence_nodes(), ledger_entries()."""
from __future__ import annotations

import json
import os

import squeeze_policy as sq
import replay_auditor as ra

NAME = 'squeeze'
ACTIONS = sq._COLS                       # ('fold','call','sized','all_in')

# base do guia (S0) — worktree da S0 ou já mergeada no repo.
_GUIA_CANDIDATES = (
    r"C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json",
    os.path.join(os.path.dirname(__file__), "guia_base", "tabelas_solver.json"),
    os.path.join(os.path.dirname(__file__), "..", "wt-guia-base", "guia_base",
                 "tabelas_solver.json"),
)
_FIELD_MAP = (  # (coluna do guia, campo da MOTHER_TABLE)
    ('fold', 'fold'), ('call', 'call'), ('squeeze_freq', 'sized'),
    ('all-in', 'all_in'), ('squeeze_size', 'tree'),
)


def sampler(dist, seed):
    acao, _rec = sq.sample_action(dist, seed=seed)
    return acao


def _find_guia(path=None):
    for p in ((path,) if path else _GUIA_CANDIDATES):
        if p and os.path.isfile(p):
            return p
    return None


def _num(s):
    s = (s or '').strip().replace('%', '').replace('bb', '').replace(',', '.').strip()
    if s in ('', '\ufffd', '—', '-'):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def parse_spot_label(label):
    """'CO abre, BTN paga -> BB' -> ('CO','BTN','BB')."""
    left, hero = label.split('->')
    opener = left.split(' abre')[0].strip()
    caller = left.split(',')[1].split(' paga')[0].strip()
    return (opener, caller, hero.strip())


def load_guia_cap15(path=None):
    p = _find_guia(path)
    if not p:
        return None
    t = json.load(open(p, encoding='utf-8'))
    tbl = t['cap15_squeeze']['solver_preflop_frequencia_de_cada_acao_de_quem_pode_dar_squeeze']
    idx = {c: i for i, c in enumerate(tbl['colunas'])}
    out = {}
    for row in tbl['linhas']:
        spot = parse_spot_label(row[idx['spot']])
        stack = int(_num(row[idx['stack']]))
        rec = {}
        for gcol, _f in _FIELD_MAP:
            v = _num(row[idx[gcol]])
            rec[gcol] = v if gcol == 'squeeze_size' else v / 100.0   # % -> fração; size em bb
        out.setdefault(spot, {})[stack] = rec
    return out


def fidelity_cells():
    """Pareia cada célula da MOTHER_TABLE com a base do guia (S0). base=None se não achou."""
    guia = load_guia_cap15()
    for spot, stacks in sq.MOTHER_TABLE.items():
        for stack, cell in stacks.items():
            g = (guia or {}).get(spot, {}).get(stack) if guia else None
            for gcol, field in _FIELD_MAP:
                yield dict(id=f"{spot}/{stack}bb/{field}", ours=float(cell[field]),
                           base=(None if g is None else float(g[gcol])))


def convergence_nodes():
    for spot, stacks in sq.MOTHER_TABLE.items():
        for stack in stacks:
            dist = sq.interpolate_distribution(spot, stack)
            yield dict(id=f"{spot}/{stack}bb",
                       dist=sq._normalize({k: dist.get(k, 0.0) for k in ACTIONS}))


def ledger_entries():
    """Exercita os caminhos de magnitude PENDENTE-S0 (overlay bot/maníaco + ICM com blefe) e
    devolve o que foi logado — reconstruível p/ a calibração S0 (critério 3)."""
    sq.OVERLAY_EFFECT_LOG.clear()
    bluff = dict(fold=0.70, call=0.0, sized=0.10, all_in=0.20)
    for spot, stacks in sq.MOTHER_TABLE.items():
        for prof in (sq.PROFILE_BOT, sq.PROFILE_MANIAC):
            sq.apply_squeeze_overlay(bluff, opener_profile=prof,
                                     caller_profile=sq.PROFILE_REG, combo='A4s')
    sq.apply_icm_discount(bluff, 0.5, combo_is_bluff=True)
    return list(sq.OVERLAY_EFFECT_LOG)


if __name__ == '__main__':
    print(ra.format_report(ra.run(__import__(__name__))))
