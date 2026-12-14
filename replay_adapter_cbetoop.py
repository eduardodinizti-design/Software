"""ADAPTER do motor C-BET OOP + DEFESA DO BB para o auditor de replay GENÉRICO
(`replay_auditor.py`). O núcleo do auditor é IDÊNTICO entre as 7 famílias; só este adapter é
específico. Expõe: NAME, ACTIONS, sampler, fidelity_cells(), convergence_nodes(),
ledger_entries(). Offline/sombra: não toca o cérebro vivo.

FIDELIDADE (critério 1) = PARTE B (`DEFENSE_35` × base do guia S0, cap.6 — as 18 células). A
freq de c-bet da PARTE A é DERIVADA (IP cap.2 × 0,8); fica FORA da fidelidade (entra com
`base=None` + nota de derivação) — a derivação é conferida à parte por `check_derivation()`.
"""
from __future__ import annotations

import json
import os

import bb_defense_policy as bp
import cbet_oop_overlay as ov
import cbet_oop_policy as cp
import replay_auditor as ra

NAME = 'cbet_oop'
# união das ações dos dois nós: PARTE B (fold/call/raise) + PARTE A (check/bet).
ACTIONS = ('fold', 'call', 'raise', 'check', 'bet')

# base do guia (S0) — worktree da S0 ou já mergeada no repo.
_GUIA_CANDIDATES = (
    r"C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json",
    os.path.join(os.path.dirname(__file__), "guia_base", "tabelas_solver.json"),
    os.path.join(os.path.dirname(__file__), "..", "wt-guia-base", "guia_base",
                 "tabelas_solver.json"),
)

# textura (nosso rótulo) -> rótulo "flop" na base do guia (PARTE B, cap.6 / cap.2).
_TEX_GUIA_B = {
    bp.TEX_A_HIGH: 'A-alto', bp.TEX_KQ_HIGH: 'K/Q-alto', bp.TEX_JT_HIGH: 'J/T-alto',
    bp.TEX_LOW: 'Baixo (9 ou menos)', bp.TEX_PAIRED: 'Pareado', bp.TEX_MONOTONE: 'Monotone',
}
_B_FIELDS = ('call', 'raise', 'fold')
# chave curta do cap.2 (em `cbet_oop_policy`) -> rótulo "flop" do guia.
_CAP2_KEY_TO_GUIA = {
    'A-alto': 'A-alto', 'K/Q-alto': 'K/Q-alto', 'J/T-alto': 'J/T-alto',
    'Baixo': 'Baixo (9 ou menos)', 'Pareado': 'Pareado', 'Monotone': 'Monotone',
}


def sampler(dist, seed):
    """Amostrador genérico (serve aos dois nós: {fold,call,raise} e {check,bet})."""
    acao, _rec = cp.sample_action(dist, seed=seed)
    return acao


def _find_guia(path=None):
    for p in ((path,) if path else _GUIA_CANDIDATES):
        if p and os.path.isfile(p):
            return p
    return None


def _num(s):
    s = (s or '').strip().replace('%', '').replace(',', '.').strip()
    if s in ('', '\ufffd', '—', '-'):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def _load_tbl(section, table, path=None):
    p = _find_guia(path)
    if not p:
        return None
    t = json.load(open(p, encoding='utf-8'))
    return t[section][table]


def load_guia_defense35(path=None):
    """PARTE B (cap.6): {flop: {call, raise, fold}} em fração (% /100). None se não achou."""
    tbl = _load_tbl('cap6_checkraise_BB_SB', '40bb_BB_contra_cbet_35pct_por_textura', path)
    if tbl is None:
        return None
    idx = {c: i for i, c in enumerate(tbl['colunas'])}
    return {row[idx['flop']].strip(): {f: _num(row[idx[f]]) / 100.0 for f in _B_FIELDS}
            for row in tbl['linhas']}


def load_guia_cap2_ip(path=None):
    """cap.2: {flop: ip_cbet_freq} com ip = 1 - check% (fração). None se não achou."""
    tbl = _load_tbl('cap2_cbet_em_posicao', '40bb_cbet_BTN_por_textura', path)
    if tbl is None:
        return None
    idx = {c: i for i, c in enumerate(tbl['colunas'])}
    return {row[idx['flop']].strip(): round(1.0 - _num(row[idx['check']]) / 100.0, 6)
            for row in tbl['linhas']}


