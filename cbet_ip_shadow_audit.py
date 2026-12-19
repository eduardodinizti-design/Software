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


# ===========================================================================
# CENSO DA FAMÍLIA c-bet IP SOBRE O CORPUS REAL (F63 — ataque às 7 famílias).
#
# Motor de MEDIÇÃO (não decisão): roda o `advise_postflop` (motor COMPARTILHADO, read-only)
# sobre os spots de c-bet IP do corpus curado do guia (fixtures/guia_posflop_fixtures.json,
# seção 'cbet_ip', LÍDER no FLOP = hero IP com iniciativa, to_call=0), passa o resultado pelo
# sidecar `cbet_ip_shadow.build_record` (a MESMA detecção/registro do vivo) e cruza a
# RECOMENDAÇÃO DO SIDECAR (= recommended do motor, massa pontual) × a AÇÃO VIVA/ENSINADA do
# corpus (`fx['action']`). Classifica as divergências pela RÉGUA HOMOLOGADA:
#   - solver nos marginais  : spot de fonte SOLVER (scenario 'SOLVER …') é o alvo marginal;
#                             divergência ali = sidecar vs solver.
#   - agressão extra só com PORTÃO DE VILÃO : sidecar='bet' onde o guia ensina 'check' e o
#                             motor NÃO tem leitura de vilão (corpus é single-frame) = agressão
#                             extra SEM portão → bandeira.
#   - freio vs station/desconhecido : sidecar='check' onde o guia ensina 'bet' = freio
#                             conservador (aceitável vs desconhecido).
# READ-ONLY, OFFLINE. Não arma, não toca a linha viva nem o pack.
# ===========================================================================
def _action_family(action):
    """Família da ação do LADO LÍDER: 'bet' | 'check' | 'outro'. check_call/fold/raise do
    nó de check colapsam em 'check' (a DECISÃO de liderança é checar)."""
    a = (action or '').strip().lower()
    if a == 'bet':
        return 'bet'
    if a in ('check', 'check_call', 'check_fold', 'check_raise'):
        return 'check'
    return 'outro' if a else None


def _fonte(fx):
    """Fonte do exemplo: 'solver' (dump de solver) ou 'situacao' (situação ensinada)."""
    sc = str(fx.get('scenario') or '')
    return 'solver' if sc.strip().upper().startswith('SOLVER') else 'situacao'


def _diverg_regua(ação_viva, rec_sidecar, *, has_villain_gate):
    """Classifica a divergência (ação_viva × rec_sidecar) pela RÉGUA HOMOLOGADA. Devolve
    (concorda:bool, tipo:str)."""
    gv = _action_family(ação_viva)
    gs = _action_family(rec_sidecar)
    if gv is None or gs is None:
        return (False, 'indeterminado')
    if gv == gs:
        return (True, 'concorda')
    # divergência: classifica por DIREÇÃO + régua
    if gs == 'bet' and gv == 'check':
        # sidecar mais agressivo. régua: agressão extra SÓ com portão de vilão.
        return (False, 'agressao_extra_com_portao' if has_villain_gate
                else 'agressao_extra_sem_portao')
    if gs == 'check' and gv == 'bet':
        # sidecar mais passivo: freio conservador (régua: freio vs station/desconhecido).
        return (False, 'freio_vs_desconhecido')
    return (False, 'acao_diferente')


