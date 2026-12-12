"""TRAVA do agente PPPoker por dados (protobuf): anti-thrash, DRY vs ARMADO, e a NOVA qualidade de
timing igual à Suprema — emit só ENFILEIRA (não clica inline), worker aplica think-time humano e só
marca 'agiu' quando o clique SAI (mark-on-success), re-tentando falhas reententáveis até o giveup.

Lógica determinística com advisor FAKE (sem depender do pack) + um smoke de integração com o pack
real (skip se ausente). Offline: sem tela, sem clique, sem rede, sem thread (worker chamado à mão)."""
import os
import queue
import unittest

import pppoker_agente as A
from bot_control import BotControl


def _card(rank, suit):
    return suit * 256 + rank


AA = [_card(14, 4), _card(14, 3)]     # A♠ A♥
KK = [_card(13, 4), _card(13, 3)]     # K♠ K♥


def _entry(hero_cards, tocall=100, board=None):
    """3-handed preflop, hero=BTN(seat2), SB=0/BB=1. sb=50 -> bb=100. tocall em fichas (bb=100 -> /100=bb)."""
    return {
        'ts': 0, 'room': 'T',
        # DEFAULT = VEZ DO HERO (seat2): actseat==heroseat -> _hero_turn_signal 'YES' (o gate STRICT exige
        # vez confirmada). Testes de "fora da vez" sobrescrevem actseat/heroturn.
        'table': {'dealer': 2, 'sbseat': 0, 'bbseat': 1, 'sb': 50, 'minraise': 100,
                  'maxraise': 10000, 'board': board or [], 'stage': 0, 'tocall': tocall, 'pot': 150,
                  'heroseat': 2, 'actseat': 2, 'heroturn': True},
        'players': [
            {'seat': 0, 'uid': 1, 'name': 'sb', 'stack': 10000, 'sit': 0, 'bet': 50, 'act': 0, 'hascard': 1, 'cards': []},
            {'seat': 1, 'uid': 2, 'name': 'bb', 'stack': 10000, 'sit': 0, 'bet': 100, 'act': 0, 'hascard': 1, 'cards': []},
            {'seat': 2, 'uid': 3, 'name': 'hero', 'stack': 10000, 'sit': 0, 'bet': 0, 'act': 0, 'hascard': 1, 'cards': hero_cards},
        ],
    }


class FakeAdvisor:
    """Cérebro fake: devolve sempre a mesma recomendação (isola a lógica do agente do pack)."""
    def __init__(self, rec, size=None):
        self.rec, self.size = rec, size

    def advise_from_reading(self, state, hero, **kw):
        return {'status': 'ADVICE', 'recommended': self.rec,
                'sizing': ({'size_bb': self.size} if self.size else {})}


def _build(advisor, *, armed=True, execute=None, env=None, multi_bind=True, guards=None, recorder=None,
           human_delay=None, sleep=None, clock=None, stale_s=6.0, giveup_s=8.0, revalidate=None):
    """Monta emit + fila + worker (process) COMPARTILHANDO o mesmo ClickState. clock/human_delay/sleep
    injetados p/ determinismo. A fila só existe ARMADO+execute (vivo); o worker é chamado à mão nos
    testes (sem thread). DRY (armed=False) -> click_q=None -> emit só decide."""
    c = BotControl()
    if armed:
        c.resume()
    state = A.ClickState()
    clk = clock or (lambda: 0.0)
    q = queue.Queue() if (armed and execute is not None) else None
    emit = A.make_table_emit(advisor, control=c, click_q=q, state=state, env=env or {'n_tables': 1},
                             multi_bind=multi_bind, guards=guards, recorder=recorder, clock=clk,
                             giveup_s=giveup_s, log=lambda *a, **k: None)
    process = None
    if execute is not None:
        process = A.make_click_worker(execute, state, revalidate=revalidate,
                                      human_delay=human_delay or (lambda *a, **k: 0.0),
                                      sleep=sleep or (lambda s: None), clock=clk, stale_s=stale_s,
                                      log=lambda *a, **k: None)
    return dict(emit=emit, q=q, process=process, state=state)