def fidelity_cells():
    """(1) PARTE B: cada célula de `DEFENSE_35` pareada com a base do guia (cap.6); base=None se
    a base não foi achada. (A') PARTE A: as freq de c-bet entram com base=None + nota de
    DERIVAÇÃO (IP cap.2 × 0,8) — fora da fidelidade direta, por construção."""
    guia = load_guia_defense35()
    for tex, ours in bp.DEFENSE_35.items():
        g = (guia or {}).get(_TEX_GUIA_B[tex]) if guia else None
        for f in _B_FIELDS:
            yield dict(id=f"B/{tex}/{f}", ours=float(ours[f]),
                       base=(None if g is None else float(g[f])))
    # PARTE A: derivação -> FORA da fidelidade (base=None, com nota)
    for tex in cp.TEXTURE_CBET:
        yield dict(id=f"A_freq/{tex}", ours=float(cp.TEXTURE_CBET[tex]['bet_freq']),
                   base=None, note='derivacao: IP cap.2 x 0,8 (nao e fidelidade de fonte)')


# classes/stacks representativos da PARTE A (value-puro, split por freq, check-puro).
_A_CLASSES = (cp.C_SET, cp.C_AIR_BACKDOOR, cp.C_TOP_PAIR_GOOD, cp.C_SECOND_PAIR, cp.C_AIR)
_A_STACKS = (25, 50, 100)
_B_SIZES = (35, 55)


def convergence_nodes():
    """(2) Nós da política, dist normalizada sobre as próprias ações. PARTE B (textura × size)
    e PARTE A (textura × classe × stack)."""
    for tex in bp.DEFENSE_35:
        for size in _B_SIZES:
            dist, _ = bp.defense_distribution(tex, size)
            yield dict(id=f"B/{tex}/{size}pct", dist=cp._normalize(dist))
    for tex in cp.TEXTURE_CBET:
        for hc in _A_CLASSES:
            for stk in _A_STACKS:
                dist, _ = cp.cbet_distribution(tex, hc, stk)
                yield dict(id=f"A/{tex}/{hc}/{stk}bb", dist=cp._normalize(dist))


def ledger_entries():
    """(3) Exercita os caminhos de magnitude PENDENTE-S0 (contínuos NEUTROS) do overlay/ICM das
    duas pontas e devolve o que foi logado, com `kind` = nome do efeito, p/ a S0 reconstruir as
    magnitudes. Só os efeitos CONTÍNUOS (neutros) entram no ledger."""
    entries = []
    base_def = {'fold': 0.35, 'call': 0.44, 'raise': 0.21}
    for prof in (ov.PROFILE_STATION, ov.PROFILE_NIT, ov.PROFILE_MANIAC, ov.PROFILE_UNKNOWN):
        ov.apply_defender_overlay(base_def, prof, log=entries)
    ov.apply_icm_defender(base_def, 0.5, log=entries)
    base_agg = dict(check=0.6, bet=0.4)
    ov.apply_aggressor_overlay(base_agg, ov.PROFILE_STATION, is_thin_value=True, log=entries)
    ov.apply_icm_aggressor(base_agg, 0.5, combo_is_bluff=True, log=entries)
    out = []
    for e in entries:
        if e.get('mode') == 'continuo':          # só magnitudes neutras (PENDENTE-S0)
            d = dict(e)
            d['kind'] = e.get('effect', '?')
            out.append(d)
    return out


# ---- DERIVAÇÃO (A'): conferida à parte do núcleo (não é fidelidade de fonte) ----
def check_derivation(path=None, *, tol=ra.FIDELITY_TOL):
    """Confere que `TEXTURE_CBET.bet_freq` = média(IP cap.2) × OOP_CBET_FACTOR. Devolve dict
    com checked/mismatches/available. É DERIVAÇÃO (não fidelidade), por isso fora de `run`."""
    ip = load_guia_cap2_ip(path)
    if ip is None:
        return dict(available=False, checked=0, mismatches=[], factor=cp.OOP_CBET_FACTOR)
    checked, mism = 0, []
    for tex, srcs in cp._TEX_TO_CAP2.items():
        vals = [ip[_CAP2_KEY_TO_GUIA[s]] for s in srcs]
        expected = (sum(vals) / len(vals)) * cp.OOP_CBET_FACTOR
        ours = float(cp.TEXTURE_CBET[tex]['bet_freq'])
        checked += 1
        if abs(ours - expected) > tol:
            mism.append(dict(texture=tex, ours=ours, expected=round(expected, 6),
                             delta=round(ours - expected, 6)))
    return dict(available=True, checked=checked, mismatches=mism,
                factor=cp.OOP_CBET_FACTOR, kind='derivacao')


if __name__ == '__main__':
    print(ra.format_report(ra.run(__import__(__name__))))
    d = check_derivation()
    print(f"(A') DERIVAÇÃO IP cap.2 x {d['factor']}: conferidas {d['checked']} | "
          f"fora {len(d['mismatches'])} (derivação, nao fidelidade)")
