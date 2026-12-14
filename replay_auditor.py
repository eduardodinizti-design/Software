"""AUDITOR DE REPLAY — blind war (passo S1, pré-requisito de qualquer arme).

OFFLINE / STANDALONE / SOMBRA: não toca o cérebro vivo nem arma nada. Faz dois tipos de
auditoria sobre o motor `blindwar_policy`:

  (A) FIDELIDADE DE FONTE — compara as tabelas-mãe SOLVER do blind war (§2 SB abre /
      §3 BB vs limp / §4 SB vs iso), transcritas da spec da Camille, contra a base do guia
      extraída INDEPENDENTEMENTE do PDF pela S0 (`guia_base/tabelas_solver.json` ::
      cap16_blind_war). Se baterem célula a célula, é prova dupla (duas rotas independentes ->
      os mesmos números). Qualquer divergência é uma DISCREPÂNCIA real a REPORTAR (nunca
      "corrigir" sozinho um número de solver).

  (B) CONVERGÊNCIA DO AMOSTRADOR — frequência REALIZADA × frequência da POLÍTICA (doutrina §8):
      sorteia N vezes por (spot × stack) e confere que a frequência empírica converge p/ a
      distribuição da política dentro de uma tolerância. Critério de aceite por volume.

Espelha o padrão de `C:\\NVT_NEXT\\wt-squeeze-v3\\replay_auditor.py` (lido SÓ p/ template).

Uso: `python replay_auditor.py` imprime o laudo. `audit_all()` devolve o dicionário do laudo
(consumido pelo teste e pelo relatório). Passe `guia_path=` p/ fixar a base do guia.

[[nvt-stack-efetivo-blindwar]] [[nvt-cobertura-referencia-autoridade]]
"""
from __future__ import annotations

import json
import os

import blindwar_policy as bw

# Onde a base do guia (S0) pode estar — worktree da S0 ou já mergeada no repo.
_GUIA_CANDIDATES = (
    r"C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json",
    os.path.join(os.path.dirname(__file__), "guia_base", "tabelas_solver.json"),
    os.path.join(os.path.dirname(__file__), "..", "wt-guia-base", "guia_base",
                 "tabelas_solver.json"),
)

# grupo do guia (coluna 'no') -> chave do spot nas tabelas-mãe.
_GROUP_MAP = {
    'SB abre a acao': 'sb_open',
    'BB contra o limp': 'bb_vs_limp',
    'SB contra o isolamento': 'sb_vs_iso',
}
# O guia traz um 4º grupo ('BB contra o raise do SB') que a política NÃO transcreve como tabela
# SOLVER — o §5 roteia essa defesa p/ BB×open (sb_raise_defense). Registrado como observação de
# cobertura, não auditado célula a célula (não há tabela correspondente).
_GROUP_NOT_TRANSCRIBED = 'BB contra o raise do SB'

# ação do guia (coluna 'acao') -> chave do dict da tabela-mãe, por spot.
_ACTION_MAP = {
    'sb_open':    {'Fold': 'fold', 'Limp': 'limp', 'Raise': 'raise', 'All-in': 'all_in'},
    'bb_vs_limp': {'Check': 'check', 'Isola': 'iso', 'All-in': 'all_in'},
    'sb_vs_iso':  {'Limp-fold': 'limp_fold', 'Limp-call': 'limp_call',
                   'Limp-raise': 'limp_raise', 'Limp-shove': 'limp_shove'},
}
_STACKS = (25, 40, 100)


def find_guia(guia_path=None):
    for p in ((guia_path,) if guia_path else _GUIA_CANDIDATES):
        if p and os.path.isfile(p):
            return p
    return None


def _num(s):
    """'60%' -> 0.60 ; '1%' -> 0.01 ; '—'/'\\ufffd'/'' -> 0.0 (frequência, já em fração).
    ATENÇÃO À UNIDADE (instrução S1): as colunas de frequência do guia vêm em % -> /100."""
    s = (s or '').strip().replace('%', '').replace(',', '.').strip()
    if s in ('', '\ufffd', '—', '-'):
        return 0.0
    try:
        return float(s) / 100.0
    except ValueError:
        return 0.0