def _drain(h):
    """Processa (síncrono) todos os itens atualmente na fila pelo worker. Devolve os resultados."""
    out = []
    while h['q'] is not None and not h['q'].empty():
        out.append(h['process'](h['q'].get()))
    return out


class Puras(unittest.TestCase):
    def test_street_of(self):
        self.assertEqual(A.street_of(_entry(AA)), 'PRE')
        self.assertEqual(A.street_of(_entry(AA, board=[1, 2, 3])), 'FLOP')
        self.assertEqual(A.street_of(_entry(AA, board=[1, 2, 3, 4])), 'TURN')
        self.assertEqual(A.street_of(_entry(AA, board=[1, 2, 3, 4, 5])), 'RIVER')

    def test_plan_from_decision(self):
        p = A.plan_from_decision({'recommended': 'raise', 'size': 3})
        self.assertEqual(p['action'], 'RAISE')
        self.assertIn('REQUIRES_SIZING_MULTISTEP', p['caveats'])
        self.assertEqual(A.plan_from_decision({'recommended': 'fold'})['action'], 'FOLD')
        self.assertIsNone(A.plan_from_decision({'recommended': None}))

    def test_delay_action_normaliza_all_in(self):
        self.assertEqual(A._delay_action({'action': 'RAISE', 'caveats': ['ALL_IN']}), 'ALL_IN')
        self.assertEqual(A._delay_action({'action': 'CALL', 'caveats': []}), 'CALL')
        self.assertEqual(A._delay_action({'action': 'FOLD'}), 'FOLD')


class EnfileiraNaoClicaInline(unittest.TestCase):
    def test_advice_enfileira_uma_vez_sem_clicar_inline(self):
        clicks = []
        h = _build(FakeAdvisor('call'), execute=lambda p, k, e: clicks.append(1) or {'state': 'CLICKED'})
        e = _entry(AA, tocall=200)
        d = h['emit']('m', e)
        self.assertTrue(d['queued'])
        self.assertEqual(h['q'].qsize(), 1)      # ENFILEIROU
        self.assertEqual(clicks, [])             # NÃO clicou inline (o worker clica)
        h['emit']('m', e)                        # 2º tick, mesmo spot -> inflight -> NÃO duplica
        self.assertEqual(h['q'].qsize(), 1)

    def test_dry_nao_enfileira_mas_decide(self):
        h = _build(FakeAdvisor('raise', 3), armed=False, execute=lambda *a: 1)
        d = h['emit']('m', _entry(AA))
        self.assertIsNone(h['q'])                # DRY: nem fila existe
        self.assertEqual(d['plan']['action'], 'RAISE')   # mas decidiu/planejou
        self.assertFalse(d['queued'])


