"""Testes OFFLINE do RUNNER DA GRADE (grade_runner). Tudo injetado (store/now/date/
armed/registrar/clock/gate) — nenhum clique, nenhuma janela Windows, nenhum subprocesso
real. Cobre: DRY não chama registrar (só loga); ARMADO chama 1x no alvo certo e marca
INICIANDO->EM_EXECUCAO; falha->FALHA; NAO_ENCONTRADO; dedup (não re-registra); fora da
janela / sem alvo -> nada; gate (pausa/não-RUNNING) derruba ARMADO para DRY; o registrar
real é HONESTO (SEM_EXECUTOR) e FINALIZADO."""
import os
import tempfile
import unittest

from grade_store import (
    GradeStore, INICIANDO, EM_EXECUCAO, FINALIZADO, NAO_ENCONTRADO, FALHA, PROGRAMADO,
)
import grade_runner as R

DATE = '2026-11-26'


def _store():
    s = GradeStore()
    s.set_window(DATE, '08:00', '23:59')
    return s


def _add(s, time='20:00', **kw):
    data = dict(name='MINI', platform='PPPoker', date=DATE, time=time, buyin=10.0)
    data.update(kw)
    return s.add(data)


class _RecRegistrar:
    """Registrar espião: conta chamadas, lembra o alvo, devolve um outcome fixo."""
    def __init__(self, outcome=EM_EXECUCAO, reason='ok', raises=False):
        self.calls = []
        self.outcome = outcome
        self.reason = reason
        self.raises = raises

    def __call__(self, alvo):
        self.calls.append(alvo)
        if self.raises:
            raise RuntimeError('boom')
        return {'outcome': self.outcome, 'reason': self.reason}


class RunTickDryTests(unittest.TestCase):
    def test_sem_alvo_nao_faz_nada(self):
        s = _store()
        _add(s, time='20:00')                      # AGUARDANDO às 10:00
        reg = _RecRegistrar()
        logs = []
        res = R.run_tick(s, DATE, '10:00', armed=True, registrar=reg, log=logs.append)
        self.assertEqual(res['action'], 'NONE')
        self.assertEqual(reg.calls, [])            # não chamou registrar
        self.assertEqual(s.get(_only_id(s))['status'], PROGRAMADO)  # nada mudou

    def test_dry_nao_chama_registrar_so_loga(self):
        s = _store()
        tid = _add(s, time='20:00')
        reg = _RecRegistrar()
        logs = []
        res = R.run_tick(s, DATE, '20:00', armed=False, registrar=reg, log=logs.append)
        self.assertEqual(res['action'], 'DRY')
        self.assertEqual(reg.calls, [])                       # DRY: não clica
        self.assertEqual(s.get(tid)['status'], PROGRAMADO)    # NÃO marca
        self.assertFalse(s.get(tid)['manual'])
        self.assertTrue(any('faria REGISTRO' in m for m in logs))


