# -*- coding: utf-8 -*-
"""Campo de LOG anti-colisão (F12) — instrumentação PURA, SEM mudança de comportamento.

Problema estrutural levantado pelo F7: o log de decisão (shadow_mode) não registra se
havia um 🔴 **amigo/time** (parceiro) na mesa / na mão quando o herói agiu, nem a ação do
herói contra ele. Sem esse campo a anti-colisão não é mensurável.

Este módulo é SÓ a MONTAGEM do campo. Ele:
  • NÃO decide nada, NÃO muta o advice, NÃO lê tela, NÃO clica, NÃO importa Frida/rede;
  • lê APENAS dados JÁ presentes no `advice` quando o shadow grava a decisão:
      - `advice['tag_plan_shadow']['seats']` — tags manuais por assento (fonte `tag_live`);
      - `advice['duo_avoid_shadow']['partners']` — a OUTRA conta do operador (fonte `duo_avoid`);
  • classifica como 🔴 amigo/time quem tiver tag canônica de TIME/PARCEIRO (via `tag_plan.canonical`)
    OU for parceiro-duo detectado.

Vocabulário (honesto quanto ao F9): NÃO dependemos do canônico do F9 (branch não mergeada).
Usamos `tag_plan.canonical` (pré-F9: `nvt`; e seus apelidos `time`/`time_nvt`/`parceiro`) e um
conjunto pequeno `FRIEND_TEAM_TAGS` que também inclui `amigo`/`time` — assim o detector continua
correto SE/QUANDO o F9 renomear o canônico para `amigo` (apelido nvt), sem acoplar a nenhum
módulo do F9. Ver relatório F12 para a nota de acoplamento.

"na mesa" × "na mão": o `seats` do estado (quando passado) diz quem está ATIVO na mão
disputada. Um parceiro presente em `seats` (occupied) conta como `in_hand=True`; ausente,
`in_hand=False`. Sem `seats` (None) o campo marca `in_hand=None` (desconhecido) — nunca chuta.
"""
from __future__ import annotations

from tag_plan import canonical

# Tags canônicas que significam "nosso time / parceiro" (🔴 amigo/time).
# Pré-F9 o canônico é 'nvt'; mantemos 'amigo'/'time' p/ sobreviver ao rename do F9 sem acoplar.
FRIEND_TEAM_TAGS = frozenset({'nvt', 'amigo', 'time'})


def _is_friend_team(tag):
    """O rótulo representa um 🔴 amigo/time? Normaliza por `tag_plan.canonical` e testa o set."""
    if tag is None:
        return False
    return canonical(tag) in FRIEND_TEAM_TAGS


def _seat_in_hand(seat_key, seats):
    """O assento está ATIVO na mão disputada? True/False se `seats` dado; None se desconhecido.
    `seats` = state['seats'] = {seat_key: {occupied: bool, ...}} (na Suprema só contém os ATIVOS)."""
    if not seats:
        return None
    entry = seats.get(seat_key)
    if entry is None:
        return False
    if isinstance(entry, dict) and 'occupied' in entry:
        return bool(entry.get('occupied'))
    return True


def partners_from_advice(advice, seats=None):
    """Lista (pura) dos 🔴 amigo/time detectados no `advice`, SEM duplicar assento.

    Devolve [{'seat', 'uid', 'source', 'tag', 'in_hand'}], 'source' em {'tag', 'duo'}.
    Fontes já penduradas em sombra no advice (nada novo é lido do mundo):
      • tag_plan_shadow.seats: assento com tag canônica de time/parceiro;
      • duo_avoid_shadow.partners: a outra conta do operador.
    `duo` tem precedência de rótulo sobre `tag` no mesmo assento (é a prova mais forte de parceiro).
    """
    if not isinstance(advice, dict):
        return []
    found = {}  # seat_key -> registro (dedup por assento)

    tp = advice.get('tag_plan_shadow')
    if isinstance(tp, dict):
        for seat_key, info in (tp.get('seats') or {}).items():
            if not isinstance(info, dict):
                continue
            if _is_friend_team(info.get('tag')):
                found[seat_key] = dict(seat=seat_key, uid=info.get('uid'), source='tag',
                                       tag=canonical(info.get('tag')),
                                       in_hand=_seat_in_hand(seat_key, seats))

    da = advice.get('duo_avoid_shadow')
    if isinstance(da, dict):
        for p in (da.get('partners') or []):
            if not isinstance(p, dict):
                continue
            seat_key = p.get('seat')
            if seat_key is None:
                continue
            found[seat_key] = dict(seat=seat_key, uid=p.get('uid'), source='duo',
                                   tag=None, in_hand=_seat_in_hand(seat_key, seats))

    return [found[k] for k in sorted(found, key=str)]


def anticollision_field(advice, *, hero_action, seats=None):
    """Monta o CAMPO de log anti-colisão a partir do `advice` (sombra já pendurada) e, se dado,
    do `seats` do estado. PURO; não muta nada. Devolve None quando NÃO há 🔴 amigo/time (mantém
    o log enxuto e byte-idêntico ao anterior fora dos spots de parceiro).

    Campo:
      {
        'red_at_table': bool,          # há 🔴 amigo/time sentado
        'red_in_hand':  bool|None,     # algum deles ATIVO na mão disputada (None = desconhecido)
        'hero_action':  <ação do herói contra ele> (= bot_action),
        'partners':     [{seat, uid, source, tag, in_hand}],
        'sources':      ['tag'|'duo', ...],  # de onde veio a detecção
      }
    """
    partners = partners_from_advice(advice, seats)
    if not partners:
        return None
    in_hand_flags = [p['in_hand'] for p in partners]
    if any(f is True for f in in_hand_flags):
        red_in_hand = True
    elif all(f is False for f in in_hand_flags):
        red_in_hand = False
    else:
        red_in_hand = None  # pelo menos um desconhecido e nenhum confirmado em mão
    return dict(
        red_at_table=True,
        red_in_hand=red_in_hand,
        hero_action=hero_action,
        partners=partners,
        sources=sorted({p['source'] for p in partners}),
    )
