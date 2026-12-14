"""AUDITOR DE REPLAY — c-bet em posição (BTN×BB) (passo S1, pré-requisito de qualquer arme).

OFFLINE / STANDALONE / SOMBRA: não toca o cérebro vivo nem arma nada. Espelha o padrão de
`replay_auditor.py` do squeeze. Faz duas auditorias sobre o motor `cbet_ip_policy`:

  (A) FIDELIDADE DE FONTE — compara a REGRA-MÃE 40bb (CLASS_TABLE_40, 15 classes; e
      TEXTURE_TABLE_40, 6 texturas; cada uma check / aposta_pequena(35%) / aposta_grande(55%))
      contra a TABELA-RESUMO do cap.2 extraída INDEPENDENTEMENTE do PDF pela S0
      (`guia_base/tabelas_solver.json` :: cap2_cbet_em_posicao). Se baterem célula a célula, é
      prova dupla (duas rotas independentes -> os mesmos números) de que a transcrição é fiel.
      Qualquer divergência é uma DISCREPÂNCIA real a REPORTAR (nunca "corrigir" o solver).
      UNIDADE: as frequências do guia vêm em % -> divididas por 100. Célula da regra-mãe sem
      linha na tabela-resumo = 'sem contraparte na tabela' (não é discrepância). Linhas da
      tabela S0 sem classe na regra-mãe (ex.: 'Par baixo + draw', 'Duas pontas') são listadas
      como EXTRAS informativos (a regra-mãe tem 15 classes; a tabela S0 tem 17).

      OBS: a mineração empírica classe×textura (CBET_CELL_EMPIRICAL) veio dos EXEMPLOS do cap.2;
      ESTA auditoria é contra a TABELA-RESUMO do cap.2 — eixos diferentes, de propósito.

  (B) CONVERGÊNCIA DO AMOSTRADOR — frequência REALIZADA × frequência da POLÍTICA (doutrina §8):
      sorteia N vezes por NÓ (classe×stack e textura×stack) e confere que a frequência empírica
      converge para a distribuição da política dentro de uma tolerância (0,02). Critério de
      aceite por volume.

Uso: `python replay_auditor.py` imprime o laudo. `audit_all()` devolve o dicionário do laudo
(consumido pelo teste e pelo relatório). Passe `guia_path=` para fixar a base da S0.
"""
from __future__ import annotations

import json
import os

import cbet_ip_policy as cp

# Onde a base do guia (S0) pode estar — worktree da S0 ou já mergeada no repo.
_GUIA_CANDIDATES = (
    r"C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json",
    os.path.join(os.path.dirname(__file__), "guia_base", "tabelas_solver.json"),
    os.path.join(os.path.dirname(__file__), "..", "wt-guia-base", "guia_base",
                 "tabelas_solver.json"),
)

# rótulo da classe na tabela S0 -> chave canônica da CLASS_TABLE_40.
_CLASS_LABEL_MAP = {
    'Sequencia ou melhor': 'straight_plus',
    'Trinca / set': 'set',
    'Dois pares': 'two_pair',
    'Overpair': 'overpair',
    'Top pair kicker bom': 'tp_good_kicker',
    'Top pair kicker fraco': 'tp_weak_kicker',
    'Par medio + draw': 'mid_pair_draw',
    'Par medio (2o par)': 'mid_pair',
    'Par baixo': 'low_pair',
    'Combo draw': 'combo_draw',
    'Flush draw': 'flush_draw',
    'Gutshot': 'gutshot',
    'A-high sem draw': 'a_high',
    '2 overcards': 'two_overcards',
    'Sem par, sem draw': 'air',
    # 'Par baixo + draw' e 'Duas pontas' não têm classe na regra-mãe (15 classes) -> EXTRAS.
}

# rótulo da textura na tabela S0 -> chave canônica da TEXTURE_TABLE_40.
_TEXTURE_LABEL_MAP = {
    'A-alto': 'a_high',
    'K/Q-alto': 'k_q',
    'J/T-alto': 'j_t',
    'Baixo (9 ou menos)': 'low',
    'Pareado': 'paired',
    'Monotone': 'monotone',
}

# coluna da tabela S0 -> ação da regra-mãe.
_FIELD_MAP = (('check', 'check'), ('aposta_pequena', 'small'), ('aposta_grande', 'big'))


def find_guia(guia_path=None):
    for p in ((guia_path,) if guia_path else _GUIA_CANDIDATES):
        if p and os.path.isfile(p):
            return p
    return None


def _pct(s):
    """'35%' -> 0.35 ; '3,0%' -> 0.030 ; '' / None / '—' -> 0.0."""
    s = ('' if s is None else str(s)).strip().replace('%', '').replace(',', '.').strip()
    if s in ('', '\ufffd', '—', '-'):
        return 0.0
    try:
        return float(s) / 100.0
    except ValueError:
        return 0.0


