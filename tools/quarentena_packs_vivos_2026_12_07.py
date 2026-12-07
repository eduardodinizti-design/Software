#!/usr/bin/env python
"""Quarentena P0-dado dos PACKS VIVOS (07/12/2026) — conserto do AA/KK/QQ-fold.

Reprodutível e IDEMPOTENTE. NÃO inventa frequência: apenas adiciona índices de mão
ao `outOfRange` do nó (o advisor devolve OUT_OF_RANGE -> fail-safe -> fallback
hand-aware nunca folda premium). Diff estrutural garantido = só `outOfRange` cresce.

CONTEXTO: o benchmark (F1-C) e o P0-dado trataram o pack HRC
`strategy_data/preflop_hrc/...` — que NENHUM código de produção carrega. O cérebro
vivo carrega `nvt-ranges-{eduardo,validados,deep}.json` de C:\\Meus Projetos\\Aplicativos.
Estes packs recomendavam FOLD de AA/KK/QQ (validated=True, executável via contrato
SAFETY_NONCOMMIT) em:
  - validados: nós HRC `pko_icm`@100bb (vs_3bet/open_raise) — freq=fold mas EV de uma
    ação não-fold é CLARAMENTE positiva (contradição = corrupção da ingestão HRC).
  - eduardo:   `reg_life_transcrito:open_raise:SB` chip_ev (transcrição Reg-Life
    corrompida; padrão não-monotônico raise@12 / fold@60-100).

CRITÉRIO (conservador, espelha o P0-dado — SÓ o inequívoco):
  - validados: hand in {AA,KK,QQ}; rec(freq)==fold; max(EV não-fold) > 0.05
               (freq CONTRADIZ a própria EV). Gate de stack: `open_raise` (first-in)
               em QUALQUER stack (ICM não justifica foldar premium ABRINDO); demais
               spots (facing) só deep @100 (curto facing-shove = FLAG, pode ser ICM).
  - eduardo:   hand in {AA,KK,QQ}; spot == 'open_raise'; rec(freq)==fold
               (sem EV no pack transcrito; foldar premium como open first-in é
               categoricamente errado — autorizado pelo Eduardo 07/12).
NÃO toca: facing-shove curto-ICM (fold de premium a shove sob risk premium = legítimo);
nós FACING @100 onde a EV NÃO contradiz (solve consistente = decisão Eduardo/Fase 7, FLAG).
Extensão 07/12 (2ª ordem): `open_raise` deixou de ter gate @100 (ressalva da Camille:
16 opens first-in premium, incl. AA 30/40bb, escapavam pelo gate).

Backup obrigatório ANTES: C:\\Meus Projetos\\Aplicativos\\_ranges_backup_2026-12-07_preQ\\
Uso:  python quarentena_packs_vivos_2026_12_07.py --apply   (sem --apply = dry-run)
"""
import argparse, json, os, sys

BASE = r'C:\Meus Projetos\Aplicativos'
PREM = ('AA', 'KK', 'QQ')
EPS = 0.05


def _hands_order():
    from preflop_advisor import PreflopAdvisor
    return PreflopAdvisor.from_file(os.path.join(BASE, 'nvt-ranges-validados.json')).hands


def _targets(node, hands, mode):
    """Índices de mão a quarentenar neste nó, pelo critério do pack."""
    acts, freq, ev = node['actions'], node['freq'], node.get('ev')
    oor = set(node.get('outOfRange') or [])
    ctx = node['context']
    out = []
    for h in PREM:
        i = hands.index(h)
        if i in oor:
            continue
        mix = {a: freq[a][i] for a in acts if freq[a][i] > 0}
        if not mix or max(mix, key=mix.get) != 'fold':
            continue
        if mode == 'validados':
            if not ev:
                continue
            nf = [ev[a][i] for a in acts if a != 'fold' and ev.get(a) and len(ev[a]) == 169]
            if not (nf and max(nf) > EPS):
                continue
            # ICM pode justificar foldar premium SÓ facing-shove; ABRIR (open_raise)
            # first-in nunca justifica -> quarentena em qualquer stack. Demais spots
            # (facing): restrito ao deep @100 (curto facing-shove = FLAG, pode ser ICM).
            if node['spot'] != 'open_raise' and ctx['stack'] != 100:
                continue
        elif mode == 'eduardo':
            if node['spot'] != 'open_raise':
                continue
        out.append(i)
    return out


def run(apply):
    hands = _hands_order()
    total = 0
    for mode in ('validados', 'eduardo'):
        path = os.path.join(BASE, 'nvt-ranges-%s.json' % mode)
        d = json.load(open(path, encoding='utf-8'))
        added = 0
        for node in d['nodes']:
            tg = _targets(node, hands, mode)
            if tg:
                oor = node.setdefault('outOfRange', [])
                oor.extend(tg)
                added += len(tg)
        print('%-10s %s: +%d (node,hand)' % (mode, 'APLICADO' if apply else 'dry-run', added))
        total += added
        if apply and added:
            json.dump(d, open(path, 'w', encoding='utf-8'), ensure_ascii=False)
    print('TOTAL: %d%s' % (total, '' if apply else ' (dry-run; use --apply)'))
    return total


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true', help='escreve nos packs vivos (idempotente)')
    args = ap.parse_args()
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + os.sep + '..')
    run(args.apply)
