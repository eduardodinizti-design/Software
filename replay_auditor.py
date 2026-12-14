"""AUDITOR DE REPLAY — squeeze (passo S1, pré-requisito de qualquer arme).

OFFLINE / STANDALONE / SOMBRA: não toca o cérebro vivo nem arma nada. Faz dois tipos de
auditoria sobre o motor `squeeze_policy`:

  (A) FIDELIDADE DE FONTE — compara a tabela-mãe `MOTHER_TABLE` (transcrita da spec da Camille)
      contra a base do guia extraída INDEPENDENTEMENTE do PDF pela S0
      (`guia_base/tabelas_solver.json` :: cap15_squeeze). Se baterem célula a célula, é prova
      dupla (duas rotas independentes -> os mesmos números) de que a transcrição é fiel.
      Qualquer divergência é uma DISCREPÂNCIA real a reportar (nunca "corrigir" sozinho).

  (B) CONVERGÊNCIA DO AMOSTRADOR — frequência REALIZADA × frequência da POLÍTICA (doutrina §8.3):
      sorteia N vezes por (spot × stack) e confere que a frequência empírica converge para a
      distribuição da política dentro de uma tolerância. É o critério de aceite por volume.

Uso: `python replay_auditor.py` imprime o laudo. `audit_all()` devolve o dicionário do laudo
(consumido pelo teste e pelo relatório). O caminho da base do guia é procurado em alguns
lugares; passe `guia_path=` para fixar.
"""
from __future__ import annotations

import json
import os

import squeeze_policy as sq

# Onde a base do guia (S0) pode estar — worktree da S0 ou já mergeada no repo.
_GUIA_CANDIDATES = (
    r"C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json",
    os.path.join(os.path.dirname(__file__), "guia_base", "tabelas_solver.json"),
    os.path.join(os.path.dirname(__file__), "..", "wt-guia-base", "guia_base",
                 "tabelas_solver.json"),
)

# rótulo do guia ("X abre, Y paga -> Z") -> chave do spot da MOTHER_TABLE.
_FIELD_MAP = (  # (coluna do guia, campo da MOTHER_TABLE)
    ('fold', 'fold'), ('call', 'call'), ('squeeze_freq', 'sized'),
    ('all-in', 'all_in'), ('squeeze_size', 'tree'),
)


def find_guia(guia_path=None):
    for p in ((guia_path,) if guia_path else _GUIA_CANDIDATES):
        if p and os.path.isfile(p):
            return p
    return None


def _num(s):
    """'23%' -> 0.23 ; '3,0%' -> 0.030 ; '6,8bb' -> 6.8 ; '—'/'\\ufffd'/'' -> 0.0."""
    s = (s or '').strip().replace('%', '').replace('bb', '').replace(',', '.').strip()
    if s in ('', '\ufffd', '—', '-'):
        return 0.0
    try:
        v = float(s)
    except ValueError:
        return 0.0
    return v


def parse_spot_label(label):
    """'CO abre, BTN paga -> BB' -> ('CO','BTN','BB')."""
    left, hero = label.split('->')
    opener = left.split(' abre')[0].strip()
    caller = left.split(',')[1].split(' paga')[0].strip()
    return (opener, caller, hero.strip())


def load_guia_cap15(guia_path=None):
    """Lê a tabela cap15 (solver pré-flop) da base da S0 -> {spot: {stack: {campos}}}.
    Percentuais já convertidos p/ fração; '—' vira 0.0. None se a base não for encontrada."""
    path = find_guia(guia_path)
    if not path:
        return None
    t = json.load(open(path, encoding='utf-8'))
    tbl = t['cap15_squeeze']['solver_preflop_frequencia_de_cada_acao_de_quem_pode_dar_squeeze']
    cols = tbl['colunas']
    idx = {c: i for i, c in enumerate(cols)}
    out = {}
    for row in tbl['linhas']:
        spot = parse_spot_label(row[idx['spot']])
        stack = int(_num(row[idx['stack']]))     # '20bb' -> 20
        rec = {}
        for gcol, _field in _FIELD_MAP:
            v = _num(row[idx[gcol]])
            # colunas de frequência vêm em % (35,0 = 35%) -> fração; 'squeeze_size' é bb (sem /100).
            rec[gcol] = v if gcol == 'squeeze_size' else v / 100.0
        out.setdefault(spot, {})[stack] = rec
    return out


def audit_source_fidelity(guia=None, *, tol=5e-4, guia_path=None):
    """Compara MOTHER_TABLE × base do guia (S0). Devolve dict com 'checked', 'mismatches'
    (lista de discrepâncias) e 'available' (False se a base não foi encontrada)."""
    guia = guia if guia is not None else load_guia_cap15(guia_path)
    if guia is None:
        return dict(available=False, checked=0, mismatches=[])
    checked, mism = 0, []
    for spot, stacks in sq.MOTHER_TABLE.items():
        for stack, cell in stacks.items():
            g = guia.get(spot, {}).get(stack)
            if g is None:
                mism.append(dict(spot=spot, stack=stack, field='<linha ausente na base>'))
                continue
            for gcol, field in _FIELD_MAP:
                ours = float(cell[field])
                theirs = float(g[gcol])
                checked += 1
                if abs(ours - theirs) > tol:
                    mism.append(dict(spot=spot, stack=stack, field=field,
                                     ours=ours, guia=theirs, delta=round(ours - theirs, 6)))
    return dict(available=True, checked=checked, mismatches=mism, source=find_guia(guia_path))


def audit_sampler_convergence(*, n=30000, tol=0.02):
    """Frequência REALIZADA × POLÍTICA (§8.3) por spot×stack. Devolve a pior diferença e a lista
    dos que passam/estouram a tolerância."""
    worst = 0.0
    rows = []
    for spot, stacks in sq.MOTHER_TABLE.items():
        for stack in stacks:
            dist = sq.interpolate_distribution(spot, stack)
            dist = sq._normalize({k: dist.get(k, 0.0) for k in sq._COLS})
            tally = {k: 0 for k in sq._COLS}
            for seed in range(n):
                acao, _rec = sq.sample_action(dist, seed=seed)
                tally[acao] += 1
            realized = {k: tally[k] / n for k in sq._COLS}
            dmax = max(abs(realized[k] - dist[k]) for k in sq._COLS)
            worst = max(worst, dmax)
            rows.append(dict(spot=spot, stack=stack, max_delta=round(dmax, 4),
                             ok=dmax <= tol))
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
    out.append("== FIDELIDADE DE FONTE (MOTHER_TABLE × base do guia S0, cap.15) ==")
    if not f['available']:
        out.append("  base do guia NÃO encontrada — auditoria de fidelidade PULADA.")
    else:
        out.append(f"  fonte: {f['source']}")
        out.append(f"  células conferidas: {f['checked']} | discrepâncias: {len(f['mismatches'])}")
        for m in f['mismatches']:
            out.append(f"  ! {m}")
        if not f['mismatches']:
            out.append("  -> TODAS as células batem (prova dupla: spec == extração do PDF).")
    c = report['convergence']
    out.append(f"== CONVERGÊNCIA DO AMOSTRADOR (n={c['n']}, tol={c['tol']}) ==")
    out.append(f"  pior |realizada - política|: {c['worst']} | todos ok: {c['all_ok']}")
    return "\n".join(out)


if __name__ == '__main__':
    print(_fmt(audit_all()))
