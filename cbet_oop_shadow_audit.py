"""Auditor de REPLAY da sombra do C-BET OOP (Camille 14/12) — prova de fechamento.

Lê os spots reais logados por `cbet_oop_shadow` e reporta a FREQUÊNCIA REALIZADA das ações
(bet×check...) em spots de c-bet OOP — GERAL, por TEXTURA de board, e por CLASSE DE MÃO feita
(`hand_class`). Motor pós-flop determinístico => política = massa pontual; o valor é a
DISTRIBUIÇÃO de c-bet por grupo. Expõe o contador de exceções do hook (fail-closed). READ-ONLY.

Uso: python cbet_oop_shadow_audit.py [caminho.jsonl]
"""
import sys
from collections import Counter, defaultdict

import cbet_oop_shadow


def _split(records):
    decis = [r for r in records if r.get('event') not in ('hook_exception', 'abstention')]
    erros = [r for r in records if r.get('event') == 'hook_exception']
    absten = [r for r in records if r.get('event') == 'abstention']
    return decis, erros, absten


def _abstention_map(absten):
    """MAPA DE COBERTURA: onde o motor NÃO opinou, por motivo/textura/classe de mão.
    SEPARADO da política — não polui a frequência realizada."""
    return {
        'n': len(absten),
        'by_reason': dict(Counter(r.get('reason') or '?' for r in absten).most_common()),
        'by_texture': dict(Counter((r.get('board_texture') or 'desconhecida') for r in absten).most_common()),
        'by_hand_class': dict(Counter((r.get('hand_class') or 'desconhecida') for r in absten).most_common()),
    }


def _dist(records):
    n = len(records)
    cnt = Counter(r.get('recommended') for r in records if r.get('recommended'))
    return {'n': n, 'freq': {a: round(c / n, 4) for a, c in cnt.most_common()} if n else {},
            'counts': dict(cnt.most_common())}


def audit(path=cbet_oop_shadow.DEFAULT_LOG, records=None):
    records = records if records is not None else cbet_oop_shadow.load_records(path)
    decis, erros, absten = _split(records)

    by_tex = defaultdict(list)
    by_hand = defaultdict(list)
    for r in decis:
        by_tex[r.get('board_texture') or 'desconhecida'].append(r)
        by_hand[r.get('hand_class') or 'desconhecida'].append(r)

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
        'by_hand_class': {k: _dist(v) for k, v in sorted(by_hand.items())},
        'abstention': _abstention_map(absten),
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
    return ['MAPA DE COBERTURA — ABSTENÇÕES (motor sem opinião; SEPARADO da política)',
            '  total .............. %d' % amap['n'],
            '  por motivo ......... ' + (', '.join('%s=%d' % (k, v) for k, v in amap['by_reason'].items()) or '-'),
            '  por textura ........ ' + (', '.join('%s=%d' % (k, v) for k, v in amap['by_texture'].items()) or '-'),
            '  por classe de mão .. ' + (', '.join('%s=%d' % (k, v) for k, v in amap['by_hand_class'].items()) or '-'),
            '']


def format_report(res):
    cov = res['coverage']
    out = ['=' * 66,
           'RELATÓRIO — SOMBRA C-BET OOP (c-bet fora de posição no flop)',
           'Frequência REALIZADA de c-bet (bet×check), por textura e classe de mão',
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
    out += ['', 'POR CLASSE DE MÃO FEITA']
    for hc, d in res['by_hand_class'].items():
        out += ['  [%s] n=%d' % (hc, d['n']), _fmt_dist(d)]
    out += ['', 'LEITURA: a sombra mede a frequência de c-bet OOP do motor por grupo (é c-bet,',
            'não donk: o hero é o agressor pré). Política = massa pontual (motor determinístico).',
            'Os nós v2 (par baixo+draw/OESD) são decisão da Camille só p/ o c-bet IP — não aqui.']
    return '\n'.join(out)


# ===========================================================================
# CENSO sobre o CORPUS CURADO (offline, read-only) — régua homologada
# ===========================================================================
# Replaya os nós cbet-OOP de LIDER no FLOP do corpus do guia (fixtures/
# guia_posflop_fixtures.json, seção 'cbet_oop') pela decisão VIVA
# (postflop_advisor.advise_postflop), passa cada resultado pelo sidecar
# (cbet_oop_shadow.build_record / is_cbet_oop_spot) e CLASSIFICA a divergência
# da decisão viva contra a AÇÃO ENSINADA do guia pela RÉGUA HOMOLOGADA:
#   - solver/guia nos marginais;
#   - agressão extra OOP só com PORTÃO DE VILÃO (sem read => guia manda);
#   - freio vs station/desconhecido (motor que CHECA onde guia aposta é freio).
# NÃO edita o motor nem o guia — só os importa (read-only). Determinístico.

import os

CORPUS_DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              'fixtures', 'guia_posflop_fixtures.json')

