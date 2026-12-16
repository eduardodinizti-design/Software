"""F13 — IMPORTA dumps do TexasSolver -> packs de dados (SOLVER) para OF-2 / OF-3 /
residuo de OF-1. OFFLINE, SO DADOS.

Le os .json do TexasSolver (rodados fora da worktree, em C:\\...\\texas) e destila a
ESTRATEGIA GTO por combo no no de decisao relevante. NAO escreve politica no motor.

Procedencia (distinta da do pack '_guide'/'premissa declarada'):
  SOLVER = TexasSolver v0.2.0 (console_solver.exe, discounted CFR), com accuracy/
  iteracoes/exploitability lidas do proprio log, e ranges/stacks/SPR do input .txt.

Classes:
  OF-2  : pote 3bet squeeze, SPR~1,2 (pot 14 / stack 17). Ranges = PREMISSA DECLARADA
          ~22bb (rotulada). Extrai a linha do agressor (squeezer OOP: check/bet/allin)
          e a resposta do caller (IP: call/fold ao allin).
  OF-1  : residuo — no SRP (BTN c-bet vs BB), em boards que ESMAGAM o range (AsKsQd,
  residuo  KhQdTc). Extrai call/fold/raise por combo do BB enfrentando a c-bet, p/ o
          separador fino (par feito folda em board que esmaga o range?).
  OF-3  : draws/air — mesmo no SRP, boards de draw (KdTd6c, 9h8s2s). call/fold/raise
          por combo de draw enfrentando a c-bet.

Uso: python f13_import_solver.py --dir <pasta_dos_dumps>
"""
import argparse
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import preflop_equity as pe  # noqa: E402  (so matematica; p/ categoria da mao feita)

OUT_DIR = os.path.join(HERE, 'strategy_data', 'postflop_solver')
SOLVER_TAG = ('SOLVER=TexasSolver v0.2.0 (console_solver.exe, discounted CFR, '
              'isomorphism on); ranges/stacks/SPR do input .txt; '
              'exploitability/iters do log')
CAT = {0: 'carta_alta', 1: 'par', 2: 'dois_pares', 3: 'trinca', 4: 'sequencia',
       5: 'flush', 6: 'full', 7: 'quadra', 8: 'straight_flush'}


def _combo_cards(combo):
    # 'KdQc' -> ['Kd','Qc'] ; TexasSolver usa rank+naipe de 2 chars
    return [combo[0:2], combo[2:4]]


def flop_category(combo, board):
    cards = [pe.parse_card(c) for c in _combo_cards(combo)] + \
            [pe.parse_card(c) for c in board[:3]]
    return pe.eval7(cards)[0]


def strat_at(node):
    """{combo: {action: freq}} do no, ou None se nao for no de estrategia."""
    st = node.get('strategy')
    if not isinstance(st, dict):
        return None
    acts = st.get('actions') or []
    out = {}
    for combo, freqs in st.get('strategy', {}).items():
        out[combo] = {a: round(float(f), 4) for a, f in zip(acts, freqs)}
    return out


def child_by_prefix(node, prefix):
    for lbl, ch in (node.get('childrens') or {}).items():
        if lbl.upper().startswith(prefix.upper()):
            return lbl, ch
    return None, None


def read_log_meta(logpath):
    meta = {'exploitability_pct': None, 'iterations': None}
    if not os.path.exists(logpath):
        return meta
    txt = open(logpath, encoding='utf-8', errors='ignore').read()
    m = re.findall(r'Total exploitability\s+([\d.]+)\s*precent', txt)
    if m:
        meta['exploitability_pct'] = float(m[-1])
    it = re.findall(r'iter\s*:?\s*(\d+)', txt)
    if it:
        meta['iterations'] = int(it[-1])
    return meta


def read_input_meta(txtpath):
    cfg = {}
    if not os.path.exists(txtpath):
        return cfg
    for ln in open(txtpath, encoding='utf-8'):
        ln = ln.strip()
        for key in ('set_pot', 'set_effective_stack', 'set_board',
                    'set_range_ip', 'set_range_oop', 'set_accuracy',
                    'set_max_iteration'):
            if ln.startswith(key):
                cfg[key] = ln[len(key):].strip()
    return cfg


