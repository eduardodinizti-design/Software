# -*- coding: utf-8 -*-
"""F10 LOCALIZADOR do over-fold (OFFLINE, SOMBRA).

Reusa a reconstrucao de spot do scorecard_guia_posflop (mesmo corpus, mesmas
suposicoes A1..A6) mas guarda o advice COMPLETO (pot_odds, to_call_bb, caveats)
para fatiar os casos de OVER-FOLD (guia=CALL -> advisor=FOLD) e tambem os
AGGRO->FOLD por: section, street, face_frac (classe de aposta do vilao),
made (classe da mao), pot_odds (classe de preco) e o CAVEAT responsavel pelo fold.

NAO altera nada. So le o corpus e chama o advisor. Argumento: --json imprime
um dump json dos casos de overfold para diff reprodutivel.
"""
import sys, os, json, collections

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = sys.argv[sys.argv.index('--repo') + 1] if '--repo' in sys.argv else os.getcwd()
sys.path.insert(0, REPO)

import scorecard_guia_posflop as sc
import postflop_advisor


def pot_odds_class(po):
    if po is None:
        return 'None'
    if po <= 0.15:
        return 'a_<=0.15_barato'
    if po <= 0.25:
        return 'b_0.15-0.25_pequeno'
    if po <= 0.40:
        return 'c_0.25-0.40_medio(BIG_BET)'
    if po <= 0.44:
        return 'd_0.40-0.44_grande'
    return 'e_>0.44_overbet'


def fold_caveat(caveats):
    """O caveat que carimba o motivo do fold (ultimo caveat nao-BASE eh o motivo)."""
    base = set(postflop_advisor.BASE_CAVEATS)
    nonbase = [c for c in caveats if c not in base]
    # procura um caveat que tenha a palavra FOLD/OVERFOLD/DOMINATED/DEVALUED
    for c in reversed(nonbase):
        U = c.upper()
        if any(k in U for k in ('FOLD', 'DOMINATED', 'DEVALUED', 'UNDERBLUFF')):
            return c
    return nonbase[-1] if nonbase else '(base-only)'


def run_full():
    with open(sc.CORPUS, 'r', encoding='utf-8') as f:
        data = json.load(f)
    rows = []
    for fx in data:
        spot = sc.classify_spot(fx)
        ts, kw = sc.build_state(fx, spot)
        adv = postflop_advisor.advise_postflop(ts, fx['hand'], fx['board'], **kw)
        rec = adv.get('recommended')
        gfam = sc.guia_family(fx['action'], spot['facing'])
        afam = sc.adv_family(rec) if (adv.get('status') == 'ADVICE' and rec) else 'ABSTAIN'
        rows.append(dict(fx=fx, spot=spot,
                         gbucket=sc.bucket(gfam), abucket=sc.bucket(afam),
                         gfam=gfam, afam=afam, rec=rec,
                         made=adv.get('made'), pot_odds=adv.get('pot_odds'),
                         to_call_bb=adv.get('to_call_bb'),
                         caveats=adv.get('caveats') or []))
    return rows


def tabulate(items, keyfn, title, total=None):
    agg = collections.Counter(keyfn(r) for r in items)
    print('-- %s --' % title)
    tot = total if total is not None else len(items)
    for k in sorted(agg, key=lambda x: -agg[x]):
        print('   %-42s %4d  (%.1f%%)' % (str(k)[:42], agg[k], 100.0 * agg[k] / tot if tot else 0))
    print()


def main():
    rows = run_full()
    overfold = [r for r in rows if r['gbucket'] == 'CALL' and r['abucket'] == 'FOLD']
    guia_call = [r for r in rows if r['gbucket'] == 'CALL']
    aggro_fold = [r for r in rows if r['gbucket'] == 'AGGRO' and r['abucket'] == 'FOLD']

    if '--json' in sys.argv:
        dump = [dict(section=r['fx']['section'], street=r['fx']['street'],
                     action=r['fx']['action'], board=r['fx']['board'], hand=r['fx']['hand'],
                     made=r['made'], pot_odds=r['pot_odds'], to_call_bb=r['to_call_bb'],
                     face_frac=round(r['spot']['face_frac'], 3) if r['spot']['facing'] else 0.0,
                     villains=r['spot']['villains'], hero_pos=r['spot']['hero_pos'],
                     villain_pos=r['spot']['villain_pos'], stack=r['spot']['stack'],
                     rec=r['rec'], fold_caveat=fold_caveat(r['caveats']))
                for r in overfold]
        dump.sort(key=lambda d: (d['section'], d['street'], ''.join(d['board'])))
        print(json.dumps(dump, ensure_ascii=False, indent=1))
        return

    print('=' * 72)
    print('F10 LOCALIZADOR do OVER-FOLD (guia=CALL & advisor=FOLD)')
    print('=' * 72)
    print('guia=CALL total: %d | OVER-FOLD: %d (%.1f%%)' %
          (len(guia_call), len(overfold), 100.0 * len(overfold) / len(guia_call)))
    print('AGGRO->FOLD (passividade dura): %d' % len(aggro_fold))
    print()
    print('### OVER-FOLD (%d casos) fatiado ###\n' % len(overfold))
    tabulate(overfold, lambda r: r['fx']['section'], 'por SECTION')
    tabulate(overfold, lambda r: r['fx']['street'], 'por STREET')
    tabulate(overfold, lambda r: r['made'], 'por MADE (classe da mao)')
    tabulate(overfold, lambda r: pot_odds_class(r['pot_odds']), 'por PRECO (pot_odds)')
    tabulate(overfold, lambda r: r['spot']['villains'], 'por N_VILOES')
    tabulate(overfold, lambda r: '%s->%s' % (r['spot']['hero_pos'], r['spot']['villain_pos']),
             'por POS (hero->vilao)')
    tabulate(overfold, lambda r: fold_caveat(r['caveats']), 'por CAVEAT que carimba o FOLD')
    # cruzamento section x street
    print('-- cruz SECTION x STREET (overfold) --')
    cx = collections.Counter((r['fx']['section'], r['fx']['street']) for r in overfold)
    for k in sorted(cx, key=lambda x: -cx[x]):
        print('   %-18s %-6s %3d' % (k[0], k[1], cx[k]))
    print()
    # guia=CALL base: quantos o advisor ACERTA (call) vs erra (fold/raise) por section
    print('-- guia=CALL: CALL(ok) vs FOLD(overfold) vs RAISE por SECTION --')
    bysec = collections.defaultdict(lambda: collections.Counter())
    for r in guia_call:
        bysec[r['fx']['section']][r['abucket']] += 1
    print('   %-16s %5s %5s %5s %5s' % ('section', 'CALL', 'FOLD', 'AGGR', 'tot'))
    for sec in sorted(bysec, key=lambda s: -sum(bysec[s].values())):
        c = bysec[sec]
        tot = sum(c.values())
        print('   %-16s %5d %5d %5d %5d' % (sec, c['CALL'], c['FOLD'], c['AGGRO'], tot))
    print()


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    main()
