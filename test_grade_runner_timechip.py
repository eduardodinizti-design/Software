"""TIME CHIP no RUNNER (grade_runner): registro antecipado + entrada decoplada com teto de telas.
PURO/injetado: registrar fake (não clica), `now`/`tables_active` injetados. Cobre run_timechip_tick
(DRY/ARMADO, prioridade ENTRAR>REGISTRAR, teto de telas), tick_from_path (via time_chip vs normal) e
o mapeamento de FASE do make_pppoker_entry (--register-only/--enter-only + rc->status)."""
import os
import tempfile
import unittest

import grade_runner as GR
from grade_store import GradeStore, REGISTRADO, EM_EXECUCAO, MAX_TABLES

DATE = '2026-12-02'


class _Reg:
    """Registrar fake: grava os alvos recebidos e devolve um outcome fixo por fase."""
    def __init__(self, by_phase=None, default='REGISTERED'):
        self.calls = []
        self.by_phase = by_phase or {}
        self.default = default

    def __call__(self, alvo):
        self.calls.append(dict(alvo))
        phase = alvo.get('_phase')
        oc = self.by_phase.get(phase, self.default)
        return {'outcome': oc, 'reason': 'fake'}


def _store(**kw):
    s = GradeStore()
    base = dict(name='TC', platform='Suprema', date=DATE, time='20:00', buyin=10.0, fee=1.0,
                time_chip=True)
    base.update(kw)
    tid = s.add(base)
    return s, tid


class TimechipTickTests(unittest.TestCase):
    def test_dry_loga_registro_antecipado(self):
        s, tid = _store(reg_lead_min=15)                 # reg_eta 19:45
        res = GR.run_timechip_tick(s, DATE, '19:50', armed=False, registrar=_Reg())
        self.assertEqual(res['action'], 'DRY')
        self.assertEqual(res['phase'], 'register')
        self.assertEqual(s.get(tid)['status'], 'PROGRAMADO')   # DRY não marca

    def test_armado_registra_e_marca(self):
        s, tid = _store(reg_lead_min=15)
        reg = _Reg(by_phase={'register': 'REGISTERED'})
        res = GR.run_timechip_tick(s, DATE, '19:50', armed=True, registrar=reg, save=False)
        self.assertEqual(res['action'], 'ARMED')
        self.assertEqual(res['phase'], 'register')
        self.assertEqual(reg.calls[0]['_phase'], 'register')
        self.assertEqual(s.get(tid)['status'], REGISTRADO)

    def test_registro_nao_confirmado_nao_queima(self):
        s, tid = _store(reg_lead_min=15)
        reg = _Reg(by_phase={'register': 'FALHA'})
        res = GR.run_timechip_tick(s, DATE, '19:50', armed=True, registrar=reg, save=False)
        self.assertEqual(res['status'], 'RETRY')
        self.assertEqual(s.get(tid)['status'], 'PROGRAMADO')   # segue p/ nova tentativa

    def test_entrar_tem_prioridade_sobre_registrar(self):
        # Um torneio REGISTRADO cuja hora de entrar chegou + outro a registrar: ENTRAR vence.
        s, tid_enter = _store(name='ENTRAR', time='20:00', entry_time='20:05')
        s.mark_registered(tid_enter)
        s.add(dict(name='REGISTRAR', platform='Suprema', date=DATE, time='21:00',
                   buyin=10.0, time_chip=True, reg_lead_min=15))   # reg_eta 20:45
        reg = _Reg(by_phase={'enter': 'ENTERED'})
        res = GR.run_timechip_tick(s, DATE, '20:50', armed=True, registrar=reg,
                                   tables_active=0, save=False)
        self.assertEqual(res['phase'], 'enter')
        self.assertEqual(reg.calls[0]['_phase'], 'enter')
        self.assertEqual(s.get(tid_enter)['status'], EM_EXECUCAO)

    def test_teto_de_telas_segura_entrada_mas_registra(self):
        # Telas cheias: NÃO entra; mas se houver registro antecipado pendente, registra.
        s, tid_enter = _store(name='ENTRAR', time='20:00', entry_time='20:05')
        s.mark_registered(tid_enter)
        tid_reg = s.add(dict(name='REGISTRAR', platform='Suprema', date=DATE, time='20:20',
                             buyin=10.0, time_chip=True, reg_lead_min=15))  # reg_eta 20:05
        reg = _Reg(by_phase={'register': 'REGISTERED', 'enter': 'ENTERED'})
        res = GR.run_timechip_tick(s, DATE, '20:06', armed=True, registrar=reg,
                                   tables_active=MAX_TABLES, save=False)
        self.assertEqual(res['phase'], 'register')             # entrada segurada -> registra
        self.assertEqual(s.get(tid_enter)['status'], REGISTRADO)   # NÃO entrou (telas cheias)
        self.assertEqual(s.get(tid_reg)['status'], REGISTRADO)     # registrou o outro


class TickFromPathTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.p = os.path.join(self.d, 'grade.json')

    def test_via_time_chip_quando_ha_time_chip(self):
        s = GradeStore(path=self.p)
        s.add(dict(name='TC', platform='Suprema', date=DATE, time='20:00', buyin=10.0,
                   time_chip=True, reg_lead_min=15))
        s.save()
        reg = _Reg(by_phase={'register': 'REGISTERED'})
        res = GR.tick_from_path(self.p, DATE, '19:50', armed=True, registrar=reg,
                                count_tables=lambda: 0)
        self.assertEqual(res.get('via'), 'time_chip')
        self.assertEqual(res['phase'], 'register')

    def test_via_normal_quando_nao_ha_time_chip(self):
        s = GradeStore(path=self.p)
        s.add(dict(name='NORMAL', platform='Suprema', date=DATE, time='20:00', buyin=10.0,
                   time_chip=False))
        s.save()
        reg = _Reg(default='EM_EXECUCAO')
        res = GR.tick_from_path(self.p, DATE, '20:01', armed=True, registrar=reg,
                                count_tables=lambda: 0)
        self.assertEqual(res.get('via'), 'normal')


class EntryPhaseMappingTests(unittest.TestCase):
    """make_pppoker_entry: a FASE escolhe o modo do registrar_armado e como o rc 0 é lido."""
    def _entry(self, captured, rc):
        def spawn(cmd):
            captured.append(cmd)
            class _P:
                def wait(self_):
                    return rc
            return _P()
        provider = lambda alvo: dict(hwnd=0x1, currency='FICHA', max_entry=50, budget=100,
                                     bankroll=100, authorized_cost=11.0)
        return GR.make_pppoker_entry(provider, spawn=spawn, arm=True, label='Suprema')

    def test_register_phase_usa_register_only_e_rc0_registrado(self):
        cap = []
        entry = self._entry(cap, rc=0)
        out = entry({'name': 'X', 'buyin': 10, '_phase': 'register'})
        self.assertIn('--register-only', cap[0])
        self.assertNotIn('--enter-only', cap[0])
        self.assertEqual(out['outcome'], REGISTRADO)

    def test_enter_phase_usa_enter_only_e_rc0_em_execucao(self):
        cap = []
        entry = self._entry(cap, rc=0)
        out = entry({'name': 'X', 'buyin': 10, '_phase': 'enter'})
        self.assertIn('--enter-only', cap[0])
        self.assertEqual(out['outcome'], EM_EXECUCAO)

    def test_full_phase_sem_flags_e_rc0_em_execucao(self):
        cap = []
        entry = self._entry(cap, rc=0)
        out = entry({'name': 'X', 'buyin': 10})      # sem _phase -> full
        self.assertNotIn('--register-only', cap[0])
        self.assertNotIn('--enter-only', cap[0])
        self.assertEqual(out['outcome'], EM_EXECUCAO)


if __name__ == '__main__':
    unittest.main()
