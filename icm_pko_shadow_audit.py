"""Auditor de REPLAY da sombra ICM/PKO (Eduardo 14/12, spec Camille §6) — PROVA DE FASE.

Lê os spots logados por `icm_pko_shadow` (`logs/shadow/icm_pko.jsonl`) e compara, sobre eles,
a FREQUÊNCIA REALIZADA × a POLÍTICA, SEPARANDO (spec §6):
  (a) spots COM bounty ao alcance × SEM bounty;
  (b) spots COM pressão ICM (icm/pko_icm em bolha/FT) × SEM pressão.
Para cada corte reporta a base chipEV (realizada_base × política_base) E a ajustada
(realizada × política_ajustada), além do EFEITO do ajuste (ajustada - base por ação) — assim
se vê se o multiplicador ICM/PKO está mordendo na direção certa (commit encolhe sob ICM;
call-off alarga sob bounty). L1 lê como no squeeze. READ-ONLY.

Uso:
    python icm_pko_shadow_audit.py [caminho.jsonl]
    from icm_pko_shadow_audit import audit, format_report
"""
import sys
from collections import Counter, defaultdict

import icm_pko_shadow


def _freq_map(policy):
    out = {}
    for it in (policy or []):
        if isinstance(it, dict) and it.get('action'):
            try:
                out[it['action']] = float(it.get('frequency') or 0.0)
            except (TypeError, ValueError):
                pass
    return out


def _compare(records, policy_key, sampled_key):
    """realizada (sampled_key) × política (policy_key) sobre `records`."""
    n = len(records)
    actions = set()
    policy_sum = defaultdict(float)
    realized_cnt = Counter()
    for rec in records:
        for act in _freq_map(rec.get(policy_key)):
            actions.add(act)
        s = rec.get(sampled_key)
        if s:
            actions.add(s)
            realized_cnt[s] += 1
    for rec in records:
        fm = _freq_map(rec.get(policy_key))
        for act in actions:
            policy_sum[act] += fm.get(act, 0.0)
    per_action, l1 = {}, 0.0
    for act in sorted(actions):
        p = policy_sum[act] / n if n else 0.0
        r = realized_cnt[act] / n if n else 0.0
        per_action[act] = dict(policy_freq=round(p, 4), realized_freq=round(r, 4),
                               delta=round(r - p, 4), realized_count=realized_cnt[act])
        l1 += abs(r - p)
    return dict(n=n, per_action=per_action, l1_distance=round(l1, 4))


def _adjust_effect(records):
    """Efeito MÉDIO do ajuste por ação: média(política_ajustada - política_base). Mostra a
    direção que o multiplicador ICM/PKO imprime na distribuição."""
    n = len(records)
    if not n:
        return {}
    delta = defaultdict(float)
    acts = set()
    for rec in records:
        base = _freq_map(rec.get('policy_base'))
        adj = _freq_map(rec.get('policy_adjusted'))
        for a in set(base) | set(adj):
            acts.add(a)
            delta[a] += adj.get(a, 0.0) - base.get(a, 0.0)
    return {a: round(delta[a] / n, 4) for a in sorted(acts)}


def _block(records):
    return dict(
        base=_compare(records, 'policy_base', 'sampled_base'),
        adjusted=_compare(records, 'policy_adjusted', 'sampled_action'),
        adjust_effect=_adjust_effect(records),
    )


def audit(path=icm_pko_shadow.DEFAULT_LOG, records=None):
    """Audita o log ICM/PKO. Devolve overall + cortes (by_bounty, by_icm_pressure) +
    cobertura + gaps de dados nomeados + distribuição de `recommended` vivo."""
    all_records = records if records is not None else icm_pko_shadow.load_records(path)
    # Abstenções (kind à parte) NÃO entram no audit de política nem nos cortes.
    abst_recs = [r for r in all_records if r.get('kind') == 'abstention']
    records = [r for r in all_records if r.get('kind') != 'abstention']

    def _ctx(r):
        return r.get('context') or {}
    with_bounty = [r for r in records if _ctx(r).get('has_bounty')]
    without_bounty = [r for r in records if not _ctx(r).get('has_bounty')]
    with_icm = [r for r in records if _ctx(r).get('icm_pressure')]
    without_icm = [r for r in records if not _ctx(r).get('icm_pressure')]

    gap_counter = Counter()
    for r in records:
        for g in (_ctx(r).get('data_gap') or []):
            gap_counter[g] += 1

    hands = {r.get('hero_cards') for r in records if r.get('hero_cards')}
    ts_list = sorted(r.get('ts') for r in records if r.get('ts'))
    rec_dist = Counter(r.get('recommended') for r in records if r.get('recommended'))
    mode_dist = Counter(r.get('mode') for r in records if r.get('mode'))

    abst_by_reason = Counter(r.get('reason') or 'desconhecido' for r in abst_recs)
    abst_by_mode = Counter(r.get('mode') or 'desconhecido' for r in abst_recs)

    return dict(
        coverage=dict(
            n_spots=len(records), distinct_hands=len(hands),
            n_with_bounty=len(with_bounty), n_with_icm_pressure=len(with_icm),
            modes=dict(mode_dist.most_common()),
            data_gaps=dict(gap_counter.most_common()),
            first_ts=ts_list[0] if ts_list else None,
            last_ts=ts_list[-1] if ts_list else None,
        ),
        overall=_block(records),
        by_bounty=dict(com_bounty=_block(with_bounty), sem_bounty=_block(without_bounty)),
        by_icm_pressure=dict(com_pressao=_block(with_icm), sem_pressao=_block(without_icm)),
        recommended=dict(rec_dist.most_common()),
        abstentions=dict(n=len(abst_recs), by_reason=dict(abst_by_reason.most_common()),
                         by_mode=dict(abst_by_mode.most_common()),
                         distinct_hands=len({r.get('hero_cards') for r in abst_recs
                                             if r.get('hero_cards')})),
    )


