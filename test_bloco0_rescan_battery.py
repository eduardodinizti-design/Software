"""BATERIA DE ACEITE do BLOCO 0 (execução por visão / re-scan / trava de turno).

Fonte: dump de REDE REAL da sessão viva nº 2 (10/12) — `fixtures/bloco0_session2/suprema_session2_net.jsonl`
(116 eventos; herói uid=487238 assento=8; 3 spots-verdade de vez do herói).

Duas partes:
  A) TURNO em dado REAL  — replay pela SupremaTable: a vez do herói é reconstruída EXATAMENTE nos 3 spots
     (legal={all_in,call,fold,raise}), e a TRAVA DA CAMILLE vale no dump (NUNCA liga a vez com o relógio
     num vilão / na pré-ação). Passa HOJE: fixa a fundação de turno sobre a qual o Bloco 0 vai agir.
  B) CONTRATO DO RE-SCAN — 6 casos de orquestração usando a guarda de pré-clique REAL
     (`suprema_action_vision.preclick_allows`) + um ORQUESTRADOR DE REFERÊNCIA (`rescan_until_actionable`)
     que define o comportamento que a implementação do Bloco 0 DEVE satisfazer:
       - vez ligada + barra achada                      -> CLICK
       - vez ligada + 1º miss, barra aparece no backoff -> CLICK   (re-scan; ABSTAIN_NO_ACTION_UI=0)
       - vez ligada + barra nunca aparece até o teto     -> FALHA   (log ALTO, NUNCA abstain silencioso)
       - fora da vez (vilão/preseleção)                  -> STOP    (não clica, sem FALHA)   [trava Camille]
       - vez cai DURANTE o backoff                       -> STOP
       - vez cai ENTRE achar a barra e o clique          -> ABORT   (revalidação no clique)
     Métrica-cabeça: NENHUM caso termina em abstenção SILENCIOSA (o `ABSTAIN_NO_ACTION_UI` imediato some).

NÃO toca produção. O orquestrador de referência é o ORÁCULO do contrato; quando o Bloco 0 for implementado
em `suprema_agente`, o worker deve reproduzir esta tabela de decisão (mesmos 6 desfechos).
"""
import json
import os
import unittest

import suprema_action_vision as AV
import suprema_act as A
import rescan_executor as RE
from suprema_state import SupremaTable

_FIX = os.path.join(os.path.dirname(__file__), 'fixtures', 'bloco0_session2',
                    'suprema_session2_net.jsonl')
HERO_UID = 487238
HERO_SEAT = 8
SPOTS = (25, 81, 109)            # índices (0-based) dos prompts REAIS do herói no dump


def _load_msgs():
    msgs = []
    with open(_FIX, encoding='utf-8') as fh:
        for ln in fh:
            ln = ln.strip()
            if not ln:
                continue
            r = json.loads(ln)
            if isinstance(r.get('msg'), dict):
                msgs.append(r['msg'])
    return msgs


