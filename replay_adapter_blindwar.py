"""ADAPTER do motor BLIND WAR para o auditor de replay GENÉRICO (`replay_auditor.py`).
O núcleo do auditor é IDÊNTICO (byte a byte) entre as 7 famílias; só este adapter é específico
do blind war. Expõe: NAME, ACTIONS, sampler, fidelity_cells(), convergence_nodes(), ledger_entries().

Particularidade do blind war: tem TRÊS spots com espaços de ação DIFERENTES (SB abre / BB vs
limp / SB vs iso). Para caber no auditor genérico (um ACTIONS + um sampler), usamos o espaço de
ação UNIFICADO (união dos três); em cada nó só as ações daquele spot têm massa, o resto = 0.

Divergências spec↔PDF REPORTADAS (preservadas; ver `NOTES` e o laudo — não "corrigidas"):
  (1) o guia S0 tem um 4º grupo solver "BB contra o raise do SB" (Fold/Call/3bet/All-in) que a
      política NÃO transcreve como tabela — o §5 roteia à defesa BB×open (`sb_raise_defense`).
  (2) banda de iso size: spec 3-3,5× o limp vs guia S0 extraído até 4× (iso 4bb a 100bb).
"""
from __future__ import annotations

import json
import os

import blindwar_policy as bw
import blindwar_overlay as ov
import replay_auditor as ra

NAME = 'blindwar'

# Espaço de ação UNIFICADO (união dos 3 spots) — ordem fixa p/ determinismo do sampler.
ACTIONS = ('fold', 'limp', 'raise', 'all_in', 'check', 'iso',
           'limp_fold', 'limp_call', 'limp_raise', 'limp_shove')

# base do guia (S0) — worktree da S0 ou já mergeada no repo.
_GUIA_CANDIDATES = (
    r"C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json",
    os.path.join(os.path.dirname(__file__), "guia_base", "tabelas_solver.json"),
    os.path.join(os.path.dirname(__file__), "..", "wt-guia-base", "guia_base",
                 "tabelas_solver.json"),
)

# grupo do guia (coluna 'no') -> chave do spot nas tabelas-mãe.
_GROUP_MAP = {
    'SB abre a acao': 'sb_open',
    'BB contra o limp': 'bb_vs_limp',
    'SB contra o isolamento': 'sb_vs_iso',
}
_GROUP_NOT_TRANSCRIBED = 'BB contra o raise do SB'   # (1) — roteado à defesa BB×open (§5)
# ação do guia (coluna 'acao') -> chave do dict da tabela-mãe, por spot.
_ACTION_MAP = {
    'sb_open':    {'Fold': 'fold', 'Limp': 'limp', 'Raise': 'raise', 'All-in': 'all_in'},
    'bb_vs_limp': {'Check': 'check', 'Isola': 'iso', 'All-in': 'all_in'},
    'sb_vs_iso':  {'Limp-fold': 'limp_fold', 'Limp-call': 'limp_call',
                   'Limp-raise': 'limp_raise', 'Limp-shove': 'limp_shove'},
}
_STACKS = (25, 40, 100)

# Divergências reportadas (preservadas p/ o laudo/testes).
NOTES = (
    "grupo solver 'BB contra o raise do SB' (Fold/Call/3bet/All-in) existe no guia S0 mas NÃO é "
    "transcrito como tabela — o §5 roteia à defesa BB×open (sb_raise_defense).",
    "banda de iso size: spec = 3-3,5× o limp; guia S0 extraiu iso 3bb (25/40bb) e 4bb (100bb) "
    "-> o 100bb (4×) fica acima da banda da spec. Reportado, não corrigido.",
)


def sampler(dist, seed):
    acao, _rec = bw.sample_action(dist, ACTIONS, seed=seed)
    return acao


def _find_guia(path=None):
    for p in ((path,) if path else _GUIA_CANDIDATES):
        if p and os.path.isfile(p):
            return p
    return None


def _num(s):
    """'60%' -> 0.60 ; '1%' -> 0.01 ; '—'/'\\ufffd'/'' -> 0.0. Frequências do guia em % -> /100."""
    s = (s or '').strip().replace('%', '').replace(',', '.').strip()
    if s in ('', '\ufffd', '—', '-'):
        return 0.0
    try:
        return float(s) / 100.0
    except ValueError:
        return 0.0


def load_guia_cap16(path=None):
    """Lê cap16_blind_war da base da S0 -> {spot: {stack: {acao: fração}}}. None se não achar."""
    p = _find_guia(path)
    if not p:
        return None
    t = json.load(open(p, encoding='utf-8'))
    tbl = t['cap16_blind_war']['solver_preflop_SB_vs_BB_pct_das_maos']
    idx = {c: i for i, c in enumerate(tbl['colunas'])}
    out = {}
    for row in tbl['linhas']:
        spot = _GROUP_MAP.get(row[idx['no']])
        if spot is None:
            continue
        key = _ACTION_MAP[spot].get(row[idx['acao']])
        if key is None:
            continue
        for st in _STACKS:
            out.setdefault(spot, {}).setdefault(st, {})[key] = _num(row[idx['%dbb' % st]])
    return out


def fidelity_cells():
    """Pareia cada célula das 3 tabelas SOLVER (§2/§3/§4) com a base do guia (S0, cap16). 33
    células; base=None se a base não for encontrada (pulada, não discrepância)."""
    guia = load_guia_cap16()
    for spot in ('sb_open', 'bb_vs_limp', 'sb_vs_iso'):
        table, _actions = bw.SPOTS[spot]
        for st in _STACKS:
            g = (guia or {}).get(spot, {}).get(st) if guia else None
            for key in _ACTION_MAP[spot].values():
                yield dict(id="%s/%dbb/%s" % (spot, st, key),
                           ours=float(table[st].get(key, 0.0)),
                           base=(None if g is None else float(g.get(key, 0.0))))


def convergence_nodes():
    """9 nós (3 spots × 3 stacks); dist no espaço UNIFICADO (ações ausentes = 0)."""
    for spot in ('sb_open', 'bb_vs_limp', 'sb_vs_iso'):
        table, _actions = bw.SPOTS[spot]
        for st in _STACKS:
            yield dict(id="%s/%dbb" % (spot, st),
                       dist=bw._normalize(table[st], ACTIONS))


def ledger_entries():
    """Exercita os caminhos de magnitude NEUTRA (PENDENTE-S0) do overlay/ICM e devolve o log —
    reconstruível p/ a calibração S0 (critério 3). Perfis: station/nit (iso), maníaco (trap),
    ICM com combo de VALOR (crossover do valor adiado)."""
    ov.OVERLAY_EFFECT_LOG.clear()
    base_bb = bw.interpolate_distribution('bb_vs_limp', 100)
    base_sb = bw.interpolate_distribution('sb_vs_iso', 100)
    ov.apply_bb_iso_overlay(base_bb, ov.PROFILE_STATION, '72o')
    ov.apply_bb_iso_overlay(base_bb, ov.PROFILE_NIT, '72o')
    ov.apply_sb_response_overlay(base_sb, ov.PROFILE_MANIAC)
    ov.apply_bubble_icm(base_bb, 'bb_vs_limp', 0.5, combo='AA')   # valor -> crossover PENDENTE-S0
    return list(ov.OVERLAY_EFFECT_LOG)


if __name__ == '__main__':
    print(ra.format_report(ra.run(__import__(__name__))))
