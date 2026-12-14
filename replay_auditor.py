"""AUDITOR DE REPLAY — NÚCLEO GENÉRICO (critérios Camille 14/12). Standalone/offline/sombra:
não toca o cérebro vivo nem arma nada. Os 7 motores passam pelo MESMO auditor; cada motor entra
por um ADAPTER (módulo com NAME, ACTIONS, sampler, fidelity_cells(), convergence_nodes(),
ledger_entries()). Este arquivo é IDÊNTICO entre as branches — só o adapter muda.

Critérios de aceite (DECLARADOS ANTES do resultado — não ajustáveis depois):
 (1) FIDELIDADE DE FONTE: distribuição do motor × base/tabela de onde ela deriva, célula a
     célula, com TOLERÂNCIA declarada (`FIDELITY_TOL`); divergência fora da tolerância é uma
     CÉLULA NOMEADA, nunca média escondida.
 (2) CONVERGÊNCIA: frequência realizada × política sobre N declarado (`CONVERGENCE_N`), dentro
     do INTERVALO DE CONFIANÇA declarado (`CONVERGENCE_CONF`, binomial z·√(p(1-p)/N)). N, o
     intervalo e o orçamento de falso-positivo (múltiplas comparações) fazem parte do laudo.
 (3) LEDGER AUDITÁVEL: os efeitos PENDENTE-S0 logados (magnitudes neutras) são coletados e
     devolvidos estruturados, RECONSTRUÍVEIS a partir deste laudo — é deles que a calibração nasce.
"""
from __future__ import annotations

import math
import random

# --- PARÂMETROS DE ACEITE, DECLARADOS ANTES (critérios 1 e 2) ---
FIDELITY_TOL = 5e-4          # tolerância de fidelidade (fração); 5e-4 = meio ponto-milesimal
CONVERGENCE_N = 50000        # N de sorteios por nó
CONVERGENCE_CONF = 0.99      # nível do intervalo de confiança binomial
CONVERGENCE_SEED = 20261214  # semente do RNG-MESTRE que gera os seeds dos sorteios (reprodutível).
# Nota de instrumento: NÃO semeamos os sorteios com 0..N-1. O 1º sorteio de sementes inteiras
# consecutivas do Mersenne-Twister NÃO é uma amostra aleatória própria (introduz viés/estrutura)
# e não reflete a produção, onde o seed por decisão é um HASH do estado. Usamos um RNG-mestre p/
# gerar seeds bem distribuídos. O LIMIAR (N, IC, orçamento) é o mesmo — isto corrige o aparelho.
_Z = {0.90: 1.644854, 0.95: 1.959964, 0.99: 2.575829}


def audit_fidelity(cells, *, tol=FIDELITY_TOL):
    """cells: iterável de dict(id, ours, base[, note]). base=None => 'sem contraparte' (pulado,
    não é discrepância). Devolve tol declarada, nº conferido e as CÉLULAS fora da tolerância."""
    checked, mism, skipped = 0, [], 0
    for c in cells:
        if c.get('base') is None:
            skipped += 1
            continue
        checked += 1
        d = float(c['ours']) - float(c['base'])
        if abs(d) > tol:
            mism.append(dict(id=c['id'], ours=c['ours'], base=c['base'], delta=round(d, 6)))
    return dict(tol=tol, checked=checked, skipped=skipped, mismatches=mism)


def _ci_halfwidth(p, n, conf):
    return _Z[conf] * math.sqrt(max(p * (1.0 - p), 0.0) / n)


def audit_convergence(nodes, sampler, actions, *, n=CONVERGENCE_N, conf=CONVERGENCE_CONF):
    """nodes: iterável de dict(id, dist={ação: p}). sampler: fn(dist, seed) -> ação.
    Cada (nó × ação) passa se |realizada - p| <= meia-largura do IC binomial. O orçamento de
    falso-positivo por múltiplas comparações = ceil((1-conf)·nº de células); ok se nº de
    outliers <= orçamento. Todos os outliers são NOMEADOS."""
    total, outliers, worst = 0, [], 0.0
    for nd in nodes:
        dist = nd['dist']
        tally = {a: 0 for a in actions}
        rng = random.Random(CONVERGENCE_SEED)        # seeds bem distribuídos (ver nota de instrumento)
        for _ in range(n):
            tally[sampler(dist, rng.getrandbits(63))] += 1
        for a in actions:
            p = float(dist.get(a, 0.0))
            realized = tally[a] / n
            dev = abs(realized - p)
            worst = max(worst, dev)
            hw = _ci_halfwidth(p, n, conf)
            total += 1
            if dev > hw:
                outliers.append(dict(node=nd['id'], action=a, p=round(p, 5),
                                     realized=round(realized, 5), dev=round(dev, 5),
                                     ci=round(hw, 5)))
    budget = math.ceil((1.0 - conf) * total)
    return dict(n=n, conf=conf, z=_Z[conf], cells=total, worst=round(worst, 5),
                outliers=outliers, budget=budget, ok=len(outliers) <= budget)


def audit_ledger(entries):
    """entries: lista dos efeitos PENDENTE-S0 logados pelo overlay/ICM (magnitudes neutras).
    Devolve-os estruturados por tipo + a lista bruta, p/ a S0 reconstruir as magnitudes."""
    by_kind = {}
    for e in entries:
        by_kind.setdefault(e.get('kind', '?'), []).append(e)
    return dict(count=len(entries), kinds={k: len(v) for k, v in by_kind.items()},
                entries=list(entries))


def run(adapter):
    """Roda o MESMO auditor sobre qualquer motor, via seu adapter (módulo ou objeto)."""
    return dict(
        motor=adapter.NAME,
        fidelity=audit_fidelity(adapter.fidelity_cells()),
        convergence=audit_convergence(adapter.convergence_nodes(), adapter.sampler,
                                      adapter.ACTIONS),
        ledger=audit_ledger(adapter.ledger_entries()),
    )


def format_report(rep):
    o = [f"== AUDITOR DE REPLAY — motor '{rep['motor']}' =="]
    f = rep['fidelity']
    o.append(f"(1) FIDELIDADE — tolerância DECLARADA = {f['tol']} (fixada antes do resultado)")
    o.append(f"    células conferidas: {f['checked']} | sem contraparte: {f['skipped']} "
             f"| discrepâncias: {len(f['mismatches'])}")
    for m in f['mismatches']:
        o.append(f"    ! {m}")
    if f['checked'] and not f['mismatches']:
        o.append("    -> TODAS as células batem dentro da tolerância.")
    c = rep['convergence']
    o.append(f"(2) CONVERGÊNCIA — N DECLARADO = {c['n']} | IC = {int(c['conf']*100)}% "
             f"(z={c['z']:.3f}) | células = {c['cells']}")
    o.append(f"    pior |realizada - política| = {c['worst']} | outliers = {len(c['outliers'])} "
             f"| orçamento FP = {c['budget']} | ok = {c['ok']}")
    for ot in c['outliers']:
        o.append(f"    ~ {ot}")
    lg = rep['ledger']
    o.append(f"(3) LEDGER PENDENTE-S0 — entradas logadas = {lg['count']} | tipos = {lg['kinds']}")
    o.append("    (efeitos neutros reconstruíveis a partir destas entradas; base da calibração S0)")
    return "\n".join(o)