class RunTickArmedTests(unittest.TestCase):
    def test_armado_chama_1x_no_alvo_e_marca_em_execucao(self):
        s = _store()
        prox = _add(s, time='19:50', name='PROX')  # PROXIMO
        ini = _add(s, time='20:00', name='INI')    # INICIANDO (preferido)
        reg = _RecRegistrar(outcome=EM_EXECUCAO)
        res = R.run_tick(s, DATE, '20:00', armed=True, registrar=reg)
        self.assertEqual(res['action'], 'ARMED')
        self.assertEqual(len(reg.calls), 1)                   # UMA chamada
        self.assertEqual(reg.calls[0]['id'], ini)             # no alvo certo (INICIANDO)
        self.assertEqual(s.get(ini)['status'], EM_EXECUCAO)
        self.assertTrue(s.get(ini)['manual'])                 # mark fixa manual
        self.assertEqual(s.get(prox)['status'], PROGRAMADO)   # o outro intacto

    def test_transicao_passa_por_iniciando(self):
        # injeta mark p/ capturar a sequência de estados
        s = _store()
        tid = _add(s, time='20:00')
        seq = []
        reg = _RecRegistrar(outcome=EM_EXECUCAO)

        def spy_mark(i, status):
            seq.append(status)
            return s.mark(i, status)

        R.run_tick(s, DATE, '20:00', armed=True, registrar=reg, mark=spy_mark)
        self.assertEqual(seq, [INICIANDO, EM_EXECUCAO])       # INICIANDO -> EM_EXECUCAO

    def test_nao_encontrado(self):
        s = _store()
        tid = _add(s, time='20:00')
        reg = _RecRegistrar(outcome=NAO_ENCONTRADO)
        res = R.run_tick(s, DATE, '20:00', armed=True, registrar=reg)
        self.assertEqual(res['status'], NAO_ENCONTRADO)
        self.assertEqual(s.get(tid)['status'], NAO_ENCONTRADO)

    def test_falha_outcome(self):
        s = _store()
        tid = _add(s, time='20:00')
        reg = _RecRegistrar(outcome=FALHA)
        res = R.run_tick(s, DATE, '20:00', armed=True, registrar=reg)
        self.assertEqual(s.get(tid)['status'], FALHA)

    def test_excecao_no_registrar_vira_falha(self):
        s = _store()
        tid = _add(s, time='20:00')
        reg = _RecRegistrar(raises=True)
        res = R.run_tick(s, DATE, '20:00', armed=True, registrar=reg)  # não levanta
        self.assertEqual(s.get(tid)['status'], FALHA)
        self.assertEqual(res['status'], FALHA)

    def test_outcome_desconhecido_vira_falha(self):
        s = _store()
        tid = _add(s, time='20:00')
        reg = _RecRegistrar(outcome='???')
        R.run_tick(s, DATE, '20:00', armed=True, registrar=reg)
        self.assertEqual(s.get(tid)['status'], FALHA)

    def test_armado_sem_registrar_nao_marca(self):
        s = _store()
        tid = _add(s, time='20:00')
        res = R.run_tick(s, DATE, '20:00', armed=True, registrar=None)
        self.assertEqual(res['action'], 'DRY')
        self.assertEqual(s.get(tid)['status'], PROGRAMADO)    # não queimou o torneio


class DedupTests(unittest.TestCase):
    def test_nao_registra_duas_vezes(self):
        s = _store()
        tid = _add(s, time='20:00')
        reg = _RecRegistrar(outcome=EM_EXECUCAO)
        R.run_tick(s, DATE, '20:00', armed=True, registrar=reg)
        R.run_tick(s, DATE, '20:01', armed=True, registrar=reg)   # tick seguinte
        R.run_tick(s, DATE, '20:02', armed=True, registrar=reg)
        self.assertEqual(len(reg.calls), 1)   # registrou UMA vez só (mark tirou do next_due)

    def test_dedup_persiste_no_disco_entre_ticks(self):
        fd, path = tempfile.mkstemp(suffix='.json')
        os.close(fd)
        try:
            s = _store()
            _add(s, time='20:00')
            s.save(path)
            reg = _RecRegistrar(outcome=EM_EXECUCAO)
            R.tick_from_path(path, DATE, '20:00', armed=True, registrar=reg)
            R.tick_from_path(path, DATE, '20:01', armed=True, registrar=reg)
            self.assertEqual(len(reg.calls), 1)   # 2º tick recarrega do disco e não repete
        finally:
            os.remove(path)


class TetoEEventosTests(unittest.TestCase):
    """F5: teto de 4 na via NORMAL + emissão de evento de telemetria (on_event / grade_events)."""
    def test_teto_bloqueia_a_via_normal(self):
        s = _store()
        _add(s, time='20:00')
        reg = _RecRegistrar(outcome=EM_EXECUCAO)
        # telas cheias -> run_tick não aciona nada
        res = R.run_tick(s, DATE, '20:00', armed=True, registrar=reg,
                         tables_active=4, max_tables=4)
        self.assertEqual(res['action'], 'NONE')
        self.assertEqual(reg.calls, [])
        # com vaga -> aciona
        res2 = R.run_tick(s, DATE, '20:00', armed=True, registrar=reg,
                          tables_active=3, max_tables=4)
        self.assertEqual(res2['action'], 'ARMED')
        self.assertEqual(len(reg.calls), 1)

    def test_on_event_emitido_no_armado(self):
        s = _store()
        tid = _add(s, time='20:00')
        reg = _RecRegistrar(outcome=EM_EXECUCAO)
        evs = []
        R.run_tick(s, DATE, '20:00', armed=True, registrar=reg,
                   on_event=lambda kind, alvo, **ex: evs.append((kind, alvo['id'], ex)))
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0][0], 'normal')
        self.assertEqual(evs[0][1], tid)
        self.assertEqual(evs[0][2]['status'], EM_EXECUCAO)

    def test_dry_nao_emite_evento(self):
        s = _store()
        _add(s, time='20:00')
        evs = []
        R.run_tick(s, DATE, '20:00', armed=False, registrar=_RecRegistrar(),
                   on_event=lambda *a, **k: evs.append(1))
        self.assertEqual(evs, [])

    def test_tick_from_path_persiste_grade_events(self):
        import grade_events as GE
        d = tempfile.mkdtemp()
        store_p = os.path.join(d, 'grade.json')
        ev_p = os.path.join(d, 'grade_events.jsonl')
        try:
            s = _store()
            _add(s, time='20:00')
            s.save(store_p)
            reg = _RecRegistrar(outcome=EM_EXECUCAO)
            R.tick_from_path(store_p, DATE, '20:00', armed=True, registrar=reg,
                             count_tables=lambda: 0, events_path=ev_p)
            rows = GE.load_events(ev_p)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['status'], EM_EXECUCAO)
            self.assertEqual(rows[0]['kind'], 'normal')
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)


