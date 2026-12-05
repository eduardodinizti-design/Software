"""Wiring SHADOW de showdowns (Fase 2, Trilha 2). READ-ONLY para a decisão.

Liga o callback `on_hand` do HandAccumulator de mãos OBSERVADAS ao
`observer_showdowns.ShowdownObserver`, SOMENTE quando a flag de ambiente
`NVT_SHADOW_SHOWDOWN` está ligada (DESABILITADA por padrão).

Garantias (escopo autorizado):
  • Preserva INTEGRALMENTE o callback original (chamado sempre, primeiro).
  • Instância ÚNICA do observer (lazy) — múltiplas chamadas não criam coletores novos.
  • Grava apenas no store canônico do observer (showdown_knowledge.json).
  • NÃO cria parser de texto nem coletor novo (reusa o ShowdownObserver existente).
  • NÃO altera formato/chave do store.
  • NÃO importa advisor/commit_authority/decisão (observer_showdowns é importado LAZY,
    e só quando a flag está ligada).
  • Exceções do observer NUNCA sobem para o acumulador (shadow é best-effort).
"""
from __future__ import annotations

import os

ENV_FLAG = "NVT_SHADOW_SHOWDOWN"
_TRUTHY = ("1", "true", "on", "yes", "sim")


def enabled(env=None) -> bool:
    """True só quando NVT_SHADOW_SHOWDOWN está em {1,true,on,yes,sim}. Default: False."""
    env = os.environ if env is None else env
    return str(env.get(ENV_FLAG, "")).strip().lower() in _TRUTHY


def attach(inner_on_hand, *, observer_factory=None, env=None):
    """Devolve um `on_hand(text, hand)` que:
      1. chama SEMPRE o callback original `inner_on_hand` (comportamento preservado);
      2. só com a flag ligada, registra o showdown num ShowdownObserver ÚNICO (lazy).
    `observer_factory` permite injetar o observer nos testes (default: o real)."""
    holder = {"obs": None}

    def _on_hand(text, hand):
        if inner_on_hand is not None:
            inner_on_hand(text, hand)                  # preserva o callback original, sempre
        if not enabled(env):
            return                                     # flag desligada => observer não coleta
        try:
            if holder["obs"] is None:                  # instância única, criada no 1º showdown
                if observer_factory is not None:
                    holder["obs"] = observer_factory()
                else:
                    import observer_showdowns as _OBS   # import LAZY: zero efeito quando desligado
                    holder["obs"] = _OBS.ShowdownObserver()   # store canônico (showdown_knowledge.json)
            holder["obs"].observe(hand)                # dedup por (player, hand_id) é do observer
        except Exception as e:                         # shadow nunca quebra o acumulador vivo
            print("[SHADOW-SHOWDOWN] ignorado: %s" % type(e).__name__, flush=True)

    return _on_hand
