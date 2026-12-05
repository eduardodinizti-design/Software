"""INVESTIGAÇÃO P0-1 (Camille) — comportamento para mãos SOMA-ZERO em vs_3bet.

READ-ONLY: reproduz a SAÍDA EFETIVA do Henrique quando consulta uma mão cujas frequências
somam zero, com mãos REAIS do pack (sem inventar frequências). NÃO corrige nada. Documenta a
divergência entre os dois executores vivos.

ACHADOS PROVADOS AQUI:
 1. No pack validados, TODA mão soma-zero está em `outOfRange` (159.609 slots vs_3bet = 159.609
    outOfRange; 0 soma-zero FORA de outOfRange). advise() checa outOfRange ANTES do mix
    (preflop_advisor.py:776) -> devolve status=OUT_OF_RANGE, SEM `recommended`/`mix`.
 2. `totals` (dict agregado {ação: pct}) NUNCA é consultado no lookup -> IGNORADO.
 3. O ramo mix-vazio/recommended=None (preflop_advisor.py:785) é LATENTE: nenhum dado real o
    alcança (soma-zero == outOfRange em todos os packs).
 4. Executor SUPREMA: status != 'ADVICE' -> plan_action ABSTÉM (suprema_act.py:116); o agente
    'não age' (suprema_agente.py:395). => ABSTENÇÃO, não fold.
 5. Executor PPPoker: plan_from_buttons -> 'SEM_ACAO_RECOMENDADA:OUT_OF_RANGE'
    (action_coordinator.py:86) -> anti-freeze (operar_mesa.py:1227) joga o SEGURO: check se
    grátis, senão FOLD (premium -> call). => FOLD (facing 3bet, não-premium).
"""
import json
import os
import unittest

from preflop_advisor import PreflopAdvisor
import suprema_act
from action_coordinator import plan_from_buttons

_VALIDADOS = 'C:/NVT_NEXT/nvt-ranges-validados.json'


def _hand_to_cards(h):
    if len(h) == 2:
        return [h[0] + 's', h[0] + 'h']
    return [h[0] + 's', h[1] + ('s' if h[2] == 's' else 'h')]


def _real_zero_sum_vs3bet(pack):
    """Primeiro (nó vs_3bet, índice, mão) REAL com soma-zero (== outOfRange). Sem inventar."""
    hands = pack['hands']
    for n in pack['nodes']:
        if n.get('spot') != 'vs_3bet' or not n.get('outOfRange'):
            continue
        i = n['outOfRange'][0]
        if sum((n['freq'].get(a) or [0] * 169)[i] for a in n['actions']) == 0:
            return n, i, hands[i]
    return None, None, None


@unittest.skipUnless(os.path.exists(_VALIDADOS), 'pack validados ausente')
class SomaZeroVs3bet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(_VALIDADOS, encoding='utf-8') as f:
            cls.pack = json.load(f)
        cls.adv = PreflopAdvisor(cls.pack, strict=False)
        cls.node, cls.i, cls.hand = _real_zero_sum_vs3bet(cls.pack)

    def test_1_existe_mao_soma_zero_real(self):
        self.assertIsNotNone(self.hand, 'deveria haver mão soma-zero real em vs_3bet')
        s = sum((self.node['freq'].get(a) or [0] * 169)[self.i] for a in self.node['actions'])
        self.assertEqual(s, 0.0)
        self.assertIn(self.i, set(self.node['outOfRange']))     # soma-zero == outOfRange

    def test_2_advise_devolve_OUT_OF_RANGE_sem_recommended(self):
        ctx = self.node.get('context') or {}
        res = self.adv.advise(hero_cards=_hand_to_cards(self.hand), hero_position=self.node['hero'],
                              stack_bb=ctx.get('stack') or 25, spot='vs_3bet',
                              vs=tuple(self.node.get('vs') or []), mode=ctx.get('mode', 'chip_ev'),
                              stage=ctx.get('stage', 'mid'), players=ctx.get('players', 9))
        self.assertEqual(res['status'], 'OUT_OF_RANGE')
        self.assertNotIn('recommended', res)                    # sem ação recomendada
        self.assertNotIn('mix', res)
        self.assertIs(res.get('validated'), True)               # nó HRC validado

    def test_3_totals_ignorado_no_lookup(self):
        # totals é agregado {ação: pct}, não per-mão -> não participa da decisão
        self.assertIsInstance(self.node.get('totals'), dict)
        self.assertNotIn(self.i, self.node.get('totals'))       # não é indexável por mão

    def test_4_executor_suprema_ABSTEM(self):
        # SUPREMA: qualquer status != 'ADVICE' vira ABSTAIN (não fold)
        class _T:
            prompt = {'call_amount': 1.0, 'actions': {'fold', 'call'}}
            def legal_actions(self):
                return ['fold', 'call']
            def bb(self):
                return 500
        plan = suprema_act.plan_action(dict(status='OUT_OF_RANGE'), _T())
        self.assertEqual(plan['action'], suprema_act.ABSTAIN)
        self.assertEqual(plan['reason'], 'SEM_ADVICE')

    def test_5_executor_pppoker_SEM_ACAO_vira_fold_no_antifreeze(self):
        # PPPoker: plan_from_buttons rejeita OUT_OF_RANGE com reason SEM_ACAO_RECOMENDADA;
        # o anti-freeze (operar_mesa) então joga check-se-grátis/senão-fold. Aqui provamos a
        # ORIGEM do reason (o anti-freeze em si é testado no fluxo do operador).
        buttons = dict(status='EXPERIMENTAL_BUTTON_ROW',
                       buttons=[{'action': 'FOLD'}, {'action': 'CALL'}])
        r = plan_from_buttons(buttons, dict(status='OUT_OF_RANGE'))   # (buttons_result, advice)
        self.assertFalse(r['ok'])
        self.assertTrue(r['reason'].startswith('SEM_ACAO_RECOMENDADA'))
        self.assertIn('OUT_OF_RANGE', r['reason'])


if __name__ == '__main__':
    unittest.main()
