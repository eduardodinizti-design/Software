"""AGREGADOR de showdowns por vilão — Fase 2 (2.1.1). SOMBRA/OFFLINE.

Lê o `showdown_knowledge.json` produzido pelo `observer_showdowns` e organiza o que
cada adversário MOSTROU, para o Henrique responder, a partir do histórico:
  • Que mãos o jogador mostrou após determinada LINHA de ação?
  • Quais holdings apareceram em cada tipo de SIZING?
  • Como o jogador se comporta em diferentes POSIÇÕES?
  • Quais padrões já têm EVIDÊNCIA e quais ainda são HIPÓTESE/inconclusivos?

Invariantes (regras 2.1.1):
  • SOMBRA/OFFLINE: não importa nem chama advisor/commit_authority; não conecta ao
    RoomRouter nem à captura; não decide nada.
  • Agrupa por (jogador, PLATAFORMA).
  • Distingue OBSERVAÇÃO comprovada (uma carta FOI mostrada = fato) de TENDÊNCIA
    inferida (hipótese enquanto a amostra é pequena). Não generaliza amostra fina.
"""
from __future__ import annotations

import json
from collections import Counter

_RANKS = "AKQJT98765432"
_ORDER = {r: i for i, r in enumerate(_RANKS)}

# Limiares de confiança por nº de showdowns num contexto (conservadores).
MIN_HIPOTESE = 3        # abaixo disso: amostra insuficiente, não se infere tendência
MIN_EVIDENCIA = 8       # a partir disso: tendência com evidência
_CONF_SATURATE = 12.0   # confiança satura ~12 observações
DOMINANCE = 0.60        # fração da categoria top p/ chamar de "padrão"


def hand_label(cards) -> str:
    """Rótulo canônico da mão a partir de 2 cartas ('Ah','Kd' -> 'AKo'; 'Ah','As' -> 'AA')."""
    cards = list(cards or [])
    if len(cards) < 2 or len(cards[0]) < 2 or len(cards[1]) < 2:
        return "??"
    r1, s1 = cards[0][0].upper(), cards[0][1].lower()
    r2, s2 = cards[1][0].upper(), cards[1][1].lower()
    if r1 not in _ORDER or r2 not in _ORDER:
        return "??"
    hi, lo = (r1, r2) if _ORDER[r1] <= _ORDER[r2] else (r2, r1)
    if hi == lo:
        return hi + lo
    return f"{hi}{lo}{'s' if s1 == s2 else 'o'}"


def evidence_level(n: int) -> str:
    if n >= MIN_EVIDENCIA:
        return "EVIDENCIA"
    if n >= MIN_HIPOTESE:
        return "HIPOTESE"
    return "INSUFICIENTE"


def confidence(n: int) -> float:
    return round(min(1.0, n / _CONF_SATURATE), 3)


def size_bucket(amount, bb) -> str:
    """Classe de sizing (proxy em múltiplos de BB — honesto: NÃO é fração de pote,
    que exigiria capturar o pote por rua). 'NA' quando falta bb/amount."""
    if not isinstance(amount, (int, float)) or not isinstance(bb, (int, float)) or bb <= 0:
        return "NA"
    x = amount / bb
    if x <= 1.2:
        return "min"
    if x <= 3.0:
        return "small"
    if x <= 8.0:
        return "std"
    if x <= 20.0:
        return "big"
    return "huge"


def _distribution(labels) -> dict:
    """Distribuição de rótulos -> {label: {count, frac}} ordenada por frequência."""
    c = Counter(labels)
    tot = sum(c.values()) or 1
    return {lbl: {"count": n, "frac": round(n / tot, 3)}
            for lbl, n in sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))}


def _context_view(samples: list[dict]) -> dict:
    """Visão de um contexto (uma linha/posição/sizing): holdings, distribuição, nº,
    evidência e confiança. `proven` distingue tendência comprovada de hipótese."""
    labels = [hand_label(s["cards"]) for s in samples]
    dist = _distribution(labels)
    n = len(samples)
    lvl = evidence_level(n)
    top_frac = next(iter(dist.values()))["frac"] if dist else 0.0
    return {
        "n": n,
        "evidence": lvl,
        "confidence": confidence(n),
        "holdings": labels,
        "distribution": dist,
        "dominant": next(iter(dist), None),
        "proven": lvl == "EVIDENCIA" and top_frac >= DOMINANCE,
    }


