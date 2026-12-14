"""AUDITOR DE REPLAY — potes MULTIWAY (passo S1, pré-requisito de qualquer arme).

OFFLINE / STANDALONE / SOMBRA: não toca o cérebro vivo nem arma nada. IMPACTO EM DECISÃO = ZERO.
Audita o motor `multiway_policy` por duas vias:

  (A) FIDELIDADE DE FONTE — ATENÇÃO: o multiway NÃO TEM SOLVER. O guia é HEURÍSTICO (construído
      dos solves HU + ranges HRC + cap.18; NÃO existe solver 3-way). Portanto NÃO há tabela de
      solver para comparar célula a célula — **a fidelidade de solver NÃO SE APLICA** (ver
      `SOLVER_FIDELITY_APPLICABLE = False`). Em lugar dela, o auditor verifica os INVARIANTES
      ESTRUTURAIS do motor sobre o corpus heurístico:
        (1) MONOTONICIDADE dos splits de defesa — classe mais forte + posição melhor pagam
            (continuam) >= classe mais fraca / posição pior, em TODAS as combinações
            classe×posição (exaustivo).
        (2) FAIXAS CONFIRMADAS do opener dentro do intervalo (alto/seco 40-55%, médio 15-30%,
            baixo 10-25% — homolog. Camille 13/12).
        (3) LEI DO BLEFE — blefe puro só vale se o PRODUTO dos folds >= breakeven do size
            (§0), e o overlay de station mata o blefe puro (regra determinística).

  (B) CONVERGÊNCIA DO AMOSTRADOR — frequência REALIZADA × frequência da POLÍTICA, por NÓ/PAPEL:
      sorteia N vezes a distribuição de cada nó (role × rua × classe × textura) e confere que a
      frequência empírica converge para a política dentro da tolerância (0,02). Critério de
      aceite por volume (determinístico por semente).

Uso: `python replay_auditor.py` imprime o laudo. `audit_all()` devolve o dicionário do laudo
(consumido pelo teste e pelo relatório). Puro: nada de I/O obrigatório, nada de rede.
"""
from __future__ import annotations

import multiway_policy as mw

# O multiway é heurístico: NÃO existe solver 3-way. A fidelidade de SOLVER não se aplica — em
# seu lugar auditamos os invariantes estruturais (A1-A3). Este flag é lido pelo laudo/teste.
SOLVER_FIDELITY_APPLICABLE = False
PROVENANCE_NOTE = ("guia multiway HEURÍSTICO (solves HU + HRC + cap.18); SEM solver 3-way -> "
                   "fidelidade de solver NÃO SE APLICA; fidelidade = invariantes estruturais")


# ====================================================================================
# (A) INVARIANTES ESTRUTURAIS (substituem a fidelidade de solver — proveniência heurística)
# ====================================================================================

def audit_monotonicity():
    """(A1) MONOTONICIDADE dos splits de defesa em TODAS as combinações classe×posição.
    Verifica, exaustivamente, que `continuation_freq` não decresce ao subir a força (posição
    fixa) nem ao melhorar a posição (classe fixa), e que no PRODUTO CRUZADO nenhuma
    (classe mais fraca, posição pior) continua mais que uma (mais forte, melhor). Devolve
    dict(combos, checked, pairs_checked, violations, ok)."""
    classes = mw.HAND_STRENGTH_ORDER         # fraca -> forte
    positions = mw.POSITION_ORDER            # pior -> melhor
    violations = []
    checked = 0

    # monotônico em FORÇA, posição fixa
    for pos in positions:
        prev = None
        for hc in classes:
            v = mw.continuation_freq(hc, pos)
            checked += 1
            if not (0.0 <= v <= 1.0):
                violations.append(dict(axis='range', pos=pos, hand=hc, val=v))
            if prev is not None and v + 1e-12 < prev:
                violations.append(dict(axis='strength', pos=pos, at=hc, val=v, prev=prev))
            prev = v

    # monotônico em POSIÇÃO, classe fixa
    for hc in classes:
        prev = None
        for pos in positions:
            v = mw.continuation_freq(hc, pos)
            if prev is not None and v + 1e-12 < prev:
                violations.append(dict(axis='position', hand=hc, at=pos, val=v, prev=prev))
            prev = v

    # PRODUTO CRUZADO exaustivo: (i<=j) e (p1<=p2) => freq(fraca,pior) <= freq(forte,melhor)
    pairs_checked = 0
    for i, hc1 in enumerate(classes):
        for p1, pos1 in enumerate(positions):
            for j, hc2 in enumerate(classes):
                for p2, pos2 in enumerate(positions):
                    if i <= j and p1 <= p2:
                        pairs_checked += 1
                        if mw.continuation_freq(hc1, pos1) > mw.continuation_freq(hc2, pos2) + 1e-12:
                            violations.append(dict(axis='cross', weaker=(hc1, pos1),
                                                   stronger=(hc2, pos2)))

    # confirmação pela via do próprio _defense_split (1-fold segue a ordem de força, por posição)
    for pos in positions:
        conts = [1.0 - mw._defense_split(0.0, hc, can_raise=True, facing_bet=True,
                                         position=pos)['fold'] for hc in classes]
        if conts != sorted(conts):
            violations.append(dict(axis='defense_split', pos=pos, conts=conts))

    return dict(combos=len(classes) * len(positions), checked=checked,
                pairs_checked=pairs_checked, violations=violations, ok=not violations)


