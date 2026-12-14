"""Auditor de REPLAY da sombra do C-BET IP (Camille 14/12) — prova de fechamento.

Lê os spots reais logados por `cbet_ip_shadow` e reporta a FREQUÊNCIA REALIZADA das ações
(bet×check...) em spots de c-bet IP — GERAL, por TEXTURA de board, e pelos NÓS v2
(par_baixo_mais_draw / oesd / base) SEPARADAMENTE (decisão Camille: freqs diferem). Como o
motor pós-flop é determinístico (política = massa pontual), "realizada × política" é trivial
por registro; o valor é a DISTRIBUIÇÃO de c-bet por grupo. Expõe também o contador de
exceções do hook (fail-closed). READ-ONLY.

Uso: python cbet_ip_shadow_audit.py [caminho.jsonl]
"""
import sys
from collections import Counter, defaultdict

import cbet_ip_shadow


def _split(records):
    """Separa decisões, erros do hook (fail-closed) e abstenções (mapa de cobertura)."""
    decis = [r for r in records if r.get('event') not in ('hook_exception', 'abstention')]
    erros = [r for r in records if r.get('event') == 'hook_exception']
    absten = [r for r in records if r.get('event') == 'abstention']
    return decis, erros, absten


def _abstention_map(absten):
    """MAPA DE COBERTURA: onde o motor NÃO opinou (abstenção), por motivo/textura/nó v2.
    SEPARADO da política — não polui a frequência realizada."""
    return {
        'n': len(absten),
        'by_reason': dict(Counter(r.get('reason') or '?' for r in absten).most_common()),
        'by_texture': dict(Counter((r.get('board_texture') or 'desconhecida') for r in absten).most_common()),
        'by_v2_node': dict(Counter((r.get('v2_node') or 'base') for r in absten).most_common()),
    }


def _dist(records):
    """Distribuição de `recommended` (freq realizada de cada ação)."""
    n = len(records)
    cnt = Counter(r.get('recommended') for r in records if r.get('recommended'))
    return {'n': n, 'freq': {a: round(c / n, 4) for a, c in cnt.most_common()} if n else {},
            'counts': dict(cnt.most_common())}


def _v2_motor_action(node):
    """Lê a política v2 DO PRÓPRIO MOTOR p/ este nó (auditor RE-RODADO sobre o motor, não
    cópia): dict {action, proveniencia, n_solver, dist} ou None se o nó não é próprio."""
    try:
        import postflop_advisor as pa
        spec = pa._CBET_IP_V2_NODES.get(node)
        if not spec:
            return None
        action, _ = pa._cbet_ip_v2_recommended(spec['dist'])
        return {'action': action, 'proveniencia': spec['proveniencia'],
                'n_solver': spec['n_solver'], 'dist': dict(spec['dist'])}
    except Exception:   # noqa: BLE001
        return None


def _v2_node_rerun(decis):
    """RE-RODA o motor sobre os spots logados: por nó próprio v2, compara a ação do motor
    SEM os nós (base `recommended` do registro) × COM os nós (política v2 DERIVADA do SOLVER
    cap2) e mede a DIVERGÊNCIA, carimbando a proveniência POR NÓ. n=0 num nó = nó não
    observado nestes spots."""
    nodes = {}
    for node in ('par_baixo_mais_draw', 'oesd'):
        recs = [r for r in decis if r.get('v2_node') == node and r.get('recommended')]
        mv = _v2_motor_action(node) or {}
        v2_action = mv.get('action')
        base = Counter(r.get('recommended') for r in recs)
        n = len(recs)
        diverge = sum(c for a, c in base.items() if a != v2_action)
        nodes[node] = {'n': n, 'motor_v2_action': v2_action,
                       'proveniencia': mv.get('proveniencia'), 'n_solver': mv.get('n_solver'),
                       'dist': mv.get('dist'), 'base_sem_v2': dict(base.most_common()),
                       'diverge_vs_base': diverge,
                       'diverge_rate': round(diverge / n, 4) if n else None}
    return {'proveniencia': 'SOLVER-exemplo/construção POR NÓ (cap2; ver d2c_derive_cbet_ip_v2.py)',
            'flag': 'NVT_CBET_IP_V2_NODES (default OFF)',
            'nota_g3': 'par_baixo no flop = third_pair OU underpair ABAIXO da menor carta do '
                       'board (G3 Camille) — ALCANÇÁVEL no flop; second_pair fica fora.',
            'gap': 'corpus SOLVER do cap2 fino p/ estes sub-nós (N=2 e N=3) -> carimbo '
                   "'construção'; política por nó pende de mais exemplos SOLVER.",
            'nodes': nodes}


