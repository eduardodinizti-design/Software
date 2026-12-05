"""TIME CHIP (Eduardo 02/12) — registro ANTECIPADO + entrada decoplada, com teto de 4 telas.
Tudo PURO (`now`/`tables_active` injetados). Cobre: campos novos, ETAs, next_register_due (janela
de registro antecipado), next_enter_due (entrada gated por vaga de tela), compute_states preservando
REGISTRADO, next_due IGNORANDO time-chip, list_annotated (campos de display) e round-trip."""
import os
import tempfile
import unittest

from grade_store import (
    GradeStore, PROGRAMADO, PROXIMO, INICIANDO, EM_EXECUCAO, REGISTRADO,
    DEFAULT_REG_LEAD_MIN, DEFAULT_ENTRY_DELAY_MIN, MAX_TABLES,
    reg_eta_min, entry_eta_min,
)

DATE = '2026-12-02'


def _tc(store, time='20:00', **kw):
    """Cadastra um torneio TIME-CHIP e devolve o id."""
    data = dict(name='MICRO TC', platform='Suprema', date=DATE, time=time,
                buyin=10.0, fee=1.0, time_chip=True)
    data.update(kw)
    return store.add(data)


class FieldsAndEtaTests(unittest.TestCase):
    def test_defaults_dos_campos_novos(self):
        s = GradeStore()
        t = s.get(s.add({'name': 'X', 'date': DATE, 'time': '20:00'}))
        self.assertFalse(t['time_chip'])
        self.assertEqual(t['reg_lead_min'], DEFAULT_REG_LEAD_MIN)
        self.assertEqual(t['entry_time'], '')

    def test_reg_eta_usa_lead(self):
        t = {'time': '20:00', 'reg_lead_min': 15}
        self.assertEqual(reg_eta_min(t), 20 * 60 - 15)        # 19:45
        t2 = {'time': '20:00', 'reg_lead_min': 40}
        self.assertEqual(reg_eta_min(t2), 20 * 60 - 40)       # 19:20

    def test_entry_eta_default_e_explicito(self):
        self.assertEqual(entry_eta_min({'time': '20:00'}), 20 * 60 + DEFAULT_ENTRY_DELAY_MIN)  # 20:05
        self.assertEqual(entry_eta_min({'time': '20:00', 'entry_time': '20:12'}), 20 * 60 + 12)

    def test_update_normaliza_campos_novos(self):
        s = GradeStore()
        tid = s.add({'name': 'X', 'date': DATE, 'time': '20:00'})
        s.update(tid, {'time_chip': 1, 'reg_lead_min': '20', 'entry_time': '20:07'})
        t = s.get(tid)
        self.assertIs(t['time_chip'], True)
        self.assertEqual(t['reg_lead_min'], 20)
        self.assertEqual(t['entry_time'], '20:07')


class RegisterDueTests(unittest.TestCase):
    def setUp(self):
        self.s = GradeStore()

    def test_registra_dentro_da_janela_antecipada(self):
        tid = _tc(self.s, time='20:00', reg_lead_min=15)      # reg_eta = 19:45
        self.assertIsNone(self.s.next_register_due(DATE, '19:44'))   # antes da janela
        due = self.s.next_register_due(DATE, '19:45')               # abre a janela
        self.assertIsNotNone(due)
        self.assertEqual(due['id'], tid)
        self.assertIsNotNone(self.s.next_register_due(DATE, '19:59'))  # ainda antes do início

    def test_nao_registra_depois_do_inicio(self):
        _tc(self.s, time='20:00', reg_lead_min=15)
        self.assertIsNone(self.s.next_register_due(DATE, '20:00'))   # início -> janela fechou
        self.assertIsNone(self.s.next_register_due(DATE, '20:05'))

    def test_nao_registra_de_novo_se_ja_registrado(self):
        tid = _tc(self.s, time='20:00', reg_lead_min=15)
        self.s.mark_registered(tid)
        self.assertIsNone(self.s.next_register_due(DATE, '19:50'))

    def test_ignora_nao_time_chip(self):
        self.s.add(dict(name='NORMAL', date=DATE, time='20:00', time_chip=False))
        self.assertIsNone(self.s.next_register_due(DATE, '19:50'))

    def test_prefere_reg_eta_mais_cedo(self):
        a = _tc(self.s, name='A', time='20:00', reg_lead_min=15)     # reg 19:45
        _tc(self.s, name='B', time='20:00', reg_lead_min=5)          # reg 19:55
        self.assertEqual(self.s.next_register_due(DATE, '19:56')['id'], a)


