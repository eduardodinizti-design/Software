"""REPLAY da correção de VEZ do PPPoker (Camille 11/12) sobre os DADOS GRAVADOS de hoje.

Contexto (INVESTIGACAO_VEZ_PPPOKER): na prova armada o Henrique não jogou — não por misplay, mas porque
a revalidação do clique abortava contra estado LATENTE (o emitter escreve ON-MESSAGE, não por timer, então
durante o hero pensando o `ts` legitimamente não muda). A correção: FOTO VELHA não é prova de vez perdida;
aborta SÓ com prova positiva (mão mudou / rua avançou / a vez passou / entrou raise/shove / hero fora da
mão); sem prova e sem estado atual legível dentro do relógio -> ABORT_STALE (contado, nunca silencioso).
O think-time ≥3s é INTOCÁVEL — aqui provamos que ele continua elapsando ANTES do clique.

Spot embutido = o frame REAL de hoje que NÃO jogou (estado_mesa.json, mesa 15398785, L698 do
emitir_seats_2026-12-11.log): heroseat=2, actseat=2, heroturn=True, tocall=300000 (=1,0bb; sb=150000),
hero no assento 2 com cartas [779,1033], ts=1797003101.6454916. Offline: sem tela, sem clique, sem rede."""
import queue
import unittest

import pppoker_agente as A

KEY = '15398785'
DEC_TS = 1797003101.6454916
HERO_CARDS = [779, 1033]


def _frame(ts=DEC_TS, *, actseat=2, heroturn=True, board=None, tocall=300000, hero_cards=HERO_CARDS):
    """Reconstrói fielmente o frame de hoje (parametrizável p/ os cenários de prova positiva)."""
    stacks = {0: 10286400, 1: 31672900, 3: 12483900, 5: 12733300, 7: 2920000, 2: 15536700, 6: 6880000, 4: 4570000}
    players = []
    for seat, stack in stacks.items():
        cards = hero_cards if seat == 2 else []
        hascard = 0 if seat == 4 else 1
        players.append({'seat': seat, 'uid': 1000 + seat, 'name': 'pp%d' % seat, 'stack': stack,
                        'sit': 0, 'bet': 0, 'act': 0, 'hascard': hascard, 'cards': cards})
    return {
        'ts': ts, 'room': 'R',
        'table': {'sb': 150000, 'sbseat': 0, 'bbseat': 1, 'dealer': 7, 'board': board or [], 'stage': 0,
                  'tocall': tocall, 'pot': 450000, 'minraise': 600000, 'maxraise': 15536700,
                  'actseat': actseat, 'heroseat': 2, 'heroturn': heroturn},
        'players': players,
    }


AK = (KEY, tuple(HERO_CARDS), 'PRE')    # akey da decisão: (mesa, mão do hero, rua)
DECIDED_TC = 1.0                         # to_call decidido em bb (300000/300000)


def _clockpair(start=0.0):
    """clock/sleep determinísticos: sleep(s) avança o relógio em s (sem dormir de verdade)."""
    t = [start]
    return (lambda: t[0]), (lambda s: t.__setitem__(0, t[0] + s)), t


