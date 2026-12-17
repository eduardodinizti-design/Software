"""Testes OFFLINE do modelo de dados da grade (grade_store). `now` sempre injetado.
Cobre CRUD, persistência round-trip, cada transição de compute_states, summary,
next_due e a inviolabilidade do override manual."""
import os
import tempfile
import unittest

from grade_store import (
    GradeStore, PROGRAMADO, AGUARDANDO, PROXIMO, INICIANDO, EM_EXECUCAO,
    FINALIZADO, CANCELADO, FALHA, IGNORADO, REGISTRADO, MAX_TABLES,
    PROXIMO_LEAD_MIN, INICIANDO_SPAN_MIN, match_played,
)

DATE = '2026-11-26'


def _t(store, time='20:00', **kw):
    """Cadastra um torneio no DATE padrão e devolve o id."""
    data = dict(name='MICRO', platform='Suprema', date=DATE, time=time,
                buyin=10.0, fee=1.0)
    data.update(kw)
    return store.add(data)


class CrudTests(unittest.TestCase):
    def setUp(self):
        self.s = GradeStore()

    def test_add_preenche_defaults_e_gera_id(self):
        tid = self.s.add({'name': 'X', 'date': DATE, 'time': '20:00'})
        self.assertTrue(tid)
        t = self.s.get(tid)
        self.assertEqual(t['type'], 'Regular')      # default
        self.assertEqual(t['status'], PROGRAMADO)    # default
        self.assertTrue(t['active'])
        self.assertEqual(t['buyin'], 0.0)
        self.assertEqual(t['stack'], 0)

    def test_add_respeita_id_informado_e_evita_colisao(self):
        a = self.s.add({'id': 'FIXO', 'date': DATE, 'time': '20:00'})
        self.assertEqual(a, 'FIXO')
        b = self.s.add({'id': 'FIXO', 'date': DATE, 'time': '21:00'})
        self.assertNotEqual(b, 'FIXO')               # colisão -> novo id
        self.assertEqual(len(self.s.list()), 2)

    def test_list_ordena_por_horario(self):
        _t(self.s, time='21:00', name='B')
        _t(self.s, time='19:00', name='A')
        _t(self.s, time='20:00', name='C')
        self.assertEqual([t['time'] for t in self.s.list(DATE)],
                         ['19:00', '20:00', '21:00'])

    def test_list_filtra_por_data(self):
        _t(self.s, time='20:00')
        _t(self.s, time='20:00', date='2026-11-27')
        self.assertEqual(len(self.s.list(DATE)), 1)
        self.assertEqual(len(self.s.list()), 2)

    def test_update_mescla_e_normaliza(self):
        tid = _t(self.s)
        out = self.s.update(tid, {'buyin': '55', 'stack': '30000', 'obs': 'oi'})
        self.assertEqual(out['buyin'], 55.0)
        self.assertEqual(out['stack'], 30000)
        self.assertEqual(out['obs'], 'oi')

    def test_update_id_inexistente(self):
        self.assertIsNone(self.s.update('nada', {'obs': 'x'}))

    def test_update_nao_muda_id(self):
        tid = _t(self.s)
        self.s.update(tid, {'id': 'OUTRO'})
        self.assertIsNotNone(self.s.get(tid))        # id original intacto

    def test_remove(self):
        tid = _t(self.s)
        self.assertTrue(self.s.remove(tid))
        self.assertFalse(self.s.remove(tid))         # já foi
        self.assertIsNone(self.s.get(tid))


class WindowTests(unittest.TestCase):
    def test_default_e_set_get(self):
        s = GradeStore()
        self.assertEqual(s.get_window(DATE), {'start': None, 'end': None})
        s.set_window(DATE, '08:00', '18:00')
        self.assertEqual(s.get_window(DATE), {'start': '08:00', 'end': '18:00'})


