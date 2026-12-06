"""HIPÓTESES e TESTE de contra-estratégias — Fase 2 (2.5). SOMBRA/OFFLINE.

Transforma as VULNERABILIDADES do `villain_intel` (2.4) em HIPÓTESES de contra-estratégia
TESTÁVEIS — exclusivamente em sombra. Reaproveita intel/engine/profile/aggregator; não
duplica captura/parser/estatística/armazenamento.

Ciclo: OBSERVAR → FORMULAR → DEFINIR GATE → TESTAR EM SOMBRA → MEDIR → CONFIRMAR/REJEITAR.
Rejeitadas ficam no histórico (com motivo); hipóteses envelhecem por recência.

Regras de rigor:
  • GATE por tipo de hipótese: usa OPORTUNIDADES reais (denominador do stat), IC, recência e
    contexto — NUNCA o nº de mãos como substituto de oportunidades.
  • Não libera por tag/showdown isolado; exige robustez (limite PESSIMISTA do IC além do alvo).
  • Não mistura posições/texturas/linhas/sizings incompatíveis (compatibilidade de contexto).
  • Dado inexistente → INSUFFICIENT_DATA/indisponível; nunca inventa métrica.
  • Teste de sombra compara LINHA-BASE × CANDIDATA nos MESMOS cenários; registra o que cada
    uma FARIA. NÃO afirma EV positivo (sem modelo/dados); separa observado/estimativa/hipótese.

Governança: não importa/chama advisor nem commit_authority; não conecta à captura; não decide;
não altera Stable/estratégia-base/anti-colisão/Fase 1. Tag isolada nunca autoriza ajuste.
"""
from __future__ import annotations

from datetime import datetime, timezone

STATUS = ("INSUFFICIENT_DATA", "CANDIDATE", "READY_FOR_SHADOW_TEST", "CONFIRMED", "REJECTED", "EXPIRED")
EXPIRE_DAYS = 90

# Especificação por vulnerabilidade: stat governante, direção do exploit, alvo acionável,
# linha-base × candidata (rótulos — NÃO executados), critério objetivo e gate.
# F-5 (NÃO alterar os números aqui; alinhá-los é F-4/decisão do Eduardo): `target` é o alvo de
# ROBUSTEZ — o LIMITE PESSIMISTA do IC95 do stat deve cruzá-lo (ver _gate), papel DISTINTO do
# limiar de DETECÇÃO de villain_intel (_CBET_EXCESSIVE=0.70 p/ EXCESSIVE_CBET, ponto-estimativa
# que levanta a vuln). Ex.: EXCESSIVE_CBET detecta em 0.70 (ponto) e exige robustez em 0.65 (IC
# inferior) — dois papéis, não o mesmo número.
_VULN_SPEC = {
    "EXCESSIVE_CBET": dict(stat="cbet", direction="high", target=0.65, context="flop_vs_cbet",
        baseline="desistir/call passivo vs c-bet", candidate="flutuar/check-raise vs c-bet",
        expected="o vilão c-beta com range larga; pressão colhe mais fold/again value",
        gate=dict(min_opportunities=50, max_ci_width=0.25, max_age_days=90),
        limitations=["c-bet só de flop; turn/river e textura indisponíveis"]),
    "OVERFOLD_VS_CBET": dict(stat="foldcbet", direction="high", target=0.55, context="flop_vs_cbet",
        baseline="dar up no turn", candidate="barrilar como blefe",
        expected="ele abandona demais vs c-bet; barris recuperam o pote",
        gate=dict(min_opportunities=50, max_ci_width=0.25, max_age_days=90),
        limitations=["fold-to-cbet agregado; sem segmentação por textura/sizing"]),
    "CALLS_TOO_MUCH": dict(stat="foldcbet", direction="low", target=0.35, context="flop_vs_cbet",
        baseline="blefar no volume normal", candidate="valor mais fino, blefar menos",
        expected="ele paga demais (station): valor fino lucra, blefe não",
        gate=dict(min_opportunities=50, max_ci_width=0.25, max_age_days=90),
        limitations=["station medido por fold-to-cbet; sem call-down por rua"]),
    "OVERFOLD_VS_3BET": dict(stat="fold3bet", direction="high", target=0.70, context="vs_3bet",
        baseline="3-betar só valor", candidate="3-betar leve como blefe",
        expected="ele folda demais vs 3-bet; blefes de 3-bet lucram fold equity",
        gate=dict(min_opportunities=40, max_ci_width=0.30, max_age_days=90),
        limitations=["fold-to-3bet agregado; sem segmentação por posição do 3bettor"]),
    "WIDE_STEAL": dict(stat="steal", direction="high", target=0.45, context="blind_war",
        baseline="foldar BB vs steal", candidate="defender/3-betar vs steal",
        expected="ele rouba com range larga; defesa/3bet captura equity",
        gate=dict(min_opportunities=40, max_ci_width=0.30, max_age_days=90),
        limitations=["steal agregado CO+BTN+SB; sem split por posição do steal"]),
}


