"""INTELIGÊNCIA / interpretação / classificação de adversários — Fase 2 (2.4). SOMBRA/OFFLINE.

Camada de INTERPRETAÇÃO sobre o motor estatístico (2.3). Reaproveita (sem duplicar):
`villain_stats_engine` (que já integra field_stats + showdown_aggregator + villain_profile
+ exploit_db). Entrega, por (jogador, plataforma):
  • SINAIS consolidados, ORDENADOS por confiabilidade — POR SINAL e POR CONTEXTO
    (sem score global que esconda diferenças entre situações);
  • CLASSIFICAÇÃO multidimensional (tags) com evidência/estatística/amostra/confiança/
    contexto/última observação/validade — nenhuma tag sem evidência+confiança;
  • VULNERABILIDADES candidatas (oportunidades explorativas) com a evidência que as sustenta
    e o que ainda falta observar;
  • CONTRA-ESTRATÉGIAS candidatas — NUNCA executadas; as PORTAS ESTATÍSTICAS da spec
    continuam governando qualquer influência experimental; tag isolada NÃO autoriza ajuste.
  • CONTRADIÇÕES entre fontes.

Invariantes: NÃO importa/chama advisor nem commit_authority; NÃO conecta ao RoomRouter nem
à captura; NÃO decide; NÃO altera Stable/estratégia-base/anti-colisão/Fase 1.
"""
from __future__ import annotations

import villain_stats_engine as ENG

# Confiabilidade por nível de evidência (componente transparente, não um score oculto).
_EVID_BASE = {"EVIDENCIA": 0.80, "HIPOTESE": 0.40, "INSUFICIENTE": 0.15}
_VALIDITY_FACTOR = {"FRESH": 1.0, "UNKNOWN": 0.7, "STALE": 0.4}

# Limiares de classificação (sobre a freq ENCOLHIDA; só ASSIGNED com EVIDENCIA).
_LOOSE, _TIGHT = 0.30, 0.18
_STATION_FOLDCBET, _OVERFOLD_FOLDCBET, _OVERFOLD_FOLD3BET = 0.35, 0.55, 0.70
# F-5 (papel deste número — NÃO alterar aqui; alinhá-lo com o alvo de counter_hypotheses é F-4,
# decisão do Eduardo): _CBET_EXCESSIVE=0.70 é o limiar de DETECÇÃO — a c-bet ENCOLHIDA
# (ponto-estimativa) precisa atingir 0.70 p/ este módulo sequer LEVANTAR a vulnerabilidade
# EXCESSIVE_CBET (ver opportunities()). É papel DISTINTO do alvo de ROBUSTEZ de
# counter_hypotheses (_VULN_SPEC["EXCESSIVE_CBET"]["target"]=0.65), que exige o LIMITE PESSIMISTA
# do IC95 >= 0.65 p/ liberar o teste de sombra. Detecção (ponto, 0.70) e robustez (IC inferior,
# 0.65) medem coisas diferentes e podem legitimamente divergir — não são o mesmo número.
_CBET_EXCESSIVE = 0.70
_STEAL_HIGH = 0.45
_AF_AGG, _AF_PASS = 2.5, 1.0
_MIN_POSTFLOP_ACTIONS = 20   # piso de ações pós-flop (post_call+post_aggr) p/ o AF ser EVIDENCIA

GOVERNANCE = ("As portas estatisticas da spec continuam governando qualquer influencia "
              "experimental em sombra; tags/classificacoes isoladas NAO autorizam ajuste.")


def _reliability(evidence, opp, ci, validity):
    """Confiabilidade 0..1 de UM sinal, com componentes visíveis (sem agregação oculta)."""
    base = _EVID_BASE.get(evidence, 0.15)
    width = (ci[1] - ci[0]) if (ci and ci[0] is not None and ci[1] is not None) else 1.0
    tight = max(0.0, 1.0 - width)
    vol = min(1.0, (opp or 0) / ENG.MIN_FREQ_EV)
    rec = _VALIDITY_FACTOR.get(validity, 0.7)
    score = round((0.5 * base + 0.3 * tight + 0.2 * vol) * rec, 4)
    return {"score": score, "evidence": evidence, "ci_width": round(width, 4),
            "opportunities": opp, "recency_factor": rec}


