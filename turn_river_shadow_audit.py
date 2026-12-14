"""Auditor de REPLAY da sombra TURN/RIVER (Camille 14/12). READ-ONLY.

Lê os barris logados por `turn_river_shadow` e resume o COMPORTAMENTO do motor pós-flop nas
ruas turn/river: distribuição de `recommended` por street e por textura, taxa de BARRIL
(aposta com iniciativa), overlays aplicados, e o nº de exceções que a sombra engoliu
(FAIL-CLOSED — exposto, nunca escondido). Como o motor é massa pontual (sem `mix`), não há
"frequência realizada × política"; o relatório MEDE a política pontual e NOMEIA a degeneração.

Uso: python turn_river_shadow_audit.py [caminho.jsonl]
"""
import sys
from collections import Counter, defaultdict

import turn_river_shadow


def _abstention_map(absten):
    """MAPA DE COBERTURA: onde o motor NÃO opinou, por motivo/street/textura.
    SEPARADO da política — não polui a medição."""
    return {
        'n': len(absten),
        'by_reason': dict(Counter(r.get('reason') or '?' for r in absten).most_common()),
        'by_street': dict(Counter(r.get('street') or '?' for r in absten).most_common()),
        'by_texture': dict(Counter((r.get('board_texture') or 'desconhecida') for r in absten).most_common()),
    }


def audit(path=turn_river_shadow.DEFAULT_LOG, records=None):
    records = records if records is not None else turn_river_shadow.load_records(path)
    absten = [r for r in records if r.get('event') == 'abstention']
    decis = [r for r in records if r.get('event') != 'abstention']
    by_street = defaultdict(Counter)       # street -> Counter(recommended)
    by_texture = defaultdict(Counter)      # (street,texture) -> Counter(recommended)
    barrels = Counter()                    # street -> nº de barris
    street_n = Counter()
    overlay_n = 0
    degenerate_n = 0
    for r in decis:
        st = r.get('street') or '?'
        rec = r.get('recommended')
        street_n[st] += 1
        by_street[st][rec] += 1
        by_texture[(st, r.get('board_texture'))][rec] += 1
        if r.get('is_barrel'):
            barrels[st] += 1
        if r.get('overlays'):
            overlay_n += 1
        if r.get('policy_degenerate'):
            degenerate_n += 1
    return {
        'n_spots': len(decis),
        'by_street': {k: dict(v) for k, v in by_street.items()},
        'by_texture': {('%s/%s' % k): dict(v) for k, v in by_texture.items()},
        'barrels': dict(barrels),
        'street_n': dict(street_n),
        'overlays_applied': overlay_n,
        'degenerate_point_mass': degenerate_n,
        'swallowed_exceptions': turn_river_shadow.exception_count(),
        'abstention': _abstention_map(absten),
    }


def format_report(res):
    out = ['=' * 66, 'RELATÓRIO — SOMBRA TURN/RIVER (barris)', '=' * 66, '']
    out.append('COBERTURA')
    out.append('  spots turn/river ...... %d' % res['n_spots'])
    out.append('  por street ............ %s' % (res['street_n'] or '—'))
    out.append('  barris (aposta c/ inic) %s' % (res['barrels'] or '—'))
    out.append('  overlays aplicados .... %d' % res['overlays_applied'])
    out.append('  massa pontual (degen) . %d de %d (motor heurístico: SEM mix)'
               % (res['degenerate_point_mass'], res['n_spots']))
    out.append('  exceções engolidas .... %d (FAIL-CLOSED, contadas)' % res['swallowed_exceptions'])
    am = res['abstention']
    out.append('  abstenções ............ %d (motor sem opinião — mapa de cobertura)' % am['n'])
    out.append('')
    if am['n']:
        out.append('MAPA DE COBERTURA — ABSTENÇÕES (SEPARADO da política)')
        out.append('  por motivo ..... %s' % (am['by_reason'] or '—'))
        out.append('  por street ..... %s' % (am['by_street'] or '—'))
        out.append('  por textura .... %s' % (am['by_texture'] or '—'))
        out.append('')
    if not res['n_spots']:
        if not am['n']:
            out.append('(sem spots logados — rode uma sessão viva com a sombra ligada)')
        return '\n'.join(out)
    out.append('AÇÃO `recommended` POR STREET (política pontual do motor)')
    for st, dist in res['by_street'].items():
        out.append('  %-6s %s' % (st, dist))
    out.append('')
    out.append('POR TEXTURA (street/textura -> ação)')
    for key, dist in res['by_texture'].items():
        out.append('  %-18s %s' % (key, dist))
    out.append('')
    out.append('LEITURA: a política é MASSA PONTUAL (o motor pós-flop é heurístico, não mistura).')
    out.append('O relatório mede O QUE o motor faz nos barris; a calibração de frequência vem')
    out.append('depois, contra a base S0 / o guia (coluna de referência do L1).')
    return '\n'.join(out)


if __name__ == '__main__':
    path = sys.argv[1] if len(sys.argv) > 1 else turn_river_shadow.DEFAULT_LOG
    print(format_report(audit(path)))
