#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D1 — reconstrutor FORENSE das capturas MTT da Suprema (logs/suprema_raw/*.jsonl).

MEDIÇÃO pura, zero decisao. Corrige o 1o passe (TRAVA 3) que concluiu "PKO = papel":
as capturas suprema_raw CONTEM maos MTT reais (gameover auto-contido com showdown) e
eventos de bounty reais (KOdata). Este script faz streaming (nao carrega os 342MB),
reconstroi a partir de eventos AUTO-CONTIDOS e de snapshots de assento, e carimba cada
agregado com fonte/confianca (LEI DO CARIMBO).

Uso: python -I d1_reconstruct_mtt.py <dir_suprema_raw> <saida_json>
  (default dir = ./logs/suprema_raw ; os dados sao gitignored, vivem fora do repo.)
"""
import os, sys, json, glob, collections, statistics

RANK = {2:'2',3:'3',4:'4',5:'5',6:'6',7:'7',8:'8',9:'9',10:'T',11:'J',12:'Q',13:'K',14:'A',
        0:'?',1:'A',15:'?'}
SUIT = {0:'c',1:'d',2:'h',3:'s',4:'?'}
def card(code):
    try:
        return RANK.get(code % 16, '?') + SUIT.get(code // 16, '?')
    except Exception:
        return '?'

def pos_from_dealer(seats, dealer_seat):
    """seats = lista indexada por nº de assento (valor=uid|null). Retorna {uid: ordem_rel_btn}
    onde 0=BTN (dealer), 1=SB, 2=BB, ... na ordem de assentos ativos a partir do dealer."""
    occ = [(i, u) for i, u in enumerate(seats) if u]
    if not occ or dealer_seat is None:
        return {}
    order = [i for i, _ in occ]
    if dealer_seat not in order:
        return {}
    start = order.index(dealer_seat)
    rot = order[start:] + order[:start]
    uid_by_seat = {i: u for i, u in occ}
    return {uid_by_seat[s]: k for k, s in enumerate(rot)}

NAMES_HU = {0:'BTN/SB', 1:'BB'}
def pos_label(rel, n):
    if n == 2:
        return {0:'SB(BTN)', 1:'BB'}.get(rel, f'p{rel}')
    names = {0:'BTN', 1:'SB', 2:'BB'}
    if rel in names:
        return names[rel]
    # resto: contar a partir do fim (UTG é o primeiro depois de BB)
    from_utg = rel - 3
    tail = ['UTG','UTG1','MP','MP1','LJ','HJ','CO']
    return tail[from_utg] if 0 <= from_utg < len(tail) else f'p{rel}'

def main():
    srcdir = sys.argv[1] if len(sys.argv) > 1 else './logs/suprema_raw'
    out = sys.argv[2] if len(sys.argv) > 2 else './d1_mtt_aggregates.json'
    files = sorted(glob.glob(os.path.join(srcdir, '*.jsonl')))
    agg = {
        'carimbo': {'fonte': 'logs/suprema_raw/*.jsonl (captura de wire Suprema MTT, decodificada)',
                    'arquivos': len(files), 'datas': [], 'metodo': 'streaming; eventos auto-contidos'},
        'censo': collections.Counter(),
        'hands_showdown': 0, 'hands_uncontested': 0,
        'players_per_hand': [], 'blinds_levels': collections.Counter(),
        'playercount': [], 'board_sizes': collections.Counter(),
        'ko': {'eventos': 0, 'reward': [], 'bounty_winner': [], 'bountyTmp': []},
        'seat_bounty_samples': [], 'seat_ko_samples': [],
        'showdown_holecards': 0,
        # populacao best-effort (confianca MEDIA): acoes por posicao via moveturn chips_round
        'pop_actions_by_pos': collections.defaultdict(lambda: collections.Counter()),
        'pop_confianca': 'MEDIA — acao inferida por delta de chips_round entre snapshots moveturn; '
                         'nao distingue limp/call perfeitamente; carimbo explicito',
    }
    dates = set()
    # best-effort population: track per (file, roomID) current hand seat states
    for p in files:
        base = os.path.basename(p)
        # extrair data do nome
        for tok in base.replace('.jsonl','').split('_'):
            if tok.count('-') == 2 and len(tok) == 10:
                dates.add(tok)
        cur_dealer = None
        cur_seats = None
        last_round = {}   # uid -> last chips_round observado nesta mao
        pos_map = {}
        hand_open = False
        n_players_cur = 0
        for ln in _iter(p):
            try:
                o = json.loads(ln)
            except Exception:
                continue
            m = o.get('msg')
            if not isinstance(m, dict):
                continue
            e = m.get('event')
            agg['censo'][e] += 1
            d = m.get('data') or {}
            if not isinstance(d, dict):
                continue
            gi = d.get('game_info') if isinstance(d.get('game_info'), dict) else None

            if e == 'updateseat':
                rs = d.get('room_status') or {}
                seats = rs.get('seats')
                if isinstance(seats, list):
                    cur_seats = seats

            if e == 'gamestart':
                hand_open = True
                last_round = {}
                if gi:
                    cur_dealer = gi.get('dealer_seat')
                    if cur_seats:
                        pos_map = pos_from_dealer(cur_seats, cur_dealer)

            if e == 'gameinfo' and gi:
                if gi.get('dealer_seat') is not None:
                    cur_dealer = gi.get('dealer_seat')
                if cur_seats and cur_dealer is not None and not pos_map:
                    pos_map = pos_from_dealer(cur_seats, cur_dealer)
                if gi.get('blindsLevel') is not None:
                    agg['blinds_levels'][gi.get('blindsLevel')] += 1
                if gi.get('playerCount') is not None:
                    agg['playercount'].append(gi.get('playerCount'))

            if e == 'moveturn':
                gseat = d.get('game_seat') or {}
                for uid, st in gseat.items():
                    if not isinstance(st, dict):
                        continue
                    # amostrar bounty/ko do campo (PKO perception)
                    if len(agg['seat_bounty_samples']) < 20000 and st.get('bounty') is not None:
                        agg['seat_bounty_samples'].append(st.get('bounty'))
                    if st.get('ko'):
                        agg['seat_ko_samples'].append(st.get('ko'))
                    # best-effort acao: delta chips_round
                    cr = st.get('chips_round')
                    if cr is None:
                        continue
                    prev = last_round.get(uid)
                    if prev is not None and cr != prev and hand_open:
                        rel = pos_map.get(int(uid)) if str(uid).lstrip('-').isdigit() else pos_map.get(uid)
                        lbl = pos_label(rel, max(2, len(pos_map))) if rel is not None else 'desc'
                        act = 'invest' if cr > prev else 'adjust'
                        agg['pop_actions_by_pos'][lbl][act] += 1
                    last_round[uid] = cr

            if e == 'KOdata':
                kol = d.get('kodata') or []
                for k in kol:
                    agg['ko']['eventos'] += 1
                    r = k.get('reward')
                    if isinstance(r, (int, float)):
                        agg['ko']['reward'].append(r)
                    w = k.get('winners') or {}
                    if isinstance(w.get('bounty'), (int, float)):
                        agg['ko']['bounty_winner'].append(w.get('bounty'))
                    if isinstance(w.get('bountyTmp'), (int, float)):
                        agg['ko']['bountyTmp'].append(w.get('bountyTmp'))

            if e == 'gameover':
                hand_open = False
                gr = d.get('game_result') or {}
                seats = gr.get('seats') or {}
                shown = [s for s in seats.values() if isinstance(s, dict) and s.get('cards')]
                if len(shown) >= 2:
                    agg['hands_showdown'] += 1
                    agg['showdown_holecards'] += len(shown)
                else:
                    agg['hands_uncontested'] += 1
                if isinstance(seats, dict):
                    agg['players_per_hand'].append(len(seats))
                cards = gr.get('cards')
                if isinstance(cards, list) and cards and isinstance(cards[0], list):
                    agg['board_sizes'][len(cards[0])] += 1
                pos_map = {}
    agg['carimbo']['datas'] = sorted(dates)

    # resumir
    def stats(xs):
        xs = [x for x in xs if isinstance(x, (int, float))]
        if not xs:
            return None
        xs2 = sorted(xs)
        return {'n': len(xs), 'min': xs2[0], 'p25': xs2[len(xs2)//4], 'mediana': statistics.median(xs2),
                'p75': xs2[(3*len(xs2))//4], 'max': xs2[-1], 'media': round(statistics.fmean(xs2), 3)}

    summary = {
        'carimbo': agg['carimbo'],
        'censo_eventos': dict(agg['censo']),
        'maos_completas_gameover': agg['censo'].get('gameover', 0),
        'maos_showdown_contestado': agg['hands_showdown'],
        'maos_nao_contestadas': agg['hands_uncontested'],
        'showdown_holecards_reveladas': agg['showdown_holecards'],
        'players_per_hand': stats(agg['players_per_hand']),
        'playerCount_torneio': stats(agg['playercount']),
        'niveis_blind_vistos': dict(sorted(agg['blinds_levels'].items())),
        'board_sizes': dict(agg['board_sizes']),
        'PKO': {
            'ko_eventos_reais': agg['ko']['eventos'],
            'reward_dist': stats(agg['ko']['reward']),
            'bounty_winner_dist': stats(agg['ko']['bounty_winner']),
            'bountyTmp_dist': stats(agg['ko']['bountyTmp']),
            'seat_bounty_dist_amostra': stats(agg['seat_bounty_samples']),
            'seat_ko_amostras': len(agg['seat_ko_samples']),
        },
        'populacao_best_effort': {k: dict(v) for k, v in agg['pop_actions_by_pos'].items()},
        'populacao_confianca': agg['pop_confianca'],
    }
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))


def _iter(path):
    with open(path, encoding='utf-8', errors='replace') as f:
        for ln in f:
            yield ln


if __name__ == '__main__':
    main()