def _parse_ts(iso):
    if not isinstance(iso, str):
        return None
    try:
        dt = datetime.fromisoformat(iso)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _age_days(iso, now):
    dt = _parse_ts(iso)
    return None if dt is None else (now - dt).days


def _gov_evidence(vuln, stat):
    ev = vuln.get("evidence")
    if isinstance(ev, list):
        return next((e for e in ev if e.get("stat") == stat), None)
    return None


class CounterHypotheses:
    """Formula, gate-eval e testa (em sombra) hipóteses a partir da saída do villain_intel."""

    def __init__(self, *, now=None):
        self.now = now or datetime.now(timezone.utc)

    # ---------- FORMULAR + GATE ----------
    def formulate(self, intel_output) -> list[dict]:
        idn = intel_output.get("identity", {})
        prof = intel_output.get("consolidated_profile", {})
        last = prof.get("last_update")
        validity = prof.get("validity", "UNKNOWN")
        contradictions = intel_output.get("contradictions", [])
        hyps = []
        for v in intel_output.get("candidate_vulnerabilities", []):
            spec = _VULN_SPEC.get(v.get("id"))
            if not spec:
                continue  # sem critério verificável definido -> não vira hipótese
            gov = _gov_evidence(v, spec["stat"])
            hyp = self._build(idn, v, spec, gov, last, validity, contradictions)
            hyps.append(hyp)
        return hyps

    def _build(self, idn, vuln, spec, gov, last, validity, contradictions):
        opp = gov.get("n") if gov else None
        ci = (gov.get("ci95") if gov else None) or [None, None]
        ci_width = (ci[1] - ci[0]) if (ci[0] is not None and ci[1] is not None) else None
        age = _age_days(last, self.now)
        contrary = [c for c in contradictions if spec["stat"] in c.get("issue", "").lower()
                    or spec["context"].split("_")[0] in c.get("issue", "").lower()]
        hyp = {
            "id": f"{idn.get('player')}:{idn.get('platform')}:{vuln.get('id')}",
            "villain": idn.get("player"), "platform": idn.get("platform"),
            "context": spec["context"], "vulnerability": vuln.get("id"),
            "counter_strategy": spec["candidate"], "baseline": spec["baseline"],
            "evidence": vuln.get("evidence"), "stats_used": [spec["stat"]],
            "opportunities": opp, "ci95": ci, "ci_width": ci_width,
            "recency": {"last_observation": last, "age_days": age, "validity": validity},
            "gate": {**spec["gate"],
                     "verification_rule": (f"IC {'low' if spec['direction']=='high' else 'high'} "
                                           f"{'>=' if spec['direction']=='high' else '<='} {spec['target']} "
                                           f"(oportunidades, não mãos)")},
            "expected_result": spec["expected"],
            "verification_criterion": self._criterion_text(spec),
            "contrary_evidence": contrary, "limitations": list(spec["limitations"]),
            "status": None, "status_reasons": [], "history": [],
            "notes": ["sem afirmação de EV; robustez estatística (IC pessimista) + aplicabilidade",
                      "tag isolada não autoriza ajuste; portas estatísticas governam"],
        }
        status, reasons = self._gate(hyp, spec)
        self._set_status(hyp, status, reasons)
        return hyp

    @staticmethod
    def _criterion_text(spec):
        rel = ">=" if spec["direction"] == "high" else "<="
        bound = "inferior" if spec["direction"] == "high" else "superior"
        return (f"CONFIRMA se o limite {bound} do IC95 de {spec['stat']} {rel} {spec['target']} "
                f"(edge robusto) E a candidata difere da linha-base em cenário(s) de contexto "
                f"'{spec['context']}'. REJEITA caso contrário.")

    def _gate(self, hyp, spec):
        opp, ci, width = hyp["opportunities"], hyp["ci95"], hyp["ci_width"]
        age = hyp["recency"]["age_days"]
        g = spec["gate"]
        if not opp:
            return "INSUFFICIENT_DATA", ["oportunidades indisponíveis (não usar nº de mãos)"]
        if opp < g["min_opportunities"]:
            return "INSUFFICIENT_DATA", [f"oportunidades {opp} < mínimo {g['min_opportunities']}"]
        reasons = []
        if width is None:
            return "INSUFFICIENT_DATA", ["IC indisponível"]
        if width > g["max_ci_width"]:
            reasons.append(f"IC amplo ({round(width,3)} > {g['max_ci_width']})")
        if age is not None and age > g["max_age_days"]:
            reasons.append(f"recência baixa ({age}d > {g['max_age_days']}d)")
        # robustez: limite PESSIMISTA do IC além do alvo
        if spec["direction"] == "high":
            robust = ci[0] is not None and ci[0] >= spec["target"]
        else:
            robust = ci[1] is not None and ci[1] <= spec["target"]
        if reasons:
            return "CANDIDATE", reasons
        if not robust:
            return "CANDIDATE", ["critério de robustez do IC não atingido no alvo"]
        return "READY_FOR_SHADOW_TEST", []

    def _set_status(self, hyp, status, reasons):
        hyp["status"] = status
        hyp["status_reasons"] = reasons
        hyp["history"].append({"status": status, "reason": "; ".join(reasons) or "ok",
                               "ts": self.now.isoformat()})

    # ---------- TESTE EM SOMBRA ----------
    def shadow_compare(self, hyp, scenarios) -> dict:
        """Compara LINHA-BASE × CANDIDATA nos MESMOS cenários compatíveis. Registra o que
        cada uma FARIA (rótulos). NÃO calcula EV. Ignora cenário de contexto incompatível."""
        rows, applicable, differ = [], 0, 0
        for sc in scenarios or []:
            compatible = sc.get("context") == hyp["context"]
            if not compatible:
                rows.append({"scenario": sc.get("id"), "applicable": False,
                             "reason": "contexto incompatível (não misturar)"})
                continue
            applicable += 1
            # F-7 (BLOQUEADOR SINALIZADO — NÃO corrigido aqui): `base != cand` compara dois
            # RÓTULOS-TEXTO fixos do _VULN_SPEC, SEMPRE distintos por construção -> `differ` só
            # conta cenários compatíveis e a "confirmação" (measure) vira gate-IC + >=1 cenário.
            # Um critério comportamental REAL exigiria um SINAL de fato por cenário (a linha
            # observada do vilão e a resposta de cada estratégia), que NÃO existe: nenhum chamador
            # popula sc["observed"] e não há schema de cenário no código; além disso o módulo é
            # sombra (não executa estratégias — proibido tocar o caminho de decisão). Implementá-lo
            # exige DECISÃO DE DESIGN (schema de cenário + gatilho por vulnerabilidade, ou novo
            # estado de ciclo) — sinalizado p/ Camille/Eduardo, não inventado. Comportamento
            # inalterado nesta entrega.
            base, cand = hyp["baseline"], hyp["counter_strategy"]
            d = base != cand
            differ += 1 if d else 0
            rows.append({"scenario": sc.get("id"), "applicable": True,
                         "baseline_would": base, "candidate_would": cand, "differs": d,
                         "observed_in_scenario": sc.get("observed"),   # fato do cenário (se houver)
                         "estimate": None, "hypothesis": hyp["expected_result"]})
        return {"hypothesis_id": hyp["id"], "scenarios": rows,
                "applicable": applicable, "differ": differ,
                "separation": {"observed": "campo observed_in_scenario (fato do cenário)",
                               "estimate": "ausente (sem modelo de EV)",
                               "hypothesis": "campo hypothesis (a afirmar/testar)"}}

    def measure(self, hyp, comparison) -> dict:
        """MEDE: CONFIRMA/REJEITA pelo critério objetivo. Sem claim de EV."""
        if hyp["status"] == "READY_FOR_SHADOW_TEST" and comparison["applicable"] >= 1 \
                and comparison["differ"] >= 1:
            self._set_status(hyp, "CONFIRMED",
                             [f"edge robusto (IC) + candidata difere em {comparison['differ']} cenário(s)"])
        elif comparison["applicable"] == 0:
            self._set_status(hyp, "REJECTED", ["nenhum cenário de contexto compatível"])
        else:
            self._set_status(hyp, "REJECTED",
                             ["gate não liberou (" + ("; ".join(hyp["status_reasons"]) or "robustez") + ")"])
        return hyp


class HypothesisBook:
    """Histórico das hipóteses — preserva rejeitadas e expira por recência."""

    def __init__(self, *, now=None):
        self.now = now or datetime.now(timezone.utc)
        self.items: dict[str, dict] = {}

    def add(self, hyp):
        self.items[hyp["id"]] = hyp
        return hyp

    def add_many(self, hyps):
        for h in hyps:
            self.add(h)

    def expire(self):
        """Hipóteses antigas perdem validade (recência). Preserva no histórico."""
        for h in self.items.values():
            if h["status"] in ("REJECTED", "EXPIRED"):
                continue
            age = _age_days(h["recency"].get("last_observation"), self.now)
            if age is not None and age > EXPIRE_DAYS:
                h["status"] = "EXPIRED"
                h["status_reasons"] = [f"expirou por recência ({age}d > {EXPIRE_DAYS}d)"]
                h["history"].append({"status": "EXPIRED", "reason": h["status_reasons"][0],
                                     "ts": self.now.isoformat()})

    def history(self):
        return list(self.items.values())

    def by_status(self, status):
        return [h for h in self.items.values() if h["status"] == status]

    def rejected_or_expired(self):
        return [h for h in self.items.values() if h["status"] in ("REJECTED", "EXPIRED")]
