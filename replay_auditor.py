"""AUDITOR DE REPLAY — c-bet OOP + defesa do BB (passo S1, pré-requisito de qualquer arme).

OFFLINE / STANDALONE / SOMBRA: não toca o cérebro vivo nem arma nada. Espelha
`wt-squeeze-v3/replay_auditor.py`. Faz três auditorias sobre os motores `bb_defense_policy`
(PARTE B) e `cbet_oop_policy` (PARTE A):

  (A) FIDELIDADE DE FONTE — compara a tabela `DEFENSE_35` (defesa do BB vs c-bet 35% por
      textura: call/raise/fold, transcrita VERBATIM do solver) célula a célula contra a base
      do guia extraída INDEPENDENTEMENTE do PDF pela S0 (`guia_base/tabelas_solver.json` ::
      cap6_checkraise_BB_SB / 40bb_BB_contra_cbet_35pct_por_textura). Se baterem, é prova dupla
      (duas rotas independentes -> os mesmos números). Qualquer divergência é uma DISCREPÂNCIA
      real a reportar (nunca "corrigir" sozinho). A linha que soma 0,99 (K/Q-alto 38/17/44) é
      FIEL ao solver — NÃO é discrepância.

  (A') DERIVAÇÃO (não é fidelidade direta) — a freq de c-bet da PARTE A é DERIVADA: freq IP do
      solver (cap.2) x 0,8. Aqui conferimos só que `TEXTURE_CBET.bet_freq` = média da freq IP
      do cap.2 (extraído independentemente do guia) x `OOP_CBET_FACTOR`. Marca a natureza de
      DERIVAÇÃO/construção — não audita a freq OOP como número de fonte.

  (B) CONVERGÊNCIA DO AMOSTRADOR — frequência REALIZADA × frequência da POLÍTICA, por NÓ: PARTE
      B (textura × size do c-bet) e PARTE A (textura × classe × stack). Sorteia N vezes e confere
      a convergência dentro de `tol`. Critério de aceite por volume.

Uso: `python replay_auditor.py` imprime o laudo. `audit_all()` devolve o dicionário do laudo.
"""
from __future__ import annotations

import json
import os

import bb_defense_policy as bp
import cbet_oop_policy as cp

# Onde a base do guia (S0) pode estar — worktree da S0 ou já mergeada no repo.
_GUIA_CANDIDATES = (
    r"C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json",
    os.path.join(os.path.dirname(__file__), "guia_base", "tabelas_solver.json"),
    os.path.join(os.path.dirname(__file__), "..", "wt-guia-base", "guia_base",
                 "tabelas_solver.json"),
)

# textura (nosso rótulo) -> rótulo "flop" na base do guia (PARTE B, cap.6).
_TEX_GUIA_B = {
    bp.TEX_A_HIGH: 'A-alto',
    bp.TEX_KQ_HIGH: 'K/Q-alto',
    bp.TEX_JT_HIGH: 'J/T-alto',
    bp.TEX_LOW: 'Baixo (9 ou menos)',
    bp.TEX_PAIRED: 'Pareado',
    bp.TEX_MONOTONE: 'Monotone',
}
_B_FIELDS = ('call', 'raise', 'fold')

# chave curta do cap.2 usada no `cbet_oop_policy` -> rótulo "flop" na base do guia (cap.2).
_CAP2_KEY_TO_GUIA = {
    'A-alto': 'A-alto', 'K/Q-alto': 'K/Q-alto', 'J/T-alto': 'J/T-alto',
    'Baixo': 'Baixo (9 ou menos)', 'Pareado': 'Pareado', 'Monotone': 'Monotone',
}


def find_guia(guia_path=None):
    for p in ((guia_path,) if guia_path else _GUIA_CANDIDATES):
        if p and os.path.isfile(p):
            return p
    return None


def _num(s):
    """'33%' -> 0.33 ; '3,0%' -> 0.030 ; '' / '—' -> 0.0. Converte % -> fração (/100)."""
    s = (s or '').strip().replace('%', '').replace(',', '.').strip()
    if s in ('', '\ufffd', '—', '-'):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def _load_json(guia_path=None):
    path = find_guia(guia_path)
    if not path:
        return None, None
    return json.load(open(path, encoding='utf-8')), path


