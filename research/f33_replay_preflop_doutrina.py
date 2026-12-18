"""F33 — REPLAY OFFLINE antes×depois da correção iso-vs-limp (DOUTRINA do Eduardo).

NÃO arma nada; é prova offline. A correção JÁ ESTÁ no advisor vivo do worktree
(`preflop_advisor.py`, regra de 3 ramos: iso-worthy -> iso-raise/shove; especulativa
jogável -> complete/limp-behind; lixo puro -> FOLD). Este replay compara:

  ANTES  = a decisão CRUA da tabela de push/fold (open-shove) aplicada sobre os limpers
           — o que o bot shovava antes do cap (a assinatura do leak: 96o SB 15.8bb all_in).
  DEPOIS = a recomendação do advisor VIVO já corrigido (advise_from_reading).

Mostra os spots-âncora de hoje + uma bateria de limp (first_in COM limper) e a
DISTRIBUIÇÃO de recomendações antes × depois.

Uso:  python research/f33_replay_preflop_doutrina.py
"""
from __future__ import annotations

import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import auditar_cobertura_preflop as aud          # noqa: E402
from preflop_advisor import (                     # noqa: E402
    PreflopAdvisor, _is_iso_hand, _is_playable_speculative,
)

VAL = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
DEEP = r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json'

_OFF = {r: r + 'd' for r in 'AKQJT98765432'}
_OFF2 = {r: r + 'c' for r in 'AKQJT98765432'}


def cards_of(label):
    a, b = label[0], label[1]
    if len(label) == 2:                      # par
        return [_OFF[a], _OFF2[b]]
    if label[2] == 's':
        return [a + 'd', b + 'd']
    return [_OFF[a], _OFF2[b]]


def st_of(pos, stk, limps):
    return aud._table_vs_limpers(pos, stk, limps) if limps else aud._table(pos, stk, 'iguais', [])


def rec_antes(adv, pos, stk, limps, cards, *, mode, stage):
    """ANTES: a decisão CRUA de push/fold (nó open-shove) — o que advise_first_in no curto
    pegava PRIMEIRO e o cap antigo (só 'raise') deixava passar quando vinha 'all_in'. É a
    recomendação que o bot efetivamente shovava sobre os limpers antes da correção."""
    st = st_of(pos, stk, limps)
    r = adv.advise(spot='open_shove', vs=(), hero_cards=cards, hero_position=pos,
                   stack_bb=stk, mode=mode, stage=stage, _nash_shadow_ok=True)
    return (r.get('recommended') if isinstance(r, dict) else None)


def rec_depois(adv, pos, stk, limps, cards, *, mode, stage):
    """DEPOIS: advisor VIVO já corrigido (regra de 3 ramos no caminho first_in+limper)."""
    st = st_of(pos, stk, limps)
    r = adv.advise_from_reading(st, cards, mode=mode, stage=stage)
    return (r.get('recommended') if isinstance(r, dict) else None)