class WindowAndGateTests(unittest.TestCase):
    def test_fora_da_janela_nao_faz_nada(self):
        fd, path = tempfile.mkstemp(suffix='.json')
        os.close(fd)
        try:
            s = GradeStore()
            s.set_window(DATE, '08:00', '18:00')   # fecha às 18:00
            _add(s, time='20:00')
            s.save(path)
            reg = _RecRegistrar()
            res = R.tick_from_path(path, DATE, '19:55', armed=True, registrar=reg)
            self.assertEqual(res['action'], 'OUT_OF_WINDOW')
            self.assertEqual(reg.calls, [])
        finally:
            os.remove(path)

    def test_sem_janela_opera(self):
        s = GradeStore()                           # sem set_window
        self.assertTrue(R._within_window(s, DATE, '03:00'))

    def test_gate_fechado_derruba_armado_para_dry(self):
        fd, path = tempfile.mkstemp(suffix='.json')
        os.close(fd)
        try:
            s = _store()
            tid = _add(s, time='20:00')
            s.save(path)
            reg = _RecRegistrar()

            class _Gate:
                def execution_allowed(self):
                    return False                    # pausado/não-RUNNING

            res = R.tick_from_path(path, DATE, '20:00', armed=True, registrar=reg,
                                   bot_control=_Gate())
            self.assertEqual(res['action'], 'DRY')  # ARMADO caiu p/ DRY
            self.assertEqual(reg.calls, [])         # não clicou
            self.assertEqual(GradeStore.load(path).get(tid)['status'], PROGRAMADO)
        finally:
            os.remove(path)

    def test_gate_aberto_deixa_armar(self):
        fd, path = tempfile.mkstemp(suffix='.json')
        os.close(fd)
        try:
            s = _store()
            tid = _add(s, time='20:00')
            s.save(path)
            reg = _RecRegistrar(outcome=EM_EXECUCAO)

            class _Gate:
                def execution_allowed(self):
                    return True

            res = R.tick_from_path(path, DATE, '20:00', armed=True, registrar=reg,
                                   bot_control=_Gate())
            self.assertEqual(res['action'], 'ARMED')
            self.assertEqual(len(reg.calls), 1)
        finally:
            os.remove(path)