def audit_opener_ranges():
    """(A2) FAIXAS CONFIRMADAS do opener dentro do intervalo (homolog. Camille 13/12)."""
    checks = (
        (mw.TEX_HIGH_DRY, 0.40, 0.55),
        (mw.TEX_MEDIUM, 0.15, 0.30),
        (mw.TEX_LOW_CONNECTED, 0.10, 0.25),
    )
    violations = []
    for tex, lo, hi in checks:
        v = float(mw.OPENER_CBET_FREQ[tex])
        if not (lo - 1e-9 <= v <= hi + 1e-9):
            violations.append(dict(tex=tex, val=v, faixa=(lo, hi)))
    return dict(checked=len(checks), violations=violations, ok=not violations)


def audit_bluff_law():
    """(A3) LEI DO BLEFE (§0): blefe puro só se o PRODUTO dos folds >= breakeven do size; e o
    overlay de station mata o blefe puro (determinístico). Varre uma grade folds×size."""
    folds = (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8)
    sizes = (0.33, 0.5, 0.66, 0.75, 1.0)
    violations = []
    checked = 0
    for f1 in folds:
        for f2 in folds:
            for s in sizes:
                checked += 1
                viavel, jf, be = mw.pure_bluff_viable([f1, f2], s)
                if viavel != (jf >= be):
                    violations.append(dict(rule='viable==(jf>=be)', folds=(f1, f2), size=s))
                if abs(be - s / (s + 1.0)) > 1e-9:
                    violations.append(dict(rule='breakeven=s/(s+1)', size=s, be=be))
                if abs(jf - f1 * f2) > 1e-9:
                    violations.append(dict(rule='joint_fold=produto', folds=(f1, f2), jf=jf))

    # overlay de station mata o blefe puro (regra determinística do motor)
    base = {'fold': 0.0, 'check': 0.5, 'call': 0.0, 'bet': 0.5, 'raise': 0.0}
    d, _ = mw.apply_field_overlay(base, [mw.PROFILE_STATION], combo_is_bluff=True)
    station_kills = (d['bet'] == 0.0 and d['raise'] == 0.0)
    if not station_kills:
        violations.append(dict(rule='station_mata_blefe_puro'))

    return dict(checked=checked, station_kills_pure_bluff=station_kills,
                violations=violations, ok=not violations)


def audit_structural_invariants():
    """(A) Fidelidade = INVARIANTES ESTRUTURAIS (solver NÃO SE APLICA). Agrega A1-A3."""
    mono = audit_monotonicity()
    ranges = audit_opener_ranges()
    bluff = audit_bluff_law()
    return dict(
        solver_fidelity_applicable=SOLVER_FIDELITY_APPLICABLE,
        provenance=PROVENANCE_NOTE,
        monotonicity=mono,
        opener_ranges=ranges,
        bluff_law=bluff,
        ok=(mono['ok'] and ranges['ok'] and bluff['ok']),
    )


