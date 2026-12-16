"""F14 Passo 2 — fiação dos reads vivos (base Suprema-only separada + chegada + fallback).

Prova OFFLINE (sem tela/clique/DB real):
  • load_db roteia por `filename` (população certa) e CACHEIA por caminho (não mistura bases);
  • SHADOW/OFF: decisão viva IDÊNTICA à sem-stats, mesmo com DB Suprema populada (fallback);
  • profile VAZIO (DB ausente/sem match) -> decisão byte-a-byte de hoje;
  • INSTRUMENTAÇÃO de chegada: o registro de cobertura carrega profile_nonempty/category,
    no log PRÓPRIO do villain_stats (não no shadow_mode/_emit_shadow do F12).
"""
import json
import os
import sys

# Importa os módulos DESTA worktree (frente F14), não da raiz _repo_software — é aqui que
# vivem as edições de fiação que este teste prova.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import villain_stats_shadow as VSS


def _mode(monkeypatch, value):
    if value is None:
        monkeypatch.delenv('NVT_VILLAIN_STATS', raising=False)
    else:
        monkeypatch.setenv('NVT_VILLAIN_STATS', value)
    VSS.reset()


def _state(positions, seats=None, aggressor=None, street='FLOP'):
    return dict(positions=positions, seats=(seats or {}), aggressor=aggressor,
                street=street, to_call={'to_call_bb': 0.0}, pot={'pot_bb': 6.0})


_SUP_DB = {'888': {'stats': {'vpip': 70, 'pfr': 4, 'foldcbet': 20}, 'hands': 300,
                   'category': 'fish', 'tags': ['station']}}


def _advise_fn(seen):
    def fn(vstats):
        seen.append(vstats)
        frac = 2 / 3 if vstats else 0.5
        return dict(status='ADVICE', recommended='bet', phase='postflop',
                    sizing={'fraction': frac, 'size_bb': 4.0 if vstats else 3.0})
    return fn


# ---------------------------------------------------- roteamento por população
def test_constantes_de_populacao_separadas():
    assert VSS.CASH_DB == 'exploit_db.json'
    assert VSS.SUPREMA_DB == 'suprema_field_db.json'
    assert VSS.CASH_DB != VSS.SUPREMA_DB            # nunca a mesma base


def test_load_db_cacheia_por_caminho_sem_misturar(tmp_path):
    VSS.reset()
    cash = tmp_path / 'exploit_db.json'
    sup = tmp_path / 'suprema_field_db.json'
    cash.write_text(json.dumps({'1': {'stats': {'vpip': 20}, 'hands': 99}}), encoding='utf-8')
    sup.write_text(json.dumps(_SUP_DB), encoding='utf-8')
    dc = VSS.load_db(path=str(cash))
    ds = VSS.load_db(path=str(sup))
    assert '1' in dc and '888' not in dc            # base cash
    assert '888' in ds and '1' not in ds            # base suprema — populações NÃO se misturam
    # 2ª leitura (cache): continua devolvendo a base certa de cada caminho
    assert VSS.load_db(path=str(cash)) is dc
    assert VSS.load_db(path=str(sup)) is ds


def test_load_db_ausente_devolve_vazio():
    VSS.reset()
    assert VSS.load_db(path='nao_existe_xyz.json') == {}


# ------------------------------------------- fallback byte-a-byte + chegada
def test_shadow_fallback_identico_e_instrumenta_chegada(monkeypatch, tmp_path):
    _mode(monkeypatch, 'shadow')
    log = tmp_path / 'vss.jsonl'
    monkeypatch.setenv('NVT_VILLAIN_STATS_LOG', str(log))
    seen = []
    st = _state({'hero': 'SB', 'seat0': 'BB'},
                seats={'hero': {'occupied': True}, 'seat0': {'occupied': True}})
    adv, cov = VSS.apply(site='suprema', table_key='k', state=st, hero=['Ah', 'Kd'],
                         board=['Ah', '7s', '2d'], seat_to_id={'hero': 111, 'seat0': 888},
                         db=_SUP_DB, advise_fn=_advise_fn(seen))
    # FALLBACK: o vivo é a decisão SEM stats (idêntica ao legado), apesar da DB populada.
    assert adv['sizing']['fraction'] == 0.5 and seen[0] is None
    # CHEGADA instrumentada no log próprio (profile não-vazio: fish do vilão 888).
    rows = [json.loads(l) for l in log.read_text(encoding='utf-8').splitlines() if l.strip()]
    covrec = next(r for r in rows if r['kind'] == 'coverage')
    assert covrec['profile_nonempty'] is True
    assert covrec['profile_category'] == 'fish'


def test_shadow_sem_match_profile_vazio_fallback(monkeypatch, tmp_path):
    _mode(monkeypatch, 'shadow')
    log = tmp_path / 'vss.jsonl'
    monkeypatch.setenv('NVT_VILLAIN_STATS_LOG', str(log))
    seen = []
    st = _state({'hero': 'SB', 'seat0': 'BB'},
                seats={'hero': {'occupied': True}, 'seat0': {'occupied': True}})
    # uid do vilão (999) NÃO está na base -> profile vazio -> comportamento de hoje.
    adv, cov = VSS.apply(site='suprema', table_key='k', state=st, hero=['Ah', 'Kd'],
                         board=['Ah', '7s', '2d'], seat_to_id={'hero': 111, 'seat0': 999},
                         db=_SUP_DB, advise_fn=_advise_fn(seen))
    assert adv['sizing']['fraction'] == 0.5 and seen == [None]   # nunca rodou a sombra
    rows = [json.loads(l) for l in log.read_text(encoding='utf-8').splitlines() if l.strip()]
    covrec = next(r for r in rows if r['kind'] == 'coverage')
    assert covrec['profile_nonempty'] is False and covrec['profile_category'] is None


if __name__ == '__main__':
    import pytest
    raise SystemExit(pytest.main([__file__, '-q']))
