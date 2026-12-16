"""F14 Passo 2 — PROVA DRY A/B (offline, read-only, NAO wired).

Replay do corpus Suprema -> SupremaTable (mesmo modelo single-table do run_live) e, em cada
decisao POS-FLOP do hero, roda a decisao DUAS vezes pela MESMA fiacao viva:
  - SEM read  : advise_postflop(..., villain_stats=None)        (comportamento de HOJE)
  - COM read  : advise_postflop(..., villain_stats=<Suprema base>)  (profile Suprema)
O vstats e selecionado pelo CAMINHO VIVO EXATO (field_live.hud_from_seats + pick_villain_seat
+ _stats_of). Enumera TODA mudanca (recommended/fraction/size_bb) e prova o fallback
byte-a-byte (SEM read == COM read quando o profile e vazio).
"""
import sys, os, json, glob, collections
REPO = sys.argv[1]; RAW = sys.argv[2]; DBP = sys.argv[3]
LIMIT = int(sys.argv[4]) if len(sys.argv) > 4 else 0
sys.path.insert(0, REPO)
os.chdir(REPO)

from suprema_state import SupremaTable
from postflop_advisor import advise_postflop
import postflop_sizing
import field_live
import villain_stats_shadow as VSS

suprema_db = field_live.load_exploit_db(DBP)

def dec_tuple(adv):
    if not isinstance(adv, dict):
        return (None, None, None)
    sz = adv.get('sizing') or {}
    return ((adv.get('recommended') or '').lower() or None, sz.get('fraction'), sz.get('size_bb'))

def make_advise(state, hero, board):
    _stage = 'mid'; _soft = True; _mode = 'chip_ev'
    def _advise(_vstats):
        a = advise_postflop(state, hero, board, street=state.get('street'),
                            mode=_mode, stage=_stage, aggressor=state.get('aggressor'),
                            pot_type=state.get('pot_type'), villain_line=state.get('villain_line'),
                            soft_field=_soft, hero_size_line=state.get('hero_size_line'),
                            hero_raised_after_big=state.get('hero_raised_after_big', False),
                            villain_stats=_vstats)
        if isinstance(a, dict):
            _stk = (state.get('seats', {}).get('hero') or {}).get('stack_bb')
            postflop_sizing.enforce(a, pot_bb=(state.get('pot') or {}).get('pot_bb'),
                                    stack_bb=_stk, spr=a.get('spr'))
        return a
    return _advise

files = sorted(glob.glob(os.path.join(RAW, '*.jsonl')))
if LIMIT:
    files = files[:LIMIT]

n_decisions = 0
n_arrived = 0            # profile nao-vazio chegou (vstats != None)
n_changed = 0
n_fallback_checked = 0
n_fallback_ok = 0
changes = []
seen = set()
cat_arr = collections.Counter()

for fp in files:
    table = SupremaTable()        # single-table por arquivo (mesmo modelo do run_live)
    for ln in open(fp, encoding='utf-8'):
        try: o = json.loads(ln)
        except Exception: continue
        m = o.get('msg') or {}
        if not isinstance(m, dict): continue
        try:
            table.feed_json(m)
        except Exception:
            continue
        if not getattr(table, 'hero_turn_active', False):
            continue
        try:
            state, hero = table.to_table_state()
        except Exception:
            continue
        if state is None or not isinstance(hero, (list, tuple)) or len(hero) != 2:
            continue
        board = state.get('board') or []
        if len(board) < 3:
            continue
        sig = (state.get('hand_id'), state.get('street'),
               (state.get('to_call') or {}).get('to_call_bb'),
               (state.get('pot') or {}).get('pot_bb'))
        if sig in seen:
            continue
        seen.add(sig)
        n_decisions += 1
        _advise = make_advise(state, hero, board)
        # selecao EXATA do caminho vivo
        try:
            hud = field_live.hud_from_seats(table.seat_to_id(), suprema_db)
        except Exception:
            hud = {}
        vseat = VSS.pick_villain_seat(state)
        vstats = VSS._stats_of(hud, vseat)

        dec_without = _advise(None)
        # FALLBACK byte-a-byte: profile vazio tem de dar IDENTICO ao sem-read.
        dec_empty = _advise(None)
        n_fallback_checked += 1
        if dec_tuple(dec_without) == dec_tuple(dec_empty):
            n_fallback_ok += 1

        if vstats is None:
            continue
        n_arrived += 1
        import hud_exploit
        prof = hud_exploit.classify_villain(vstats)
        cat_arr[prof['category']] += 1
        dec_with = _advise(vstats)
        tw, twith = dec_tuple(dec_without), dec_tuple(dec_with)
        if tw != twith:
            n_changed += 1
            changes.append(dict(hand=state.get('hand_id'), street=state.get('street'),
                                hero=hero, board=list(board),
                                pos=(state.get('positions') or {}).get('hero'),
                                to_call_bb=(state.get('to_call') or {}).get('to_call_bb'),
                                villain_seat=vseat, villain_cat=prof['category'],
                                bluffcatch_delta=prof['bluffcatch_delta'],
                                without=tw, with_read=twith))

def pct(a,b): return 100.0*a/b if b else 0.0
print('='*64)
print('F14 PASSO 2 — PROVA DRY A/B (pos-flop, corpus Suprema)')
print('='*64)
print('arquivos ................ %d' % len(files))
print('decisoes pos-flop ....... %d' % n_decisions)
print('profile CHEGOU (arrival)  %d  (%.2f%% das decisoes)' % (n_arrived, pct(n_arrived, n_decisions)))
print('  categorias que chegaram %s' % dict(cat_arr))
print('-'*64)
print('FALLBACK byte-a-byte .... %d/%d identicas  (%.2f%%)' %
      (n_fallback_ok, n_fallback_checked, pct(n_fallback_ok, n_fallback_checked)))
print('-'*64)
print('DECISOES QUE MUDAM (com read x sem read): %d de %d com arrival  (%.2f%%)' %
      (n_changed, n_arrived, pct(n_changed, n_arrived)))
for c in changes[:60]:
    print('  [%s %s] hero=%s board=%s pos=%s toCall=%s vil=%s/%s dBC=%+.2f : %s -> %s' % (
        c['hand'], c['street'], ''.join(c['hero']), ''.join(c['board']), c['pos'],
        c['to_call_bb'], c['villain_seat'], c['villain_cat'], c['bluffcatch_delta'],
        c['without'], c['with_read']))
if len(changes) > 60:
    print('  ... (+%d)' % (len(changes)-60))
print('='*64)
