"""TRAVA DE ROTEAMENTO PRE-FLOP (robustez): bloqueia regressoes que ESTRANDARIAM
ranges validadas ou re-introduziriam o risco de usar range de 3bet-JAM para PAGAR
um all-in. Roda advise_from_reading (o MESMO caminho ao vivo) contra o pack real e
exige que cada spot seja alcancado no bucket certo. Pula se o pack real nao existe."""
import os
import unittest

import auditar_cobertura_preflop as aud
from preflop_advisor import PreflopAdvisor

PACK = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'


def _facing_allin(hero, opener, bucket, spread='iguais'):
    """Mesa com o abridor ALL-IN (stack atras ~0) — facing-jam real."""
    st = aud._table(hero, bucket, spread, [(opener, bucket)])
    st['seats'][opener]['stack_bb'] = 0.3
    st['to_call'] = {'to_call_bb': bucket}
    st['pot'] = {'pot_bb': bucket + 1.5}
    return st


@unittest.skipUnless(os.path.exists(PACK), 'pack validado real ausente')
class Roteamento(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.adv = PreflopAdvisor.from_file(PACK)

    def _spot(self, state, mode='chip_ev', stage='mid', **kw):
        r = self.adv.advise_from_reading(state, ['Ad', 'Ac'], mode=mode, stage=stage, **kw)
        return r

    # --- fronteira de regime: first-in ---
    def test_first_in_shove_zone_jams(self):
        r = self._spot(aud.st_first_in('BTN', 10))
        self.assertEqual(r['spot'], 'open_shove')

    def test_first_in_deep_opens(self):
        r = self._spot(aud.st_first_in('BTN', 30))
        self.assertEqual(r['spot'], 'open_raise')

    # --- fronteira de regime: enfrentando um OPEN (nao all-in) ---
    def test_vs_open_shove_zone_3bet_jams(self):
        r = self._spot(aud.st_vs_open('BB', 'BTN', 12))
        self.assertEqual(r['spot'], '3bet_shove')

    def test_vs_open_deep_flats_or_3bets(self):
        r = self._spot(aud.st_vs_open('BB', 'BTN', 30))
        self.assertEqual(r['spot'], 'vs_open')

    # --- INVARIANTE DE SEGURANCA (dinheiro): enfrentando um ALL-IN, NAO usar a range
    #     de 3bet-JAM (jam com fold equity pagaria largo demais). Tem que ser call-off
    #     por equity (ou o no vs_open_shove), sempre com decisao EXECUTAVEL. ---
    def test_facing_allin_uses_calloff_not_jam_range(self):
        for mode, stage in [('chip_ev', 'mid'), ('icm', 'bubble'), ('pko_icm', 'bubble')]:
            for stk in (12, 20):
                kw = {'bounty_bb': 10.0} if mode in ('pko', 'pko_icm') else {}
                r = self._spot(_facing_allin('BB', 'BTN', stk), mode=mode, stage=stage, **kw)
                self.assertEqual(r.get('status'), 'ADVICE',
                                 '%s %dbb facing all-in abstido' % (mode, stk))
                self.assertIn(r.get('spot'), ('vs_open_shove', 'call_off_vs_open_shove'),
                              '%s %dbb facing all-in roteou para %s (nao pode ser jam-range)'
                              % (mode, stk, r.get('spot')))
                self.assertNotEqual(r.get('spot'), '3bet_shove')

    # --- squeeze 20-25bb usa 3bet_shove (resteal/jam) ---
    def test_squeeze_2025_3bet_jams(self):
        r = self._spot(aud.st_squeeze('SB', 'BTN', 'CO', 22))
        self.assertEqual(r['spot'], '3bet_shove')

    # --- BB iso sobre LIMPERS: executavel via referencia BTN (corrige AQ/AA nao-clicando) ---
    def test_bb_iso_sobre_limpers_executavel(self):
        st = {'positions': {'s0': 'HJ', 's1': 'CO', 's2': 'UTG+1', 's3': 'SB', 'hero': 'BB'},
              'seats': {k: {'stack_bb': 25, 'occupied': True} for k in ('s0', 's1', 's2', 's3', 'hero')},
              'bets': [{'seat': 's0', 'bet_bb': 1.0}, {'seat': 's1', 'bet_bb': 1.0},
                       {'seat': 's2', 'bet_bb': 1.0}, {'seat': 's3', 'bet_bb': 0.5},
                       {'seat': 'hero', 'bet_bb': 1.0}],
              'to_call': {'to_call_bb': None}, 'pot': {'pot_bb': 4.5}}
        aq = self.adv.advise_from_reading(st, ['Ad', 'Qc'], mode='chip_ev', stage='mid')
        self.assertEqual(aq.get('recommended'), 'raise')
        self.assertFalse(any('GAP_APROX' in c for c in (aq.get('caveats') or [])))  # tem nó
        self.assertTrue(any('ISO_REF_BTN' in c for c in (aq.get('caveats') or [])))
        trash = self.adv.advise_from_reading(st, ['7d', '2c'], mode='chip_ev', stage='mid')
        self.assertEqual(trash.get('recommended'), 'check')   # BB foldar grátis -> check

    # --- vs_3bet alcancavel (deep usa o no; curto cai no call-off) ---
    def test_vs_3bet_reachable_deep(self):
        r = self._spot(aud.st_vs_3bet('CO', 'BTN', 25))
        self.assertEqual(r.get('status'), 'ADVICE')
        self.assertIn(r.get('spot'), ('vs_3bet',) )

    # --- LEAK Q7s (Eduardo 03/12): hero DEEP enfrenta 3bet-SHOVE CURTO -> roteia pelo EFETIVO ---
    def test_vs_3bet_shove_curto_hero_deep_folda_lixo_via_calloff(self):
        # hero HJ 35bb enfrenta 3bet-SHOVE de 15bb do CO. O stack PROFUNDO do hero levava ao nó flat
        # DEEP (bucket 40) -> flatava Q7s (call deficitário). O fix roteia o facing-shove pela
        # profundidade EFETIVA do shove (~15bb) -> call_off_vs_3bet_shove por EQUITY: lixo FOLDA,
        # premium PAGA. (node vivo era pko|mid|40|vs_3bet REC=CALL.) Detecção via prompt (só call/fold).
        st = aud._table('HJ', 35, 'iguais', [('CO', 35)])
        st['seats']['CO']['stack_bb'] = 0.3        # 3bettor all-in: nada atrás
        st['seats']['hero']['stack_bb'] = 35.0
        st['bets'] = [{'seat': 'hero', 'bet_bb': 2.3}, {'seat': 'CO', 'bet_bb': 15.0}]
        st['to_call'] = {'to_call_bb': 13.0}
        st['pot'] = {'pot_bb': 18.0}
        st['legal_actions'] = ['call', 'fold']     # vilão all-in -> sem 'raise'
        q7s = self.adv.advise_from_reading(st, ['Qs', '7s'], mode='pko', stage='mid')
        self.assertEqual(q7s.get('spot'), 'call_off_vs_3bet_shove', q7s)
        self.assertEqual(q7s.get('recommended'), 'fold', q7s)   # lixo deficitário NÃO paga o shove
        aa = self.adv.advise_from_reading(st, ['Ad', 'Ac'], mode='pko', stage='mid')
        self.assertEqual(aa.get('recommended'), 'call', aa)     # premium paga o call-off

    # --- GAP #5 do EFETIVO (Eduardo 03/12): blind war BB FUNDO vs SB-limp CURTO usa o EFETIVO ---
    def test_blind_war_bb_deep_vs_sb_limp_curto_usa_efetivo(self):
        # BB FUNDO (35bb) vs SB que limpou CURTO (6bb): a decisão é de 6bb (regime SHORT/push), não o
        # blind war DEEP (check/iso). Antes o regime era pelo stack do BB (35) -> K7o CHECAVA. Fix: o
        # regime + a range vêm da profundidade EFETIVA min(BB, limper) -> espelha o short-vs-short.
        def _bw(sb_stack, bb_stack):
            return {'positions': {'s_sb': 'SB', 'hero': 'BB'},
                    'seats': {'s_sb': {'stack_bb': sb_stack, 'occupied': True},
                              'hero': {'stack_bb': bb_stack, 'occupied': True}},
                    'bets': [{'seat': 's_sb', 'bet_bb': 1.0}, {'seat': 'hero', 'bet_bb': 1.0}],
                    'to_call': {'to_call_bb': 0.0}, 'pot': {'pot_bb': 2.0},
                    'legal_actions': ['check', 'raise']}
        c = dict(mode='chip_ev', stage='mid')
        k7_eff = self.adv.advise_from_reading(_bw(6.0, 35.0), ['Ks', '7d'], **c)    # BB fundo vs SB curto
        k7_short = self.adv.advise_from_reading(_bw(6.0, 6.0), ['Ks', '7d'], **c)   # ambos curtos (ref)
        k7_deep = self.adv.advise_from_reading(_bw(35.0, 35.0), ['Ks', '7d'], **c)  # ambos fundos (ref)
        self.assertEqual(k7_eff.get('recommended'), k7_short.get('recommended'), (k7_eff, k7_short))
        self.assertEqual(k7_eff.get('recommended'), 'raise', k7_eff)    # push short, NÃO o check deep
        self.assertEqual(k7_deep.get('recommended'), 'check', k7_deep)  # blind war DEEP preservado

    # --- GAP #4 do EFETIVO (Eduardo 03/12): hero FUNDO vs opener CURTO decide pela zona de jam EFETIVA ---
    def test_vs_open_hero_deep_vs_opener_curto_jama_pelo_efetivo(self):
        # hero FUNDO (35bb) vs opener CURTO (12bb), SÓ os 2 ativos (efetivo 12) -> range de 3bet-JAM do
        # EFETIVO, não flat/3bet deep (SPR mínimo, sizing torto). Com um jogador FUNDO ativo atrás, o
        # max(vilões) mantém DEEP -> NÃO jama (proteção 24/11). Estados REALISTAS (foldados fora de seats).
        def _vo(co_stk, hero_stk, cards, behind=None):
            st = {'positions': {'s_co': 'CO', 'hero': 'BB'},
                  'seats': {'s_co': {'stack_bb': co_stk, 'occupied': True},
                            'hero': {'stack_bb': hero_stk, 'occupied': True}},
                  'bets': [{'seat': 's_co', 'bet_bb': 2.3}, {'seat': 'hero', 'bet_bb': 1.0}],
                  'to_call': {'to_call_bb': 1.3}, 'pot': {'pot_bb': 3.8},
                  'legal_actions': ['call', 'raise', 'fold']}
            if behind is not None:                       # um jogador ATIVO atrás com stack `behind`
                st['positions']['s_sb'] = 'SB'
                st['seats']['s_sb'] = {'stack_bb': behind, 'occupied': True}
                st['bets'].append({'seat': 's_sb', 'bet_bb': 0.5})
            return self.adv.advise_from_reading(st, cards, mode='chip_ev', stage='mid')
        jam = _vo(12, 35, ['9h', '9d'])                  # HU efetivo curto -> JAM pela range do efetivo
        self.assertEqual(jam.get('spot'), '3bet_shove', jam)
        self.assertEqual(jam.get('recommended'), 'all_in', jam)
        prot = _vo(12, 35, ['9h', '9d'], behind=40.0)    # FUNDO atrás -> proteção: NÃO jama
        self.assertEqual(prot.get('spot'), 'vs_open', prot)
        self.assertNotEqual(prot.get('recommended'), 'all_in', prot)

    # --- FALLBACK DE SPREAD (fecha os 63 gaps vs_3bet pko_icm/curtos_fim @40bb, 20/11):
    #     sem no no spread especifico, reusa o 'iguais' do MESMO modo/stage/bucket como
    #     REFERENCIA executavel (node_id setado). So p/ spots nao-shove. ---
    def test_spread_fallback_vs_3bet_executavel(self):
        deep = r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json'
        if not os.path.exists(deep):
            self.skipTest('pack deep ausente')
        adv = PreflopAdvisor.from_files(PACK, deep)   # Henrique AO VIVO usa os dois
        st = aud.st_vs_3bet('BTN', 'SB', 40, 'curtos_fim')
        r = adv.advise_from_reading(st, ['Ad', 'Ac'], mode='pko_icm', stage='bubble',
                                    bounty_bb=10.0)
        self.assertEqual(r.get('status'), 'ADVICE')
        self.assertTrue(r.get('node_id'))                                   # tem NO -> executavel
        self.assertFalse(r.get('validated'))                                # mas e aproximacao
        self.assertTrue(any('SPREAD_REF_IGUAIS' in c for c in (r.get('caveats') or [])))


class FacingAllInRobusto(unittest.TestCase):
    """Detecção de facing-all-in que NÃO depende de ler o stack do abridor (que falhou ao
    vivo e fez o KK vs 3bet-shove virar four_bet). Unit test — não precisa do pack."""

    def test_shove_pelo_stack_do_hero(self):
        from preflop_advisor import _opener_is_shove
        # BTN aposta 127.5bb; stack ATRÁS do BTN lido GRANDE (50bb, não ~0) -> check antigo falha.
        # Hero tem 100bb -> não dá p/ raisar (127.5 >= 100) -> facing-all-in via stack do hero.
        st = {'positions': {'s_btn': 'BTN', 'hero': 'LJ'},
              'seats': {'s_btn': {'stack_bb': 50.0}, 'hero': {'stack_bb': 100.0}}}
        self.assertTrue(_opener_is_shove(st, 'BTN', 127.5))

    def test_3bet_normal_nao_e_shove(self):
        from preflop_advisor import _opener_is_shove
        # 3bet normal de 11bb com hero 100bb e BTN com stack atrás -> NÃO é shove.
        st = {'positions': {'s_btn': 'BTN', 'hero': 'LJ'},
              'seats': {'s_btn': {'stack_bb': 89.0}, 'hero': {'stack_bb': 100.0}}}
        self.assertFalse(_opener_is_shove(st, 'BTN', 11.0))

    def test_stack_do_abridor_zero_ainda_detecta(self):
        from preflop_advisor import _opener_is_shove
        # comportamento original preservado: stack atrás do abridor ~0 -> shove.
        st = {'positions': {'s_btn': 'BTN', 'hero': 'LJ'},
              'seats': {'s_btn': {'stack_bb': 0.3}, 'hero': {'stack_bb': 100.0}}}
        self.assertTrue(_opener_is_shove(st, 'BTN', 12.0))

    def test_facing_shove_detectado_pelo_prompt_sem_raise(self):
        from preflop_advisor import _opener_is_shove
        # BUG Q7s (Eduardo 03/12): 3bet-SHOVE de 15bb, hero DEEP (35bb), stack atrás do 3bettor NÃO
        # lido -> todas as guardas hero-side (0.5/0.6*stack do hero=35) falham (13 < 0.6*35=21; 15 < 35).
        # Mas o PROMPT só oferece call/fold (sem 'raise') = vilão all-in -> detecta shove -> call-off
        # folda o lixo (Q7s), em vez de flatar o shove com a range de defesa deep.
        st = {'positions': {'s_co': 'CO', 'hero': 'HJ'},
              'seats': {'s_co': {'stack_bb': None}, 'hero': {'stack_bb': 35.0}},
              'to_call': {'to_call_bb': 13.0}, 'legal_actions': ['call', 'fold']}
        self.assertTrue(_opener_is_shove(st, 'CO', 15.0))

    def test_prompt_com_raise_nao_e_shove(self):
        from preflop_advisor import _opener_is_shove
        # 3bet NORMAL: o prompt oferece 'raise' (4bet) = vilão TEM fichas atrás -> NÃO é shove (flat
        # normal preservado). O sinal do prompt NÃO pode disparar aqui.
        st = {'positions': {'s_co': 'CO', 'hero': 'HJ'},
              'seats': {'s_co': {'stack_bb': 89.0}, 'hero': {'stack_bb': 100.0}},
              'to_call': {'to_call_bb': 6.0}, 'legal_actions': ['call', 'fold', 'raise']}
        self.assertFalse(_opener_is_shove(st, 'CO', 8.0))


class DeriveToCall(unittest.TestCase):
    """to_call=None do OCR -> deriva dos bets (evita o 0.0 enganoso facing-a-bet)."""

    def test_facing_raise_deriva(self):
        from preflop_advisor import PreflopAdvisor
        st = {'bets': [{'seat': 's0', 'bet_bb': 9.0}, {'seat': 'hero', 'bet_bb': 1.0}],
              'to_call': {'to_call_bb': None}}
        out = PreflopAdvisor._derive_to_call(st)
        self.assertEqual(out['to_call']['to_call_bb'], 8.0)
        self.assertTrue(out['to_call']['derived'])

    def test_limped_deriva_zero(self):
        from preflop_advisor import PreflopAdvisor
        st = {'bets': [{'seat': 's0', 'bet_bb': 1.0}, {'seat': 'hero', 'bet_bb': 1.0}],
              'to_call': {'to_call_bb': None}}
        self.assertEqual(PreflopAdvisor._derive_to_call(st)['to_call']['to_call_bb'], 0.0)

    def test_leitura_real_intocada(self):
        from preflop_advisor import PreflopAdvisor
        st = {'bets': [{'seat': 's0', 'bet_bb': 9.0}], 'to_call': {'to_call_bb': 8.0}}
        out = PreflopAdvisor._derive_to_call(st)
        self.assertEqual(out['to_call']['to_call_bb'], 8.0)
        self.assertNotIn('derived', out['to_call'])


if __name__ == '__main__':
    unittest.main()
