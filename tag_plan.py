"""TAG -> PLANO: o que fazer contra cada etiqueta — [[nvt-exploit-anti-bot-pppoker]].

"Mediante as tags que o Henrique criar, a gente traça um plano para cada um" (Eduardo, 23/11).
A tag MANUAL (`player_tags`) manda; a sugestão automática (`bot_exploit.detect_bot`) só
acompanha. SHADOW / validated=False — descreve a intenção; o enforce no fluxo de decisão
pluga depois de homologar.

FONTE CANÔNICA ÚNICA (F9, aprovado pelo Eduardo): o vocabulário de tags está alinhado à LEI
DAS CORES. As chaves canônicas são as 6 da LEI — `bote, bom, amigo, fish, maníaco, nit` — e
`tag_colors` (camada de DISPLAY) CONSOME a canonicalização daqui (não tem mais vocabulário
próprio). Disciplina de APELIDOS: `station`/`calling_station`/`paga_tudo` resolvem para `fish`;
`nvt`/`time`/`time_nvt`/`parceiro` resolvem para `amigo`; `reg`/`forte`/`bom_jogador` -> `bom`;
`bot`/`robo`/`robô` -> `bote`; `durinho` -> `nit`. ADITIVO: nenhuma chave gravada é reescrita —
dado antigo com `station`/`nvt` RESOLVE pelo apelido na leitura, sem tocar a base. Normalização
tolerante a acento/caixa (ex.: "MANIACO" -> "maníaco").

Planos (ajustáveis — o Eduardo pode criar tags novas; tag sem plano = NEUTRO + needs_definition):
  • bote    -> EXPLORAÇÃO MÁXIMA (range face-up/capado): overfold à linha, JAM valor. (bot_exploit)
  • fish    -> só VALOR (grande), ZERO blefe (não dobra no river). (postflop_exploit; station=apelido)
  • bom     -> SÓLIDO perto do GTO: respeitar a agressão, não doar, evitar guerra marginal OOP.
  • amigo   -> TIME NOSSO: não explorar hostil; evitar confronto grande marginal (nvt=apelido).
  • maníaco -> hiperagressivo: deixar ele blefar, extrair VALOR, não blefar de volta, call-down
               (SEM hook de exploit homologado — apply=None; decisão segue base até o Eduardo definir).
  • nit     -> durão/passivo: overfold à agressão rara dele, roubar sem dó, não pagar valor fino
               (SEM hook de exploit homologado — apply=None; decisão segue base até o Eduardo definir).
"""
from __future__ import annotations

import unicodedata

# Chaves canônicas da LEI, em ordem (usada p/ o CICLO de marcação em tag_live).
CANONICAL_TAGS = ('bote', 'bom', 'amigo', 'fish', 'maníaco', 'nit')

# apelido (como o Eduardo pode escrever / como o dado pode estar gravado) -> tag CANÔNICA.
# Aditivo: 'station'/'nvt' e grupos continuam aqui, agora resolvendo para fish/amigo.
_ALIASES = {
    # 🟡 bote
    'bote': 'bote', 'bot': 'bote', 'robo': 'bote', 'robô': 'bote',
    # 🔵 bom (= reg)
    'bom': 'bom', 'reg': 'bom', 'bom_jogador': 'bom', 'forte': 'bom',
    # 🔴 amigo (nvt e grupo viram apelido de amigo)
    'amigo': 'amigo', 'nvt': 'amigo', 'time': 'amigo', 'time_nvt': 'amigo', 'parceiro': 'amigo',
    # 🟣 fish (station e grupo viram apelido de fish)
    'fish': 'fish', 'station': 'fish', 'calling_station': 'fish', 'paga_tudo': 'fish',
    # 🟠 maníaco (com normalização de acento/caixa)
    'maníaco': 'maníaco', 'maniaco': 'maníaco',
    # ⬜ nit (durinho é apelido de nit)
    'nit': 'nit', 'durinho': 'nit',
}

