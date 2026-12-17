"""F19 — PROVA offline do consumo de tag pré-flop em SOMBRA (iso vs limp primeiro).

Read-only, não wired, reproduzível. Emite:
  1) o DIFF ENUMERADO da regra iso-vs-bote sobre a grade de 169 mãos (iso de hoje × regra
     QQ+/AK), com a lista completa de demotions (iso_raise -> limp_behind);
  2) a prova de FALLBACK byte-a-byte: sem tag / tag != bote -> verdito sem modulação em
     TODAS as 169 mãos × todas as tags não-bote (0 violações);
  3) a medição das demais classes (fundado × PENDENTE).

Não lê tela, não clica, não arma, não toca `decisoes.jsonl`. `python f19_tag_preflop_proof.py`.
"""
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:                                            # noqa: BLE001
    pass

import tag_preflop_shadow as T


def _print_diff():
    d = T.enumerate_iso_vs_limp_diff()
    print('=== 1) DIFF ENUMERADO — iso vs limp de 🟡 bote (teto QQ+/AK) ===')
    print('grade ............... %d mãos' % d['total_hands'])
    print('iso de HOJE ......... %d mãos (régua tight _is_iso_hand)' % d['n_today'])
    print('iso sob a REGRA ..... %d mãos (QQ+/AK): %s' % (d['n_rule'], sorted(d['rule_iso'])))
    print('DEMOTADAS ........... %d mãos (iso_raise -> limp_behind):' % d['n_demoted'])
    dem = sorted(d['demoted'])
    for i in range(0, len(dem), 11):
        print('   ' + '  '.join(dem[i:i + 11]))
    assert set(d['rule_iso']).issubset(set(d['today_iso'])), 'regra deve ser SUBCONJUNTO'
    print('invariância de direção: regra ⊂ hoje (só APERTA, nunca alarga) OK')
    return d


def _print_fallback():
    print('\n=== 2) FALLBACK byte-a-byte (sem tag / tag != bote) ===')
    tags = (None, '', 'fish', 'nit', 'amigo', 'maníaco', 'bom', 'station', 'nvt', 'reg', 'durinho')
    checks = 0
    bad = []
    for h in T.all_hands():
        for tg in tags:
            v = T.iso_vs_limp_verdict(h, tg)
            checks += 1
            if v['would_modulate'] or v['base'] != v['shadow']:
                bad.append((h, tg))
    print('checagens ........... %d (169 mãos × %d tags não-bote)' % (checks, len(tags)))
    print('modulações .......... %d' % len(bad))
    print('VEREDITO ............ %s' % ('byte-a-byte IDÊNTICO ao legado (0 modulações)'
                                        if not bad else 'FALHA: %r' % bad[:10]))
    assert not bad, 'fallback violado'


def _print_measurement():
    print('\n=== 3) MEDIÇÃO das demais classes (fundado × PENDENTE) ===')
    m = T.measure_classes()
    for klass, info in m.items():
        print('[%s] reads=%d armável_agora=%d pendentes=%d'
              % (klass, info['n_reads'], info['n_armable_now'], info['n_pending']))
        for r in info['reads']:
            print('    - %-8s %-55s %-18s %s'
                  % (r['tag'], r['modula'][:55], r['magnitude'], r['status']))


def main():
    _print_diff()
    _print_fallback()
    _print_measurement()
    print('\nOK — regra iso-vs-bote homologável; demais classes medidas; nada armado (shadow).')


if __name__ == '__main__':
    main()
