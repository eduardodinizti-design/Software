"""F14 Passo 2 — BUILD OFFLINE da base de vilões SUPREMA-ONLY (chaveada por uid Suprema).

Reconstrói as mãos do corpus de REDE da Suprema (logs/suprema_raw/*.jsonl) com o MESMO
pipeline já validado (SupremaHandBuilder -> HandAccumulator -> hand_history_emit -> texto
Hand2Note), extrai os 8 stats por jogador com `field_stats.build_field` e grava uma base
**SEPARADA** `logs/suprema_field_db.json`, chaveada pelo **uid Suprema**.

POPULAÇÕES NÃO SE MISTURAM: a base de cash PPPoker (`exploit_db.json`) **não é lida nem
tocada** por este tool. Achado de segurança do F14 Passo 1: os espaços de uid Suprema×cash
se sobrepõem numericamente — casar o uid Suprema contra a base cash = ler população errada.

READ-ONLY sobre o corpus; o único arquivo escrito é a base nova (gitignored). Não liga
nada, não arma, não toca caminho de clique. OFFLINE.

Uso:
    python suprema_field_build.py --raw logs/suprema_raw --out logs/suprema_field_db.json
A base resultante é consumida por `field_live.hud_from_seats` (mesmo esquema do exploit_db:
rec['stats'] + rec['hands'] + category/tags), com o gate MIN_HANDS=30 aplicado NA LEITURA.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from hand_accumulator import HandAccumulator          # noqa: E402
from suprema_hand_builder import SupremaHandBuilder    # noqa: E402
import field_stats                                     # noqa: E402
import hud_exploit                                     # noqa: E402

# os 8 stats na ordem/claves que classify_villain consome (via field_live.hud_from_seats).
_STAT_KEYS = ('vpip', 'pfr', 'threebet', 'af', 'steal', 'fold3bet', 'cbet', 'foldcbet')


def replay_corpus(raw_dir, *, limit_files=None):
    """Replay offline: devolve (lista de textos de mão, n_linhas, n_rooms, n_hands).

    Um SupremaHandBuilder POR roomID (mesa); acc (mãos do hero) e observed_acc (mãos só de
    vilão, pós-bust/observadas) ambos coletados — os stats somam toda a população da mesa."""
    texts = []

    def collect(text, hand):
        texts.append(text)

    builders = {}

    def get_builder(room):
        b = builders.get(room)
        if b is None:
            acc = HandAccumulator(room='SupremaPoker', tournament_id='0',
                                  table_tag=str(room), max_seats=9, on_hand=collect)
            obs = HandAccumulator(room='SupremaPoker', tournament_id='0',
                                  table_tag=str(room), max_seats=9, on_hand=collect)
            b = SupremaHandBuilder(acc, observed_acc=obs)
            builders[room] = b
        return b

    files = sorted(glob.glob(os.path.join(raw_dir, '*.jsonl')))
    if limit_files:
        files = files[:limit_files]
    nlines = 0
    for fp in files:
        for ln in open(fp, encoding='utf-8'):
            nlines += 1
            try:
                o = json.loads(ln)
            except Exception:                           # noqa: BLE001
                continue
            m = o.get('msg') or {}
            if not isinstance(m, dict):
                continue
            d = m.get('data') or {}
            room = d.get('roomID') if isinstance(d, dict) else None
            if room is None:
                continue
            get_builder(room).feed(m)
    # flush das mãos ainda abertas
    for b in builders.values():
        for a in (b.acc, b.observed_acc):
            if a is None:
                continue
            try:
                a.on_hand_over()
            except Exception:                           # noqa: BLE001
                pass
    return texts, nlines, len(builders), len(texts)


def build_db(raw_dir, *, min_store=1, limit_files=None):
    """Constrói o dict {uid: registro} da base Suprema-only + um relatório de medição."""
    texts, nlines, nrooms, nhands = replay_corpus(raw_dir, limit_files=limit_files)
    field = field_stats.build_field('\n\n'.join(texts))

    db = {}
    for name, p in field.players.items():
        if not p.hands or p.hands < min_store:
            continue
        s = field.stats(name)
        if not s:
            continue
        stats = {k: s.get(k) for k in _STAT_KEYS}
        # classify_villain recomputa category/tags/flags a partir dos stats (fonte única do
        # perfil no advisor). Guardamos como METADADO coerente com o schema do exploit_db.
        prof = hud_exploit.classify_villain(stats)
        db[str(name)] = {
            'hands': int(p.hands),
            'stats': stats,
            'category': prof['category'],
            'tags': prof['tags'],
            'aggressive': prof['aggressive'],
            'passive': prof['passive'],
            'bluffcatch_delta': prof['bluffcatch_delta'],
            '_source': 'suprema_field',       # proveniência: base construída do corpus Suprema
            '_population': 'suprema',          # NUNCA misturar com a base cash PPPoker
        }
    report = dict(lines=nlines, rooms=nrooms, hands_built=nhands,
                  players=len(field.players), stored=len(db))
    return db, report


def _main(argv=None):
    ap = argparse.ArgumentParser(description='Build offline da base de vilões Suprema-only.')
    ap.add_argument('--raw', default=os.path.join('logs', 'suprema_raw'))
    ap.add_argument('--out', default=os.path.join('logs', 'suprema_field_db.json'))
    ap.add_argument('--min-store', type=int, default=1,
                    help='amostra mínima para GRAVAR (a LEITURA ainda exige MIN_HANDS=30).')
    ap.add_argument('--limit-files', type=int, default=None)
    ap.add_argument('--dry-run', action='store_true', help='não grava; só mede.')
    a = ap.parse_args(argv)

    db, rep = build_db(a.raw, min_store=a.min_store, limit_files=a.limit_files)

    import collections
    ge30 = sum(1 for v in db.values() if v['hands'] >= 30)
    ge100 = sum(1 for v in db.values() if v['hands'] >= 100)
    cats = collections.Counter(v['category'] for v in db.values() if v['hands'] >= 30)
    print('=' * 64)
    print('SUPREMA FIELD DB — build offline (populacao Suprema-only)')
    print('=' * 64)
    print('linhas lidas .......... %d' % rep['lines'])
    print('mesas (roomID) ........ %d' % rep['rooms'])
    print('maos reconstruidas .... %d' % rep['hands_built'])
    print('jogadores (uid) ....... %d' % rep['players'])
    print('gravados (>=%d maos) ... %d' % (a.min_store, rep['stored']))
    print('  destes, >=30 maos ... %d   (uteis na LEITURA, gate MIN_HANDS)' % ge30)
    print('  destes, >=100 maos .. %d' % ge100)
    print('  categorias (>=30) ... %s' % dict(cats))
    if a.dry_run:
        print('[dry-run] NAO gravou.')
        return 0
    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or '.', exist_ok=True)
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump(db, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print('base gravada em: %s' % os.path.abspath(a.out))
    return 0


if __name__ == '__main__':
    raise SystemExit(_main())