def load_guia_cap2(guia_path=None):
    """Lê a tabela-resumo do cap.2 da base da S0. Devolve dict:
        {'classe': {canon: {check,small,big}}, 'textura': {canon: {...}},
         'classe_extra': [labels sem contraparte na regra-mãe]} ou None se a base não existir.
    Percentuais já convertidos p/ fração."""
    path = find_guia(guia_path)
    if not path:
        return None
    t = json.load(open(path, encoding='utf-8'))
    cap2 = t['cap2_cbet_em_posicao']

    def _rows(subkey):
        tbl = cap2[subkey]
        cols = {c: i for i, c in enumerate(tbl['colunas'])}
        return tbl['linhas'], cols

    out = dict(classe={}, textura={}, classe_extra=[])
    rows, cols = _rows('40bb_cbet_BTN_por_classe')
    for row in rows:
        label = row[cols['sua_mao']]
        canon = _CLASS_LABEL_MAP.get(label)
        if canon is None:
            out['classe_extra'].append(label)
            continue
        out['classe'][canon] = {field: _pct(row[cols[gcol]]) for gcol, field in _FIELD_MAP}
    rows, cols = _rows('40bb_cbet_BTN_por_textura')
    for row in rows:
        label = row[cols['flop']]
        canon = _TEXTURE_LABEL_MAP.get(label)
        if canon is None:
            continue
        out['textura'][canon] = {field: _pct(row[cols[gcol]]) for gcol, field in _FIELD_MAP}
    return out


def audit_source_fidelity(guia=None, *, tol=5e-4, guia_path=None):
    """Compara a REGRA-MÃE 40bb (classe + textura) × tabela-resumo do cap.2 (S0). Devolve dict
    com 'available', 'checked', 'mismatches', 'no_counterpart' (células da regra-mãe sem linha
    na tabela) e 'guia_extra' (linhas da tabela S0 sem classe na regra-mãe). Nunca corrige."""
    guia = guia if guia is not None else load_guia_cap2(guia_path)
    if guia is None:
        return dict(available=False, checked=0, mismatches=[], no_counterpart=[], guia_extra=[])
    checked, mism, no_cp = 0, [], []
    for axis, mother in (('classe', cp.CLASS_TABLE_40), ('textura', cp.TEXTURE_TABLE_40)):
        for key, cell in mother.items():
            g = guia[axis].get(key)
            if g is None:
                no_cp.append(dict(axis=axis, key=key))   # sem contraparte na tabela
                continue
            for _gcol, field in _FIELD_MAP:
                ours = float(cell[field])
                theirs = float(g[field])
                checked += 1
                if abs(ours - theirs) > tol:
                    mism.append(dict(axis=axis, key=key, field=field, ours=ours,
                                     guia=theirs, delta=round(ours - theirs, 6)))
    return dict(available=True, checked=checked, mismatches=mism, no_counterpart=no_cp,
                guia_extra=list(guia.get('classe_extra', [])), source=find_guia(guia_path))


def audit_sampler_convergence(*, n=30000, tol=0.02):
    """Frequência REALIZADA × POLÍTICA por NÓ (classe×stack e textura×stack). Devolve a pior
    diferença e a lista por nó (passa/estoura a tolerância)."""
    worst = 0.0
    rows = []
    stacks = (25, 40, 100)

    def _run(node_kind, key, dist):
        nonlocal worst
        norm = cp._normalize(dist)
        tally = {k: 0 for k in cp._ACTIONS}
        for seed in range(n):
            acao, _rec = cp.sample_action(norm, seed=seed)
            tally[acao] += 1
        realized = {k: tally[k] / n for k in cp._ACTIONS}
        dmax = max(abs(realized[k] - norm[k]) for k in cp._ACTIONS)
        worst = max(worst, dmax)
        rows.append(dict(node=node_kind, key=key, max_delta=round(dmax, 4), ok=dmax <= tol))

    for cls in cp.CLASS_TABLE_40:
        for s in stacks:
            _run('classe', (cls, s), cp.class_distribution(cls, s))
    for tx in cp.TEXTURE_TABLE_40:
        for s in stacks:
            _run('textura', (tx, s), cp.texture_distribution(tx, s))
    return dict(n=n, tol=tol, worst=round(worst, 4), rows=rows,
                all_ok=all(r['ok'] for r in rows), nodes=len(rows))


def audit_all(*, guia_path=None, sampler_n=30000):
    return dict(
        fidelity=audit_source_fidelity(guia_path=guia_path),
        convergence=audit_sampler_convergence(n=sampler_n),
    )


def _fmt(report):
    out = []
    f = report['fidelity']
    out.append("== FIDELIDADE DE FONTE (REGRA-MÃE 40bb × tabela-resumo cap.2 da S0) ==")
    if not f['available']:
        out.append("  base do guia NÃO encontrada — auditoria de fidelidade PULADA.")
    else:
        out.append("  fonte: %s" % f['source'])
        out.append("  células conferidas: %d | discrepâncias: %d | sem contraparte: %d"
                   % (f['checked'], len(f['mismatches']), len(f['no_counterpart'])))
        for m in f['mismatches']:
            out.append("  ! DISCREPÂNCIA %s" % m)
        for nc in f['no_counterpart']:
            out.append("  ~ sem contraparte na tabela: %s" % nc)
        if f['guia_extra']:
            out.append("  (linhas EXTRA na tabela S0 sem classe na regra-mãe: %s)"
                       % ', '.join(f['guia_extra']))
        if not f['mismatches']:
            out.append("  -> TODAS as células batem (prova dupla: transcrição == extração do PDF).")
    c = report['convergence']
    out.append("== CONVERGÊNCIA DO AMOSTRADOR (n=%d, tol=%s, nós=%d) =="
               % (c['n'], c['tol'], c['nodes']))
    out.append("  pior |realizada - política|: %s | todos ok: %s" % (c['worst'], c['all_ok']))
    return "\n".join(out)


if __name__ == '__main__':
    print(_fmt(audit_all()))
