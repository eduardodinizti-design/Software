"""ADAPTER do motor 3BET para o auditor de replay GENÉRICO (`replay_auditor.py`).
O núcleo do auditor é idêntico entre as 7 famílias; só este adapter é específico do 3bet.
Expõe: NAME, ACTIONS, sampler, fidelity_cells(), convergence_nodes(), ledger_entries().

NATUREZA DO 3BET: pouca TABELA de solver. O conteúdo numérico AUDITÁVEL contra a base do
guia é a tabela de breakeven por size do cap.1 (§1.1 `BREAKEVEN_BLUFF` ×
`cap1_fundamentos.1.2_matematica_de_cada_size`) — 10 células (5 sizes × fold/equity). O resto
(THREEBET_BLUFF_BREAKEVEN, sizes 3bet/4bet §2, SPR do pote de 3bet, composição em FAIXA) entra
com base=None ("sem contraparte") — preservado no laudo, nunca comparado."""
from __future__ import annotations

import json
import os

import threebet_policy as tp
import threebet_defense as td
import threebet_postflop as pf
import replay_auditor as ra

NAME = '3bet'
ACTIONS = tp._ACTIONS                     # ('fold','call','sized','all_in')

# base do guia (S0) — worktree da S0 ou já mergeada no repo.
_GUIA_CANDIDATES = (
    r"C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json",
    os.path.join(os.path.dirname(__file__), "guia_base", "tabelas_solver.json"),
    os.path.join(os.path.dirname(__file__), "..", "wt-guia-base", "guia_base",
                 "tabelas_solver.json"),
)


def sampler(dist, seed):
    acao, _rec = tp.sample_action(dist, seed=seed)
    return acao


def _find_guia(path=None):
    for p in ((path,) if path else _GUIA_CANDIDATES):
        if p and os.path.isfile(p):
            return p
    return None


def _num(s):
    """'25%' -> 25.0 ; '3,0%' -> 3.0 ; '—'/'' -> None. NÃO divide (o loader divide /100)."""
    s = (str(s) if s is not None else '').strip().replace('%', '').replace(',', '.').strip()
    if s in ('', '\ufffd', '—', '-'):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def load_guia_breakeven(path=None):
    """cap1_fundamentos.1.2 -> {size_int: {fold_needed, equity}} (frações). None se não achou."""
    p = _find_guia(path)
    if not p:
        return None
    with open(p, encoding='utf-8') as fh:
        t = json.load(fh)
    tbl = t.get('cap1_fundamentos', {}).get('1.2_matematica_de_cada_size')
    if not tbl:
        return None
    idx = {c: i for i, c in enumerate(tbl['colunas'])}
    out = {}
    for row in tbl['linhas']:
        size = _num(row[idx['aposta_pct_do_pote']])
        if size is None:
            continue
        fold = _num(row[idx['o_blefe_precisa_de_fold_em']])
        eq = _num(row[idx['equity_para_pagar']])
        out[int(round(size))] = dict(
            fold_needed=(fold / 100.0 if fold is not None else None),
            equity=(eq / 100.0 if eq is not None else None))
    return out


# Itens de §1/§2/§3 SEM contraparte na tabela do guia (base=None -> preservados no laudo).
_NO_COUNTERPART = (
    ('THREEBET_BLUFF_BREAKEVEN/fold_needed_pure', tp.THREEBET_BLUFF_BREAKEVEN['fold_needed_pure']),
    ('THREEBET_BLUFF_BREAKEVEN/fold_needed_with_equity',
     tp.THREEBET_BLUFF_BREAKEVEN['fold_needed_with_equity']),
    ('THREEBET_BASE_MULT/ip', tp.THREEBET_BASE_MULT['ip']),
    ('THREEBET_BASE_MULT/oop', tp.THREEBET_BASE_MULT['oop']),
    ('FOURBET_MULT/ip_mid', sum(tp.FOURBET_MULT['ip']) / 2.0),
    ('FOURBET_MULT/oop_mid', sum(tp.FOURBET_MULT['oop']) / 2.0),
    ('spr_3bet/40bb(pote de 3bet, != SPR de SRP do guia)', tp.spr_3bet(40)['spr']),
    ('spr_3bet/100bb(pote de 3bet, != SPR de SRP do guia)', tp.spr_3bet(100)['spr']),
    ('composicao_jam_sized/OOP_40bb(faixa/construcao)',
     tp.interpolate_composition(False, 40)['all_in']),
    ('BLUFF_BASE_FREQ(PENDENTE-S0, faixa 10-20%)', tp.BLUFF_BASE_FREQ),
)


