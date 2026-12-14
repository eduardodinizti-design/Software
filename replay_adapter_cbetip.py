"""ADAPTER do motor C-BET EM POSIÇÃO (BTN×BB) para o auditor de replay GENÉRICO
(`replay_auditor.py`). O núcleo do auditor é IDÊNTICO entre as 7 famílias; só este adapter é
específico do c-bet IP. Expõe: NAME, ACTIONS, sampler, fidelity_cells(), convergence_nodes(),
ledger_entries().

(A) fidelity_cells = REGRA-MÃE 40bb (CLASS_TABLE_40, 15 classes; TEXTURE_TABLE_40, 6 texturas;
    check / aposta_pequena(35%) / aposta_grande(55%)) × a TABELA-RESUMO do cap.2 extraída
    independentemente do PDF pela S0 (`guia_base/tabelas_solver.json` :: cap2_cbet_em_posicao).
    63 células. As 2 linhas EXTRA da tabela S0 sem classe na regra-mãe ('Par baixo + draw',
    'Duas pontas'/OESD) entram como 'sem contraparte' (base=None -> puladas; sugestão v2 de
    virarem nós próprios — hoje dobram em low_pair / combo_draw).
"""
from __future__ import annotations

import json
import os

import cbet_ip_policy as cp
import replay_auditor as ra

NAME = 'cbet_ip'
ACTIONS = cp._ACTIONS                     # ('check','small','big')

# base do guia (S0) — worktree da S0 ou já mergeada no repo.
_GUIA_CANDIDATES = (
    r"C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json",
    os.path.join(os.path.dirname(__file__), "guia_base", "tabelas_solver.json"),
    os.path.join(os.path.dirname(__file__), "..", "wt-guia-base", "guia_base",
                 "tabelas_solver.json"),
)

# rótulo da classe na tabela S0 -> chave canônica da CLASS_TABLE_40 (15 classes).
_CLASS_LABEL_MAP = {
    'Sequencia ou melhor': 'straight_plus', 'Trinca / set': 'set', 'Dois pares': 'two_pair',
    'Overpair': 'overpair', 'Top pair kicker bom': 'tp_good_kicker',
    'Top pair kicker fraco': 'tp_weak_kicker', 'Par medio + draw': 'mid_pair_draw',
    'Par medio (2o par)': 'mid_pair', 'Par baixo': 'low_pair', 'Combo draw': 'combo_draw',
    'Flush draw': 'flush_draw', 'Gutshot': 'gutshot', 'A-high sem draw': 'a_high',
    '2 overcards': 'two_overcards', 'Sem par, sem draw': 'air',
}
# rótulo da textura na tabela S0 -> chave canônica da TEXTURE_TABLE_40 (6 texturas).
_TEXTURE_LABEL_MAP = {
    'A-alto': 'a_high', 'K/Q-alto': 'k_q', 'J/T-alto': 'j_t',
    'Baixo (9 ou menos)': 'low', 'Pareado': 'paired', 'Monotone': 'monotone',
}
# coluna da tabela S0 -> ação da regra-mãe.
_FIELD_MAP = (('check', 'check'), ('aposta_pequena', 'small'), ('aposta_grande', 'big'))


def sampler(dist, seed):
    acao, _rec = cp.sample_action(dist, seed=seed)
    return acao


def _find_guia(path=None):
    for p in ((path,) if path else _GUIA_CANDIDATES):
        if p and os.path.isfile(p):
            return p
    return None


def _num(s):
    """'35%' -> 35.0 ; '3,0%' -> 3.0 ; '' / None / '—' -> 0.0. NÃO divide (load divide /100)."""
    s = ('' if s is None else str(s)).strip().replace('%', '').replace(',', '.').strip()
    if s in ('', '\ufffd', '—', '-'):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def load_guia_cap2(path=None):
    """Lê a tabela-resumo do cap.2 da S0. Devolve dict com 'classe'{canon:{check,small,big}},
    'textura'{...} e 'classe_extra'[labels sem contraparte na regra-mãe]. None se não achar.
    Frequências do guia em % -> /100."""
    p = _find_guia(path)
    if not p:
        return None
    cap2 = json.load(open(p, encoding='utf-8'))['cap2_cbet_em_posicao']
    out = dict(classe={}, textura={}, classe_extra=[])

    def _rows(subkey):
        tbl = cap2[subkey]
        return tbl['linhas'], {c: i for i, c in enumerate(tbl['colunas'])}

    rows, cols = _rows('40bb_cbet_BTN_por_classe')
    for row in rows:
        label = row[cols['sua_mao']]
        canon = _CLASS_LABEL_MAP.get(label)
        if canon is None:
            out['classe_extra'].append(label)
            continue
        out['classe'][canon] = {field: _num(row[cols[gcol]]) / 100.0 for gcol, field in _FIELD_MAP}
    rows, cols = _rows('40bb_cbet_BTN_por_textura')
    for row in rows:
        canon = _TEXTURE_LABEL_MAP.get(row[cols['flop']])
        if canon is None:
            continue
        out['textura'][canon] = {field: _num(row[cols[gcol]]) / 100.0 for gcol, field in _FIELD_MAP}
    return out


