"""F19 Passo 2 — PROVA A/B VIVA EM SOMBRA (offline, read-only, padrão F14/F18).

Replay do corpus Suprema -> SupremaTable (mesmo modelo single-table do run_live) e, em cada
decisão PRÉ-FLOP do hero, roda `advise_from_suprema` (o MESMO emit vivo, com o seam de sombra do
F19 já ligado) em três regimes, pela MESMA fiação:
  - OFF      : NVT_TAG_PREFLOP=off   (seam = no-op -> comportamento pré-F19)
  - SHADOW   : NVT_TAG_PREFLOP=shadow, tags REAIS (vazias hoje -> tag ausente)
  - SHADOW+🟡: NVT_TAG_PREFLOP=shadow, TagStore SINTÉTICA marcando todo vilão como `bote`
               (força a regra iso-vs-bote a MARCAR — é o pior caso p/ a invariância)

Prova:
  1) INVARIÂNCIA BYTE-A-BYTE: a decisão viva (recommended + mix + sizing) é IDÊNTICA nos três
     regimes — o attach NUNCA muta a decisão, nem quando a regra marcaria (ligado/desligado/ausente).
  2) DIVERGÊNCIAS ENUMERADAS: com a tag REAL (vazia hoje) conta tag_present/would_modulate (sinaliza
     o vazio, não assume); com a 🟡 sintética enumera, spot a spot, o que a regra iso-vs-limp
     (QQ+/AK vs bote) MARCARIA × a decisão real.

Uso: python f19_tag_preflop_ab_proof.py <REPO_worktree> <RAW_dir> [LIMIT_arquivos] [--invariance]
"""
import sys, os, json, glob, collections, copy

REPO = sys.argv[1]
RAW = sys.argv[2]
LIMIT = 0
ONLY_INV = False
for a in sys.argv[3:]:
    if a == '--invariance':
        ONLY_INV = True
    else:
        try:
            LIMIT = int(a)
        except ValueError:
            pass

sys.path.insert(0, REPO)
os.chdir(REPO)
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:                                            # noqa: BLE001
    pass

from suprema_state import SupremaTable, advise_from_suprema
from assistir_suprema import load_advisor
import tag_preflop_shadow as TPS
from player_tags import TagStore


def dec_tuple(adv):
    """(recommended, mix, sizing) comparável byte-a-byte. Ignora o campo de SOMBRA anexado."""
    if not isinstance(adv, dict):
        return (None, None, None)
    mix = tuple((m.get('action'), round(float(m.get('frequency') or 0.0), 6))
                for m in (adv.get('mix') or []))
    sz = adv.get('sizing') or {}
    szt = (sz.get('action'), sz.get('fraction'), sz.get('size_bb'), sz.get('basis'))
    return ((adv.get('recommended') or '').lower() or None, mix, szt)


class _AllBote:
    """TagStore sintética: TODO uid -> 'bote'. Pior caso p/ a invariância (a regra marca sempre)."""
    def tag_of(self, uid):
        return 'bote'


def run_once(table_state_fn, advisor, *, tag_mode, synthetic_bote=False):
    os.environ['NVT_TAG_PREFLOP'] = tag_mode
    TPS.reset()
    TPS.reset_store()
    if synthetic_bote:
        TPS._STORE_CACHE['store'] = _AllBote()
        TPS._STORE_CACHE['loaded'] = True
    return table_state_fn()


advisor = load_advisor()
files = sorted(glob.glob(os.path.join(RAW, '*.jsonl')))
if LIMIT:
    files = files[:LIMIT]

n_spots = 0
n_inv_ok = 0
n_tag_present_real = 0
n_rule_mark_synth = 0
seen = set()
marks = []

