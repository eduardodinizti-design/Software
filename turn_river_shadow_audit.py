"""Auditor de REPLAY da sombra TURN/RIVER (Camille 14/12). READ-ONLY.

Lê os barris logados por `turn_river_shadow` e resume o COMPORTAMENTO do motor pós-flop nas
ruas turn/river: distribuição de `recommended` por street e por textura, taxa de BARRIL
(aposta com iniciativa), overlays aplicados, e o nº de exceções que a sombra engoliu
(FAIL-CLOSED — exposto, nunca escondido). Como o motor é massa pontual (sem `mix`), não há
"frequência realizada × política"; o relatório MEDE a política pontual e NOMEIA a degeneração.

Uso: python turn_river_shadow_audit.py [caminho.jsonl]
"""
import sys
from collections import Counter, defaultdict

import turn_river_shadow


def _abstention_map(absten):
    """MAPA DE COBERTURA: onde o motor NÃO opinou, por motivo/street/textura.
    SEPARADO da política — não polui a medição."""
    return {
        'n': len(absten),
        'by_reason': dict(Counter(r.get('reason') or '?' for r in absten).most_common()),
        'by_street': dict(Counter(r.get('street') or '?' for r in absten).most_common()),
        'by_texture': dict(Counter((r.get('board_texture') or 'desconhecida') for r in absten).most_common()),
    }


def audit(path=turn_river_shadow.DEFAULT_LOG, records=None):
    records = records if records is not None else turn_river_shadow.load_records(path)
    absten = [r for r in records if r.get('event') == 'abstention']
    decis = [r for r in records if r.get('event') != 'abstention']
    by_street = defaultdict(Counter)       # street -> Counter(recommended)
    by_texture = defaultdict(Counter)      # (street,texture) -> Counter(recommended)
    barrels = Counter()                    # street -> nº de barris
    street_n = Counter()
    overlay_n = 0
    degenerate_n = 0
    for r in decis:
        st = r.get('street') or '?'
        rec = r.get('recommended')
        street_n[st] += 1
        by_street[st][rec] += 1
        by_texture[(st, r.get('board_texture'))][rec] += 1
        if r.get('is_barrel'):
            barrels[st] += 1
        if r.get('overlays'):
            overlay_n += 1
        if r.get('policy_degenerate'):
            degenerate_n += 1
    return {
        'n_spots': len(decis),
        'by_street': {k: dict(v) for k, v in by_street.items()},
        'by_texture': {('%s/%s' % k): dict(v) for k, v in by_texture.items()},
        'barrels': dict(barrels),
        'street_n': dict(street_n),
        'overlays_applied': overlay_n,
        'degenerate_point_mass': degenerate_n,
        'swallowed_exceptions': turn_river_shadow.exception_count(),
        'abstention': _abstention_map(absten),
    }


def format_report(res):
    out = ['=' * 66, 'RELATÓRIO — SOMBRA TURN/RIVER (barris)', '=' * 66, '']
    out.append('COBERTURA')
    out.append('  spots turn/river ...... %d' % res['n_spots'])
    out.append('  por street ............ %s' % (res['street_n'] or '—'))
    out.append('  barris (aposta c/ inic) %s' % (res['barrels'] or '—'))
    out.append('  overlays aplicados .... %d' % res['overlays_applied'])
    out.append('  massa pontual (degen) . %d de %d (motor heurístico: SEM mix)'
               % (res['degenerate_point_mass'], res['n_spots']))
    out.append('  exceções engolidas .... %d (FAIL-CLOSED, contadas)' % res['swallowed_exceptions'])
    am = res['abstention']
    out.append('  abstenções ............ %d (motor sem opinião — mapa de cobertura)' % am['n'])
    out.append('')
    if am['n']:
        out.append('MAPA DE COBERTURA — ABSTENÇÕES (SEPARADO da política)')
        out.append('  por motivo ..... %s' % (am['by_reason'] or '—'))
        out.append('  por street ..... %s' % (am['by_street'] or '—'))
        out.append('  por textura .... %s' % (am['by_texture'] or '—'))
        out.append('')
    if not res['n_spots']:
        if not am['n']:
            out.append('(sem spots logados — rode uma sessão viva com a sombra ligada)')
        return '\n'.join(out)
    out.append('AÇÃO `recommended` POR STREET (política pontual do motor)')
    for st, dist in res['by_street'].items():
        out.append('  %-6s %s' % (st, dist))
    out.append('')
    out.append('POR TEXTURA (street/textura -> ação)')
    for key, dist in res['by_texture'].items():
        out.append('  %-18s %s' % (key, dist))
    out.append('')
    out.append('LEITURA: a política é MASSA PONTUAL (o motor pós-flop é heurístico, não mistura).')
    out.append('O relatório mede O QUE o motor faz nos barris; a calibração de frequência vem')
    out.append('depois, contra a base S0 / o guia (coluna de referência do L1).')
    return '\n'.join(out)


