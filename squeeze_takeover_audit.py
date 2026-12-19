"""Auditor do TAKEOVER do squeeze (contrato §5) — lê o log base×final e mede:
(a) com que frequência o takeover ASSUMIU; (b) histograma dos MOTIVOS de fallback;
(c) "ZERO SURPRESA": toda decisão final ∈ {base, ações da política} — nenhuma final
inventada fora disso. Puro leitor; não decide nada.
"""
import json
import os
import sys

import squeeze_takeover


def audit(path=squeeze_takeover.DEFAULT_LOG):
    rows = squeeze_takeover.load_records(path)
    n = len(rows)
    tomou = [r for r in rows if r.get('tomou_controle')]
    fallbacks = {}
    surpresas = []
    for r in rows:
        if not r.get('tomou_controle'):
            mot = r.get('motivo_fallback') or 'desconhecido'
            fallbacks[mot] = fallbacks.get(mot, 0) + 1
        # zero surpresa: final tem de ser base OU uma ação da política logada
        final = r.get('final')
        base = r.get('base')
        pol = {it.get('action') for it in (r.get('policy') or []) if isinstance(it, dict)}
        if final != base and final not in pol:
            surpresas.append(r)
    return {
        'n': n,
        'tomou_controle': len(tomou),
        'freq_takeover': (len(tomou) / n) if n else 0.0,
        'fallbacks': dict(sorted(fallbacks.items(), key=lambda kv: -kv[1])),
        'zero_surpresa': not surpresas,
        'surpresas': len(surpresas),
    }


def format_report(a):
    lines = [
        '== AUDITOR TAKEOVER SQUEEZE (base×final) ==',
        'registros: %d' % a['n'],
        'takeover assumiu: %d (%.1f%%)' % (a['tomou_controle'], 100 * a['freq_takeover']),
        'zero surpresa: %s (final fora de {base, política}: %d)' % (a['zero_surpresa'], a['surpresas']),
        'motivos de fallback:',
    ]
    for mot, c in a['fallbacks'].items():
        lines.append('  - %s: %d' % (mot, c))
    return '\n'.join(lines)


if __name__ == '__main__':
    p = sys.argv[1] if len(sys.argv) > 1 else squeeze_takeover.DEFAULT_LOG
    if not os.path.exists(p):
        print('(sem log de takeover em %s — nada a auditar)' % p)
    else:
        print(format_report(audit(p)))
