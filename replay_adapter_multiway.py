"""ADAPTER do motor MULTIWAY para o auditor de replay GENÉRICO (`replay_auditor.py`).
O núcleo do auditor é IDÊNTICO entre as 7 famílias (copiado verbatim); só este adapter é
específico do multiway. Expõe: NAME, ACTIONS, sampler, fidelity_cells(), convergence_nodes(),
ledger_entries(), + structural_invariants().

PROVENIÊNCIA — SEM SOLVER: o Guia Multiway é HEURÍSTICO (solves HU + ranges HRC + cap.18; NÃO
existe solver 3-way). Logo NÃO há tabela de solver para a fidelidade de fonte célula a célula:
`fidelity_cells()` devolve VAZIO (declarado no laudo "sem solver -> fidelidade = invariantes
estruturais"). O SUBSTITUTO da fidelidade são os INVARIANTES ESTRUTURAIS (`structural_invariants`
— monotonicidade 18+126 pares, faixas do opener, lei do blefe 245 pontos), que continuam sendo
verificados e precisam ficar verdes. `ledger_entries()` coleta os efeitos PENDENTE-S0 (magnitudes
neutras) — reconstruíveis p/ a calibração S0.
"""
from __future__ import annotations

import multiway_policy as mw
import replay_auditor as ra

NAME = 'multiway'
ACTIONS = mw.ACTIONS                     # ('fold','check','call','bet','raise')

# SEM solver 3-way -> fidelidade de solver NÃO SE APLICA (ver fidelity_cells / structural_invariants).
SOLVER_FIDELITY_APPLICABLE = False
PROVENANCE_NOTE = ("guia multiway HEURÍSTICO (solves HU + HRC + cap.18); SEM solver 3-way -> "
                   "fidelidade de solver NÃO SE APLICA; fidelidade = invariantes estruturais")


def sampler(dist, seed):
    acao, _rec = mw.sample_action(dist, seed=seed)
    return acao


def fidelity_cells():
    """SEM SOLVER: não há tabela de solver para comparar -> VAZIO (declarado no laudo). O
    substituto é `structural_invariants()`. Mantido como gerador vazio p/ o núcleo genérico
    (audit_fidelity verá checked=0)."""
    return iter(())


# ------------------------------------------------------------------------------------
# (B) NÓS de convergência — role × rua × classe × textura × everyone_checked, dedup por dist.
# ------------------------------------------------------------------------------------
def convergence_nodes():
    seen = {}
    for role in mw.ROLES:
        for street in (mw.STREET_FLOP, mw.STREET_TURN, mw.STREET_RIVER):
            for hc in mw.HAND_STRENGTH_ORDER:
                for tex in (mw.TEX_HIGH_DRY, mw.TEX_MEDIUM, mw.TEX_LOW_CONNECTED, mw.TEX_WET):
                    for ec in (True, False):
                        d = mw._normalize(mw.role_distribution(role, street, hc, texture=tex,
                                                               everyone_checked=ec))
                        key = tuple(round(d[k], 5) for k in ACTIONS)
                        if key in seen:
                            continue
                        seen[key] = True
                        yield dict(id='%s/%s/%s/%s/ec=%s' % (role, street, hc, tex, ec), dist=d)


# ------------------------------------------------------------------------------------
# (3) LEDGER PENDENTE-S0 — efeitos neutros logados (maníaco/nit no overlay + rampa de ICM).
# Se não houvesse efeito neutro, devolveria [] (declarado). Aqui HÁ -> devolve as entradas.
# ------------------------------------------------------------------------------------
def ledger_entries():
    entries = []
    base = {'fold': 0.0, 'check': 0.5, 'call': 0.0, 'bet': 0.5, 'raise': 0.0}
    facing = {'fold': 0.6, 'check': 0.0, 'call': 0.4, 'bet': 0.0, 'raise': 0.0}
    # maníaco: valor defende mais largo = MAGNITUDE CONTÍNUA NEUTRA -> loga em meta['pending_s0']
    _d1, m1 = mw.apply_field_overlay(facing, [mw.PROFILE_MANIAC], hero_is_value=True)
    # nit no meio (não continua): boost check->bet = NEUTRO -> loga
    _d2, m2 = mw.apply_field_overlay(base, [mw.PROFILE_NIT], hero_is_value=True,
                                     nit_in_middle=True, nit_continues=False)
    for m in (m1, m2):
        for rec in m.get('pending_s0', []):
            e = dict(rec)
            e['kind'] = rec.get('knob', '?')
            entries.append(e)
    # rampa de ICM NEUTRA -> loga o corte pretendido
    icm_log = []
    mw.apply_icm_discount(base, 0.5, combo_is_bluff=True, log=icm_log)
    for rec in icm_log:
        e = dict(rec)
        e['kind'] = rec.get('knob', '?')
        entries.append(e)
    return entries


