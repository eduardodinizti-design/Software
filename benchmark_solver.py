"""Benchmark v1 de QUALIDADE do cérebro vs dados de solver existentes (OFFLINE, SÓ LEITURA).

Ferramenta de ESTUDO/auditoria. Fica FORA do caminho de decisão: só CONSULTA os advisors
(`PreflopAdvisor.advise`, `postflop_advisor.advise_postflop`) e os packs já solvidos em
`strategy_data/`. NÃO importa para dentro de produção, NÃO altera nenhuma recomendação, NÃO
executa nada no jogo. Reproduz a métrica da SPEC_BENCHMARK_SOLVER (D4 decidido):

  - PRÉ-FLOP (onde há EV): EV-loss por decisão = ev_solver[ótima] − ev_solver[ação do cérebro],
    na unidade do nó (bb em chip_ev, pontos de equidade `pct` em ICM/PKO-ICM — NUNCA somados).
    Mais a taxa de ação-ótima (fração com EV-loss <= ε). A "ação do cérebro" é o `recommended`
    que o `PreflopAdvisor.advise` devolve no spot idêntico ao do nó (a política comprometida do
    cérebro — argmax de frequência); a "ótima" é o argmax de EV do próprio solver. O EV de
    referência é o do NÓ do pack (verdade do solver), ponderado pelos combos da classe de mão.

  - PÓS-FLOP (sem EV nos packs): concordância de ação check-vs-aposta, consultando
    `advise_postflop` no nó de c-bet do flop per-combo dos packs SRP. Métrica da Camada B.

Relatório por spot, PIORES PERDAS PRIMEIRO. Determinístico. Fontes declaradas; o que falta
entra como PENDÊNCIA, nunca inventado.

Uso:
    python benchmark_solver.py                 # roda tudo sobre os dados reais e imprime relatório
    python benchmark_solver.py --json out.json # além do texto, grava o relatório estruturado
    python benchmark_solver.py --preflop-limit 200   # limita nós pré-flop (p/ testes rápidos)
"""
import argparse
import gzip
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_STRAT = os.path.join(_HERE, 'strategy_data')

RANKS = 'AKQJT98765432'
DEFAULT_EPS = 0.02          # ε da taxa de ação-ótima (coerente com target_gap=0.02 dos solves)
DECISIVE = 0.80             # nó pós-flop decisivo (>=80% de um lado) — constante da homologação

PREFLOP_HRC = os.path.join(_STRAT, 'preflop_hrc', 'nvt-preflop-hrc-20261114.json')
POSTFLOP_SRP = [
    os.path.join(_STRAT, 'postflop_solver', 'btn_vs_bb_25.json'),
    os.path.join(_STRAT, 'postflop_solver', 'btn_vs_bb_40.json'),
    os.path.join(_STRAT, 'postflop_solver', 'btn_vs_bb_100.json'),
]


# ----------------------------------------------------------------------- utilidades de mão
def representative_cards(label):
    """Classe de 169 (ex.: 'AA','AKs','72o') -> um combo concreto representativo.
    Qualquer combo da classe serve: o advisor remapeia pela `hand_key`."""
    r1, r2 = label[0], label[1]
    if r1 == r2:
        return [r1 + 's', r1 + 'h']                       # par: dois naipes
    suited = label.endswith('s')
    return [r1 + 's', r2 + ('s' if suited else 'h')]


def combo_weight(label):
    """Nº de combos da classe (peso de range pré-deal): par=6, suited=4, offsuit=12."""
    if label[0] == label[1]:
        return 6
    return 4 if label.endswith('s') else 12


# --------------------------------------------------------------------------- PRÉ-FLOP EV-loss
def _advise_for_node(advisor, node, cards):
    """Consulta o cérebro no spot EXATO do nó (mesmo contexto/stack/posição)."""
    ctx = node['context']
    return advisor.advise(
        hero_cards=cards, hero_position=node['hero'], stack_bb=ctx['stack'],
        mode=ctx['mode'], table_format=ctx['format'], stage=ctx['stage'],
        players=ctx['players'], spot=node['spot'], vs=tuple(node.get('vs') or ()),
        spread=node.get('spread'))


