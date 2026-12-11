"""Think-time HUMANIZADO e randomizado do Henrique — FONTE ÚNICA p/ Suprema e PPPoker.

LEI do Eduardo (ver suprema_agente): o Henrique NUNCA insta — varia por mão. Pós-flop SEMPRE
pondera; 3bet/4bet/squeeze/resteal pensa mais; fold varia (insta p/ lixo, normal, ou 'hmm...
foldo'); open/call simples é rápido-médio. Outliers ocasionais (tanque) p/ não virar padrão legível.

Extraído de suprema_agente._human_delay (distribuição IDÊNTICA) p/ as DUAS plataformas usarem o MESMO
timing — a Suprema delega aqui, o PPPoker idem. PURO e com `rng` injetável (random.Random no teste).
Devolve SEGUNDOS a esperar antes do clique.
"""
from __future__ import annotations

import random as _random

# MOTOR DE ACELERAÇÃO (Eduardo 26/11): quanto MAIS telas (mesas) jogando, MAIS RÁPIDO o Henrique decide
# -> comprime o think-time p/ não estourar o tempo das outras mesas. 1 tela = ritmo humano cheio; o fator
# cai ~1/n^EXP com piso (muitas telas não zeram o 'pensar'; ainda é clique humano, não insta seco). TUNÁVEL.
_ACCEL_EXP = 0.7         # força da aceleração (maior = acelera mais com cada tela)
_MIN_ACCEL = 0.15        # piso do fator (teto de velocidade: nunca abaixo de 15% do ritmo de 1 tela)
_MIN_DELAY_S = 0.08      # (legado) piso do hover; hoje dominado pelo PISO DURO abaixo
# PISO DURO (ordem Camille 11/12): o tempo decisão->clique NUNCA fica abaixo de 3s, em QUALQUER spot,
# ação (inclusive fold), plataforma (Suprema e PPPoker delegam aqui) ou nº de telas. A distribuição e a
# aceleração seguem moldando o tempo ACIMA do piso; o piso só garante que nunca cai abaixo de 3s.
_HARD_FLOOR_S = 3.0


def accel_factor(n_tables):
    """Fator (0..1] do think-time pelo nº de TELAS jogadas: 1->1.0, 2->~0.62, 4->~0.38, 6->~0.29, 8->~0.23
    (piso _MIN_ACCEL). Menor = decide mais rápido. PURA/TESTÁVEL."""
    n = max(1, int(n_tables or 1))
    return max(_MIN_ACCEL, 1.0 / (n ** _ACCEL_EXP))


def _base_delay(posflop, action, tocall, rng):
    r = rng.random()
    tc = tocall if isinstance(tocall, (int, float)) else 0.0
    act = str(action or "").upper()
    if posflop:                                            # pós-flop: SEMPRE pensa
        return rng.uniform(1.8, 3.0) if r < 0.15 else rng.uniform(0.7, 1.8)
    if act in ("RAISE", "ALL_IN") and tc > 1.0:            # 3bet/4bet/squeeze/resteal: pondera
        return rng.uniform(2.2, 3.2) if r < 0.12 else rng.uniform(1.0, 2.2)
    if act == "FOLD":                                      # fold: varia (insta / normal / 'hmm')
        if r < 0.35:
            return rng.uniform(0.0, 0.12)                  # insta-fold (lixo)
        if r < 0.80:
            return rng.uniform(0.3, 1.0)
        return rng.uniform(1.0, 1.8)                       # 'hmm... foldo'
    if r < 0.25:                                           # open/call simples: rápido-médio variado
        return rng.uniform(0.1, 0.3)
    return rng.uniform(0.4, 1.3)


def human_delay(posflop, action, tocall, *, n_tables=1, rng=_random):
    """Segundos de 'pensar' antes de clicar, randomizado por mão E ACELERADO pelo nº de TELAS.

    posflop : bool  — há cartas no board (pós-flop SEMPRE pondera, nunca insta).
    action  : str   — ação normalizada, case-insensitive: FOLD/CHECK/CALL/RAISE/ALL_IN/BET.
    tocall  : BB a pagar (ou None/não-numérico -> tratado como 0.0).
    n_tables: nº de TELAS jogando AGORA (Suprema+PPPoker, via screen_count.total()) -> acelera (1 = normal).
    rng     : fonte aleatória (default = módulo random; injete random.Random(seed) p/ testar).

    PISO DURO (ordem Camille 11/12): o resultado NUNCA é abaixo de _HARD_FLOOR_S (3s) — a distribuição e a
    aceleração moldam o tempo ACIMA do piso, mas decisão->clique nunca fica sub-3s em nenhum spot/plataforma.
    """
    base = _base_delay(posflop, action, tocall, rng)
    return round(max(_HARD_FLOOR_S, base * accel_factor(n_tables)), 2)