class PlatformRegistrarTests(unittest.TestCase):
    def test_sem_executor_e_honesto(self):
        reg = R.default_registrar()
        out = reg({'platform': 'PPPoker', 'name': 'X'})
        self.assertEqual(R._outcome_to_status(out['outcome']), FALHA)
        self.assertIn('SEM_EXECUTOR', out['reason'])

    def test_gate_fechado_nao_delega(self):
        called = []

        class _Gate:
            def execution_allowed(self):
                return False

        reg = R.PlatformRegistrar(bot_control=_Gate(),
                                  entries={'pppoker': lambda a: called.append(a)})
        out = reg({'platform': 'PPPoker'})
        self.assertIn('GATE_FECHADO', out['reason'])
        self.assertEqual(called, [])               # não chamou o entry

    def test_dispatch_para_entry_da_plataforma(self):
        reg = R.PlatformRegistrar(
            entries={'pppoker': lambda a: {'outcome': EM_EXECUCAO, 'reason': 'ok'}})
        out = reg({'platform': 'PPPoker'})
        self.assertEqual(out['outcome'], EM_EXECUCAO)

    def test_pppoker_entry_mapeia_codigo_de_saida(self):
        spawned = []

        class _Proc:
            def __init__(self, rc):
                self._rc = rc

            def wait(self):
                return self._rc

        def fake_spawn(cmd):
            spawned.append(cmd)
            return _Proc(0)

        entry = R.make_pppoker_entry(
            lambda alvo: dict(hwnd='0x10', currency='FICHA', max_entry=100, budget=500,
                              bankroll=2000, authorized_cost=10),
            spawn=fake_spawn, arm=True)
        out = entry({'name': 'MINI FREEZE', 'platform': 'PPPoker', 'buyin': 10})
        self.assertEqual(out['outcome'], EM_EXECUCAO)       # rc 0
        self.assertIn('--arm', spawned[0])
        self.assertIn('--target', spawned[0])
        self.assertIn('MINI FREEZE', spawned[0])

    def test_pppoker_entry_sem_params_nao_encontrado(self):
        entry = R.make_pppoker_entry(lambda alvo: None)
        out = entry({'name': 'X', 'platform': 'PPPoker'})
        self.assertEqual(out['outcome'], NAO_ENCONTRADO)


class ParamsProviderTests(unittest.TestCase):
    """PARAMS PROVIDER PPPoker: monta os params do registrar_armado a partir do ALVO +
    POLÍTICA, com localizador de janela MOCKADO. Sem dado essencial -> None (NÃO clica)."""

    def _alvo(self, **kw):
        a = dict(name='MINI FREEZE', platform='PPPoker', buyin=10.0, fee=1.0, club='Karekas')
        a.update(kw)
        return a

    def test_monta_params_certos(self):
        prov = R.make_pppoker_params_provider(
            bankroll_bi=150, daily_budget=500, max_entry=100,
            find_lobby_hwnd=lambda: 0x1800CC)
        p = prov(self._alvo())
        self.assertEqual(p['hwnd'], 0x1800CC)
        self.assertEqual(p['bankroll'], 150.0)
        self.assertEqual(p['budget'], 500.0)
        self.assertEqual(p['max_entry'], 100.0)
        self.assertEqual(p['authorized_cost'], 11.0)          # buyin + fee
        self.assertEqual(p['currency'], R.PPPOKER_PLAY_CURRENCY)
        self.assertEqual(p['club'], 'Karekas')

    def test_currency_do_alvo_vence_default(self):
        prov = R.make_pppoker_params_provider(
            bankroll_bi=150, daily_budget=500, max_entry=100,
            find_lobby_hwnd=lambda: 1)
        p = prov(self._alvo(currency='DIAMANTE'))
        self.assertEqual(p['currency'], 'DIAMANTE')

    def test_sem_janela_viva_vira_none(self):
        logs = []
        prov = R.make_pppoker_params_provider(
            bankroll_bi=150, daily_budget=500, max_entry=100,
            find_lobby_hwnd=lambda: None, log=logs.append)
        self.assertIsNone(prov(self._alvo()))                 # sem hwnd -> None (não clica)
        self.assertTrue(any('lobby' in m for m in logs))

    def test_localizador_que_explode_vira_none(self):
        def boom():
            raise RuntimeError('win32 off')
        prov = R.make_pppoker_params_provider(
            bankroll_bi=150, daily_budget=500, max_entry=100, find_lobby_hwnd=boom)
        self.assertIsNone(prov(self._alvo()))                 # exceção no locator -> None

    def test_sem_buyin_vira_none(self):
        prov = R.make_pppoker_params_provider(
            bankroll_bi=150, daily_budget=500, max_entry=100, find_lobby_hwnd=lambda: 1)
        self.assertIsNone(prov(self._alvo(buyin=None)))       # custo desconhecido -> não autoriza

    def test_financeiro_incompleto_vira_none(self):
        prov = R.make_pppoker_params_provider(
            bankroll_bi=None, daily_budget=500, max_entry=100, find_lobby_hwnd=lambda: 1)
        self.assertIsNone(prov(self._alvo()))                 # bankroll em branco = BLOQUEADO

    def test_fee_ausente_conta_zero(self):
        prov = R.make_pppoker_params_provider(
            bankroll_bi=150, daily_budget=500, max_entry=100, find_lobby_hwnd=lambda: 1)
        p = prov(self._alvo(fee=None))
        self.assertEqual(p['authorized_cost'], 10.0)          # buyin + 0

    def test_provider_plugado_no_entry_registra(self):
        # fluxo COMPLETO: params_provider real -> make_pppoker_entry -> rc 0 (EM_EXECUCAO).
        spawned = []

        class _Proc:
            def wait(self):
                return 0

        def fake_spawn(cmd):
            spawned.append(cmd)
            return _Proc()

        prov = R.make_pppoker_params_provider(
            bankroll_bi=150, daily_budget=500, max_entry=100, find_lobby_hwnd=lambda: 0x10)
        entry = R.make_pppoker_entry(prov, spawn=fake_spawn, arm=True)
        out = entry(self._alvo())
        self.assertEqual(out['outcome'], EM_EXECUCAO)
        self.assertIn('--arm', spawned[0])
        self.assertIn('MINI FREEZE', spawned[0])
        self.assertIn('--authorized-cost', spawned[0])
        self.assertIn('Karekas', spawned[0])                  # club do alvo propagou

    def test_provider_sem_janela_entry_nao_spawna(self):
        spawned = []
        prov = R.make_pppoker_params_provider(
            bankroll_bi=150, daily_budget=500, max_entry=100, find_lobby_hwnd=lambda: None)
        entry = R.make_pppoker_entry(prov, spawn=lambda c: spawned.append(c), arm=True)
        out = entry(self._alvo())
        self.assertEqual(out['outcome'], NAO_ENCONTRADO)      # honesto; NÃO disparou subprocess
        self.assertEqual(spawned, [])