def preflop_benchmark(advisor, pack, *, eps=DEFAULT_EPS, limit=None):
    """EV-loss por decisão + taxa de ação-ótima no pré-flop, agregado por (spot, unidade).

    Itera os nós do pack HRC (verdade do solver, com EV por ação sobre as 169 classes). Para
    cada classe COM massa no nó, pergunta ao cérebro o que ele faria e mede quanto EV a ação
    recomendada perde vs a de maior EV do solver, na unidade do nó. Pondera pelos combos da
    classe. Devolve agregados e a lista de piores perdas (por unidade)."""
    hands = pack['hands']
    nhands = len(hands)
    by_spot = {}                      # (spot, unit) -> acumuladores
    worst = {}                        # unit -> lista de decisões (ordenada depois)
    non_scored = {}                   # motivo -> contagem (classes sem pontuação)
    truncated = 0                     # classes sem massa no nó (gap/truncamento)
    nodes = pack['nodes'][:limit] if limit else pack['nodes']

    for node in nodes:
        ev = node.get('ev') or {}
        actions = node['actions']
        if not all(ev.get(a) and len(ev[a]) == nhands for a in actions):
            non_scored['NODE_EV_MISSING'] = non_scored.get('NODE_EV_MISSING', 0) + 1
            continue
        oor = set(node.get('outOfRange') or [])
        freq = node['freq']
        unit = node['evUnit']
        ctx = node['context']
        for i, label in enumerate(hands):
            if i in oor:
                continue
            mass = sum(freq[a][i] for a in actions)
            if mass <= 1e-9:                              # nó sem massa p/ essa classe
                truncated += 1
                continue
            cards = representative_cards(label)
            try:
                res = _advise_for_node(advisor, node, cards)
            except Exception as exc:                      # advisor nunca deve quebrar o estudo
                non_scored['ADVISE_EXC_%s' % type(exc).__name__] = \
                    non_scored.get('ADVISE_EXC_%s' % type(exc).__name__, 0) + 1
                continue
            status = res.get('status')
            if status != 'ADVICE':
                non_scored[status or 'NO_STATUS'] = non_scored.get(status or 'NO_STATUS', 0) + 1
                continue
            rec = res.get('recommended')
            if rec not in actions or ev[rec][i] is None:
                non_scored['REC_NOT_IN_NODE'] = non_scored.get('REC_NOT_IN_NODE', 0) + 1
                continue
            # node_match: o cérebro consultou EXATAMENTE o nó do pack (mesmo id)? Se não,
            # usou bucket/borrow/spread-fallback -> a perda inclui APROXIMAÇÃO de cobertura,
            # não só o custo da política no mesmo solve. Separar os dois é honestidade.
            node_match = res.get('node_id') == node['id']
            evvals = {a: ev[a][i] for a in actions}
            opt_action = max(evvals, key=evvals.get)
            loss = evvals[opt_action] - evvals[rec]
            if loss < 0:
                loss = 0.0                                # rec == ótima (ruído numérico)
            w = combo_weight(label)
            key = (node['spot'], unit)
            acc = by_spot.setdefault(key, dict(
                spot=node['spot'], unit=unit, decisions=0, combos=0,
                loss_sum=0.0, loss_wsum=0.0, optimal_wsum=0, modes={},
                matched=0, matched_combos=0, matched_loss_wsum=0.0, matched_optimal_wsum=0))
            acc['decisions'] += 1
            acc['combos'] += w
            acc['loss_sum'] += loss
            acc['loss_wsum'] += loss * w
            if loss <= eps:
                acc['optimal_wsum'] += w
            if node_match:
                acc['matched'] += 1
                acc['matched_combos'] += w
                acc['matched_loss_wsum'] += loss * w
                if loss <= eps:
                    acc['matched_optimal_wsum'] += w
            acc['modes'][ctx['mode']] = acc['modes'].get(ctx['mode'], 0) + 1
            worst.setdefault(unit, []).append(dict(
                spot=node['spot'], mode=ctx['mode'], stack=ctx['stack'], hero=node['hero'],
                vs=list(node.get('vs') or ()), stage=ctx['stage'], hand=label,
                brain=rec, optimal=opt_action, loss=round(loss, 4), unit=unit,
                node_match=node_match, node_id=node['id'], brain_node_id=res.get('node_id')))

    spots = []
    for (spot, unit), a in by_spot.items():
        spots.append(dict(
            spot=spot, unit=unit, decisions=a['decisions'], combos=a['combos'],
            mean_loss_per_decision=round(a['loss_sum'] / a['decisions'], 4) if a['decisions'] else None,
            mean_loss_combo_weighted=round(a['loss_wsum'] / a['combos'], 4) if a['combos'] else None,
            optimal_action_rate=round(a['optimal_wsum'] / a['combos'], 4) if a['combos'] else None,
            matched_decisions=a['matched'],
            matched_pct=round(100.0 * a['matched'] / a['decisions'], 2) if a['decisions'] else None,
            matched_mean_loss_combo_weighted=round(a['matched_loss_wsum'] / a['matched_combos'], 4)
            if a['matched_combos'] else None,
            matched_optimal_action_rate=round(a['matched_optimal_wsum'] / a['matched_combos'], 4)
            if a['matched_combos'] else None,
            modes=a['modes']))
    # piores perdas primeiro: por perda média combo-ponderada (pior = maior)
    spots.sort(key=lambda s: (-(s['mean_loss_combo_weighted'] or 0.0)))
    for unit in worst:
        worst[unit].sort(key=lambda d: -d['loss'])
    return dict(
        source=os.path.relpath(PREFLOP_HRC, _HERE), eps=eps,
        nodes_scored=len(nodes), by_spot=spots,
        worst_by_unit={u: v[:25] for u, v in worst.items()},
        non_scored=non_scored, truncated_no_mass=truncated)