class ReplayVez1211(unittest.TestCase):

    # -------- COMMIT: os spots que abortavam agora COMMITAM --------
    def test_commit_turno_ocioso_estado_nao_mudou(self):
        """O CERNE do bug: hero pensando, emitter sem mensagem nova -> `ts` congelado == ts da decisão.
        Foto 'velha' NÃO é prova de vez perdida -> ainda é a vez (actseat==heroseat) -> OK (CLICA).
        (Uma revalidação que exigisse ts ESTRITAMENTE maior abortaria STALE aqui, falsamente.)"""
        clk, slp, _ = _clockpair()
        r = A.make_revalidator(lambda: [(KEY, _frame(ts=DEC_TS))], clock=clk, sleep=slp)
        self.assertEqual(r(KEY, DECIDED_TC, AK, _frame(ts=DEC_TS)), 'OK')

    def test_commit_apos_arquivo_em_reescrita(self):
        """Arquivo sendo reescrito (atômico) no instante do clique: leitura falha 2x e depois lê o frame
        ATUAL -> re-tenta dentro do relógio -> OK. (Antes: ABORT_READ na 1ª falha = clique perdido mudo.)"""
        clk, slp, _ = _clockpair()
        seq = [RuntimeError('rewrite'), RuntimeError('rewrite'), [(KEY, _frame(ts=DEC_TS))]]

        def src():
            v = seq.pop(0) if len(seq) > 1 else seq[0]
            if isinstance(v, Exception):
                raise v
            return v
        r = A.make_revalidator(src, fresh_wait_s=2.0, poll_s=0.3, clock=clk, sleep=slp)
        self.assertEqual(r(KEY, DECIDED_TC, AK, _frame(ts=DEC_TS)), 'OK')

    def test_commit_no_worker_think_time_integral_antes_do_clique(self):
        """Cadeia completa no worker: o think-time é esperado por INTEIRO ANTES do clique, e SÓ ENTÃO a
        revalidação NOVA confere o estado atual e COMMITA. A correção é só no revalidate — não encurta
        nem pula o think (aqui um think sentinela de 3,5s é esperado integralmente; `clicks==[1]` = commitou
        DEPOIS do think). (A política de think-time em si vive em human_timing e não é tocada por este fix.)"""
        from bot_control import BotControl
        c = BotControl(); c.resume()
        state = A.ClickState()
        clk, slp, _ = _clockpair()
        slept = []
        q = queue.Queue()
        emit = A.make_table_emit(A_fake_advisor(), control=c, click_q=q, state=state,
                                 env={'n_tables': 1}, multi_bind=True, clock=clk, log=lambda *a, **k: None)
        clicks = []
        reval = A.make_revalidator(lambda: [(KEY, _frame(ts=DEC_TS))], clock=clk, sleep=slp)
        process = A.make_click_worker(
            lambda p, k, e: clicks.append(1) or {'state': 'CLICKED'}, state, revalidate=reval,
            human_delay=lambda *a, **k: 3.5,                      # think sentinela: deve ser esperado INTEIRO
            sleep=lambda s: slept.append(s), clock=clk, n_tables_src=lambda: 1, log=lambda *a, **k: None)
        emit(KEY, _frame(ts=DEC_TS))
        while not q.empty():
            process(q.get())
        self.assertEqual(slept, [3.5])                           # esperou o think-time INTEGRAL (não encurtou)
        self.assertEqual(clicks, [1])                            # e SÓ ENTÃO commitou

    # PISO DE 3s no PPPoker: provado por human_timing.PisoDuro3s (human_delay>=3s, exaustivo) +
    # test_commit_no_worker_think_time_integral (o worker espera o think-time INTEGRAL antes do clique).
    # Um teste aqui com o human_delay REAL seria frágil: outro teste do suite faz monkeypatch do
    # human_timing.human_delay e não restaura (vazamento de isolamento, classe sombra-Stable).

    # -------- ABORTO só com PROVA POSITIVA --------
    def test_abort_passed_quando_a_vez_passou(self):
        clk, slp, _ = _clockpair()
        r = A.make_revalidator(lambda: [(KEY, _frame(ts=DEC_TS + 1, actseat=4, heroturn=False))],
                               clock=clk, sleep=slp)
        self.assertEqual(r(KEY, DECIDED_TC, AK, _frame(ts=DEC_TS)), 'ABORT_PASSED')

    def test_abort_street_quando_a_rua_avancou(self):
        clk, slp, _ = _clockpair()
        r = A.make_revalidator(lambda: [(KEY, _frame(ts=DEC_TS + 1, board=[11, 22, 33]))], clock=clk, sleep=slp)
        self.assertEqual(r(KEY, DECIDED_TC, AK, _frame(ts=DEC_TS)), 'ABORT_STREET')

    def test_abort_raise_quando_entrou_shove(self):
        clk, slp, _ = _clockpair()
        r = A.make_revalidator(lambda: [(KEY, _frame(ts=DEC_TS + 1, tocall=1200000))], clock=clk, sleep=slp)
        self.assertEqual(r(KEY, DECIDED_TC, AK, _frame(ts=DEC_TS)), 'ABORT_RAISE')

    def test_abort_hero_out_sem_cartas(self):
        clk, slp, _ = _clockpair()
        r = A.make_revalidator(lambda: [(KEY, _frame(ts=DEC_TS + 1, hero_cards=[]))], clock=clk, sleep=slp)
        self.assertEqual(r(KEY, DECIDED_TC, AK, _frame(ts=DEC_TS)), 'ABORT_HERO_OUT')

    def test_abort_hand_quando_mao_mudou(self):
        clk, slp, _ = _clockpair()
        r = A.make_revalidator(lambda: [(KEY, _frame(ts=DEC_TS + 1, hero_cards=[12, 34]))], clock=clk, sleep=slp)
        self.assertEqual(r(KEY, DECIDED_TC, AK, _frame(ts=DEC_TS)), 'ABORT_HAND')

    # -------- STALE: contado, nunca silencioso --------
    def test_abort_stale_so_foto_anterior_a_decisao(self):
        """Só há foto ANTERIOR à decisão (ts < ts da decisão) dentro do relógio -> ABORT_STALE explícito."""
        clk, slp, _ = _clockpair()
        r = A.make_revalidator(lambda: [(KEY, _frame(ts=DEC_TS - 5))], fresh_wait_s=1.0, poll_s=0.3,
                               clock=clk, sleep=slp)
        self.assertEqual(r(KEY, DECIDED_TC, AK, _frame(ts=DEC_TS)), 'ABORT_STALE')

    def test_abort_hero_out_mesa_sumiu(self):
        clk, slp, _ = _clockpair()
        r = A.make_revalidator(lambda: [], fresh_wait_s=1.0, poll_s=0.3, clock=clk, sleep=slp)
        self.assertEqual(r(KEY, DECIDED_TC, AK, _frame(ts=DEC_TS)), 'ABORT_HERO_OUT')


def A_fake_advisor():
    class _Adv:
        def advise_from_reading(self, state, hero, **kw):
            return {'status': 'ADVICE', 'recommended': 'call', 'sizing': {}}
    return _Adv()


if __name__ == '__main__':
    unittest.main()
