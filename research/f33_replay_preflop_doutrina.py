"""F33 — REPLAY OFFLINE antes×depois da auditoria pré-flop vs DOUTRINA do Eduardo.

NÃO arma nada, NÃO toca o caminho vivo. Importa o advisor VIVO (packs reais) e:
  (1) reproduz as recomendações dos spots-âncora de HOJE (96o SB vs 2 limps; JJ);
  (2) replaya uma BATERIA de spots de limp (first_in / abertura_ou_iso) do corpus
      de hoje + grade sintética;
  (3) aplica a CORREÇÃO PROPOSTA como pós-processador PURO (variante-sombra) e mostra
      a DISTRIBUIÇÃO de recomendações ANTES × DEPOIS.

A correção proposta (iso-vs-limp = valor; especulativa/lixo completa/limpa-behind, nunca
shova para "punir") é implementada aqui FORA do advisor — é prova offline, não patch vivo.

Régua: doutrina (poker-preflop-mtt). Alvo: a rotina que PRODUZ a recomendação errada
(advise_first_in curto + cap de iso só no 'raise', nunca no 'all_in').

Uso:  python research/f33_replay_preflop_doutrina.py
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import auditar_cobertura_preflop as aud          # noqa: E402  _table / _table_vs_limpers
from preflop_advisor import (                     # noqa: E402
    PreflopAdvisor, _is_iso_hand, SHOVE_ZONE_MAX_BB, _LIMP_BEHIND_POS,
)
import sizing                                      # noqa: E402

VAL = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
DEEP = r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json'

_OFF = {r: r + 'd' for r in 'AKQJT98765432'}
_OFF2 = {r: r + 'c' for r in 'AKQJT98765432'}


def cards_of(label):
    """'96o'/'A5s'/'JJ' -> par de cartas (offsuit/par=cores distintas; suited=mesma)."""
    a, b = label[0], label[1]
    if len(label) == 2:                      # par
        return [_OFF[a], _OFF2[b]]
    if label[2] == 's':
        return [a + 'd', b + 'd']
    return [_OFF[a], _OFF2[b]]


# ---------------------------------------------------------------- CORREÇÃO PROPOSTA
def propose_fix(adv, table_state, cards, before, *, mode, stage):
    """Pós-processador PURO (variante-sombra). Estende o CAP de iso-vs-limp ao regime
    CURTO/shove: hoje o cap só demota quando recommended=='raise' (deep); o shove curto
    de lixo sobre limpers ESCAPA (96o SB all_in). Doutrina: iso = VALOR; o resto
    completa/limpa-behind ou folda — NUNCA shova p/ punir limp.

    - mão iso-worthy (_is_iso_hand: valor/blocker+jogabilidade) -> MANTÉM a agressão
      (iso-raise deep / iso-shove curto). Preserva JJ/99/AQo/A5s/KQs.
    - lixo/especulativa que o advisor ia shovar sobre limpers -> DEMOTE:
        posição tardia barata (SB/BTN/CO, to_call<=1.5bb) -> 'call' (completa/limpa-behind)
        senão -> 'fold'.
    Só toca first_in COM limper, no regime curto, quando a recomendação é 'all_in'/'raise'
    e a mão NÃO é iso-worthy. Fora disso devolve o 'before' intacto."""
    rec = (before or {}).get('recommended')
    if rec not in ('all_in', 'raise'):
        return before
    # Contexto ISO-VS-LIMP = first_in COM limper. O advisor REESCREVE result['spot'] p/
    # 'open_shove' no curto, mas MARCA o contexto com a caveat 'LIMPERS_PRESENT_OPEN_AS_ISO_APPROX'
    # (e count_limpers>0). Detecta pelo contexto, não pelo spot reescrito.
    caveats = (before or {}).get('caveats') or []
    try:
        n_limpers = sizing.count_limpers(table_state)
    except Exception:
        n_limpers = 0
    is_iso_context = ('LIMPERS_PRESENT_OPEN_AS_ISO_APPROX' in caveats) or (n_limpers > 0)
    if not is_iso_context:
        return before
    if _is_iso_hand(cards):
        return before                        # valor isola/shova — doutrina permite
    # lixo/especulativa agredindo sobre limper -> demote (limp_behind_or_fold):
    # posição tardia (SB/BTN/CO) completa/limpa-behind barato; early/middle folda.
    after = dict(before)
    hero_pos = (table_state.get('positions') or {}).get('hero')
    cheap_late = hero_pos in _LIMP_BEHIND_POS
    after['recommended'] = 'call' if cheap_late else 'fold'
    after.pop('sizing', None)
    after.setdefault('caveats', []).append(
        'F33_ISO_VS_LIMP_DEMOTE_%s' % ('COMPLETE' if cheap_late else 'FOLD'))
    return after


# --------------------------------------------------------------------- replay util
def rec_before(adv, st, cards, *, mode, stage):
    r = adv.advise_from_reading(st, cards, mode=mode, stage=stage)
    return (r if isinstance(r, dict) else {'recommended': None, 'status': 'NO_RESULT'})


def fmt(label, pos, stk, limps, before, after):
    b = before.get('recommended')
    a = after.get('recommended')
    flag = '   <-- MUDA' if a != b else ''
    lp = '+'.join(limps) if limps else '-'
    return ('  %-4s %-3s %5.1fbb vs[%-7s]  antes=%-7s  depois=%-7s%s'
            % (label, pos, stk, lp, b, a, flag))


def run():
    if not (os.path.exists(VAL) and os.path.exists(DEEP)):
        print('PACKS REAIS AUSENTES — replay exige os ranges vivos.'); return 2
    adv = PreflopAdvisor.from_files(VAL, DEEP)
    print('=' * 92)
    print('F33 — REPLAY OFFLINE antes×depois  (advisor VIVO, packs reais; correção = variante-sombra)')
    print('=' * 92)

    # ----- (1) ÂNCORAS de hoje (reconstruídas do log suprema_c0 2026-12-17) -----
    print('\n[1] SPOTS-ÂNCORA DE HOJE (mesa 14625_51804752_15)')
    anchors = [
        # label, hero_pos, stack_bb, limpers, mode, stage, nota
        ('96o', 'SB', 15.8, ['HJ', 'CO'], 'pko', 'mid',
         'f110 21:05 decisoes: SB 15.8bb open_shove rec=all_in auth=REFERENCE; coverage=first_in/iso, '
         'pot=4.3bb (2 limps). ERRO: shove/iso de trash vs limps a 15.8bb (fold final = intervenção Eduardo).'),
        ('JJ', 'SB', 6.625, [], 'pko', 'mid',
         'f102 20:50 decisoes: SB 6.6bb open_shove all_in auth=SAFETY_PREMIUM — push curto CORRETO.'),
        ('JJ', 'BTN', 15.7, [], 'pko', 'mid',
         'f111 21:06 decisoes: BTN 15.7bb open_shove all_in — "JJ BTN 15.7bb premium=raise" do Eduardo: '
         'doutrina 15bb = MISTA (premium prefere RAISE), bot shovou.'),
    ]
    for label, pos, stk, limps, mode, stage, nota in anchors:
        st = aud._table_vs_limpers(pos, stk, limps) if limps else aud._table(pos, stk, 'iguais', [])
        b = rec_before(adv, st, cards_of(label), mode=mode, stage=stage)
        a = propose_fix(adv, st, cards_of(label), b, mode=mode, stage=stage)
        print(fmt(label, pos, stk, limps, b, a))
        print('       nota: %s' % nota)

    # ----- (2) BATERIA iso-vs-limp: corpus de HOJE + grade -----
    print('\n[2] BATERIA iso-vs-limp (first_in COM limper) — corpus de hoje + grade sintética')
    # hands vistas hoje no log (abertura_ou_iso) + representativas
    corpus = ['96o', '86s', 'KJo', '33', '85s', '52o', 'J5o', 'T4o', 'K4o', 'Q5o',
              'A7o', 'KTo', '74o', '96s', 'T6o', '93o',
              'JJ', 'AQo', 'A5s', 'KQs', '99', 'AJo', 'KQo']   # iso-worthy p/ controle
    scenarios = [
        ('SB', [('HJ', 'CO'), 'pko']),
        ('SB', [('CO',), 'chip_ev']),
        ('BTN', [('CO',), 'pko']),
        ('CO', [('LJ',), 'chip_ev']),
    ]
    stacks = [6, 8, 12, 15]
    from collections import Counter
    dist_before, dist_after = Counter(), Counter()
    changed = []
    for hero_pos, (limpers, mode) in scenarios:
        for stk in stacks:
            st = aud._table_vs_limpers(hero_pos, stk, list(limpers))
            for label in corpus:
                cards = cards_of(label)
                b = rec_before(adv, st, cards, mode=mode, stage='mid')
                a = propose_fix(adv, st, cards, b, mode=mode, stage='mid')
                rb, ra = b.get('recommended'), a.get('recommended')
                dist_before[rb] += 1
                dist_after[ra] += 1
                if ra != rb:
                    changed.append((label, hero_pos, stk, limpers, mode, rb, ra, _is_iso_hand(cards)))
    n = sum(dist_before.values())
    print('  situações replayadas: %d (%d mãos × %d cenários × %d stacks)'
          % (n, len(corpus), len(scenarios), len(stacks)))
    print('\n  DISTRIBUIÇÃO DE RECOMENDAÇÕES  (antes -> depois):')
    keys = sorted(set(dist_before) | set(dist_after), key=lambda k: (k is None, str(k)))
    print('    %-10s %8s %8s %8s' % ('rec', 'ANTES', 'DEPOIS', 'delta'))
    for k in keys:
        b, a = dist_before.get(k, 0), dist_after.get(k, 0)
        print('    %-10s %8d %8d %+8d' % (str(k), b, a, a - b))

    print('\n  MUDANÇAS resumidas por mão (nº de cenários em que saiu de all_in/raise):')
    print('    (iso_worthy=True NÃO deveria aparecer aqui — seria regressão)')
    per_hand = Counter()
    transitions = {}
    for label, pos, stk, limps, mode, rb, ra, isw in changed:
        per_hand[label] += 1
        transitions.setdefault(label, (rb, ra, isw))
    for label in sorted(per_hand, key=lambda x: -per_hand[x]):
        rb, ra, isw = transitions[label]
        warn = '  !!! REGRESSÃO (iso-worthy demovido)' if isw else ''
        print('    %-4s  %2d cenários  %-7s -> %-7s  iso_worthy=%-5s%s'
              % (label, per_hand[label], rb, ra, isw, warn))
    print('\n  total de decisões alteradas: %d / %d' % (len(changed), n))
    regress = [c for c in changed if c[7]]
    print('  regressões (iso-worthy perdendo agressão): %d  %s'
          % (len(regress), 'OK (nenhuma)' if not regress else 'FALHA'))

    # ----- (3) VARREDURA push/fold: premium first-in 15-20bb (spot (b)/(c)) -----
    print('\n[3] VARREDURA push/fold — premium first-in SEM limper por profundidade')
    print('    doutrina: 10bb puro = shove; 15bb = MISTA raise+shove (premium prefere RAISE).')
    print('    %-4s %-3s %6s   %-8s' % ('mão', 'pos', 'stack', 'advisor'))
    for label in ('AA', 'KK', 'JJ', 'AKs', 'AKo', 'TT'):
        for pos in ('BTN', 'CO'):
            for stk in (10, 15, 18):
                st = aud._table(pos, stk, 'iguais', [])
                r = rec_before(adv, st, cards_of(label), mode='pko', stage='mid')
                print('    %-4s %-3s %5.1fbb   %-8s' % (label, pos, stk, r.get('recommended')))
    return 0


if __name__ == '__main__':
    sys.exit(run())
