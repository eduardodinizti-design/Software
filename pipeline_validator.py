"""VALIDAÇÃO INTEGRADA da linha 2.x — Fase 2 (2.6). SOMBRA/OFFLINE.

Valida consistência e confiabilidade do fluxo completo:
  Observer -> Showdown Aggregator -> Villain Profile -> Stats Engine -> Villain Intel
  -> Counter Hypotheses.

Não altera nenhum módulo da linha; apenas os EXERCITA ponta a ponta e verifica. Produz
um relatório com veredito (VALIDATED / VALIDATED_WITH_LIMITATIONS / NOT_VALIDATED),
checagens PASS/FAIL/LIMITATION, falhas por severidade e evidências de isolamento.

Invariante do próprio validador: NÃO importa advisor/commit_authority/decision_contract.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone

import counter_hypotheses as CH
import observer_showdowns as OBS
import showdown_aggregator as AGG
import villain_intel as INT
import villain_profile as VP
import villain_stats_engine as ENG

# Arquivos-fonte da linha 2.x (p/ varredura estática de isolamento).
PIPELINE_FILES = ["observer_showdowns.py", "showdown_aggregator.py", "villain_profile.py",
                  "villain_stats_engine.py", "villain_intel.py", "counter_hypotheses.py"]
FORBIDDEN_IMPORTS = ("preflop_advisor", "postflop_advisor", "commit_authority",
                     "decision_contract", "room_router", "roomrouter")
_SEV = {  # severidade por checagem reprovada
    "V1_integridade": "HIGH", "V2_consistencia": "HIGH", "V3_sem_conclusao_fraca": "CRITICAL",
    "V4_gates": "CRITICAL", "V5_conflito_ausente_stale": "MEDIUM", "V6_reprodutibilidade": "CRITICAL",
    "V7_isolamento": "CRITICAL", "V8_falhas": "HIGH",
}


def run_pipeline(store, field, exploit_db, player, platform, *, now):
    """Executa o fluxo completo a partir do store do observer + field, p/ um jogador."""
    engine = ENG.VillainStatsEngine(field=field, showdown_store=store, exploit_db=exploit_db, now=now)
    intel = INT.VillainIntel(engine)
    interp = intel.interpret(player, platform)
    hyps = CH.CounterHypotheses(now=now).formulate(interp)
    return {"model": engine.model(player, platform), "intel": interp, "hypotheses": hyps}


def _canon(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)


class PipelineValidator:
    def __init__(self, *, now=None, base_dir=None):
        self.now = now or datetime.now(timezone.utc)
        self.base_dir = base_dir or os.path.dirname(os.path.abspath(__file__))
        self.checks: list[dict] = []

    def _add(self, cid, name, ok, detail, *, limitation=False):
        status = "LIMITATION" if (ok and limitation) else ("PASS" if ok else "FAIL")
        self.checks.append({"id": cid, "name": name, "status": status, "detail": detail})
        return ok

    # ---------- V7 isolamento (estático) ----------
    def _isolation_scan(self):
        hits = {}
        for fn in PIPELINE_FILES:
            path = os.path.join(self.base_dir, fn)
            try:
                with open(path, encoding="utf-8") as fh:
                    src = fh.read()
            except FileNotFoundError:
                hits[fn] = ["<ausente>"]
                continue
            bad = [tok for tok in FORBIDDEN_IMPORTS
                   if re.search(rf"^\s*(import|from)\s+{re.escape(tok)}\b", src, re.M)]
            if bad:
                hits[fn] = bad
        return hits

    # ---------- orquestra todas as verificações ----------
    def validate(self, *, store, field, exploit_db, player, platform,
                 small_player=None, stale_store=None):
        now = self.now
        # Robustez (F-9): jogador ausente do store não pode levantar KeyError/AttributeError no
        # meio do pipeline (store["players"][player] em V1; book.profile(...).to_dict() devolve
        # None p/ ausente). Curto-circuita com veredito limpo (V1 é HIGH -> NOT_VALIDATED).
        players_store = store.get("players", {}) if isinstance(store, dict) else {}
        if player not in players_store:
            self._add("V1_integridade",
                      "Integridade entre módulos (jogador ausente do store)", False,
                      {"erro": f"jogador '{player}' ausente do store"})
            return self._report(["jogador ausente do store: pipeline não aplicável"])
        out = run_pipeline(store, field, exploit_db, player, platform, now=now)
        model, interp, hyps = out["model"], out["intel"], out["hypotheses"]
        book = VP.VillainProfileBook.from_store(store, now=now)
        prof = book.profile(player, platform).to_dict()

        # V1 — integridade de dados entre módulos
        samples = store["players"][player]["samples"]
        plat_samples = [s for s in samples if (s.get("room") or "desconhecida") == platform]
        max_ts = max((s.get("ts") for s in plat_samples if s.get("ts")), default=None)
        def _opp_ok(v):
            # toda evidência que carrega um stat deve bater com o denominador do modelo;
            # vulnerabilidade baseada só em showdown (sem stat) passa vazia.
            stat_ev = [e for e in (v.get("evidence") or []) if isinstance(e, dict) and "stat" in e]
            return all(e.get("n") == model["observed_stats"].get(e["stat"], {}).get("den") for e in stat_ev)
        opp_ok = all(_opp_ok(v) for v in interp["candidate_vulnerabilities"])
        id_ok = (model["identity"] == interp["identity"] == {"player": player, "platform": platform}
                 and all(h["villain"] == player and h["platform"] == platform for h in hyps))
        ts_ok = (prof["last_seen"] == max_ts == model["last_update"] == interp["consolidated_profile"]["last_update"]
                 and all(h["recency"]["last_observation"] == max_ts for h in hyps))
        shd_ok = model["sample"]["showdowns"] == len(plat_samples) == prof["observations_count"]
        self._add("V1_integridade", "Integridade entre módulos (identidade/plataforma/oportunidades/amostra/timestamp)",
                  id_ok and opp_ok and ts_ok and shd_ok,
                  {"identity": id_ok, "opportunities": opp_ok, "timestamps": ts_ok, "showdowns": shd_ok})

        # V2 — consistência fatos/tendências/hipóteses/classificação/contra-estratégia
        tend_ok = all(s["evidence"] == "EVIDENCIA" for s in interp["general_tendencies"])
        cls_ok = all(t.get("evidence") == "EVIDENCIA" and t.get("stats_used") for t in interp["classification"])
        vuln_ids = {v["id"] for v in interp["candidate_vulnerabilities"]}
        cs_ok = all(c["id"] in vuln_ids and c["requires_statistical_gate"] and not c["authorized_by_tags_alone"]
                    for c in interp["candidate_counter_strategies"])
        self._add("V2_consistencia", "Consistência fatos/tendências/hipóteses/classificação/contra-estratégia",
                  tend_ok and cls_ok and cs_ok, {"tendencies": tend_ok, "classification": cls_ok, "counter_strategies": cs_ok})

        # V3 — nenhuma conclusão por tag/showdown isolado/amostra insuficiente
        weak_ok = True
        if small_player is not None:
            si = run_pipeline(store, field, exploit_db, small_player, platform, now=now)
            weak_ok = (si["intel"]["classification"] == [] and si["intel"]["candidate_vulnerabilities"] == []
                       and si["hypotheses"] == [])
        # nenhum contexto com 1 showdown é "proven"
        no_single = all(not v.get("proven", False)
                        for dim in ("by_line", "by_position", "by_sizing")
                        for v in prof[dim].values() if v["n"] < AGG.MIN_EVIDENCIA)
        self._add("V3_sem_conclusao_fraca", "Sem conclusão por tag/showdown isolado/amostra insuficiente",
                  weak_ok and no_single, {"amostra_pequena_sem_conclusao": weak_ok, "showdown_isolado_nao_proven": no_single})

        # V4 — gates estatísticos e confirmação/rejeição
        eng = CH.CounterHypotheses(now=now)

        def vn(vid, stat, shrunk, n, ci):
            return {"identity": {"player": "T", "platform": platform},
                    "consolidated_profile": {"validity": "FRESH", "last_update": max_ts},
                    "candidate_vulnerabilities": [{"id": vid, "evidence": [
                        {"stat": stat, "shrunk": shrunk, "n": n, "ci95": ci}]}], "contradictions": []}
        h_insuf = eng.formulate(vn("EXCESSIVE_CBET", "cbet", 0.9, 20, [0.6, 0.99]))[0]
        h_robusto = eng.formulate(vn("EXCESSIVE_CBET", "cbet", 0.8, 180, [0.73, 0.86]))[0]
        h_fraco = eng.formulate(vn("EXCESSIVE_CBET", "cbet", 0.66, 80, [0.58, 0.74]))[0]
        # F-7: shadow_compare agora recebe `observed` = agregado por-vilão (dict com `observations`,
        # cada uma com `line`/`position`), NÃO mais uma lista de cenários. Cena que DISPARA o gatilho
        # de EXCESSIVE_CBET (PFR que apostou o flop) -> divergência observada > 0 -> CONFIRMED.
        _cbet_obs = {"observations": [{"line": "preflop:raises->60 | flop:bets 100", "position": "BTN"}]}
        eng.measure(h_robusto, eng.shadow_compare(h_robusto, _cbet_obs))
        eng.measure(h_fraco, eng.shadow_compare(h_fraco, _cbet_obs))
        gate_ok = (h_insuf["status"] == "INSUFFICIENT_DATA" and h_robusto["status"] == "CONFIRMED"
                   and h_fraco["status"] == "REJECTED")
        self._add("V4_gates", "Gates estatísticos + critério de confirmação/rejeição", gate_ok,
                  {"insuficiente": h_insuf["status"], "robusto": h_robusto["status"], "fraco": h_fraco["status"]})

        # V5 — conflitantes / ausentes / desatualizados / contextos incompatíveis
        conflict_ok = len(interp["contradictions"]) >= 1 if exploit_db.get(player) else True
        stale_ok = True
        if stale_store is not None:
            sp = VP.VillainProfileBook.from_store(stale_store, now=now).profile(player, platform)
            si = run_pipeline(stale_store, field, exploit_db, player, platform, now=now)
            stale_ok = (sp.validity == "STALE" and si["model"]["validity"] == "STALE"
                        and si["intel"]["consolidated_profile"]["validity"] == "STALE")
        incompat_ok = True
        if h_robusto["status"] == "CONFIRMED":
            probe = eng.formulate(vn("EXCESSIVE_CBET", "cbet", 0.8, 180, [0.73, 0.86]))[0]
            # F-7: cena de contexto incompatível (ação só de turn, sem c-bet de flop do PFR) NÃO casa
            # o gatilho de EXCESSIVE_CBET -> fica FORA do denominador (applicable==0). Com a pré-condição
            # OK e taxa indefinida, o veredito é UNCONFIRMED_NO_SHADOW_SCENES (não-committal, decisão
            # ratificada da Camille) — nunca CONFIRMED. [PONTO PARA CAMILLE: ver SPEC §4.]
            cmp = eng.shadow_compare(probe, {"observations": [{"line": "turn:bets 50", "position": "BB"}]})
            eng.measure(probe, cmp)
            incompat_ok = cmp["applicable"] == 0 and probe["status"] == "UNCONFIRMED_NO_SHADOW_SCENES"
        self._add("V5_conflito_ausente_stale", "Conflitantes/ausentes/desatualizados/contextos incompatíveis",
                  conflict_ok and stale_ok and incompat_ok,
                  {"conflito": conflict_ok, "stale": stale_ok, "contexto_incompativel": incompat_ok})

        # V6 — reprodutibilidade (mesmos dados -> mesmos resultados)
        a = run_pipeline(store, field, exploit_db, player, platform, now=now)
        b = run_pipeline(store, field, exploit_db, player, platform, now=now)
        repro_ok = _canon(a) == _canon(b)
        self._add("V6_reprodutibilidade", "Reprodutibilidade determinística", repro_ok,
                  {"iguais": repro_ok})

        # V7 — isolamento absoluto (varredura estática + runtime)
        import sys
        hits = self._isolation_scan()
        runtime_bad = [m for m in ("preflop_advisor", "postflop_advisor", "commit_authority",
                                   "decision_contract") if m in sys.modules]
        iso_ok = not hits and not runtime_bad
        self._add("V7_isolamento", "Isolamento do caminho de decisão (sem advisor/commit/router)",
                  iso_ok, {"import_hits": hits, "runtime_modules": runtime_bad})

        # V8 — testes de falha (corrupção, módulo/entrada ausente, exceção, sem histórico)
        self._add("V8_falhas", "Robustez a falhas (corrupção/ausência/exceção/sem histórico)",
                  *self._failure_suite(field, exploit_db, platform, now))

        # limitações conhecidas (honestas)
        limitations = [
            "field_stats não é segmentado por plataforma (freqs por NOME; showdown por (jogador,plataforma))",
            "segmentações indisponíveis: " + ", ".join(model["unavailable_segmentations"]),
            "sizing de showdown é proxy em múltiplos de BB (não fração de pote)",
            "showdown != range completo (amostra revelada, não o range)",
        ]
        return self._report(limitations)

    def _failure_suite(self, field, exploit_db, platform, now):
        results = {}
        # corrupção: samples não-lista, actions string, cartas malformadas
        corrupt = {"players": {"X": {"samples": "naoelista"},
                               "Y": {"samples": [{"cards": ["Zz", "9q"], "room": platform,
                                                  "actions": "naoelista", "ts": "data-ruim",
                                                  "line": None, "position": None, "bb": "x"}]}}}
        try:
            run_pipeline(corrupt, field, exploit_db, "Y", platform, now=now)
            results["corrupcao"] = True
        except Exception as e:  # noqa: BLE001
            results["corrupcao"] = False
            results["corrupcao_erro"] = repr(e)
        # entrada None no observer
        try:
            results["observer_none"] = OBS.ShowdownObserver(store_path=os.devnull, autosave=False).observe(None) == []
        except Exception:  # noqa: BLE001
            results["observer_none"] = False
        # sem histórico: store vazio
        try:
            r = run_pipeline({"players": {}}, field, exploit_db, "FANTASMA", platform, now=now)
            results["sem_historico"] = (r["model"]["sample"]["showdowns"] == 0
                                        and r["intel"]["candidate_vulnerabilities"] == []
                                        and r["hypotheses"] == [])
        except Exception as e:  # noqa: BLE001
            results["sem_historico"] = False
            results["sem_historico_erro"] = repr(e)
        # field ausente (módulo indisponível): engine sem field
        try:
            eng = ENG.VillainStatsEngine(field=None, showdown_store={"players": {}}, exploit_db={}, now=now)
            m = eng.model("Z", platform)
            results["field_ausente"] = "action_freqs:field_ausente" in m["insufficient"]
        except Exception as e:  # noqa: BLE001
            results["field_ausente"] = False
            results["field_ausente_erro"] = repr(e)
        ok = all(v for k, v in results.items() if not k.endswith("_erro"))
        return ok, results

    def _report(self, limitations):
        failures = [{"check": c["id"], "name": c["name"], "severity": _SEV.get(c["id"], "LOW"),
                     "detail": c["detail"]} for c in self.checks if c["status"] == "FAIL"]
        sev = {f["severity"] for f in failures}
        # F-10: o veredito vem das CHECAGENS — FAIL (por severidade) + checagens com status
        # LIMITATION — e NÃO da lista `limitations` informativa. Essa lista é SEMPRE não-vazia
        # (caveats estruturais honestos: segmentações indisponíveis, sizing proxy, etc.), então o
        # critério antigo (`failures or limitations`) tornava VALIDATED inalcançável por
        # construção. Os caveats continuam reportados em `limitations`, mas não rebaixam o
        # veredito sozinhos: VALIDATED é alcançável quando nenhuma checagem FALHA nem é LIMITATION.
        limitation_checks = [c for c in self.checks if c["status"] == "LIMITATION"]
        if sev & {"CRITICAL", "HIGH"}:
            verdict = "NOT_VALIDATED"
        elif failures or limitation_checks:
            verdict = "VALIDATED_WITH_LIMITATIONS"
        else:
            verdict = "VALIDATED"
        return {"verdict": verdict, "checks": self.checks, "failures": failures,
                "limitations": limitations,
                "isolation_evidence": {"forbidden_import_hits": self._isolation_scan(),
                                       "scanned_files": PIPELINE_FILES},
                "summary": {"pass": sum(c["status"] == "PASS" for c in self.checks),
                            "fail": sum(c["status"] == "FAIL" for c in self.checks),
                            "limitation_notes": len(limitations)}}
