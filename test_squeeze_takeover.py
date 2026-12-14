"""TAKEOVER do piloto squeeze (Despacho D3) — flags/precedência, PROVA DE REPLAY
(OFF/shadow ⇒ final==base em 100%), amostragem armada, fallback total em toda borda,
fail-closed CONTADO, e log base×final. Env sempre explícito (não depende do ambiente).

Porta §7 (decisão Camille 14/12): homologação é ARTEFATO AUDITÁVEL VERSIONADO
(`takeover_homolog.json`), NÃO env var — aqui injetada por arquivos temporários."""
import copy
import json
import os
import shutil
import tempfile
import unittest

import squeeze_shadow as ss
import squeeze_takeover as tk
import squeeze_takeover_audit as tka


def _write_homolog(path, homologado):
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump({'familias': {'squeeze': {'homologado': homologado, 'data': None,
                   'por': 'teste', 'evidencia': None, 'nota': ''}}}, fh)


def setUpModule():
    global _TMP, HOMOLOG_OK, HOMOLOG_NO, HOMOLOG_MISSING
    _TMP = tempfile.mkdtemp(prefix='tk_homolog_')
    HOMOLOG_OK = os.path.join(_TMP, 'ok.json')        # squeeze homologado:true
    HOMOLOG_NO = os.path.join(_TMP, 'no.json')        # squeeze homologado:false
    HOMOLOG_MISSING = os.path.join(_TMP, 'nope.json')  # nunca criado (arquivo ausente)
    _write_homolog(HOMOLOG_OK, True)
    _write_homolog(HOMOLOG_NO, False)


def tearDownModule():
    shutil.rmtree(_TMP, ignore_errors=True)


def _advice(**over):
    base = dict(status='ADVICE', recommended='three_bet', validated=True, node_id='n1',
                mix=[dict(action='three_bet', frequency=0.6),
                     dict(action='call', frequency=0.1),
                     dict(action='fold', frequency=0.3)],
                caveats=['SQUEEZE_VALOR_PURO'])
    base.update(over)
    return base


def _table(stack=40.0, hero_pos='BTN'):
    return dict(positions={'hero': hero_pos, 's1': 'CO', 's2': 'SB'},
                seats={'hero': {'stack_bb': stack}},
                to_call={'to_call_bb': 3.0}, pot={'pot_bb': 7.0})


SQ = dict(spot='vs_open', opener='CO', callers=1)
# Arme = env (runtime). Homologação = arquivo (passado via homolog_path nos helpers).
ARMADO = {'NVT_TAKEOVER_SQUEEZE': 'armed'}


def _ap(r, *, env, spot=SQ, table=None, cards='AsKs', homolog_path=None, **kw):
    """apply() isolado: env explícito, SEM gravar log (log=False), sobre cópia de r.
    homolog_path default = registro HOMOLOGADO (p/ exercitar o caminho armado)."""
    return tk.apply(copy.deepcopy(r) if isinstance(r, dict) else r, spot=spot,
                    table_state=table or _table(), hero_cards=cards, env=env, log=False,
                    homolog_path=homolog_path or HOMOLOG_OK, **kw)


# ----- corpus de spots variados p/ o replay -----
def _corpus():
    out = []
    recs = ['three_bet', 'call', 'fold']
    for i, cards in enumerate(['AsKs', 'QdQc', '7h7s', 'Ac2c', 'KhQh', 'Js Ts', '9d8d']):
        for stack in (20.0, 25.0, 40.0, 60.0, 100.0):
            r = _advice(recommended=recs[(i + int(stack)) % 3],
                        mix=[dict(action='three_bet', frequency=0.5),
                             dict(action='call', frequency=0.2),
                             dict(action='fold', frequency=0.3)])
            out.append((r, _table(stack=stack, hero_pos=['BTN', 'SB', 'BB'][i % 3]), cards))
    return out


class FlagTests(unittest.TestCase):
    def test_off_default(self):
        self.assertEqual(tk.flag_state({}), 'off')

    def test_shadow_state(self):
        self.assertEqual(tk.flag_state({'NVT_TAKEOVER_SQUEEZE': 'shadow'}), 'shadow')

    def test_armed_state(self):
        self.assertEqual(tk.flag_state({'NVT_TAKEOVER_SQUEEZE': 'armed'}), 'armed')
        self.assertEqual(tk.flag_state({'NVT_TAKEOVER_SQUEEZE': 'on'}), 'armed')

    def test_homolog_file_gate(self):
        # porta §7 lê ARQUIVO versionado, não env:
        self.assertFalse(tk.is_homologated('squeeze', HOMOLOG_MISSING))   # arquivo ausente
        self.assertFalse(tk.is_homologated('squeeze', HOMOLOG_NO))        # homologado:false
        self.assertTrue(tk.is_homologated('squeeze', HOMOLOG_OK))         # homologado:true
        self.assertFalse(tk.is_homologated('outra', HOMOLOG_OK))          # família ausente
        # o registro VERSIONADO commitado NASCE com squeeze NÃO homologado:
        self.assertFalse(tk.is_homologated('squeeze', tk.DEFAULT_HOMOLOG))

    def test_kill_default_false(self):
        self.assertFalse(tk.kill_active({}))
        self.assertTrue(tk.kill_active({'NVT_TAKEOVER_KILL': '1'}))


