"""D2c (Camille) — DERIVA as frequências dos sub-nós v2 do c-bet IP a partir dos EXEMPLOS
SOLVER do cap. 2 do guia, substituindo as regras 1/3 e 1/2. REPRODUTÍVEL e carimbado.

Fonte dos dados: `guia_base/exemplos_posflop.jsonl` — vive na MAIN (fora da branch de sombra).
Rode a partir da branch com:
    git show origin/main:guia_base/exemplos_posflop.jsonl > /tmp/ex.jsonl
    python d2c_derive_cbet_ip_v2.py /tmp/ex.jsonl

Mapa de nó -> classes do guia (SÓ proveniência 'SOLVER'; HEURISTICA não entra):
  - par_baixo_mais_draw: 'par' + 'baixo' na classe (G3: third pair / par de mão baixo) E draw
    REAL (flush draw / duas pontas / gutshot / combo; backdoor-só NÃO conta).
  - oesd: 'duas pontas' na classe SEM par feito (sem par / A-high / K-high).

Ações canônicas: check | bet_33 (≈1/3) | bet_50 (≈1/2) | bet_75 (≈2/3). "Aposta NN%":
  33/35->bet_33 ; 50/55->bet_50 ; 70/75->bet_75. Cada exemplo = 1 spot (peso igual); as
  sub-frequências "(PP%)" dentro de um `jogada` misto são respeitadas; normaliza por N.

Carimbo: N>=SOLVER_MIN exemplos SOLVER -> 'SOLVER-exemplo'; senão 'construção' (N insuficiente).
"""
import json
import re
import sys
from collections import defaultdict

SOLVER_MIN = 5   # abaixo disto a classe é fina demais p/ ser SOLVER-grade -> 'construção'
_REAL_DRAW = ('flush draw', 'duas pontas', 'gutshot', 'combo')
_MADE_PAIR = ('top pair', 'segundo par', 'par baixo', 'par de m', 'overpair',
              'dois pares', 'par de bolso', 'trinca', 'set', 'two_pair')


def _norm(c):
    return (c or '').lower()


def is_par_baixo_mais_draw(classe):
    c = _norm(classe)
    if not ('par' in c and 'baixo' in c):   # par baixo (3rd pair) ou par de mão baixo (underpair)
        return False
    has_real = any(d in c for d in _REAL_DRAW)  # 'flush draw de nuts' contém 'flush draw'
    return has_real


def is_oesd(classe):
    c = _norm(classe)
    if 'duas pontas' not in c:               # OESD = duas pontas
        return False
    if any(p in c for p in _MADE_PAIR):      # nosso nó oesd exige SEM par feito
        return False
    return ('sem par' in c) or ('a-high' in c) or ('k-high' in c)


def _size_to_action(pct):
    if pct <= 40:
        return 'bet_33'
    if pct <= 60:
        return 'bet_50'
    return 'bet_75'


def parse_jogada(jog):
    """'Aposta 33% (74%) | Check (26%)' -> {'bet_33':0.74,'check':0.26}; normaliza p/ somar 1."""
    out = defaultdict(float)
    parts = [p.strip() for p in str(jog or '').split('|') if p.strip()]
    tmp = []
    for p in parts:
        m = re.search(r'\((\d+)%\)', p)
        w = (int(m.group(1)) / 100.0) if m else None
        label = re.sub(r'\s*\(\d+%\)\s*', '', p).strip()
        if label.lower().startswith('check'):
            act = 'check'
        else:
            mm = re.search(r'(\d+)%', label)
            act = _size_to_action(int(mm.group(1))) if mm else 'check'
        tmp.append((act, w))
    known = sum(w for _, w in tmp if w is not None)
    n_unknown = sum(1 for _, w in tmp if w is None)
    rem = max(0.0, 1.0 - known)
    for act, w in tmp:
        out[act] += w if w is not None else (rem / n_unknown if n_unknown else 0.0)
    tot = sum(out.values()) or 1.0
    return {a: v / tot for a, v in out.items()}


def derive(rows, pred):
    sel = [r for r in rows if str(r.get('cap')) == '2'
           and str(r.get('proveniencia', '')).upper() == 'SOLVER' and pred(r.get('classe', ''))]
    agg = defaultdict(float)
    for r in sel:
        for a, w in parse_jogada(r.get('jogada')).items():
            agg[a] += w
    n = len(sel)
    dist = {a: round(v / n, 4) for a, v in sorted(agg.items())} if n else {}
    prov = 'SOLVER-exemplo' if n >= SOLVER_MIN else 'construção'
    return {'n': n, 'dist': dist, 'proveniencia': prov,
            'exemplos': [(r.get('classe'), r.get('jogada')) for r in sel]}


def main(path):
    rows = [json.loads(l) for l in open(path, encoding='utf-8') if l.strip()]
    res = {'par_baixo_mais_draw': derive(rows, is_par_baixo_mais_draw),
           'oesd': derive(rows, is_oesd), 'SOLVER_MIN': SOLVER_MIN}
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'exemplos_posflop.jsonl')
