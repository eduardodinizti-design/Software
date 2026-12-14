"""Auditor de REPLAY da sombra do 3BET — prova de fechamento (homologação Camille).

Lê os spots REAIS logados por `three_bet_shadow` e compara, sobre eles, a FREQUÊNCIA
REALIZADA (ações amostradas) × a POLÍTICA (freqs do `mix`). Separa por `allin`
(vs 3bet-shove × vs min-3bet). Conta os ERROS fail-closed persistidos (kind
'3bet_shadow_error'). READ-ONLY. Relatório em texto p/ a Camille.

Uso: python three_bet_shadow_audit.py [caminho.jsonl]
"""
import sys
from collections import Counter, defaultdict

import three_bet_shadow


def _freq_map(policy):
    out = {}
    for it in (policy or []):
        if isinstance(it, dict) and it.get('action'):
            try:
                out[it['action']] = float(it.get('frequency') or 0.0)
            except (TypeError, ValueError):
                pass
    return out


def _compare(records):
    n = len(records)
    actions = set()
    policy_sum = defaultdict(float)
    realized = Counter()
    for rec in records:
        for act in _freq_map(rec.get('policy')):
            actions.add(act)
        s = rec.get('sampled_action')
        if s:
            actions.add(s)
            realized[s] += 1
    for rec in records:
        fm = _freq_map(rec.get('policy'))
        for act in actions:
            policy_sum[act] += fm.get(act, 0.0)
    per_action, l1 = {}, 0.0
    for act in sorted(actions):
        p = policy_sum[act] / n if n else 0.0
        r = realized[act] / n if n else 0.0
        per_action[act] = {'policy_freq': round(p, 4), 'realized_freq': round(r, 4),
                           'delta': round(r - p, 4), 'realized_count': realized[act]}
        l1 += abs(r - p)
    return {'n': n, 'per_action': per_action, 'l1_distance': round(l1, 4)}


def audit(path=three_bet_shadow.DEFAULT_LOG, records=None):
    rows = records if records is not None else three_bet_shadow.load_records(path)
    errors = [r for r in rows if r.get('kind') == '3bet_shadow_error']
    absts = [r for r in rows if r.get('kind') == 'abstention']
    records = [r for r in rows if r.get('kind') == '3bet_shadow']
    by_allin = {}
    buckets = defaultdict(list)
    for rec in records:
        buckets['allin' if rec.get('allin') else 'min_3bet'].append(rec)
    for k, recs in sorted(buckets.items()):
        by_allin[k] = _compare(recs)
    hands = {r.get('hero_cards') for r in records if r.get('hero_cards')}
    ts = sorted(r.get('ts') for r in records if r.get('ts'))
    abst_reason = Counter(r.get('reason') or 'desconhecido' for r in absts)
    return {'overall': _compare(records), 'by_allin': by_allin,
            'coverage': {'n_spots': len(records), 'distinct_hands': len(hands),
                         'errors_persisted': len(errors),
                         'first_ts': ts[0] if ts else None, 'last_ts': ts[-1] if ts else None},
            'abstentions': {'n': len(absts), 'by_reason': dict(abst_reason.most_common())},
            'recommended': dict(Counter(r.get('recommended') for r in records if r.get('recommended')).most_common())}


def _fmt(cmp):
    out = ['    %-12s %10s %10s %8s %8s' % ('ação', 'política', 'realizada', 'delta', 'n')]
    for act, m in cmp['per_action'].items():
        out.append('    %-12s %10.4f %10.4f %+8.4f %8d'
                   % (act, m['policy_freq'], m['realized_freq'], m['delta'], m['realized_count']))
    out.append('    L1 = %.4f sobre %d spots' % (cmp['l1_distance'], cmp['n']))
    return '\n'.join(out)


def format_report(res):
    cov = res['coverage']
    out = ['=' * 66, 'RELATÓRIO — SOMBRA DO 3BET (replay do auditor)',
           'Frequência REALIZADA × POLÍTICA (mix) nos spots reais vs_3bet', '=' * 66, '',
           'COBERTURA', '  spots logados ...... %d' % cov['n_spots'],
           '  mãos distintas ..... %d' % cov['distinct_hands'],
           '  erros fail-closed .. %d (persistidos no log; a decisão viva nunca quebrou)' % cov['errors_persisted'],
           '  período ............ %s -> %s' % (cov['first_ts'], cov['last_ts']), '']
    abst = res.get('abstentions') or {}
    out.append('ABSTENÇÕES (mapa de cobertura — onde o motor NÃO opinou)')
    out.append('  abstenções ......... %d' % abst.get('n', 0))
    for reason, c in (abst.get('by_reason') or {}).items():
        out.append('    %-22s %d' % (reason, c))
    out.append('')
    if not cov['n_spots']:
        out.append('(sem spots logados ainda — rode uma sessão viva com a sombra ligada)')
        return '\n'.join(out)
    out += ['GERAL', _fmt(res['overall']), '', 'POR TIPO (allin = vs 3bet-shove)']
    for k, cmp in res['by_allin'].items():
        out += ['  [%s]' % k, _fmt(cmp), '']
    out.append('LEITURA: L1 pequeno em amostra grande = mistura calibrada.')
    return '\n'.join(out)


if __name__ == '__main__':
    p = sys.argv[1] if len(sys.argv) > 1 else three_bet_shadow.DEFAULT_LOG
    print(format_report(audit(p)))
