"""Observador de SHOWDOWNS em SOMBRA — Fase 2 (Opponent Intelligence).

Objetivo (prioridade funcional nº1 da 2.1): comprovar que o Henrique OBSERVA mãos
nas quais NÃO participa e APRENDE com os showdowns dos adversários.

Como: consome o `hand` dict que o `HandAccumulator` já emite (callback `on_hand`),
que contém `hero` (None quando o herói não está/é desconhecido), `shown` (cartas de
vilão reveladas), `streets` (ações de TODOS os assentos por rua) e `board`. Para cada
vilão que chega ao showdown, associa as cartas REVELADAS à LINHA de ação daquele vilão
naquela mão, e acumula amostras por jogador.

Garantias (regra da Fase 2):
  • PURO/SOMBRA: não lê tela, não decide, não importa nem chama o caminho real de
    decisão (advisor/commit_authority). Só registra conhecimento num store próprio.
  • Não exige o herói: processa mãos com hero=None (não-participação) normalmente.
  • Nunca inventa carta: só registra o que a captura revelou (`shown`).
  • Reaproveita a infraestrutura existente (não duplica captura nem parser).

Integração prevista (fora deste passo): o driver vivo pode passar
`on_hand=ShowdownObserver().observe` SOB env de sombra. Aqui o módulo é testável sozinho.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

_STREETS = ("preflop", "flop", "turn", "river")


def _default_store() -> str:
    base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "logs", "next", "showdown_knowledge.json")


def line_of(hand: dict, player: str) -> str:
    """Resumo compacto da LINHA de ação de `player` na mão (voluntárias, por rua).
    Ex.: 'preflop:raises->60 | flop:bets 100 | turn:checks | river:calls 100'."""
    parts = []
    streets = hand.get("streets") or {}
    for st in _STREETS:
        acts = [a for a in streets.get(st, []) if a.get("player") == player]
        if not acts:
            continue
        chunks = []
        for a in acts:
            act = a.get("action", "?")
            if act == "raises" and a.get("to") is not None:
                chunks.append(f"raises->{a.get('to')}")
            elif a.get("amount"):
                chunks.append(f"{act} {a.get('amount')}")
            else:
                chunks.append(act)
        parts.append(f"{st}:" + " ".join(chunks))
    return " | ".join(parts)


def extract_observations(hand: dict) -> list[dict]:
    """Observações de showdown de ADVERSÁRIOS nesta mão (exclui o herói).
    Funciona mesmo quando o herói não participa (hero=None). Uma entrada por vilão
    cujas cartas a captura revelou (`shown`)."""
    hero = hand.get("hero")
    hero_in_hand = hero is not None
    board = hand.get("board") or {}
    board_cards = []
    for st in ("flop", "turn", "river"):
        board_cards += list(board.get(st) or [])
    out = []
    for s in hand.get("shown") or []:
        player = s.get("player")
        cards = s.get("cards") or []
        if not player or player == hero or len(cards) < 2:
            continue
        out.append({
            "player": str(player),
            "hand_id": hand.get("hand_id"),
            "cards": list(cards),
            "mucked": bool(s.get("mucked", False)),
            "board": board_cards,
            "line": line_of(hand, player),
            "hero_in_hand": hero_in_hand,  # False => mão observada SEM o herói
            "room": hand.get("room"),
        })
    return out


class ShowdownObserver:
    """Acumula conhecimento de showdown por jogador, em SOMBRA. Sem efeito na decisão."""

    def __init__(self, store_path: str | None = None, *, max_samples: int = 50, autosave: bool = True):
        self.shadow = True                      # invariante: NUNCA influencia o vivo
        self.store_path = store_path or _default_store()
        self.max_samples = int(max_samples)
        self.autosave = bool(autosave)
        self.players: dict[str, dict] = {}
        self.hands_observed = 0
        self.hands_observed_without_hero = 0
        self.load()

    def load(self) -> None:
        # Robustez (F-9): arquivo ausente, JSON corrompido OU JSON de TIPO ERRADO (válido mas
        # não-dict, ex.: lista/str/número) NÃO podem derrubar a construção. Sem o guard de tipo,
        # um JSON `[...]`/`"x"` passa o json.load e quebra em data.get (AttributeError).
        try:
            with open(self.store_path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (FileNotFoundError, ValueError, OSError):
            self.players = {}
            return
        if not isinstance(data, dict):
            self.players = {}
            return
        players = data.get("players", {})
        self.players = players if isinstance(players, dict) else {}
        try:
            self.hands_observed = int(data.get("hands_observed", 0) or 0)
            self.hands_observed_without_hero = int(data.get("hands_observed_without_hero", 0) or 0)
        except (TypeError, ValueError):
            self.hands_observed = 0
            self.hands_observed_without_hero = 0

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.store_path), exist_ok=True)
        tmp = self.store_path + ".tmp"
        payload = {
            "shadow": True,
            "updated": datetime.now(timezone.utc).isoformat(),
            "hands_observed": self.hands_observed,
            "hands_observed_without_hero": self.hands_observed_without_hero,
            "players": self.players,
        }
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self.store_path)

    def observe(self, hand: dict) -> list[dict]:
        """Consome UMA mão (dict do HandAccumulator) e aprende os showdowns dos vilões.
        Retorna as observações registradas nesta mão. Idempotência leve: ignora um
        (player, hand_id) já registrado. NÃO decide nada."""
        if not isinstance(hand, dict):
            return []
        self.hands_observed += 1
        if hand.get("hero") is None:
            self.hands_observed_without_hero += 1
        obs = extract_observations(hand)
        recorded = []
        for o in obs:
            rec = self.players.setdefault(o["player"], {
                "showdowns": 0, "samples": [], "last_hand_id": None,
            })
            if any(x.get("hand_id") == o["hand_id"] for x in rec["samples"]):
                continue  # já registrado
            rec["showdowns"] += 1
            rec["last_hand_id"] = o["hand_id"]
            sample = {"hand_id": o["hand_id"], "cards": o["cards"], "line": o["line"],
                      "board": o["board"], "mucked": o["mucked"], "hero_in_hand": o["hero_in_hand"]}
            rec["samples"].append(sample)
            if len(rec["samples"]) > self.max_samples:
                rec["samples"] = rec["samples"][-self.max_samples:]
            recorded.append(o)
        if recorded and self.autosave:
            self.save()
        return recorded

    def knowledge(self, player: str) -> dict:
        """O que sabemos (em sombra) sobre um jogador a partir dos showdowns."""
        return self.players.get(str(player), {"showdowns": 0, "samples": []})
