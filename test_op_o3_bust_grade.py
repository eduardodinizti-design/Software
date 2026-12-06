"""Testes OFFLINE do O-3 (G-C3): bust -> finaliza o item da Grade do Dia.

Cobre a SPEC_OP_O3_BUST_GRADE_2026-12-06.md §5 (casos 1..10):

  match_grade_row / make_grade_resolver (PUROS):
    1  casa por NOME exato -> finaliza (via make_bust_finalizer)
    2  TOURNAMENT_ID exato tem PRIORIDADE sobre nome
    3  casa por SUBSTRING quando não há exato
    4  AMBÍGUO (>1 equivalente) -> NÃO marca, só loga
    5  SEM match -> NÃO marca
    6  escopo por DIA/SALA (outro date/platform é excluído dos candidatos)
    7  grade ausente/corrompida -> None (não levanta)

  Plugagem + GATE (replica fiel do suprema_agente._on_bust, que não é importável
  offline — exige Frida/janela). `_on_bust_like` reproduz EXATAMENTE a composição e o
  gate do patch aprovado:
      row = recorder(column, tile)                      # grava SEMPRE (o bust aconteceu)
      if control is None or control.execution_allowed():# MESMO gate do clique SAIR
          finalize(column, tile)                        # muta a grade só ARMADO
      (try/except best-effort: finalizador nunca derruba o vigia)
    8  ARMADO (execution_allowed=True)  -> grava E finaliza (grade FINALIZADO)
    9  DRY/pausado (execution_allowed=False) -> grava mas NÃO muta a grade
    10 finalizador que levanta -> engolido; row volta; grade intacta

Tudo injetado (store em tempfile, control stub) — sem janela, sem OCR, sem clique.
"""
import json
import os
import tempfile
import unittest

from grade_store import GradeStore, FINALIZADO, EM_EXECUCAO, PROGRAMADO
import grade_runner as R

DATE = '2026-12-06'


def _tmp_path():
    fd, path = tempfile.mkstemp(suffix='.json')
    os.close(fd)
    return path


def _save(path, tours):
    """Monta uma grade em `path` com os torneios `tours` (dicts). Devolve a lista de ids."""
    s = GradeStore(path=path)
    ids = [s.add(t) for t in tours]
    s.save(path)
    return ids


def _resolver(path, *, platform='Suprema', name=None, tournament_id='', date=DATE, log=None):
    return R.make_grade_resolver(path, platform=platform, name=name,
                                 tournament_id=tournament_id, date=date, log=log)


class _Control:
    """Stub do BotControl: execution_allowed() fixo (gate ARMADO/DRY)."""
    def __init__(self, allowed):
        self._allowed = allowed

    def execution_allowed(self):
        return self._allowed


def _on_bust_like(column, tile, *, control, recorder, finalize):
    """Replica FIEL do suprema_agente._on_bust (gate + best-effort). Grava o resultado
    SEMPRE; finaliza a grade só atrás do MESMO gate do clique SAIR; exceção do finalizador
    é engolida (nunca derruba o vigia)."""
    row = recorder(column=column, tile=tile)
    try:
        if control is None or control.execution_allowed():
            finalize(column=column, tile=tile)
    except Exception:
        pass
    return row