# ----------------------------------------------------------------------------------------------------
# PARTE A — TURNO reconstruído do dump REAL (passa hoje; fundação do Bloco 0)
# ----------------------------------------------------------------------------------------------------
class TurnoDadoReal(unittest.TestCase):
    def setUp(self):
        self.msgs = _load_msgs()

    def test_fixture_integra(self):
        self.assertEqual(len(self.msgs), 116)
        hero_prompts = [m for m in self.msgs
                        if m.get('event') == 'prompt' and m.get('uid') == HERO_UID
                        and any(v not in (None, False)
                                for k, v in (m.get('data') or {}).get('gamer_prompt', {}).items()
                                if k != 'ready')]
        self.assertEqual(len(hero_prompts), 3)

    def test_tres_spots_verdade_ligam_a_vez_com_acoes(self):
        t = SupremaTable(bb_chips=100)
        achados = []
        for i, m in enumerate(self.msgs):
            t.feed_json(m)
            if i in SPOTS:
                achados.append((i, t.hero_turn_active, t._turn_seat, sorted(t.legal_actions())))
        self.assertEqual(len(achados), 3)
        for i, hta, seat, legal in achados:
            self.assertTrue(hta, 'spot %d deveria ser a vez do herói' % i)
            self.assertEqual(seat, HERO_SEAT)
            self.assertEqual(legal, ['all_in', 'call', 'fold', 'raise'])

    def test_relogio_capturado_nos_spots_e_orca_o_budget(self):
        """FIAÇÃO 1+2 em dado real: nos 3 spots a SupremaTable captura o relógio (countdown.sec=20 no dump)
        e `clock_remaining()` > 0 -> `budget_from_clock` dá o teto esperado (<=8s, cap de 40% de 20s)."""
        t = SupremaTable(bb_chips=100)
        vistos = 0
        for i, m in enumerate(self.msgs):
            t.feed_json(m)
            if i in SPOTS:
                vistos += 1
                self.assertEqual(t.countdown_sec, 20.0)
                rem = t.clock_remaining()
                self.assertIsNotNone(rem)
                self.assertTrue(0 < rem <= 20.0)
                self.assertTrue(0 < RE.budget_from_clock(rem) <= 8.0)
        self.assertEqual(vistos, 3)

    def test_trava_camille_nunca_liga_vez_com_relogio_em_vilao(self):
        """Em NENHUM momento do dump a vez fica ligada com o relógio num vilão (seat>=0 e !=hero).
        É a trava da Camille provada em dado real: o painel de preseleção/prompt de pré-ação não liga a vez."""
        t = SupremaTable(bb_chips=100)
        violacoes = 0
        for m in self.msgs:
            t.feed_json(m)
            ts = t._turn_seat
            if t.hero_turn_active and isinstance(ts, int) and ts >= 0 and ts != HERO_SEAT:
                violacoes += 1
        self.assertEqual(violacoes, 0)


# ----------------------------------------------------------------------------------------------------
# PARTE B — CONTRATO DO RE-SCAN (oráculo que o Bloco 0 deve satisfazer)
# ----------------------------------------------------------------------------------------------------
# Desfechos possíveis:
CLICK, FALHA, STOP, ABORT = 'CLICK', 'FALHA_EXECUCAO_UI', 'STOP_TURN_LOST', 'ABORT_TURN_LOST_AT_CLICK'


def rescan_until_actionable(detect, turn_active, action, *, budget_s, backoff, now, sleep):
    """ORÁCULO do Bloco 0. Re-escaneia a UI de ação DENTRO do relógio, sem abstenção silenciosa.

    detect()      -> det (dict de detect_action_ui: {'state': 'ACTION_BAR'|'BET_PANEL'|'NONE', ...})
    turn_active() -> bool  (hero_turn_active VIVO)
    action        -> ação planejada (p/ a guarda REAL preclick_allows)
    budget_s      -> teto de tempo (= fração do countdown.sec restante)
    backoff       -> lista de delays entre re-tentativas (ex.: [.15,.3,.6,1.2])
    now()/sleep() -> relógio/espera INJETÁVEIS (no teste, virtuais)

    Regras (= tabela de decisão da bateria):
      - fora da vez logo de cara / vez cai no laço -> STOP (não clica, NÃO é falha).
      - guarda OK (barra presente e segura) -> revalida a vez; se caiu -> ABORT; senão -> CLICK.
      - guarda não-OK (NONE = barra não achada; ou PANEL p/ clique único) -> re-scan com backoff.
      - esgotou backoff OU estourou o budget com a vez AINDA ligada -> FALHA (log ALTO), nunca silêncio.
    """
    t0 = now()
    attempt = 0
    while True:
        if not turn_active():
            return STOP, 'vez_caiu'
        det = detect()
        ok, why = AV.preclick_allows(action, det)
        if ok:
            if not turn_active():                 # revalidação NO instante do clique
                return ABORT, 'vez_caiu_no_clique'
            return CLICK, why
        # não-OK: barra ausente/errada -> re-scan se ainda couber no relógio
        if attempt >= len(backoff) or (now() - t0) >= budget_s:
            return FALHA, why                     # FALHA_EXECUCAO_UI (nunca ABSTAIN silencioso)
        sleep(backoff[attempt])
        attempt += 1


class _VirtualClock:
    """Relógio virtual: now()/sleep() não dormem de verdade; sleep avança o tempo."""
    def __init__(self):
        self.t = 0.0
    def now(self):
        return self.t
    def sleep(self, s):
        self.t += s


