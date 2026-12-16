"""LEI DAS CORES — FONTE CANÔNICA ÚNICA do vocabulário de cor das tags (DISPLAY-ONLY).

A LEI manda; esta é a camada de APRESENTAÇÃO que o cockpit (painel de Jogadores do Tracker)
consome. É deliberadamente SEPARADA de `tag_plan` (o vocabulário de DECISÃO/advisor): mudar as
cores/apelidos aqui NÃO pode mudar o que a decisão computa. Por isso a normalização da LEI vive
AQUI e não em `tag_plan.canonical` — `tag_plan` alimenta `tag_live`/`table_advisor` (sombra) e é
pinado por testes; alinhá-lo à LEI seria mudança de vocabulário de DECISÃO (fora deste passo).

Mapa da LEI (tag canônica da LEI -> cor):
    🟡 bote  (bot)              amarelo = yellow
    🔵 bom   (= reg)            azul    = blue
    🔴 amigo                    vermelho= red     (nvt é APELIDO de amigo)
    🟣 fish                     roxo    = purple  (station é APELIDO de fish)
    🟠 maníaco                  laranja = orange  (normaliza acento/caixa: "maniaco"/"MANÍACO")
    ⬜ nit                      branco  = white   (durinho é apelido de nit)
    🟢 verde = RESERVADO (nunca é cor de tag alguma)
    sem tag / desconhecido  -> SEM COR (None) — distinto do nit (⬜).

ADITIVO: nenhum apelido antigo é removido. Dados já gravados com `station`/`nvt` resolvem pelo
apelido (sem reescrever base). Puro: não lê disco, não decide, não clica.
"""
from __future__ import annotations

import unicodedata

# tag CANÔNICA da LEI -> cor de display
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

# apelido (como o dado pode estar gravado) -> tag CANÔNICA da LEI. ADITIVO: 'station'/'nvt' e seus
# grupos (espelham os grupos do tag_plan) resolvem aqui SÓ p/ a cor, sem tocar o tag_plan.
LEI_ALIASES = {
    # 🟡 bote
    "bote": "bote", "bot": "bote", "robo": "bote", "robô": "bote",
    # 🔵 bom (= reg)
    "bom": "bom", "reg": "bom", "bom_jogador": "bom", "forte": "bom",
    # 🔴 amigo (nvt e grupo viram apelido de amigo)
    "amigo": "amigo", "nvt": "amigo", "time": "amigo", "time_nvt": "amigo", "parceiro": "amigo",
    # 🟣 fish (station e grupo viram apelido de fish)
    "fish": "fish", "station": "fish", "calling_station": "fish", "paga_tudo": "fish",
    # 🟠 maníaco (com normalização de acento/caixa)
    "maníaco": "maníaco", "maniaco": "maníaco",
    # ⬜ nit (durinho é apelido de nit)
    "nit": "nit", "durinho": "nit",
}


def _strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFD", s)
                   if unicodedata.category(c) != "Mn")


def normalize(tag):
    """Rótulo livre -> tag CANÔNICA da LEI, ou None se sem tag/desconhecido. Minúsculas, bordas
    aparadas, e casamento tolerante a ACENTO (ex.: 'MANIACO' -> 'maníaco')."""
    if tag is None:
        return None
    t = str(tag).strip().lower()
    if not t:
        return None
    if t in LEI_ALIASES:
        return LEI_ALIASES[t]
    # fallback: compara sem acento (cobre 'maniaco' <-> 'maníaco', etc.)
    ta = _strip_accents(t)
    for alias, canon in LEI_ALIASES.items():
        if _strip_accents(alias) == ta:
            return canon
    return None


def color_for_tag(tag):
    """Cor de DISPLAY da LEI p/ um rótulo. Desconhecido / sem tag -> None (SEM COR, != nit).
    Verde é reservado e nunca sai daqui."""
    canon = normalize(tag)
    if canon is None:
        return None
    return LEI_DAS_CORES.get(canon)   # por construção, canon sempre está no mapa