# ───────────────────────── 1..7: resolve_id / match_grade_row (puros) ─────────────────────────
class ResolveTests(unittest.TestCase):

    def test_01_nome_exato_finaliza(self):
        path = _tmp_path()
        try:
            tid = _save(path, [dict(name='MINI KO', platform='Suprema', date=DATE, time='20:00')])[0]
            on_bust = R.make_bust_finalizer(path, resolve_id=_resolver(path, name='MINI KO'))
            self.assertEqual(on_bust(column=0, tile=None), tid)
            self.assertEqual(GradeStore.load(path).get(tid)['status'], FINALIZADO)
        finally:
            os.remove(path)

    def test_02_tournament_id_tem_prioridade_sobre_nome(self):
        path = _tmp_path()
        try:
            # A: casa pelo tournament_id; B: casaria pelo nome do bust -> id vence.
            ids = _save(path, [
                dict(name='ALGO OUTRO', platform='Suprema', date=DATE, time='20:00',
                     tournament_id='12345'),
                dict(name='MINI', platform='Suprema', date=DATE, time='21:00', tournament_id=''),
            ])
            m = R.match_grade_row(GradeStore.load(path).list(DATE),
                                  platform='Suprema', name='MINI', tournament_id='12345', date=DATE)
            self.assertEqual(m['reason'], 'TOURNAMENT_ID')
            self.assertEqual(m['id'], ids[0])
            self.assertFalse(m['ambiguous'])
        finally:
            os.remove(path)

    def test_03_substring_quando_sem_exato(self):
        path = _tmp_path()
        try:
            tid = _save(path, [dict(name='MINI KO BOUNTY', platform='Suprema', date=DATE,
                                    time='20:00')])[0]
            resolve = _resolver(path, name='MINI KO')      # 'miniko' ⊂ 'minikobounty'
            self.assertEqual(resolve(column=0, tile=None), tid)
            on_bust = R.make_bust_finalizer(path, resolve_id=resolve)
            self.assertEqual(on_bust(column=0, tile=None), tid)
            self.assertEqual(GradeStore.load(path).get(tid)['status'], FINALIZADO)
        finally:
            os.remove(path)

    def test_04_ambiguo_nao_marca_so_loga(self):
        path = _tmp_path()
        try:
            ids = _save(path, [
                dict(name='MINI', platform='Suprema', date=DATE, time='20:00'),
                dict(name='MINI', platform='Suprema', date=DATE, time='21:00'),
            ])
            logs = []
            resolve = _resolver(path, name='MINI', log=logs.append)
            self.assertIsNone(resolve(column=0, tile=None))
            self.assertTrue(any('AMB' in m for m in logs))
            on_bust = R.make_bust_finalizer(path, resolve_id=resolve)
            self.assertIsNone(on_bust(column=0, tile=None))
            loaded = GradeStore.load(path)
            for tid in ids:                                # nenhum foi finalizado
                self.assertNotEqual(loaded.get(tid)['status'], FINALIZADO)
        finally:
            os.remove(path)

    def test_05_sem_match_nao_marca(self):
        path = _tmp_path()
        try:
            tid = _save(path, [dict(name='MINI', platform='Suprema', date=DATE, time='20:00')])[0]
            m = R.match_grade_row(GradeStore.load(path).list(DATE),
                                  platform='Suprema', name='OUTRO TORNEIO', tournament_id='', date=DATE)
            self.assertEqual(m['reason'], 'NAO_ENCONTRADO')
            self.assertIsNone(m['id'])
            on_bust = R.make_bust_finalizer(path, resolve_id=_resolver(path, name='OUTRO TORNEIO'))
            self.assertIsNone(on_bust(column=0, tile=None))
            self.assertNotEqual(GradeStore.load(path).get(tid)['status'], FINALIZADO)
        finally:
            os.remove(path)

    def test_06_escopo_dia_e_sala(self):
        path = _tmp_path()
        try:
            _save(path, [
                dict(name='MINI', platform='Suprema', date='2026-12-05', time='20:00'),  # outro DIA
                dict(name='MINI', platform='PPPoker', date=DATE, time='20:00'),           # outra SALA
            ])
            rows = GradeStore.load(path).list()
            # dia errado -> excluído pelo filtro de dia; sala errada -> excluída pelo filtro de sala.
            # Os DOIS saem => nenhum candidato (não casa, não ambígua contra eles).
            m = R.match_grade_row(rows, platform='Suprema', name='MINI', tournament_id='', date=DATE)
            self.assertIsNone(m['id'])
            self.assertFalse(m['ambiguous'])
            self.assertEqual(m['reason'], 'SEM_CANDIDATOS')
        finally:
            os.remove(path)

    def test_06b_sala_errada_sozinha_sem_candidatos(self):
        path = _tmp_path()
        try:
            _save(path, [dict(name='MINI', platform='PPPoker', date=DATE, time='20:00')])
            m = R.match_grade_row(GradeStore.load(path).list(), platform='Suprema',
                                  name='MINI', tournament_id='', date=DATE)
            self.assertEqual(m['reason'], 'SEM_CANDIDATOS')
            self.assertIsNone(m['id'])
        finally:
            os.remove(path)

    def test_07_grade_ausente_ou_corrompida_nao_levanta(self):
        # ausente
        missing = os.path.join(tempfile.gettempdir(), 'o3_inexistente_%d.json' % os.getpid())
        if os.path.exists(missing):
            os.remove(missing)
        self.assertIsNone(_resolver(missing, name='MINI')(column=0, tile=None))
        # corrompida
        path = _tmp_path()
        try:
            with open(path, 'w', encoding='utf-8') as fh:
                fh.write('not json {{{')
            self.assertIsNone(_resolver(path, name='MINI')(column=0, tile=None))
        finally:
            os.remove(path)


