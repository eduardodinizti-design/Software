"""Guard ANTI-SPEW pós-flop (SHADOW) — Eduardo 03/12, a partir da mão 3933 (87o blind war).

Problema: o cérebro RAISOU o turn e quis ALL-IN com "dois pares" JJ88 num board 8-J-T-J,
onde o par de valetes é do BOARD e o par próprio (88) é de fundo — contrafeito, batido por
overpair e por qualquer carta mais alta pareada. É spew: stack-off com mão capada em board
perigoso (lei [[nvt-cash-shove-board-perigoso]] / [[nvt-cash-valor-absoluto-antispew]]).

Este módulo NÃO decide nada ao vivo: dado (hero, board, ação), devolve o VEREDITO do que a
regra FARIA (cap -> só call; fold -> largar o stack-off). `attach_shadow` grava em
`advice['antispew_shadow']` sem tocar em `recommended`/plano — igual ao padrão duo_avoid.
Homologar no dump ANTES de qualquer armação (metodologia preventiva: não armar até green)."""

from postflop_eval import counterfeit_two_pair, hand_strength

# Ações agressivas que, com dois pares contrafeitos em board pareado, são spew.
_AGGRO = ('raise', 'bet', '3bet', 'shove', 'all_in', 'allin', 'all-in')
_STACKOFF = ('shove', 'all_in', 'allin', 'all-in')


def _norm(a):
    return (a or '').strip().lower().replace(' ', '_')


def antispew_verdict(hero, board, *, action, facing=None, street=None):
    """Veredito da regra para UMA decisão pós-flop. Devolve dict (leak=True) quando a
    ação agressiva recai sobre dois pares contrafeitos; senão None. PURO.

    would: 'fold'  -> era stack-off/all-in; a regra largaria.
           'cap'   -> era raise/aposta por valor; a regra só pagaria/avaliaria (sem raisar).
    """
    act = _norm(action)
    if not any(act == a or act.startswith(a) for a in _AGGRO):
        return None                                  # passivo (check/call/fold) nunca é spew
    try:
        if not counterfeit_two_pair(hero, board):
            return None
    except Exception:
        return None
    stackoff = any(act == a or act.startswith(a) for a in _STACKOFF)
    would = 'fold' if stackoff else 'cap'
    try:
        s = hand_strength(hero, board)
        made = s['made'] if s else 'two_pair'
    except Exception:
        made = 'two_pair'
    return {
        'leak': True,
        'rule': 'antispew_counterfeit_two_pair',
        'street': street,
        'made': made,
        'counterfeit_two_pair': True,
        'action': act,
        'would': would,
        'severity': 'high' if stackoff else 'medium',
        'reason': ('dois pares CONTRAFEITOS (par do board + par de fundo) em board '
                   'perigoso -> %s (não é valor absoluto)'
                   % ('largar o stack-off' if stackoff else 'no máximo pagar, nunca raisar')),
    }


def attach_shadow(advice, hero, board, *, action=None, facing=None, street=None):
    """Grava o veredito em advice['antispew_shadow'] SEM alterar a decisão. Best-effort:
    nunca levanta. `action` ausente -> usa advice['recommended']/advice['action']/plano."""
    try:
        if not isinstance(advice, dict):
            return advice
        act = action or advice.get('recommended') or advice.get('action') or advice.get('plano')
        v = antispew_verdict(hero, board, action=act, facing=facing, street=street)
        if v:
            advice['antispew_shadow'] = v
    except Exception:
        pass
    return advice
