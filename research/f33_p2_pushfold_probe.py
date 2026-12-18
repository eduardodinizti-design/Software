"""F33 PASSO 2 — PROVA A/B do push-fold premium 15-20bb (mix raise+shove), via git stash.

Doutrina (poker-preflop-mtt): 10bb = push/fold puro; 15bb = MISTA raise+shove, o PREMIUM
PREFERE RAISE. Hoje `advise_first_in` força shove-first p/ todo stack<20 -> premium shova.

Correção (SÓ no worktree _wt_f33): na faixa 15-20bb o premium (TT+/AK) abre (open_raise,
nó de 25bb emprestado, size ~2bb — são, não mini-raise); abaixo de 15bb segue shove puro;
marginal segue shove (Nash largo intacto).

A/B exato:
    python research/f33_p2_pushfold_probe.py DEPOIS
    git stash push -- preflop_advisor.py && python research/f33_p2_pushfold_probe.py ANTES && git stash pop

Medido 2026-12-17 (packs reais): ANTES premium 15-20bb = all_in 100%; DEPOIS = raise (2bb).
10-13bb premium = all_in nos dois (push/fold puro intacto). Marginal/trash inalterados.
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import auditar_cobertura_preflop as aud          # noqa: E402
from preflop_advisor import PreflopAdvisor        # noqa: E402

VAL = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
DEEP = r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json'
_C = {'AA': ['Ad', 'Ac'], 'KK': ['Kd', 'Kc'], 'JJ': ['Jc', 'Js'], 'AKs': ['As', 'Ks'],
      'AKo': ['Ad', 'Kc'], 'TT': ['Td', 'Tc'],                       # premium (TT+/AK)
      'AQo': ['Ad', 'Qc'], '99': ['9d', '9c'], 'KQs': ['Ks', 'Qs'],  # controle não-premium
      'A5s': ['As', '5s'], '72o': ['7d', '2c']}
PREMIUM = ['AA', 'KK', 'JJ', 'AKs', 'AKo', 'TT']
CONTROL = ['AQo', '99', 'KQs', 'A5s', '72o']
POS = ['BTN', 'CO', 'HJ', 'LJ', 'UTG']
STACKS = [10, 12, 13, 15, 16, 18, 20]
MODES = ['pko', 'chip_ev']


def main():
    label = sys.argv[1] if len(sys.argv) > 1 else '?'
    if not (os.path.exists(VAL) and os.path.exists(DEEP)):
        print('PACKS AUSENTES'); return 2
    adv = PreflopAdvisor.from_files(VAL, DEEP)

    def rec(pos, stk, h, mode):
        st = aud._table(pos, stk, 'iguais', [])
        r = adv.advise_from_reading(st, _C[h], mode=mode, stage='mid')
        return r.get('recommended') if isinstance(r, dict) else None

    print('LABEL=%s' % label)
    from collections import Counter
    prem = Counter()
    ctrl = Counter()
    for mode in MODES:
        for pos in POS:
            for stk in STACKS:
                for h in PREMIUM:
                    prem[(stk, rec(pos, stk, h, mode))] += 1
                for h in CONTROL:
                    ctrl[(stk, rec(pos, stk, h, mode))] += 1
    print('  PREMIUM (TT+/AK) por stack -> {rec: n}:')
    for stk in STACKS:
        row = {r: n for (s, r), n in sorted(prem.items()) if s == stk}
        print('    %2dbb: %s' % (stk, row))
    print('  CONTROLE (AQo/99/KQs/A5s/72o) por stack -> {rec: n} (deve ser INALTERADO):')
    for stk in STACKS:
        row = {r: n for (s, r), n in sorted(ctrl.items()) if s == stk}
        print('    %2dbb: %s' % (stk, row))
    return 0


if __name__ == '__main__':
    sys.exit(main())
