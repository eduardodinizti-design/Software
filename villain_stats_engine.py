"""MOTOR ESTATÍSTICO de inteligência de adversários — Fase 2 (2.3). SOMBRA/OFFLINE.

Integra, SEM duplicar armazenamento/captura, três fontes já existentes:
  • `field_stats.Field` / `_P`  -> frequências de ação com num/den/oportunidades CRUS
    (vpip, pfr, 3bet, fold-to-3bet, cbet, fold-to-cbet, steal, limp, limp-reraise, AF);
  • `showdown_aggregator` / `villain_profile` -> showdowns por linha/posição/sizing,
    tendências, tags e VALIDADE (recência);
  • `exploit_db` (opcional) -> category/tags já computados.

Produz um OBJETO ESTATÍSTICO por (jogador, plataforma) com: estatísticas observadas
(num/den/oportunidades + IC de Wilson + encolhimento p/ amostra pequena), tendências
sustentadas, hipóteses preliminares, evidências usadas, confiança + tamanho de amostra,
última atualização e dados insuficientes/inconsistentes.

Honestidade estatística (regra): showdown != range completo; correlação != causa; toda
frequência carrega num/den/oportunidades; amostra fina encolhe p/ o prior e é marcada.

Invariantes: NÃO importa/chama advisor nem commit_authority; NÃO conecta ao RoomRouter
nem à captura; NÃO decide; NÃO altera Stable/estratégia-base/anti-colisão/Fase 1.
"""
from __future__ import annotations

import math

import villain_profile as VP

# Limiares de amostra p/ FREQUÊNCIAS de ação (denominadores maiores que showdowns).
MIN_FREQ_HIP = 15       # abaixo: insuficiente
MIN_FREQ_EV = 50        # a partir: evidência
PRIOR_K = 30.0          # força do encolhimento (pseudo-oportunidades no prior)
_Z = 1.96               # IC 95%
_DEVIATION = 0.10       # desvio do prior p/ chamar de "tendência sustentada"

# Priors populacionais padrão (fração) — usados quando o campo é pequeno demais p/ estimar.
_DEFAULT_PRIORS = {
    "vpip": 0.24, "pfr": 0.18, "threebet": 0.08, "fold3bet": 0.55,
    "cbet": 0.55, "foldcbet": 0.45, "steal": 0.35, "limp": 0.08, "limp_reraise": 0.02,
}
# (made, opp) extraídos do acumulador cru _P de field_stats:
_STAT_SPEC = {
    "vpip": ("vpip", "hands"), "pfr": ("pfr", "hands"),
    "threebet": ("threebet", "faced_raise"),
    "fold3bet": ("fold3bet_made", "fold3bet_opp"),
    "cbet": ("cbet_made", "cbet_opp"), "foldcbet": ("foldcbet_made", "foldcbet_opp"),
    "steal": ("steal_att", "steal_opp"), "limp": ("limp_made", "hands"),
    "limp_reraise": ("limp_reraise_made", "limp_reraise_opp"),
}