def load_guia_cap16(guia_path=None):
    """Lê a tabela cap16 (SOLVER SB×BB) da base da S0 -> {spot: {stack: {acao: fração}}}.
    Percentuais convertidos p/ fração; '—'/'\\ufffd' viram 0.0. Ignora o grupo não transcrito.
    None se a base não for encontrada. `extra` guarda o grupo 'BB contra o raise do SB' p/ nota."""
    path = find_guia(guia_path)
    if not path:
        return None
    t = json.load(open(path, encoding='utf-8'))
    tbl = t['cap16_blind_war']['solver_preflop_SB_vs_BB_pct_das_maos']
    cols = tbl['colunas']
    idx = {c: i for i, c in enumerate(cols)}
    out, extra = {}, []
    for row in tbl['linhas']:
        grp = row[idx['no']]
        act = row[idx['acao']]
        if grp == _GROUP_NOT_TRANSCRIBED:
            extra.append(act)
            continue
        spot = _GROUP_MAP.get(grp)
        if spot is None:
            continue
        key = _ACTION_MAP[spot].get(act)
        if key is None:
            continue
        for st in _STACKS:
            v = _num(row[idx['%dbb' % st]])
            out.setdefault(spot, {}).setdefault(st, {})[key] = v
    return dict(tables=out, extra_group=_GROUP_NOT_TRANSCRIBED, extra_actions=extra)


def audit_source_fidelity(*, tol=5e-4, guia_path=None):
    """Compara as tabelas-mãe SOLVER × base do guia (S0, cap16), célula a célula. Devolve dict
    com 'checked', 'mismatches', 'available' (False se a base não foi encontrada) e a nota do
    grupo não transcrito."""
    guia = load_guia_cap16(guia_path)
    if guia is None:
        return dict(available=False, checked=0, mismatches=[])
    gt = guia['tables']
    checked, mism = 0, []
    for spot in ('sb_open', 'bb_vs_limp', 'sb_vs_iso'):
        table, actions = bw.SPOTS[spot]
        for st in _STACKS:
            g = gt.get(spot, {}).get(st, {})
            for key in _ACTION_MAP[spot].values():
                ours = float(table[st].get(key, 0.0))
                theirs = float(g.get(key, 0.0))
                checked += 1
                if abs(ours - theirs) > tol:
                    mism.append(dict(spot=spot, stack=st, field=key, ours=ours,
                                     guia=theirs, delta=round(ours - theirs, 6)))
    return dict(available=True, checked=checked, mismatches=mism, source=find_guia(guia_path),
                not_transcribed=dict(group=guia['extra_group'], actions=guia['extra_actions']))


def audit_sampler_convergence(*, n=30000, tol=0.02):
    """Frequência REALIZADA × POLÍTICA (§8) por spot×stack das tabelas-mãe. Devolve a pior
    diferença e a lista dos que passam/estouram a tolerância."""
    worst = 0.0
    rows = []
    for spot in ('sb_open', 'bb_vs_limp', 'sb_vs_iso'):
        table, actions = bw.SPOTS[spot]
        for st in _STACKS:
            dist = bw._normalize(table[st], actions)
            tally = {k: 0 for k in actions}
            for seed in range(n):
                acao, _rec = bw.sample_action(dist, actions, seed=seed)
                tally[acao] += 1
            realized = {k: tally[k] / n for k in actions}
            dmax = max(abs(realized[k] - dist[k]) for k in actions)
            worst = max(worst, dmax)
            rows.append(dict(spot=spot, stack=st, max_delta=round(dmax, 4), ok=dmax <= tol))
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
    out.append("== FIDELIDADE DE FONTE (tabelas-mãe × base do guia S0, cap.16) ==")
    if not f['available']:
        out.append("  base do guia NÃO encontrada — auditoria de fidelidade PULADA.")
    else:
        out.append("  fonte: %s" % f['source'])
        out.append("  células conferidas: %d | discrepâncias: %d"
                   % (f['checked'], len(f['mismatches'])))
        for m in f['mismatches']:
            out.append("  ! %s" % (m,))
        if not f['mismatches']:
            out.append("  -> TODAS as células batem (prova dupla: spec == extração do PDF).")
        nt = f.get('not_transcribed')
        if nt:
            out.append("  (obs: grupo '%s' do guia %s NÃO é transcrito como tabela — §5 roteia "
                       "à defesa BB×open)" % (nt['group'], nt['actions']))
    c = report['convergence']
    out.append("== CONVERGÊNCIA DO AMOSTRADOR (n=%d, tol=%s) ==" % (c['n'], c['tol']))
    out.append("  pior |realizada - política|: %s | todos ok: %s" % (c['worst'], c['all_ok']))
    return "\n".join(out)


if __name__ == '__main__':
    print(_fmt(audit_all()))
