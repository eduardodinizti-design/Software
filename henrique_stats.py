"""Pipeline PERMANENTE de estatísticas do Henrique (o jogador do Eduardo).

PURO: só LÊ os logs, agrega e escreve um resumo. NÃO captura tela, NÃO clica,
NÃO importa Frida. Pensado para rodar a CADA sessão e ACUMULAR os números que
antes eram calculados ad hoc num rascunho:

  - VPIP / PFR / fosso VPIP-PFR, 3bet, c-bet flop, AFq pós-flop, WTSD, W$SD
    (por jogador-hero, a partir do histórico H2N formato PokerStars).
  - Recortes por POSIÇÃO e por STACK bucket, cada recorte com flag `low_sample`
    (abaixo de MIN_SAMPLE a leitura é RUÍDO e vem marcada).
  - Resumo das decisões shadow (Henrique × GTO): % segue_gto entre comparáveis,
    fora_dos_trilhos REAL vs ARTEFATO, spots que mais caem em piso-seguro.
  - Ledger de ROI/winrate por torneio: ITM%, ROI (quando buyin/prize existirem),
    separado por mode (pko vs regular), com flag de amostra insuficiente.

CONFIANÇA / "não sabemos": tudo que depende de dado que o emissor ainda não grava
(showdown/summary nos .txt; buyin/prize/profit nos torneios) é marcado como
`available: false` em vez de virar 0 — assim o módulo passa a MEDIR de verdade,
retroativamente, assim que o emissor novo rodar, sem mudar uma linha aqui.

Fontes (todas em logs/, só leitura):
  logs/maos_h2n/**/*.txt         histórico H2N (hero Suprema=1754193, PPPoker=Hero)
  logs/pppoker_hands/*.jsonl      mãos PPPoker com ações (act codes em ppp_actions.py)
  logs/shadow/decisoes.jsonl      decisões Henrique × GTO
  logs/metrics/torneios*.jsonl    resultado por torneio

Saída: logs/henrique_stats.json (idempotente, com timestamp) + sumário no stdout.
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

# Importes READ-ONLY de módulos existentes (não editar esses arquivos).
try:
    from hand_db import MIN_SAMPLE  # limiar de ruído compartilhado (20)
except Exception:  # pragma: no cover - fallback se import falhar
    MIN_SAMPLE = 20
try:
    from ppp_actions import ACTION_TYPES  # 1=fold 2=check 3=call 4-7=aggr 8/9=post
except Exception:  # pragma: no cover
    ACTION_TYPES = {1: 'fold', 2: 'check', 3: 'call', 4: 'aggr', 5: 'aggr',
                    6: 'aggr', 7: 'aggr', 8: 'post_sb', 9: 'post_bb', 10: 'post_ante'}

ROOT = os.path.dirname(os.path.abspath(__file__))
LOGS = os.path.join(ROOT, 'logs')

# Mapa HERO-id -> sala. É CONFIGURÁVEL (gap #1 da auditoria 28/11): quando entra uma
# conta nova (ex.: 2ª conta Suprema) basta REGISTRAR o id — sem editar código — senão
# o pipeline PULA as mãos dela em silêncio. Precedência (menor -> maior):
#   DEFAULT_HERO_IDS  <  arquivo logs/hero_ids.json  <  env NVT_HERO_IDS
# Formatos: arquivo JSON {"<id>":"<sala>", ...} ou {"<sala>":["<id>", ...]};
#           env "<id>:<sala>,<id2>:<sala2>" (id sem ':' assume sala 'suprema').
DEFAULT_HERO_IDS = {'1754193': 'suprema', 'Hero': 'pppoker'}
HERO_IDS_FILE = os.path.join(LOGS, 'hero_ids.json')
OUT_JSON = os.path.join(LOGS, 'henrique_stats.json')


def _parse_hero_env(raw):
    """'id:sala,id2' -> {'id':'sala','id2':'suprema'} (token sem ':' assume 'suprema')."""
    out = {}
    for tok in (raw or '').split(','):
        tok = tok.strip()
        if not tok:
            continue
        if ':' in tok:
            hid, room = tok.split(':', 1)
            hid, room = hid.strip(), (room.strip() or 'suprema')
        else:
            hid, room = tok, 'suprema'
        if hid:
            out[hid] = room
    return out


def _parse_hero_file(path):
    """Lê o JSON de ids. Aceita {id:sala} ou {sala:[id,...]}. Qualquer erro -> {} (ignora)."""
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
    except Exception:
        return {}
    out = {}
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, (list, tuple)):          # {sala: [id, ...]}
                for hid in v:
                    out[str(hid)] = str(k)
            else:                                     # {id: sala}
                out[str(k)] = str(v)
    return out


def resolve_hero_ids(env=None, path=None):
    """Mapa HERO-id -> sala final: DEFAULT < arquivo < env. Passar `env`/`path`
    explicitamente permite teste sem tocar no ambiente/disco reais."""
    merged = dict(DEFAULT_HERO_IDS)
    merged.update(_parse_hero_file(path if path is not None else HERO_IDS_FILE))
    if env is None:
        env = os.environ.get('NVT_HERO_IDS')
    merged.update(_parse_hero_env(env))
    return merged


HERO_IDS = resolve_hero_ids()     # resolvido no import (DEFAULT + arquivo + env)

# -------------------------------------------------------------------- stack buckets
def stack_bucket(bb):
    if bb is None:
        return '?'
    if bb <= 15:
        return 'a_<=15bb'
    if bb <= 25:
        return 'b_16-25bb'
    if bb <= 40:
        return 'c_26-40bb'
    return 'd_>40bb'


# -------------------------------------------------------------------- posição relativa
_LATE = ['CO', 'HJ', 'LJ', 'MP', 'MP2', 'UTG2', 'UTG1', 'UTG']


def position_name(offset, n):
    """Rótulo de posição do hero por distância do botão (offset 0 = BTN)."""
    if n <= 1:
        return 'BTN'
    if n == 2:  # heads-up: botão posta SB
        return 'BTN' if offset == 0 else 'BB'
    if offset == 0:
        return 'BTN'
    if offset == 1:
        return 'SB'
    if offset == 2:
        return 'BB'
    dist_from_btn = n - offset          # offset n-1 -> 1 (CO); n-2 -> 2 (HJ)...
    idx = dist_from_btn - 1
    return _LATE[idx] if idx < len(_LATE) else 'UTG'


# -------------------------------------------------------------------- H2N parsing
_HAND_SPLIT = re.compile(r'(?=^\w[\w ]*Hand #\d+)', re.M)
_SEAT = re.compile(r'^Seat (\d+): (\S+) \((\d+) in chips\)')
_BUTTON = re.compile(r'Seat #(\d+) is the button')
_DEALT = re.compile(r'Dealt to (\S+) \[(..) (..)\]')
_ACTION = re.compile(r'^(\S+): (folds|checks|calls|bets|raises|posts)\b(.*)')
_LEVEL = re.compile(r'\((\d+)/(\d+)')


def hands_from_text(txt):
    parts = _HAND_SPLIT.split(txt)
    return [p for p in parts if ' Hand #' in p.split('\n', 1)[0]]


def parse_hand(h, hero_ids=None):
    """Retorna um dict de flags/contagens do HERO para esta mão, ou None se o hero
    não estiver presente. `showdown_marker` = a mão trouxe '*** SHOW DOWN ***'.
    `hero_ids` (id->sala): default = HERO_IDS do módulo (DEFAULT + arquivo + env)."""
    hero_ids = hero_ids or HERO_IDS
    lines = h.split('\n')
    head = lines[0]
    m = _LEVEL.search(head)
    bb = float(m.group(2)) if m else None

    # assentos (nº -> nome, nº -> chips) e botão
    seat_name = {}
    name_chips = {}
    button_seat = None
    bm = _BUTTON.search(h)
    if bm:
        button_seat = int(bm.group(1))
    for ln in lines:
        s = _SEAT.match(ln)
        if s:
            seat_name[int(s.group(1))] = s.group(2)
            name_chips[s.group(2)] = int(s.group(3))

    # hero presente?
    hero = hole = None
    for ln in lines:
        d = _DEALT.match(ln)
        if d and d.group(1) in hero_ids:
            hero = d.group(1)
            hole = (d.group(2), d.group(3))
    if hero is None:
        return None

    hero_stack_bb = (name_chips.get(hero, 0) / bb) if bb else None

    # posição do hero
    position = None
    if button_seat is not None and seat_name:
        order = sorted(seat_name)                      # nºs de assento ativos, crescente
        name_seat = {v: k for k, v in seat_name.items()}
        hs = name_seat.get(hero)
        if hs in order and button_seat in order:
            n = len(order)
            offset = (order.index(hs) - order.index(button_seat)) % n
            position = position_name(offset, n)

    # segmentar ruas
    streets = {'preflop': [], 'flop': [], 'turn': [], 'river': []}
    cur = 'preflop'
    showdown_marker = False
    for ln in lines:
        if ln.startswith('*** FLOP'):
            cur = 'flop'
        elif ln.startswith('*** TURN'):
            cur = 'turn'
        elif ln.startswith('*** RIVER'):
            cur = 'river'
        elif ln.startswith('*** SHOW DOWN'):
            showdown_marker = True
            cur = 'done'
        elif ln.startswith('*** SUMMARY'):
            cur = 'done'
        if cur == 'done':
            continue
        a = _ACTION.match(ln)
        if a and cur in streets:
            streets[cur].append((a.group(1), a.group(2), a.group(3).strip()))

    # pré-flop voluntário do hero (exclui posts/antes)
    pre = streets['preflop']
    hero_pre = [(w, act) for w, act, _ in pre if w == hero and act != 'posts']
    hero_folded_pre = any(act == 'folds' for _, act in hero_pre)
    vpip = any(act in ('calls', 'bets', 'raises') for _, act in hero_pre)
    pfr = any(act == 'raises' for _, act in hero_pre)

    # raises antes da 1ª ação voluntária do hero (3bet / facing raise)
    seq = [(w, act) for w, act, _ in pre if act in ('raises', 'calls', 'folds', 'bets')]
    nraise = 0
    hero_first_vol = None
    for w, act in seq:
        if w == hero and hero_first_vol is None:
            hero_first_vol = nraise
        if act == 'raises':
            nraise += 1
    faced_raise_pre = hero_first_vol is not None and hero_first_vol >= 1
    threebet = bool(pfr and hero_first_vol is not None and hero_first_vol >= 1)

    # saw_flop: existe FLOP e o hero NÃO foldou no pré (cobre all-in pré também)
    flop_exists = any(ln.startswith('*** FLOP') for ln in lines)
    saw_flop = flop_exists and not hero_folded_pre

    # ações pós-flop do hero
    post_bets = post_calls = post_checks = post_folds = 0
    for st in ('flop', 'turn', 'river'):
        for w, act, _ in streets[st]:
            if w != hero:
                continue
            if act in ('bets', 'raises'):
                post_bets += 1
            elif act == 'calls':
                post_calls += 1
            elif act == 'checks':
                post_checks += 1
            elif act == 'folds':
                post_folds += 1

    # c-bet flop: hero foi o agressor pré (raise) e apostou/aumentou no flop
    cbet_opp = bool(pfr and len(streets['flop']) > 0)
    cbet = cbet_opp and any(w == hero and a in ('bets', 'raises')
                            for w, a, _ in streets['flop'])

    # showdown (só mensurável quando o marcador existir)
    went_sd = showdown_marker and not hero_folded_pre
    won_sd = False
    if went_sd:
        # hero ganhou no showdown se há linha 'Seat N: HERO ... collected X'
        # (summary padrão PokerStars) OU 'HERO collected X from pot'.
        pat_seat = re.compile(r'^Seat \d+: %s\b.*(collected|won \()' % re.escape(hero))
        pat_inline = re.compile(r'^%s\b.*collected \d+' % re.escape(hero))
        won_sd = any(pat_seat.match(ln) or pat_inline.match(ln) for ln in lines)

    return dict(
        hero=hero, room=hero_ids[hero], bb=bb, hero_stack_bb=hero_stack_bb,
        position=position, n_seats=len(seat_name),
        vpip=vpip, pfr=pfr, threebet=threebet, faced_raise_pre=faced_raise_pre,
        saw_flop=saw_flop, cbet_opp=cbet_opp, cbet=cbet,
        post_bets=post_bets, post_calls=post_calls,
        post_checks=post_checks, post_folds=post_folds,
        showdown_marker=showdown_marker, went_sd=went_sd, won_sd=won_sd,
    )


def load_h2n_hands(root=None, hero_ids=None):
    root = root or os.path.join(LOGS, 'maos_h2n')
    files = [f for f in glob.glob(os.path.join(root, '**', '*.txt'), recursive=True)
             if 'trace' not in os.path.basename(f).lower()]
    hands = []
    for f in sorted(files):
        try:
            txt = open(f, encoding='utf-8', errors='replace').read()
        except Exception:
            continue
        for hh in hands_from_text(txt):
            r = parse_hand(hh, hero_ids)
            if r:
                hands.append(r)
    return hands


# -------------------------------------------------------------------- agregação H2N
def _rate(num, den):
    return round(100.0 * num / den, 1) if den else None


def _stat_block(hands):
    """Bloco de estatísticas (porcentagens) para uma lista de mãos-hero."""
    n = len(hands)
    vpip = sum(1 for r in hands if r['vpip'])
    pfr = sum(1 for r in hands if r['pfr'])
    faced = sum(1 for r in hands if r['faced_raise_pre'])
    tb = sum(1 for r in hands if r['threebet'])
    saw = sum(1 for r in hands if r['saw_flop'])
    cbo = sum(1 for r in hands if r['cbet_opp'])
    cb = sum(1 for r in hands if r['cbet'])
    pb = sum(r['post_bets'] for r in hands)
    pc = sum(r['post_calls'] for r in hands)
    pch = sum(r['post_checks'] for r in hands)
    pf = sum(r['post_folds'] for r in hands)

    # showdown só é mensurável se ALGUMA mão trouxe o marcador
    sd_available = any(r['showdown_marker'] for r in hands)
    if sd_available:
        wtsd = _rate(sum(1 for r in hands if r['went_sd']), saw)
        wsd = _rate(sum(1 for r in hands if r['won_sd']),
                    sum(1 for r in hands if r['went_sd']))
    else:
        wtsd = wsd = None

    vpip_pct = _rate(vpip, n)
    pfr_pct = _rate(pfr, n)
    return {
        'n_hands': n,
        'vpip_pct': vpip_pct,
        'pfr_pct': pfr_pct,
        'vpip_pfr_gap': (round(vpip_pct - pfr_pct, 1)
                         if vpip_pct is not None and pfr_pct is not None else None),
        'faced_raise_pre': faced,
        'threebet_pct': _rate(tb, faced),
        'saw_flop_pct': _rate(saw, n),
        'cbet_opp': cbo,
        'cbet_flop_pct': _rate(cb, cbo),
        'postflop_actions': dict(bet_raise=pb, call=pc, check=pch, fold=pf),
        'afq_postflop_pct': _rate(pb, pb + pc),
        'showdown': {
            'available': sd_available,
            'wtsd_pct': wtsd,
            'wsd_pct': wsd,
            'note': (None if sd_available else
                     'indisponível: .txt sem *** SHOW DOWN ***/SUMMARY (emissor novo em curso)'),
        },
        'low_sample': n < MIN_SAMPLE,
    }


def aggregate_h2n(hands):
    rooms = sorted({r['room'] for r in hands})
    out = {'overall': _stat_block(hands)}
    out['by_room'] = {room: _stat_block([r for r in hands if r['room'] == room])
                      for room in rooms}

    by_pos = defaultdict(list)
    by_stack = defaultdict(list)
    for r in hands:
        by_pos[r['position'] or '?'].append(r)
        by_stack[stack_bucket(r['hero_stack_bb'])].append(r)

    out['by_position'] = {pos: _stat_block(rs) for pos, rs in sorted(by_pos.items())}
    out['by_stack'] = {b: _stat_block(rs) for b, rs in sorted(by_stack.items())}
    return out


# -------------------------------------------------------------------- PPPoker (protobuf)
def load_pppoker_hands(path=None):
    path = path or os.path.join(LOGS, 'pppoker_hands', 'pppoker_hands.jsonl')
    rows = []
    if not os.path.exists(path):
        return rows
    for line in open(path, encoding='utf-8', errors='replace'):
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except Exception:
            continue
    return rows


def aggregate_pppoker(rows):
    """VPIP/PFR/AFq do hero a partir das ações decodificadas (ppp_actions)."""
    n = 0
    vpip = pfr = saw = 0
    pb = pc = 0
    by_pos = Counter()
    for d in rows:
        acts = d.get('actions') or []
        hero_pre = []
        hero_post_aggr = hero_post_call = 0
        hero_in_flop = False
        for a in acts:
            if not a.get('is_hero'):
                continue
            label = ACTION_TYPES.get(a.get('act'))
            st = a.get('street')
            if st == 'preflop':
                if label in ('call', 'aggr'):
                    hero_pre.append(label)
            else:
                if st == 'flop':
                    hero_in_flop = True
                if label == 'aggr':
                    hero_post_aggr += 1
                elif label == 'call':
                    hero_post_call += 1
        n += 1
        if any(x in ('call', 'aggr') for x in hero_pre):
            vpip += 1
        if any(x == 'aggr' for x in hero_pre):
            pfr += 1
        if hero_in_flop:
            saw += 1
        pb += hero_post_aggr
        pc += hero_post_call
        pos = (d.get('hero') or {}).get('position')
        if pos:
            by_pos[pos] += 1
    return {
        'n_hands': n,
        'vpip_pct': _rate(vpip, n),
        'pfr_pct': _rate(pfr, n),
        'saw_flop_pct': _rate(saw, n),
        'afq_postflop_pct': _rate(pb, pb + pc),
        'postflop_actions': dict(bet_raise=pb, call=pc),
        'por_posicao': dict(by_pos),
        'low_sample': n < MIN_SAMPLE,
        'note': 'fonte protobuf (ppp_actions); 4-7=agressão, raise×all-in ainda não distinto',
    }


# -------------------------------------------------------------------- shadow (Henrique × GTO)
_ARTIFACT_AUTH = {'REFERENCE', 'POSTFLOP_FRACTION'}


def summarize_shadow(path=None):
    path = path or os.path.join(LOGS, 'shadow', 'decisoes.jsonl')
    total = 0
    verd = Counter()
    fora_real = fora_artefato = 0
    piso_seguro = Counter()        # spot -> nº de desvio_seguro p/ fold/check
    if not os.path.exists(path):
        return {'available': False, 'note': 'logs/shadow/decisoes.jsonl ausente'}
    for line in open(path, encoding='utf-8', errors='replace'):
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        total += 1
        v = d.get('verdict')
        verd[v] += 1
        if v == 'fora_dos_trilhos':
            matched = d.get('bot_action') == d.get('gto_recommended')
            if d.get('authority') in _ARTIFACT_AUTH and matched:
                fora_artefato += 1
            else:
                fora_real += 1
        if v == 'desvio_seguro' and d.get('bot_action') in ('fold', 'check'):
            piso_seguro[d.get('spot') or '?'] += 1

    # comparáveis = as 3 primeiras (segue_gto / desvio_seguro / fora_dos_trilhos)
    comparaveis = verd['segue_gto'] + verd['desvio_seguro'] + verd['fora_dos_trilhos']
    top_piso = sorted(piso_seguro.items(), key=lambda kv: -kv[1])[:8]
    return {
        'available': True,
        'total_decisoes': total,
        'verdicts': dict(verd),
        'comparaveis': comparaveis,
        'segue_gto_pct': _rate(verd['segue_gto'], comparaveis),
        'desvio_seguro_pct': _rate(verd['desvio_seguro'], comparaveis),
        'fora_dos_trilhos': {
            'total': verd['fora_dos_trilhos'],
            'real': fora_real,
            'artefato': fora_artefato,
            'nota': 'artefato = authority REFERENCE/POSTFLOP_FRACTION com bot_action==gto_recommended',
        },
        'sem_no': verd['sem_no'],
        'top_piso_seguro': [{'spot': s, 'n': c} for s, c in top_piso],
        'low_sample': comparaveis < MIN_SAMPLE,
    }


# -------------------------------------------------------------------- ROI / torneios
def _parse_tourney_line(d):
    buyin = d.get('buyin')
    if buyin is None:
        buyin = d.get('invested')
    prize = d.get('prize')
    profit = d.get('profit')
    if profit is None and isinstance(buyin, (int, float)) and isinstance(prize, (int, float)):
        profit = prize - buyin
    return dict(
        mode=(d.get('mode') or 'desconhecido'),
        itm=d.get('itm'),
        buyin=buyin if isinstance(buyin, (int, float)) else None,
        prize=prize if isinstance(prize, (int, float)) else None,
        profit=profit if isinstance(profit, (int, float)) else None,
        room=d.get('room'),
    )


def _roi_block(rows):
    n = len(rows)
    itm_known = [r for r in rows if r['itm'] is not None]
    itm_hits = sum(1 for r in itm_known if r['itm'])
    with_money = [r for r in rows if r['buyin'] is not None and r['profit'] is not None]
    invested = sum(r['buyin'] for r in with_money)
    profit = sum(r['profit'] for r in with_money)
    return {
        'n_torneios': n,
        'itm_pct': _rate(itm_hits, len(itm_known)) if itm_known else None,
        'itm_amostra': len(itm_known),
        'roi': {
            'available': bool(with_money),
            'n_com_valor': len(with_money),
            'investido': round(invested, 2) if with_money else None,
            'lucro': round(profit, 2) if with_money else None,
            'roi_pct': _rate(profit, invested) if invested else None,
            'note': (None if with_money else
                     'indisponível: buyin/prize/profit ainda null (emissor vai popular)'),
        },
        'low_sample': n < MIN_SAMPLE,
    }


def summarize_tournaments(paths=None):
    if paths is None:
        paths = [os.path.join(LOGS, 'metrics', 'torneios.jsonl'),
                 os.path.join(LOGS, 'metrics', 'torneios_suprema.jsonl')]
    rows = []
    for p in paths:
        if not os.path.exists(p):
            continue
        for line in open(p, encoding='utf-8', errors='replace'):
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            if d.get('event') and d.get('event') != 'tournament_end':
                continue
            # ignora dry-run detectado
            if d.get('action') == 'detected_dry_run':
                continue
            rows.append(_parse_tourney_line(d))
    by_mode = defaultdict(list)
    for r in rows:
        by_mode[r['mode']].append(r)
    return {
        'overall': _roi_block(rows),
        'by_mode': {m: _roi_block(rs) for m, rs in sorted(by_mode.items())},
    }


# -------------------------------------------------------------------- build + persist
def build_report(hero_ids=None):
    hero_ids = hero_ids or HERO_IDS
    h2n = load_h2n_hands(hero_ids=hero_ids)
    ppp = load_pppoker_hands()
    report = {
        'schema': 1,
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'sources': {
            'h2n_hands': len(h2n),
            'pppoker_hands': len(ppp),
            'hero_ids': dict(hero_ids),   # ids contados (transparência: o que NÃO está aqui é pulado)
        },
        'h2n': aggregate_h2n(h2n),
        'pppoker_protobuf': aggregate_pppoker(ppp),
        'shadow': summarize_shadow(),
        'tournaments': summarize_tournaments(),
        'min_sample': MIN_SAMPLE,
    }
    return report


def write_report(report, path=None):
    path = path or OUT_JSON
    tmp = path + '.tmp'
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, path)       # overwrite idempotente e atômico
    return path


# -------------------------------------------------------------------- stdout legível
def _p(v, suf='%'):
    return 'n/d' if v is None else f'{v:.1f}{suf}'


def _fmt(report):
    L = []
    L.append('=== HENRIQUE — ESTATÍSTICAS (pipeline permanente) ===')
    L.append('Gerado: %s | MIN_SAMPLE=%d' % (report['generated_at'], report['min_sample']))
    src = report['sources']
    L.append('Fontes: H2N=%d mãos | PPPoker(protobuf)=%d mãos'
             % (src['h2n_hands'], src['pppoker_hands']))

    ov = report['h2n']['overall']
    L.append('')
    L.append('--- H2N geral (%d mãos%s) ---'
             % (ov['n_hands'], ' [RUÍDO: amostra baixa]' if ov['low_sample'] else ''))
    L.append('  VPIP %s  PFR %s  (fosso %s)'
             % (_p(ov['vpip_pct']), _p(ov['pfr_pct']), _p(ov['vpip_pfr_gap'], 'pp')))
    L.append('  3bet %s (vs raise, n=%d)  c-bet flop %s (opp=%d)'
             % (_p(ov['threebet_pct']), ov['faced_raise_pre'],
                _p(ov['cbet_flop_pct']), ov['cbet_opp']))
    L.append('  viu flop %s  AFq pós-flop %s'
             % (_p(ov['saw_flop_pct']), _p(ov['afq_postflop_pct'])))
    sd = ov['showdown']
    if sd['available']:
        L.append('  WTSD %s  W$SD %s' % (_p(sd['wtsd_pct']), _p(sd['wsd_pct'])))
    else:
        L.append('  WTSD/W$SD: INDISPONÍVEL (%s)' % sd['note'])

    L.append('')
    L.append('--- H2N por POSIÇÃO (VPIP/PFR/3bet, n) ---')
    for pos, b in report['h2n']['by_position'].items():
        flag = '  <<ruído' if b['low_sample'] else ''
        L.append('  %-5s n=%-4d VPIP %-6s PFR %-6s 3bet %-6s%s'
                 % (pos, b['n_hands'], _p(b['vpip_pct']), _p(b['pfr_pct']),
                    _p(b['threebet_pct']), flag))

    L.append('--- H2N por STACK (VPIP/PFR, n) ---')
    for b_name, b in report['h2n']['by_stack'].items():
        flag = '  <<ruído' if b['low_sample'] else ''
        L.append('  %-10s n=%-4d VPIP %-6s PFR %-6s%s'
                 % (b_name, b['n_hands'], _p(b['vpip_pct']), _p(b['pfr_pct']), flag))

    pp = report['pppoker_protobuf']
    L.append('')
    L.append('--- PPPoker protobuf (%d mãos%s) ---'
             % (pp['n_hands'], ' [ruído]' if pp['low_sample'] else ''))
    L.append('  VPIP %s  PFR %s  viu flop %s  AFq %s'
             % (_p(pp['vpip_pct']), _p(pp['pfr_pct']),
                _p(pp['saw_flop_pct']), _p(pp['afq_postflop_pct'])))

    sh = report['shadow']
    L.append('')
    L.append('--- SHADOW (Henrique × GTO) ---')
    if sh.get('available'):
        L.append('  decisões=%d  comparáveis=%d  segue_gto %s'
                 % (sh['total_decisoes'], sh['comparaveis'], _p(sh['segue_gto_pct'])))
        f = sh['fora_dos_trilhos']
        L.append('  fora_dos_trilhos: %d (real=%d, artefato=%d)  sem_nó=%d'
                 % (f['total'], f['real'], f['artefato'], sh['sem_no']))
        if sh['top_piso_seguro']:
            tops = ', '.join('%s×%d' % (x['spot'], x['n']) for x in sh['top_piso_seguro'][:5])
            L.append('  piso-seguro (desvio fold/check) top: %s' % tops)
    else:
        L.append('  INDISPONÍVEL (%s)' % sh.get('note'))

    tt = report['tournaments']['overall']
    L.append('')
    L.append('--- TORNEIOS (ledger ROI/winrate) ---')
    L.append('  n=%d  ITM %s (amostra=%d)'
             % (tt['n_torneios'], _p(tt['itm_pct']), tt['itm_amostra']))
    roi = tt['roi']
    if roi['available']:
        L.append('  ROI %s  investido=%s  lucro=%s'
                 % (_p(roi['roi_pct']), roi['investido'], roi['lucro']))
    else:
        L.append('  ROI: INDISPONÍVEL (%s)' % roi['note'])
    for mode, b in report['tournaments']['by_mode'].items():
        L.append('    [%s] n=%d ITM %s' % (mode, b['n_torneios'], _p(b['itm_pct'])))
    return '\n'.join(L)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='Pipeline de estatísticas do Henrique.')
    ap.add_argument('--hero-ids', default=None, metavar='ID:SALA,...',
                    help='adiciona/sobrepõe ids do hero (ex.: "1890001:suprema,Hero2:pppoker"). '
                         'Sobrepõe DEFAULT, arquivo e env. Token sem ":" assume sala suprema.')
    ap.add_argument('--hero-ids-file', default=None, metavar='CAMINHO',
                    help='JSON de ids {id:sala} ou {sala:[id,...]} (default: logs/hero_ids.json).')
    args = ap.parse_args(argv)
    # Resolve com precedência DEFAULT < arquivo < env, e por fim a flag --hero-ids (vence).
    hero_ids = resolve_hero_ids(path=args.hero_ids_file)
    if args.hero_ids:
        hero_ids.update(_parse_hero_env(args.hero_ids))
    report = build_report(hero_ids=hero_ids)
    path = write_report(report)
    print(_fmt(report))
    print('\n[hero_ids contados] %s' % ', '.join('%s->%s' % kv for kv in sorted(hero_ids.items())))
    print('[escrito] %s' % path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