def load_guia_defense35(guia_path=None):
    """Lê a tabela da PARTE B (cap.6, defesa do BB vs c-bet 35% por textura) -> {flop:
    {call, raise, fold}} em FRAÇÃO (% /100). None se a base não for encontrada."""
    data, _ = _load_json(guia_path)
    if data is None:
        return None
    tbl = data['cap6_checkraise_BB_SB']['40bb_BB_contra_cbet_35pct_por_textura']
    idx = {c: i for i, c in enumerate(tbl['colunas'])}
    out = {}
    for row in tbl['linhas']:
        flop = row[idx['flop']].strip()
        out[flop] = {f: _num(row[idx[f]]) / 100.0 for f in _B_FIELDS}
    return out


def load_guia_cap2_ip(guia_path=None):
    """Lê a freq IP de c-bet do cap.2 (BTN 40bb por textura) -> {flop: ip_cbet_freq}, onde
    ip_cbet_freq = 1 - check% (em fração). None se a base não for encontrada."""
    data, _ = _load_json(guia_path)
    if data is None:
        return None
    tbl = data['cap2_cbet_em_posicao']['40bb_cbet_BTN_por_textura']
    idx = {c: i for i, c in enumerate(tbl['colunas'])}
    out = {}
    for row in tbl['linhas']:
        flop = row[idx['flop']].strip()
        check = _num(row[idx['check']]) / 100.0
        out[flop] = round(1.0 - check, 6)
    return out


# ====================================================================================
# (A) FIDELIDADE DE FONTE — DEFENSE_35 (PARTE B) × base do guia (cap.6).
# ====================================================================================
def audit_source_fidelity(*, tol=5e-4, guia_path=None):
    """Compara `DEFENSE_35` × base do guia (S0, cap.6) célula a célula. Devolve dict com
    'checked', 'mismatches' (lista) e 'available'. Divergência real = REPORTE (não corrige)."""
    guia = load_guia_defense35(guia_path)
    if guia is None:
        return dict(available=False, checked=0, mismatches=[], source=None)
    checked, mism = 0, []
    for tex, ours in bp.DEFENSE_35.items():
        flop = _TEX_GUIA_B[tex]
        g = guia.get(flop)
        if g is None:
            mism.append(dict(texture=tex, flop=flop, field='<linha ausente na base>'))
            continue
        for f in _B_FIELDS:
            o, t = float(ours[f]), float(g[f])
            checked += 1
            if abs(o - t) > tol:
                mism.append(dict(texture=tex, flop=flop, field=f, ours=o, guia=t,
                                 delta=round(o - t, 6)))
    worst = max((abs(m['delta']) for m in mism if 'delta' in m), default=0.0)
    return dict(available=True, checked=checked, mismatches=mism,
                worst_delta=round(worst, 6), source=find_guia(guia_path))


# ====================================================================================
# (A') DERIVAÇÃO — TEXTURE_CBET.bet_freq (PARTE A) = média(IP cap.2) x OOP_CBET_FACTOR.
# ====================================================================================
def audit_derivation(*, tol=5e-4, guia_path=None):
    """Confere que a freq de c-bet OOP (DERIVADA) = média da freq IP do cap.2 (extração
    independente do guia) x `OOP_CBET_FACTOR`. NÃO é fidelidade de fonte — marca derivação."""
    ip = load_guia_cap2_ip(guia_path)
    if ip is None:
        return dict(available=False, checked=0, mismatches=[], factor=cp.OOP_CBET_FACTOR)
    checked, mism = 0, []
    for tex, srcs in cp._TEX_TO_CAP2.items():
        ip_vals = [ip[_CAP2_KEY_TO_GUIA[s]] for s in srcs]
        expected = (sum(ip_vals) / len(ip_vals)) * cp.OOP_CBET_FACTOR
        ours = float(cp.TEXTURE_CBET[tex]['bet_freq'])
        checked += 1
        if abs(ours - expected) > tol:
            mism.append(dict(texture=tex, cap2_src=srcs, ours=ours,
                             expected=round(expected, 6), delta=round(ours - expected, 6)))
    worst = max((abs(m['delta']) for m in mism), default=0.0)
    return dict(available=True, checked=checked, mismatches=mism,
                factor=cp.OOP_CBET_FACTOR, worst_delta=round(worst, 6), kind='derivacao')