for fp in files:
    table = SupremaTable()
    for ln in open(fp, encoding='utf-8'):
        try:
            o = json.loads(ln)
        except Exception:                                    # noqa: BLE001
            continue
        m = o.get('msg') or {}
        if not isinstance(m, dict):
            continue
        try:
            table.feed_json(m)
        except Exception:                                    # noqa: BLE001
            continue
        if not getattr(table, 'hero_turn_active', False):
            continue
        try:
            state, hero = table.to_table_state()
        except Exception:                                    # noqa: BLE001
            continue
        if state is None or not isinstance(hero, (list, tuple)) or len(hero) != 2:
            continue
        if len(state.get('board') or []) >= 3:               # só PRÉ-FLOP
            continue
        sig = (state.get('hand_id'), (state.get('to_call') or {}).get('to_call_bb'),
               (state.get('pot') or {}).get('pot_bb'), tuple(hero))
        if sig in seen:
            continue
        seen.add(sig)
        n_spots += 1

        call = lambda: advise_from_suprema(table, advisor, mode='chip_ev', stage='mid')
        a_off = run_once(call, advisor, tag_mode='off')
        a_sh = run_once(call, advisor, tag_mode='shadow')
        a_bote = run_once(call, advisor, tag_mode='shadow', synthetic_bote=True)

        t_off, t_sh, t_bote = dec_tuple(a_off), dec_tuple(a_sh), dec_tuple(a_bote)
        if t_off == t_sh == t_bote:
            n_inv_ok += 1
        else:
            marks.append(dict(kind='INVARIANCE_FAIL', hand=state.get('hand_id'),
                              off=t_off, shadow=t_sh, bote=t_bote))

        # cobertura REAL (tags vazias hoje)
        sh = a_sh.get('tag_preflop_shadow') if isinstance(a_sh, dict) else None
        if sh and sh.get('tag'):
            n_tag_present_real += 1

        # o que a regra MARCARIA com a 🟡 sintética (enumerado spot a spot)
        shb = a_bote.get('tag_preflop_shadow') if isinstance(a_bote, dict) else None
        iso = (shb or {}).get('iso_vs_limp') if shb else None
        if iso and iso.get('would_modulate'):
            n_rule_mark_synth += 1
            if len(marks) < 80:
                marks.append(dict(kind='RULE_MARK', hand=state.get('hand_id'),
                                  spot=shb.get('spot'), hero=''.join(hero),
                                  pos=(state.get('positions') or {}).get('hero'),
                                  rule=iso.get('reason'), base=iso.get('base'),
                                  shadow_to=iso.get('shadow'),
                                  real_decision=t_bote[0]))


def pct(a, b):
    return 100.0 * a / b if b else 0.0


print('=' * 68)
print('F19 PASSO 2 — PROVA A/B VIVA EM SOMBRA (pré-flop, corpus Suprema)')
print('=' * 68)
print('arquivos .................. %d' % len(files))
print('spots pré-flop (hero turn)  %d' % n_spots)
print('-' * 68)
print('INVARIÂNCIA byte-a-byte ... %d/%d idênticas off=shadow=shadow+🟡  (%.2f%%)'
      % (n_inv_ok, n_spots, pct(n_inv_ok, n_spots)))
inv_fail = [x for x in marks if x['kind'] == 'INVARIANCE_FAIL']
if inv_fail:
    print('  !!! FALHAS DE INVARIÂNCIA: %d' % len(inv_fail))
    for x in inv_fail[:20]:
        print('    [%s] off=%s shadow=%s bote=%s' % (x['hand'], x['off'], x['shadow'], x['bote']))
else:
    print('  (zero mutações — o attach nunca tocou recommended/mix/sizing)')
if ONLY_INV:
    print('=' * 68)
    sys.exit(0 if not inv_fail else 1)
print('-' * 68)
print('tag REAL presente ......... %d/%d spots  (read de tag vazio hoje = esperado; sinalizado)'
      % (n_tag_present_real, n_spots))
print('regra iso-vs-bote MARCARIA  %d spots (com 🟡 SINTÉTICA — demonstra a marcação, NÃO assume tag)'
      % n_rule_mark_synth)
rule_marks = [x for x in marks if x['kind'] == 'RULE_MARK']
for x in rule_marks[:60]:
    print('  [%s] %s hero=%s pos=%s : %s (%s -> %s) | decisão real intocada=%s'
          % (x['hand'], x['spot'], x['hero'], x['pos'], x['rule'], x['base'],
             x['shadow_to'], x['real_decision']))
if len(rule_marks) > 60:
    print('  ... (+%d)' % (len(rule_marks) - 60))
print('=' * 68)
