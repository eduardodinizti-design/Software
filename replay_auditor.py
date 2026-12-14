"""AUDITOR DE REPLAY — sistema de 3bet (passo S1, pré-requisito de qualquer arme).

OFFLINE / STANDALONE / SOMBRA: não toca o cérebro vivo nem arma nada. IMPACTO EM DECISÃO = 0.
Espelha o `replay_auditor.py` do squeeze, adaptado à natureza do 3bet (pouca TABELA de solver;
o conteúdo numérico auditável é o cap.1: breakeven por size). Faz dois tipos de auditoria:

  (A) FIDELIDADE DE FONTE — compara os números de §1/§2 que vieram do CAP.1 do guia contra a
      base extraída INDEPENDENTEMENTE do PDF pela S0 (`guia_base/tabelas_solver.json` ::
      cap1_fundamentos). Hoje tem contraparte: a TABELA DE BREAKEVEN por size (§1.1 ->
      1.2_matematica_de_cada_size): fold necessário e equity para pagar, célula a célula.
      UNIDADE: '%' -> /100. Onde NÃO há contraparte (freqs publicadas em faixa, construção,
      sizes §2, SPR do pote de 3bet) marcamos "sem contraparte" — nunca inventamos comparação.
      Divergência real é REPORTADA (nunca "corrigida" sozinho).

  (B) CONVERGÊNCIA DO AMOSTRADOR — frequência REALIZADA × frequência da POLÍTICA (doutrina §8):
      por NÓ das distribuições do motor (decide_3bet / facing_3bet / facing_4bet / pós-flop),
      sorteia N vezes e confere que a frequência empírica converge p/ a política dentro de tol.

CAVEAT sobre §1.3 SPR: a tabela do guia (1.3_SPR_por_stack_em_pote_de_open_e_call) é o SPR do
pote de OPEN+CALL (single-raised), ~3,5-4 a 20bb, ~14 a 100bb. O nosso `spr_3bet` é o SPR do
pote de 3BET (bem menor: ~1,25 a 40bb, ~3 a 100bb). São POTES DIFERENTES -> SEM CONTRAPARTE
(não comparamos; só registramos a distinção).

Uso: `python replay_auditor.py` imprime o laudo. `audit_all()` devolve o dicionário do laudo.
"""
from __future__ import annotations

import json
import os

import threebet_policy as tp
import threebet_defense as td
import threebet_postflop as pf

# Onde a base do guia (S0) pode estar — worktree da S0 ou já mergeada no repo.
_GUIA_CANDIDATES = (
    r"C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json",
    os.path.join(os.path.dirname(__file__), "guia_base", "tabelas_solver.json"),
    os.path.join(os.path.dirname(__file__), "..", "wt-guia-base", "guia_base",
                 "tabelas_solver.json"),
)


def find_guia(guia_path=None):
    for p in ((guia_path,) if guia_path else _GUIA_CANDIDATES):
        if p and os.path.isfile(p):
            return p
    return None


def _num(s):
    """'25%' -> 0.25 ; '3,0%' -> 0.03 ; '' / '—' -> None."""
    s = (str(s) if s is not None else '').strip().replace('%', '').replace(',', '.').strip()
    if s in ('', '\ufffd', '—', '-'):
        return None
    try:
        return float(s)
    except ValueError:
        return None


# ------------------------------------------------------------------------------------
# (A) FIDELIDADE DE FONTE — §1.1 breakeven × guia cap1 (1.2_matematica_de_cada_size).
# ------------------------------------------------------------------------------------
def load_guia_breakeven(guia_path=None):
    """Lê a tabela de breakeven do cap.1 da base da S0 -> {size_int: {fold_needed, equity}}.
    Percentuais convertidos p/ fração. None se a base não for encontrada."""
    path = find_guia(guia_path)
    if not path:
        return None
    with open(path, encoding='utf-8') as fh:
        t = json.load(fh)
    cap1 = t.get('cap1_fundamentos', {})
    tbl = cap1.get('1.2_matematica_de_cada_size')
    if not tbl:
        return None
    cols = tbl['colunas']
    idx = {c: i for i, c in enumerate(cols)}
    cs = idx['aposta_pct_do_pote']
    cf = idx['o_blefe_precisa_de_fold_em']
    ce = idx['equity_para_pagar']
    out = {}
    for row in tbl['linhas']:
        size = _num(row[cs])
        if size is None:
            continue
        out[int(round(size))] = dict(
            fold_needed=_num(row[cf]) / 100.0 if _num(row[cf]) is not None else None,
            equity=_num(row[ce]) / 100.0 if _num(row[ce]) is not None else None,
        )
    return out


