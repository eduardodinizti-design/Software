"""Telemetria da grade (F5): persistência append-only em grade_events.jsonl + agregação
dia/semana/mês pelo modelo §6b. Tudo OFFLINE (`now` injetado), sem tocar decisão/clique."""
import os
import tempfile
import unittest

import grade_events as GE


def _alvo(**kw):
    a = dict(id='t1', name='MICRO', platform='Suprema', date='2026-12-16',
             buyin=10.0, fee=1.0, serie=False)
    a.update(kw)
    return a


class MakeEventTests(unittest.TestCase):
    def test_copia_so_o_essencial(self):
        ev = GE.make_event('time_chip', alvo=_alvo(serie=True), phase='register',
                           status='REGISTRADO', now=1_700_000_000.0)
        self.assertEqual(ev['kind'], 'time_chip')
        self.assertEqual(ev['phase'], 'register')
        self.assertEqual(ev['status'], 'REGISTRADO')
        self.assertEqual(ev['tid'], 't1')
        self.assertEqual(ev['buyin'], 10.0)
        self.assertTrue(ev['serie'])
        self.assertEqual(ev['date'], '2026-12-16')
        self.assertIn('T', ev['iso'])

    def test_date_cai_para_now_sem_alvo(self):
        ev = GE.make_event('normal', now=1_700_000_000.0)
        self.assertTrue(ev['date'])            # derivou do now


class RecordLoadTests(unittest.TestCase):
    def test_append_e_load_roundtrip(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, 'sub', 'grade_events.jsonl')   # cria o diretório
        try:
            GE.record_event(p, 'time_chip', alvo=_alvo(), phase='register',
                            status='REGISTRADO', now=1000.0)
            GE.record_event(p, 'normal', alvo=_alvo(id='t2'), phase='full',
                            status='EM_EXECUCAO', now=2000.0)
            rows = GE.load_events(p)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]['tid'], 't1')
            self.assertEqual(rows[1]['status'], 'EM_EXECUCAO')
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)

    def test_load_ausente_e_corrompido_nao_explode(self):
        self.assertEqual(GE.load_events('nao_existe_xyz.jsonl'), [])
        fd, p = tempfile.mkstemp(suffix='.jsonl')
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write('{lixo\n{"status":"FALHA","date":"2026-12-16"}\n')
        try:
            rows = GE.load_events(p)
            self.assertEqual(len(rows), 1)     # linha boa sobrevive; a ruim é pulada
        finally:
            os.remove(p)

    def test_record_best_effort_caminho_impossivel(self):
        # diretório inválido -> None, sem exceção (telemetria jamais derruba o runner)
        self.assertIsNone(GE.record_event('', 'normal', alvo=_alvo()))


class BucketTests(unittest.TestCase):
    def test_day_week_month(self):
        ev = GE.make_event('normal', alvo=_alvo(date='2026-12-16'), now=1_700_000_000.0)
        self.assertEqual(GE.bucket_key(ev, 'day'), '2026-12-16')
        self.assertEqual(GE.bucket_key(ev, 'month'), '2026-12')
        self.assertEqual(GE.bucket_key(ev, 'week'), '2026-W51')   # 16/12/2026 = semana ISO 51

    def test_data_invalida_vira_chave_vazia(self):
        self.assertEqual(GE.bucket_key({'date': 'xx'}, 'day'), '')


class AggregateTests(unittest.TestCase):
    def _evs(self):
        return [
            GE.make_event('time_chip', alvo=_alvo(serie=True), phase='register',
                          status='REGISTRADO', now=1000.0),
            GE.make_event('time_chip', alvo=_alvo(id='t2'), phase='enter',
                          status='EM_EXECUCAO', now=1001.0),
            GE.make_event('normal', alvo=_alvo(id='t3'), phase='full',
                          status='EM_EXECUCAO', now=1002.0),
            GE.make_event('normal', alvo=_alvo(id='t4'), phase='full',
                          status='NAO_ENCONTRADO', now=1003.0),
            GE.make_event('normal', alvo=_alvo(id='t5'), phase='full',
                          status='FALHA', now=1004.0),
        ]

    def test_contadores_do_modelo(self):
        agg = GE.aggregate(self._evs(), 'day')
        # todos no mesmo dia (derivado do date do alvo = 2026-12-16)
        self.assertEqual(len(agg), 1)
        b = next(iter(agg.values()))
        self.assertEqual(b['registros'], 1)          # antecipado
        self.assertEqual(b['entradas'], 1)           # time chip enter
        self.assertEqual(b['registros_full'], 1)     # via normal direto
        self.assertEqual(b['nao_encontrados'], 1)
        self.assertEqual(b['falhas'], 1)
        self.assertEqual(b['series'], 1)
        self.assertEqual(b['total'], 5)
        # buy-in comprometido só do que FIRMOU (REGISTRADO + 2x EM_EXECUCAO) = 3 * (10+1)
        self.assertEqual(b['buyin_comprometido'], 33.0)

    def test_metrics_tolerante_e_referencia_tracker(self):
        m = GE.metrics('nao_existe_xyz.jsonl')
        self.assertEqual(m['n_events'], 0)
        self.assertEqual(m['day'], {})
        self.assertTrue(m['tracker_source'])         # referencia a fonte do tracker (não duplica)


if __name__ == '__main__':
    unittest.main()
