"""PERFIL individual de adversário — Fase 2 (2.2). SOMBRA/OFFLINE.

Reúne, por (jogador, PLATAFORMA), o que o Henrique observou: histórico, showdowns,
posição/contexto, sequências/sizings e tendências — SEM duplicar o observer/aggregator
(reaproveita `showdown_aggregator`). Separa, de forma explícita:
  • FATOS        — ações realizadas e cartas efetivamente reveladas (verdade observada).
  • TENDÊNCIAS   — padrões recorrentes COM evidência de amostra.
  • HIPÓTESES    — características possíveis ainda NÃO confirmadas (a testar na 2.5).
  • CONFIANÇA    — qualidade da evidência (por amostra).
  • VALIDADE     — informação envelhece: STALE após 90 dias sem observação.
Showdown != range completo: o perfil nunca trata as mãos mostradas como o range do vilão.

Invariantes: não importa/chama advisor nem commit_authority; não conecta ao RoomRouter
nem à captura; não decide nada; não altera Stable/estratégia-base. Serializa (to_dict)
para as camadas 2.3 (motor estatístico) e 2.5 (contra-estratégia).
"""
from __future__ import annotations

from datetime import datetime, timezone

import showdown_aggregator as AGG

STALE_DAYS = 90

# Taxonomia multidimensional de tags (suporte; atribuição SÓ com evidência+confiança).
TAG_DIMENSIONS = {
    "player_type": ["RECREATIONAL", "REGULAR"],
    "aggression": ["AGGRESSIVE", "PASSIVE", "BALANCED"],
    "range_width": ["LOOSE", "TIGHT"],
    "exploit": ["STATION", "OVERFOLDER", "OVERBLUFFER", "VALUE_HEAVY"],
    "behavioral": ["BOT_SUSPECT"],       # indicador comportamental em sombra
    "identity": ["NVT"],                 # só com identificação confiável
}
_ALL_TAGS = {t for v in TAG_DIMENSIONS.values() for t in v}

# Rótulos "fortes" (p/ VALUE_HEAVY vs OVERBLUFFER a partir de showdowns agressivos).
_STRONG = ({r + r for r in "AKQJT9"} |            # pares 99+
           {"AKs", "AKo", "AQs", "AQo", "AJs", "KQs"})


def _is_strong(label: str) -> bool:
    return label in _STRONG


def _parse_ts(iso):
    if not isinstance(iso, str):
        return None
    try:
        dt = datetime.fromisoformat(iso)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _validity(last_seen_iso, now):
    dt = _parse_ts(last_seen_iso)
    if dt is None:
        return "UNKNOWN", None
    age = (now - dt).days
    return ("STALE" if age > STALE_DAYS else "FRESH"), age


class VillainProfile:
    """Perfil de um (jogador, plataforma). Construído a partir das visões do aggregator."""

    def __init__(self, player, platform, agg_view, *, now=None):
        self.player = str(player)
        self.platform = str(platform)
        self._v = agg_view or {}
        now = now or datetime.now(timezone.utc)
        obs = self._v.get("observations", [])
        self.n = len(obs)
        self.last_seen = max((o.get("ts") for o in obs if o.get("ts")), default=None)
        self.validity, self.age_days = _validity(self.last_seen, now)
        self.fresh_n = sum(1 for o in obs
                           if (_parse_ts(o.get("ts")) and (now - _parse_ts(o.get("ts"))).days <= STALE_DAYS))
        self.tags = self._derive_tags()

    # ---------- FATOS ----------
    def facts(self) -> list[dict]:
        """Cartas REALMENTE reveladas + a linha/posição daquela mão. Verdade observada."""
        return list(self._v.get("observations", []))

    # ---------- TENDÊNCIAS / HIPÓTESES ----------
    def tendencies(self) -> list[dict]:
        """Padrões COM evidência (amostra suficiente + concentração)."""
        return AGG_patterns(self._v)["proven"] if self._v else []

    def hypotheses(self) -> list[dict]:
        """Padrões ainda inconclusivos (hipótese/amostra fina) + dimensões de tag sem
        evidência — o material que a 2.5 vai querer testar."""
        inconc = AGG_patterns(self._v)["inconclusive"] if self._v else []
        missing = [{"kind": "tag_dimension", "dimension": d, "status": "A_TESTAR"}
                   for d in TAG_DIMENSIONS if not any(t["dimension"] == d for t in self.tags)]
        return inconc + missing

    # ---------- TAGS (só com evidência) ----------
    def _derive_tags(self) -> list[dict]:
        tags = []
        by_sizing = self._v.get("by_sizing", {})
        for ctx, view in by_sizing.items():
            # ctx = street:action:bucket — interessa agressão grande
            if view["evidence"] != "EVIDENCIA" or not view.get("proven"):
                continue
            _, action, bucket = (ctx.split(":") + ["", ""])[:3]
            if bucket not in ("big", "huge", "allin"):
                continue
            dom = view.get("dominant")
            if dom is None:
                continue
            tag = "VALUE_HEAVY" if _is_strong(dom) else "OVERBLUFFER"
            tags.append(dict(tag=tag, dimension="exploit", status="ASSIGNED",
                             evidence=view["evidence"], confidence=view["confidence"],
                             basis=f"{ctx}->{dom}"))
        # dedup por (tag, basis) mantendo maior confiança
        uniq = {}
        for t in tags:
            k = (t["tag"], t["basis"])
            if k not in uniq or t["confidence"] > uniq[k]["confidence"]:
                uniq[k] = t
        return sorted(uniq.values(), key=lambda t: (-t["confidence"], t["tag"]))

    def set_tag(self, tag, *, evidence, confidence, basis) -> bool:
        """Atribuição EXTERNA (ex.: NVT por identificação confiável; BOT_SUSPECT por
        sinal comportamental). Recusa SEM evidência+confiança registradas."""
        if tag not in _ALL_TAGS:
            raise ValueError(f"tag desconhecida: {tag}")
        if evidence not in ("EVIDENCIA", "HIPOTESE") or not isinstance(confidence, (int, float)):
            return False
        dim = next(d for d, v in TAG_DIMENSIONS.items() if tag in v)
        self.tags = [t for t in self.tags if t["tag"] != tag]
        self.tags.append(dict(tag=tag, dimension=dim, status="ASSIGNED",
                              evidence=evidence, confidence=float(confidence), basis=str(basis)))
        return True

    # ---------- serialização p/ 2.3 / 2.5 ----------
    def to_dict(self) -> dict:
        return {
            "identity": {"player": self.player, "platform": self.platform},
            "observations_count": self.n, "opportunities_showdown": self.n,
            "fresh_observations": self.fresh_n,
            "last_seen": self.last_seen, "age_days": self.age_days, "validity": self.validity,
            "confidence": AGG.confidence(self.n),
            "facts": self.facts(),
            "tendencies": self.tendencies(),
            "hypotheses": self.hypotheses(),
            "tags": self.tags,
            "by_line": self._v.get("by_line", {}),
            "by_position": self._v.get("by_position", {}),
            "by_sizing": self._v.get("by_sizing", {}),
            "note": "showdown != range completo; tendências/hipóteses não são o range do vilão",
        }