def corpus_census(corpus_path=None, *, env_shadow_on=True):
    """Censo da família c-bet IP sobre o corpus curado. Devolve dict com a tabela ação viva ×
    sidecar, concordância, divergências por tipo, e quebras por textura/nó v2/fonte."""
    import os as _os
    import json as _json
    import scorecard_guia_posflop as sc
    import postflop_advisor as pa

    path = corpus_path or sc.CORPUS
    with open(path, 'r', encoding='utf-8') as fh:
        data = _json.load(fh)

    rows, abst, erros = [], [], 0
    cross = Counter()               # (ação_viva_fam, sidecar_fam) -> n
    diverg = Counter()              # tipo de divergência -> n
    by_tex = defaultdict(lambda: Counter())
    by_node = defaultdict(lambda: Counter())
    by_fonte = defaultdict(lambda: {'n': 0, 'concorda': 0})

    for fx in data:
        if fx.get('section') != 'cbet_ip':
            continue
        if fx.get('street') != 'FLOP':
            continue
        spot = sc.classify_spot(fx)
        if spot['facing']:                       # só nós de LÍDER (c-bet IP)
            continue
        ts, kw = sc.build_state(fx, spot)
        try:
            adv = pa.advise_postflop(ts, fx['hand'], fx['board'], **kw)
        except Exception:                        # noqa: BLE001 — diagnóstico
            erros += 1
            continue
        if not isinstance(adv, dict):
            erros += 1
            continue
        ts2 = dict(ts, board=fx['board'])
        # confirma que o sidecar RECONHECE o spot como c-bet IP (mesma detecção do vivo):
        if not cbet_ip_shadow.is_cbet_ip_spot(table_state=ts2, board=fx['board'],
                                              street='FLOP', aggressor=spot['aggressor']):
            continue
        rec = cbet_ip_shadow.build_record(adv, table_state=ts2, hero=fx['hand'],
                                          board=fx['board'], street='FLOP',
                                          aggressor=spot['aggressor'])
        fonte = _fonte(fx)
        if rec is None:                          # motor sem opinião (abstenção) p/ este spot
            abst.append({'hand': ''.join(fx['hand']), 'board': ''.join(fx['board']),
                         'acao_viva': fx.get('action'), 'fonte': fonte,
                         'status': adv.get('status')})
            continue
        sidecar_rec = rec['recommended']
        acao_viva = fx.get('action')
        caveats = rec.get('overlays', {}).get('caveats') or []
        # "portão de vilão" = o motor engajou uma LEITURA AFIRMATIVA de vilão (exploit/station/
        # fold-happy/gate) neste spot. CUIDADO: 'SINGLE_FRAME_NO_VILLAIN_MODEL' é o DISCLAIMER
        # de que NÃO há modelo de vilão — é o oposto de um portão. No corpus single-frame o
        # motor nunca traz portão; a régua expõe exatamente isso (agressão extra sem portão).
        _CU = [c.upper() for c in caveats]
        _no_model = any(('NO_VILLAIN' in c) or ('SINGLE_FRAME' in c) or ('NO_READ' in c)
                        for c in _CU)
        _gate_mark = any(('VILLAIN_GATE' in c) or ('VILAO_GATE' in c) or ('PORTAO' in c)
                         or ('EXPLOIT' in c) or ('STATION' in c) or ('FOLD_HAPPY' in c)
                         or ('READ_' in c) for c in _CU)
        has_gate = _gate_mark and not _no_model
        concorda, tipo = _diverg_regua(acao_viva, sidecar_rec, has_villain_gate=has_gate)
        gv, gs = _action_family(acao_viva), _action_family(sidecar_rec)
        cross[(gv, gs)] += 1
        if not concorda:
            diverg[tipo] += 1
        tex = rec.get('board_texture') or 'desconhecida'
        node = rec.get('v2_node') or 'base'
        by_tex[tex][gs] += 1
        by_node[node][gs] += 1
        by_fonte[fonte]['n'] += 1
        by_fonte[fonte]['concorda'] += 1 if concorda else 0
        rows.append({'hand': ''.join(fx['hand']), 'board': ''.join(fx['board']),
                     'acao_viva': acao_viva, 'sidecar': sidecar_rec,
                     'concorda': concorda, 'tipo': tipo, 'fonte': fonte,
                     'texture': tex, 'v2_node': node, 'has_gate': has_gate})

    n = len(rows)
    n_conc = sum(1 for r in rows if r['concorda'])
    return {
        'n_spots': n,
        'abstentions': abst,
        'parse_errors': erros,
        'concordancia': {'n': n, 'concorda': n_conc,
                         'pct': round(100.0 * n_conc / n, 1) if n else None},
        'cross': {('%s/%s' % (gv or '?', gs or '?')): c for (gv, gs), c in cross.most_common()},
        'divergencias': dict(diverg.most_common()),
        'by_texture': {t: dict(c.most_common()) for t, c in sorted(by_tex.items())},
        'by_v2_node': {nd: dict(c.most_common()) for nd, c in sorted(by_node.items())},
        'by_fonte': {f: dict(v, pct=round(100.0 * v['concorda'] / v['n'], 1) if v['n'] else None)
                     for f, v in by_fonte.items()},
        'rows': rows,
    }