def fidelity_cells():
    """§1.1 breakeven por size × cap.1 do guia (10 células com base). Depois, os itens sem
    contraparte com base=None (preservados no laudo, nunca comparados)."""
    guia = load_guia_breakeven()
    for size in sorted(tp.BREAKEVEN_BLUFF):
        cell = tp.BREAKEVEN_BLUFF[size]
        g = (guia or {}).get(int(size))
        yield dict(id=f"breakeven/{size}%/fold_needed", ours=float(cell['fold_needed']),
                   base=(None if not g else g['fold_needed']))
        yield dict(id=f"breakeven/{size}%/equity_to_call", ours=float(cell['equity_to_call']),
                   base=(None if not g else g['equity']))
    for cid, ours in _NO_COUNTERPART:
        yield dict(id=cid, ours=float(ours), base=None,
                   note='sem contraparte na tabela do guia (cap.1)')


# ------------------------------------------------------------------------------------
# Nós de convergência: distribuições REAIS do motor (pré + defesa + pós-flop), deduplicadas.
# ------------------------------------------------------------------------------------
_PRE_COMBOS = ('AA', 'KK', 'QQ', 'JJ', 'TT', '99', '66', 'AKo', 'AQo', 'AQs',
               'AJs', 'KQs', 'JTs', 'A4s', 'A2s', '72o')
_DEF_OPEN = ('AA', 'KK', 'QQ', 'JJ', 'TT', '99', '77', '44', 'AKs', 'AQs', 'AJs', 'KQs', 'AQo')
_VS4_COMBOS = ('AA', 'KK', 'QQ', 'AKs', 'JJ', 'TT', 'AQo', 'A4s', 'KJs')
_FIELDS = ('reg', 'bot_overfolder', 'station', 'unknown', 'friend', 'nit', 'maniac')
_PROFS = ('reg', 'station', 'nit', 'maniac')
_BOARDS = (dict(high=True, paired=False, connected=False, dry=True),
           dict(high=False, paired=False, connected=True, dry=False))


def convergence_nodes():
    seen = set()

    def emit(label, dist, keys):
        sig = tuple(sorted((k, round(float(dist.get(k, 0.0)), 6)) for k in keys))
        if sig in seen:
            return None
        seen.add(sig)
        return dict(id=label, dist={k: float(dist.get(k, 0.0)) for k in keys})

    for opener in ('UTG', 'CO'):
        for ip in (True, False):
            for stack in (20, 30, 40, 60, 100):
                for combo in _PRE_COMBOS:
                    for field in _FIELDS:
                        r = tp.decide_3bet(opener, ip, stack, combo, field=field,
                                           seed=0, eff_stack_bb=stack)
                        nd = emit(f"3bet/{opener}/{'IP' if ip else 'OOP'}/{stack}bb/{combo}/{field}",
                                  r['distribution'], ACTIONS)
                        if nd:
                            yield nd
                for combo in _DEF_OPEN:
                    for prof in _PROFS:
                        for stack in (20, 40, 100):
                            r = td.facing_3bet(opener, ip, stack, combo,
                                               villain_profile=prof, seed=0, eff_stack_bb=stack)
                            nd = emit(f"vs3bet/{opener}/{'IP' if ip else 'OOP'}/{stack}bb/{combo}/{prof}",
                                      r['distribution'], ACTIONS)
                            if nd:
                                yield nd
    for ip in (True, False):
        for stack in (20, 40, 100):
            for combo in _VS4_COMBOS:
                for prof in ('reg', 'station', 'maniac'):
                    for price_ok in (False, True):
                        for min_4bet in (False, True):
                            r = td.facing_4bet(ip, stack, combo, villain_profile=prof,
                                               seed=0, price_ok=price_ok, min_4bet=min_4bet)
                            nd = emit(f"vs4bet/{'IP' if ip else 'OOP'}/{stack}bb/{combo}/{prof}/"
                                      f"p{int(price_ok)}m{int(min_4bet)}",
                                      r['distribution'], ACTIONS)
                            if nd:
                                yield nd


def ledger_entries():
    """Exercita os caminhos de magnitude PENDENTE-S0 (overlay bot_overfolder + rampa de ICM)
    e devolve o que foi logado — reconstruível p/ a calibração S0 (critério 3). As regras
    DETERMINÍSTICAS (station->blefe 0, friend->sem 3bet) NÃO entram no ledger de pendências."""
    log = []
    bluff = dict(fold=0.85, call=0.0, sized=0.05, all_in=0.10)
    # overlay de magnitude neutra (bot_overfolder expandiria o blefe) -> bluff_expand_suppressed
    for stack in (20, 40, 100):
        tp.apply_field_overlay(bluff, tp.FIELD_BOT_OVERFOLDER, combo_is_bluff=True,
                               effect_log=log)
    # rampa de ICM neutra (blefe sai primeiro; valor só acima de 0,5) -> icm_cut_suppressed
    tp.apply_icm_discount(bluff, 0.5, combo_is_bluff=True, effect_log=log)
    tp.apply_icm_discount(dict(fold=0.0, call=0.0, sized=0.0, all_in=1.0), 0.75,
                          combo_is_bluff=False, effect_log=log)
    return log


if __name__ == '__main__':
    print(ra.format_report(ra.run(__import__(__name__))))