PLANS = {
    'bote': dict(
        label='Bote (bot)', aggression='max', hostile=True,
        apply='bot_exploit.exploit_vs_bot',
        apply_postflop='bot_exploit.exploit_vs_bot_postflop',
        summary='Range FACE-UP/capado, estático. Explorar sem dó: PRÉ overfold marginais à '
                'linha limp-reraise e JAM valor forte. PÓS overfold bluffcatchers vs a aposta '
                'de valor dele; atacar quando o board capa o range premium e ele passa.',
        notes=['linha-chave: limp-reraise (premium)', 'JAM valor: QQ+/AK (homologar)',
               'pós: ele aposta=valor -> overfold; board s/ A/K/Q + check dele -> blefar']),
    'fish': dict(
        label='Fish (peixe) — station/paga-tudo', aggression='value', hostile=True,
        apply='postflop_exploit.exploit_postflop',
        summary='Loose-passivo que paga demais: value bet MAIOR e mais fino; ZERO blefe; não '
                'dobrar no river. (station/calling_station/paga_tudo são apelidos de fish.)',
        notes=['size de valor sobe um degrau do slider', 'sem c-bet blefe',
               'station é apelido histórico — mesma leitura']),
    'bom': dict(
        label='Bom jogador (reg)', aggression='solid', hostile=False,
        apply=None,
        summary='Jogar SÓLIDO perto do GTO: não doar, respeitar a agressão dele, evitar '
                'guerra de blefe marginal fora de posição. Sem exploit arriscado.',
        notes=['perto da base GTO', 'reduzir confronto marginal OOP']),
    'amigo': dict(
        label='Amigo / Time NVT (parceiro)', aggression='avoid', hostile=False,
        apply='nvt_policy.apply',
        summary='EVITAR o confronto p/ não interferir nos ESTUDOS do parceiro. Se o amigo abre '
                '/agride primeiro -> FOLD 100% (nem defende BB; check se de graça). Se NÓS '
                'abrimos e ele continua -> jogar o mais HONESTO (base GTO, zero exploit). '
                'Nunca ceder pote/dumpar fichas (não é soft-play). (nvt/time/parceiro = apelidos.)',
        notes=['amigo agressor inicial -> fold tudo', 'nós agressores -> honesto/base',
               'só retirada passiva; sem colusão']),
    'maníaco': dict(
        label='Maníaco (hiperagressivo)', aggression='value', hostile=True,
        apply=None,   # hook de exploit PENDENTE de homologação do Eduardo (não arma nada).
        summary='Hiperagressivo, aposta/raisa demais com range largo e blefa muito. Plano: NÃO '
                'blefar de volta; deixar ele apostar e EXTRAIR valor; call-down mais largo com '
                'mãos de bluff-catch; armar cilada com valor forte em vez de inflar nós. Enforce '
                'de exploit ainda SEM hook homologado (apply=None) — decisão segue a base/GTO.',
        notes=['categoria NOVA da LEI (não existia no tag_plan antigo)',
               'exploit (apply) aguarda a definição/homologação do Eduardo',
               'zero blefe de volta; induzir e pagar mais largo']),
    'nit': dict(
        label='Nit (durão/durinho)', aggression='solid', hostile=True,
        apply=None,   # hook de exploit PENDENTE de homologação do Eduardo (não arma nada).
        summary='Durão/passivo demais: overfolda e só coloca fichas com força real. Plano: '
                'OVERFOLD à agressão rara dele (respeitar o valor dele); ROUBAR blinds/limps/'
                'checks sem dó; não pagar valor fino nem herói. Enforce de exploit ainda SEM '
                'hook homologado (apply=None) — decisão segue a base/GTO. (durinho = apelido.)',
        notes=['categoria NOVA da LEI (não existia no tag_plan antigo)',
               'exploit (apply) aguarda a definição/homologação do Eduardo',
               'roubar o fraco; largar à agressão rara']),
}


def _strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFD", s)
                   if unicodedata.category(c) != "Mn")


def canonical(tag):
    """Tag (livre) -> tag canônica da LEI, ou a própria (minúscula) se for custom. None->None.
    Casa apelidos conhecidos e é tolerante a ACENTO/caixa (ex.: 'MANIACO' -> 'maníaco',
    'station' -> 'fish', 'nvt' -> 'amigo'). Tag desconhecida passa reto (minúscula), para
    preservar o comportamento de 'tag custom sem plano'."""
    if tag is None:
        return None
    t = str(tag).strip().lower()
    if not t:
        return t
    if t in _ALIASES:
        return _ALIASES[t]
    # fallback tolerante a acento (cobre 'maniaco' <-> 'maníaco', etc.)
    ta = _strip_accents(t)
    for alias, canon in _ALIASES.items():
        if _strip_accents(alias) == ta:
            return canon
    return t


def lei_canonical(tag):
    """Igual a `canonical`, mas devolve a chave SÓ se ela for uma das 6 canônicas da LEI;
    tag custom/desconhecida/vazia -> None. É o que a camada de DISPLAY (`tag_colors`) consome
    para saber se há cor de LEI (desconhecido = SEM COR)."""
    c = canonical(tag)
    return c if c in CANONICAL_TAGS else None


def plan_for_tag(tag):
    """Plano de uma etiqueta. Conhecida -> plano; custom sem plano -> NEUTRO +
    needs_definition=True (o Eduardo define). None -> None."""
    if tag is None:
        return None
    canon = canonical(tag)
    p = PLANS.get(canon)
    if p:
        return dict(p, tag=canon, known=True, needs_definition=False)
    return dict(tag=canon, known=False, needs_definition=True, aggression='neutral',
                hostile=False, apply=None,
                label=str(tag), summary='Tag sem plano definido — jogar a base GTO até o '
                                        'Eduardo traçar o plano desta etiqueta.', notes=[])


def resolve(uid, store, *, stats=None, club_is_bot=False):
    """Decisão final de perfil p/ um uid: TAG MANUAL (autoridade) + SUGESTÃO automática.
    Devolve dict(uid, tag, plan, suggestion). `store`=player_tags.TagStore; `stats` liga a
    auto-detecção de bote. Tag manual ausente -> plan=None e segue só a sugestão."""
    manual = store.tag_of(uid) if store else None
    plan = plan_for_tag(manual) if manual else None
    suggestion = None
    if stats is not None:
        from bot_exploit import detect_bot
        sug = detect_bot(stats, club_is_bot=club_is_bot)
        if sug.get('is_bot_suspect'):
            # só sugere se ainda NÃO está marcado como bote
            suggestion = dict(sug, suggest_tag='bote',
                              already_tagged=(canonical(manual) == 'bote') if manual else False)
    return dict(uid=_s(uid), tag=canonical(manual) if manual else None,
                plan=plan, suggestion=suggestion)


def _s(x):
    return str(x).strip()