class FinalizeTests(unittest.TestCase):
    def test_finalize_marca_e_grava(self):
        fd, path = tempfile.mkstemp(suffix='.json')
        os.close(fd)
        try:
            s = _store()
            tid = _add(s, time='20:00')
            s.save(path)
            self.assertTrue(R.finalize_tournament(path, tid))
            self.assertEqual(GradeStore.load(path).get(tid)['status'], FINALIZADO)
        finally:
            os.remove(path)

    def test_finalize_id_inexistente(self):
        fd, path = tempfile.mkstemp(suffix='.json')
        os.close(fd)
        try:
            GradeStore().save(path)
            self.assertFalse(R.finalize_tournament(path, 'nada'))
        finally:
            os.remove(path)

    def test_bust_finalizer_com_resolver(self):
        fd, path = tempfile.mkstemp(suffix='.json')
        os.close(fd)
        try:
            s = _store()
            tid = _add(s, time='20:00')
            s.save(path)
            on_bust = R.make_bust_finalizer(path, resolve_id=lambda column, tile: tid)
            on_bust(column=0, tile=None)
            self.assertEqual(GradeStore.load(path).get(tid)['status'], FINALIZADO)
        finally:
            os.remove(path)

    def test_bust_finalizer_sem_resolver_nao_marca(self):
        fd, path = tempfile.mkstemp(suffix='.json')
        os.close(fd)
        try:
            s = _store()
            tid = _add(s, time='20:00')
            s.save(path)
            logs = []
            on_bust = R.make_bust_finalizer(path, log=logs.append)   # resolve_id=None
            self.assertIsNone(on_bust(column=1, tile=None))
            self.assertEqual(GradeStore.load(path).get(tid)['status'], PROGRAMADO)
            self.assertTrue(any('SEM atribuição' in m for m in logs))
        finally:
            os.remove(path)


class WatchLoopTests(unittest.TestCase):
    def test_loop_para_no_stop_e_roda_tick(self):
        import threading
        fd, path = tempfile.mkstemp(suffix='.json')
        os.close(fd)
        try:
            s = _store()
            _add(s, time='20:00')
            s.save(path)
            stop = threading.Event()
            logs = []
            ticks = [0]

            def fake_sleep(_iv):
                ticks[0] += 1
                if ticks[0] >= 2:
                    stop.set()                    # para após 2 ciclos

            R.watch_grade(path, armed=False, date_fn=lambda: DATE,
                          now_fn=lambda: '20:00', interval=0.0, stop=stop,
                          log=logs.append, sleep=fake_sleep)
            self.assertTrue(any('faria REGISTRO' in m for m in logs))   # DRY logou
            self.assertTrue(any('runner parado' in m for m in logs))
        finally:
            os.remove(path)


def _only_id(store):
    return store.list(DATE)[0]['id']


if __name__ == '__main__':
    unittest.main()
