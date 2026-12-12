"""F3 / G6 (Camille 11/12) — importador legado IDEMPOTENTE: dedupe por hand_id + merge incremental.

AC-FIX3-5: reingerir os MESMOS .txt NÃO duplica (dedupe por hand_id, não só por caminho) e o merge
é INCREMENTAL (não zera o histórico). É a base que alimenta o HUD desde o início. Arquivo LIMPO
(sem sys.path.insert pro clone). Ver SPEC_FIX3_READS_TAGS_DB_2026-12-10.md §2 / G6."""
import json
import os

from field_stats import Field
from field_exploit import accumulate_master, ingest_incremental, build_exploit_db, _collect_files

_tpl = """PPPoker Hand #%d:  Tournament #9, $0 USD Hold'em No Limit - Level  (50/100 - Ante 0) -  UTC
Table 'T' 6-max Seat #1 is the button
Seat 1: NIT (10000 in chips)
Seat 2: FISH (10000 in chips)
Seat 3: LAG (10000 in chips)
NIT: posts small blind 50
FISH: posts big blind 100
*** HOLE CARDS ***
Dealt to NIT [Ah Kh]
%s
*** SUMMARY ***
Total pot 300 | Rake 0
"""


def _corpus(lo, hi):
    """Mãos com #id em [lo, hi). LAG abre toda mão (hands conta 1x por mão por jogador sentado)."""
    body = "LAG: raises 200 to 300\nNIT: folds\nFISH: calls 200"
    return '\n'.join(_tpl % (i, body) for i in range(lo, hi))


def _write(tmp, name, lo, hi):
    p = tmp / name
    p.write_text(_corpus(lo, hi), encoding='utf-8')
    return str(p)


# ---------- dedupe por HAND_ID (não só por caminho) ----------
def test_dedupe_por_hand_id_entre_arquivos_diferentes(tmp_path):
    # A = mãos 1..100 ; B = mãos 51..150 -> 50 mãos (51..100) aparecem nos DOIS arquivos.
    a = _write(tmp_path, "a.txt", 1, 101)
    b = _write(tmp_path, "b.txt", 51, 151)
    files = _collect_files([a, b])
    assert len(files) == 2                                  # caminhos distintos (dedupe de path não pega)
    master = accumulate_master(files)                       # dedupe por hand_id
    db = build_exploit_db(Field(master), min_hands=50)
    assert db['LAG']['hands'] == 150                        # união distinta, NÃO 200


def test_mesmo_arquivo_2x_ainda_idempotente(tmp_path):
    a = _write(tmp_path, "a.txt", 1, 101)
    master = accumulate_master([a, a])                      # mesmo path 2x (lista crua, sem _collect_files)
    db = build_exploit_db(Field(master), min_hands=50)
    assert db['LAG']['hands'] == 100                        # hand_id dedup pega mesmo sem dedupe de path


# ---------- merge INCREMENTAL + idempotência entre RUNS ----------
def test_ingest_incremental_nao_zera_historico_e_idempotente(tmp_path):
    out = str(tmp_path / "exploit_db.json")
    a = _write(tmp_path, "a.txt", 1, 101)      # mãos 1..100
    b = _write(tmp_path, "b.txt", 51, 151)     # mãos 51..150 (overlap 51..100)

    db1, new1, tot1 = ingest_incremental([a], out=out, min_hands=50)
    assert new1 == 100 and tot1 == 100
    assert db1['LAG']['hands'] == 100

    db2, new2, tot2 = ingest_incremental([b], out=out, min_hands=50)   # INCREMENTAL
    assert new2 == 50                                       # só as 50 novas (101..150) entram
    assert tot2 == 150
    assert db2['LAG']['hands'] == 150                       # histórico de A preservado + novas de B

    db3, new3, tot3 = ingest_incremental([b], out=out, min_hands=50)   # reingerir B
    assert new3 == 0 and tot3 == 150                        # idempotente: nada novo
    assert db3['LAG']['hands'] == 150

    # o DB em disco reflete o cumulativo + o sidecar guarda os hand_ids ingeridos
    on_disk = json.load(open(out, encoding='utf-8'))
    assert on_disk['LAG']['hands'] == 150
    side = json.load(open(out + '.master.json', encoding='utf-8'))
    assert len(side['ingested']) == 150


def test_rebuild_zera_o_sidecar(tmp_path):
    out = str(tmp_path / "exploit_db.json")
    a = _write(tmp_path, "a.txt", 1, 101)
    b = _write(tmp_path, "b.txt", 51, 151)
    ingest_incremental([a], out=out, min_hands=50)
    ingest_incremental([b], out=out, min_hands=50)          # cumulativo 150
    db, new, tot = ingest_incremental([a], out=out, min_hands=50, rebuild=True)
    assert tot == 100 and new == 100                        # rebuild ignora o sidecar anterior
    assert db['LAG']['hands'] == 100


def test_proveniencia_platform_preservada_no_incremental(tmp_path):
    out = str(tmp_path / "exploit_db.json")
    a = _write(tmp_path, "a.txt", 1, 101)
    db, _, _ = ingest_incremental([a], out=out, min_hands=50, platform='pppoker')
    # chave composta (plataforma, uid) e proveniência marcada (G1/AC-FIX3-6 intactos)
    assert 'pppoker|LAG' in db
    assert db['pppoker|LAG']['platform'] == 'pppoker'