# ===========================================================================
# CENSO DA FAMÍLIA turn/river sobre o CORPUS/LOGS (replay offline, READ-ONLY).
# Camille/F68 18/12. NÃO toca a linha viva, não arma, não mergeia. O motor do
# replay (replay_suprema_raw) reproduz a decisão EXATA do cérebro por sala; aqui
# só CLASSIFICAMOS os nós turn/river pela RÉGUA HOMOLOGADA e medimos a cobertura.
#
# NOTA DE PROJETO: o motor pós-flop é HEURÍSTICO e marca cada saída com
#   EXPLORATORY_NOT_FOR_EXECUTION / POSTFLOP_HEURISTIC_NO_SOLVER /
#   SINGLE_FRAME_NO_VILLAIN_MODEL. Logo a recomendação do sidecar É a saída do
#   motor (massa pontual), e a ação VIVA pós-flop NÃO é dirigida por este motor
#   (não-armado). A "concordância ação viva × recomendação" é reportada como
#   PENDÊNCIA (ver format_census), não forçada.
# ===========================================================================

_AGGRO_ACTIONS = ('bet', 'raise', 'all_in', 'three_bet')

# Marcadores de FREIO conservador que o motor aplica no lugar de um modelo de vilão.
# (CBET_BLUFF_BLOCKED/BLUFFCATCH/DOWNGRADE são FREIOS, não sinais de blefe — não confundir.)
_BRAKE_MARKERS = ('ANTISPEW', 'POOL_UNDERBLUFF', 'EQUITY_PENALTY', 'BLUFF_BLOCKED',
                  'BLUFFCATCH', 'MDF_DISCOUNT', 'DOWNGRADE', 'CAP14')
# Mãos feitas que, apostadas, são VALOR/valor-fino (não agressão-extra/blefe).
_VALUE_MADE = frozenset({
    'top_pair', 'two_pair', 'overpair', 'set', 'trips', 'straight', 'flush',
    'full_house', 'boat', 'quads', 'board_two_pair', 'second_pair', 'nut_flush',
    'top_two', 'set_or_better', 'strong_made'})
# Mãos fracas/sem showdown: apostá-las é BLEFE (agressão-extra).
_WEAK_MADE = frozenset({
    'air', 'overcards', 'gutshot', 'draw', 'flush_draw', 'oesd', 'ace_high',
    'king_high', 'high_card', 'board_pair_only', 'nothing'})
# Rótulos explícitos do motor para a INTENÇÃO do barril.
_VALUE_LABELS = ('BARREL_VALUE', 'RIVER_VALUE')
_BLUFF_LABELS = ('BARREL_BLUFF',)       # rótulo explícito de barril-blefe do motor
# Um portão de vilão REAL exigiria leitura do oponente; o motor declara que NÃO tem.
_NO_VILLAIN = 'SINGLE_FRAME_NO_VILLAIN_MODEL'


def _street_of_board(board):
    return {4: 'TURN', 5: 'RIVER'}.get(len(board or []))


def dedup_tr_nodes(decisions):
    """Decisões do replay -> nós ÚNICOS turn/river (board 4/5 cartas), mantendo o ÚLTIMO
    por (room, hand_id, street, board) — o frame final antes da ação. Determinístico."""
    nodes = {}
    order = []
    for d in decisions:
        st = _street_of_board(d.get('board'))
        if st is None:
            continue
        key = (d.get('room'), d.get('hand_id'), st, tuple(d.get('board') or []))
        if key not in nodes:
            order.append(key)
        nodes[key] = d
    return [nodes[k] for k in order]


