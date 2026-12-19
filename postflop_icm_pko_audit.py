"""F65 — AUDITOR (census) da família ICM/PKO PÓS-FLOP sobre o corpus real. READ-ONLY.

Reproduz a decisão VIVA exata (router por room, mesmo make_on_state do vivo) e, em cada spot
de CALL-OFF pós-flop em contexto de torneio (ICM/PKO), aplica o OVERLAY de sombra
(`postflop_icm_pko_shadow`) e classifica a divergência pela RÉGUA HOMOLOGADA. Não clica, não
arma, não escreve no repo. Exclui a sessão viva (2026-12-18) por padrão.

Uso:
  python postflop_icm_pko_audit.py <dump.jsonl> [<dump2.jsonl> ...]
  python postflop_icm_pko_audit.py --corpus          # todos os logs/suprema_raw/*.jsonl (excl 18/12)
"""
from __future__ import annotations
import argparse
import collections
import glob
import json
import os

import postflop_icm_pko_shadow as sc

DEFAULT_LOGDIR = r"C:/Meus Projetos/Aplicativos/_repo_software/logs/suprema_raw"
_GAME_EVENTS = {'gameinfo', 'moveturn', 'prompt', 'gamestart', 'gameover', 'updateseat', 'KOdata'}


def _is_pko_state(state):
    seats = state.get('seats') or {}
    if isinstance((state.get('mtt') or {}).get('bounty_base'), (int, float)):
        return True
    return any(isinstance(v.get('bounty_raw'), (int, float))
               for v in seats.values() if isinstance(v, dict))


def audit_files(paths, *, bb=600.0, scale_calibrated=False):
    import suprema_multi
    from assistir_suprema import load_advisor, make_on_state
    advisor = load_advisor()

    tally = collections.Counter()
    by_tag = collections.Counter()
    by_made = collections.Counter()
    tighten_by_made = collections.Counter()
    pko_blocked = collections.Counter()
    examples = []
    spots = 0

    for path in paths:
        router = suprema_multi.SupremaRouter(bb_chips=bb)
        cbs = {}

        def make_emit(room):
            def emit(state, advice, plan, hero):
                nonlocal spots
                state = state or {}
                advice = advice or {}
                board = state.get('board') or []
                if len(board) < 3:
                    return                      # pré-flop fora
                to_call = (state.get('to_call') or {}).get('to_call_bb')
                if not (isinstance(to_call, (int, float)) and to_call > 0):
                    return                      # sem call-off (check grátis) fora
                mtt = state.get('mtt') or {}
                dv = sc.derive_stage(mtt)
                if not dv['has_icm_context']:
                    tally['sem_contexto_icm'] += 1
                    return                      # sem dado de ICM -> fora da família
                spots += 1
                o = sc.overlay_from_state(state, advice, scale_calibrated=scale_calibrated)
                tally['familia_spots'] += 1
                by_tag[o['ruler_tag'] or 'NONE'] += 1
                made = advice.get('made') or 'none'
                by_made[made] += 1
                tally[o['shift']] += 1
                if 'SEM_CALIBRACAO_PKO' in o['notes']:
                    pko_blocked[made] += 1
                if o['shift'] == 'TIGHTEN_CALLOFF_TO_FOLD':
                    tighten_by_made[made] += 1
                    if len(examples) < 25:
                        examples.append(dict(
                            room=room, board=list(board), made=made,
                            recommended=advice.get('recommended'), stage=dv['stage'],
                            field=dv['field_fraction'], rp=o['rp'],
                            req_chip=o['req_equity_chip'], req_icm=o['req_equity_icm'],
                            delta=o['delta_req'], pot=(state.get('pot') or {}).get('pot_bb'),
                            to_call=to_call, pko=_is_pko_state(state)))
            return emit

        def on_state_for(room):
            cb = cbs.get(room)
            if cb is None:
                cb = make_on_state(advisor, mode='chip_ev', stage='mid', emit=make_emit(room))
                cbs[room] = cb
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
                try:
                    room = router.feed_json(msg)
                except Exception:
                    continue
                if room is None:
                    continue
                try:
                    on_state_for(room)(router.table(room))
                except Exception:
                    continue

    return dict(tally=tally, by_tag=by_tag, by_made=by_made,
                tighten_by_made=tighten_by_made, pko_blocked=pko_blocked,
                examples=examples, spots=spots)


def _print_report(r):
    t = r['tally']
    print("=== CENSO ICM/PKO PÓS-FLOP (call-off, contexto de torneio) ===")
    print("spots de call-off pós-flop com contexto ICM .... %d" % t.get('familia_spots', 0))
    print("  (descartados: sem contexto de ICM ............ %d)" % t.get('sem_contexto_icm', 0))
    print("\n--- AÇÃO DO OVERLAY (shift) × BASELINE VIVO ---")
    for k in ('HOLD', 'TIGHTEN_CALLOFF_TO_FOLD', 'LOOSEN_CALLOFF_PKO', 'ABSTAIN'):
        print("  %-28s %d" % (k, t.get(k, 0)))
    conc = t.get('HOLD', 0)
    fam = t.get('familia_spots', 0) or 1
    print("  CONCORDÂNCIA (overlay=HOLD) .... %d/%d = %.1f%%" % (conc, fam, 100 * conc / fam))
    print("\n--- DIVERGÊNCIAS pela RÉGUA (ruler_tag) ---")
    for k, n in r['by_tag'].most_common():
        print("  %-26s %d" % (k, n))
    print("\n--- TIGHTEN (ICM aperta call-off marginal) por MÃO ---")
    for k, n in r['tighten_by_made'].most_common():
        print("  %-16s %d" % (k, n))
    print("\n--- PKO bloqueado por falta de calibração (SEM_CALIBRACAO_PKO) por mão ---")
    tot_block = sum(r['pko_blocked'].values())
    print("  total spots PKO servidos por fallback (sem desconto bounty): %d" % tot_block)
    for k, n in r['pko_blocked'].most_common(10):
        print("    %-16s %d" % (k, n))
    print("\n--- EXEMPLOS (até 25) ---")
    for e in r['examples']:
        print("  [%s] board=%s made=%s base=%s stage=%s field=%s rp=%s req_chip=%s req_icm=%s d=%+.3f pot=%s tc=%s pko=%s"
              % (e['room'], e['board'], e['made'], e['recommended'], e['stage'], e['field'],
                 e['rp'], e['req_chip'], e['req_icm'], e['delta'], e['pot'], e['to_call'], e['pko']))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dumps', nargs='*')
    ap.add_argument('--corpus', action='store_true')
    ap.add_argument('--logdir', default=DEFAULT_LOGDIR)
    ap.add_argument('--bb', type=float, default=600.0)
    ap.add_argument('--scale-calibrated', action='store_true',
                    help='assume BOUNTY_CHIP_SCALE calibrado (default: NÃO — ver F65 §cal)')
    args = ap.parse_args()
    if args.corpus:
        paths = sorted(f for f in glob.glob(os.path.join(args.logdir, '*.jsonl'))
                       if '2026-12-18' not in os.path.basename(f))
    else:
        paths = args.dumps
    print("arquivos: %d  (scale_calibrated=%s)" % (len(paths), args.scale_calibrated))
    r = audit_files(paths, bb=args.bb, scale_calibrated=args.scale_calibrated)
    _print_report(r)


if __name__ == '__main__':
    main()
