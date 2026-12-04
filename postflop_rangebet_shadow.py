"""Guard RANGE-BET pós-flop (SHADOW) — Eduardo 03/12, a partir da mão _101 (JTo em AQ7).

Problema (passividade): o Henrique abriu CO (PFR), HU vs BB, flop A-Q-7 (vantagem de range
ABSURDA do agressor) e CHECOU com JTo (broca) — depois foldou o turn. O módulo
`postflop_cbet_bb` JÁ sabe que AQ7 é board de range-bet (`cbet_check_category=None`,
`cbet_freq_vs_bb('CO')=0.8`), mas o advisor só anota isso como caveat; não vira AÇÃO. Mão de
'air' com backdoor/broca cai no balde "check".

Regra: PFR + PRIMEIRO A FALAR no FLOP (to_call=0) + board de VANTAGEM DE RANGE
(`is_cbet_range_board`) + plano passivo (check) -> RANGE-BET pequeno (~33%). HU; multiway
claro (n_active>2) fica de fora (a teoria é mais forte heads-up).

SHADOW: `rangebet_verdict` RESPONDE o que faria; `attach_shadow` grava em
`advice['rangebet_shadow']` sem tocar em recommended/plano. Homologar no dump ANTES de armar."""

from postflop_cbet_bb import is_cbet_range_board, cbet_freq_vs_bb
from postflop_eval import classify_board, _cards

_HIGH_TOP = 13   # carta mais alta do board >= K (13) ou Á (14): vantagem de range CLARA do PFR

_PASSIVE = ('check', 'fold')
_STREET = {3: 'FLOP', 4: 'TURN', 5: 'RIVER'}


def _norm(a):
    return (a or '').strip().lower().replace(' ', '_')


def rangebet_verdict(*, board, aggressor, to_call, street=None, hero_pos=None,
                     hero_stack=None, n_active=None, planned_action=None, size_pct=33):
    """Veredito da regra para UMA decisão de flop. Devolve dict (leak=True) quando era pra
    range-betar e o plano foi passivo; senão None. PURO, sem efeito colateral.

    would='cbet_small' -> era check; a regra apostaria pequeno (range bet) por vantagem de range.
    """
    if not board:
        return None
    st = street or _STREET.get(len(board))
    if st != 'FLOP':                                  # range-bet de abertura é conceito de FLOP
        return None
    if aggressor != 'hero':                            # precisa ter a INICIATIVA (PFR / c-bettor)
        return None
    if to_call not in (0, 0.0, None):                  # primeiro a falar (ninguém apostou)
        return None
    if planned_action is not None and _norm(planned_action) not in _PASSIVE:
        return None                                    # já ia apostar/raisar -> nada a corrigir
    if isinstance(n_active, int) and n_active > 2:     # teoria é HU; multiway claro sai
        return None
    try:
        bclass = classify_board(board)
    except Exception:
        return None
    if not is_cbet_range_board(bclass, stack_bb=hero_stack):
        return None                                    # board de PERIGO -> check é legítimo
    # VANTAGEM DE RANGE CLARA: board de carta ALTA (A/K no topo). Em board médio/baixo o PFR não
    # domina (o BB defende bem) -> fora, p/ não virar "c-beta tudo" (seria outro leak).
    try:
        if max(r for r, _ in _cards(board)) < _HIGH_TOP:
            return None
    except Exception:
        return None
    # PFR EM POSIÇÃO: só quando a teoria c-bet vs BB define uma freq p/ a posição (early/mid/late).
    # Blinds/3bet OOP não têm freq definida -> dinâmica diferente, fica de fora deste guard.
    freq = None
    try:
        freq = (cbet_freq_vs_bb(hero_pos, hero_stack) or {}).get('freq') if hero_pos else None
    except Exception:
        freq = None
    if not freq:
        return None
    return {
        'leak': True,
        'rule': 'rangebet_missed_cbet',
        'street': 'FLOP',
        'would': 'cbet_small',
        'size_pct': size_pct,
        'freq_vs_bb': freq,
        'reason': ('PFR primeiro a falar em board de VANTAGEM DE RANGE (A/broadway-alto, '
                   'não-perigoso) -> c-bet range pequeno (~%d%%) em vez de check' % size_pct),
    }


def attach_shadow(advice, *, board, aggressor, to_call, street=None, hero_pos=None,
                  hero_stack=None, n_active=None, planned_action=None):
    """Grava o veredito em advice['rangebet_shadow'] SEM alterar a decisão. Best-effort."""
    try:
        if not isinstance(advice, dict):
            return advice
        act = planned_action or advice.get('recommended') or advice.get('action') or advice.get('plano')
        v = rangebet_verdict(board=board, aggressor=aggressor, to_call=to_call, street=street,
                             hero_pos=hero_pos, hero_stack=hero_stack, n_active=n_active,
                             planned_action=act)
        if v:
            advice['rangebet_shadow'] = v
    except Exception:
        pass
    return advice
