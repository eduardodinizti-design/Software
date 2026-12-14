"""Resolver PURO cor-da-tag -> perfil do vilão (SOMBRA — Fase 1, portado do Cash).

Espelha o mapa de cores do Cash (`cash/brain/villain_reads.py`): a COR que o Eduardo marca à
mão É a leitura (perfil) do jogador e vale NA HORA, com PRECEDÊNCIA sobre o stat (que só
classifica com amostra). Aqui só o mapa + a precedência, SEM estado e SEM tela.

    profile_from_color('roxo')              -> 'fish'
    profile_from_color('#ff0000')           -> None      (hex livre / cor desconhecida)
    resolve_profile(color='roxo', stats=s)  -> {'profile':'fish', 'source':'color:roxo'}
    resolve_profile(color=None, stats=s)    -> {'profile':'reg',  'source':'stats:...'}
    resolve_profile()                       -> {'profile':None,   'source':'none'}

LEI (fiel à LEI DAS CORES do player_tags):
    🟡 amarelo  -> 'bot'
    🔴 vermelho -> 'friend'   (amigo / anticolisão)
    🟣 roxo     -> 'fish'
    🔵 azul     -> 'reg'
    🟠 laranja  -> 'lag'      (maníaco / LAG)
    ⬜ cinza    -> 'nit'      (durinho)
    🟢 verde    -> None       (reservado — sem papel ainda)

SOMBRA: isto é SÓ um resolver puro. NADA aqui está fiado no caminho vivo de decisão. A fiação
da PRECEDÊNCIA da cor sobre o stat dentro da decisão (em `hud_exploit`/advisors) é a FASE 4.
"""
from __future__ import annotations

from hud_exploit import classify_villain

# cor (nome do preset, minúsculo) -> perfil. Verde = reservado -> None (sem papel).
# Nomes espelham os COLOR_* de cash/brain/villain_reads.py.
COLOR_TO_PROFILE = {
    "amarelo": "bot",
    "vermelho": "friend",
    "roxo": "fish",
    "azul": "reg",
    "laranja": "lag",
    "cinza": "nit",
    "verde": None,
}

VALID_PROFILES = ("bot", "friend", "fish", "reg", "lag", "nit")


def profile_from_color(color):
    """Perfil a partir da COR marcada à mão, ou None se a cor for desconhecida/ausente.

    Normaliza (minúscula, sem espaços). Só nomes de preset conhecidos viram perfil; um hex
    livre ('#ff0000') ou nome fora do mapa -> None (não há perfil declarado por ele). 'verde'
    (reservado) também -> None."""
    if not color:
        return None
    c = str(color).strip().lower()
    return COLOR_TO_PROFILE.get(c)


def _profile_from_stats(stats):
    """Perfil a partir SÓ dos stats (via classify_villain, puro). None se não dá p/ classificar.

    Fiel ao caminho só-stat de villain_reads.read: fish se categoria 'fish' ou tag 'station';
    'nit'/'lag' passam direto; 'reg' p/ o resto; 'unknown' -> None (sem leitura)."""
    if not stats:
        return None
    prof = classify_villain(stats)
    cat = prof.get("category")
    if cat == "unknown" or cat is None:
        return None
    if cat == "fish" or "station" in (prof.get("tags") or []):
        return "fish"
    if cat in ("nit", "lag"):
        return cat
    return "reg"


def resolve_profile(color=None, stats=None):
    """Resolve o perfil aplicando a PRECEDÊNCIA da cor sobre o stat.

    (1) Se há COR VÁLIDA (um dos presets com papel), o perfil vem DA COR — vale na hora, sem
        esperar amostra (autoridade do Eduardo).
    (2) Senão, cai no STAT (classify_villain).
    (3) Se nada resolve, profile=None.

    Devolve dict {'profile': <str|None>, 'source': <str legível p/ log>}."""
    cp = profile_from_color(color)
    if cp is not None:
        return {"profile": cp, "source": "color:%s" % str(color).strip().lower()}
    sp = _profile_from_stats(stats)
    if sp is not None:
        return {"profile": sp, "source": "stats"}
    return {"profile": None, "source": "none"}