# ====================================================================================
# SUBSTITUTO DA FIDELIDADE (sem solver): INVARIANTES ESTRUTURAIS. Função SEPARADA, verificada
# pelo teste. Mantém monotonicidade (18 combinações + 126 pares), faixas do opener, lei do blefe.
# ====================================================================================
def audit_monotonicity():
    """Monotonicidade dos splits de defesa em TODAS as combinações classe×posição (exaustivo):
    classe mais forte + posição melhor continuam (não foldam) >= mais fraca / pior."""
    classes = mw.HAND_STRENGTH_ORDER
    positions = mw.POSITION_ORDER
    violations, checked = [], 0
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
    for hc in classes:
        prev = None
        for pos in positions:
            v = mw.continuation_freq(hc, pos)
            if prev is not None and v + 1e-12 < prev:
                violations.append(dict(axis='position', hand=hc, at=pos, val=v, prev=prev))
            prev = v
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
    for pos in positions:
        conts = [1.0 - mw._defense_split(0.0, hc, can_raise=True, facing_bet=True,
                                         position=pos)['fold'] for hc in classes]
        if conts != sorted(conts):
            violations.append(dict(axis='defense_split', pos=pos, conts=conts))
    return dict(combos=len(classes) * len(positions), checked=checked,
                pairs_checked=pairs_checked, violations=violations, ok=not violations)


def audit_opener_ranges():
    """Faixas confirmadas do opener dentro do intervalo (homolog. Camille 13/12)."""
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
    """Lei do blefe (§0): blefe puro só se produto dos folds >= breakeven; station mata blefe puro."""
    folds = (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8)
    sizes = (0.33, 0.5, 0.66, 0.75, 1.0)
    violations, checked = [], 0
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
    base = {'fold': 0.0, 'check': 0.5, 'call': 0.0, 'bet': 0.5, 'raise': 0.0}
    d, _ = mw.apply_field_overlay(base, [mw.PROFILE_STATION], combo_is_bluff=True)
    station_kills = (d['bet'] == 0.0 and d['raise'] == 0.0)
    if not station_kills:
        violations.append(dict(rule='station_mata_blefe_puro'))
    return dict(checked=checked, station_kills_pure_bluff=station_kills,
                violations=violations, ok=not violations)


def structural_invariants():
    """SUBSTITUTO da fidelidade de fonte (sem solver). Agrega os 3 invariantes estruturais."""
    mono = audit_monotonicity()
    ranges = audit_opener_ranges()
    bluff = audit_bluff_law()
    return dict(
        solver_fidelity_applicable=SOLVER_FIDELITY_APPLICABLE,
        provenance=PROVENANCE_NOTE,
        monotonicity=mono, opener_ranges=ranges, bluff_law=bluff,
        ok=(mono['ok'] and ranges['ok'] and bluff['ok']),
    )


def format_structural(si):
    m, r, b = si['monotonicity'], si['opener_ranges'], si['bluff_law']
    return "\n".join([
        "== (A) FIDELIDADE = INVARIANTES ESTRUTURAIS (sem solver 3-way) ==",
        "    solver_fidelity_applicable: %s" % si['solver_fidelity_applicable'],
        "    proveniência: %s" % si['provenance'],
        "    (A1) monotonicidade: %d combinações classe×posição | %d pares cruzados | violações: %d"
        % (m['combos'], m['pairs_checked'], len(m['violations'])),
        "    (A2) faixas do opener: %d conferidas | violações: %d"
        % (r['checked'], len(r['violations'])),
        "    (A3) lei do blefe: %d pontos | station mata blefe puro: %s | violações: %d"
        % (b['checked'], b['station_kills_pure_bluff'], len(b['violations'])),
        "    -> invariantes OK: %s" % si['ok'],
    ])


if __name__ == '__main__':
    import sys
    print(format_structural(structural_invariants()))
    print(ra.format_report(ra.run(sys.modules[__name__])))