def AGG_patterns(view) -> dict:
    """patterns() do aggregator calculado sobre UMA visão (player, platform) já materializada."""
    proven, inconclusive = [], []
    for dim, views in (("line", view.get("by_line", {})),
                       ("position", view.get("by_position", {})),
                       ("sizing", view.get("by_sizing", {}))):
        for ctx, v in views.items():
            top = next(iter(v["distribution"].values()))["frac"] if v.get("distribution") else 0.0
            item = {"dimension": dim, "context": ctx, "n": v["n"], "dominant": v.get("dominant"),
                    "top_frac": top, "evidence": v["evidence"], "confidence": v["confidence"]}
            (proven if v.get("proven") else inconclusive).append(item)
    proven.sort(key=lambda d: (-d["confidence"], d["dimension"], d["context"]))
    inconclusive.sort(key=lambda d: (-d["n"], d["dimension"], d["context"]))
    return {"proven": proven, "inconclusive": inconclusive}


class VillainProfileBook:
    """Carrega o showdown_knowledge.json, agrega (reusando o aggregator) e entrega perfis."""

    def __init__(self, aggregator: AGG.ShowdownAggregator, *, now=None):
        self.agg = aggregator
        self.agg.aggregate()
        self.now = now or datetime.now(timezone.utc)

    @classmethod
    def from_file(cls, path, *, now=None) -> "VillainProfileBook":
        return cls(AGG.ShowdownAggregator.from_file(path), now=now)

    @classmethod
    def from_store(cls, store, *, now=None) -> "VillainProfileBook":
        return cls(AGG.ShowdownAggregator(store), now=now)

    def keys(self) -> list[tuple]:
        return self.agg.players()

    def profile(self, player, platform) -> VillainProfile | None:
        view = self.agg._get(player, platform)
        if view is None:
            return None
        return VillainProfile(player, platform, view, now=self.now)

    # ---------- CONSULTAS (item 4) ----------
    def what_we_know(self, player, platform) -> dict:
        p = self.profile(player, platform)
        if p is None:
            return {"identity": {"player": str(player), "platform": str(platform)},
                    "observations_count": 0, "validity": "UNKNOWN"}
        d = p.to_dict()
        return {k: d[k] for k in ("identity", "observations_count", "fresh_observations",
                                  "last_seen", "validity", "confidence", "tags")}

    def lines(self, player, platform) -> dict:
        p = self.profile(player, platform)
        return p._v.get("by_line", {}) if p else {}

    def holdings_in(self, player, platform, dimension, context) -> dict:
        p = self.profile(player, platform)
        if not p:
            return {}
        return {"line": p._v.get("by_line", {}), "position": p._v.get("by_position", {}),
                "sizing": p._v.get("by_sizing", {})}.get(dimension, {}).get(context, {})

    def supported_tendencies(self, player, platform) -> list[dict]:
        p = self.profile(player, platform)
        return p.tendencies() if p else []

    def open_hypotheses(self, player, platform) -> list[dict]:
        p = self.profile(player, platform)
        return p.hypotheses() if p else []

    def last_observation(self, player, platform) -> dict:
        p = self.profile(player, platform)
        if not p:
            return {"last_seen": None, "validity": "UNKNOWN", "age_days": None}
        return {"last_seen": p.last_seen, "validity": p.validity, "age_days": p.age_days}
