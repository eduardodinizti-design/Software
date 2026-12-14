"""Auditor de REPLAY da sombra do squeeze (Eduardo 14/12) — PROVA DE FECHAMENTO DA FASE.

Lê os spots REAIS logados por `squeeze_shadow` (`logs/shadow/squeeze.jsonl`) e compara,
sobre eles, a FREQUÊNCIA REALIZADA (ações amostradas sob semente) × a POLÍTICA (freqs do
`mix`). Se a mistura está calibrada e as sementes são não-enviesadas, a frequência realizada
converge p/ a política conforme a amostra cresce; o desvio L1 mede o quanto ainda falta.

Saída: um dict de métricas + um relatório em texto p/ a homologação da Camille. READ-ONLY —
não decide nada, não altera o log. O sidecar do 3bet só é fiado DEPOIS desta homologação.

Uso:
    python squeeze_shadow_audit.py [caminho.jsonl]     # imprime o relatório
    from squeeze_shadow_audit import audit, format_report
"""
import sys
from collections import Counter, defaultdict

import squeeze_shadow


def _freq_map(policy):
    """[{action, frequency}] -> {action: frequency}."""
    out = {}
    for it in (policy or []):
        if isinstance(it, dict) and it.get('action'):
            try:
                out[it['action']] = float(it.get('frequency') or 0.0)
            except (TypeError, ValueError):
                pass
    return out


def _compare(records):
    """Núcleo da comparação sobre uma lista de registros -> dict de ação -> métricas.
    policy = média da freq da política p/ a ação (0 onde ausente);
    realized = fração de spots cuja ação amostrada foi essa ação."""
    n = len(records)
    actions = set()
    policy_sum = defaultdict(float)
    realized_cnt = Counter()
    for rec in records:
        fm = _freq_map(rec.get('policy'))
        for act in fm:
            actions.add(act)
        sampled = rec.get('sampled_action')
        if sampled:
            actions.add(sampled)
            realized_cnt[sampled] += 1
    for rec in records:
        fm = _freq_map(rec.get('policy'))
        for act in actions:
            policy_sum[act] += fm.get(act, 0.0)
    per_action = {}
    l1 = 0.0
    for act in sorted(actions):
        policy = policy_sum[act] / n if n else 0.0
        realized = realized_cnt[act] / n if n else 0.0
        per_action[act] = {
            'policy_freq': round(policy, 4),
            'realized_freq': round(realized, 4),
            'delta': round(realized - policy, 4),
            'realized_count': realized_cnt[act],
        }
        l1 += abs(realized - policy)
    return {'n': n, 'per_action': per_action, 'l1_distance': round(l1, 4)}


def audit(path=squeeze_shadow.DEFAULT_LOG, records=None):
    """Audita o log de sombra do squeeze. Devolve um dict com:
      overall      — comparação realizada×política sobre TODOS os spots;
      by_kind      — a mesma comparação por tipo de squeeze (valor_puro/3bet_shove/...);
      coverage     — cobertura (n spots, mãos/nós distintos, overlays aplicados, período);
      recommended  — distribuição da ação `recommended` viva (determinística, p/ contraste);
      abstentions  — MAPA DE COBERTURA: onde o motor NÃO teve opinião (contagem + motivos)."""
    all_records = records if records is not None else squeeze_shadow.load_records(path)
    # Abstenções são um `kind` à parte: NÃO entram no audit de política (realizada×política).
    abst_recs = [r for r in all_records if r.get('kind') == 'abstention']
    records = [r for r in all_records if r.get('kind') != 'abstention']
    overall = _compare(records)

    by_kind = {}
    buckets = defaultdict(list)
    for rec in records:
        buckets[rec.get('squeeze_kind') or 'desconhecido'].append(rec)
    for kind, recs in sorted(buckets.items()):
        by_kind[kind] = _compare(recs)

    hands = {r.get('hero_cards') for r in records if r.get('hero_cards')}
    nodes = {r.get('node_id') for r in records if r.get('node_id')}
    overlays_applied = sum(1 for r in records if (r.get('overlays') or {}))
    ts_list = sorted(r.get('ts') for r in records if r.get('ts'))
    rec_dist = Counter(r.get('recommended') for r in records if r.get('recommended'))

    coverage = {
        'n_spots': len(records),
        'distinct_hands': len(hands),
        'distinct_nodes': len(nodes),
        'overlays_applied': overlays_applied,
        'first_ts': ts_list[0] if ts_list else None,
        'last_ts': ts_list[-1] if ts_list else None,
    }
    recommended = {a: c for a, c in rec_dist.most_common()}

    abst_by_reason = Counter(r.get('reason') or 'desconhecido' for r in abst_recs)
    abst_by_spot = Counter(r.get('spot') or 'desconhecido' for r in abst_recs)
    abstentions = {
        'n': len(abst_recs),
        'by_reason': dict(abst_by_reason.most_common()),
        'by_spot': dict(abst_by_spot.most_common()),
        'distinct_hands': len({r.get('hero_cards') for r in abst_recs if r.get('hero_cards')}),
    }
    return {'overall': overall, 'by_kind': by_kind, 'coverage': coverage,
            'recommended': recommended, 'abstentions': abstentions}


