"""F33 — PROVA A/B autoritativa (antes×depois) da correção iso-vs-limp, via git stash.

Diferente de `f33_replay_preflop_doutrina.py` (que usa o nó cru de open-shove como
"antes" aproximado, self-contained), ESTE mede o ANTES EXATO: a saída de
`advise_from_reading` rodando sobre o `preflop_advisor.py` SEM a correção.

Como reproduzir o A/B exato (no worktree _wt_f33, com a correção ainda NÃO commitada
ou isolável por stash):

    python research/f33_ab_probe.py DEPOIS      # com a correção aplicada (working tree)
    git stash push -- preflop_advisor.py
    python research/f33_ab_probe.py ANTES        # sem a correção
    git stash pop

Resultado medido em 2026-12-17 (packs reais, PKO/chip_ev, mid):
    ANTES : 96o SB 15.8bb vs HJ+CO = all_in   | dist all_in=266 fold=88 limp=14
    DEPOIS: 96o SB 15.8bb vs HJ+CO = FOLD     | dist all_in=112 fold=192 call=50 limp=14
    delta : all_in -154  ->  +104 fold (lixo puro) + 50 call (especulativa jogável)
            0 regressões (nenhuma iso-worthy perdeu agressão).
"""
from __future__ import annotations

import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import auditar_cobertura_preflop as aud          # noqa: E402
from preflop_advisor import PreflopAdvisor        # noqa: E402

VAL = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
DEEP = r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json'
_OFF = {r: r + 'd' for r in 'AKQJT98765432'}
_OFF2 = {r: r + 'c' for r in 'AKQJT98765432'}

CORPUS = ['96o', '86s', 'KJo', '33', '85s', '52o', 'J5o', 'T4o', 'K4o', 'Q5o',
          'A7o', 'KTo', '74o', '96s', 'T6o', '93o',
          'JJ', 'AQo', 'A5s', 'KQs', '99', 'AJo', 'KQo']
SCEN = [('SB', ['HJ', 'CO'], 'pko'), ('SB', ['CO'], 'chip_ev'),
        ('BTN', ['CO'], 'pko'), ('CO', ['LJ'], 'chip_ev')]
STACKS = [6, 8, 12, 15]


def cards(h):
    a, b = h[0], h[1]
    if len(h) == 2:
        return [_OFF[a], _OFF2[b]]
    return [a + 'd', b + 'd'] if h[2] == 's' else [_OFF[a], _OFF2[b]]


def main():
    label = sys.argv[1] if len(sys.argv) > 1 else '?'
    if not (os.path.exists(VAL) and os.path.exists(DEEP)):
        print('PACKS AUSENTES'); return 2
    adv = PreflopAdvisor.from_files(VAL, DEEP)

    def rec(pos, stk, limps, h, mode):
        st = aud._table_vs_limpers(pos, stk, limps) if limps else aud._table(pos, stk, 'iguais', [])
        r = adv.advise_from_reading(st, cards(h), mode=mode, stage='mid')
        return r.get('recommended') if isinstance(r, dict) else None

    d = Counter()
    for pos, lp, mode in SCEN:
        for stk in STACKS:
            for h in CORPUS:
                d[rec(pos, stk, lp, h, mode)] += 1
    print('LABEL=%s' % label)
    print('  96o SB15.8 vsHJ+CO:', rec('SB', 15.8, ['HJ', 'CO'], '96o', 'pko'))
    print('  JJ  SB6.6          :', rec('SB', 6.6, [], 'JJ', 'pko'))
    print('  JJ  BTN15.7         :', rec('BTN', 15.7, [], 'JJ', 'pko'))
    print('  dist (%d spots):' % sum(d.values()), dict(d))
    return 0


if __name__ == '__main__':
    sys.exit(main())