# ====================================================================================
# (B) CONVERGÊNCIA DO AMOSTRADOR — por NÓ/PAPEL (role × rua × classe × textura)
# ====================================================================================

def audit_nodes():
    """Enumera os NÓS da política (role × rua × classe × textura × everyone_checked) e dedup
    por distribuição resultante (muitos nós colapsam na mesma dist). Devolve lista de
    dict(labels, dist)."""
    out = []
    index = {}
    for role in mw.ROLES:
        for street in (mw.STREET_FLOP, mw.STREET_TURN, mw.STREET_RIVER):
            for hc in mw.HAND_STRENGTH_ORDER:
                for tex in (mw.TEX_HIGH_DRY, mw.TEX_MEDIUM, mw.TEX_LOW_CONNECTED, mw.TEX_WET):
                    for ec in (True, False):
                        d = mw.role_distribution(role, street, hc, texture=tex,
                                                 everyone_checked=ec)
                        d = mw._normalize(d)
                        key = tuple(round(d[k], 5) for k in mw.ACTIONS)
                        label = '%s/%s/%s/%s/ec=%s' % (role, street, hc, tex, ec)
                        if key in index:
                            out[index[key]]['labels'].append(label)
                        else:
                            index[key] = len(out)
                            out.append(dict(labels=[label], dist=d))
    return out


def audit_sampler_convergence(*, n=30000, tol=0.02):
    """Frequência REALIZADA × POLÍTICA por NÓ. Sorteia n vezes cada distribuição única e confere
    que a freq empírica converge dentro de `tol`. Devolve a pior diferença e as linhas."""
    nodes = audit_nodes()
    worst = 0.0
    rows = []
    for node in nodes:
        dist = node['dist']
        tally = {k: 0 for k in mw.ACTIONS}
        for seed in range(n):
            acao, _rec = mw.sample_action(dist, seed=seed)
            tally[acao] += 1
        realized = {k: tally[k] / n for k in mw.ACTIONS}
        dmax = max(abs(realized[k] - dist[k]) for k in mw.ACTIONS)
        worst = max(worst, dmax)
        rows.append(dict(node=node['labels'][0], n_labels=len(node['labels']),
                         max_delta=round(dmax, 4), ok=dmax <= tol))
    return dict(n=n, tol=tol, worst=round(worst, 4), nodes=len(nodes), rows=rows,
                all_ok=all(r['ok'] for r in rows))


def audit_all(*, sampler_n=30000, tol=0.02):
    return dict(
        structural=audit_structural_invariants(),
        convergence=audit_sampler_convergence(n=sampler_n, tol=tol),
    )


def _fmt(report):
    out = []
    s = report['structural']
    out.append("== (A) FIDELIDADE DE FONTE — INVARIANTES ESTRUTURAIS ==")
    out.append("  solver_fidelity_applicable: %s" % s['solver_fidelity_applicable'])
    out.append("  proveniência: %s" % s['provenance'])
    m = s['monotonicity']
    out.append("  (A1) monotonicidade: %d combinações classe×posição | %d pares cruzados | "
               "violações: %d" % (m['combos'], m['pairs_checked'], len(m['violations'])))
    r = s['opener_ranges']
    out.append("  (A2) faixas do opener: %d conferidas | violações: %d"
               % (r['checked'], len(r['violations'])))
    b = s['bluff_law']
    out.append("  (A3) lei do blefe: %d pontos | station mata blefe puro: %s | violações: %d"
               % (b['checked'], b['station_kills_pure_bluff'], len(b['violations'])))
    out.append("  -> invariantes OK: %s" % s['ok'])
    c = report['convergence']
    out.append("== (B) CONVERGÊNCIA DO AMOSTRADOR (n=%d, tol=%s) ==" % (c['n'], c['tol']))
    out.append("  nós únicos: %d | pior |realizada - política|: %s | todos ok: %s"
               % (c['nodes'], c['worst'], c['all_ok']))
    return "\n".join(out)


if __name__ == '__main__':
    print(_fmt(audit_all()))
