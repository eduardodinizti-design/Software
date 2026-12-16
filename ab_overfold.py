# -*- coding: utf-8 -*-
"""Medicao A/B OFFLINE do pacote anti-over-fold (F10) — SOMBRA, zero vivo.

A = motor atual (advise_postflop as-is).
B = motor + pacote (postflop_overfold_shadow.would_defend aplicado como OVERLAY PURO
    sobre a saida de A: so faz FOLD->CALL no no OF-1; nao toca mais nada).

Reusa a reconstrucao de spot do scorecard_guia_posflop (mesmo corpus/suposicoes).
Reporta, sobre os 1826 fixtures do guia:
  (a) CONCORDANCIA de decisao (4 baldes) A x guia  e  B x guia  (+ delta);
  (b) movimento da TAXA DE OVER-FOLD (guia=CALL & advisor=FOLD);
  (c) ENUMERACAO de toda celula que mudou A->B (prova: so FOLD->CALL no no OF-1);
  (d) checagem de INVARIANCIA: nenhum caso fora do no OF-1 muda.

Uso:
    python ab_overfold.py                 # relatorio
    python ab_overfold.py --snapshot A    # imprime decisoes do motor A (p/ diff)
    python ab_overfold.py --snapshot B    # imprime decisoes do motor B (p/ diff)
"""
import sys, os, json, collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scorecard_guia_posflop as sc
import postflop_advisor
import postflop_overfold_shadow as pkg
from multiway_equity import count_opponents


def _eval_all(texture_gate=False):
    with open(sc.CORPUS, 'r', encoding='utf-8') as f:
        data = json.load(f)
    rows = []
    for fx in data:
        spot = sc.classify_spot(fx)
        ts, kw = sc.build_state(fx, spot)
        adv = postflop_advisor.advise_postflop(ts, fx['hand'], fx['board'], **kw)
        recA = adv.get('recommended') if adv.get('status') == 'ADVICE' else None
        n_opp = count_opponents(ts)
        # OVERLAY B: aplica o pacote so como decisao (FOLD->CALL no no OF-1)
        recB = recA
        fired = pkg.would_defend(
            recommended=recA, made=adv.get('made'), pot_odds=adv.get('pot_odds'),
            street=fx['street'], n_opp=n_opp, facing=spot['facing'],
            villain_line=spot.get('villain_line'), pot_type=spot['pot_type'],
            villain_passive=None, texture_gate=texture_gate, board=fx['board'])
        if fired:
            recB = 'call'
        gfam = sc.guia_family(fx['action'], spot['facing'])
        rows.append(dict(fx=fx, spot=spot, n_opp=n_opp,
                         gbucket=sc.bucket(gfam),
                         aA=sc.bucket(sc.adv_family(recA)) if recA else 'ABSTAIN',
                         aB=sc.bucket(sc.adv_family(recB)) if recB else 'ABSTAIN',
                         recA=recA, recB=recB, fired=fired,
                         made=adv.get('made'), pot_odds=adv.get('pot_odds')))
    return rows


def _snapshot(rows, which):
    key = 'recA' if which == 'A' else 'recB'
    out = []
    for r in rows:
        fx = r['fx']
        out.append('%s|%s|%s|%s|%s|%s' % (
            fx['section'], fx['street'], ''.join(fx['board']), ''.join(fx['hand']),
            fx['action'], r[key]))
    out.sort()
    return '\n'.join(out)


def main():
    texture_gate = '--p2' in sys.argv
    rows = _eval_all(texture_gate=texture_gate)
    if '--snapshot' in sys.argv:
        which = sys.argv[sys.argv.index('--snapshot') + 1]
        print(_snapshot(rows, which))
        return

    n = len(rows)
    agreeA = sum(1 for r in rows if r['gbucket'] == r['aA'])
    agreeB = sum(1 for r in rows if r['gbucket'] == r['aB'])
    ofA = [r for r in rows if r['gbucket'] == 'CALL' and r['aA'] == 'FOLD']
    ofB = [r for r in rows if r['gbucket'] == 'CALL' and r['aB'] == 'FOLD']
    gcall = sum(1 for r in rows if r['gbucket'] == 'CALL')
    changed = [r for r in rows if r['recA'] != r['recB']]

    p = print
    p('=' * 72)
    p('A/B OVER-FOLD — motor atual (A) x motor+pacote (B)   [OFFLINE/SOMBRA]')
    p('VARIANTE B: %s' % ('p2 (OF-1 + gate de textura)' if texture_gate else 'p1 (OF-1 puro)'))
    p('=' * 72)
    p('fixtures: %d' % n)
    p('')
    p('(a) CONCORDANCIA (4 baldes) com o guia:')
    p('    A: %d/%d = %.2f%%' % (agreeA, n, 100.0 * agreeA / n))
    p('    B: %d/%d = %.2f%%   (delta %+.2f pp)' % (agreeB, n, 100.0 * agreeB / n,
                                                    100.0 * (agreeB - agreeA) / n))
    p('')
    p('(b) TAXA DE OVER-FOLD (guia=CALL & advisor=FOLD), base guia=CALL=%d:' % gcall)
    p('    A: %d = %.1f%%' % (len(ofA), 100.0 * len(ofA) / gcall))
    p('    B: %d = %.1f%%   (reduz %d casos, %+.1f pp)' % (
        len(ofB), 100.0 * len(ofB) / gcall, len(ofA) - len(ofB),
        100.0 * (len(ofB) - len(ofA)) / gcall))
    p('')
    p('(c) CELULAS QUE MUDARAM A->B: %d (todas devem ser fold->call no no OF-1)' % len(changed))
    trans = collections.Counter((r['recA'], r['recB']) for r in changed)
    for (a, b), c in trans.items():
        p('    %s -> %s : %d' % (a, b, c))
    bad = [r for r in changed if not (r['recA'] == 'fold' and r['recB'] == 'call')]
    p('    transicoes NAO fold->call: %d  %s' % (len(bad), 'OK' if not bad else 'FALHA'))
    # efeito sobre a concordancia dos mudados
    chg_guia = collections.Counter(r['gbucket'] for r in changed)
    p('    guia dos mudados: %s' % dict(chg_guia))
    helped = sum(1 for r in changed if r['gbucket'] == 'CALL')   # fold->call e guia=CALL: acerta
    hurt = sum(1 for r in changed if r['gbucket'] == 'FOLD')     # fold->call e guia=FOLD: erra
    neutral = sum(1 for r in changed if r['gbucket'] not in ('CALL', 'FOLD'))
    p('    -> ajuda (guia=CALL): %d | prejudica (guia=FOLD): %d | neutro (guia=AGGRO/CHECK): %d'
      % (helped, hurt, neutral))
    p('')
    p('(d) INVARIANCIA: casos fora do no OF-1 inalterados: %s'
      % ('OK' if all(r['fired'] for r in changed) else 'FALHA'))
    p('    (todo caso mudado tem fired=True; nenhum outro balde se move)')
    p('')
    # detalhe dos mudados que PREJUDICAM (guia=FOLD) — transparencia
    hurts = [r for r in changed if r['gbucket'] == 'FOLD']
    if hurts:
        p('    DETALHE dos %d que viram desacordo novo (guia=FOLD, pacote=call):' % len(hurts))
        for r in hurts:
            fx = r['fx']
            p('      %-12s %-5s board=%-10s hero=%-5s made=%s po=%.3f'
              % (fx['section'], fx['street'], ''.join(fx['board']), ''.join(fx['hand']),
                 r['made'], r['pot_odds']))
    p('')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    main()