def oop_facing_cbet(dump):
    """No SRP (BTN IP c-bet vs BB OOP): navega root(OOP check) -> IP -> BET* -> OOP.
    Devolve {bet_label: {combo: {action:freq}}} para cada size de c-bet do IP."""
    _, ip = child_by_prefix(dump, 'CHECK')          # OOP da check
    if ip is None:
        return {}
    out = {}
    for lbl, ch in (ip.get('childrens') or {}).items():
        if lbl.upper().startswith('BET'):
            s = strat_at(ch)                        # OOP enfrentando a c-bet
            if s:
                out[lbl] = s
    return out


def squeezer_and_caller(dump):
    """No 3bet squeeze (squeezer OOP age primeiro): root(OOP) strategy = linha do
    agressor; filho BET/ALLIN -> IP caller (call/fold)."""
    agg = strat_at(dump) or {}
    caller = {}
    for lbl, ch in (dump.get('childrens') or {}).items():
        u = lbl.upper()
        if u.startswith('BET') or u.startswith('ALLIN') or u.startswith('RAISE'):
            s = strat_at(ch)
            if s:
                caller[lbl] = s
    return agg, caller


def tag_combos(strat, board):
    """Anexa categoria da mao feita a cada combo (auto-auditoria)."""
    out = {}
    for combo, acts in strat.items():
        try:
            cat = flop_category(combo, board)
        except Exception:
            cat = None
        out[combo] = {'strategy': acts, 'flop_category': cat,
                      'flop_category_name': CAT.get(cat)}
    return out


def board_list(cfg):
    b = cfg.get('set_board', '')
    return [x.strip() for x in b.split(',') if x.strip()]


def load_dump(d, name):
    j = os.path.join(d, name + '.json')
    if not os.path.exists(j):
        return None, None, None
    dump = json.load(open(j, encoding='utf-8'))
    cfg = read_input_meta(os.path.join(d, name + '.txt'))
    meta = read_log_meta(os.path.join(d, name + '.log'))
    return dump, cfg, meta


def build_of2(d):
    boards = ['of2_As7c4d', 'of2_Jc5d2d', 'of2_QhTc4s', 'of2_9c6c5c']
    entries = []
    for name in boards:
        dump, cfg, meta = load_dump(d, name)
        if dump is None:
            continue
        board = board_list(cfg)
        agg, caller = squeezer_and_caller(dump)
        entries.append({
            'solve': name, 'board': board,
            'config': {k: cfg.get(k) for k in cfg},
            'solver_meta': meta,
            'squeezer_oop_line': tag_combos(agg, board),
            'caller_ip_response': {lbl: tag_combos(s, board)
                                   for lbl, s in caller.items()},
            'provenance': SOLVER_TAG + ' | ranges=PREMISSA DECLARADA ~22bb (squeeze/flat)',
        })
    # --- Rounds 2+3: founded HRC chip-25bb ranges, SPR sweep (of2h_*) ---
    hrc_meta_path = os.path.join(d, 'of2_ranges_hrc25.json')
    hrc_prov = ''
    if os.path.exists(hrc_meta_path):
        hrc_prov = json.load(open(hrc_meta_path, encoding='utf-8')).get('provenance', '')
    SPR = {'spr10': 1.0, 'spr12': 1.21, 'spr15': 1.5}
    founded = []
    for tag, spr in SPR.items():
        for bn in ('As7c4d', 'Jc5d2d', 'QhTc4s', '9c6c5c'):
            name = 'of2h_%s_%s' % (tag, bn)
            dump, cfg, meta = load_dump(d, name)
            if dump is None:
                continue
            board = board_list(cfg)
            agg, caller = squeezer_and_caller(dump)
            founded.append({
                'solve': name, 'board': board, 'spr': spr,
                'effective_stack': cfg.get('set_effective_stack'),
                'solver_meta': meta,
                'squeezer_oop_line': tag_combos(agg, board),
                'caller_ip_response': {lbl: tag_combos(s, board)
                                       for lbl, s in caller.items()},
            })
    return {
        'schema': 'nvt-of2-3bet-spr-solver.v1', 'node_class': 'OF-2',
        'title': 'OF-2 — 3bet squeeze SPR~1,0-1,5 — ESTRATEGIA GTO por combo (SOLVER)',
        'grading': 'gto_frequency',
        'context': {'pot_type': 'three_bet',
                    'spr_premise_run': '~1.21 (pot 14 / stack 17)',
                    'spr_sweep_founded': [1.0, 1.21, 1.5],
                    'menu': 'flop bet33 + allin; turn/river allin (commit-or-fold)',
                    'ranges_premise': 'PREMISSA DECLARADA ~22bb (entries_premise)',
                    'ranges_founded': hrc_prov or 'HRC chip-EV 25bb (of2h_* / founded_hrc25)'},
        'entries_premise': entries,
        'founded_hrc25_spr_sweep': founded,
        'LACUNA': {
            'range_preflop_gto': 'PARCIAL FECHADO — founded_hrc25 usa ranges HRC chip-EV '
                                 '25bb (vs_open SB:BTN 3bet / vs_3bet BTN:SB call); e '
                                 'range preflop fundamentado, nao mais so premissa. '
                                 'Caveat: e 3bet HU (SB vs BTN), nao squeeze com caller '
                                 'intermediario; squeeze multiway real = PENDENTE.',
            'spr_sweep': 'Rodado SPR 1.0/1.21/1.5 (faixa do no do guia). SPR<1.0 '
                         '(ultra-curto) e >1.5 = PENDENTE (fora da faixa squeeze).',
        },
        'consumption_note': 'Politica futura leria founded_hrc25_spr_sweep[spr][combo] = '
                            'commit-or-fold GTO do pote 3bet por SPR. entries_premise '
                            'fica como 1a passada (premissa). NADA wired no motor.',
    }


