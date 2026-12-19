"""Auditor de REPLAY da sombra MULTIWAY (Camille 14/12). READ-ONLY.

Resume o COMPORTAMENTO do motor pós-flop em potes multiway (>2 ativos): distribuição de
`recommended` por nº de oponentes e por street/textura, taxa de agressão vs passividade,
overlays (penalidade multiway) aplicados, e o nº de exceções engolidas (FAIL-CLOSED, exposto).
Motor = massa pontual (sem `mix`); mede-se a política pontual e NOMEIA-se a degeneração.

Uso: python multiway_shadow_audit.py [caminho.jsonl]
"""
import sys
from collections import Counter, defaultdict

import multiway_shadow

_AGGRO = ('bet', 'raise')


def _abstention_map(absten):
    """MAPA DE COBERTURA: onde o motor NÃO opinou, por motivo/nº de oponentes/street.
    SEPARADO da política — não polui a medição."""
    return {
        'n': len(absten),
        'by_reason': dict(Counter(r.get('reason') or '?' for r in absten).most_common()),
        'by_n_opp': dict(Counter(r.get('n_opp') for r in absten).most_common()),
        'by_street': dict(Counter(r.get('street') or '?' for r in absten).most_common()),
    }


def audit(path=multiway_shadow.DEFAULT_LOG, records=None):
    records = records if records is not None else multiway_shadow.load_records(path)
    absten = [r for r in records if r.get('event') == 'abstention']
    decis = [r for r in records if r.get('event') != 'abstention']
    by_nopp = defaultdict(Counter)         # n_opp -> Counter(recommended)
    by_street = defaultdict(Counter)       # street -> Counter(recommended)
    aggro = Counter()                      # n_opp -> nº de ações agressivas
    nopp_n = Counter()
    overlay_n = 0
    degenerate_n = 0
    for r in decis:
        n = r.get('n_opp')
        st = r.get('street') or '?'
        rec = r.get('recommended')
        nopp_n[n] += 1
        by_nopp[n][rec] += 1
        by_street[st][rec] += 1
        if rec in _AGGRO:
            aggro[n] += 1
        if r.get('overlays'):
            overlay_n += 1
        if r.get('policy_degenerate'):
            degenerate_n += 1
    return {
        'n_spots': len(decis),
        'by_n_opp': {k: dict(v) for k, v in by_nopp.items()},
        'by_street': {k: dict(v) for k, v in by_street.items()},
        'aggression_by_n_opp': dict(aggro),
        'n_opp_counts': dict(nopp_n),
        'overlays_applied': overlay_n,
        'degenerate_point_mass': degenerate_n,
        'swallowed_exceptions': multiway_shadow.exception_count(),
        'abstention': _abstention_map(absten),
    }


def format_report(res):
    out = ['=' * 66, 'RELATÓRIO — SOMBRA MULTIWAY (>2 ativos)', '=' * 66, '']
    out.append('COBERTURA')
    out.append('  spots multiway ........ %d' % res['n_spots'])
    out.append('  por nº de oponentes ... %s' % (res['n_opp_counts'] or '—'))
    out.append('  ações agressivas ...... %s' % (res['aggression_by_n_opp'] or '—'))
    out.append('  overlays aplicados .... %d' % res['overlays_applied'])
    out.append('  massa pontual (degen) . %d de %d (motor heurístico: SEM mix)'
               % (res['degenerate_point_mass'], res['n_spots']))
    out.append('  exceções engolidas .... %d (FAIL-CLOSED, contadas)' % res['swallowed_exceptions'])
    am = res['abstention']
    out.append('  abstenções ............ %d (motor sem opinião — mapa de cobertura)' % am['n'])
    out.append('')
    if am['n']:
        out.append('MAPA DE COBERTURA — ABSTENÇÕES (SEPARADO da política)')
        out.append('  por motivo ......... %s' % (am['by_reason'] or '—'))
        out.append('  por nº de oponentes  %s' % (am['by_n_opp'] or '—'))
        out.append('  por street ......... %s' % (am['by_street'] or '—'))
        out.append('')
    if not res['n_spots']:
        if not am['n']:
            out.append('(sem spots logados — rode uma sessão viva com a sombra ligada)')
        return '\n'.join(out)
    out.append('AÇÃO `recommended` POR Nº DE OPONENTES (política pontual)')
    for n, dist in sorted(res['by_n_opp'].items(), key=lambda kv: (kv[0] is None, kv[0])):
        out.append('  n_opp=%s  %s' % (n, dist))
    out.append('')
    out.append('POR STREET')
    for st, dist in res['by_street'].items():
        out.append('  %-6s %s' % (st, dist))
    out.append('')
    out.append('LEITURA: a teoria multiway é MAIS APERTADA que HU (menos blefe, mais seletivo).')
    out.append('A política é MASSA PONTUAL; a calibração de frequência vem depois, contra a')
    out.append('base S0 / o guia multiway (regras_multiway.json).')
    return '\n'.join(out)


if __name__ == '__main__':
    path = sys.argv[1] if len(sys.argv) > 1 else multiway_shadow.DEFAULT_LOG
    print(format_report(audit(path)))