# --------------------------------------------------------------------------- PÓS-FLOP concordância
def _parse_flop(s):
    return [s[i:i + 2] for i in (0, 2, 4)]


def _postflop_state(pot_bb, stack_bb):
    return {'positions': {'hero': 'BTN', 'bb': 'BB'},
            'seats': {'hero': {'occupied': True, 'stack_bb': stack_bb},
                      'bb': {'occupied': True, 'stack_bb': stack_bb}},
            'pot': {'pot_bb': pot_bb}, 'to_call': {'to_call_bb': 0}}


def _solver_coarse(actions, freq):
    """'check'/'bet' (check vs soma de apostas) e decisividade ('check'/'bet'/'mix')."""
    idx_ck = actions.index('check') if 'check' in actions else 0
    check = freq[idx_ck]
    bet = sum(f for i, f in enumerate(freq) if i != idx_ck)
    coarse = 'check' if check >= bet else 'bet'
    if check >= DECISIVE:
        dec = 'check'
    elif bet >= DECISIVE:
        dec = 'bet'
    else:
        dec = 'mix'
    return coarse, dec


def postflop_benchmark(paths=POSTFLOP_SRP, *, advise_fn=None, hand_strength_fn=None):
    """Concordância check-vs-aposta no nó de c-bet do flop (per-combo) dos packs SRP, por spot.
    Consulta `advise_postflop` (BTN IP vs BB, pote de um raise só). Só CONSULTA o advisor.
    `advise_fn`/`hand_strength_fn` injetáveis p/ teste isolado; None => consulta a produção."""
    if advise_fn is None:
        from postflop_advisor import advise_postflop as advise_fn
    if hand_strength_fn is None:
        from postflop_eval import hand_strength as hand_strength_fn
    advise_postflop = advise_fn
    hand_strength = hand_strength_fn

    out = []
    for path in paths:
        if not os.path.exists(path):
            out.append(dict(spot=os.path.basename(path), error='FONTE_AUSENTE', path=path))
            continue
        with open(path, encoding='utf-8') as fh:
            pack = json.load(fh)
        pot_bb = pack.get('pot_bb') or 5.5
        stack_bb = pack.get('stack_bb') or 38.0
        total = agree = dec_total = dec_agree = mix_n = 0
        leak_passivo = {}        # cérebro check, solver aposta
        leak_agressivo = {}      # cérebro aposta, solver check
        for entry in pack['flops']:
            actions = entry.get('agg_actions') or pack.get('our_sizes') \
                or ['check', 'b33', 'b50', 'b70', 'allin']
            if 'check' not in actions:
                continue
            board = _parse_flop(entry['flop'])
            for combo, freq in (entry.get('agg') or {}).items():
                hero = [combo[:2], combo[2:]]
                if hero[0] in board or hero[1] in board:
                    continue
                s, dec = _solver_coarse(actions, freq)
                try:
                    adv = advise_postflop(_postflop_state(pot_bb, stack_bb), hero, board,
                                          street='FLOP', mode='chip_ev', aggressor='hero',
                                          pot_type='single_raised')
                except Exception:
                    continue
                rec = (adv.get('recommended') or '').lower()
                h = 'bet' if rec in ('bet', 'raise', 'all_in') else 'check'
                total += 1
                if dec == 'mix':
                    mix_n += 1
                else:
                    dec_total += 1
                    if dec == h:
                        dec_agree += 1
                if s == h:
                    agree += 1
                    continue
                st = hand_strength(hero, board)
                cat = (st or {}).get('made', 'unknown')
                tgt = leak_passivo if (s == 'bet' and h == 'check') else leak_agressivo
                tgt[cat] = tgt.get(cat, 0) + 1
        out.append(dict(
            spot=pack.get('spot') or os.path.basename(path),
            source=os.path.relpath(path, _HERE),
            pot_bb=pot_bb, stack_bb=stack_bb, flops=len(pack['flops']),
            decisions=total, agree=agree,
            agreement_pct=round(100.0 * agree / total, 2) if total else None,
            decisive_total=dec_total, decisive_agree=dec_agree,
            decisive_agreement_pct=round(100.0 * dec_agree / dec_total, 2) if dec_total else None,
            mixed_nodes=mix_n, mixed_pct=round(100.0 * mix_n / total, 2) if total else None,
            leak_passivo_brain_check_solver_bet=dict(
                sorted(leak_passivo.items(), key=lambda x: -x[1])),
            leak_agressivo_brain_bet_solver_check=dict(
                sorted(leak_agressivo.items(), key=lambda x: -x[1]))))
    # piores primeiro: menor concordância em nós decisivos no topo
    out.sort(key=lambda r: (r.get('decisive_agreement_pct') is None,
                            r.get('decisive_agreement_pct') or 0.0))
    return out