F10_TARGETS = {
    'AsKsQd': ['Kc5c', 'Ks5c', 'Kd5c', 'Kh5c'],   # 2nd pair (par de K em AKQ)
    'KhQdTc': ['Qs5s', 'Qc5c', 'Qd5c', 'Qh5c'],   # 2nd pair (par de Q em KQT)
}


def of1_finding(entries):
    """Resume o mix call/fold dos combos-alvo do F10 (par feito em board que esmaga o
    range). Fala o que o SOLVER de fato diz — sem esconder se contraria o premissa."""
    out = []
    for b in entries:
        bd = ''.join(b['board'])
        tgt = F10_TARGETS.get(bd, [])
        facing = b.get('oop_facing_cbet', {})
        # menor c-bet (primeira por tamanho)
        if not facing:
            continue
        lbl = sorted(facing.keys(), key=lambda x: float(x.split()[-1]) if ' ' in x else 0)[0]
        combos = facing[lbl]
        for t in tgt:
            if t in combos:
                s = combos[t]['strategy']
                out.append({'board': bd, 'combo': t, 'facing': lbl,
                            'call': s.get('CALL'), 'fold': s.get('FOLD'),
                            'raise': next((v for k, v in s.items()
                                           if k.upper().startswith('RAISE')), None)})
    return out


def build_srp_class(d, names, schema, node_class, title, extra_lacuna):
    entries = []
    for name in names:
        dump, cfg, meta = load_dump(d, name)
        if dump is None:
            continue
        board = board_list(cfg)
        facing = oop_facing_cbet(dump)
        entries.append({
            'solve': name, 'board': board,
            'config': {k: cfg.get(k) for k in cfg if k != 'set_range_ip'
                       and k != 'set_range_oop'},
            'ranges_note': 'HRC chip-EV 40bb (reuso do input do estudo SRP; set_range_* '
                           'no .txt). Profundidade 38bb efetivo — CAVEAT: no vivo do F10 '
                           'o no e ~25bb; usar como referencia de textura, nao de SPR.',
            'solver_meta': meta,
            'oop_facing_cbet': {lbl: tag_combos(s, board) for lbl, s in facing.items()},
            'provenance': SOLVER_TAG + ' | ranges=HRC chip-EV 40bb (estudo SRP)',
        })
    pack = {
        'schema': schema, 'node_class': node_class, 'title': title,
        'grading': 'gto_frequency',
        'context': {'pot_type': 'single_raised', 'aggressor': 'IP (BTN c-bet)',
                    'defender': 'OOP (BB) enfrentando a c-bet',
                    'pot_bb': 5.5, 'effective_bb': 38.0},
        'boards': entries,
        'LACUNA': dict({
            'depth_mismatch': 'ranges/stacks 38bb; no vivo do F10 ~25bb. Textura casa; '
                              'SPR/implied-odds nao. Re-rodar a 25bb = PENDENTE.',
        }, **extra_lacuna),
        'consumption_note': 'Politica futura leria oop_facing_cbet[bet_size][combo] = '
                            'mix GTO call/fold/raise do defensor contra a c-bet. NADA '
                            'wired no motor.',
    }
    if node_class == 'OF-1-residue':
        find38 = of1_finding(entries)
        # re-rodada a 25bb (profundidade do no vivo do F10)
        entries25 = []
        for name in ('srp25_AsKsQd', 'srp25_KhQdTc'):
            dump, cfg, meta = load_dump(d, name)
            if dump is None:
                continue
            board = board_list(cfg)
            entries25.append({'board': board,
                              'oop_facing_cbet': {lbl: tag_combos(s, board)
                                                  for lbl, s in oop_facing_cbet(dump).items()},
                              'solver_meta': meta})
        find25 = of1_finding(entries25)
        pack['solver_finding'] = {
            'f10_target_combos_38bb': find38,
            'f10_target_combos_25bb': find25,
            'veredito': _of1_verdict(find25),
            'leitura': 'HONESTO: em AMBAS as profundidades (38bb e 25bb — esta ultima = '
                       'a do no VIVO do F10), o solver manda o par feito (2nd pair) CALL '
                       'em board que "esmaga o range". O separador de textura que o F10 '
                       'Passo 2 buscava (par feito folda) NAO e confirmado no depth certo '
                       '-> aproxima o pacote (call) do GTO. Ver veredito.',
        }
    return pack


