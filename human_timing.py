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

# MOTOR DE ACELERAÇÃO (Eduardo 26/11; SIMÉTRICO 04/12): o ritmo segue o nº de TELAS vivas AO VIVO — sobe E
# desce. MUITAS telas -> decide RÁPIDO (não estoura o tempo das outras). POUCAS/1 tela -> ritmo HUMANO CHEIO
# (deliberado), porque não há pressão de tempo. O fator cai ~1/n^EXP com piso. TUNÁVEL.
# DOIS eixos separados (Eduardo 04/12 "poucas telas = mais lento"):
#   - EXEC/cursor  (accel_factor, _ACCEL_EXP): velocidade do MOVIMENTO físico do mouse. Curva suave.
#   - THINK/pensar (think_accel_factor, _THINK_EXP): o TEMPO de deliberação. Curva mais ÍNGREME -> 1-2 mesas
#     bem mais LENTAS/humanas; a 4+ mesas cai pra ~o mesmo ritmo rápido de antes. Não mexe no cursor.
_ACCEL_EXP = 0.7         # EXEC (cursor): força da aceleração do movimento (inalterado)
_THINK_EXP = 1.15        # THINK (pensar): curva íngreme -> low-end lento, 4+ mesas ~igual ao rápido de antes
_MIN_ACCEL = 0.15        # piso do fator (teto de velocidade: nunca abaixo de 15% do ritmo de 1 tela)
_MIN_DELAY_S = 0.08      # piso ABSOLUTO em s: nunca 0 (hover mínimo), mas bem rápido em muitas telas


def accel_factor(n_tables):
    """Fator (0..1] do CURSOR/EXEC pelo nº de TELAS: 1->1.0, 2->~0.62, 4->~0.38, 6->~0.29, 8->~0.23 (piso
    _MIN_ACCEL). Menor = cursor mais rápido. PURA/TESTÁVEL. (Usado por suprema_click.exec_accel_factor.)"""
    n = max(1, int(n_tables or 1))
    return max(_MIN_ACCEL, 1.0 / (n ** _ACCEL_EXP))


def think_accel_factor(n_tables):
    """Fator (0..1] do THINK-TIME (deliberação) pelo nº de TELAS, com curva MAIS ÍNGREME que a do cursor:
    1->1.0, 2->~0.45, 3->~0.29, 4->~0.20, 6+->piso 0.15. Menor = pensa mais rápido. 1 tela = ritmo humano
    CHEIO; 4+ mesas ~o mesmo rápido de antes (a base subiu, a curva compensa). PURA/TESTÁVEL. SIMÉTRICO:
    quando as telas CAEM, o fator SOBE -> Henrique desacelera sozinho. (Eduardo 04/12 'Mais humano'.)"""
    n = max(1, int(n_tables or 1))
    return max(_MIN_ACCEL, 1.0 / (n ** _THINK_EXP))


def _base_delay(posflop, action, tocall, rng):
    # BASE = ritmo de 1 TELA (humano cheio, 'Mais humano' Eduardo 04/12): pós-flop ~1,5-5s; 3bet/4bet
    # pondera ainda mais; fold dá snap no lixo mas 'hmm...' às vezes; open/call simples rápido-médio.
    r = rng.random()
    tc = tocall if isinstance(tocall, (int, float)) else 0.0
    act = str(action or "").upper()
    if posflop:                                            # pós-flop: SEMPRE pondera (deliberado)
        return rng.uniform(3.4, 5.0) if r < 0.15 else rng.uniform(1.5, 3.3)
    if act in ("RAISE", "ALL_IN") and tc > 1.0:            # 3bet/4bet/squeeze/resteal: pondera MAIS
        return rng.uniform(3.6, 5.2) if r < 0.12 else rng.uniform(1.6, 3.4)
    if act == "FOLD":                                      # fold: snap no lixo / normal / 'hmm... foldo'
        if r < 0.35:
            return rng.uniform(0.0, 0.18)                  # insta-fold (lixo) — humano SNAP-folda
        if r < 0.80:
            return rng.uniform(0.5, 1.6)
        return rng.uniform(1.6, 3.2)                       # 'hmm... foldo'
    if r < 0.25:                                           # open/call simples: rápido-médio variado
        return rng.uniform(0.3, 0.9)
    return rng.uniform(0.8, 2.6)


def human_delay(posflop, action, tocall, *, n_tables=1, rng=_random):
    """Segundos de 'pensar' antes de clicar, randomizado por mão E escalado pelo nº de TELAS (SIMÉTRICO:
    poucas telas = mais lento/humano; muitas = rápido). Usa think_accel_factor (curva íngreme), NÃO a do
    cursor.

    posflop : bool  — há cartas no board (pós-flop SEMPRE pondera, nunca insta).
    action  : str   — ação normalizada, case-insensitive: FOLD/CHECK/CALL/RAISE/ALL_IN/BET.
    tocall  : BB a pagar (ou None/não-numérico -> tratado como 0.0).
    n_tables: nº de TELAS jogando AGORA (Suprema+PPPoker, via screen_count.total()) -> escala o ritmo.
    rng     : fonte aleatória (default = módulo random; injete random.Random(seed) p/ testar).
    """
    base = _base_delay(posflop, action, tocall, rng)
    return round(max(_MIN_DELAY_S, base * think_accel_factor(n_tables)), 2)