class PersistenceTests(unittest.TestCase):
    def test_round_trip(self):
        s = GradeStore()
        s.set_window(DATE, '08:00', '18:00')
        tid = _t(s, time='20:00', club='Karekas', type='PKO')
        s.mark(tid, IGNORADO)
        fd, path = tempfile.mkstemp(suffix='.json')
        os.close(fd)
        try:
            s.save(path)
            s2 = GradeStore.load(path)
        finally:
            os.remove(path)
        self.assertEqual(s2.get_window(DATE), {'start': '08:00', 'end': '18:00'})
        t = s2.get(tid)
        self.assertEqual(t['club'], 'Karekas')
        self.assertEqual(t['type'], 'PKO')
        self.assertEqual(t['status'], IGNORADO)
        self.assertTrue(t['manual'])

    def test_load_ausente_nao_explode(self):
        s = GradeStore.load('nao_existe_xyz_123.json')
        self.assertEqual(s.list(), [])
        self.assertEqual(s.get_window(DATE), {'start': None, 'end': None})

    def test_load_corrompido_nao_explode(self):
        fd, path = tempfile.mkstemp(suffix='.json')
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write('{lixo que nao e json')
        try:
            s = GradeStore.load(path)
        finally:
            os.remove(path)
        self.assertEqual(s.list(), [])


class ComputeStatesTests(unittest.TestCase):
    """Cada transição por horário. time=20:00 (=1200 min). `now` em 'HH:MM'."""
    def setUp(self):
        self.s = GradeStore()
        self.s.set_window(DATE, '08:00', '18:00')   # abre 480 min
        self.tid = _t(self.s, time='20:00')

    def _st(self, now):
        self.s.compute_states(DATE, now)
        return self.s.get(self.tid)['status']

    def test_antes_da_janela_de_operacao_programado(self):
        # 07:00 < janela (08:00) e início distante -> PROGRAMADO
        self.assertEqual(self._st('07:00'), PROGRAMADO)

    def test_operando_mas_distante_aguardando(self):
        # 10:00 dentro da janela, início longe -> AGUARDANDO
        self.assertEqual(self._st('10:00'), AGUARDANDO)

    def test_proximo_quando_faltam_ate_15min(self):
        # 19:50 -> faltam 10 (<=15) -> PROXIMO
        self.assertEqual(self._st('19:50'), PROXIMO)
        # borda exata: faltam 15 -> ainda PROXIMO
        self.assertEqual(self._st('19:45'), PROXIMO)
        # faltam 16 -> ainda AGUARDANDO
        self.assertEqual(self._st('19:44'), AGUARDANDO)

    def test_iniciando_na_janela_do_horario(self):
        self.assertEqual(self._st('20:00'), INICIANDO)            # no horário
        self.assertEqual(self._st('20:03'), INICIANDO)            # +3 (borda)

    def test_em_execucao_quando_passou(self):
        self.assertEqual(self._st('20:04'), EM_EXECUCAO)          # passou da janela
        self.assertEqual(self._st('21:30'), EM_EXECUCAO)

    def test_terminal_nao_e_sobrescrito(self):
        self.s.mark(self.tid, FINALIZADO)
        self.assertEqual(self._st('10:00'), FINALIZADO)           # continua terminal

    def test_override_manual_nao_e_sobrescrito_por_compute(self):
        self.s.mark(self.tid, IGNORADO)
        self.assertEqual(self._st('19:50'), IGNORADO)             # seria PROXIMO
        self.assertEqual(self._st('20:00'), IGNORADO)             # seria INICIANDO

    def test_sem_janela_definida_usa_aguardando(self):
        s = GradeStore()                                          # sem set_window
        tid = _t(s, time='20:00')
        s.compute_states(DATE, '07:00')
        self.assertEqual(s.get(tid)['status'], AGUARDANDO)        # sem janela -> operando


class SummaryTests(unittest.TestCase):
    def test_contagem_e_buyins(self):
        s = GradeStore()
        s.set_window(DATE, '08:00', '23:59')
        _t(s, time='20:10', buyin=10, fee=1)     # PROXIMO (faltam 10) -> aguardando
        _t(s, time='20:00', buyin=20, fee=2)     # INICIANDO -> em_andamento
        _t(s, time='18:00', buyin=30, fee=3)     # EM_EXECUCAO -> em_andamento
        fin = _t(s, time='12:00', buyin=5, fee=0)
        s.mark(fin, FINALIZADO)                  # concluido
        canc = _t(s, time='13:00', buyin=99, fee=9)
        s.mark(canc, CANCELADO)                  # sai da conta
        out = s.summary(DATE, '20:00')
        self.assertEqual(out['programados'], 4)          # 5 menos o cancelado
        self.assertEqual(out['concluidos'], 1)
        self.assertEqual(out['em_andamento'], 2)
        self.assertEqual(out['aguardando'], 1)
        # buy-ins = (10+1)+(20+2)+(30+3)+(5+0) = 71 ; cancelado (99+9) fora
        self.assertEqual(out['buyins_programados'], 71.0)

    def test_summary_nao_tem_efeito_colateral(self):
        s = GradeStore()
        tid = _t(s, time='20:00')
        s.summary(DATE, '20:00')
        self.assertEqual(s.get(tid)['status'], PROGRAMADO)   # status não mudou