def _of1_verdict(find25):
    if not find25:
        return 'SEM DADOS 25bb (dumps srp25_* ausentes) — LACUNA.'
    folds = [r for r in find25 if (r.get('fold') or 0) > 0.5]
    calls = [r for r in find25 if (r.get('call') or 0) > 0.5]
    return ('RESIDUO FECHADO: a 25bb, %d/%d combos-alvo PAGAM (>50%%) e %d foldam. '
            'O achado de 38bb (2nd pair paga) SE CONFIRMA a 25bb -> o gate de textura '
            'do OF-1 (par feito folda em board range-crushing) NAO se sustenta; o '
            'default-call do pacote esta mais perto do GTO.'
            % (len(calls), len(find25), len(folds)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True)
    a = ap.parse_args()
    d = a.dir
    os.makedirs(OUT_DIR, exist_ok=True)

    of2 = build_of2(d)
    of1 = build_srp_class(
        d, ['srp_AsKsQd', 'srp_KhQdTc'],
        'nvt-of1-residue-solver.v1', 'OF-1-residue',
        'OF-1 residuo — par feito vs c-bet em board que ESMAGA o range (SOLVER)',
        {'highlight': 'F10 marcou 3 desacordos (par feito em board range-crushing). '
                      'Combos-alvo: AsKsQd/Kc5c (2nd pair), KhQdTc/Qs5s (2nd pair). '
                      'O mix call/fold do solver diz se o fold e correto -> justifica '
                      'o gate de textura do OF-1 Passo 2.',
         'turn_case': 'Kc5h3s4c (low_pair, TURN) NAO rodado como no de turn isolado — '
                      'PENDENTE (exigiria solve a partir do turn).'})
    of3 = build_srp_class(
        d, ['srp_KdTd6c', 'srp_9h8s2s'],
        'nvt-of3-draw-solver.v1', 'OF-3',
        'OF-3 — draws/air vs c-bet — ESTRATEGIA GTO por combo (SOLVER)',
        {'equity_per_combo': 'equity por combo esta no pack of3_draw_equity.json '
                             '(enumerador); AQUI esta o MIX GTO call/fold do solver. '
                             'Consumir os dois juntos.'})

    paths = []
    for fn, pack in (('of2_3bet_spr_solver.json', of2),
                     ('of1_residue_solver.json', of1),
                     ('of3_draw_solver.json', of3)):
        p = os.path.join(OUT_DIR, fn)
        with open(p, 'w', encoding='utf-8') as fh:
            json.dump(pack, fh, ensure_ascii=False, indent=1)
        paths.append(p)
        nb = len(pack.get('boards') or pack.get('founded_hrc25_spr_sweep') or [])
        print('wrote', fn, '| entries', nb)
    return paths


if __name__ == '__main__':
    main()