def audit_source_fidelity(*, tol=5e-4, guia_path=None):
    """Compara os números de §1 que vieram do cap.1 (breakeven por size) contra a base do guia,
    célula a célula onde HÁ contraparte. Devolve dict com 'checked', 'mismatches',
    'no_counterpart' (itens sem contraparte na tabela, listados e NÃO comparados) e 'available'."""
    guia = load_guia_breakeven(guia_path)
    no_counterpart = [
        dict(item='THREEBET_BLUFF_BREAKEVEN (§1.1, 3bet-específico ~65-70%/55%)',
             motivo='cálculo do spot de 3bet, não é célula da tabela genérica de size'),
        dict(item='THREEBET_BASE_MULT / FOURBET_MULT (§2 sizes 3x/4x, 2,2-3x)',
             motivo='cap.1 não traz tabela de SIZE de 3bet/4bet'),
        dict(item='spr_3bet (§1.3, pote de 3BET)',
             motivo='a tabela 1.3 do guia é SPR do pote de OPEN+CALL (single-raised) — pote '
                    'diferente; SPR do 3bet é menor. Sem contraparte.'),
        dict(item='composição jam/sized e massa de blefe (§3)',
             motivo='publicados em FAIXA / construção — não há célula de solver.'),
    ]
    if guia is None:
        return dict(available=False, checked=0, mismatches=[],
                    no_counterpart=no_counterpart, source=None)
    checked, mism = 0, []
    # §1.1 BREAKEVEN_BLUFF: fold_needed + equity_to_call por size, onde houver contraparte.
    for size, cell in sorted(tp.BREAKEVEN_BLUFF.items()):
        g = guia.get(int(size))
        if g is None:
            no_counterpart.append(dict(item='BREAKEVEN_BLUFF size=%d%%' % size,
                                       motivo='size ausente na tabela do guia'))
            continue
        pairs = (('fold_needed', cell['fold_needed'], g['fold_needed']),
                 ('equity_to_call', cell['equity_to_call'], g['equity']))
        for field, ours, theirs in pairs:
            if theirs is None:
                no_counterpart.append(dict(item='BREAKEVEN_BLUFF %d%% %s' % (size, field),
                                           motivo='coluna vazia no guia'))
                continue
            checked += 1
            if abs(float(ours) - float(theirs)) > tol:
                mism.append(dict(size=size, field=field, ours=float(ours),
                                 guia=float(theirs), delta=round(float(ours) - theirs, 6)))
    return dict(available=True, checked=checked, mismatches=mism,
                no_counterpart=no_counterpart, source=find_guia(guia_path))


# ------------------------------------------------------------------------------------
# (B) CONVERGÊNCIA — por nó das distribuições do motor, realizada × política (tol 0,02).
# ------------------------------------------------------------------------------------
_PRE_COMBOS = ('AA', 'KK', 'QQ', 'JJ', 'TT', '99', '66', 'AKo', 'AQo', 'AQs',
               'AJs', 'KQs', 'JTs', 'A4s', 'A2s', '72o')
_DEF_OPEN = ('AA', 'KK', 'QQ', 'JJ', 'TT', '99', '77', '44', 'AKs', 'AQs',
             'AJs', 'KQs', 'AQo')
_FIELDS = ('reg', 'bot_overfolder', 'station', 'unknown', 'friend', 'nit', 'maniac')
_BOARDS = (dict(high=True, paired=False, connected=False, dry=True),
           dict(high=False, paired=False, connected=True, dry=False))