class NextDueTests(unittest.TestCase):
    def setUp(self):
        self.s = GradeStore()
        self.s.set_window(DATE, '08:00', '23:59')

    def test_devolve_iniciando_preferencialmente(self):
        _t(self.s, time='19:50', name='PROX')     # PROXIMO
        ini = _t(self.s, time='20:00', name='INI')  # INICIANDO
        due = self.s.next_due(DATE, '20:00')
        self.assertIsNotNone(due)
        self.assertEqual(due['id'], ini)          # INICIANDO vence PROXIMO

    def test_empate_pega_horario_mais_cedo(self):
        a = _t(self.s, time='19:48', name='A')    # PROXIMO (faltam 12)
        _t(self.s, time='19:55', name='B')        # PROXIMO (faltam 5)
        due = self.s.next_due(DATE, '19:50')
        self.assertEqual(due['id'], a)            # mais cedo

    def test_none_fora_de_hora(self):
        _t(self.s, time='20:00')                  # AGUARDANDO às 10:00
        self.assertIsNone(self.s.next_due(DATE, '10:00'))

    def test_none_sem_auto_join(self):
        _t(self.s, time='20:00', auto_join=False)  # INICIANDO mas sem auto_join
        self.assertIsNone(self.s.next_due(DATE, '20:00'))

    def test_none_se_inativo(self):
        _t(self.s, time='20:00', active=False)
        self.assertIsNone(self.s.next_due(DATE, '20:00'))

    def test_override_manual_tira_do_next_due(self):
        tid = _t(self.s, time='20:00')
        self.s.mark(tid, IGNORADO)                 # seria INICIANDO
        self.assertIsNone(self.s.next_due(DATE, '20:00'))

    def test_falha_terminal_nao_e_acionado(self):
        tid = _t(self.s, time='20:00')
        self.s.mark(tid, FALHA)
        self.assertIsNone(self.s.next_due(DATE, '20:00'))

    def test_teto_de_telas_na_via_normal(self):
        # F5: a via NORMAL respeita o teto — telas cheias -> None (não abre torneio novo).
        _t(self.s, time='20:00')
        self.assertIsNotNone(self.s.next_due(DATE, '20:00', tables_active=3, max_tables=4))
        self.assertIsNone(self.s.next_due(DATE, '20:00', tables_active=4, max_tables=4))
        # cair uma mesa reabre a elegibilidade (reta segura do teto)
        self.assertIsNotNone(self.s.next_due(DATE, '20:00', tables_active=3, max_tables=4))

    def test_prioridade_serie_antes_de_comum(self):
        # mesmo status (INICIANDO) e mesmo horário: SÉRIE vence o comum.
        comum = _t(self.s, time='20:00', name='COMUM', serie=False)
        serie = _t(self.s, time='20:00', name='SERIE', serie=True)
        due = self.s.next_due(DATE, '20:00')
        self.assertEqual(due['id'], serie)

    def test_iniciando_vence_serie_proximo(self):
        # a ordem é INICIANDO primeiro; uma SÉRIE só-PROXIMO não passa à frente de um comum INICIANDO.
        _t(self.s, time='19:50', name='SERIE_PROX', serie=True)   # PROXIMO
        ini = _t(self.s, time='20:00', name='COMUM_INI', serie=False)  # INICIANDO
        due = self.s.next_due(DATE, '20:00')
        self.assertEqual(due['id'], ini)


class TimechipRetaSeguraTests(unittest.TestCase):
    """Teto + reta segura + prioridade de SÉRIE nas vias time-chip."""
    def setUp(self):
        self.s = GradeStore()
        self.s.set_window(DATE, '08:00', '23:59')

    def _reg(self, name, entry_time='20:05', serie=False):
        tid = self.s.add(dict(name=name, platform='Suprema', date=DATE, time='20:00',
                              buyin=10.0, time_chip=True, entry_time=entry_time, serie=serie))
        self.s.mark_registered(tid)
        return tid

    def test_enter_segura_quando_telas_cheias_sem_abandonar(self):
        tid = self._reg('TC')
        # telas cheias -> None, mas o torneio SEGUE REGISTRADO (nunca abandona a inscrição)
        self.assertIsNone(self.s.next_enter_due(DATE, '20:06', tables_active=MAX_TABLES))
        self.assertEqual(self.s.get(tid)['status'], REGISTRADO)
        # cair uma mesa -> entra
        self.assertEqual(self.s.next_enter_due(DATE, '20:06', tables_active=MAX_TABLES - 1)['id'], tid)

    def test_enter_prioriza_serie(self):
        self._reg('COMUM', serie=False)
        serie = self._reg('SERIE', serie=True)
        due = self.s.next_enter_due(DATE, '20:06', tables_active=0)
        self.assertEqual(due['id'], serie)


