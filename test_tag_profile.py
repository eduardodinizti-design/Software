"""Testes do resolver puro cor->perfil (SOMBRA — Fase 1)."""
from tag_profile import profile_from_color, resolve_profile


# stats de referência (limiares em hud_exploit.classify_villain)
FISH_STATS = {"vpip": 40, "pfr": 10}          # gap 30 >= 15 -> fish
REG_STATS = {"vpip": 24, "pfr": 18}           # gap 6, pfr<24 -> reg
NIT_STATS = {"vpip": 12, "pfr": 8}            # vpip<=15 -> nit
LAG_STATS = {"vpip": 30, "pfr": 26}           # pfr>=24, gap 4<=8 -> lag


def test_each_color_maps_to_profile():
    assert profile_from_color("amarelo") == "bot"
    assert profile_from_color("vermelho") == "friend"
    assert profile_from_color("roxo") == "fish"
    assert profile_from_color("azul") == "reg"
    assert profile_from_color("laranja") == "lag"
    assert profile_from_color("cinza") == "nit"


def test_color_normalized():
    assert profile_from_color(" Roxo ") == "fish"


def test_reserved_and_unknown_color_is_none():
    assert profile_from_color("verde") is None        # reservado
    assert profile_from_color("#ff0000") is None       # hex livre
    assert profile_from_color("ciano") is None         # fora do mapa
    assert profile_from_color("") is None
    assert profile_from_color(None) is None


def test_precedence_color_over_stats():
    # cor roxo (fish) manda, mesmo com stats que dariam reg
    r = resolve_profile(color="roxo", stats=REG_STATS)
    assert r["profile"] == "fish" and r["source"].startswith("color:")


def test_precedence_color_even_without_stats():
    r = resolve_profile(color="cinza", stats=None)
    assert r["profile"] == "nit"


def test_fallback_to_stats_when_no_color():
    assert resolve_profile(color=None, stats=FISH_STATS)["profile"] == "fish"
    assert resolve_profile(color=None, stats=REG_STATS)["profile"] == "reg"
    assert resolve_profile(color=None, stats=NIT_STATS)["profile"] == "nit"
    assert resolve_profile(color=None, stats=LAG_STATS)["profile"] == "lag"


def test_fallback_to_stats_when_reserved_color():
    # verde não declara perfil -> cai no stat
    r = resolve_profile(color="verde", stats=FISH_STATS)
    assert r["profile"] == "fish" and r["source"] == "stats"


def test_none_when_nothing():
    assert resolve_profile()["profile"] is None
    assert resolve_profile(color=None, stats=None)["profile"] is None
    assert resolve_profile(color="#abc", stats={})["profile"] is None
    assert resolve_profile()["source"] == "none"