def classify_node(node):
    """Classifica um nó turn/river pela RÉGUA HOMOLOGADA. Devolve dict com:
      klass    : conforme | divergente | abstencao_por_guarda
      div_type : None, ou o TIPO da divergência (quando klass==divergente)
      is_aggr  : a recomendação é agressão (bet/raise/all_in)?
      is_bluff : agressão-extra (blefe) sem valor?
      value    : agressão de valor?
      braked   : o motor aplicou freio conservador (equity/MDF/antispew)?
      villain_gated : há portão de vilão REAL (leitura do oponente)?
      no_solver / no_villain / exploratory : pendências estruturais declaradas pelo motor.
    RÉGUA: solver nos marginais · agressão-extra SÓ com portão de vilão · freio vs
    station/desconhecido. Divergência = BLEFE agressivo SEM portão de vilão (spew)."""
    rec = node.get('recommended')
    cav = [c for c in (node.get('caveats') or []) if isinstance(c, str)]
    U = [c.upper() for c in cav]

    def has(*subs):
        return any(any(s in c for c in U) for s in subs)

    no_solver = any('HEURISTIC_NO_SOLVER' in c for c in U)
    no_villain = any(_NO_VILLAIN in c for c in U)
    exploratory = any('EXPLORATORY_NOT_FOR_EXECUTION' in c for c in U)
    braked = has(*_BRAKE_MARKERS)
    # Portão de vilão REAL: leitura concreta do oponente E o motor NÃO declarar ausência de modelo.
    villain_gated = has('FOLD_HAPPY', 'STATION_READ', 'VILLAIN_READ') and not no_villain

    out = dict(recommended=rec, no_solver=no_solver, no_villain=no_villain,
               exploratory=exploratory, braked=braked, villain_gated=villain_gated,
               is_aggr=False, is_bluff=False, value=False)

    if not rec:                                   # motor sem opinião -> abstenção
        out.update(klass='abstencao_por_guarda', div_type=None)
        return out
    if rec in _AGGRO_ACTIONS:
        out['is_aggr'] = True
        made = (node.get('made') or '').lower()
        # VALOR: mão feita (made) OU rótulo de barril-valor do motor.
        is_value = made in _VALUE_MADE or has(*_VALUE_LABELS)
        # BLEFE (agressão-extra): mão fraca/sem showdown OU rótulo explícito de barril-blefe,
        # e NÃO é valor. (CBET_BLUFF_BLOCKED etc. são FREIOS, filtrados em _BRAKE_MARKERS.)
        is_bluff = (not is_value) and (made in _WEAK_MADE or has(*_BLUFF_LABELS))
        out['value'] = is_value
        out['is_bluff'] = is_bluff
        if is_bluff and not villain_gated:
            # SPEW: agressão-extra (blefe) sem portão de vilão.
            out.update(klass='divergente', div_type='agressao_bluff_sem_portao_de_vilao')
            return out
        out.update(klass='conforme', div_type=None)
        return out
    out.update(klass='conforme', div_type=None)   # check/call/fold defensivo
    return out


def census(log_paths, bb=600.0):
    """CENSO turn/river: roda o replay offline sobre log_paths, reduz a nós únicos,
    classifica pela régua e tece o registro de SOMBRA (turn_river_shadow) por nó.
    READ-ONLY. Lazy-import do replay (deps pesadas) p/ não contaminar os testes unitários."""
    import contextlib
    import io
    import replay_suprema_raw as _R

    decisions = []
    stats = {'events': 0, 'rooms': 0, 'erros_feed': 0, 'erros_decide': 0, 'logs_ok': 0,
             'logs_err': []}
    sink = io.StringIO()
    with contextlib.redirect_stdout(sink):          # engulir o ruído de print do motor
        for p in log_paths:
            try:
                d, st = _R.replay(p, bb=bb)
                decisions += d
                stats['logs_ok'] += 1
                for k in ('events', 'rooms', 'erros_feed', 'erros_decide'):
                    stats[k] += st.get(k, 0)
            except Exception as exc:                # noqa: BLE001
                stats['logs_err'].append((p, repr(exc)[:160]))

    nodes = dedup_tr_nodes(decisions)
    by_street = Counter()
    rec_by_street = defaultdict(Counter)
    klass_count = Counter()
    div_types = Counter()
    barrels = Counter()
    overlays_n = 0
    coverage = Counter()      # pendências estruturais
    shadow_records = []
    rows = []
    for d in nodes:
        st = _street_of_board(d.get('board'))
        by_street[st] += 1
        rec = d.get('recommended')
        rec_by_street[st][rec] += 1
        info = classify_node(d)
        klass_count[info['klass']] += 1
        if info['div_type']:
            div_types[info['div_type']] += 1
        if info['no_solver']:
            coverage['no_solver'] += 1
        if info['no_villain']:
            coverage['no_villain_model'] += 1
        if info['exploratory']:
            coverage['exploratory_not_for_execution'] += 1
        if info['braked']:
            coverage['freio_conservador_aplicado'] += 1
        if info['villain_gated']:
            coverage['portao_de_vilao_real'] += 1
        # tece o registro de SOMBRA (o que turn_river_shadow gravaria): massa pontual.
        cav = [c for c in (d.get('caveats') or []) if isinstance(c, str)]
        result = {'status': 'ADVICE' if rec else 'ABSTAIN', 'recommended': rec,
                  'street': st, 'made': d.get('made'), 'board_texture': None, 'caveats': cav}
        srec = (turn_river_shadow.build_record(
                    result, hero=d.get('hero'), board=d.get('board'),
                    aggressor=d.get('aggressor'))
                if rec else
                turn_river_shadow.build_abstention_record(
                    result, hero=d.get('hero'), board=d.get('board'),
                    aggressor=d.get('aggressor'), reason='recommended=None'))
        if srec is not None:
            shadow_records.append(srec)
            if srec.get('is_barrel'):
                barrels[st] += 1
            if srec.get('overlays'):
                overlays_n += 1
        rows.append(dict(room=d.get('room'), hand_id=d.get('hand_id'), street=st,
                         board=d.get('board'), hero=d.get('hero'), pos=d.get('pos'),
                         made=d.get('made'), recommended=rec, aggressor=d.get('aggressor'),
                         to_call=d.get('to_call'), klass=info['klass'],
                         div_type=info['div_type'], value=info['value'],
                         is_bluff=info['is_bluff'], braked=info['braked'],
                         overlays=(srec or {}).get('overlays') or []))
    return {
        'n_nodes': len(nodes),
        'by_street': dict(by_street),
        'rec_by_street': {k: dict(v) for k, v in rec_by_street.items()},
        'klass': dict(klass_count),
        'div_types': dict(div_types),
        'barrels': dict(barrels),
        'overlays_applied': overlays_n,
        'coverage': dict(coverage),
        'stats': stats,
        'rows': rows,
    }