def _fmt_cmp(c):
    out = ['      %-10s %9s %9s %8s %7s' % ('ação', 'política', 'realiz.', 'delta', 'n')]
    for a, m in c['per_action'].items():
        out.append('      %-10s %9.4f %9.4f %+8.4f %7d' % (
            a, m['policy_freq'], m['realized_freq'], m['delta'], m['realized_count']))
    out.append('      L1 = %.4f sobre %d spots' % (c['l1_distance'], c['n']))
    return '\n'.join(out)


def _fmt_block(name, b):
    out = ['  [%s]  (n=%d)' % (name, b['base']['n'])]
    out.append('    base chipEV (realizada × política_base):')
    out.append(_fmt_cmp(b['base']))
    out.append('    ajustada ICM/PKO (realizada × política_ajustada):')
    out.append(_fmt_cmp(b['adjusted']))
    if b['adjust_effect']:
        eff = '  '.join('%s %+.4f' % (a, d) for a, d in b['adjust_effect'].items())
        out.append('    efeito do ajuste (ajustada - base): %s' % eff)
    return '\n'.join(out)


def format_report(result):
    """Relatório em texto p/ homologação da Camille."""
    cov = result['coverage']
    out = ['=' * 72,
           'RELATÓRIO — SOMBRA ICM/PKO (replay do auditor)',
           'Frequência REALIZADA × POLÍTICA, separando bounty e pressão ICM (spec §6)',
           '=' * 72, '',
           'COBERTURA',
           '  spots logados ........... %d' % cov['n_spots'],
           '  mãos distintas .......... %d' % cov['distinct_hands'],
           '  com bounty ao alcance ... %d' % cov['n_with_bounty'],
           '  com pressão ICM ......... %d' % cov['n_with_icm_pressure'],
           '  modos ................... %s' % (cov['modes'] or '-'),
           '  GAPS DE DADOS (spec §5) . %s' % (cov['data_gaps'] or '{} (nenhum)'),
           '  período ................. %s -> %s' % (cov['first_ts'], cov['last_ts']),
           '']
    abst = result.get('abstentions') or {}
    out.append('ABSTENÇÕES (mapa de cobertura — onde o motor NÃO opinou)')
    out.append('  abstenções .............. %d' % abst.get('n', 0))
    for reason, c in (abst.get('by_reason') or {}).items():
        out.append('    %-22s %d' % (reason, c))
    out.append('')
    if not cov['n_spots']:
        out.append('(sem spots logados ainda — rode uma sessão viva ICM/PKO com a sombra ligada)')
        return '\n'.join(out)
    out.append('GERAL')
    out.append(_fmt_block('todos', result['overall']))
    out.append('')
    out.append('CORTE (a) BOUNTY')
    out.append(_fmt_block('com_bounty', result['by_bounty']['com_bounty']))
    out.append(_fmt_block('sem_bounty', result['by_bounty']['sem_bounty']))
    out.append('')
    out.append('CORTE (b) PRESSÃO ICM')
    out.append(_fmt_block('com_pressao', result['by_icm_pressure']['com_pressao']))
    out.append(_fmt_block('sem_pressao', result['by_icm_pressure']['sem_pressao']))
    out.append('')
    out.append('AÇÃO VIVA (`recommended`, determinística — contraste): %s' % result['recommended'])
    out.append('')
    out.append('LEITURA: sob PRESSÃO ICM o efeito deve ENCOLHER commit/call-off; com BOUNTY')
    out.append('(cobertura) deve ALARGAR a coleta. GAPS DE DADOS != {} = a spec ainda é papel')
    out.append('nesses spots (percepção de bounty pendente, §5) — ARMAR só após fechá-los.')
    return '\n'.join(out)


if __name__ == '__main__':
    path = sys.argv[1] if len(sys.argv) > 1 else icm_pko_shadow.DEFAULT_LOG
    print(format_report(audit(path)))