# ====================================================================================
# (B) CONVERGÊNCIA DO AMOSTRADOR — realizada × política, por NÓ (PARTE A e PARTE B).
# ====================================================================================
# classes/stacks representativos da PARTE A (exercitam value-puro, split por freq e check-puro).
_A_CLASSES = (cp.C_SET, cp.C_AIR_BACKDOOR, cp.C_TOP_PAIR_GOOD, cp.C_SECOND_PAIR, cp.C_AIR)
_A_STACKS = (25, 50, 100)
_A_TEXTURES = tuple(cp.TEXTURE_CBET)
_B_TEXTURES = tuple(bp.DEFENSE_35)
_B_SIZES = (35, 55)


def _converge(dist, sampler, normalizer, *, n, tol):
    d = normalizer(dist)
    tally = {k: 0 for k in d}
    for seed in range(n):
        acao, _ = sampler(d, seed=seed)
        tally[acao] = tally.get(acao, 0) + 1
    realized = {k: tally[k] / n for k in d}
    dmax = max((abs(realized[k] - d[k]) for k in d), default=0.0)
    return round(dmax, 4)


def audit_sampler_convergence(*, n=30000, tol=0.02):
    """Frequência REALIZADA × POLÍTICA por nó. PARTE B (textura × size) e PARTE A (textura ×
    classe × stack). Devolve a pior diferença e as linhas por nó."""
    rows = []
    # PARTE B
    for tex in _B_TEXTURES:
        for size in _B_SIZES:
            dist, _ = bp.defense_distribution(tex, size)
            dmax = _converge(dist, bp.sample_action, bp._normalize, n=n, tol=tol)
            rows.append(dict(node=('B', tex, size), max_delta=dmax, ok=dmax <= tol))
    # PARTE A
    for tex in _A_TEXTURES:
        for hc in _A_CLASSES:
            for stk in _A_STACKS:
                dist, _ = cp.cbet_distribution(tex, hc, stk)
                dmax = _converge(dist, cp.sample_action, cp._normalize, n=n, tol=tol)
                rows.append(dict(node=('A', tex, hc, stk), max_delta=dmax, ok=dmax <= tol))
    worst = max((r['max_delta'] for r in rows), default=0.0)
    return dict(n=n, tol=tol, worst=round(worst, 4), nodes=len(rows), rows=rows,
                all_ok=all(r['ok'] for r in rows))


def audit_all(*, guia_path=None, sampler_n=30000):
    return dict(
        fidelity=audit_source_fidelity(guia_path=guia_path),
        derivation=audit_derivation(guia_path=guia_path),
        convergence=audit_sampler_convergence(n=sampler_n),
    )


def _fmt(report):
    out = []
    f = report['fidelity']
    out.append("== (A) FIDELIDADE DE FONTE (DEFENSE_35 × base do guia S0, cap.6) ==")
    if not f['available']:
        out.append("  base do guia NÃO encontrada — auditoria de fidelidade PULADA.")
    else:
        out.append(f"  fonte: {f['source']}")
        out.append(f"  células conferidas: {f['checked']} | discrepâncias: {len(f['mismatches'])}"
                   f" | pior delta: {f['worst_delta']}")
        for m in f['mismatches']:
            out.append(f"  ! {m}")
        if not f['mismatches']:
            out.append("  -> TODAS as células batem (prova dupla: spec == extração do PDF).")
    d = report['derivation']
    out.append("== (A') DERIVAÇÃO (TEXTURE_CBET = IP cap.2 x %.2f) ==" % d['factor'])
    if not d['available']:
        out.append("  base do guia NÃO encontrada — derivação PULADA.")
    else:
        out.append(f"  texturas conferidas: {d['checked']} | fora da derivação: "
                   f"{len(d['mismatches'])} | pior delta: {d['worst_delta']}")
        for m in d['mismatches']:
            out.append(f"  ! {m}")
        if not d['mismatches']:
            out.append("  -> todas as freq OOP = média(IP cap.2) x fator (derivação coerente).")
    c = report['convergence']
    out.append(f"== (B) CONVERGÊNCIA (n={c['n']}, tol={c['tol']}, nós={c['nodes']}) ==")
    out.append(f"  pior |realizada - política|: {c['worst']} | todos ok: {c['all_ok']}")
    for r in c['rows']:
        if not r['ok']:
            out.append(f"  ! nó estourou: {r}")
    return "\n".join(out)


if __name__ == '__main__':
    print(_fmt(audit_all()))
