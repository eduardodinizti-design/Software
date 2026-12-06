"""Passo 5C — proveniência de ranges (R-P0-3 / R-P0-5). Log PASSIVO: NÃO altera decisão.

O 5C adiciona registro de proveniência (espelha _log_gap): _PROV_SEEN + _log_provenance ->
logs/proveniencia_ranges.jsonl; colisões de merge carregam sha256 vencedora/perdedora +
contexto; log_provenance(known_gaps=...) despeja colisões e lacunas conhecidas; from_files
marca cada nó com source_sha256 (INERTE ao lookup); o abstain de lookup vivo registra a lacuna
SEM mudar o retorno/ação.

Blindagem anti-sombra: este dir no início do sys.path ANTES dos imports; guard pack-independente
exige _log_provenance/log_provenance no fonte do advisor resolvido (a sombra do Stable, sem 5C,
falha ALTO). Testes sintéticos (tempfile) — não dependem dos packs reais.
"""
import hashlib
import inspect
import json
import os
import sys

# --- Blindagem anti-sombra: Next (este dir) tem precedência.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

import preflop_advisor as _pa
from preflop_advisor import PreflopAdvisor
from preflop_study import RANKS

# --- GUARD ANTI-SOMBRA (pack-independente): exige o 5C no fonte do advisor resolvido.
_src = inspect.getsource(_pa)
assert 'def _log_provenance' in _src and 'def log_provenance' in _src, (
    "sombra do Stable sem o 5C (ou módulo errado): " + os.path.abspath(_pa.__file__))
assert '_repo_software' not in os.path.abspath(_pa.__file__).replace(os.sep, '/'), (
    "preflop_advisor carregado da cópia Stable: " + _pa.__file__)

HANDS = [r + r for r in RANKS] + [a + b + s for i, a in enumerate(RANKS)
                                  for b in RANKS[i + 1:] for s in ('s', 'o')]


def _row(freqs):
    return [float(freqs.get(HANDS[k], 0.0)) for k in range(169)]


def _node(node_id, raise_freq, *, hero='BTN', stack=25, validated=True, source='t'):
    raise_row = _row({'AKs': raise_freq})
    fold_row = [round(1.0 - r, 6) for r in raise_row]
    return dict(id=node_id, context=dict(mode='chip_ev', format='regular', stage='mid',
                players=9, stack=stack), spot='open_raise', hero=hero, vs=[],
                validated=validated, evUnit='bb', legalActions=['fold', 'raise'],
                actions=['raise', 'fold'], freq={'raise': raise_row, 'fold': fold_row},
                ev={'raise': [0.0] * 169, 'fold': [0.0] * 169}, outOfRange=[], source=source)


def _write_pack(path, nodes):
    pack = dict(format='nvt-range-export', version=1, engineCommit='t', hands=HANDS, nodes=nodes)
    path.write_text(json.dumps(pack), encoding='utf-8')
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# R-P0-3: colisão de merge registra sha256 vencedora/perdedora + contexto.
def test_colisao_carrega_sha256_e_contexto(tmp_path):
    f1 = tmp_path / 'p1.json'
    f2 = tmp_path / 'p2.json'
    s1 = _write_pack(f1, [_node('n1', 0.6, source='p1')])   # validado
    s2 = _write_pack(f2, [_node('n2', 0.3, source='p2')])   # colide na MESMA key
    assert s1 != s2
    a = PreflopAdvisor.from_files(str(f1), str(f2))
    assert a.collisions, "deveria haver colisão de merge (mesma key em 2 packs)"
    c = a.collisions[0]
    # proveniência presente
    assert 'sha256_winner' in c and 'sha256_loser' in c
    assert c['sha256_winner'] in (s1, s2)
    assert isinstance(c['sha256_loser'], list) and c['sha256_loser']
    assert {c['sha256_winner'], *c['sha256_loser']} == {s1, s2}
    # contexto da colisão
    assert c.get('spot') == 'open_raise' and c.get('mode') == 'chip_ev' and c.get('stack') == 25


# from_files marca cada nó com source_sha256 (INERTE ao lookup).
def test_source_sha256_inerte_ao_lookup(tmp_path):
    f1 = tmp_path / 'p.json'
    s1 = _write_pack(f1, [_node('n1', 0.6)])
    a = PreflopAdvisor.from_files(str(f1))
    # todo nó tem o sha da sua fonte
    for n in a._index.values():
        assert n.get('source_sha256') == s1
    # o lookup continua funcionando normalmente (campo é inerte)
    r = a.advise(hero_cards=['Ah', 'Kh'], hero_position='BTN', stack_bb=25)
    assert r['status'] == 'ADVICE'
    mix = {m['action']: m['frequency'] for m in r['mix']}
    assert abs(mix.get('raise', 0.0) - 0.6) < 1e-6


# log_provenance(known_gaps) devolve nº = colisões + lacunas; não quebra.
def test_log_provenance_conta_colisoes_mais_gaps(tmp_path):
    _pa._PROV_SEEN.clear()
    f1 = tmp_path / 'p1.json'
    f2 = tmp_path / 'p2.json'
    _write_pack(f1, [_node('n1', 0.6, source='p1')])
    _write_pack(f2, [_node('n2', 0.3, source='p2')])
    a = PreflopAdvisor.from_files(str(f1), str(f2))
    ncol = len(a.collisions)
    assert ncol >= 1
    gaps = [dict(mode='pko_icm', spot='vs_3bet', stack=20, reason='KNOWN_MATRIX_GAP_NO_NODE'),
            dict(mode='pko', spot='vs_3bet', stack=20)]
    n = a.log_provenance(known_gaps=gaps)
    assert n == ncol + len(gaps)


# _log_provenance deduplica por (key, reason) e NUNCA levanta.
def test_log_provenance_dedup_e_nao_quebra():
    _pa._PROV_SEEN.clear()
    e = dict(key='K1', reason='R', spot='vs_3bet', mode='pko', stack=20)
    _pa._log_provenance(dict(e))
    before = len(_pa._PROV_SEEN)
    _pa._log_provenance(dict(e))                  # repetido -> dedup
    assert len(_pa._PROV_SEEN) == before == 1
    _pa._log_provenance(dict(e, reason='R2'))     # reason diferente -> nova entrada
    assert len(_pa._PROV_SEEN) == 2
    _pa._log_provenance({'coisa': object()})      # entrada estranha -> não quebra
    _pa._PROV_SEEN.clear()


# INVARIÂNCIA DE DECISÃO: o abstain de lookup vivo continua ABSTAIN (5C só registra).
def test_abstain_vivo_inalterado_pelo_5c(tmp_path):
    f1 = tmp_path / 'p.json'
    _write_pack(f1, [_node('n1', 0.6, hero='BTN', stack=25)])
    a = PreflopAdvisor.from_files(str(f1))
    # consulta um contexto SEM nó (stack bem diferente, spot sem cobertura) -> abstain
    r = a.advise(hero_cards=['2c', '7d'], hero_position='UTG', stack_bb=63, spot='vs_3bet',
                 vs=[('UTG', 2.5), ('HJ', 8.0)])
    assert r['status'] == 'ABSTAIN'
    assert r.get('recommended') in (None, 'fold') or 'reason' in r