class WorkerMarkOnSuccess(unittest.TestCase):
    def test_marca_acted_so_em_clicked(self):
        h = _build(FakeAdvisor('call'), execute=lambda p, k, e: {'state': 'CLICKED', 'xy': (1, 2)})
        h['emit']('m', _entry(AA, tocall=200))
        res = _drain(h)
        self.assertEqual(res[0]['state'], 'CLICKED')
        h['emit']('m', _entry(AA, tocall=200))   # agora RESOLVIDO -> IGNORA
        self.assertTrue(h['q'].empty())

    def test_falha_reententavel_nao_marca_e_reenfileira(self):
        states = iter(['NO_VIEW', 'SEM_BOTOES', 'CLICKED'])
        h = _build(FakeAdvisor('call'), execute=lambda p, k, e: {'state': next(states)})
        e = _entry(AA, tocall=200)
        h['emit']('m', e); self.assertEqual(_drain(h)[0]['state'], 'NO_VIEW')   # não marca
        h['emit']('m', e); self.assertEqual(_drain(h)[0]['state'], 'SEM_BOTOES')  # re-enfileira+falha
        h['emit']('m', e); self.assertEqual(_drain(h)[0]['state'], 'CLICKED')   # enfim sai
        h['emit']('m', e)                        # agora marcado -> não re-enfileira
        self.assertTrue(h['q'].empty())

    def test_sizing_nao_plugado_encerra_sem_retentar(self):
        tries = []
        h = _build(FakeAdvisor('raise', 3),
                   execute=lambda p, k, e: tries.append(1) or {'state': 'SIZING_NAO_PLUGADO'})
        e = _entry(AA, tocall=200)
        h['emit']('m', e); _drain(h)
        h['emit']('m', e)                        # encerrado -> não re-enfileira
        self.assertTrue(h['q'].empty())
        self.assertEqual(len(tries), 1)          # tentou UMA vez (não gira)

    def test_stale_dropa_sem_clicar(self):
        t = [0.0]
        clicks = []
        h = _build(FakeAdvisor('call'), execute=lambda p, k, e: clicks.append(1) or {'state': 'CLICKED'},
                   clock=lambda: t[0], stale_s=5.0)
        h['emit']('m', _entry(AA, tocall=200))   # enfileirado em ts=0
        t[0] = 10.0                              # 10s depois: janela passou
        self.assertEqual(_drain(h)[0]['state'], 'STALE')
        self.assertEqual(clicks, [])             # NÃO clicou fora de hora
        h['emit']('m', _entry(AA, tocall=200))   # resolvido -> não re-enfileira
        self.assertTrue(h['q'].empty())

    def test_giveup_apos_janela(self):
        t = [0.0]
        h = _build(FakeAdvisor('call'), execute=lambda p, k, e: {'state': 'NO_VIEW'},
                   clock=lambda: t[0], giveup_s=5.0)
        e = _entry(AA, tocall=200)
        h['emit']('m', e); _drain(h)             # NO_VIEW -> solta (first_seen=0)
        t[0] = 10.0                              # passou do giveup
        d = h['emit']('m', e)                    # desiste -> marca, não enfileira
        self.assertFalse(d['queued'])
        self.assertTrue(h['q'].empty())


class ThinkTime(unittest.TestCase):
    def test_delay_recebe_posflop_action_tocall_normalizados(self):
        captured = []
        hd = lambda posflop, action, tocall, **k: captured.append((posflop, action, round(tocall, 2))) or 0.0
        # all_in pré-flop (3bb) -> action normalizada 'ALL_IN', posflop False
        h = _build(FakeAdvisor('all_in'), execute=lambda p, k, e: {'state': 'CLICKED'}, human_delay=hd)
        h['emit']('m', _entry(AA, tocall=300)); _drain(h)
        self.assertEqual(captured[0], (False, 'ALL_IN', 3.0))
        # call PÓS-flop -> posflop True, action 'CALL'
        captured.clear()
        h2 = _build(FakeAdvisor('call'), execute=lambda p, k, e: {'state': 'CLICKED'}, human_delay=hd)
        h2['emit']('m', _entry(KK, tocall=200, board=[1, 2, 3])); _drain(h2)
        self.assertEqual(captured[0], (True, 'CALL', 2.0))


