"""Anotação EM SOMBRA da política de anti-conflito do DUO (duas contas do operador).

SOMBRA; NÃO arma; retirada passiva apenas; proibido best-hand/colusão.

Quando a OUTRA conta do operador (parceiro) está no mesmo pote, a ÚNICA ação
permitida é RETIRADA PASSIVA. Este módulo NÃO altera a decisão real
(`advice['recommended']`); apenas pendura em sombra o que a política FARIA, em
`advice['duo_avoid_shadow']`, para ser capturado ao vivo e homologado depois.
É o mesmo padrão dos `_shadow` existentes (ver `tag_live.attach_shadow`).

É PROIBIDO implementar qualquer "escolher a melhor mão entre as duas contas" ou
"a outra conta folda para esta seguir" — isso seria COLUSÃO. A política é
SOMENTE retirada passiva e REUSA `nvt_policy.apply`:

  • parceiro foi o AGRESSOR INICIAL e estamos reagindo -> FOLD (ou CHECK se de graça);
  • NÓS fomos o agressor e o parceiro continuou -> jogar HONESTO / base GTO, sem exploit.

Nunca cede pote ativamente, nunca dumpa fichas, nunca sinaliza carta. Puro: não
lê tela, não clica. SHADOW / validated=False.

Referências: [[nvt-exploit-anti-bot-pppoker]], [[nvt-regra-nunca-foldar-com-check]].
"""

import nvt_policy


def would_withdraw(advice, *, hero_was_first_aggressor, to_call=None):
    """Helper puro: devolve SÓ o dict do que a política de retirada faria, reusando
    `nvt_policy.apply`, SEM mutar o `advice` de entrada. No-op seguro (None) se
    `advice` não for dict ou `status` != 'ADVICE'."""
    if not isinstance(advice, dict) or advice.get('status') != 'ADVICE':
        return None
    # Trabalha sobre uma CÓPIA: a política nunca toca o advice real.
    adjusted = nvt_policy.apply(dict(advice),
                                hero_was_first_aggressor=hero_was_first_aggressor,
                                to_call=to_call)
    nvt = adjusted.get('nvt') or {}
    return dict(
        policy=nvt.get('policy'),
        would_recommend=adjusted.get('recommended'),
        free=bool(nvt.get('free', False)),
    )


def attach_avoid_shadow(advice, *, partners_in_hand, hero_was_first_aggressor,
                        to_call=None):
    """Pendura `advice['duo_avoid_shadow']` com o que a política de retirada passiva
    FARIA, SEM alterar `advice['recommended']`. No-op se não houver parceiro no pote,
    se `advice` não for dict, ou se `status` != 'ADVICE'. Acrescenta o caveat
    informativo 'DUO_AVOID_SHADOW' preservando os caveats existentes. Retorna o
    próprio advice (mutado)."""
    if not isinstance(advice, dict):
        return advice
    if not partners_in_hand:
        return advice
    if advice.get('status') != 'ADVICE':
        return advice
    would = would_withdraw(advice, hero_was_first_aggressor=hero_was_first_aggressor,
                           to_call=to_call)
    advice['duo_avoid_shadow'] = dict(
        policy=would['policy'],
        would_recommend=would['would_recommend'],
        free=would['free'],
        partners=partners_in_hand,
        validated=False,
    )
    advice['caveats'] = list(advice.get('caveats') or []) + ['DUO_AVOID_SHADOW']
    return advice