def _collect_nodes():
    """Gera (kind, dist) de TODO o motor. kind='pre' usa tp.sample_action; 'post' usa
    pf.sample_postflop. Deduplica por assinatura p/ não re-sortear a mesma distribuição."""
    seen = set()
    nodes = []

    def add(kind, dist):
        sig = (kind, tuple(sorted((k, round(float(v), 6)) for k, v in dist.items()
                                  if float(v) > 0)))
        if sig in seen:
            return
        seen.add(sig)
        nodes.append(dict(kind=kind, dist=dict(dist)))

    for opener in ('UTG', 'CO'):
        for ip in (True, False):
            for stack in (20, 30, 40, 60, 100):
                for combo in _PRE_COMBOS:
                    for field in _FIELDS:
                        r = tp.decide_3bet(opener, ip, stack, combo, field=field,
                                           seed=0, eff_stack_bb=stack)
                        add('pre', r['distribution'])
                    # defesa: enfrentar 3bet
                for combo in _DEF_OPEN:
                    for prof in ('reg', 'station', 'nit', 'maniac'):
                        for stack in (20, 40, 100):
                            r = td.facing_3bet(opener, ip, stack, combo,
                                               villain_profile=prof, seed=0,
                                               eff_stack_bb=stack)
                            add('pre', r['distribution'])
    # defesa: enfrentar 4bet
    for ip in (True, False):
        for stack in (20, 40, 100):
            for combo in ('AA', 'KK', 'QQ', 'AKs', 'JJ', 'TT', 'AQo', 'A4s', 'KJs'):
                for prof in ('reg', 'station', 'maniac'):
                    for price_ok in (False, True):
                        for min_4bet in (False, True):
                            r = td.facing_4bet(ip, stack, combo, villain_profile=prof,
                                               seed=0, price_ok=price_ok,
                                               min_4bet=min_4bet)
                            add('pre', r['distribution'])
    # pós-flop
    for stack in (40, 100):
        for ip in (True, False):
            for board in _BOARDS:
                for hand in pf.HAND_CATS:
                    add('post', pf.aggressor_flop(stack, ip, board, hand)['distribution'])
                    add('post', pf.caller_flop(stack, ip, board, hand)['distribution'])
    return nodes


def audit_sampler_convergence(*, n=30000, tol=0.02):
    """Frequência REALIZADA × POLÍTICA por nó (deduplicado). Devolve pior delta e contagem."""
    nodes = _collect_nodes()
    worst = 0.0
    worst_at = None
    n_bad = 0
    for node in nodes:
        kind, dist = node['kind'], node['dist']
        if kind == 'pre':
            keys = tp._ACTIONS
            pol = tp._normalize({k: dist.get(k, 0.0) for k in keys})
            tally = {k: 0 for k in keys}
            for seed in range(n):
                a, _ = tp.sample_action(pol, seed=seed)
                tally[a] += 1
        else:
            keys = pf._PF_ACTIONS
            pol = pf._norm({k: dist.get(k, 0.0) for k in keys})
            tally = {k: 0 for k in keys}
            for seed in range(n):
                a, _ = pf.sample_postflop(pol, seed=seed)
                tally[a] += 1
        realized = {k: tally[k] / n for k in keys}
        dmax = max(abs(realized[k] - pol[k]) for k in keys)
        if dmax > worst:
            worst, worst_at = dmax, dict(kind=kind, policy=pol)
        if dmax > tol:
            n_bad += 1
    return dict(n=n, tol=tol, nodes=len(nodes), worst=round(worst, 4),
                worst_at=worst_at, n_over_tol=n_bad, all_ok=(n_bad == 0))


def audit_all(*, guia_path=None, sampler_n=30000):
    return dict(
        fidelity=audit_source_fidelity(guia_path=guia_path),
        convergence=audit_sampler_convergence(n=sampler_n),
    )


def _fmt(report):
    out = []
    f = report['fidelity']
    out.append("== (A) FIDELIDADE DE FONTE (§1 cap.1 × base do guia S0) ==")
    if not f['available']:
        out.append("  base do guia NÃO encontrada — fidelidade PULADA.")
    else:
        out.append("  fonte: %s" % f['source'])
        out.append("  células conferidas: %d | discrepâncias: %d"
                   % (f['checked'], len(f['mismatches'])))
        for m in f['mismatches']:
            out.append("  ! %s" % m)
        if not f['mismatches']:
            out.append("  -> TODAS as células com contraparte batem (prova dupla spec×PDF).")
    out.append("  sem contraparte (NÃO comparado):")
    for nc in f['no_counterpart']:
        out.append("    - %s :: %s" % (nc['item'], nc['motivo']))
    c = report['convergence']
    out.append("== (B) CONVERGÊNCIA DO AMOSTRADOR (n=%d, tol=%s, nós=%d) =="
               % (c['n'], c['tol'], c['nodes']))
    out.append("  pior |realizada - política|: %s | nós acima da tol: %d | todos ok: %s"
               % (c['worst'], c['n_over_tol'], c['all_ok']))
    return "\n".join(out)


if __name__ == '__main__':
    print(_fmt(audit_all()))
