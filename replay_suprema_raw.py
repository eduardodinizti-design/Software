"""Harness de REPLAY offline dos frames crus da Suprema (logs/suprema_raw/*.jsonl).

Reproduz a decisão VIVA exata SEM Frida/SSL: roteia cada `msg` por roomID (SupremaRouter,
uma SupremaTable por sala — IGUAL ao multi-mesa vivo) e roda o MESMO make_on_state
(SpotGate + decide_and_plan) por sala. Captura, por decisão, o estado que o cérebro
recebeu + recomendação + nº de oponentes + caveats.

Serve, 100% offline:
  • reproduzir uma mão específica         (--hero 9d,7d)
  • auditar o PERFIL de agressão pós-flop + distribuição de oponentes
  • LISTAR os spots agressivos pós-flop (--list-aggr) p/ conferência (homologação do fix)

READ-ONLY: não clica, não ataca Frida, não toca estado vivo.

Uso:
  python replay_suprema_raw.py logs/suprema_raw/suprema_c0_2026-12-03.jsonl
  python replay_suprema_raw.py <dump.jsonl> --hero 9d,7d
  python replay_suprema_raw.py <dump.jsonl> --list-aggr
"""
import argparse
import collections
import json

_GAME_EVENTS = {'gameinfo', 'moveturn', 'prompt', 'gamestart',
                'gameover', 'updateseat', 'KOdata'}
_AGGR = ('bet', 'raise', 'all_in', 'three_bet')


def replay(path, *, bb=600.0, mode='chip_ev', stage='mid', on_decision=None):
    """Replaya `path` (router por room) e devolve (decisoes, stats)."""
    import suprema_multi
    from assistir_suprema import load_advisor, make_on_state
    advisor = load_advisor()
    router = suprema_multi.SupremaRouter(bb_chips=bb)
    on_state_by_room = {}          # room -> callback (SpotGate próprio, como no vivo)
    decisions = []
    stats = {'events': 0, 'erros_feed': 0, 'erros_decide': 0, 'rooms': 0}

    def _make_emit(room):
        def emit(state, advice, plan, hero):
            state = state or {}
            advice = advice or {}
            plan = plan or {}
            rec = dict(
                room=room,
                hand_id=state.get('hand_id'),
                board=list(state.get('board') or []),
                pos=(state.get('positions') or {}).get('hero'),
                to_call=(state.get('to_call') or {}).get('to_call_bb'),
                pot=(state.get('pot') or {}).get('pot_bb'),
                hero=list(hero) if isinstance(hero, (list, tuple)) else hero,
                recommended=advice.get('recommended'),
                plan=plan.get('action'),
                made=advice.get('made'),
                opponents=advice.get('opponents'),
                pot_type=state.get('pot_type'),
                aggressor=state.get('aggressor'),
                villain_line=state.get('villain_line'),
                positions=dict(state.get('positions') or {}),
                caveats=list(advice.get('caveats') or []),
                cheap_call_shadow=advice.get('cheap_call_shadow'),
            )
            decisions.append(rec)
            if on_decision:
                on_decision(rec)
        return emit

    def _on_state_for(room):
        cb = on_state_by_room.get(room)
        if cb is None:
            cb = make_on_state(advisor, mode=mode, stage=stage, emit=_make_emit(room))
            on_state_by_room[room] = cb
        return cb

    with open(path, encoding='utf-8', errors='replace') as fh:
        for ln in fh:
            ln = ln.strip()
            if not ln:
                continue
            try:
                obj = json.loads(ln)
            except Exception:
                continue
            msg = obj.get('msg') if isinstance(obj, dict) else None
            if not isinstance(msg, dict) or msg.get('event') not in _GAME_EVENTS:
                continue
            stats['events'] += 1
            try:
                room = router.feed_json(msg)
            except Exception:
                stats['erros_feed'] += 1
                continue
            if room is None:
                continue
            try:
                _on_state_for(room)(router.table(room))
            except Exception:
                stats['erros_decide'] += 1
    stats['rooms'] = len(on_state_by_room)
    return decisions, stats


def _postflop(d):
    return len(d.get('board') or []) >= 3


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dump')
    ap.add_argument('--bb', type=float, default=600.0)
    ap.add_argument('--mode', default='chip_ev')
    ap.add_argument('--stage', default='mid')
    ap.add_argument('--hero', default=None, help='filtra por cartas do hero, ex: 9d,7d')
    ap.add_argument('--list-aggr', action='store_true', help='lista os spots agressivos pós-flop')
    args = ap.parse_args()

    decisions, stats = replay(args.dump, bb=args.bb, mode=args.mode, stage=args.stage)
    print('eventos=%(events)d rooms=%(rooms)d erros_feed=%(erros_feed)d erros_decide=%(erros_decide)d'
          % stats)
    print('decisoes capturadas: %d\n' % len(decisions))

    if args.hero:
        want = {c.strip() for c in args.hero.split(',')}
        alvo = [d for d in decisions if want <= set(d.get('hero') or [])]
        print('=== decisoes com hero %s: %d ===' % (sorted(want), len(alvo)))
        for d in alvo:
            print('\n[%s] board=%s pos=%s pot=%s to_call=%s opp=%s pot_type=%s aggressor=%s'
                  % (d['room'], d['board'], d['pos'], d['pot'], d['to_call'],
                     d['opponents'], d['pot_type'], d['aggressor']))
            print('  made=%s -> RECOMMENDED=%s plano=%s' % (d['made'], d['recommended'], d['plan']))
            print('  caveats=%s' % d['caveats'])
        return

    pos = [d for d in decisions if _postflop(d)]
    pre = [d for d in decisions if not _postflop(d)]
    print('pre-flop=%d pos-flop=%d' % (len(pre), len(pos)))

    cp = collections.Counter(d['recommended'] for d in pos)
    tot = sum(cp.values()) or 1
    print('\nPOS-FLOP recomendado (replay, router por room):')
    for a, n in cp.most_common():
        print('   %-10s %3d (%d%%)' % (a, n, round(100 * n / tot)))
    aggr = sum(n for a, n in cp.items() if a in _AGGR)
    print('   -> AGRESSAO pos-flop = %d/%d = %d%%' % (aggr, tot, round(100 * aggr / tot)))

    oc = collections.Counter(d['opponents'] for d in pos)
    print('\nDISTRIBUICAO de nº de OPONENTES pós-flop (deve ser realista 1-5, nao 7):')
    for k in sorted([x for x in oc if isinstance(x, int)]):
        print('   %d opp: %d decisoes' % (k, oc[k]))

    if args.list_aggr:
        print('\n=== SPOTS AGRESSIVOS pós-flop (conferir: cada um é melhora, nao spew) ===')
        for d in pos:
            if d['recommended'] in _AGGR:
                print('  [%s] %s board=%s pos=%s opp=%s to_call=%s made=%s -> %s'
                      % (d['room'], d['hero'], d['board'], d['pos'], d['opponents'],
                         d['to_call'], d['made'], d['recommended']))


if __name__ == '__main__':
    main()