def fidelity_cells():
    """Pareia cada célula da REGRA-MÃE 40bb (classe + textura) com a tabela-resumo do cap.2 (S0).
    base=None se a base não for achada. Emite também as 2 linhas EXTRA da tabela S0 sem classe na
    regra-mãe como 'sem contraparte' (base=None), preservando a nota/sugestão v2."""
    guia = load_guia_cap2()
    for axis, axis_key, mother in (('classe', 'classe', cp.CLASS_TABLE_40),
                                   ('textura', 'textura', cp.TEXTURE_TABLE_40)):
        for key, cell in mother.items():
            g = (guia or {}).get(axis_key, {}).get(key) if guia else None
            for _gcol, field in _FIELD_MAP:
                yield dict(id="%s/%s/%s" % (axis, key, field), ours=float(cell[field]),
                           base=(None if g is None else float(g[field])))
    # linhas EXTRA na tabela S0 (17 classes) sem classe na regra-mãe (15): 'sem contraparte'/v2.
    for label in (guia.get('classe_extra', []) if guia else []):
        yield dict(id="classe_extra/%s" % label, ours=None, base=None,
                   note='linha da tabela S0 sem classe na regra-mãe (sugestão v2)')


def convergence_nodes():
    """Nós = classe×stack e textura×stack (stacks 25/40/100)."""
    for s in (25, 40, 100):
        for cls in cp.CLASS_TABLE_40:
            yield dict(id="classe/%s/%dbb" % (cls, s), dist=cp.class_distribution(cls, s))
        for tx in cp.TEXTURE_TABLE_40:
            yield dict(id="textura/%s/%dbb" % (tx, s), dist=cp.texture_distribution(tx, s))


def ledger_entries():
    """Exercita os caminhos de magnitude PENDENTE-S0 (overlay nit/maníaco + ICM com blefe) e
    devolve o que foi LOGADO (efeitos neutros), reconstruível p/ a calibração S0 (critério 3).
    Cada entrada ganha um 'kind'. Se não houvesse PENDENTE-S0, devolveria [] declarado."""
    entries = []
    bluff = cp.class_distribution('air', 40)       # classe de blefe
    mid = cp.class_distribution('mid_pair', 40)    # classe do meio
    # overlay nit (expande blefe em seco/alto) — neutro + log
    lg = {}
    cp.apply_profile_overlay(bluff, cp.PROFILE_NIT, class_is_bluff=True, class_role='middle',
                             texture_dry_high=True, log=lg)
    if lg.get('pending') == 'S0':
        entries.append(dict(kind=lg['overlay'], **lg))
    # overlay maníaco corta blefe — neutro + log
    lg = {}
    cp.apply_profile_overlay(bluff, cp.PROFILE_MANIAC, class_is_bluff=True, class_role='middle',
                             log=lg)
    if lg.get('pending') == 'S0':
        entries.append(dict(kind=lg['overlay'], **lg))
    # overlay maníaco: o meio aposta menos — neutro + log
    lg = {}
    cp.apply_profile_overlay(mid, cp.PROFILE_MANIAC, class_is_bluff=False, class_role='middle',
                             log=lg)
    if lg.get('pending') == 'S0':
        entries.append(dict(kind=lg['overlay'], **lg))
    # ICM rampa (blefe primeiro) — neutro + log
    lg = {}
    cp.apply_icm_discount(bluff, 0.5, class_is_bluff=True, log=lg)
    if lg.get('pending') == 'S0':
        entries.append(dict(kind='icm_' + lg['icm'], **lg))
    return entries


if __name__ == '__main__':
    print(ra.format_report(ra.run(__import__(__name__))))
