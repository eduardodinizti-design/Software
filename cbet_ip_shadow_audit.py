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
    """Separa registros de decisão dos registros de erro do hook (fail-closed)."""
    decis = [r for r in records if r.get('event') != 'hook_exception']
    erros = [r for r in records if r.get('event') == 'hook_exception']
    return decis, erros


def _dist(records):
    """Distribuição de `recommended` (freq realizada de cada ação)."""
    n = len(records)
    cnt = Counter(r.get('recommended') for r in records if r.get('recommended'))
    return {'n': n, 'freq': {a: round(c / n, 4) for a, c in cnt.most_common()} if n else {},
            'counts': dict(cnt.most_common())}


def audit(path=cbet_ip_shadow.DEFAULT_LOG, records=None):
    records = records if records is not None else cbet_ip_shadow.load_records(path)
    decis, erros = _split(records)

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
                     'distinct_hands': len(hands), 'distinct_boards': len(boards),
                     'first_ts': ts[0] if ts else None, 'last_ts': ts[-1] if ts else None},
        'overall': _dist(decis),
        'by_texture': {k: _dist(v) for k, v in sorted(by_tex.items())},
        'by_v2_node': {k: _dist(v) for k, v in sorted(by_node.items())},
    }


def _fmt_dist(d):
    if not d['n']:
        return '      (sem spots)'
    return '      ' + ', '.join('%s %.0f%% (%d)' % (a, 100 * f, d['counts'][a])
                                for a, f in d['freq'].items())


def format_report(res):
    cov = res['coverage']
    out = ['=' * 66,
           'RELATÓRIO — SOMBRA C-BET IP (c-bet em posição no flop)',
           'Frequência REALIZADA de c-bet (bet×check), por textura e NÓS v2',
           '=' * 66, '',
           'COBERTURA',
           '  spots logados ...... %d' % cov['n_spots'],
           '  exceções do hook ... %d  (fail-closed: contadas, nunca propagadas)' % cov['hook_exceptions'],
           '  mãos / boards ...... %d / %d' % (cov['distinct_hands'], cov['distinct_boards']),
           '  período ............ %s -> %s' % (cov['first_ts'], cov['last_ts']), '']
    if not cov['n_spots']:
        out.append('(sem spots logados — rode uma sessão viva com a sombra ligada)')
        return '\n'.join(out)
    out += ['GERAL (distribuição de c-bet)', _fmt_dist(res['overall']), '',
            'POR TEXTURA DE BOARD']
    for tex, d in res['by_texture'].items():
        out += ['  [%s] n=%d' % (tex, d['n']), _fmt_dist(d)]
    out += ['', 'POR NÓ v2 (SEPARADO — freqs diferem; não dobrar)']
    for node, d in res['by_v2_node'].items():
        out += ['  [%s] n=%d' % (node, d['n']), _fmt_dist(d)]
    out += ['', 'LEITURA: a sombra mede a frequência de c-bet IP do motor por grupo. Os nós v2',
            '(par_baixo_mais_draw / oesd) ficam SEPARADOS p/ a homologação da Camille decidir',
            'se o motor precisa de nós próprios. Política = massa pontual (motor determinístico).']
    return '\n'.join(out)


if __name__ == '__main__':
    path = sys.argv[1] if len(sys.argv) > 1 else cbet_ip_shadow.DEFAULT_LOG
    print(format_report(audit(path)))
