"""CALIBRAÇÃO S0 (TRAVA 3) — agregação REPRODUZÍVEL das tendências populacionais sobre a
base LEGADA. MEDIÇÃO apenas; não altera motor algum.

Fonte REAL: logs/exploit_db.json (DB de vilões por ID, lido no vivo por
`field_live.load_exploit_db` / `villain_stats_shadow`). Cada entrada tem `hands` (tamanho
da amostra por vilão) e `stats` (vpip, pfr, threebet, af, steal, fold3bet, cbet, foldcbet),
mais category/tags.

Emite s0_population_aggregates.json com: inventário honesto, distribuição por stat (média
simples e PONDERADA por mãos, mediana, p25/p75), e a fração da população que cruza cada
GATE do motor (mapeando o número -> o gate que ele calibra). GAPS declarados.

Uso: python -I s0_aggregate.py <caminho_exploit_db.json> <saida.json>
"""
import json
import sys
from collections import Counter

STATS = ['vpip', 'pfr', 'threebet', 'af', 'steal', 'fold3bet', 'cbet', 'foldcbet']

# Gates do motor que cada número calibra (fonte: preflop_exploit.py / hud_exploit.py).
GATES = {
    'fold3bet>=55 (FOLD3BET_HIGH)': ('fold3bet', lambda v: v >= 55.0,
        'THREEBET_BLUFF_VS_FOLD3BET — alarga 3bet-blefe vs quem folda muito a 3bet'),
    'fold3bet<30 (station pré)': ('fold3bet', lambda v: v < 30.0,
        'NO_3BET_BLUFF_VS_STATION — vira 3bet-blefe em call vs station'),
    'foldcbet>=55 (station tag)': ('foldcbet', lambda v: v >= 55.0,
        'tag station (hud_exploit) — não blefa; aposta valor fino'),
    'cbet>=65 (cbet_heavy)': ('cbet', lambda v: v >= 65.0,
        'tag cbet pesado — check-raise/float mais'),
    'cbet<=45 (cbet_light)': ('cbet', lambda v: v <= 45.0,
        'tag cbet_light — o check dele é fraqueza; apostar quando passa'),
    'fold3bet>=60 (fold3bet_alto)': ('fold3bet', lambda v: v >= 60.0,
        'tag fold3bet alto (hud_exploit)'),
    'threebet>=10 (3bettor)': ('threebet', lambda v: v >= 10.0,
        'defesa vs 3bet mais larga / 4bet-blefe (campo 3beta muito)'),
}


def pctl(xs, p):
    if not xs:
        return None
    s = sorted(xs)
    i = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[i], 2)


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else 'logs/exploit_db.json'
    out = sys.argv[2] if len(sys.argv) > 2 else 's0_population_aggregates.json'
    db = json.load(open(src, encoding='utf-8'))

    n = len(db)
    hands = [int(v.get('hands') or 0) for v in db.values()]
    total_hands = sum(hands)
    tiers = {'>=30': 0, '>=50': 0, '>=100': 0, '>=500': 0}
    for h in hands:
        for t, lim in (('>=30', 30), ('>=50', 50), ('>=100', 100), ('>=500', 500)):
            if h >= lim:
                tiers[t] += 1

    # distribuição por stat (só vilões com amostra mínima >=30 mãos p/ o número ter sentido)
    QMIN = 30
    per_stat = {}
    for st in STATS:
        vals, wsum, w = [], 0.0, 0
        for v in db.values():
            h = int(v.get('hands') or 0)
            if h < QMIN:
                continue
            x = (v.get('stats') or {}).get(st)
            if isinstance(x, (int, float)):
                vals.append(float(x))
                wsum += float(x) * h
                w += h
        if vals:
            per_stat[st] = {
                'n_villains': len(vals),
                'media_simples': round(sum(vals) / len(vals), 2),
                'media_ponderada_por_maos': round(wsum / w, 2) if w else None,
                'mediana': pctl(vals, 50), 'p25': pctl(vals, 25), 'p75': pctl(vals, 75),
            }
        else:
            per_stat[st] = {'n_villains': 0, 'GAP': 'sem vilões com amostra >=%d' % QMIN}

    # fração da população (amostra >=30) que cruza cada gate
    gate_frac = {}
    elig = [v for v in db.values() if int(v.get('hands') or 0) >= QMIN]
    for label, (st, pred, spec) in GATES.items():
        hit = sum(1 for v in elig if isinstance((v.get('stats') or {}).get(st), (int, float))
                  and pred(float(v['stats'][st])))
        gate_frac[label] = {'frac_populacao_%': round(100.0 * hit / len(elig), 1) if elig else None,
                            'n': hit, 'calibra': spec}

    categories = Counter(v.get('category') for v in db.values())
    tags = Counter(t for v in db.values() for t in (v.get('tags') or []))

    result = {
        'fonte': src,
        'inventario': {
            'n_vilioes': n, 'total_maos_somadas': total_hands,
            'amostra_minima_para_stats': QMIN,
            'vilioes_por_tier_de_maos': tiers,
            'nota': ('exploit_db.json agrega stats por VILÃO (não por posição, não por size, '
                     'não por street/showdown). VPIP/PFR/3bet/fold3bet/steal/cbet/foldcbet '
                     'são os únicos campos presentes.'),
        },
        'distribuicao_por_stat': per_stat,
        'fracao_populacao_por_gate': gate_frac,
        'categorias': dict(categories.most_common()),
        'tags_frequentes': dict(tags.most_common(15)),
        'GAPS_declarados': [
            'SEM split por POSIÇÃO (exploit_db é agregado por vilão) -> VPIP/PFR/3bet "por posição" não computável.',
            'SEM distribuições de SIZE (open/3bet/c-bet por textura/donk/check-raise/probe/barris) -> não há dado de size no DB nem hands reais.',
            'SEM linhas de ataque × força no SHOWDOWN (WSD, 2º/3º barril, WWSF/WTSD/W$SD) -> maos_h2n são ESQUELETOS (jogadores "0","1"…, 0 fichas, sem ações/showdown).',
            'SEM fold-to-squeeze (não é campo do DB).',
            'PKO: 0 captura real (mtt_capture ws_frames=[]; bounty=0) -> PKO_BOUNTY_OVERLAY_10BB NÃO calibrável hoje.',
        ],
    }
    json.dump(result, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print('ok ->', out)
    print('vilões:', n, '| mãos somadas:', total_hands, '| com >=30 mãos:', tiers['>=30'])
    for st in ('vpip', 'pfr', 'threebet', 'fold3bet', 'cbet'):
        print('  ', st, per_stat[st])


if __name__ == '__main__':
    main()