# ------------------------------------------------------------------------------- pendências
def source_pendencies():
    """Fontes reais que existem mas NÃO entram no EV-loss/concordância da v1 (honestidade)."""
    pend = []
    trees = os.path.join(_STRAT, 'preflop_trees')
    n_trees = len([f for f in os.listdir(trees) if f.endswith('.json')]) if os.path.isdir(trees) else 0
    if n_trees:
        pend.append('preflop_trees/*.json (%d árvores CFR com ev_bb por mão): fonte de EV '
                    'adicional; requer consulta via scenario=/tree_book no advise — não '
                    'cabeada neste runner v1.' % n_trees)
    for extra, why in [
            ('postflop_solver/as7d2c_pr12_flop_turn.json.gz',
             'turn per-combo; casar turn ao vivo exige histórico pós-flop (não há EV: grading=freq)'),
            ('postflop_solver/turn_pack_24boards.json.gz',
             '24 boards flop+turn; mesma restrição de histórico; sem EV'),
            ('postflop_solver/sb40_srp_shadow.json.gz',
             'família SB SRP; formato distinto (flops não-dict) — adaptador próprio pendente')]:
        if os.path.exists(os.path.join(_STRAT, extra)):
            pend.append('%s: %s.' % (extra, why))
    return pend


def run(*, eps=DEFAULT_EPS, preflop_limit=None, postflop=True, preflop=True):
    from preflop_advisor import PreflopAdvisor
    report = dict(eps=eps, pendencies=source_pendencies())
    if preflop:
        with open(PREFLOP_HRC, encoding='utf-8') as fh:
            pack = json.load(fh)
        advisor = PreflopAdvisor.from_file(PREFLOP_HRC, strict=False)
        report['preflop'] = preflop_benchmark(advisor, pack, eps=eps, limit=preflop_limit)
    if postflop:
        report['postflop'] = postflop_benchmark()
    return report


