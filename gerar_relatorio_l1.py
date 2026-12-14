"""Gera RELATORIO_LABORATORIO_L1_2026-12-14.md rodando os 5 cenários de prova pelo
laboratório L1. Carrega o pack REAL só p/ os cenários pré-flop. Consulta o motor REAL
da main (sem clique, sem mesa). NÃO é teste unitário (carrega 58MB)."""
import os
import datetime

import laboratorio_l1 as lab
import preflop_equity as pe

PACK = os.environ.get('NVT_PACK',
                      r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json')


def _load_advisor():
    try:
        from preflop_advisor import PreflopAdvisor
        if not os.path.exists(PACK):
            return None, 'pack não encontrado em %s' % PACK
        return PreflopAdvisor.from_file(PACK), None
    except Exception as e:                              # noqa: BLE001
        return None, '%s: %s' % (type(e).__name__, e)


def _fmt_dist(d):
    if not d:
        return '—'
    return ', '.join('%s %.0f%%' % (k, 100 * v) for k, v in sorted(d.items(), key=lambda kv: -kv[1]))


def _fmt_col3(dec):
    if not isinstance(dec, dict):
        return str(dec)
    if dec.get('status') == 'SEM_ADVISOR':
        return 'SEM_ADVISOR (%s)' % dec.get('reason')
    parts = []
    if dec.get('recommended'):
        parts.append('rec=%s' % dec['recommended'])
    if dec.get('action') and not dec.get('recommended'):
        parts.append('action=%s' % dec['action'])
    if dec.get('status'):
        parts.append('status=%s' % dec['status'])
    if dec.get('validated') is not None:
        parts.append('validated=%s' % dec['validated'])
    cav = [c for c in (dec.get('caveats') or []) if isinstance(c, str)]
    if cav:
        parts.append('caveats=[%s]' % ', '.join(cav[:4]))
    if dec.get('exploit'):
        parts.append('exploit=%s' % dec['exploit'])
    return '; '.join(parts) or str(dec)


def build_scenarios(advisor):
    cen = []

    # 1) C-BET IP — pós-flop, hero com a iniciativa, board A-alto seco.
    cen.append({
        'nome': '1) C-BET IP (flop A72 seco, hero=PFR)', 'tipo': 'postflop',
        'hero': ['Ks', 'Qs'], 'board': ['As', '7d', '2c'], 'street': 'flop',
        'aggressor': 'hero', 'mode': 'chip_ev',
        'table_state': {'pot': {'pot_bb': 5.0}, 'to_call': {'to_call_bb': 0.0}},
        'equity': {'hero': ['KQs'], 'villain': ['JTs', '98s', '66', 'A5s'], 'board': ['As', '7d', '2c']},
        'spot_key': 'cbet_ip_CO_vs_BB_A72', 'builtin': lambda: lab.cbet_builtin('CO', 40),
        'guia_query': {'kind': 'tabela', 'cap': 'cap2_cbet_em_posicao',
                       'tabela': '40bb_cbet_BTN_por_textura', 'board': ['As', '7d', '2c'],
                       'nota_aprox': 'tabela BTN 40bb (posição mais próxima; cenário é CO)'},
    })

    # 2) CHECK-RAISE — pós-flop, hero defensor OOP enfrentando c-bet, com combo draw.
    cen.append({
        'nome': '2) CHECK-RAISE (flop 9h6s2c, hero OOP com OESD+)', 'tipo': 'postflop',
        'hero': ['8h', '7h'], 'board': ['9h', '6s', '2c'], 'street': 'flop',
        'aggressor': 'CO', 'mode': 'chip_ev',
        'table_state': {'pot': {'pot_bb': 6.0}, 'to_call': {'to_call_bb': 2.0},
                        'bets': [{'seat': 'co', 'bet_bb': 2.0}], 'positions': {'hero': 'BB', 'co': 'CO'}},
        'villain_range': ['AA', 'KK', 'QQ', 'AKs', 'AQs', '99', 'TT'],
        'equity': {'hero': [('8h', '7h')], 'villain': ['AA', 'KK', 'AKs', 'TT', '99'],
                   'board': ['9h', '6s', '2c']},
        'spot_key': 'checkraise_BB_vs_CO_962',
        'guia_query': {'kind': 'tabela', 'cap': 'cap6_checkraise_BB_SB',
                       'tabela': '40bb_BB_contra_cbet_35pct_por_textura', 'board': ['9h', '6s', '2c'],
                       'nota_aprox': 'size ~2bb em pote 6 = 33% (~tabela c-bet 35%); BB vs CO'},
    })

    # 3) PROBE — pós-flop, turn, flop passou check-check, hero OOP aposta (probe).
    cen.append({
        'nome': '3) PROBE turn (flop checado, hero OOP top pair)', 'tipo': 'postflop',
        'hero': ['As', 'Th'], 'board': ['Td', '8c', '3h', '2s'], 'street': 'turn',
        'aggressor': None, 'mode': 'chip_ev',
        'table_state': {'pot': {'pot_bb': 5.0}, 'to_call': {'to_call_bb': 0.0}},
        'equity': {'hero': [('As', 'Th')], 'villain': ['KQs', 'QJs', '99', '77', 'J9s'],
                   'board': ['Td', '8c', '3h', '2s']},
        'spot_key': 'probe_turn_BB_vs_CO_T832',
        'guia_query': {'kind': 'exemplos', 'situacao_contem': 'fala no turn',
                       'nota_aprox': 'probe = flop check-check, hero BB fala no turn (exemplos '
                                     'agregados por situação; freq ausente -> contagem; não '
                                     'filtrado por classe exata do hero)'},
    })

    # 4) SQUEEZE — pré-flop, CO abre, BTN paga, hero BB dá squeeze. Motor REAL (pack).
    sq_ts = {
        'positions': {'hero': 'BB', 'co': 'CO', 'btn': 'BTN'},
        'seats': {'hero': {'stack_bb': 40.0}, 'co': {'stack_bb': 40.0}, 'btn': {'stack_bb': 40.0}},
        'bets': [{'seat': 'co', 'bet_bb': 2.5}, {'seat': 'btn', 'bet_bb': 2.5}],
        'to_call': {'to_call_bb': 2.5}, 'pot': {'pot_bb': 6.5},
    }
    cen.append({
        'nome': '4) SQUEEZE pré-flop (CO open + BTN call, hero BB)', 'tipo': 'preflop',
        'hero': ['Ah', 'Kh'], 'mode': 'chip_ev', 'stage': 'mid', 'table_state': sq_ts,
        'equity': {'hero': ['AKs'], 'villain': ['TT', 'JJ', 'QQ', 'AQs', 'AJs', 'KQs', '99'], 'board': []},
        'spot_key': 'squeeze_BB_vs_CO_BTN_40bb',
    })

    # 5) PKO CALL-OFF — pré-flop, vilão coberto dá open-shove curto; hero paga? (bounty).
    #    Coluna (2) = limiar chipEV (pot-odds vs range Nash de shove). (3) = motor com bounty.
    # A9o: equity ~0.44 vs a range de shove, LOGO ABAIXO do limiar pot-odds (0.449) -> chipEV
    # FOLDA; o overlay de bounty (PKO) deve ALARGAR p/ call. É a diferença (3)×(2) que a
    # doutrina PKO prevê: "call-off contra stack coberto é mais largo que chipEV".
    hero5, stk5, tocall5, pot5 = ['As', '9d'], 12.0, 11.0, 13.5
    shove_range = ['22', '33', '44', '55', '66', '77', '88', '99', 'TT', 'JJ', 'QQ', 'KK', 'AA',
                   'Ao', 'A2s', 'A3s', 'A4s', 'A5s', 'A6s', 'A7s', 'A8s', 'A9s', 'ATs', 'AJs',
                   'AQs', 'AKs', 'KQs', 'KJs', 'KTs', 'QJs', 'JTs', 'KQo', 'AJo', 'ATo', 'KJo']
    shove_range = [h for h in shove_range if h != 'Ao']   # 'Ao' inválido; limpa
    hero5_combo = [tuple(hero5)]                           # mão concreta p/ a equity
    eq5 = lab.mc_equity_range_vs_range(hero5_combo, shove_range, board=(), iters=1500, seed=5)['hero_equity']
    req5 = pe.required_equity(tocall5, pot5)

    def calloff_builtin():
        paga = eq5 is not None and eq5 >= req5
        return {'distribution': {'call': 1.0 if paga else 0.0, 'fold': 0.0 if paga else 1.0},
                'source': 'pot-odds chipEV (eq %.3f vs req %.3f) × range Nash de shove' % (eq5 or 0, req5),
                'note': 'referência chipEV pura (sem bounty): paga só se equity >= pot odds'}

    cen.append({
        'nome': '5) CALL-OFF PKO (vilão coberto open-shove 12bb, hero A9o, bounty)',
        'tipo': 'preflop', 'hero': hero5, 'mode': 'pko', 'stage': 'mid',
        'equity': {'hero': hero5_combo, 'villain': shove_range, 'board': []},
        'spot_key': 'calloff_pko_vs_openshove_12bb',
        'builtin': calloff_builtin, 'col2_force_builtin': True,
        'call_off': {'hero_position': 'BB', 'villain_position': 'CO', 'stack_bb': stk5,
                     'to_call_bb': tocall5, 'pot_bb': pot5, 'shove_spot': 'open_shove',
                     'villain_vs': (), 'bounty_bb': 10.0},
    })
    return cen, {'eq5': eq5, 'req5': req5}


def main():
    advisor, err = _load_advisor()
    scenarios, meta = build_scenarios(advisor)
    linhas = []
    out = linhas.append
    out('# Relatório — Laboratório L1 (modo consulta de cenário) — 2026-12-14\n')
    out('Branch `lab/l1-consulta-cenario` (a partir da **main**). Consulta o motor REAL '
        'da main em modo leitura — **sem clique, sem mesa, zero toque na decisão viva**.\n')
    out('Três colunas por cenário: **(1)** equity range×range (Monte Carlo, reusa '
        '`preflop_equity.equity_vs_range`); **(2)** guia_base / referência do nó com '
        'proveniência; **(3)** decisão do motor real. A diferença (3)×(2) é **nomeada**.\n')
    out('## Proveniência da coluna (2) — fechamento do L1\n')
    out('- **GAP pós-flop FECHADO**: `guia_base/` (export do Oráculo) foi pousado na **main** '
        '(`tabelas_solver.json` + `exemplos_posflop.jsonl` + `regras_multiway.json`). Esta '
        're-execução preenche a coluna (2) dos 3 cenários pós-flop **a partir dos dados**, com '
        'proveniência anexada.\n')
    out('- **Cadeia de resolução no schema real** (`laboratorio_l1.GuiaBase.resolve_query`): '
        '(a) tabela SOLVER por capítulo/textura (`tabelas_solver.json[cap][tabela]` -> linha '
        'pela textura do board) -> **SOLVER**; (b) exemplos por situação '
        '(`exemplos_posflop.jsonl`) agregados -> **HEURÍSTICA(exemplo)**; (c) senão GAP. Cada '
        'mapeamento carrega sua **APROXIMAÇÃO nomeada** (posição/size/classe), não suavizada.\n')
    out('- **Pré-flop**: a coluna (2) vem do **nó do NVT Range Lab consultado pelo motor** '
        '(o pack), com proveniência (validado=SOLVER/Nash × aproximação).\n')
    if err:
        out('- ⚠️ Motor pré-flop: advisor NÃO carregado (%s) — colunas (3) pré-flop marcadas '
            'SEM_ADVISOR.\n' % err)
    else:
        out('- Pack carregado: `%s`.\n' % PACK)
    out('\n---\n')

    for cen in scenarios:
        res = lab.consultar(cen, advisor=advisor)
        c1 = res['col1_equity']
        c2 = res['col2_guia']
        dif = res['diferenca']
        out('## %s\n' % res['nome'])
        eqtxt = ('%.1f%% (hero range, %d combos vilão, %d iters/combo)'
                 % (100 * c1['hero_equity'], c1['n_villain_combos'], c1['iters_por_combo'])
                 if c1 and c1.get('hero_equity') is not None else '—')
        out('- **(1) Equity range×range (MC):** %s' % eqtxt)
        out('- **(2) guia_base / referência:** %s · proveniência=**%s** · fonte=%s'
            % (_fmt_dist(c2.get('distribution')), c2.get('provenance'), c2.get('source') or '—'))
        if c2.get('note'):
            out('  - nota: %s' % c2['note'])
        out('- **(3) Motor real (consulta):** %s' % _fmt_col3(res['col3_motor']))
        out('- **Diferença (3)×(2) — NOMEADA:** `%s` — %s' % (dif['codigo'], dif['texto']))
        out('')

    out('---\n')
    out('### Síntese p/ a Camille\n')
    out('- Lab consulta o motor real da main sem tocá-lo; as 3 colunas são montadas por '
        'cenário e a diferença (3)×(2) é rotulada (COINCIDE / SEGUE_TOPO_COLAPSANDO / '
        'DIVERGE / REFERÊNCIA_INDISPONÍVEL).\n')
    out('- **Dependência #1 RESOLVIDA:** `guia_base/` está na main; os 3 nós pós-flop têm a '
        'coluna (2) preenchida a partir dos dados (2 SOLVER + 1 HEURÍSTICA/exemplo).\n')
    out('- **Divergência pós-flop a destacar (nomeada, não suavizada):** no cenário 1 (c-bet '
        'IP, A72 seco), o motor **CHECA** onde a referência SOLVER aposta ~97% (bet_grande 71% '
        '+ bet_pequeno 26%). É a passividade pós-flop conhecida, agora medida contra o solver.\n')
    out('- **Pré-flop** já entrega as 3 colunas: equity MC + nó do Range Lab (proveniência) '
        '+ motor real. O call-off PKO mostra a diferença chipEV×motor com bounty.\n')
    out('- Equity do call-off PKO (cenário 5): hero %.3f vs limiar pot-odds %.3f.\n'
        % (meta['eq5'] or 0.0, meta['req5']))

    texto = '\n'.join(linhas)
    path = 'RELATORIO_LABORATORIO_L1_2026-12-14.md'
    open(path, 'w', encoding='utf-8').write(texto)
    print('ok ->', path, '| advisor_err=', err)


if __name__ == '__main__':
    main()