def _fmt_compare(cmp):
    lines = ['    %-12s %10s %10s %8s %8s' % ('ação', 'política', 'realizada', 'delta', 'n')]
    for act, m in cmp['per_action'].items():
        lines.append('    %-12s %10.4f %10.4f %+8.4f %8d' % (
            act, m['policy_freq'], m['realized_freq'], m['delta'], m['realized_count']))
    lines.append('    L1 (realizada×política) = %.4f sobre %d spots' % (cmp['l1_distance'], cmp['n']))
    return '\n'.join(lines)


def format_report(result):
    """Relatório em texto p/ a homologação da Camille."""
    cov = result['coverage']
    out = []
    out.append('=' * 68)
    out.append('RELATÓRIO — SOMBRA DO SQUEEZE (replay do auditor)')
    out.append('Frequência REALIZADA (ação amostrada) × POLÍTICA (mix) nos spots reais')
    out.append('=' * 68)
    out.append('')
    out.append('COBERTURA')
    out.append('  spots logados ....... %d' % cov['n_spots'])
    out.append('  mãos distintas ...... %d' % cov['distinct_hands'])
    out.append('  nós distintos ....... %d' % cov['distinct_nodes'])
    out.append('  overlays aplicados .. %d' % cov['overlays_applied'])
    out.append('  período ............. %s  ->  %s' % (cov['first_ts'], cov['last_ts']))
    out.append('')
    abst = result.get('abstentions') or {}
    out.append('ABSTENÇÕES (mapa de cobertura — onde o motor NÃO opinou)')
    out.append('  abstenções .......... %d' % abst.get('n', 0))
    for reason, c in (abst.get('by_reason') or {}).items():
        out.append('    %-22s %d' % (reason, c))
    out.append('')
    if not cov['n_spots']:
        out.append('(sem spots logados de política ainda — rode uma sessão viva com a sombra ligada)')
        return '\n'.join(out)
    out.append('GERAL')
    out.append(_fmt_compare(result['overall']))
    out.append('')
    out.append('AÇÃO VIVA (`recommended`, determinística — p/ contraste)')
    for act, c in result['recommended'].items():
        out.append('    %-12s %d' % (act, c))
    out.append('')
    out.append('POR TIPO DE SQUEEZE')
    for kind, cmp in result['by_kind'].items():
        out.append('  [%s]' % kind)
        out.append(_fmt_compare(cmp))
        out.append('')
    out.append('LEITURA: L1 pequeno = mistura calibrada (realizada ~ política). L1 grande em')
    out.append('amostra GRANDE = a política mista não se realiza como anunciada -> investigar')
    out.append('antes de fiar o sidecar do 3bet.')
    return '\n'.join(out)


if __name__ == '__main__':
    path = sys.argv[1] if len(sys.argv) > 1 else squeeze_shadow.DEFAULT_LOG
    print(format_report(audit(path)))