class MatchPlayedTests(unittest.TestCase):
    """F20 Passo 2: casar o torneio JOGADO (registro de bust) com a grade REAL por
    horário de largada (+ tipo/buy-in), devolvendo nome/id/buyin REAIS. NUNCA chuta."""

    def _row(self, time, **kw):
        r = dict(name=kw.get('name', 'T'), platform='Suprema', date=DATE, time=time,
                 tournament_id=kw.get('tournament_id', ''), type=kw.get('type', 'Regular'),
                 buyin=kw.get('buyin', 10.0), id=kw.get('id', time.replace(':', '')))
        r.update(kw)
        return r

    def test_casa_pelo_horario_mais_proximo(self):
        rows = [self._row('19:00', name='#FS Plus', tournament_id='5176', buyin=30),
                self._row('21:00', name='Night', tournament_id='5199', buyin=50)]
        hit = match_played(rows, now_min=19 * 60 + 2)   # largada 19:02
        self.assertEqual(hit['name'], '#FS Plus')
        self.assertEqual(hit['tournament_id'], '5176')
        self.assertEqual(hit['buyin'], 30)

    def test_fora_da_tolerancia_nao_casa(self):
        rows = [self._row('19:00', name='#FS Plus')]
        self.assertIsNone(match_played(rows, now_min=20 * 60))   # 60min > tol 30

    def test_tipo_vivo_desempata_mesmo_horario(self):
        rows = [self._row('19:00', name='Regular 19h', type='Regular', tournament_id='A'),
                self._row('19:00', name='PKO 19h', type='PKO', tournament_id='B')]
        hit = match_played(rows, now_min=19 * 60, mtt_type='bounty hunter')
        self.assertEqual(hit['tournament_id'], 'B')             # stream pko -> casa o PKO
        hit2 = match_played(rows, now_min=19 * 60, mtt_type='NLH regular')
        self.assertEqual(hit2['tournament_id'], 'A')

    def test_empate_indivisivel_devolve_none(self):
        # mesmo horário, mesma classe de tipo, sem buy-in p/ desempatar -> ambíguo -> None.
        rows = [self._row('19:00', name='A', type='Regular', tournament_id='A'),
                self._row('19:00', name='B', type='Regular', tournament_id='B')]
        self.assertIsNone(match_played(rows, now_min=19 * 60))

    def test_buyin_desempata_quando_sabido(self):
        rows = [self._row('19:00', name='A', type='Regular', tournament_id='A', buyin=22),
                self._row('19:00', name='B', type='Regular', tournament_id='B', buyin=55)]
        hit = match_played(rows, now_min=19 * 60, buyin=55)
        self.assertEqual(hit['tournament_id'], 'B')

    def test_tipo_e_preferencia_nao_filtro(self):
        # único torneio no horário, tipo diverge do vivo -> ainda casa (preferência, não filtro).
        rows = [self._row('19:00', name='So este', type='Regular', tournament_id='A')]
        hit = match_played(rows, now_min=19 * 60 + 5, mtt_type='pko')
        self.assertEqual(hit['tournament_id'], 'A')

    def test_grade_vazia_e_now_none(self):
        self.assertIsNone(match_played([], now_min=19 * 60))
        self.assertIsNone(match_played([self._row('19:00')], now_min=None))

    def test_resolve_played_filtra_data_e_plataforma(self):
        s = GradeStore()
        s.add(self._row('19:00', name='Hoje Suprema', tournament_id='S1', buyin=30))
        s.add(self._row('19:00', name='Outro dia', tournament_id='S2', date='2026-11-27'))
        s.add(self._row('19:00', name='PPPoker', tournament_id='P1', platform='PPPoker'))
        hit = s.resolve_played(DATE, '19:03')
        self.assertEqual(hit['tournament_id'], 'S1')           # só o Suprema de hoje casa


if __name__ == '__main__':
    unittest.main()
