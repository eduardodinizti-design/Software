"""LEI DAS CORES — camada de APRESENTAÇÃO (DISPLAY-ONLY) do vocabulário de tags.

FONTE CANÔNICA ÚNICA (F9): o vocabulário (chaves canônicas + apelidos + normalização) vive em
`tag_plan`. Esta camada NÃO tem mais vocabulário próprio: ela CONSOME `tag_plan.lei_canonical`
e apenas acrescenta o mapa chave-canônica -> cor. Mudar cor aqui não pode mudar o que a decisão
computa; alinhar o canônico à LEI foi feito em `tag_plan` (passo F9), e aqui só deriva a cor.

Mapa da LEI (tag canônica da LEI -> cor):
    🟡 bote  (bot)              amarelo = yellow
    🔵 bom   (= reg)            azul    = blue
    🔴 amigo                    vermelho= red     (nvt é APELIDO de amigo)
    🟣 fish                     roxo    = purple  (station é APELIDO de fish)
    🟠 maníaco                  laranja = orange  (normaliza acento/caixa: "maniaco"/"MANÍACO")
    ⬜ nit                      branco  = white   (durinho é apelido de nit)
    🟢 verde = RESERVADO (nunca é cor de tag alguma)
    sem tag / desconhecido  -> SEM COR (None) — distinto do nit (⬜).

ADITIVO: nenhum apelido antigo é removido (a disciplina de apelidos vive em `tag_plan`). Dados
já gravados com `station`/`nvt` resolvem pelo apelido (sem reescrever base). Puro: não lê disco,
não decide, não clica.
"""
from __future__ import annotations

from tag_plan import CANONICAL_TAGS, lei_canonical

# tag CANÔNICA da LEI -> cor de display. As chaves são EXATAMENTE as canônicas de `tag_plan`.
LEI_DAS_CORES = {
    "bote": "yellow",
    "bom": "blue",
    "amigo": "red",
    "fish": "purple",
    "maníaco": "orange",
    "nit": "white",
}

# 🟢 verde é RESERVADO: jamais aparece como valor em LEI_DAS_CORES.
GREEN_RESERVED = "green"

# Trava de coerência: toda canônica de `tag_plan` tem cor e vice-versa (fonte única de verdade).
assert set(LEI_DAS_CORES) == set(CANONICAL_TAGS), (
    "LEI_DAS_CORES deve cobrir exatamente tag_plan.CANONICAL_TAGS")
assert GREEN_RESERVED not in LEI_DAS_CORES.values(), "verde é RESERVADO"


def normalize(tag):
    """Rótulo livre -> tag CANÔNICA da LEI, ou None se sem tag/desconhecido. Consome a
    canonicalização de `tag_plan` (apelidos + acento/caixa); custom/desconhecido -> None."""
    return lei_canonical(tag)


def color_for_tag(tag):
    """Cor de DISPLAY da LEI p/ um rótulo. Desconhecido / sem tag -> None (SEM COR, != nit).
    Verde é reservado e nunca sai daqui."""
    canon = normalize(tag)
    if canon is None:
        return None
    return LEI_DAS_CORES.get(canon)   # por construção, canon sempre está no mapa