class ReplayInvarianceTests(unittest.TestCase):
    """O CORAÇÃO do D3: instalado mas OFF/shadow ⇒ decisão viva IDÊNTICA (final==base 100%).
    Default OFF + registro commitado (squeeze NÃO homologado) ⇒ takeover inerte."""

    def test_off_final_equals_base_100pct(self):
        n = taken = 0
        for r, t, c in _corpus():
            base = r['recommended']
            out = _ap(r, env={}, table=t, cards=c)                 # OFF (default)
            rec = tk.decide(r, spot=SQ, table_state=t, hero_cards=c, env={})
            self.assertEqual(out['recommended'], base)             # recommended intacto
            self.assertEqual(rec['final'], rec['base'])            # final==base
            self.assertFalse(rec['tomou_controle'])
            n += 1
            taken += int(rec['tomou_controle'])
        self.assertTrue(n >= 30)
        self.assertEqual(taken, 0)                                 # 0% de takeover em OFF

    def test_shadow_final_equals_base_100pct(self):
        env = {'NVT_TAKEOVER_SQUEEZE': 'shadow'}
        for r, t, c in _corpus():
            base = r['recommended']
            out = _ap(r, env=env, table=t, cards=c)
            self.assertEqual(out['recommended'], base)
            rec = tk.decide(r, spot=SQ, table_state=t, hero_cards=c, env=env)
            self.assertEqual(rec['final'], rec['base'])
            self.assertFalse(rec['tomou_controle'])

    def test_armed_but_committed_registry_not_homologated_is_inert(self):
        """Mesmo ARMED, o registro VERSIONADO commitado (squeeze false) ⇒ final==base."""
        for r, t, c in _corpus():
            base = r['recommended']
            rec = tk.decide(r, spot=SQ, table_state=t, hero_cards=c, env=ARMADO,
                            homolog_path=tk.DEFAULT_HOMOLOG)
            self.assertFalse(rec['tomou_controle'])
            self.assertEqual(rec['motivo_fallback'], 'nao_homologado')
            self.assertEqual(rec['final'], base)

    def test_off_does_not_mutate_mix_or_caveats(self):
        r = _advice()
        snap = copy.deepcopy(r)
        _ap(r, env={})
        self.assertEqual(r, snap)   # nem recommended, nem mix, nem caveats (cópia interna)


class ArmedTakeoverTests(unittest.TestCase):
    def test_armed_homolog_takes_control_and_matches_shadow_sample(self):
        r = _advice()
        t = _table()
        rec = tk.decide(r, spot=SQ, table_state=t, hero_cards='AsKs', env=ARMADO,
                        homolog_path=HOMOLOG_OK)
        self.assertTrue(rec['tomou_controle'])
        # final casa com a amostra da SOMBRA (mesma semente por spot)
        seed = ss._spot_seed(hero_cards='AsKs', hero_pos='BTN', stack_bb=40.0, spot=SQ)
        self.assertEqual(rec['final'], ss.sample_action(r['mix'], seed))
        self.assertIn(rec['final'], {'three_bet', 'call', 'fold'})

    def test_armed_mutates_recommended_and_marks_caveat(self):
        r = _advice()
        out = _ap(r, env=ARMADO)   # homolog_path default = HOMOLOG_OK
        seed = ss._spot_seed(hero_cards='AsKs', hero_pos='BTN', stack_bb=40.0, spot=SQ)
        self.assertEqual(out['recommended'], ss.sample_action(_advice()['mix'], seed))
        self.assertIn('TAKEOVER_SQUEEZE_ARMADO', out['caveats'])

    def test_sampling_is_stable_per_spot(self):
        r1, r2 = _advice(), _advice()
        a = tk.decide(r1, spot=SQ, table_state=_table(), hero_cards='AsKs', env=ARMADO,
                      homolog_path=HOMOLOG_OK)
        b = tk.decide(r2, spot=SQ, table_state=_table(), hero_cards='AsKs', env=ARMADO,
                      homolog_path=HOMOLOG_OK)
        self.assertEqual(a['final'], b['final'])   # reusa a semente -> não oscila