class AntiThrash(unittest.TestCase):
    def test_uma_acao_por_mesa_mao_rua(self):
        h = _build(FakeAdvisor('raise', 3), execute=lambda p, k, e: {'state': 'CLICKED'})
        e = _entry(AA, tocall=100)
        h['emit']('m', e); _drain(h)
        h['emit']('m', e)                        # mesmo spot, já clicou -> IGNORA
        self.assertTrue(h['q'].empty())

    def test_refire_so_com_aposta_maior(self):
        clicks = []
        h = _build(FakeAdvisor('call'), execute=lambda p, k, e: clicks.append(e['table']['tocall']) or {'state': 'CLICKED'})
        h['emit']('m', _entry(AA, tocall=100)); _drain(h)   # 1bb -> clica
        h['emit']('m', _entry(AA, tocall=150))              # 1.5 <= 1+1 -> IGNORA
        self.assertTrue(h['q'].empty())
        h['emit']('m', _entry(AA, tocall=400)); _drain(h)   # 4 > 1+1 -> re-age
        self.assertEqual(clicks, [100, 400])

    def test_nova_mao_reseta(self):
        cards = []
        h = _build(FakeAdvisor('raise', 3),
                   execute=lambda p, k, e: cards.append(tuple(e['players'][2]['cards'])) or {'state': 'CLICKED'})
        h['emit']('m', _entry(AA, tocall=100)); _drain(h)
        h['emit']('m', _entry(KK, tocall=100)); _drain(h)   # mão nova -> age de novo
        self.assertEqual(len(cards), 2)


class Gate(unittest.TestCase):
    def test_armado_enfileira_e_worker_clica(self):
        clicks = []
        h = _build(FakeAdvisor('raise', 3), execute=lambda p, k, e: clicks.append(p['action']) or {'state': 'CLICKED'})
        d = h['emit']('m', _entry(AA))
        self.assertTrue(d['queued'])
        _drain(h)
        self.assertEqual(clicks, ['RAISE'])

    def test_guarda_anticross_multi_mesa_nao_enfileira(self):
        env = {'n_tables': 2}
        h = _build(FakeAdvisor('call'), execute=lambda p, k, e: {'state': 'CLICKED'},
                   env=env, multi_bind=False)
        d = h['emit']('m', _entry(AA, tocall=200))
        self.assertFalse(d['queued'])
        self.assertTrue(h['q'].empty())          # abstém (nunca cruza mesa)
        env['n_tables'] = 1
        h['emit']('m', _entry(KK, tocall=200))   # 1 mesa, mão nova -> enfileira
        self.assertEqual(h['q'].qsize(), 1)

    def test_abstain_hero_desconhecido_nao_age(self):
        e = _entry(AA)
        e['players'][2]['cards'] = []            # ninguém com 2 cartas -> build_table_state abstém
        h = _build(FakeAdvisor('raise', 3), execute=lambda p, k, ent: {'state': 'CLICKED'})
        d = h['emit']('m', e)
        self.assertTrue(h['q'].empty())
        self.assertIsNone(d['plan'])
        self.assertEqual(d['status'], 'ABSTAIN')


class GuardasEH2N(unittest.TestCase):
    class _Guards:
        def __init__(self, action): self.action = action
        def update(self, entry, key): return {'action': self.action, 'reason': 'x', 'roomid': key}

    class _Rec:
        def __init__(self): self.seen = []
        def observe_table(self, key, entry): self.seen.append(key)

    def _emit_g(self, *, guards=None, recorder=None):
        c = BotControl(); c.resume()
        return A.make_table_emit(FakeAdvisor('call'), control=c, click_q=None, state=A.ClickState(),
                                 guards=guards, recorder=recorder, log=lambda *a, **k: None)

    def test_bust_para_a_mesa_e_nao_age(self):
        d = self._emit_g(guards=self._Guards('STOP'))('R1', _entry(AA))
        self.assertEqual(d['status'], 'GUARD_STOP')
        self.assertFalse(d['fired'])

    def test_sitout_sinaliza_voltar(self):
        d = self._emit_g(guards=self._Guards('SITOUT_RETURN'))('R1', _entry(AA))
        self.assertEqual(d['status'], 'GUARD_SITOUT')

    def test_ok_segue_decidindo(self):
        d = self._emit_g(guards=self._Guards('OK'))('R1', _entry(AA))
        self.assertEqual(d['status'], 'ADVICE')     # guarda OK -> fluxo normal

    def test_recorder_observa_cada_mesa(self):
        r = self._Rec()
        self._emit_g(recorder=r)('R1', _entry(AA))
        self.assertEqual(r.seen, ['R1'])

    def test_guarda_que_explode_nao_quebra_o_emit(self):
        class Bad:
            def update(self, *a): raise RuntimeError('boom')
        d = self._emit_g(guards=Bad())('R1', _entry(AA))
        self.assertEqual(d['status'], 'ADVICE')     # falha na guarda -> segue decidindo (nunca lança)


