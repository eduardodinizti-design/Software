"""RELATÓRIO DE INSPEÇÃO offline da inteligência de adversários — Fase 2 (Trilha 2, P1).
SOMBRA / READ-ONLY.

Executa os módulos JÁ EXISTENTES, sem reconstruir nada:
  villain_stats_engine (2.3)  ->  villain_intel (2.4)  ->  counter_hypotheses (2.5)
sobre os DADOS DISPONÍVEIS em disco, e produz um relatório LEGÍVEL e AUDITÁVEL por adversário.

Garantias (condições do P1):
  • READ-ONLY: só LÊ arquivos de dados; nunca escreve no corpus. A única escrita possível é um
    artefato de relatório NOVO, e apenas quando `--out` é passado explicitamente.
  • SOMBRA: NÃO importa advisor/commit_authority/decision_contract/room_router; NÃO decide;
    NÃO integra ao caminho vivo.
  • NÃO inventa dado: carrega apenas o que existir. Sem corpus real, informa a AUSÊNCIA e roda
    sobre store vazio/parcial, marcando os limites.
  • NÃO duplica a classificação 2.4 — apenas a executa e a apresenta.

Fonte offline real = corpus de showdown (`logs/next/showdown_knowledge.json`, caminho canônico do
observer). `exploit_db.json` é opcional. As frequências de ação (`field_stats`) NÃO são persistidas
em disco (só existem ao vivo): offline ficam indisponíveis — limitação registrada, não contornada.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import counter_hypotheses as CH
import field_snapshot as FS               # opção (i): consome snapshot offline do field_stats
import observer_showdowns as OBS          # reaproveita o CAMINHO canônico do corpus (sem duplicar)
import villain_intel as INT
import villain_stats_engine as ENG


def _utcnow():
    return datetime.now(timezone.utc)


def _load_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh), "ok"
    except FileNotFoundError:
        return None, "ausente"
    except (ValueError, OSError) as e:                 # ilegível/corrompido: não quebra
        return None, "ilegivel:%s" % type(e).__name__


def showdown_corpus_path():
    """Caminho canônico do corpus de showdown (mesmo do observer — sem duplicar a constante)."""
    return OBS._default_store()


def _exploit_db_candidates():
    base = os.path.dirname(os.path.abspath(__file__))
    return [os.path.join(base, "logs", "exploit_db.json"),
            os.path.join(base, "logs", "next", "exploit_db.json")]


def field_snapshot_path_default():
    base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "logs", "next", "field_snapshot.json")


def _field_absent_prov(path=None, reason="field_stats nao e persistido; sem snapshot informado"):
    return {"status": "indisponivel_offline", "path": path, "reason": reason}


def _load_field(path):
    """Carrega o snapshot offline do field se houver um VÁLIDO. Rejeição (versão/estrutura/
    integridade) é EXPLÍCITA e nunca vira estatística. Devolve (field, provenance, platform)."""
    if not path:
        return None, _field_absent_prov(), None
    if not os.path.exists(path):
        return None, _field_absent_prov(path, "snapshot ausente no caminho"), None
    try:
        field, meta = FS.load(path)
    except FS.SnapshotError as e:
        return None, {"status": "rejeitado", "path": path, "reason": str(e)}, None
    prov = {"status": "ok", "path": path, "platform": meta.get("platform"),
            "period": meta.get("period"), "players": meta.get("players_count"),
            "hands": meta.get("hands_total"),
            "opportunities": meta.get("opportunity_totals") or FS.opportunity_totals(field)}
    return field, prov, meta.get("platform")


def load_sources(*, showdown_path=None, exploit_db_path=None, field_snapshot_path=None):
    """Carrega SOMENTE o que existir em disco (read-only). Devolve (sources, provenance)."""
    sp = showdown_path or showdown_corpus_path()
    store, sd_status = _load_json(sp)

    edb, edb_path, edb_status = {}, None, "ausente"
    candidates = [exploit_db_path] if exploit_db_path else _exploit_db_candidates()
    for c in candidates:
        if c and os.path.exists(c):
            loaded, st = _load_json(c)
            edb, edb_path, edb_status = (loaded or {}), c, st
            break

    field, fprov, fplat = _load_field(field_snapshot_path or field_snapshot_path_default())

    prov = {
        "showdown_corpus": {"path": sp, "status": sd_status,
                            "players": len((store or {}).get("players", {})),
                            "hands_observed": (store or {}).get("hands_observed", 0)},
        "exploit_db": {"path": edb_path, "status": edb_status, "entries": len(edb or {})},
        "field_action_freqs": fprov,
    }
    return {"showdown_store": store or {"players": {}}, "exploit_db": edb or {},
            "field": field, "field_platform": fplat}, prov


def _provenance_from_overrides(showdown_store, exploit_db):
    return {
        "showdown_corpus": {"path": "<override>", "status": "override",
                            "players": len((showdown_store or {}).get("players", {})),
                            "hands_observed": (showdown_store or {}).get("hands_observed", 0)},
        "exploit_db": {"path": "<override>", "status": "override", "entries": len(exploit_db or {})},
        "field_action_freqs": {"status": "indisponivel_offline",
                               "reason": "field_stats nao e persistido em disco (so ao vivo)"},
    }


def _limitations(prov):
    lim = []
    sc = prov["showdown_corpus"]
    if sc["players"] == 0:
        lim.append("SEM corpus real: nenhum showdown observado em disco — relatório demonstrado "
                   "com store vazio/parcial.")
    if prov["field_action_freqs"]["status"] != "ok":
        lim.append("Frequências de ação (VPIP/PFR/c-bet/fold-to-3bet/AF...) INDISPONÍVEIS offline "
                   "(sem snapshot de field válido): a classificação por frequência não é computada "
                   "aqui; só a evidência de SHOWDOWN alimenta o relatório.")
    if prov["exploit_db"]["status"] == "ausente":
        lim.append("exploit_db ausente: category/tags do exploit não entram nas contradições.")
    lim.append("exploit_db (quando presente) é chaveado por ID numérico; pode não casar com a "
               "chave de jogador do showdown — contradições exploit_db×stats podem ficar vazias.")
    lim.append("showdown != range completo; viés de seleção de mãos de showdown preservado como "
               "nota (não corrigido).")
    return lim


def _counter_hyp_view(hyps):
    return [{"id": h["id"], "vulnerability": h["vulnerability"], "status": h["status"],
             "status_reasons": h["status_reasons"], "opportunities": h["opportunities"],
             "ci95": h["ci95"], "context": h["context"]} for h in hyps]


def per_villain(intel, ch, player, platform):
    out = intel.interpret(player, platform)
    hyps = ch.formulate(out)
    return {
        "identity": out["identity"],
        "profile": out["consolidated_profile"],
        "top_signals": out["top_signals"][:5],
        "classification": out["classification"],
        "classification_hypotheses": out["classification_hypotheses"],
        "candidate_vulnerabilities": out["candidate_vulnerabilities"],
        "counter_hypotheses": _counter_hyp_view(hyps),
        "contradictions": out["contradictions"],
        "insufficient_data": out["insufficient_data"],
        "needs_observation": out["needs_observation"],
        "governance": out["governance"],
    }


def _analyzed_with_real_data(villains):
    """Conta vilões com DADO real suficiente p/ análise: showdown observado OU tag atribuída."""
    n = 0
    for v in villains:
        sd = (v["profile"].get("sample_size") or {}).get("showdowns", 0)
        if sd > 0 or v["classification"]:
            n += 1
    return n


def generate(*, showdown_path=None, exploit_db_path=None,
             showdown_store=None, exploit_db=None, field_snapshot_path=None, now=None):
    """Produz o relatório completo (dict). `showdown_store`/`exploit_db` permitem injeção
    determinística (testes) SEM tocar o disco; senão carrega os caminhos canônicos.
    `field_snapshot_path` consome o snapshot offline do field (opção i) quando fornecido/presente."""
    now = now or _utcnow()
    if showdown_store is not None or exploit_db is not None:
        field, fprov, fplat = _load_field(field_snapshot_path)      # override NÃO toca o canônico
        sources = {"showdown_store": showdown_store or {"players": {}},
                   "exploit_db": exploit_db or {}, "field": field, "field_platform": fplat}
        prov = _provenance_from_overrides(sources["showdown_store"], sources["exploit_db"])
        prov["field_action_freqs"] = fprov
    else:
        sources, prov = load_sources(showdown_path=showdown_path, exploit_db_path=exploit_db_path,
                                     field_snapshot_path=field_snapshot_path)

    eng = ENG.VillainStatsEngine(field=sources["field"], showdown_store=sources["showdown_store"],
                                 exploit_db=sources["exploit_db"], now=now)
    intel = INT.VillainIntel(eng)
    ch = CH.CounterHypotheses(now=now)

    # vilões = união dos observados em showdown + jogadores do snapshot de field (na plataforma
    # do snapshot). Sem field válido, só os de showdown (comportamento P1 preservado).
    keys = set(eng.players())
    fplat = sources.get("field_platform")
    if sources.get("field") is not None and fplat:
        for name in (getattr(sources["field"], "players", {}) or {}):
            keys.add((str(name), str(fplat)))
    villains = [per_villain(intel, ch, p, plat) for (p, plat) in sorted(keys)]
    return {
        "kind": "intel_inspection_report",
        "shadow": True,
        "read_only": True,
        "generated_at": now.isoformat(),
        "provenance": prov,
        "corpus_present": prov["showdown_corpus"]["players"] > 0,
        "villains_total": len(villains),
        "villains_analyzed_with_real_data": _analyzed_with_real_data(villains),
        "limitations": _limitations(prov),
        "governance": INT.GOVERNANCE,
        "villains": villains,
    }


def render_text(report) -> str:
    L = []
    L.append("=" * 78)
    L.append("RELATÓRIO DE INSPEÇÃO — Inteligência de adversários (SOMBRA / READ-ONLY)")
    L.append("gerado: %s" % report["generated_at"])
    L.append("=" * 78)
    p = report["provenance"]
    L.append("Corpus de showdown : %s  (status=%s, jogadores=%d, mãos observadas=%d)"
             % (p["showdown_corpus"]["path"], p["showdown_corpus"]["status"],
                p["showdown_corpus"]["players"], p["showdown_corpus"]["hands_observed"]))
    L.append("exploit_db         : %s  (status=%s, entradas=%d)"
             % (p["exploit_db"]["path"], p["exploit_db"]["status"], p["exploit_db"]["entries"]))
    fa = p["field_action_freqs"]
    _fx = ("  plataforma=%s, jogadores=%s, mãos=%s, oportunidades=%s"
           % (fa.get("platform"), fa.get("players"), fa.get("hands"), fa.get("opportunities"))
           ) if fa.get("status") == "ok" else ("  (%s)" % fa.get("reason", ""))
    L.append("field (freq ação)  : %s%s" % (fa["status"], _fx))
    L.append("corpus presente?   : %s" % ("SIM" if report["corpus_present"] else "NÃO"))
    L.append("vilões no relatório: %d   |   analisados com dados reais: %d"
             % (report["villains_total"], report["villains_analyzed_with_real_data"]))
    L.append("")
    L.append("LIMITAÇÕES:")
    for lim in report["limitations"]:
        L.append("  • " + lim)
    L.append("")
    if not report["villains"]:
        L.append("(nenhum adversário observado — store vazio/parcial)")
    for v in report["villains"]:
        idn = v["identity"]
        prof = v["profile"]
        L.append("-" * 78)
        L.append("VILÃO: %s @ %s" % (idn.get("player"), idn.get("platform")))
        L.append("  validade=%s  confiança=%s  amostra=%s"
                 % (prof.get("validity"), prof.get("confidence"), prof.get("sample_size")))
        if v["classification"]:
            L.append("  CLASSIFICAÇÃO (só com evidência):")
            for t in v["classification"]:
                L.append("    - [%s] %s  (dim=%s, opps=%s, conf=%s)"
                         % (t.get("evidence"), t.get("tag"), t.get("dimension"),
                            t.get("opportunities"), t.get("confidence")))
        else:
            L.append("  CLASSIFICAÇÃO: nenhuma tag com evidência suficiente")
        if v["top_signals"]:
            L.append("  TOP SINAIS (por confiabilidade):")
            for s in v["top_signals"]:
                L.append("    - %s  rel=%.3f  n=%s  ev=%s"
                         % (s.get("signal"), s["reliability"]["score"], s.get("n"), s.get("evidence")))
        if v["candidate_vulnerabilities"]:
            L.append("  VULNERABILIDADES candidatas (gated; tag isolada NÃO autoriza ajuste):")
            for vu in v["candidate_vulnerabilities"]:
                L.append("    - %s: %s (conf=%s)"
                         % (vu.get("id"), vu.get("description"), vu.get("confidence")))
        if v["counter_hypotheses"]:
            L.append("  CONTRA-HIPÓTESES (status de gate):")
            for h in v["counter_hypotheses"]:
                L.append("    - %s [%s] %s"
                         % (h["vulnerability"], h["status"], "; ".join(h["status_reasons"]) or "ok"))
        if v["contradictions"]:
            L.append("  CONTRADIÇÕES: " + "; ".join(c.get("issue", "") for c in v["contradictions"]))
        if v["needs_observation"]:
            L.append("  FALTA OBSERVAR: " + "; ".join(v["needs_observation"]))
    L.append("-" * 78)
    L.append("GOVERNANÇA: " + report["governance"])
    return "\n".join(L)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Relatório de inspeção offline (shadow/read-only) "
                                             "da inteligência de adversários (Trilha 2, P1).")
    ap.add_argument("--showdown", help="caminho do showdown_knowledge.json (default: canônico)")
    ap.add_argument("--exploit-db", dest="exploit_db", help="caminho do exploit_db.json (opcional)")
    ap.add_argument("--json", action="store_true", help="imprime o relatório em JSON")
    ap.add_argument("--out", help="grava o relatório JSON neste caminho (único write, opt-in)")
    args = ap.parse_args(argv)

    report = generate(showdown_path=args.showdown, exploit_db_path=args.exploit_db)
    if args.out:                                       # único write, explícito
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=1, default=str)
        print("relatório gravado em %s" % args.out)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=1, default=str))
    else:
        print(render_text(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