# ───────────────────────── 8..10: plugagem + gate (replica fiel de _on_bust) ─────────────────────────
class GateTests(unittest.TestCase):

    def _grade_1(self, path, status=EM_EXECUCAO):
        return _save(path, [dict(name='MINI', platform='Suprema', date=DATE, time='20:00',
                                 status=status)])[0]

    def test_08_armado_grava_e_finaliza(self):
        path = _tmp_path()
        try:
            tid = self._grade_1(path)
            recorded = []
            recorder = lambda column=None, tile=None: recorded.append((column,)) or {'result': 'busted'}
            finalize = R.make_bust_finalizer(path, resolve_id=_resolver(path, name='MINI'))
            row = _on_bust_like(0, None, control=_Control(True), recorder=recorder, finalize=finalize)
            self.assertEqual(row, {'result': 'busted'})           # gravou
            self.assertEqual(len(recorded), 1)
            self.assertEqual(GradeStore.load(path).get(tid)['status'], FINALIZADO)  # finalizou
        finally:
            os.remove(path)

    def test_09_dry_grava_mas_nao_muta_grade(self):
        path = _tmp_path()
        try:
            tid = self._grade_1(path, status=EM_EXECUCAO)
            recorded = []
            recorder = lambda column=None, tile=None: recorded.append((column,)) or {'result': 'busted'}
            finalize = R.make_bust_finalizer(path, resolve_id=_resolver(path, name='MINI'))
            row = _on_bust_like(0, None, control=_Control(False), recorder=recorder, finalize=finalize)
            self.assertEqual(row, {'result': 'busted'})           # gravou o resultado
            self.assertEqual(len(recorded), 1)
            self.assertEqual(GradeStore.load(path).get(tid)['status'], EM_EXECUCAO)  # grade INTACTA
        finally:
            os.remove(path)

    def test_10_finalizador_que_levanta_nao_derruba(self):
        path = _tmp_path()
        try:
            tid = self._grade_1(path, status=PROGRAMADO)
            recorded = []
            recorder = lambda column=None, tile=None: recorded.append((column,)) or {'result': 'busted'}

            def finalize(column=None, tile=None):
                raise RuntimeError('boom no finalizador')

            row = _on_bust_like(0, None, control=_Control(True), recorder=recorder, finalize=finalize)
            self.assertEqual(row, {'result': 'busted'})           # vigia seguiu vivo, row voltou
            self.assertEqual(len(recorded), 1)
            self.assertEqual(GradeStore.load(path).get(tid)['status'], PROGRAMADO)   # grade intacta
        finally:
            os.remove(path)


if __name__ == '__main__':
    unittest.main()