def format_census(c):
    """Relatório do censo em FORMATO ÚNICO da frente."""
    n = c['n_nodes']
    out = ['=' * 70, 'CENSO — FAMÍLIA TURN/RIVER (F68) · replay offline, READ-ONLY', '=' * 70, '']
    out.append('FONTE: %d log(s) ok, %s err · eventos=%d salas=%d'
               % (c['stats']['logs_ok'], len(c['stats']['logs_err']),
                  c['stats']['events'], c['stats']['rooms']))
    out.append('')
    out.append('nº de SPOTS turn/river .... %d  (por street: %s)' % (n, c['by_street'] or '—'))
    out.append('')
    out.append('AÇÃO RECOMENDADA pelo sidecar (= saída do motor, massa pontual) por street:')
    for st, dist in c['rec_by_street'].items():
        out.append('  %-6s %s' % (st, dist))
    out.append('  barris (aposta c/ iniciativa) . %s' % (c['barrels'] or '—'))
    out.append('  overlays aplicados ............ %d' % c['overlays_applied'])
    out.append('')
    out.append('CLASSIFICAÇÃO pela RÉGUA HOMOLOGADA (solver nos marginais · agressão-extra só')
    out.append('com portão de vilão · freio vs station/desconhecido):')
    for k, v in sorted(c['klass'].items(), key=lambda kv: -kv[1]):
        out.append('  %-22s %d' % (k, v))
    out.append('  DIVERGÊNCIAS por tipo ... %s' % (c['div_types'] or '{} (nenhuma)'))
    out.append('')
    out.append('COBERTURA / PENDÊNCIAS ESTRUTURAIS (declaradas pelo próprio motor):')
    cov = c['coverage']
    out.append('  exploratory_not_for_execution . %d de %d' % (cov.get('exploratory_not_for_execution', 0), n))
    out.append('  no_solver (heurístico) ........ %d de %d' % (cov.get('no_solver', 0), n))
    out.append('  no_villain_model .............. %d de %d' % (cov.get('no_villain_model', 0), n))
    out.append('  freio conservador aplicado .... %d (equity/MDF/antispew, no lugar do vilão)'
               % cov.get('freio_conservador_aplicado', 0))
    out.append('  portão de vilão REAL .......... %d' % cov.get('portao_de_vilao_real', 0))
    out.append('')
    out.append('CONCORDÂNCIA ação-viva × recomendação: NÃO MENSURÁVEL (pendência).')
    out.append('  As recomendações turn/river são EXPLORATORY_NOT_FOR_EXECUTION — o agente não')
    out.append('  as executa; a ação viva pós-flop é manual (fora da remit do sidecar) e só')
    out.append('  reconstruível por heurística de delta de fichas (sem campo de ação explícito).')
    return '\n'.join(out)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--census':
        paths = sys.argv[2:]
        print(format_census(census(paths)))
    else:
        path = sys.argv[1] if len(sys.argv) > 1 else turn_river_shadow.DEFAULT_LOG
        print(format_report(audit(path)))
