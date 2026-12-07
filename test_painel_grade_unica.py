"""OP O-5 — GRADE ÚNICA: a aba Grade do painel.py lê/escreve o MESMO store do cockpit
(grade_store/logs/grade.json), com conversão do grade_do_dia.json legado e projeção
derivada de volta p/ os leitores name->buyin. Store REAL em tmp (CWD isolado).

Cobre o plano de testes 1-9 da SPEC_OP_O5_GRADE_UNICA_2026-12-06.md:
  1 leitura converte o formato antigo         6 projeção derivada (compat name->buyin)
  2 escrita vai pro store único               7 migração única não duplica
  3 itens iguais nas duas vistas (cockpit)     8 fallback sem store
  4 preserva campos ricos (anti-perda)         9 dia diferente não vaza
  5 ADD / REMOVE / UPDATE por id

PURO/offline: nenhum GUI é instanciado; só a lógica de persistência de painel.py.
"""
import json
import types
from datetime import datetime

import pytest

import painel as P
import grade_store as GS


def _today():
    return datetime.now().strftime('%Y-%m-%d')


def _store():
    """Store REAL lido do disco (logs/grade.json relativo ao CWD de teste)."""
    return GS.GradeStore.load()


def _write_legacy(path, rows):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(rows, f, ensure_ascii=False)


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Isola painel.py num tmp: CWD=tmp (store => tmp/logs/grade.json, igual ao cockpit),
    GRADE_FILE e find_data apontados p/ o tmp (grade_do_dia.json legado/derivado)."""
    monkeypatch.chdir(tmp_path)
    legacy = tmp_path / 'grade_do_dia.json'
    monkeypatch.setattr(P, 'GRADE_FILE', str(legacy))
    monkeypatch.setattr(P, 'find_data', lambda name, **k: str(tmp_path / name))
    return types.SimpleNamespace(tmp=tmp_path, legacy=legacy, today=_today())


# ------------------------------------------------------------------ 1
def test_leitura_converte_formato_antigo(env):
    _write_legacy(env.legacy, [
        {'name': 'MICRO KO', 'start': '20:00', 'buyin_bb': 10, 'reg_opens': '19:30'},
        {'name': 'DEEP', 'start': '21:00', 'buyin_bb': 25},
    ])
    rows = P.load_grade()
    # devolve as linhas projetadas (4 campos + id)
    by_name = {r['name']: r for r in rows}
    assert set(by_name) == {'MICRO KO', 'DEEP'}
    assert by_name['MICRO KO']['start'] == '20:00'
    assert by_name['MICRO KO']['reg_opens'] == '19:30'
    assert float(by_name['MICRO KO']['buyin_bb']) == 10.0
    assert all(r.get('id') for r in rows)
    # IMPORTOU p/ o store único, com o mapeamento start->time, buyin_bb->buyin, reg_opens->reg_time
    tours = _store().list(env.today)
    assert len(tours) == 2
    micro = next(t for t in tours if t['name'] == 'MICRO KO')
    assert micro['time'] == '20:00'
    assert micro['reg_time'] == '19:30'
    assert micro['buyin'] == 10.0
    assert micro['date'] == env.today


# ------------------------------------------------------------------ 2
def test_escrita_vai_pro_store_unico(env):
    P.save_grade([{'name': 'TURBO', 'start': '22:00', 'buyin_bb': 5, 'reg_opens': '21:45'}])
    tours = _store().list(env.today)
    assert len(tours) == 1
    t = tours[0]
    assert t['name'] == 'TURBO' and t['time'] == '22:00'
    assert t['buyin'] == 5.0 and t['reg_time'] == '21:45'
    assert t['date'] == env.today


# ------------------------------------------------------------------ 3
def test_itens_iguais_nas_duas_vistas(env):
    import painel_cockpit as PC
    P.save_grade([{'name': 'MAIN', 'start': '20:30', 'buyin_bb': 50, 'reg_opens': '20:00'}])
    payload = PC._grade_payload(env.today)   # mesma GradeStore.load() / mesmo arquivo
    tours = payload['tournaments']
    assert any(t.get('name') == 'MAIN' and t.get('time') == '20:30'
               and t.get('buyin') == 50.0 and t.get('reg_time') == '20:00'
               for t in tours)


# ------------------------------------------------------------------ 4
def test_preserva_campos_ricos_anti_perda(env):
    # torneio RICO de hoje montado direto no store (campos que a aba simples não edita)
    s = _store()
    tid = s.add({'name': 'RICO', 'date': env.today, 'time': '19:00', 'buyin': 30.0,
                 'platform': 'Suprema', 'club': 'AK', 'tournament_id': 'T-123',
                 'fee': 3.0, 'time_chip': True, 'status': GS.REGISTRADO,
                 'template_id': 'tpl-xyz'})
    s.save()
    rows = P.load_grade()
    assert len(rows) == 1 and rows[0]['id'] == tid
    # edita SÓ um campo simples (horário) e salva
    rows[0]['start'] = '19:15'
    P.save_grade(rows)
    t = _store().get(tid)
    assert t is not None
    assert t['time'] == '19:15'                 # campo simples atualizou
    # campos ricos INTACTOS (nada zerado pelo round-trip de 4 campos)
    assert t['platform'] == 'Suprema'
    assert t['club'] == 'AK'
    assert t['tournament_id'] == 'T-123'
    assert t['fee'] == 3.0
    assert t['time_chip'] is True
    assert t['status'] == GS.REGISTRADO
    assert t['template_id'] == 'tpl-xyz'


# ------------------------------------------------------------------ 5
def test_add_remove_update_por_id(env):
    s = _store()
    t1 = s.add({'name': 'T1', 'date': env.today, 'time': '20:00', 'buyin': 10.0})
    t2 = s.add({'name': 'T2', 'date': env.today, 'time': '21:00', 'buyin': 20.0})
    s.save()
    rows = P.load_grade()
    assert {r['name'] for r in rows} == {'T1', 'T2'}
    # UPDATE t1 (renomeia), REMOVE t2 (ausente das linhas), ADD novo (iid de UI, sem id de store)
    novos = [
        {'id': t1, 'name': 'T1b', 'start': '20:00', 'buyin_bb': 10},
        {'id': 'I999', 'name': 'NOVO', 'start': '23:00', 'buyin_bb': 7},
    ]
    P.save_grade(novos)
    tours = _store().list(env.today)
    names = {t['name'] for t in tours}
    assert names == {'T1b', 'NOVO'}            # t2 removido
    assert _store().get(t1)['name'] == 'T1b'   # update por id
    assert _store().get(t2) is None            # remove
    novo = next(t for t in tours if t['name'] == 'NOVO')
    assert novo['id'] != 'I999'                # id de UI NÃO vira id de store (gera uuid)
    assert novo['time'] == '23:00' and novo['buyin'] == 7.0


# ------------------------------------------------------------------ 6
def test_projecao_derivada_compat_name_buyin(env, monkeypatch):
    import suprema_results as SR
    import operar_mesa as OM
    P.save_grade([{'name': 'KO SUNDAY', 'start': '20:00', 'buyin_bb': 33, 'reg_opens': '19:30'}])
    # arquivo legado derivado regravado, na forma chata que os leitores esperam
    data = json.loads(env.legacy.read_text(encoding='utf-8'))
    assert isinstance(data, list)
    row = next(r for r in data if r['name'] == 'KO SUNDAY')
    assert row['start'] == '20:00' and row['buyin_bb'] == 33.0 and row['reg_opens'] == '19:30'
    # leitor A: suprema_results.buyin_from_grade (path explícito)
    assert SR.buyin_from_grade(name='KO SUNDAY', grade_path=str(env.legacy)) == 33.0
    assert SR.buyin_from_grade(name='ko sunday extra', grade_path=str(env.legacy)) == 33.0  # substring
    # leitor B: operar_mesa._grade_buyin (find_data -> legado; cache resetado)
    monkeypatch.setattr(OM, 'find_data', lambda name, **k: str(env.legacy))
    OM._GRADE_CACHE['mtime'] = None
    assert OM._grade_buyin('KO SUNDAY') == 33.0


# ------------------------------------------------------------------ 7
def test_migracao_unica_nao_duplica(env):
    _write_legacy(env.legacy, [{'name': 'UNO', 'start': '20:00', 'buyin_bb': 10}])
    P.load_grade()                       # importa 1x
    assert len(_store().list(env.today)) == 1
    P.load_grade()                       # store já populado -> NÃO reimporta
    assert len(_store().list(env.today)) == 1


# ------------------------------------------------------------------ 8
def test_fallback_sem_store(env, monkeypatch):
    monkeypatch.setattr(P, '_grade_store', lambda: None)
    _write_legacy(env.legacy, [{'name': 'LEG', 'start': '20:00', 'buyin_bb': 10, 'reg_opens': '19:30'}])
    rows = P.load_grade()                # lê o legado chato (sem id)
    assert [r['name'] for r in rows] == ['LEG']
    assert 'id' not in rows[0]
    P.save_grade([{'name': 'LEG2', 'start': '21:00', 'buyin_bb': 12}])  # grava só o legado
    data = json.loads(env.legacy.read_text(encoding='utf-8'))
    assert [r['name'] for r in data] == ['LEG2'] and data[0]['buyin_bb'] == 12.0
    assert not (env.tmp / 'logs' / 'grade.json').exists()   # store NÃO foi tocado


# ------------------------------------------------------------------ 9
def test_dia_diferente_nao_vaza(env):
    s = _store()
    hoje = s.add({'name': 'HOJE', 'date': env.today, 'time': '20:00', 'buyin': 10.0})
    outro = s.add({'name': 'OUTRO', 'date': '2000-01-01', 'time': '20:00', 'buyin': 10.0})
    s.save()
    rows = P.load_grade()
    assert [r['name'] for r in rows] == ['HOJE']        # só o dia de hoje aparece
    P.save_grade(rows)                                   # salva só hoje
    assert _store().get(outro) is not None               # o de outro dia NÃO é removido
    assert _store().get(hoje) is not None
    assert {t['name'] for t in _store().list('2000-01-01')} == {'OUTRO'}