def audit(path=cbet_ip_shadow.DEFAULT_LOG, records=None):
    records = records if records is not None else cbet_ip_shadow.load_records(path)
    decis, erros, absten = _split(records)

    by_tex = defaultdict(list)
    by_node = defaultdict(list)
    for r in decis:
        by_tex[r.get('board_texture') or 'desconhecida'].append(r)
        by_node[r.get('v2_node') or 'base'].append(r)

    hands = {r.get('hero_cards') for r in decis if r.get('hero_cards')}
    boards = {r.get('board') for r in decis if r.get('board')}
    ts = sorted(r.get('ts') for r in decis if r.get('ts'))
    return {
        'coverage': {'n_spots': len(decis), 'hook_exceptions': len(erros),
                     'abstentions': len(absten),
                     'distinct_hands': len(hands), 'distinct_boards': len(boards),
                     'first_ts': ts[0] if ts else None, 'last_ts': ts[-1] if ts else None},
        'overall': _dist(decis),
        'by_texture': {k: _dist(v) for k, v in sorted(by_tex.items())},
        'by_v2_node': {k: _dist(v) for k, v in sorted(by_node.items())},
        'abstention': _abstention_map(absten),
        'v2_node_rerun': _v2_node_rerun(decis),
    }


def _fmt_dist(d):
    if not d['n']:
        return '      (sem spots)'
    return '      ' + ', '.join('%s %.0f%% (%d)' % (a, 100 * f, d['counts'][a])
                                for a, f in d['freq'].items())


def _fmt_abstention(amap):
    """Seção MAPA DE COBERTURA (abstenções). Vazia se não houve abstenção."""
    if not amap['n']:
        return []
    out = ['MAPA DE COBERTURA — ABSTENÇÕES (motor sem opinião; SEPARADO da política)',
           '  total .............. %d' % amap['n'],
           '  por motivo ......... ' + (', '.join('%s=%d' % (k, v) for k, v in amap['by_reason'].items()) or '-'),
           '  por textura ........ ' + (', '.join('%s=%d' % (k, v) for k, v in amap['by_texture'].items()) or '-'),
           '  por nó v2 .......... ' + (', '.join('%s=%d' % (k, v) for k, v in amap['by_v2_node'].items()) or '-'),
           '']
    return out


def _fmt_v2_rerun(rr):
    """Seção AUDITOR RE-RODADO: nós próprios v2 no motor (COM v2 × SEM v2), por nó."""
    out = ['', 'AUDITOR RE-RODADO — NÓS PRÓPRIOS v2 NO MOTOR (COM v2 × SEM v2)',
           '  flag ............... %s' % rr['flag'],
           '  proveniência ....... %s' % rr['proveniencia']]
    for node, d in rr['nodes'].items():
        base = ', '.join('%s=%d' % (a, c) for a, c in d['base_sem_v2'].items()) or '-'
        rate = ('%.0f%%' % (100 * d['diverge_rate'])) if d['diverge_rate'] is not None else '-'
        dist = ', '.join('%s=%.2f' % (a, f) for a, f in (d.get('dist') or {}).items()) or '-'
        out += ['  [%s] n=%d  motor_v2=%s  prov=%s (N_solver=%s)  dist{%s}'
                % (node, d['n'], d['motor_v2_action'], d.get('proveniencia'),
                   d.get('n_solver'), dist),
                '        base(sem v2): %s  divergência=%d (%s)' % (base, d['diverge_vs_base'], rate)]
    out += ['  G3: %s' % rr['nota_g3'], '  GAP: %s' % rr['gap']]
    return out


def format_report(res):
    cov = res['coverage']
    out = ['=' * 66,
           'RELATÓRIO — SOMBRA C-BET IP (c-bet em posição no flop)',
           'Frequência REALIZADA de c-bet (bet×check), por textura e NÓS v2',
           '=' * 66, '',
           'COBERTURA',
           '  spots logados ...... %d' % cov['n_spots'],
           '  abstenções ......... %d  (motor sem opinião — mapa de cobertura)' % cov.get('abstentions', 0),
           '  exceções do hook ... %d  (fail-closed: contadas, nunca propagadas)' % cov['hook_exceptions'],
           '  mãos / boards ...... %d / %d' % (cov['distinct_hands'], cov['distinct_boards']),
           '  período ............ %s -> %s' % (cov['first_ts'], cov['last_ts']), '']
    out += _fmt_abstention(res['abstention'])
    if not cov['n_spots']:
        if not res['abstention']['n']:
            out.append('(sem spots logados — rode uma sessão viva com a sombra ligada)')
        return '\n'.join(out)
    out += ['GERAL (distribuição de c-bet)', _fmt_dist(res['overall']), '',
            'POR TEXTURA DE BOARD']
    for tex, d in res['by_texture'].items():
        out += ['  [%s] n=%d' % (tex, d['n']), _fmt_dist(d)]
    out += ['', 'POR NÓ v2 (SEPARADO — freqs diferem; não dobrar)']
    for node, d in res['by_v2_node'].items():
        out += ['  [%s] n=%d' % (node, d['n']), _fmt_dist(d)]
    out += _fmt_v2_rerun(res['v2_node_rerun'])
    out += ['', 'LEITURA: a sombra mede a frequência de c-bet IP do motor por grupo. Os nós v2',
            '(par_baixo_mais_draw / oesd) ficam SEPARADOS p/ a homologação da Camille decidir',
            'se o motor precisa de nós próprios. Política = massa pontual (motor determinístico).']
    return '\n'.join(out)


if __name__ == '__main__':
    path = sys.argv[1] if len(sys.argv) > 1 else cbet_ip_shadow.DEFAULT_LOG
    print(format_report(audit(path)))