def format_census(res):
    L = ['=' * 70,
         'CENSO F63 — FAMÍLIA c-bet IP (c-bet em posição no flop) · corpus curado do guia',
         'motor: advise_postflop (compartilhado, read-only) × sidecar cbet_ip_shadow',
         '=' * 70, '',
         'Nº DE SPOTS (c-bet IP, líder, FLOP) ..... %d   [abstenções do motor: %d · erros: %d]'
         % (res['n_spots'], len(res['abstentions']), res['parse_errors']), '',
         'AÇÃO VIVA/ENSINADA × RECOMENDAÇÃO DO SIDECAR (viva/sidecar → n)']
    for k, c in res['cross'].items():
        L.append('  %-16s %d' % (k, c))
    cc = res['concordancia']
    L += ['', 'CONCORDÂNCIA (sidecar == ação viva) ..... %s%% (%d/%d)'
          % (cc['pct'], cc['concorda'], cc['n']), '',
          'DIVERGÊNCIAS PELA RÉGUA HOMOLOGADA (contagem por tipo)']
    if res['divergencias']:
        for tipo, c in res['divergencias'].items():
            L.append('  %-28s %d' % (tipo, c))
    else:
        L.append('  (nenhuma divergência)')
    L += ['', 'POR FONTE (solver = marginal da régua)']
    for f, v in res['by_fonte'].items():
        L.append('  %-10s n=%d  concordância=%s%%' % (f, v['n'], v['pct']))
    L += ['', 'POR TEXTURA (distribuição da recomendação do sidecar)']
    for t, c in res['by_texture'].items():
        L.append('  %-14s %s' % (t, ', '.join('%s=%d' % (a, n) for a, n in c.items())))
    L += ['', 'POR NÓ v2 (base / par_baixo_mais_draw / oesd)']
    for nd, c in res['by_v2_node'].items():
        L.append('  %-20s %s' % (nd, ', '.join('%s=%d' % (a, n) for a, n in c.items())))
    L += ['', 'RÉGUA: agressão extra (sidecar bet × guia check) só se legitima com PORTÃO DE',
          'VILÃO; no corpus single-frame o motor não traz leitura de vilão — por isso essas',
          'divergências ficam marcadas "sem_portao". Freio (sidecar check × guia bet) = freio',
          'conservador vs desconhecido (aceitável pela régua).']
    return '\n'.join(L)