class FallbackTests(unittest.TestCase):
    def _mot(self, r, env, homolog_path=None, **kw):
        return tk.decide(r, spot=kw.pop('spot', SQ), table_state=_table(),
                         hero_cards='AsKs', env=env,
                         homolog_path=homolog_path or HOMOLOG_OK, **kw)

    def test_armed_without_homolog_rejected_to_shadow(self):
        r = _advice()
        rec = self._mot(r, ARMADO, homolog_path=HOMOLOG_NO)   # registro homologado:false
        self.assertFalse(rec['tomou_controle'])
        self.assertEqual(rec['motivo_fallback'], 'nao_homologado')
        self.assertEqual(rec['final'], rec['base'])
        out = _ap(r, env=ARMADO, homolog_path=HOMOLOG_NO)
        self.assertIn('TAKEOVER_NAO_HOMOLOGADO', out['caveats'])
        self.assertEqual(out['recommended'], 'three_bet')       # base intacta

    def test_armed_missing_registry_rejected(self):
        rec = self._mot(_advice(), ARMADO, homolog_path=HOMOLOG_MISSING)  # arquivo ausente
        self.assertEqual(rec['motivo_fallback'], 'nao_homologado')
        self.assertEqual(rec['final'], rec['base'])

    def test_kill_overrides_armed(self):
        env = dict(ARMADO); env['NVT_TAKEOVER_KILL'] = '1'
        rec = self._mot(_advice(), env)   # homologado, mas kill vem antes
        self.assertEqual(rec['motivo_fallback'], 'kill_switch')
        self.assertFalse(rec['tomou_controle'])
        self.assertEqual(rec['final'], rec['base'])

    def test_non_squeeze_spot_fallback(self):
        rec = self._mot(_advice(), ARMADO, spot=dict(spot='vs_open', opener='CO', callers=0))
        self.assertEqual(rec['motivo_fallback'], 'spot_nao_squeeze')
        self.assertEqual(rec['final'], rec['base'])

    def test_non_advice_fallback(self):
        rec = self._mot(_advice(status='ABSTAIN', recommended=None), ARMADO)
        self.assertTrue(rec['motivo_fallback'].startswith('status_'))
        self.assertEqual(rec['final'], rec['base'])

    def test_empty_mix_fallback_keeps_base(self):
        r = _advice(mix=[])
        rec = self._mot(r, ARMADO)
        self.assertEqual(rec['motivo_fallback'], 'mix_nao_amostravel')
        self.assertEqual(rec['final'], rec['base'])        # final == base == 'three_bet'
        self.assertEqual(rec['final'], 'three_bet')
        out = _ap(r, env=ARMADO)
        self.assertEqual(out['recommended'], 'three_bet')  # base intacta

    def test_sampled_out_of_family_fallback(self):
        orig = ss.sample_action
        ss.sample_action = lambda mix, seed: 'ALIEN_ACTION'
        try:
            rec = self._mot(_advice(), ARMADO)
        finally:
            ss.sample_action = orig
        self.assertEqual(rec['motivo_fallback'], 'amostra_fora_familia')
        self.assertEqual(rec['final'], rec['base'])


class FailClosedTests(unittest.TestCase):
    def test_exception_is_swallowed_counted_and_falls_back(self):
        tk.reset_exception_count()
        orig = ss.sample_action
        ss.sample_action = lambda mix, seed: (_ for _ in ()).throw(RuntimeError('boom'))
        r = _advice()
        try:
            out = tk.apply(r, spot=SQ, table_state=_table(), hero_cards='AsKs',
                           env=ARMADO, log=False, homolog_path=HOMOLOG_OK)
        finally:
            ss.sample_action = orig
        self.assertEqual(out['recommended'], 'three_bet')   # base: fail-closed
        self.assertEqual(tk.exception_count(), 1)

    def test_never_raises_on_garbage(self):
        self.assertIsNone(tk.apply(None, spot=SQ, env={}, log=False))
        self.assertEqual(tk.apply('x', spot=SQ, env={}, log=False), 'x')
        self.assertIsNotNone(tk.apply(_advice(), spot=None, env=ARMADO, log=False,
                                      homolog_path=HOMOLOG_OK))


class LogAndAuditTests(unittest.TestCase):
    def test_log_base_final_and_audit_zero_surpresa(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'tk.jsonl')
            # mistura: armados+homologados (takeover) + um não-homologado (fallback)
            for r, t, c in _corpus():
                tk.apply(copy.deepcopy(r), spot=SQ, table_state=t, hero_cards=c,
                         env=ARMADO, path=p, homolog_path=HOMOLOG_OK)
            tk.apply(_advice(), spot=SQ, table_state=_table(), hero_cards='AsKs',
                     env=ARMADO, path=p, homolog_path=HOMOLOG_NO)   # nao_homologado
            rows = tk.load_records(p)
            self.assertTrue(all('base' in x and 'final' in x and 'tomou_controle' in x
                                and x.get('familia') == 'squeeze' for x in rows))
            a = tka.audit(p)
            self.assertEqual(a['n'], len(rows))
            self.assertTrue(a['tomou_controle'] >= 1)
            self.assertTrue(a['zero_surpresa'])                  # nenhuma final fora de {base,política}
            self.assertIn('nao_homologado', a['fallbacks'])


if __name__ == '__main__':
    unittest.main()