# baldes do scorecard: AGGRO/CHECK/CALL/FOLD (sc.bucket). made de VALOR p/ a régua.
_VALUE_MADE = frozenset({'overpair', 'top_pair', 'two_pair', 'set', 'trips',
                         'straight', 'flush', 'full_house', 'quads',
                         'straight_flush'})


def _made_tier(hero, board):
    """Classifica a mão feita do hero p/ a régua: 'valor' (made top_pair+),
    'semibluff' (draw forte: flush-draw ou >=8 outs) ou 'ar' (resto). Fecha
    em 'ar' na dúvida. (made, outs) extra p/ auditoria."""
    try:
        import postflop_eval as pe
        st = pe.hand_strength(hero, board) or {}
    except Exception:   # noqa: BLE001
        return ('ar', 'desconhecida', 0)
    made = st.get('made')
    outs = st.get('outs') or 0
    draws = st.get('draws') or {}
    if made in _VALUE_MADE:
        return ('valor', made, outs)
    if draws.get('flush_draw') or outs >= 8:
        return ('semibluff', made, outs)
    return ('ar', made, outs)


def _classify_divergence(gbucket, abucket, tier, guia_action):
    """Nomeia o tipo de divergência pela RÉGUA HOMOLOGADA. Devolve None se concorda."""
    if abucket == gbucket:
        return None
    if abucket == 'ABSTAIN':
        return 'abstencao_motor'
    # motor FREIA (check/fold) onde o guia é AGGRO -> conforme a régua do freio
    if gbucket == 'AGGRO' and abucket in ('CHECK', 'FOLD'):
        return 'freio_oop_conforme_regua'
    if gbucket == 'CALL' and abucket == 'FOLD':
        return 'overfold'
    # motor APOSTA (AGGRO) onde o guia CHECA/paga/folda -> sobre-agressão OOP sem portão
    if abucket == 'AGGRO':
        sufixo = '_vs_checkfold' if (guia_action or '').lower() == 'check_fold' else ''
        return 'sobreagressao_%s_sem_portao%s' % (tier, sufixo)
    return 'outro_%s_vs_%s' % (gbucket, abucket)


def census_corpus(corpus_path=CORPUS_DEFAULT, records_out=None):
    """CENSO da família cbet-OOP sobre o corpus curado. READ-ONLY. Devolve dict
    com concordância, divergências pela régua (contagem por tipo), por textura e
    por classe de mão, mais a lista dos spots divergentes."""
    import json as _json
    import scorecard_guia_posflop as sc
    import postflop_advisor as pa
    import cbet_oop_shadow as cs

    with open(corpus_path, 'r', encoding='utf-8') as fh:
        data = _json.load(fh)

    n_total = n_leader = n_spot = 0
    agree = 0
    div_by_type = Counter()
    by_tex = Counter()
    by_tex_agree = Counter()
    by_hand = Counter()
    by_hand_agree = Counter()
    rec_dist = Counter()
    divergent = []

    for fx in data:
        if fx.get('section') != 'cbet_oop' or fx.get('street') != 'FLOP':
            continue
        n_total += 1
        spot = sc.classify_spot(fx)
        if spot['facing']:                 # só nós de LIDER (to_call==0)
            continue
        n_leader += 1
        ts, kw = sc.build_state(fx, spot)
        adv = pa.advise_postflop(ts, fx['hand'], fx['board'], **kw)
        if not isinstance(adv, dict):
            continue
        ts2 = dict(ts, board=fx['board'])  # o vivo traz o board no state; injeta p/ o sidecar
        if not cs.is_cbet_oop_spot(table_state=ts2, board=fx['board'],
                                   street='FLOP', aggressor=kw['aggressor']):
            continue                       # não é c-bet OOP comprovado (IP/posição incerta)
        n_spot += 1
        rc = cs.build_record(adv, table_state=ts2, hero=fx['hand'], board=fx['board'],
                             street='FLOP', aggressor=kw['aggressor']) or {}
        if records_out is not None and rc:
            records_out.append(rc)
        tex = rc.get('board_texture') or 'desconhecida'
        rec = adv.get('recommended')
        status = adv.get('status')
        tier, made, outs = _made_tier(fx['hand'], fx['board'])
        gbucket = sc.bucket(sc.guia_family(fx['action'], spot['facing']))
        if status != 'ADVICE' or not rec:
            abucket = 'ABSTAIN'
        else:
            abucket = sc.bucket(sc.adv_family(rec))
            rec_dist[rec] += 1
        by_tex[tex] += 1
        by_hand[tier] += 1
        dtype = _classify_divergence(gbucket, abucket, tier, fx.get('action'))
        if dtype is None:
            agree += 1
            by_tex_agree[tex] += 1
            by_hand_agree[tier] += 1
        else:
            div_by_type[dtype] += 1
            divergent.append({
                'board': ''.join(fx['board']), 'hero': ''.join(fx['hand']),
                'guia_action': fx.get('action'), 'guia_bucket': gbucket,
                'motor_rec': rec, 'motor_bucket': abucket,
                'tier': tier, 'made': made, 'outs': outs, 'texture': tex,
                'div_type': dtype,
            })

    return {
        'corpus': os.path.basename(corpus_path),
        'n_corpus_cbet_oop_flop': n_total,
        'n_leader': n_leader,
        'n_spots': n_spot,
        'concordancia': {'agree': agree, 'total': n_spot,
                         'pct': round(100.0 * agree / n_spot, 1) if n_spot else 0.0},
        'rec_dist': dict(rec_dist.most_common()),
        'div_by_type': dict(div_by_type.most_common()),
        'by_texture': {t: {'agree': by_tex_agree[t], 'total': by_tex[t]}
                       for t in sorted(by_tex)},
        'by_tier': {t: {'agree': by_hand_agree[t], 'total': by_hand[t]}
                    for t in sorted(by_hand)},
        'divergent': divergent,
    }