def live_census(log_paths, *, bb=600.0, mode='chip_ev', stage='mid'):
    """Censo da família c-bet IP sobre os LOGS VIVOS crus da Suprema (replay READ-ONLY do
    cérebro, SEM Frida/SSL). Para cada decisão do replay, reconstrói o table_state e passa pelo
    MESMO detector/registro do sidecar (`cbet_ip_shadow`). Como no vivo o bot É a ação, a
    'recomendação do sidecar' = a decisão viva (massa pontual); o valor aqui é a FREQUÊNCIA
    REALIZADA de c-bet (bet×check) + o inventário de spots + se algum nó v2 disparou. OFFLINE.

    IMPORTANTE (fence): passar SÓ logs completos que NÃO estejam sendo escritos pela sessão em
    curso (ex.: *2026-12-17*). NÃO passar o arquivo do dia da sessão de prova em andamento."""
    import replay_suprema_raw as R
    agg = {'decisions': 0, 'flop': 0, 'flop_hero_aggr': 0, 'spots': 0,
           'rec': Counter(), 'by_node': Counter(), 'by_texture': Counter(),
           'samples': [], 'per_file': {}}

    for path in log_paths:
        local = Counter()

        def on_dec(rec, _local=local):
            try:
                board = rec.get('board') or []
                aggr = rec.get('aggressor')
                agg['decisions'] += 1
                if len(board) == 3:
                    agg['flop'] += 1
                    if aggr == 'hero':
                        agg['flop_hero_aggr'] += 1
                ts = {'positions': rec.get('positions') or {},
                      'to_call': {'to_call_bb': rec.get('to_call')},
                      'pot': {'pot_bb': rec.get('pot')}}
                if not cbet_ip_shadow.is_cbet_ip_spot(table_state=ts, board=board,
                                                      street='FLOP', aggressor=aggr):
                    return
                adv = {'status': 'ADVICE', 'recommended': rec.get('recommended'),
                       'caveats': rec.get('caveats') or [], 'sizing': {}}
                r = cbet_ip_shadow.build_record(adv, table_state=ts, hero=rec.get('hero'),
                                                board=board, street='FLOP', aggressor=aggr)
                if r is None:
                    return
                agg['spots'] += 1
                _local['spots'] += 1
                agg['rec'][r['recommended']] += 1
                agg['by_node'][r['v2_node']] += 1
                agg['by_texture'][r.get('board_texture') or 'desconhecida'] += 1
                if len(agg['samples']) < 20:
                    agg['samples'].append(
                        {'hero': ''.join(rec.get('hero') or []), 'board': ''.join(board),
                         'pos': (rec.get('positions') or {}).get('hero'),
                         'rec': r['recommended'], 'node': r['v2_node'],
                         'texture': r.get('board_texture')})
            except Exception:   # noqa: BLE001
                agg.setdefault('cb_err', 0)
                agg['cb_err'] = agg.get('cb_err', 0) + 1

        _d, stats = R.replay(path, bb=bb, mode=mode, stage=stage, on_decision=on_dec)
        agg['per_file'][path] = {'events': stats.get('events'), 'spots': local['spots']}
    agg['rec'] = dict(agg['rec'].most_common())
    agg['by_node'] = dict(agg['by_node'].most_common())
    agg['by_texture'] = dict(agg['by_texture'].most_common())
    return agg


def format_live_census(res):
    L = ['=' * 70, 'CENSO F63 — c-bet IP sobre LOGS VIVOS (replay read-only; só *2026-12-17*)',
         '=' * 70, '',
         'decisões do replay ...... %d' % res['decisions'],
         'decisões no FLOP ........ %d  (hero com iniciativa: %d)'
         % (res['flop'], res['flop_hero_aggr']),
         'SPOTS c-bet IP .......... %d' % res['spots'], '',
         'FREQUÊNCIA REALIZADA (bet×check) ... ' +
         (', '.join('%s=%d' % (a, n) for a, n in res['rec'].items()) or '(sem spots)'),
         'por nó v2 ......................... ' +
         (', '.join('%s=%d' % (a, n) for a, n in res['by_node'].items()) or '-'),
         'por textura ....................... ' +
         (', '.join('%s=%d' % (a, n) for a, n in res['by_texture'].items()) or '-'), '',
         'INVENTÁRIO DE SPOTS:']
    for s in res['samples']:
        L.append('  %-5s %-8s %-5s -> %-5s  [%s / %s]'
                 % (s['hero'], s['board'], s['pos'], s['rec'], s['node'], s['texture']))
    L += ['', 'per-file: ' + '; '.join('%s: %d spot(s)' % (p.split('/')[-1], v['spots'])
                                        for p, v in res['per_file'].items())]
    return '\n'.join(L)


_LIVE_LOGS_1712 = [
    r'C:/Meus Projetos/Aplicativos/_repo_software/logs/suprema_raw/suprema_c0_2026-12-17.jsonl',
    r'C:/Meus Projetos/Aplicativos/_repo_software/logs/suprema_raw/suprema_c1_2026-12-17.jsonl',
]


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--corpus':
        print(format_census(corpus_census()))
    elif len(sys.argv) > 1 and sys.argv[1] == '--live':
        paths = sys.argv[2:] or _LIVE_LOGS_1712
        print(format_live_census(live_census(paths)))
    else:
        path = sys.argv[1] if len(sys.argv) > 1 else cbet_ip_shadow.DEFAULT_LOG
        print(format_report(audit(path)))