def run():
    if not (os.path.exists(VAL) and os.path.exists(DEEP)):
        print('PACKS REAIS AUSENTES — replay exige os ranges vivos.'); return 2
    adv = PreflopAdvisor.from_files(VAL, DEEP)
    print('=' * 92)
    print('F33 — REPLAY OFFLINE antes×depois  (advisor VIVO do worktree, correção iso-vs-limp POUSADA)')
    print('  ANTES = push/fold cru (open-shove sobre limpers) · DEPOIS = advisor corrigido (3 ramos)')
    print('=' * 92)

    # ----- (1) ÂNCORAS de hoje (mesa 14625_51804752_15) -----
    print('\n[1] SPOTS-ÂNCORA DE HOJE')
    anchors = [
        ('96o', 'SB', 15.8, ['HJ', 'CO'], 'pko', 'mid',
         'f110 21:05: SB 15.8bb vs ~2 limps; log rec=all_in (iso/shove de trash). Doutrina: lixo puro -> FOLD.'),
        ('JJ', 'SB', 6.625, [], 'pko', 'mid',
         'f102 20:50: SB 6.6bb push curto; premium shova — CORRETO (inalterado).'),
        ('JJ', 'BTN', 15.7, [], 'pko', 'mid',
         'f111 21:06: BTN 15.7bb; "premium=raise" do Eduardo = fix SEPARADO (push-fold 15-20bb), não este.'),
    ]
    for label, pos, stk, limps, mode, stage, nota in anchors:
        b = rec_antes(adv, pos, stk, limps, cards_of(label), mode=mode, stage=stage)
        a = rec_depois(adv, pos, stk, limps, cards_of(label), mode=mode, stage=stage)
        flag = '   <-- MUDA' if a != b else ''
        lp = '+'.join(limps) if limps else '-'
        print('  %-4s %-3s %5.1fbb vs[%-7s]  antes=%-7s  depois=%-7s%s'
              % (label, pos, stk, lp, b, a, flag))
        print('       %s' % nota)

    # ----- (2) BATERIA iso-vs-limp -----
    print('\n[2] BATERIA iso-vs-limp (first_in COM limper) — corpus de hoje + grade sintética')
    corpus = ['96o', '86s', 'KJo', '33', '85s', '52o', 'J5o', 'T4o', 'K4o', 'Q5o',
              'A7o', 'KTo', '74o', '96s', 'T6o', '93o',
              'JJ', 'AQo', 'A5s', 'KQs', '99', 'AJo', 'KQo']
    scenarios = [('SB', ['HJ', 'CO'], 'pko'), ('SB', ['CO'], 'chip_ev'),
                 ('BTN', ['CO'], 'pko'), ('CO', ['LJ'], 'chip_ev')]
    stacks = [6, 8, 12, 15]
    dist_before, dist_after = Counter(), Counter()
    changed = []
    for hero_pos, limpers, mode in scenarios:
        for stk in stacks:
            for label in corpus:
                cards = cards_of(label)
                b = rec_antes(adv, hero_pos, stk, limpers, cards, mode=mode, stage='mid')
                a = rec_depois(adv, hero_pos, stk, limpers, cards, mode=mode, stage='mid')
                dist_before[b] += 1
                dist_after[a] += 1
                if a != b:
                    changed.append((label, hero_pos, stk, mode, b, a,
                                    _is_iso_hand(cards), _is_playable_speculative(cards)))
    n = sum(dist_before.values())
    print('  situações: %d (%d mãos × %d cenários × %d stacks)'
          % (n, len(corpus), len(scenarios), len(stacks)))
    print('\n  DISTRIBUIÇÃO (antes -> depois):')
    keys = sorted(set(dist_before) | set(dist_after), key=lambda k: (k is None, str(k)))
    print('    %-10s %8s %8s %8s' % ('rec', 'ANTES', 'DEPOIS', 'delta'))
    for k in keys:
        b, a = dist_before.get(k, 0), dist_after.get(k, 0)
        print('    %-10s %8d %8d %+8d' % (str(k), b, a, a - b))

    print('\n  MUDANÇAS por mão (destino depois):')
    PASSIVO_FOLD = ('fold', 'call', 'check', 'limp')
    per_hand = Counter()
    dest = {}
    for label, pos, stk, mode, rb, ra, isw, pl in changed:
        per_hand[label] += 1
        dest.setdefault(label, (rb, ra, isw, pl))
    for label in sorted(per_hand, key=lambda x: -per_hand[x]):
        rb, ra, isw, pl = dest[label]
        klass = 'ISO-WORTHY' if isw else ('jogável' if pl else 'LIXO PURO')
        # regressão REAL = iso-worthy PERDENDO a agressão (depois vira passivo/fold).
        warn = '  !!! REGRESSÃO' if (isw and ra in PASSIVO_FOLD) else ''
        print('    %-4s  %2d cenários  %-7s -> %-7s  [%s]%s'
              % (label, per_hand[label], rb, ra, klass, warn))
    regress = [c for c in changed if c[6] and c[5] in PASSIVO_FOLD]
    print('\n  total alteradas: %d / %d  |  destino: FOLD=%d (lixo puro), CALL=%d (jogável)'
          % (len(changed), n,
             sum(1 for c in changed if c[5] == 'fold'),
             sum(1 for c in changed if c[5] == 'call')))
    print('  iso-worthy: raise/limp -> all_in = agressão MANTIDA (iso-shove), não é regressão.')
    print('  regressões REAIS (iso-worthy -> passivo/fold): %d  %s'
          % (len(regress), 'OK (nenhuma)' if not regress else 'FALHA'))

    # ----- (3) VARREDURA push/fold premium (fix SEPARADO, não aplicado aqui) -----
    print('\n[3] VARREDURA push/fold — premium first-in SEM limper (divergência (c), fix SEPARADO)')
    print('    doutrina 15-20bb = MISTA raise+shove (premium prefere RAISE); hoje shova 100%.')
    for label in ('AA', 'KK', 'JJ', 'AKs', 'AKo', 'TT'):
        row = []
        for stk in (10, 15, 18):
            st = aud._table('BTN', stk, 'iguais', [])
            r = adv.advise_from_reading(st, cards_of(label), mode='pko', stage='mid')
            row.append('%dbb=%s' % (stk, r.get('recommended')))
        print('    %-4s BTN  %s' % (label, '  '.join(row)))
    return 0


if __name__ == '__main__':
    sys.exit(run())