def wilson_interval(made, opp, z=_Z):
    if not opp or opp <= 0:
        return [None, None]
    phat = min(1.0, max(0.0, made / opp))   # clampa: dados inconsistentes (made>opp) não quebram
    denom = 1.0 + z * z / opp
    center = (phat + z * z / (2 * opp)) / denom
    var = max(0.0, phat * (1 - phat) / opp + z * z / (4 * opp * opp))
    half = (z * math.sqrt(var)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def shrink(made, opp, prior, k=PRIOR_K):
    """Encolhimento empírico-Bayes: puxa a estimativa p/ o prior quando a amostra é fina."""
    return (made + k * prior) / (opp + k) if (opp + k) > 0 else prior


def freq_evidence(opp):
    if opp >= MIN_FREQ_EV:
        return "EVIDENCIA"
    if opp >= MIN_FREQ_HIP:
        return "HIPOTESE"
    return "INSUFICIENTE"


def build_stat(made, opp, prior):
    made = int(made or 0)
    opp = int(opp or 0)
    freq = (made / opp) if opp else None
    return {
        "num": made, "den": opp, "opportunities": opp,
        "freq": None if freq is None else round(freq, 4),
        "pct": None if freq is None else round(100 * freq, 2),
        "ci95": wilson_interval(made, opp),
        "shrunk": round(shrink(made, opp, prior), 4),
        "prior": round(prior, 4),
        "evidence": freq_evidence(opp),
        "confidence": round(min(1.0, opp / MIN_FREQ_EV), 3),
    }


def _raw(p, attr):
    return int(getattr(p, attr, 0) or 0)


class VillainStatsEngine:
    def __init__(self, *, field=None, showdown_store=None, exploit_db=None, now=None, priors=None):
        self.field = field
        self.exploit_db = exploit_db or {}
        self.book = VP.VillainProfileBook.from_store(showdown_store or {"players": {}}, now=now)
        self.priors = self._population_priors(priors)

    # ---------- priors populacionais (encolhimento) ----------
    def _population_priors(self, override):
        priors = dict(_DEFAULT_PRIORS)
        if override:
            priors.update(override)
        players = getattr(self.field, "players", None)
        if not players:
            return priors
        for stat, (mkey, okey) in _STAT_SPEC.items():
            tot_made = sum(_raw(p, mkey) for p in players.values())
            tot_opp = sum(_raw(p, okey) for p in players.values())
            if tot_opp >= PRIOR_K:            # campo grande o bastante p/ estimar
                priors[stat] = tot_made / tot_opp
        return priors

    # ---------- inconsistências cruas ----------
    @staticmethod
    def _inconsistencies(p):
        bad = []
        pairs = [("pfr", "vpip"), ("threebet", "faced_raise"), ("cbet_made", "cbet_opp"),
                 ("foldcbet_made", "foldcbet_opp"), ("steal_att", "steal_opp"),
                 ("fold3bet_made", "fold3bet_opp"), ("limp_reraise_made", "limp_reraise_opp")]
        for a, b in pairs:
            if _raw(p, a) > _raw(p, b):
                bad.append(f"{a}>{b}")
        return bad

    # ---------- objeto estatístico por jogador ----------
    def model(self, player, platform) -> dict:
        player, platform = str(player), str(platform)
        prof = self.book.profile(player, platform)
        prof_dict = prof.to_dict() if prof else None
        p = (getattr(self.field, "players", {}) or {}).get(player)

        observed, insufficient = {}, []
        evidence_used = []
        if p is not None:
            evidence_used.append("field_stats(action_freqs)")
            for stat, (mkey, okey) in _STAT_SPEC.items():
                st = build_stat(_raw(p, mkey), _raw(p, okey), self.priors[stat])
                observed[stat] = st
                if st["evidence"] == "INSUFICIENTE":
                    insufficient.append(stat)
            # F-9: lê post_aggr/post_call via _raw (getattr defensivo) — um `p` sem esses
            # atributos não quebra o modelo (antes acessava p.post_aggr/p.post_call diretos).
            _pa, _pc = _raw(p, "post_aggr"), _raw(p, "post_call")
            observed["af"] = {"value": round((_pa / _pc), 3) if _pc
                              else (float(_pa) if _pa else None),
                              "post_aggr": _pa, "post_call": _pc}
            inconsistencies = self._inconsistencies(p)
            hands = _raw(p, "hands")
        else:
            inconsistencies = []
            hands = 0
            insufficient.append("action_freqs:field_ausente")

        # segmentações NÃO disponíveis nas fontes atuais (honesto, não inventa)
        unavailable = ["open_by_position", "cbet_turn", "cbet_river",
                       "fold_call_raise_vs_sizing", "freq_by_board_texture", "timing_tells"]

        showdown = {}
        if prof_dict is not None:
            evidence_used += ["showdown_aggregator(holdings)", "villain_profile(tendencies/tags)"]
            if self.exploit_db.get(player):
                evidence_used.append("exploit_db(tags/category)")
            showdown = {
                "by_line": prof_dict["by_line"], "by_position": prof_dict["by_position"],
                "by_sizing": prof_dict["by_sizing"], "tags": prof_dict["tags"],
                "showdowns": prof_dict["observations_count"],
            }

        tendencies = self._tendencies(observed, prof)
        hypotheses = self._hypotheses(observed, prof, unavailable)
        n_showdown = prof_dict["observations_count"] if prof_dict else 0
        conf = round(max((observed.get("vpip", {}).get("confidence", 0.0)),
                         VP.AGG.confidence(n_showdown)), 3)
        return {
            "identity": {"player": player, "platform": platform},
            "sample": {"hands": hands, "showdowns": n_showdown,
                       "opportunities": {k: observed[k]["den"] for k in observed if k != "af"}},
            "observed_stats": observed,
            "showdown_evidence": showdown,
            "category": (self.exploit_db.get(player) or {}).get("category"),
            "tags": (prof_dict or {}).get("tags", []),
            "tendencies": tendencies,
            "hypotheses": hypotheses,
            "evidence_used": evidence_used,
            "confidence": conf,
            "sample_size": {"action_hands": hands, "showdowns": n_showdown},
            "last_update": (prof_dict or {}).get("last_seen"),
            "validity": (prof_dict or {}).get("validity", "UNKNOWN"),
            "insufficient": sorted(set(insufficient)),
            "unavailable_segmentations": unavailable,
            "inconsistencies": inconsistencies,
            "notes": ["showdown != range completo", "correlacao != causa"],
        }

    def _tendencies(self, observed, prof):
        """Sustentadas: freq com EVIDÊNCIA que se afasta do prior; + tendências de showdown."""
        out = []
        for stat, st in observed.items():
            if stat == "af" or st["evidence"] != "EVIDENCIA" or st["freq"] is None:
                continue
            if abs(st["shrunk"] - st["prior"]) >= _DEVIATION:
                out.append({"kind": "action_freq", "stat": stat, "shrunk": st["shrunk"],
                            "prior": st["prior"], "ci95": st["ci95"], "n": st["den"],
                            "evidence": "EVIDENCIA"})
        if prof:
            out += [dict(t, kind="showdown") for t in prof.tendencies()]
        return out

    def _hypotheses(self, observed, prof, unavailable):
        """Preliminares: freq com amostra fraca (HIPOTESE) + inconclusivos do perfil +
        segmentações ainda indisponíveis (a instrumentar em 2.4/2.5)."""
        out = []
        for stat, st in observed.items():
            if stat != "af" and st["evidence"] == "HIPOTESE":
                out.append({"kind": "action_freq_weak", "stat": stat, "shrunk": st["shrunk"],
                            "n": st["den"], "evidence": "HIPOTESE"})
        if prof:
            out += [dict(h, kind=h.get("kind", "showdown_inconclusive")) for h in prof.hypotheses()]
        out += [{"kind": "unavailable_segmentation", "what": u} for u in unavailable]
        return out

    def players(self):
        """Chaves (jogador, plataforma) COM showdown registrado (de VillainProfileBook.keys()).

        F-11: a docstring antiga prometia UNIÃO showdown + jogadores do field (plataforma NA),
        mas o retorno sempre foi só os showdowns. Docstring corrigida p/ refletir o comportamento
        real (correção mínima e segura, sem mudar comportamento). A união field∪showdown é uma
        OPÇÃO sinalizada p/ decisão (não aplicada aqui): o field é indexado só por NOME, sem
        plataforma, então a união produziria chaves (nome, "NA") de forma heterogênea às chaves
        (jogador, plataforma) dos showdowns — mudança de contrato a decidir, não feita sem ordem.
        Sem consumidores atuais no código.
        """
        return sorted(set(self.book.keys()))
