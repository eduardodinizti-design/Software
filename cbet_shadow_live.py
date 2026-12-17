# -*- coding: utf-8 -*-
"""F23 — CBETS EM SOMBRA COMPARATIVA (sidecar READ-ONLY sobre o advice/estado pos-flop vivos).

Liga, no MESMO seam de sombra pos-flop onde o F18 pos `of1_shadow_live` (gated `if _board:`),
a SOMBRA COMPARATIVA das duas familias de c-bet do mapa F22:

  - cbet-IP  : o PFR c-beta EM POSICAO (flop, lidera, to_call==0, hero IP). Dois motores de
               referencia:
                 * SOLVER  = `solver_cbet_shadow.lookup` (BTN vs BB ~25bb, 100 flops por
                   isomorfismo) -> coarse check/bet quando o spot cai no pacote.
                 * TEORIA  = c-bet vs BB (`postflop_cbet_bb`): c-beta range (bet) salvo board
                   de PERIGO (`cbet_check_category`) -> entao check-more. Disponivel em TODO
                   flop IP (o solver so engaja na faixa 25bb HU).
  - cbet-OOP : o PFR FORA DE POSICAO (flop, lidera, to_call==0, hero OOP). Motor = a DISCIPLINA
               de check-range OOP ja homologada no nucleo (15/12, gate CBET_OOP_CHECK_MARGINAL,
               +27pp: 56,7%->83,7%). Comparada contra o CONTRAFACTUAL NAIVE (o bug pre-fix que
               range-betava OOP sempre que a posicao tinha freq de c-bet) -> a divergencia
               `disciplina CHECA onde o naive APOSTAVA` e exatamente a sobre-agressao removida.

Por spot pos-flop grava 1 linha por FAMILIA em logs/shadow/cbet_shadow.jsonl: a recomendacao
de cada motor, a decisao real (live), e a CLASSE de divergencia vs a decisao viva (e, de
quebra, vs a heuristica-base / vs o naive). SO-LOG: NAO muta o advice.

CERCA DURA (F23, padrao F18):
  - INVARIANCIA: a decisao VIVA e BYTE-IDENTICA com o sidecar ligado ou desligado. `observe_live`
    NAO muta o advice (recommended/sizing/plan/caveats intocados); so LE advice+estado e grava
    no LOG PROPRIO. Prova: `python cbet_shadow_live.py --invariance`.
  - Nao toca politica base (ranges/sizes/roteamento), clique/executor, nem decisoes.jsonl.
  - DONO UNICO do seam pos-flop (Regra 9). Nao toca o emit PRE-FLOP (F19).
  - Kill-switch NVT_CBET_SHADOW p/ DESLIGAR (default LIGADO-sombra). Nada arma; arme = §7 + Eduardo.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

DEFAULT_LOG = os.path.join('logs', 'shadow', 'cbet_shadow.jsonl')

# Kill-switch: LIGADO por padrao (sombra arma em toda sessao). Para DESLIGAR, NVT_CBET_SHADOW
# em {0,off,false,no,nao,n,disable,disabled}. (LEI: o switch e p/ DESLIGAR.)
_OFF_VALUES = frozenset({'0', 'off', 'false', 'no', 'nao', 'n', 'disable', 'disabled'})

_FAMILIES = ('cbet_ip', 'cbet_oop')


def enabled(env=None):
    """A sombra de c-bet deve gravar? True por padrao; False so se NVT_CBET_SHADOW for um
    valor de desligamento explicito."""
    env = env if env is not None else os.environ
    val = str(env.get('NVT_CBET_SHADOW', '') or '').strip().lower()
    return val not in _OFF_VALUES


# ---------------------------------------------------------------------------
# normalizacao de acao -> coarse (bet/check/call/fold) — pergunta e APOSTA-vs-CHECK
# ---------------------------------------------------------------------------
_COARSE = {'bet': 'bet', 'raise': 'bet', 'all_in': 'bet', 'allin': 'bet',
           'check': 'check', 'call': 'call', 'fold': 'fold'}


def _coarse(rec):
    """`recommended` -> coarse de 4 (bet inclui raise/all_in). None quando sem recomendacao."""
    if not rec:
        return None
    return _COARSE.get(str(rec).lower().replace('-', '_'))


# ---------------------------------------------------------------------------
# derivacao de contexto do estado/advice vivos (best-effort, honesto)
# ---------------------------------------------------------------------------
_POS_RANK = {'SB': 0, 'BB': 1, 'UTG': 2, 'UTG1': 3, 'UTG2': 4, 'UTG+1': 3, 'UTG+2': 4,
             'LJ': 5, 'MP': 5, 'MP1': 5, 'MP2': 6, 'HJ': 6, 'CO': 7, 'BTN': 8, 'BU': 8}


def _hero_in_position(positions):
    """True/False se o hero age por ULTIMO (IP) vs os vilaos; None se indeterminado. Mesma
    regra do postflop_advisor (ordem de acao pos-flop)."""
    if not positions:
        return None
    hp = _POS_RANK.get(positions.get('hero'))
    if hp is None:
        return None
    vr = [_POS_RANK[p] for k, p in positions.items() if k != 'hero' and p in _POS_RANK]
    return (hp > max(vr)) if vr else None


def _villain_pos(positions):
    """Posicao do UNICO vilao (HU). None se houver 0 ou >1 posicoes de vilao conhecidas."""
    if not positions:
        return None
    vs = [p for k, p in positions.items() if k != 'hero' and p in _POS_RANK]
    return vs[0] if len(vs) == 1 else None


def _to_call(advice, state):
    tc = (advice or {}).get('to_call_bb')
    if not isinstance(tc, (int, float)):
        tc = ((state or {}).get('to_call') or {}).get('to_call_bb')
    return tc if isinstance(tc, (int, float)) else None


def _pot_bb(advice, state):
    p = (advice or {}).get('pot_bb')
    if not isinstance(p, (int, float)):
        p = ((state or {}).get('pot') or {}).get('pot_bb')
    return p if isinstance(p, (int, float)) else None


def _hero_cards(advice, state):
    hc = (advice or {}).get('hero_cards')
    if hc and len(hc) == 2:
        return hc
    seats = (state or {}).get('seats') or {}
    hc = (seats.get('hero') or {}).get('cards')
    return hc if hc and len(hc) == 2 else None


def _stack_bb(seats, who):
    return (((seats or {}).get(who) or {}).get('stack_bb'))


# ---------------------------------------------------------------------------
# motor cbet-IP (solver + teoria c-bet vs BB)
# ---------------------------------------------------------------------------
def _solver_ip(hero, board, *, hero_pos, villain_pos, pot_bb, hero_stack, villain_stack):
    """Coarse do SOLVER (nó `agg` = c-bet do IP vs check). Devolve dict(engine, decisive,
    combo_in_range, covered) ou None se o spot/flop/stack nao e coberto pelo pacote."""
    try:
        import solver_cbet_shadow
        sh = solver_cbet_shadow.lookup(
            hero, board, hero_pos=hero_pos, villain_pos=villain_pos,
            to_call_bb=0, pot_bb=pot_bb, hero_stack_bb=hero_stack,
            villain_stack_bb=villain_stack, mode='chip_ev')
    except Exception:  # noqa: BLE001 — sombra nunca quebra o vivo
        return None
    if not isinstance(sh, dict) or sh.get('side') != 'agg':
        return None
    if not sh.get('combo_in_range'):
        return dict(engine=None, decisive=None, combo_in_range=False, covered=True)
    return dict(engine=sh.get('coarse'), decisive=bool(sh.get('decisive')),
                combo_in_range=True, covered=True)


def _theory_ip(board, hero_pos, hero_stack):
    """Coarse da TEORIA c-bet vs BB: 'check' em board de PERIGO (checar-more), senao 'bet'
    (c-beta range pequeno). Devolve (engine, danger_cat) — disponivel em todo flop IP."""
    try:
        from postflop_eval import classify_board
        import postflop_cbet_bb
        bclass = classify_board(list(board)[:3])
        cat = postflop_cbet_bb.cbet_check_category(bclass, stack_bb=hero_stack)
        return ('check' if cat else 'bet'), cat
    except Exception:  # noqa: BLE001
        return None, None


# ---------------------------------------------------------------------------
# motor cbet-OOP (disciplina de check-range vs contrafactual naive)
# ---------------------------------------------------------------------------
def _naive_oop(board, hero_pos, hero_stack):
    """Contrafactual NAIVE (o bug pre-fix 15/12): range-betava OOP sempre que a POSICAO tinha
    freq de c-bet (RANGEBET_CBET_SMALL pisava o check OOP). Devolve 'bet' quando a posicao e
    reconhecida (teria apostado), senao None."""
    try:
        import postflop_cbet_bb
        f = postflop_cbet_bb.cbet_freq_vs_bb(hero_pos, hero_stack)
        return 'bet' if f else None
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------------------
# avaliacao por familia (PURO, nao muta nada)
# ---------------------------------------------------------------------------
def _is_flop_lead(advice, state):
    """O spot e um nó de c-bet de FLOP em que o hero LIDERA (to_call==0)? Devolve
    (ok, board, positions, hip) — hip = hero_in_position (True/False/None)."""
    adv = advice or {}
    if adv.get('phase') != 'postflop':
        return False, None, None, None
    board = (state or {}).get('board') or []
    if len(board) != 3:                              # so FLOP
        return False, None, None, None
    tc = _to_call(adv, state)
    if tc is None or tc > 0:                          # so LIDER (ninguem apostou)
        return False, None, None, None
    positions = (state or {}).get('positions') or {}
    return True, board, positions, _hero_in_position(positions)


def evaluate_ip(advice, state):
    """Registro comparativo da familia cbet-IP (hero IP, flop, lidera). None fora do dominio."""
    ok, board, positions, hip = _is_flop_lead(advice, state)
    if not ok or hip is not True:                    # IP = hero age por ultimo (provado)
        return None
    adv = advice or {}
    rec = adv.get('recommended')
    if not rec:
        return None
    live = _coarse(rec)
    heur = _coarse(adv.get('heuristic_recommended') or rec)
    seats = (state or {}).get('seats') or {}
    hero = _hero_cards(adv, state)
    hero_pos = positions.get('hero')
    vpos = _villain_pos(positions)
    solver = None
    if hero and vpos:
        solver = _solver_ip(hero, board, hero_pos=hero_pos, villain_pos=vpos,
                            pot_bb=_pot_bb(adv, state), hero_stack=_stack_bb(seats, 'hero'),
                            villain_stack=_stack_bb(seats, _villain_seat(positions)))
    theory, danger = _theory_ip(board, hero_pos, _stack_bb(seats, 'hero'))
    rec_dict = dict(
        family='cbet_ip', node='pfr_cbet_ip_flop', street='FLOP',
        hero_pos=hero_pos, villain_pos=vpos, made=adv.get('made'),
        decisao_real=live, heuristica=heur,
        theory_engine=theory, theory_danger_board=danger,
        solver_engine=(solver or {}).get('engine') if solver else None,
        solver_covered=bool(solver and solver.get('covered')),
        solver_decisive=(solver or {}).get('decisive') if solver else None,
        solver_combo_in_range=(solver or {}).get('combo_in_range') if solver else None,
        div_theory_vs_live=_div(theory, live),
        div_theory_vs_heuristic=_div(theory, heur),
        div_solver_vs_live=(_div((solver or {}).get('engine'), live)
                            if solver and solver.get('engine') else None),
        inputs_note='advice+state vivos; solver so engaja em BTN-vs-BB ~25bb (100 flops); '
                    'teoria c-bet vs BB disponivel em todo flop IP',
    )
    return rec_dict


def evaluate_oop(advice, state):
    """Registro comparativo da familia cbet-OOP (hero OOP, flop, lidera). None fora do dominio."""
    ok, board, positions, hip = _is_flop_lead(advice, state)
    if not ok or hip is not False:                   # OOP = hero NAO age por ultimo (provado)
        return None
    adv = advice or {}
    rec = adv.get('recommended')
    if not rec:
        return None
    live = _coarse(rec)
    caveats = adv.get('caveats') or []
    # DISCIPLINA = a decisao do nucleo OOP (= live). Sinaliza se o gate de check-marginal
    # (ou o carve-out L1 de board seco) atuou neste spot.
    discipline = live
    marginal_check = 'CBET_OOP_CHECK_MARGINAL' in caveats
    l1_dry_bet = 'CBET_OOP_DRY_BOARD_L1' in caveats
    seats = (state or {}).get('seats') or {}
    hero_pos = positions.get('hero')
    naive = _naive_oop(board, hero_pos, _stack_bb(seats, 'hero'))
    return dict(
        family='cbet_oop', node='pfr_cbet_oop_flop', street='FLOP',
        hero_pos=hero_pos, villain_pos=_villain_pos(positions), made=adv.get('made'),
        decisao_real=live, discipline_engine=discipline,
        oop_check_marginal_fired=marginal_check, oop_l1_dry_bet_fired=l1_dry_bet,
        naive_engine=naive,
        div_discipline_vs_live=_div(discipline, live),      # == concorda por construcao (audita o gate)
        div_discipline_vs_naive=_div(discipline, naive),    # sobre-agressao removida (+27pp)
        inputs_note='disciplina OOP = decisao do nucleo (homolog. 15/12); naive = contrafactual '
                    'pre-fix (range-bet OOP sempre que a posicao tinha freq)',
    )


def _villain_seat(positions):
    """Nome do seat do unico vilao (p/ pegar o stack). 'v1' por padrao quando HU."""
    for k in (positions or {}):
        if k != 'hero' and (positions or {}).get(k) in _POS_RANK:
            return k
    return 'v1'


def _div(engine, other):
    """Classe de divergencia entre a recomendacao de um motor e outra (live/heuristica/naive).
    None quando falta um dos lados."""
    if not engine or not other:
        return None
    if engine == other:
        return 'concorda'
    return '%s_vs_%s' % (engine, other)                  # ex.: 'check_vs_bet'


def evaluate(advice, state):
    """PURO. Devolve a lista de registros comparativos (0..2) para UM spot pos-flop."""
    out = []
    for fn in (evaluate_ip, evaluate_oop):
        try:
            r = fn(advice, state)
        except Exception:  # noqa: BLE001 — sombra jamais derruba o vivo
            r = None
        if r is not None:
            out.append(r)
    return out


# ===========================================================================
# log proprio append-only (dedup por mao/rua/familia)
# ===========================================================================
class CbetShadowLog:
    """Escritor append-only do log proprio da F23 (logs/shadow/cbet_shadow.jsonl).

    Dedup por (table, hand_id, family, street, decisao_real) -> 1 linha por SPOT/familia (nao
    por frame). Best-effort: nunca levanta (sombra jamais derruba o vivo)."""

    def __init__(self, path=DEFAULT_LOG, *, dedup=True, max_seen=20000):
        self.path = path
        self._dedup = dedup
        self._seen = set()
        self._max_seen = max_seen

    def _key(self, rec, table, hand_id):
        return (table, hand_id, rec.get('family'), rec.get('street'), rec.get('decisao_real'))

    def write(self, rec, *, table=None, hand_id=None, ts=None):
        if not isinstance(rec, dict):
            return False
        if self._dedup:
            k = self._key(rec, table, hand_id)
            if k in self._seen:
                return False
            if len(self._seen) >= self._max_seen:
                self._seen.clear()
            self._seen.add(k)
        line = dict(rec)
        line['ts'] = ts or datetime.now(timezone.utc).isoformat()
        line['table'] = table
        line['hand_id'] = hand_id
        try:
            directory = os.path.dirname(self.path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(self.path, 'a', encoding='utf-8') as fh:
                fh.write(json.dumps(line, ensure_ascii=False) + '\n')
            return True
        except Exception:  # noqa: BLE001 — log best-effort
            return False


_DEFAULT_LOG_SINGLETON = None


def _default_log():
    global _DEFAULT_LOG_SINGLETON
    if _DEFAULT_LOG_SINGLETON is None:
        _DEFAULT_LOG_SINGLETON = CbetShadowLog()
    return _DEFAULT_LOG_SINGLETON


def observe_live(advice, state, *, table=None, hand_id=None, log=None, env=None):
    """ENTRADA VIVA (best-effort, NUNCA levanta, NUNCA muta o advice).

    Le o advice pos-flop ja pronto + o estado, calcula a divergencia comparativa das duas
    familias de c-bet (cbet-IP / cbet-OOP) e grava ate 1 linha por familia no log proprio.
    Devolve a lista de registros (p/ teste/overlay).

    INVARIANCIA: o advice de entrada sai INTOCADO; nada aqui altera recommended/sizing/plan/
    caveats. A decisao viva e identica com esta chamada presente ou ausente."""
    try:
        if not enabled(env):
            return []
        recs = evaluate(advice, state)
        if not recs:
            return []
        lg = log or _default_log()
        for r in recs:
            lg.write(r, table=table, hand_id=hand_id)
        return recs
    except Exception:  # noqa: BLE001 — sombra jamais derruba o vivo
        return []


# ===========================================================================
# CLI: medicao sobre corpus real + provas (invariancia / autoteste).
# ===========================================================================
def _corpus_rows():
    """Roda a decisao VIVA (evaluate) sobre o corpus do guia pos-flop (secoes cbet_ip/cbet_oop
    das 'Situacoes:' = nós de c-bet de FLOP em que o hero lidera), reusando a reconstrucao de
    spot do scorecard. Devolve [(fx, ts, adv, recs)]."""
    import json as _json
    import scorecard_guia_posflop as sc
    import postflop_advisor
    with open(sc.CORPUS, 'r', encoding='utf-8') as f:
        data = _json.load(f)
    out = []
    for fx in data:
        if fx['section'] not in ('cbet_ip', 'cbet_oop'):
            continue
        if fx['street'] != 'FLOP':
            continue
        spot = sc.classify_spot(fx)
        if spot['facing']:                           # so nós de LIDER (to_call==0)
            continue
        ts, kw = sc.build_state(fx, spot)
        adv = postflop_advisor.advise_postflop(ts, fx['hand'], fx['board'], **kw)
        if not isinstance(adv, dict):
            continue
        # o scorecard passa o board SEPARADO ao advisor; o estado VIVO (suprema) ja o traz em
        # state['board']. Injeta aqui p/ a sombra ler o mesmo que le ao vivo. hero_cards idem.
        ts = dict(ts, board=fx['board'])
        adv = dict(adv)
        adv.setdefault('hero_cards', fx['hand'])
        recs = evaluate(adv, ts)
        out.append((fx, ts, adv, recs))
    return out


def _cmd_corpus():
    rows = _corpus_rows()
    ip = [(fx, ts, adv, r) for (fx, ts, adv, recs) in rows for r in recs if r['family'] == 'cbet_ip']
    oop = [(fx, ts, adv, r) for (fx, ts, adv, recs) in rows for r in recs if r['family'] == 'cbet_oop']
    p = print
    p('=' * 74)
    p('F23 CBETS SOMBRA COMPARATIVA — decisao viva (evaluate) sobre corpus do guia')
    p('corpus: guia pos-flop (scorecard) — secoes cbet_ip / cbet_oop, nós de LIDER no FLOP')
    p('=' * 74)

    # ---- cbet-IP ----
    p('')
    p('[cbet-IP]  spots IP (lider, flop): %d' % len(ip))
    if ip:
        solver_cov = [r for (_, _, _, r) in ip if r['solver_covered']]
        th_div = [r for (_, _, _, r) in ip if r['div_theory_vs_live'] not in (None, 'concorda')]
        th_meas = [r for (_, _, _, r) in ip if r['div_theory_vs_live'] is not None]
        sv_div = [r for (_, _, _, r) in ip if r['div_solver_vs_live'] not in (None, 'concorda')]
        p('  teoria c-bet vs BB x decisao viva (concordancia): %d/%d = %.1f%%'
          % (len(th_meas) - len(th_div), len(th_meas),
             100.0 * (len(th_meas) - len(th_div)) / max(1, len(th_meas))))
        p('    divergencia (teoria x live): %d  (ex.: teoria bet, advisor check em board de perigo)'
          % len(th_div))
        p('  SOLVER engajou (spot BTN-vs-BB ~25bb no pacote): %d de %d'
          % (len(solver_cov), len(ip)))
        p('    divergencia (solver x live) onde engajou e com combo: %d' % len(sv_div))
        p('    => offline-oraculo (F3/postflop_homologation): 73,47%% geral / 82,62%% nós decisivos')

    # ---- cbet-OOP ----
    p('')
    p('[cbet-OOP] spots OOP (lider, flop): %d' % len(oop))
    if oop:
        marg = [r for (_, _, _, r) in oop if r['oop_check_marginal_fired']]
        l1 = [r for (_, _, _, r) in oop if r['oop_l1_dry_bet_fired']]
        naive_div = [r for (_, _, _, r) in oop if r['div_discipline_vs_naive'] not in (None, 'concorda')]
        naive_meas = [r for (_, _, _, r) in oop if r['div_discipline_vs_naive'] is not None]
        live_check = [r for (_, _, _, r) in oop if r['decisao_real'] == 'check']
        live_bet = [r for (_, _, _, r) in oop if r['decisao_real'] == 'bet']
        p('  decisao viva: check=%d  bet=%d' % (len(live_check), len(live_bet)))
        p('  gate CBET_OOP_CHECK_MARGINAL disparou: %d  |  carve-out L1 board seco (bet): %d'
          % (len(marg), len(l1)))
        p('  DISCIPLINA x NAIVE (contrafactual pre-fix): divergencia %d/%d = %.1f%%'
          % (len(naive_div), len(naive_meas),
             100.0 * len(naive_div) / max(1, len(naive_meas))))
        p('    (= sobre-agressao OOP removida pela homolog. 15/12: cbet_oop 56,7%%->83,7%%, +27pp)')

    # amostra
    p('')
    p('amostra de registros vivos (as linhas gravadas em cbet_shadow.jsonl):')
    for fx, ts, adv, r in (ip[:3] + oop[:3]):
        if r['family'] == 'cbet_ip':
            p('  IP  %-9s board=%-8s hero=%-5s | live=%s theory=%s(div=%s) solver=%s cov=%s'
              % (fx['section'], ''.join(fx['board']), ''.join(fx['hand']),
                 r['decisao_real'], r['theory_engine'], r['div_theory_vs_live'],
                 r['solver_engine'], r['solver_covered']))
        else:
            p('  OOP %-9s board=%-8s hero=%-5s | live=%s disc=%s naive=%s div_naive=%s marg=%s'
              % (fx['section'], ''.join(fx['board']), ''.join(fx['hand']),
                 r['decisao_real'], r['discipline_engine'], r['naive_engine'],
                 r['div_discipline_vs_naive'], r['oop_check_marginal_fired']))


def _cmd_invariance():
    """Prova de invariancia: observe_live NUNCA muta o advice. Compara o advice (json canonico)
    antes e depois da chamada, num spot IP e num spot OOP (onde os motores 'atuariam')."""
    import copy
    ok_all = True
    cases = [
        ('IP  (BTN vs BB, flop, lider)', dict(
            phase='postflop', recommended='bet', heuristic_recommended='check', made='air',
            pot_odds=None, to_call_bb=0.0, hero_cards=['Ad', 'Kd'], sizing={'size_bb': 1.0},
            caveats=['CBET_VS_BB_FREQ_70'], plan={'action': 'bet'}),
         {'board': ['8h', '2s', '2d'], 'to_call': {'to_call_bb': 0.0},
          'pot': {'pot_bb': 5.5}, 'positions': {'hero': 'BTN', 'v1': 'BB'},
          'seats': {'hero': {'stack_bb': 25.0}, 'v1': {'stack_bb': 25.0}}}),
        ('OOP (CO vs BTN, flop, lider)', dict(
            phase='postflop', recommended='check', made='air', pot_odds=None, to_call_bb=0.0,
            hero_cards=['9c', '8c'], sizing={'size_bb': 0.0},
            caveats=['CBET_OOP_CHECK_MARGINAL'], plan={'action': 'check'}),
         {'board': ['Ks', '7d', '2c'], 'to_call': {'to_call_bb': 0.0},
          'pot': {'pot_bb': 5.5}, 'positions': {'hero': 'CO', 'v1': 'BTN'},
          'seats': {'hero': {'stack_bb': 40.0}, 'v1': {'stack_bb': 40.0}}}),
    ]
    for label, base, st in cases:
        before = json.dumps(base, sort_keys=True, default=str)
        snapshot = copy.deepcopy(base)
        recs = observe_live(base, st, table='T', hand_id='H1',
                            log=CbetShadowLog(path=os.devnull, dedup=False))
        after = json.dumps(base, sort_keys=True, default=str)
        ok = before == after and base == snapshot
        ok_all = ok_all and ok
        fam = recs[0]['family'] if recs else None
        print('INVARIANCIA %s: advice byte-identico on/off -> %s' % (label, 'OK' if ok else 'FALHA'))
        print('  familia=%s  recommended intocado=%s  registros=%d'
              % (fam, base['recommended'], len(recs)))
    off = observe_live(cases[0][1], cases[0][2], env={'NVT_CBET_SHADOW': 'off'},
                       log=CbetShadowLog(path=os.devnull))
    print('  kill-switch NVT_CBET_SHADOW=off -> observe_live devolve [] : %s' % (off == []))
    return 0 if ok_all else 1


def main(argv=None):
    import sys
    argv = list(sys.argv[1:] if argv is None else argv)
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if '--invariance' in argv:
        return _cmd_invariance()
    _cmd_corpus()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