def _det(state):
    return {'state': state, 'boxes': [], 'targets': {}, 'confident': state == 'ACTION_BAR'}


def _scripted_detect(states):
    """detect() que devolve `states` em sequência (último se acabar)."""
    seq = list(states)
    def detect():
        return seq.pop(0) if len(seq) > 1 else seq[0]
    return detect


class ContratoReScan(unittest.TestCase):
    BACKOFF = [0.15, 0.3, 0.6, 1.2]
    BUDGET = 8.0                      # ~40% de um relógio de 20s (os 3 spots reais tinham sec=20)

    def _run(self, states, turn_seq, action=A.FOLD):
        clock = _VirtualClock()
        turns = list(turn_seq)
        def turn_active():
            return turns.pop(0) if len(turns) > 1 else turns[0]
        return rescan_until_actionable(
            _scripted_detect(states), turn_active, action,
            budget_s=self.BUDGET, backoff=self.BACKOFF, now=clock.now, sleep=clock.sleep)

    def test_1_barra_na_primeira_clica(self):
        out, _ = self._run([_det('ACTION_BAR')], [True])
        self.assertEqual(out, CLICK)

    def test_2_miss_depois_acha_rescan_clica(self):
        # NONE, NONE, ACTION_BAR -> re-scan recupera dentro do budget
        out, _ = self._run([_det('NONE'), _det('NONE'), _det('ACTION_BAR')], [True])
        self.assertEqual(out, CLICK)

    def test_3_nunca_acha_vira_FALHA_nao_silenciosa(self):
        out, why = self._run([_det('NONE')], [True])
        self.assertEqual(out, FALHA)
        self.assertEqual(why, 'ABSTAIN_NO_ACTION_UI')   # a causa VIAJA no log ALTO, não some em silêncio

    def test_4_fora_da_vez_nao_clica_sem_falha(self):
        # trava Camille: não é a vez (relógio em vilão / preseleção) -> STOP, nunca clica
        out, _ = self._run([_det('ACTION_BAR')], [False])
        self.assertEqual(out, STOP)

    def test_5_vez_cai_durante_o_backoff(self):
        # 1º miss (vez ligada), e então a vez CAI antes da próxima leitura -> STOP
        out, _ = self._run([_det('NONE'), _det('ACTION_BAR')], [True, False])
        self.assertEqual(out, STOP)

    def test_6_vez_cai_entre_achar_e_clicar_aborta(self):
        # barra achada na 1ª (vez ligada), mas a revalidação no clique vê a vez caída -> ABORT
        out, _ = self._run([_det('ACTION_BAR')], [True, False])
        self.assertEqual(out, ABORT)

    def test_7_painel_aposta_para_clique_unico_rescan_nao_clica_errado(self):
        # BET_PANEL + ação de clique único (FOLD): preclick ABSTÉM -> re-scan; some a barra certa -> FALHA
        out, why = self._run([_det('BET_PANEL')], [True], action=A.FOLD)
        self.assertEqual(out, FALHA)                      # não clica num preset; sinaliza
        self.assertEqual(why, 'ABSTAIN_PANEL_OPEN_FOR_SINGLE_CLICK')

    def test_metrica_cabeca_nenhum_abstain_silencioso(self):
        """Em todos os casos, o desfecho é CLICK / FALHA(alto) / STOP / ABORT — NUNCA abstenção
        silenciosa imediata. É a meta do Bloco 0: ABSTAIN_NO_ACTION_UI (silencioso) = 0."""
        casos = [
            ([_det('ACTION_BAR')], [True]),
            ([_det('NONE'), _det('ACTION_BAR')], [True]),
            ([_det('NONE')], [True]),
            ([_det('ACTION_BAR')], [False]),
            ([_det('NONE'), _det('ACTION_BAR')], [True, False]),
            ([_det('ACTION_BAR')], [True, False]),
        ]
        for states, turns in casos:
            out, _ = self._run(states, turns)
            self.assertIn(out, (CLICK, FALHA, STOP, ABORT))


if __name__ == '__main__':
    unittest.main(verbosity=2)