class VillainIntel:
    def __init__(self, engine: ENG.VillainStatsEngine):
        self.engine = engine

    # ---------- SINAIS consolidados e ordenados ----------
    def signals(self, model) -> list[dict]:
        out = []
        validity = model.get("validity", "UNKNOWN")
        for stat, st in (model.get("observed_stats") or {}).items():
            if stat == "af" or st.get("den", 0) <= 0:
                continue
            rel = _reliability(st["evidence"], st["den"], st.get("ci95"), validity)
            out.append({"signal": stat, "scope": "general", "value": st["shrunk"],
                        "freq": st["freq"], "ci95": st["ci95"], "n": st["den"],
                        "evidence": st["evidence"], "reliability": rel})
        se = model.get("showdown_evidence") or {}
        for dim in ("by_line", "by_position", "by_sizing"):
            for ctx, view in (se.get(dim) or {}).items():
                rel = _reliability(view["evidence"], view["n"], None, validity)
                out.append({"signal": f"showdown:{dim[3:]}:{ctx}", "scope": "situational",
                            "context": {dim[3:]: ctx}, "dominant": view.get("dominant"),
                            "n": view["n"], "evidence": view["evidence"], "reliability": rel})
        out.sort(key=lambda s: -s["reliability"]["score"])
        return out

    # ---------- CLASSIFICAÇÃO multidimensional ----------
    def _mk_tag(self, tag, dim, stats_used, model, context, extra_conf=None):
        obs = model.get("observed_stats") or {}
        # amostra/oportunidades/confiança a partir das estatísticas usadas (af não é freq)
        opps = [obs[s]["den"] for s in stats_used if s in obs and "den" in obs[s]]
        confs = [obs[s]["confidence"] for s in stats_used if s in obs and "confidence" in obs[s]]
        if extra_conf is not None:
            confs.append(extra_conf)
        return {"tag": tag, "dimension": dim, "status": "ASSIGNED",
                "evidence": "EVIDENCIA", "stats_used": stats_used,
                "opportunities": min(opps) if opps else 0,
                "confidence": round(min(confs), 3) if confs else 0.0,
                "context": context, "last_observation": model.get("last_update"),
                "validity": model.get("validity", "UNKNOWN")}

    @staticmethod
    def _ev(st):
        return bool(st) and st.get("evidence") == "EVIDENCIA"

    def classify(self, model) -> dict:
        obs = model.get("observed_stats") or {}
        vpip, pfr = obs.get("vpip"), obs.get("pfr")
        af = obs.get("af") or {}
        foldcbet, fold3bet, cbet, steal = (obs.get("foldcbet"), obs.get("fold3bet"),
                                           obs.get("cbet"), obs.get("steal"))
        assigned, hypotheses = [], []

        def add(cond_ev, tag, dim, stats_used, context, extra=None):
            if cond_ev:
                assigned.append(self._mk_tag(tag, dim, stats_used, model, context, extra))
            else:
                hypotheses.append({"tag": tag, "dimension": dim, "status": "HIPOTESE",
                                   "reason": "amostra/evidencia insuficiente", "stats_used": stats_used})

        # range_width
        if self._ev(vpip):
            if vpip["shrunk"] >= _LOOSE:
                add(True, "LOOSE", "range_width", ["vpip"], "geral")
            elif vpip["shrunk"] <= _TIGHT:
                add(True, "TIGHT", "range_width", ["vpip"], "geral")
        else:
            add(False, "LOOSE/TIGHT", "range_width", ["vpip"], "geral")
        # aggression
        afv = af.get("value")
        _post_actions = af.get("post_call", 0) + af.get("post_aggr", 0)
        if isinstance(afv, (int, float)) and _post_actions >= _MIN_POSTFLOP_ACTIONS:
            if afv >= _AF_AGG:
                add(True, "AGGRESSIVE", "aggression", ["af"], "pos-flop", extra=min(1.0, afv / 4))
            elif afv < _AF_PASS:
                add(True, "PASSIVE", "aggression", ["af"], "pos-flop", extra=0.6)
            else:
                add(True, "BALANCED", "aggression", ["af"], "pos-flop", extra=0.5)
        else:
            hypotheses.append({"tag": "AGGRESSIVE/PASSIVE/BALANCED", "dimension": "aggression",
                               "status": "HIPOTESE", "reason": "poucas acoes pos-flop"})
        # player_type (loose-passivo ~ recreacional; tight/balanced ~ regular).
        # F-6: a classificação depende do AF (afv); aplica o MESMO piso de ações pós-flop da
        # dimensão aggression (reusa _MIN_POSTFLOP_ACTIONS — número existente, não novo). Sem o
        # piso o AF não é evidência; como _mk_tag carimba EVIDENCIA incondicionalmente, assinar
        # player_type sem o piso estamparia EVIDENCIA indevida -> aqui vira HIPOTESE, igual a
        # aggression.
        if self._ev(vpip) and isinstance(afv, (int, float)) and _post_actions >= _MIN_POSTFLOP_ACTIONS:
            loose_passive = vpip["shrunk"] >= _LOOSE and afv < _AF_PASS
            add(True, "RECREATIONAL" if loose_passive else "REGULAR", "player_type",
                ["vpip", "af"], "geral")
        elif self._ev(vpip) and isinstance(afv, (int, float)):
            hypotheses.append({"tag": "RECREATIONAL/REGULAR", "dimension": "player_type",
                               "status": "HIPOTESE", "reason": "poucas acoes pos-flop p/ AF"})
        # exploit: station / overfolder
        if self._ev(foldcbet):
            if foldcbet["shrunk"] <= _STATION_FOLDCBET:
                add(True, "STATION", "exploit", ["foldcbet"], "vs c-bet")
            elif foldcbet["shrunk"] >= _OVERFOLD_FOLDCBET:
                add(True, "OVERFOLDER", "exploit", ["foldcbet"], "vs c-bet")
        if self._ev(fold3bet) and fold3bet["shrunk"] >= _OVERFOLD_FOLD3BET:
            add(True, "OVERFOLDER", "exploit", ["fold3bet"], "vs 3-bet")
        # VALUE_HEAVY / OVERBLUFFER herdados do perfil (showdown agressivo) — já com evidência
        for t in model.get("tags", []):
            if t.get("tag") in ("VALUE_HEAVY", "OVERBLUFFER") and t.get("status") == "ASSIGNED":
                assigned.append({**t, "dimension": "exploit", "context": t.get("basis"),
                                 "last_observation": model.get("last_update"),
                                 "validity": model.get("validity", "UNKNOWN"),
                                 "stats_used": ["showdown_sizing"],
                                 "opportunities": model.get("sample_size", {}).get("showdowns", 0)})
        # BOT_SUSPECT: indicador comportamental (limp-reraise tell) — só com evidência
        lr = obs.get("limp_reraise")
        if self._ev(lr) and lr["shrunk"] >= 0.15:
            assigned.append(self._mk_tag("BOT_SUSPECT", "behavioral", ["limp_reraise"],
                                         model, "limp-reraise tell"))
        else:
            hypotheses.append({"tag": "BOT_SUSPECT", "dimension": "behavioral",
                               "status": "HIPOTESE", "reason": "sem evidencia de tell"})
        return {"assigned": assigned, "hypotheses": hypotheses}

    # ---------- VULNERABILIDADES / CONTRA-ESTRATÉGIAS candidatas ----------
    def opportunities(self, model) -> dict:
        obs = model.get("observed_stats") or {}
        vulns, counters, needs = [], [], []

        def vuln(vid, desc, stats_used, counter_idea, context):
            ev = [{"stat": s, "shrunk": obs[s]["shrunk"], "n": obs[s]["den"],
                   "ci95": obs[s]["ci95"]} for s in stats_used if s in obs]
            vulns.append({"id": vid, "description": desc, "evidence": ev,
                          "context": context, "confidence": min((obs[s]["confidence"]
                          for s in stats_used if s in obs), default=0.0)})
            counters.append({"id": vid, "idea": counter_idea, "requires_statistical_gate": True,
                             "authorized_by_tags_alone": False, "evidence_refs": stats_used})

        cbet, foldcbet, fold3bet, steal = (obs.get("cbet"), obs.get("foldcbet"),
                                           obs.get("fold3bet"), obs.get("steal"))
        if self._ev(cbet) and cbet["shrunk"] >= _CBET_EXCESSIVE:
            vuln("EXCESSIVE_CBET", "c-bet de flop excessiva", ["cbet"],
                 "flutuar/check-raise mais vs c-bet (gated)", "flop vs c-bet")
            needs.append("cbet por turn/river e por textura (indisponivel)")
        if self._ev(foldcbet) and foldcbet["shrunk"] >= _OVERFOLD_FOLDCBET:
            vuln("OVERFOLD_VS_CBET", "abandona demais vs c-bet", ["foldcbet"],
                 "aumentar c-bet/barrel como blefe (gated)", "vs c-bet")
        if self._ev(foldcbet) and foldcbet["shrunk"] <= _STATION_FOLDCBET:
            vuln("CALLS_TOO_MUCH", "paga demais vs c-bet (station)", ["foldcbet"],
                 "apostar valor mais fino, blefar menos (gated)", "vs c-bet")
        if self._ev(fold3bet) and fold3bet["shrunk"] >= _OVERFOLD_FOLD3BET:
            vuln("OVERFOLD_VS_3BET", "folda demais vs 3-bet", ["fold3bet"],
                 "3-betar mais leve como blefe (gated)", "vs 3-bet")
        if self._ev(steal) and steal["shrunk"] >= _STEAL_HIGH:
            vuln("WIDE_STEAL", "rouba blinds com range larga (blind war)", ["steal"],
                 "defender/3-betar mais vs steal (gated)", "blind war")
        # big sizing ~ range mais forte (do perfil VALUE_HEAVY)
        if any(t.get("tag") == "VALUE_HEAVY" for t in model.get("tags", [])):
            vulns.append({"id": "BIG_SIZING_STRONG",
                          "description": "sizings grandes com range aparentemente mais forte",
                          "evidence": [t for t in model.get("tags", []) if t.get("tag") == "VALUE_HEAVY"],
                          "context": "vs sizing grande", "confidence": 0.6})
            counters.append({"id": "BIG_SIZING_STRONG", "idea": "foldar mais vs sizing grande (gated)",
                             "requires_statistical_gate": True, "authorized_by_tags_alone": False,
                             "evidence_refs": ["showdown_sizing"]})
            needs.append("confirmar com amostra maior de showdowns por sizing")
        if any(t.get("tag") == "BOT_SUSPECT" for t in self.classify(model)["assigned"]):
            vulns.append({"id": "BOT_SUSPECT", "description": "comportamento potencialmente automatizado",
                          "evidence": [{"stat": "limp_reraise"}], "context": "sombra/flag", "confidence": 0.4})
            needs.append("timing tells (indisponivel) p/ confirmar automacao")
        return {"candidate_vulnerabilities": vulns, "candidate_counter_strategies": counters,
                "needs_observation": needs}

    # ---------- CONTRADIÇÕES entre fontes ----------
    def contradictions(self, model) -> list[dict]:
        out = list({"source": "engine", "issue": i} for i in model.get("inconsistencies", []))
        obs = model.get("observed_stats") or {}
        tags_edb = [t.lower() for t in ((self.engine.exploit_db.get(
            model["identity"]["player"]) or {}).get("tags") or [])]
        cat_edb = ((self.engine.exploit_db.get(model["identity"]["player"]) or {}).get("category") or "").lower()
        foldcbet = obs.get("foldcbet")
        if "station" in " ".join(tags_edb) and self._ev(foldcbet) and foldcbet["shrunk"] >= _OVERFOLD_FOLDCBET:
            out.append({"source": "exploit_db<>stats",
                        "issue": "exploit_db diz 'station' mas fold-to-cbet alto"})
        vpip = obs.get("vpip")
        if cat_edb in ("nit", "tag-nit") and self._ev(vpip) and vpip["shrunk"] >= _LOOSE:
            out.append({"source": "exploit_db<>stats",
                        "issue": f"categoria '{cat_edb}' mas VPIP encolhido {vpip['shrunk']}"})
        assigned = {t["tag"] for t in self.classify(model)["assigned"]}
        if "VALUE_HEAVY" in assigned and "OVERBLUFFER" in assigned:
            out.append({"source": "classificacao", "issue": "VALUE_HEAVY e OVERBLUFFER ao mesmo tempo"})
        return out

    # ---------- SAÍDA consolidada p/ 2.5 ----------
    def interpret(self, player, platform) -> dict:
        model = self.engine.model(player, platform)
        sigs = self.signals(model)
        cls = self.classify(model)
        opp = self.opportunities(model)
        return {
            "identity": model["identity"],
            "consolidated_profile": {
                "category": model.get("category"), "validity": model.get("validity"),
                "last_update": model.get("last_update"), "confidence": model.get("confidence"),
                "sample_size": model.get("sample_size")},
            "top_signals": sigs[:10],
            "all_signals": sigs,
            "general_tendencies": [s for s in sigs if s["scope"] == "general"
                                   and s["evidence"] == "EVIDENCIA"],
            "situational_tendencies": [s for s in sigs if s["scope"] == "situational"
                                       and s["evidence"] == "EVIDENCIA"],
            "classification": cls["assigned"],
            "classification_hypotheses": cls["hypotheses"],
            "candidate_vulnerabilities": opp["candidate_vulnerabilities"],
            "candidate_counter_strategies": opp["candidate_counter_strategies"],
            "needs_observation": opp["needs_observation"],
            "unconfirmed_hypotheses": model.get("hypotheses", []),
            "insufficient_data": model.get("insufficient", []),
            "contradictions": self.contradictions(model),
            "governance": GOVERNANCE,
            "notes": model.get("notes", []),
        }
