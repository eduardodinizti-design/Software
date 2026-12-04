"""Modelos reutilizáveis da grade (Fase 3, Eduardo 03/12): recorrência + materialização idempotente."""
import datetime
import os
import tempfile
import unittest

import grade_store as GS


def _weekday_date(wd):
    """Uma data ('YYYY-MM-DD') cujo weekday()==wd, a partir de hoje."""
    d = datetime.date(2026, 12, 7)   # 2026-12-07 é SEGUNDA (weekday 0)
    return (d + datetime.timedelta(days=wd)).isoformat()


class RecurDue(unittest.TestCase):
    def test_daily(self):
        self.assertTrue(GS.recur_due('daily', _weekday_date(0)))
        self.assertTrue(GS.recur_due('daily', _weekday_date(6)))

    def test_weekdays_e_weekend(self):
        self.assertTrue(GS.recur_due('weekdays', _weekday_date(0)))   # segunda
        self.assertTrue(GS.recur_due('weekdays', _weekday_date(4)))   # sexta
        self.assertFalse(GS.recur_due('weekdays', _weekday_date(5)))  # sábado
        self.assertTrue(GS.recur_due('weekend', _weekday_date(5)))
        self.assertTrue(GS.recur_due('weekend', _weekday_date(6)))
        self.assertFalse(GS.recur_due('weekend', _weekday_date(2)))

    def test_lista_de_dias(self):
        self.assertTrue(GS.recur_due([0, 2, 4], _weekday_date(2)))
        self.assertFalse(GS.recur_due([0, 2, 4], _weekday_date(1)))

    def test_none_e_invalido(self):
        self.assertFalse(GS.recur_due('none', _weekday_date(0)))
        self.assertFalse(GS.recur_due('qualquer', _weekday_date(0)))
        self.assertFalse(GS.recur_due('daily', 'data-ruim'))


class Templates(unittest.TestCase):
    def test_crud(self):
        s = GS.GradeStore()
        tid = s.add_template({'name': 'MINI', 'platform': 'Suprema', 'buyin': 100, 'time': '20:00', 'recur': 'daily'})
        self.assertEqual(len(s.list_templates()), 1)
        self.assertEqual(s.get_template(tid)['name'], 'MINI')
        self.assertEqual(s.get_template(tid)['buyin'], 100.0)
        s.update_template(tid, {'buyin': 150, 'recur': 'weekdays'})
        self.assertEqual(s.get_template(tid)['buyin'], 150.0)
        self.assertEqual(s.get_template(tid)['recur'], 'weekdays')
        self.assertTrue(s.remove_template(tid))
        self.assertEqual(s.list_templates(), [])

    def test_apply_materializa_e_idempotente(self):
        s = GS.GradeStore()
        s.add_template({'name': 'MINI', 'platform': 'Suprema', 'buyin': 100, 'time': '20:00', 'recur': 'daily'})
        day = _weekday_date(0)
        created = s.apply_templates(day)
        self.assertEqual(len(created), 1)
        occ = s.get(created[0])
        self.assertEqual(occ['name'], 'MINI')
        self.assertEqual(occ['date'], day)
        self.assertEqual(occ['buyin'], 100.0)
        self.assertTrue(occ['template_id'])          # vínculo com o modelo
        self.assertEqual(occ['tournament_id'], '')    # id da Suprema vazio (muda a cada dia)
        # 2ª chamada no MESMO dia não duplica
        self.assertEqual(s.apply_templates(day), [])
        self.assertEqual(len(s.list(day)), 1)
        # outro dia materializa de novo (nova ocorrência, id novo)
        day2 = _weekday_date(1)
        c2 = s.apply_templates(day2)
        self.assertEqual(len(c2), 1)
        self.assertNotEqual(c2[0], created[0])

    def test_recur_e_active_respeitados(self):
        s = GS.GradeStore()
        s.add_template({'name': 'SÓ FDS', 'recur': 'weekend'})
        s.add_template({'name': 'OFF', 'recur': 'daily', 'active': False})
        self.assertEqual(s.apply_templates(_weekday_date(2)), [])        # quarta: weekend não; OFF inativo
        self.assertEqual(len(s.apply_templates(_weekday_date(5))), 1)    # sábado: só o weekend

    def test_round_trip_disco(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, 'grade.json')
        s = GS.GradeStore(path=p)
        s.add_template({'name': 'MINI', 'buyin': 100, 'recur': 'daily'})
        s.save()
        s2 = GS.GradeStore.load(p)
        self.assertEqual(len(s2.list_templates()), 1)
        self.assertEqual(s2.list_templates()[0]['name'], 'MINI')


if __name__ == '__main__':
    unittest.main(verbosity=2)