# -------------------------------------------------------------------------------- relatório
def format_report(report):
    L = ['=' * 78,
         'BENCHMARK v1 — cérebro do Henrique vs solver de referência (OFFLINE, estudo)',
         '=' * 78]
    pre = report.get('preflop')
    if pre:
        L.append('')
        L.append('## PRE-FLOP — EV-loss por decisao (eps=%s; bb=chip, pct=equidade ICM)' % report['eps'])
        L.append('   fonte: %s | nós pontuados: %d' % (pre['source'], pre['nodes_scored']))
        L.append('   (w = combo-ponderado; "match" = cerebro no MESMO no do solver; "aprox" '
                 'inclui bucket/borrow/spread-fallback)')
        L.append('   %-12s %-4s %7s %7s %13s %11s %8s %13s %11s' % (
            'spot', 'unit', 'decis.', 'match%', 'EVloss/dec', 'otima%',
            '| match:', 'EVloss/dec', 'otima%'))
        for s in pre['by_spot']:
            L.append('   %-12s %-4s %7d %6s%% %13s %10s%% %8s %13s %10s%%' % (
                s['spot'], s['unit'], s['decisions'], s['matched_pct'],
                s['mean_loss_combo_weighted'],
                round(100.0 * (s['optimal_action_rate'] or 0), 2), '',
                s['matched_mean_loss_combo_weighted'],
                round(100.0 * (s['matched_optimal_action_rate'] or 0), 2)
                if s['matched_optimal_action_rate'] is not None else None))
        for unit, rows in pre['worst_by_unit'].items():
            L.append('')
            L.append('   PIORES PERDAS (unit=%s) — spot/mode/stack/mao: cerebro->otima = perda [match]' % unit)
            for d in rows[:15]:
                L.append('     %-12s %-7s %3sbb %-4s %-5s  %s->%s = %s  [%s]' % (
                    d['spot'], d['mode'], d['stack'], d['hero'], d['hand'],
                    d['brain'], d['optimal'], d['loss'],
                    'match' if d['node_match'] else 'aprox'))
        if pre['non_scored']:
            L.append('   não-pontuadas: %s' % pre['non_scored'])
        L.append('   classes sem massa no nó (ignoradas): %d' % pre['truncated_no_mass'])
    post = report.get('postflop')
    if post:
        L.append('')
        L.append('## PÓS-FLOP — concordância check-vs-aposta (c-bet do flop, BTN vs BB)')
        L.append('   %-18s %7s %12s %14s %10s' % (
            'spot', 'decis.', 'concord.%', 'decisiv.%', 'mistos%'))
        for r in post:
            if r.get('error'):
                L.append('   %-18s  ERRO: %s' % (r['spot'], r['error']))
                continue
            L.append('   %-18s %7d %11s%% %13s%% %9s%%' % (
                r['spot'], r['decisions'], r['agreement_pct'],
                r['decisive_agreement_pct'], r['mixed_pct']))
            if r['leak_passivo_brain_check_solver_bet']:
                L.append('       leak passivo (cérebro CHECK, solver APOSTA): %s'
                         % r['leak_passivo_brain_check_solver_bet'])
            if r['leak_agressivo_brain_bet_solver_check']:
                L.append('       leak agressivo (cérebro APOSTA, solver CHECK): %s'
                         % r['leak_agressivo_brain_bet_solver_check'])
    if report.get('pendencies'):
        L.append('')
        L.append('## PENDÊNCIAS DE FONTE (existe, não entra na v1):')
        for p in report['pendencies']:
            L.append('   - %s' % p)
    L.append('=' * 78)
    return '\n'.join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Benchmark v1 cérebro vs solver (offline, estudo)')
    ap.add_argument('--eps', type=float, default=DEFAULT_EPS)
    ap.add_argument('--preflop-limit', type=int, default=None)
    ap.add_argument('--no-postflop', action='store_true')
    ap.add_argument('--no-preflop', action='store_true')
    ap.add_argument('--json', default=None, help='grava o relatório estruturado neste arquivo')
    a = ap.parse_args(argv)
    try:                                                  # Windows: stdout cp1252 -> utf-8
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError):
        pass
    sys.path.insert(0, _HERE)
    report = run(eps=a.eps, preflop_limit=a.preflop_limit,
                 postflop=not a.no_postflop, preflop=not a.no_preflop)
    print(format_report(report))
    if a.json:
        with open(a.json, 'w', encoding='utf-8') as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
        print('\n[relatório estruturado -> %s]' % a.json)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