def format_census(res):
    out = ['=' * 70,
           'CENSO — família cbet-OOP sobre o corpus curado (régua homologada)',
           'decisão VIVA (advise_postflop) × ação ENSINADA do guia, via sidecar',
           '=' * 70, '',
           'corpus ............... %s' % res['corpus'],
           'nós cbet_oop FLOP .... %d  (leader/to_call==0: %d)'
           % (res['n_corpus_cbet_oop_flop'], res['n_leader']),
           'spots c-bet OOP ...... %d  (is_cbet_oop_spot confirmado)' % res['n_spots'],
           'decisão viva ......... ' + (', '.join('%s=%d' % (a, c)
                                        for a, c in res['rec_dist'].items()) or '-'),
           '']
    c = res['concordancia']
    out += ['CONCORDÂNCIA (viva × guia, por balde AGGRO/CHECK/CALL/FOLD)',
            '  %d/%d = %.1f%%' % (c['agree'], c['total'], c['pct']), '',
            'DIVERGÊNCIAS pela RÉGUA HOMOLOGADA (contagem por tipo)']
    if not res['div_by_type']:
        out.append('  (nenhuma)')
    for t, n in res['div_by_type'].items():
        out.append('  %-42s %d' % (t, n))
    out += ['', 'POR TEXTURA (concorda/total)']
    for t, d in res['by_texture'].items():
        out.append('  %-14s %d/%d' % (t, d['agree'], d['total']))
    out += ['', 'POR TIER DA MÃO (concorda/total)']
    for t, d in res['by_tier'].items():
        out.append('  %-12s %d/%d' % (t, d['agree'], d['total']))
    out += ['', 'SPOTS DIVERGENTES']
    for r in res['divergent']:
        out.append('  board=%-8s hero=%-5s guia=%-11s motor=%-5s tier=%-9s outs=%-2s | %s'
                   % (r['board'], r['hero'], r['guia_action'], r['motor_rec'],
                      r['tier'], r['outs'], r['div_type']))
    out += ['',
            'LEITURA (régua): motor que CHECA onde o guia aposta = FREIO OOP (conforme a',
            'régua: freio vs station/desconhecido). Motor que APOSTA onde o guia checa/folda',
            '= sobre-agressão OOP SEM PORTÃO DE VILÃO — offline não há read, então o guia',
            '(solver/ensino) manda; itemizada por tier (valor/semibluff/ar). O portão de',
            'vilão (tags/villain_stats, F11) é a pendência que legitimaria a agressão extra.']
    return '\n'.join(out)


if __name__ == '__main__':
    args = sys.argv[1:]
    if args and args[0] == '--census':
        corpus = args[1] if len(args) > 1 else CORPUS_DEFAULT
        print(format_census(census_corpus(corpus)))
    else:
        path = args[0] if args else cbet_oop_shadow.DEFAULT_LOG
        print(format_report(audit(path)))