class ClickSoNaVezDoHero(unittest.TestCase):
    """LEI Eduardo: CLICK só na vez do hero. (1) TURN GATE: estado que diz 'não é a vez' não enfileira.
    (2) RE-VALIDAÇÃO no instante do clique: aborta se a vez acabou ou o to_call subiu (shove)."""

    def test_turn_gate_nao_e_a_vez_nao_enfileira(self):
        e = _entry(AA, tocall=200)
        e['table']['heroseat'] = 2
        e['table']['actseat'] = 0                # vez do SB (seat0), hero é seat2 -> NÃO é a vez
        h = _build(FakeAdvisor('call'), execute=lambda p, k, ent: {'state': 'CLICKED'})
        d = h['emit']('m', e)
        self.assertFalse(d['queued'])
        self.assertTrue(h['q'].empty())          # não enfileira fora da vez
        e['table']['actseat'] = 2                # agora É a vez do hero
        h['emit']('m', e)
        self.assertEqual(h['q'].qsize(), 1)

    def _sem_vez(self, tocall=200):
        e = _entry(AA, tocall=tocall)
        for k in ('heroturn', 'actseat', 'heroseat'):   # emitter ainda não resolve a vez -> UNKNOWN
            e['table'].pop(k, None)
        return e

    def test_turn_incerta_STRICT_nao_age(self):
        # FAIL-SAFE (LEI Eduardo): emitter sem actseat/heroturn (UNKNOWN) -> STRICT NÃO enfileira (era o
        # UNKNOWN prosseguindo que fazia o Henrique agir ANTES da vez).
        e = self._sem_vez()
        self.assertEqual(A._hero_turn_signal(e), 'UNKNOWN')
        orig = A._TURNGATE_STRICT
        A._TURNGATE_STRICT = True
        try:
            h = _build(FakeAdvisor('call'), execute=lambda p, k, en: {'state': 'CLICKED'})
            self.assertFalse(h['emit']('m', e)['queued'])     # incerto -> NÃO age
            self.assertTrue(h['q'].empty())
        finally:
            A._TURNGATE_STRICT = orig

    def test_turn_incerta_SOFT_escape_age(self):
        # escape NVT_PPP_TURNGATE=soft: UNKNOWN volta a prosseguir (caso o STRICT congele antes do campo).
        e = self._sem_vez()
        orig = A._TURNGATE_STRICT
        A._TURNGATE_STRICT = False
        try:
            h = _build(FakeAdvisor('call'), execute=lambda p, k, en: {'state': 'CLICKED'})
            self.assertTrue(h['emit']('m', e)['queued'])
        finally:
            A._TURNGATE_STRICT = orig

    def test_turn_confirmada_age(self):
        # vez CONFIRMADA (actseat==heroseat) -> STRICT enfileira normalmente.
        orig = A._TURNGATE_STRICT
        A._TURNGATE_STRICT = True
        try:
            h = _build(FakeAdvisor('call'), execute=lambda p, k, en: {'state': 'CLICKED'})
            self.assertTrue(h['emit']('m', _entry(AA, tocall=200))['queued'])
        finally:
            A._TURNGATE_STRICT = orig

    def test_worker_aborta_clique_stale_quando_tocall_subiu(self):
        # o PIOR caso (Eduardo): decidiu 'call' e, no think-time, veio um SHOVE -> revalida ABORT_RAISE
        clicks = []
        h = _build(FakeAdvisor('call'),
                   execute=lambda p, k, e: clicks.append(1) or {'state': 'CLICKED'},
                   revalidate=lambda tk, tc, ak, de=None: 'ABORT_RAISE')
        h['emit']('m', _entry(AA, tocall=200))
        res = _drain(h)
        self.assertEqual(res[0]['state'], 'ABORT_RAISE')
        self.assertEqual(clicks, [])             # NÃO clicou o call stale num pote que virou shove
        h['emit']('m', _entry(AA, tocall=200))   # spot solto -> re-enfileira (emit re-decide o novo spot)
        self.assertEqual(h['q'].qsize(), 1)

    def test_worker_aborta_se_nao_e_mais_a_vez(self):
        clicks = []
        h = _build(FakeAdvisor('call'),
                   execute=lambda p, k, e: clicks.append(1) or {'state': 'CLICKED'},
                   revalidate=lambda tk, tc, ak, de=None: 'ABORT_TURN')
        h['emit']('m', _entry(AA, tocall=200)); _drain(h)
        self.assertEqual(clicks, [])

    def test_worker_clica_quando_revalida_OK(self):
        clicks = []
        h = _build(FakeAdvisor('call'),
                   execute=lambda p, k, e: clicks.append(1) or {'state': 'CLICKED'},
                   revalidate=lambda tk, tc, ak, de=None: 'OK')
        h['emit']('m', _entry(AA, tocall=200)); _drain(h)
        self.assertEqual(clicks, [1])

    def test_make_revalidator_detecta_shove_e_ok(self):
        def akey(entry, table='m'):
            d = A.decide_entry(table, entry, FakeAdvisor('call'))
            return (table, tuple(d['hero']) if d.get('hero') else None, A.street_of(entry))
        ak = akey(_entry(AA, tocall=200))
        # estável -> OK
        r_ok = A.make_revalidator(lambda: [('m', _entry(AA, tocall=200))], FakeAdvisor('call'))
        self.assertEqual(r_ok('m', 2.0, ak), 'OK')
        # to_call pulou p/ 8bb (shove) -> ABORT_RAISE
        r_sh = A.make_revalidator(lambda: [('m', _entry(AA, tocall=800))], FakeAdvisor('call'))
        self.assertEqual(r_sh('m', 2.0, ak), 'ABORT_RAISE')
        # rua avançou (flop) -> ABORT_STREET (prova positiva: a ação avançou de rua)
        r_st = A.make_revalidator(lambda: [('m', _entry(AA, tocall=200, board=[1, 2, 3]))], FakeAdvisor('call'))
        self.assertEqual(r_st('m', 2.0, ak), 'ABORT_STREET')
        # mesa sumiu -> ABORT_HERO_OUT (prova positiva: hero/mesa fora)
        self.assertEqual(A.make_revalidator(lambda: [], FakeAdvisor('call'))('m', 2.0, ak), 'ABORT_HERO_OUT')
        # leitura falhou -> ABORT_READ (não clica no escuro)
        def boom(): raise RuntimeError('x')
        self.assertEqual(A.make_revalidator(boom, FakeAdvisor('call'))('m', 2.0, ak), 'ABORT_READ')


class IntegracaoPackReal(unittest.TestCase):
    PACK = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
    CAPTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           'research', 'ppp_il2cpp', 'estado_mesa_multitable_20261120.json')

    def test_run_once_captura_real_dry(self):
        if not (os.path.exists(self.PACK) and os.path.exists(self.CAPTURE)):
            self.skipTest('pack ou captura ausente')
        from pppoker_replay import load_capture
        calls = []
        h = _build(A._load_advisor(), armed=False, execute=lambda *a: calls.append(1))   # DRY
        out = A.run_once(load_capture(self.CAPTURE), h['emit'])
        self.assertEqual(len(out), 2)
        self.assertEqual(calls, [])                        # DRY: nunca clica/enfileira
        self.assertIsNone(h['q'])


if __name__ == '__main__':
    unittest.main()