class EnterDueTests(unittest.TestCase):
    def setUp(self):
        self.s = GradeStore()

    def test_entra_quando_eta_chega_e_ha_vaga(self):
        tid = _tc(self.s, time='20:00')          # entry default 20:05
        self.s.mark_registered(tid)
        self.assertIsNone(self.s.next_enter_due(DATE, '20:04', tables_active=0))   # antes da ETA
        due = self.s.next_enter_due(DATE, '20:05', tables_active=0)
        self.assertEqual(due['id'], tid)

    def test_entra_respeita_entry_time_explicito(self):
        tid = _tc(self.s, time='20:00', entry_time='20:12')
        self.s.mark_registered(tid)
        self.assertIsNone(self.s.next_enter_due(DATE, '20:05', tables_active=0))
        self.assertIsNotNone(self.s.next_enter_due(DATE, '20:12', tables_active=0))

    def test_cap_de_telas_segura_a_entrada(self):
        tid = _tc(self.s, time='20:00')
        self.s.mark_registered(tid)
        self.assertIsNone(self.s.next_enter_due(DATE, '20:10', tables_active=MAX_TABLES))  # cheio
        self.assertIsNotNone(self.s.next_enter_due(DATE, '20:10', tables_active=MAX_TABLES - 1))

    def test_so_entra_se_registrado(self):
        _tc(self.s, time='20:00')                # NÃO registrado ainda
        self.assertIsNone(self.s.next_enter_due(DATE, '20:10', tables_active=0))

    def test_prefere_entrada_mais_cedo(self):
        a = _tc(self.s, name='A', time='20:00', entry_time='20:05')
        b = _tc(self.s, name='B', time='20:00', entry_time='20:02')
        self.s.mark_registered(a)
        self.s.mark_registered(b)
        self.assertEqual(self.s.next_enter_due(DATE, '20:10', tables_active=0)['id'], b)


class LifecycleTests(unittest.TestCase):
    def test_compute_states_preserva_registrado(self):
        s = GradeStore()
        tid = _tc(s, time='20:00')
        s.mark_registered(tid)
        s.compute_states(DATE, '20:30')          # muito depois do início
        self.assertEqual(s.get(tid)['status'], REGISTRADO)   # NÃO virou EM_EXECUCAO/PROXIMO

    def test_next_due_ignora_time_chip(self):
        s = GradeStore()
        _tc(s, time='20:00')                     # time-chip em janela PROXIMO
        self.assertIsNone(s.next_due(DATE, '19:50'))   # next_due não pega time-chip

    def test_list_annotated_tem_campos_de_display(self):
        s = GradeStore()
        tid = _tc(s, time='20:00', reg_lead_min=15)
        s.mark_registered(tid)
        rows = s.list_annotated(DATE, '20:10', tables_active=MAX_TABLES)  # cheio -> waiting
        t = next(r for r in rows if r['id'] == tid)
        self.assertEqual(t['reg_eta'], '19:45')
        self.assertEqual(t['entry_eta'], '20:05')
        self.assertTrue(t['waiting_table'])


class PersistTests(unittest.TestCase):
    def test_round_trip_dos_campos_novos(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, 'grade.json')
        s = GradeStore(path=p)
        tid = _tc(s, time='20:00', reg_lead_min=22, entry_time='20:09')
        s.mark_registered(tid)
        s.save()
        s2 = GradeStore.load(p)
        t = s2.get(tid)
        self.assertTrue(t['time_chip'])
        self.assertEqual(t['reg_lead_min'], 22)
        self.assertEqual(t['entry_time'], '20:09')
        self.assertEqual(t['status'], REGISTRADO)


if __name__ == '__main__':
    unittest.main()