class ShowdownAggregator:
    def __init__(self, store: dict | None = None):
        self.store = store or {"players": {}}
        self._agg: dict[tuple, dict] | None = None

    # ---------- carga ----------
    @classmethod
    def from_file(cls, path: str) -> "ShowdownAggregator":
        # Robustez (F-9): arquivo ausente, JSON corrompido ou de TIPO ERRADO (não-dict) devolvem
        # um agregador de store VAZIO em vez de levantar. aggregate() já tolera store sem/!dict
        # "players"; aqui blindamos a carga do arquivo.
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (FileNotFoundError, ValueError, OSError):
            return cls({"players": {}})
        return cls(data if isinstance(data, dict) else {"players": {}})

    # ---------- agregação ----------
    def aggregate(self) -> dict[tuple, dict]:
        """Constrói, por (jogador, plataforma): fatos crus (observations) + visões
        segmentadas por linha, posição e sizing. Determinístico."""
        agg: dict[tuple, dict] = {}
        players = self.store.get("players")
        for player, rec in sorted((players if isinstance(players, dict) else {}).items()):
            samples = rec.get("samples") if isinstance(rec, dict) else None
            for s in (samples if isinstance(samples, list) else []):
                if not isinstance(s, dict):
                    continue  # robustez: store corrompido não derruba a agregação (2.6)
                platform = s.get("room") or "desconhecida"
                key = (str(player), str(platform))
                a = agg.setdefault(key, {
                    "player": str(player), "platform": str(platform),
                    "observations": [], "_by_line": {}, "_by_position": {}, "_by_sizing": {},
                })
                label = hand_label(s.get("cards"))
                a["observations"].append({
                    "hand_id": s.get("hand_id"), "cards": s.get("cards"), "label": label,
                    "line": s.get("line"), "position": s.get("position"),
                    "board": s.get("board"), "actions": s.get("actions"), "ts": s.get("ts"),
                })
                a["_by_line"].setdefault(s.get("line") or "NA", []).append(s)
                a["_by_position"].setdefault(s.get("position") or "NA", []).append(s)
                acts = s.get("actions")
                for act in (acts if isinstance(acts, list) else []):
                    if isinstance(act, dict) and act.get("action") in ("bets", "raises", "all-in"):
                        b = "allin" if act.get("action") == "all-in" else size_bucket(act.get("amount"), s.get("bb"))
                        skey = f"{act.get('street')}:{act.get('action')}:{b}"
                        a["_by_sizing"].setdefault(skey, []).append(s)
        # materializa as visões
        for a in agg.values():
            a["n"] = len(a["observations"])
            a["by_line"] = {k: _context_view(v) for k, v in sorted(a.pop("_by_line").items())}
            a["by_position"] = {k: _context_view(v) for k, v in sorted(a.pop("_by_position").items())}
            a["by_sizing"] = {k: _context_view(v) for k, v in sorted(a.pop("_by_sizing").items())}
        self._agg = agg
        return agg

    def _a(self):
        return self._agg if self._agg is not None else self.aggregate()

    def _get(self, player, platform) -> dict | None:
        return self._a().get((str(player), str(platform)))

    def players(self) -> list[tuple]:
        return sorted(self._a().keys())

    # ---------- perguntas que o Henrique responde ----------
    def hands_after_line(self, player, platform, line) -> dict:
        """Que mãos o jogador mostrou após `line`? (fatos + evidência da tendência)."""
        a = self._get(player, platform)
        if not a or line not in a["by_line"]:
            return {"n": 0, "evidence": "INSUFICIENTE", "holdings": [], "proven": False}
        return a["by_line"][line]

    def holdings_by_sizing(self, player, platform) -> dict:
        """Quais holdings apareceram em cada tipo de sizing (street:action:bucket)."""
        a = self._get(player, platform)
        return a["by_sizing"] if a else {}

    def behavior_by_position(self, player, platform) -> dict:
        """Como o jogador se comporta por posição (holdings mostrados por posição)."""
        a = self._get(player, platform)
        return a["by_position"] if a else {}

    def observations(self, player, platform) -> list[dict]:
        """Fatos crus: cada carta que o jogador REALMENTE mostrou e sua linha."""
        a = self._get(player, platform)
        return a["observations"] if a else []

    def patterns(self, player, platform) -> dict:
        """Separa padrões COM evidência dos INCONCLUSIVOS (hipótese/amostra fina).
        Um fato de showdown isolado é sempre OBSERVADO; só vira 'padrão' com evidência."""
        a = self._get(player, platform)
        proven, inconclusive = [], []
        if not a:
            return {"proven": [], "inconclusive": []}
        for dim, views in (("line", a["by_line"]), ("position", a["by_position"]),
                           ("sizing", a["by_sizing"])):
            for ctx, v in views.items():
                item = {"dimension": dim, "context": ctx, "n": v["n"],
                        "dominant": v["dominant"], "top_frac": next(iter(v["distribution"].values()))["frac"] if v["distribution"] else 0.0,
                        "evidence": v["evidence"], "confidence": v["confidence"]}
                (proven if v["proven"] else inconclusive).append(item)
        proven.sort(key=lambda d: (-d["confidence"], d["dimension"], d["context"]))
        inconclusive.sort(key=lambda d: (-d["n"], d["dimension"], d["context"]))
        return {"proven": proven, "inconclusive": inconclusive}

    def summary(self, player, platform) -> dict:
        a = self._get(player, platform)
        if not a:
            return {"player": str(player), "platform": str(platform), "n": 0}
        return {"player": a["player"], "platform": a["platform"], "n": a["n"],
                "lines": len(a["by_line"]), "positions": sorted(a["by_position"]),
                "patterns": self.patterns(player, platform)}
