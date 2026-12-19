"""Auditor de REPLAY da sombra do BLIND WAR (BB×SB) — prova de fechamento (Camille).

Realizada×política sobre os spots logados, SEPARADA por subtype (bb_vs_sb_limp /
bb_vs_sb_raise). Reporta a cobertura dos complementos em SOMBRA: iso com banda logada
(complemento 2) e BB vs raise do SB com o NÓ PRÓPRIO solver logado (complemento 1, EXPORTADO).
MAPA DE COBERTURA: registros de ABSTENÇÃO (kind='abstention') contados por motivo/subtype,
SEPARADOS das estatísticas política×realizada (não poluem o audit de política). Conta erros
fail-closed persistidos. READ-ONLY.

Uso: python blindwar_shadow_audit.py [caminho.jsonl]
"""
import sys
from collections import Counter, defaultdict

import blindwar_shadow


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
    psum = defaultdict(float)
    realized = Counter()
    for rec in records:
        for a in _freq_map(rec.get('policy')):
            actions.add(a)
        s = rec.get('sampled_action')
        if s:
            actions.add(s)
            realized[s] += 1
    for rec in records:
        fm = _freq_map(rec.get('policy'))
        for a in actions:
            psum[a] += fm.get(a, 0.0)
    per, l1 = {}, 0.0
    for a in sorted(actions):
        p = psum[a] / n if n else 0.0
        r = realized[a] / n if n else 0.0
        per[a] = {'policy_freq': round(p, 4), 'realized_freq': round(r, 4),
                  'delta': round(r - p, 4), 'realized_count': realized[a]}
        l1 += abs(r - p)
    return {'n': n, 'per_action': per, 'l1_distance': round(l1, 4)}


def _node_logado(rec):
    ns = rec.get('node_source')
    return isinstance(ns, dict) and ns.get('bucket_bb') is not None


def audit(path=blindwar_shadow.DEFAULT_LOG, records=None):
    rows = records if records is not None else blindwar_shadow.load_records(path)
    errors = [r for r in rows if r.get('kind') == 'blindwar_shadow_error']
    records = [r for r in rows if r.get('kind') == 'blindwar_shadow']
    abstentions = [r for r in rows if r.get('kind') == 'abstention']
    by_subtype = {}
    buckets = defaultdict(list)
    for rec in records:
        buckets[rec.get('subtype') or 'desconhecido'].append(rec)
    for k, recs in sorted(buckets.items()):
        by_subtype[k] = _compare(recs)
    iso_band_logados = sum(1 for r in records if r.get('iso_band_shadow'))
    node_proprio_logados = sum(1 for r in records if _node_logado(r))
    abst_por_motivo = dict(Counter(r.get('reason') or 'desconhecido' for r in abstentions))
    abst_por_subtype = dict(Counter(r.get('subtype') or 'desconhecido' for r in abstentions))
    ts = sorted(r.get('ts') for r in records if r.get('ts'))
    return {'overall': _compare(records), 'by_subtype': by_subtype,
            'coverage': {'n_spots': len(records),
                         'iso_band_logados': iso_band_logados,
                         'node_proprio_logados': node_proprio_logados,
                         'abstencoes': len(abstentions),
                         'abstencoes_por_motivo': abst_por_motivo,
                         'abstencoes_por_subtype': abst_por_subtype,
                         'errors_persisted': len(errors),
                         'first_ts': ts[0] if ts else None, 'last_ts': ts[-1] if ts else None}}


def _fmt(cmp):
    out = ['    %-12s %10s %10s %8s %8s' % ('ação', 'política', 'realizada', 'delta', 'n')]
    for a, m in cmp['per_action'].items():
        out.append('    %-12s %10.4f %10.4f %+8.4f %8d'
                   % (a, m['policy_freq'], m['realized_freq'], m['delta'], m['realized_count']))
    out.append('    L1 = %.4f sobre %d spots' % (cmp['l1_distance'], cmp['n']))
    return '\n'.join(out)


def format_report(res):
    cov = res['coverage']
    out = ['=' * 66, 'RELATÓRIO — SOMBRA DO BLIND WAR (BB×SB, replay do auditor)', '=' * 66, '',
           'COBERTURA', '  spots logados ............ %d' % cov['n_spots'],
           '  iso-band logados (compl.2) %d' % cov['iso_band_logados'],
           '  nó próprio BB vs raise (c.1) %d  [solver EXPORTADO, logado em sombra]' % cov['node_proprio_logados'],
           '  abstenções (cobertura) ... %d  %s' % (cov['abstencoes'], cov['abstencoes_por_motivo'] or ''),
           '  erros fail-closed ........ %d (persistidos; decisão viva nunca quebrou)' % cov['errors_persisted'],
           '  período .................. %s -> %s' % (cov['first_ts'], cov['last_ts']), '']
    if not cov['n_spots'] and not cov['abstencoes']:
        out.append('(sem spots logados ainda — rode uma sessão viva com a sombra ligada)')
        return '\n'.join(out)
    if cov['n_spots']:
        out += ['GERAL', _fmt(res['overall']), '', 'POR SUBTYPE']
        for k, cmp in res['by_subtype'].items():
            out += ['  [%s]' % k, _fmt(cmp), '']
    out += ['COMPLEMENTOS (SOMBRA, não armados):',
            '  (2) banda de iso 3–4× indexada por stack — logada ao lado do size atual.',
            '  (1) nó próprio "BB vs raise do SB" — solver EXPORTADO (cap16), por bucket '
            '25/40/100bb;',
            '      substitui a defesa genérica nesse nó. "—" impresso = ação omitida (nulo).',
            '  MAPA DE COBERTURA: abstenções por subtype = %s (onde o motor não opina).'
            % (cov['abstencoes_por_subtype'] or '{}')]
    return '\n'.join(out)


if __name__ == '__main__':
    p = sys.argv[1] if len(sys.argv) > 1 else blindwar_shadow.DEFAULT_LOG
    print(format_report(audit(p)))
