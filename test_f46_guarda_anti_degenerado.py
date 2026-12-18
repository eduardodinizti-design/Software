"""F46 — guarda anti-degenerado (trava de execução / sanidade sobre a mix).

Prova (F44): 49 nós `3bet_shove`/`open_shove` do pack vivo têm `all_in=1.0` em TODAS as 169
classes (fold=0 em tudo) = jam ANY-TWO, incl. lixo absoluto (72o/32o). Um 3bet-jam de 74o CLICOU
ao vivo (PKO, 15bb, BB vs SB). Nenhum gate barra a mix crua: `advise()` devolve `recommended='all_in'`
para qualquer mão.

CRITÉRIO (preflop_advisor.advise, Opção A): nó DEGENERADO = ação `all_in` com freq>=0.99 em TODAS
as 169 classes, num spot de shove (NASH_SHADOW_SPOTS) VALIDADO servido DIRETO (sem borrow/sombra/
ref-spread) e ACIMA da zona de push/fold puro (bucket > 12bb). Marca `degenerate_jam=True` (NÃO
altera o nó: vai pra régua). GUARDA (suprema_act.plan_action): `degenerate_jam` -> ABSTAIN (fallback
SEM CLIQUE) até a adjudicação.

ARMADILHA EVITADA: o push/fold curto Nash (<=12bb, ex.: SB open-jam 8-12bb ≈Nash) TAMBÉM é quase
any-two -> o gate de stack (>12bb) o PRESERVA (não vem com o flag -> jama normal).

Testes nos DOIS sentidos + regressão. Dos 49 nós da F44: a guarda pega 46 (15/20/25bb) e PRESERVA
3 (SB open_shove 8/10/12bb ≈Nash) — por design.
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import preflop_advisor as PA
from preflop_advisor import PreflopAdvisor
from suprema_state import SupremaTable
import suprema_act as A


# --- 169 hands (ordem canônica qualquer; os tokens é que importam) -----------
def _hands169():
    ranks = 'AKQJT98765432'
    out = []
    for i, hi in enumerate(ranks):
        for j, lo in enumerate(ranks):
            if i == j:
                out.append(hi + lo)              # par
            elif i < j:
                out.append(hi + lo + 's')         # suited
            else:
                out.append(lo + hi + 'o')         # offsuit (carta alta primeiro)
    assert len(out) == 169 and len(set(out)) == 169, len(out)
    return out


HANDS = _hands169()


def _node(*, stack, spot, hero, vs, allin_freq, fold_freq=None, validated=True,
          mode='pko', fmt='pko', stage='mid', players=9, spread=None, nid=None):
    if fold_freq is None:
        fold_freq = [1.0 - x for x in allin_freq]
    return {
        'id': nid or '%s|%s|%d|%s|%s|%s|-' % (mode, stage, stack, spot, hero, (vs[0] if vs else '')),
        'context': {'mode': mode, 'format': fmt, 'stage': stage, 'players': players, 'stack': stack},
        'spot': spot, 'hero': hero, 'vs': list(vs), 'spread': spread,
        'actions': ['all_in', 'fold'],
        'freq': {'all_in': list(allin_freq), 'fold': list(fold_freq)},
        'ev': {}, 'evUnit': 'pct', 'validated': validated, 'outOfRange': [],
        'source': {'id': mode, 'label': 'synthetic', 'version': 'test'},
    }


def _advisor(nodes):
    pack = {'format': 'nvt-range-export', 'version': 1, 'hands': HANDS, 'nodes': nodes}
    return PreflopAdvisor(pack, strict=True)


FULL = [1.0] * 169                       # all_in=1.0 em 169/169 (degenerado)


# ===========================================================================
# PARTE (1) — DETECÇÃO no advisor: nos DOIS sentidos
# ===========================================================================

def test_degenerado_15bb_3betshove_marca_flag():
    """O caso vivo-provado (F44): pko 15bb 3bet_shove BB vs SB, all_in 169/169 -> degenerate_jam=True.
    O nó NÃO é alterado: recommended segue 'all_in' (vai pra régua); só o flag de bloqueio é posto."""
    adv = _advisor([_node(stack=15, spot='3bet_shove', hero='BB', vs=['SB'], allin_freq=FULL)])
    for cards in (['7d', '2c'], ['3h', '2s'], ['Ah', 'Ad']):   # lixo e premium: todos marcados
        r = adv.advise(hero_cards=cards, hero_position='BB', stack_bb=15, mode='pko',
                       stage='mid', players=9, spot='3bet_shove', vs=('SB',))
        assert r['status'] == 'ADVICE', (cards, r.get('status'))
        assert r.get('degenerate_jam') is True, cards
        assert r['recommended'] == 'all_in', cards     # nó intacto
        assert any('DEGENERATE_JAM_ANY_TWO_169' in c for c in r.get('caveats', [])), cards


def test_degenerado_25bb_tambem_marca():
    """Degenerado no topo da faixa (25bb) também é pego (bucket > 12bb)."""
    adv = _advisor([_node(stack=25, spot='3bet_shove', hero='SB', vs=['CO'], allin_freq=FULL)])
    r = adv.advise(hero_cards=['9d', '4c'], hero_position='SB', stack_bb=25, mode='pko',
                   stage='mid', players=9, spot='3bet_shove', vs=('CO',))
    assert r.get('degenerate_jam') is True


def test_open_shove_degenerado_15bb_marca():
    """open_shove degenerado a 15bb (ex.: BTN 15bb da F44) -> marcado."""
    adv = _advisor([_node(stack=15, spot='open_shove', hero='BTN', vs=[], allin_freq=FULL)])
    r = adv.advise(hero_cards=['8d', '3c'], hero_position='BTN', stack_bb=15, mode='pko',
                   stage='mid', players=9, spot='open_shove', vs=())
    assert r.get('degenerate_jam') is True


# --- sentido oposto: o que NÃO pode ser marcado (preservar o legítimo) -------

def test_pushfold_curto_nash_10bb_NAO_marcado():
    """ARMADILHA: SB open-jam 10bb any-two ≈ Nash (legítimo). bucket=10 <= 12 -> NÃO marcado."""
    adv = _advisor([_node(stack=10, spot='open_shove', hero='SB', vs=[], allin_freq=FULL)])
    r = adv.advise(hero_cards=['7d', '2c'], hero_position='SB', stack_bb=10, mode='pko',
                   stage='mid', players=9, spot='open_shove', vs=())
    assert r['status'] == 'ADVICE'
    assert r['recommended'] == 'all_in'                 # jama normal
    assert not r.get('degenerate_jam')                  # mas NÃO bloqueado


def test_pushfold_curto_nash_12bb_NAO_marcado():
    """Fronteira: 12bb (==PUSHFOLD_MAX_BB) ainda é zona de push/fold -> preservado."""
    adv = _advisor([_node(stack=12, spot='open_shove', hero='SB', vs=[], allin_freq=FULL)])
    r = adv.advise(hero_cards=['7d', '2c'], hero_position='SB', stack_bb=12, mode='pko',
                   stage='mid', players=9, spot='open_shove', vs=())
    assert not r.get('degenerate_jam')


def test_jam_largo_mas_nao_169_NAO_marcado():
    """15bb que jama 168/169 (folda 1 classe) NÃO é 'any-two' estrito -> NÃO marcado (critério 169/169)."""
    af = [1.0] * 169
    af[167] = 0.0                                        # uma classe (32o) folda
    adv = _advisor([_node(stack=15, spot='3bet_shove', hero='BB', vs=['SB'], allin_freq=af)])
    r = adv.advise(hero_cards=['Ad', 'Kd'], hero_position='BB', stack_bb=15, mode='pko',
                   stage='mid', players=9, spot='3bet_shove', vs=('SB',))
    assert not r.get('degenerate_jam')


def test_cru_nao_validado_AGORA_marcado():
    """F46.1: nó degenerado servido DIRETO porém com validated=False (cru não-validado) AGORA é
    marcado. ANTES (F46) a guarda exigia `validated` e deixava passar; a F46.1 removeu essa
    exigência — o jam-ATC é spew independente de QUEM serviu o nó. Caminho residual 3/3: cru."""
    adv = _advisor([_node(stack=15, spot='3bet_shove', hero='BB', vs=['SB'],
                          allin_freq=FULL, validated=False)])
    r = adv.advise(hero_cards=['7d', '2c'], hero_position='BB', stack_bb=15, mode='pko',
                   stage='mid', players=9, spot='3bet_shove', vs=('SB',))
    assert r['status'] == 'ADVICE', r.get('status')
    assert r.get('validated') is False, r.get('validated')       # servido cru (raw_validated=False)
    assert r.get('stack_borrowed_from') is None                  # NÃO é borrow
    assert r.get('degenerate_jam') is True, 'F46.1: cru não-validado deve marcar'
    assert r['recommended'] == 'all_in'                          # nó intacto
    assert any('DEGENERATE_JAM_ANY_TWO_169' in c for c in r.get('caveats', []))


# ===========================================================================
# F46.1 — CAMINHOS RESIDUAIS: a guarda vale em QUALQUER rota de serviço do nó
# ===========================================================================

def test_residual_borrow_de_stack_marcado():
    """Caminho residual 1/3: BORROW de stack. O nó degenerado NÃO existe no bucket pedido (15bb)
    mas EXISTE validado num bucket vizinho (25bb) -> `_nearest_stack_node` empresta -> validated=False
    (borrowed_from setado). O bucket servido segue 15 (>12) -> AGORA marcado (F46.1)."""
    adv = _advisor([_node(stack=25, spot='open_shove', hero='SB', vs=[], allin_freq=FULL,
                          validated=True)])   # só o nó de 25bb existe (validado)
    r = adv.advise(hero_cards=['7d', '2c'], hero_position='SB', stack_bb=15, mode='pko',
                   stage='mid', players=9, spot='open_shove', vs=())
    assert r['status'] == 'ADVICE', r.get('status')
    assert r.get('stack_borrowed_from') == 25, r.get('stack_borrowed_from')   # veio por BORROW
    assert r.get('validated') is False                           # borrow nunca auto-executa
    assert r.get('stack_bucket') == 15                           # bucket pedido, > 12
    assert r.get('degenerate_jam') is True, 'F46.1: borrow degenerado deve marcar'
    assert r['recommended'] == 'all_in'


def test_residual_sombra_nash_marcado():
    """Caminho residual 2/3: SOMBRA NASH (validated=False). Sem nó no contexto pko exato nem borrow
    no mesmo modo/format, a camada Nash sombra reusa a tabela chip_ev vizinha como REFERÊNCIA
    (NASH_SHADOW_CHIP_EV_REF). nash_shadow setado -> validated=False -> AGORA marcado (F46.1).
    Sem EV no nó -> o ICM-tightening é no-op e recommended segue all_in."""
    adv = _advisor([_node(stack=15, spot='open_shove', hero='SB', vs=[], allin_freq=FULL,
                          validated=True, mode='chip_ev', fmt='regular', stage='mid')])
    r = adv.advise(hero_cards=['7d', '2c'], hero_position='SB', stack_bb=15, mode='pko',
                   stage='mid', players=9, spot='open_shove', vs=())
    assert r['status'] == 'ADVICE', r.get('status')
    assert r.get('validated') is False                          # sombra nunca auto-executa
    assert r.get('stack_borrowed_from') is None                 # NÃO é borrow -> é sombra
    assert any('NASH_SHADOW' in c for c in r.get('caveats', [])), r.get('caveats')
    assert r.get('stack_bucket') == 15
    assert r.get('degenerate_jam') is True, 'F46.1: sombra Nash degenerada deve marcar'
    assert r['recommended'] == 'all_in'


def test_residual_sombra_nash_curto_12bb_NAO_marcado():
    """Fronteira dos residuais: a sombra Nash a 12bb (push/fold puro ≈ Nash) segue PRESERVADA
    mesmo com a guarda valendo em qualquer rota — o gate bucket>12 vale em TODOS os caminhos."""
    adv = _advisor([_node(stack=12, spot='open_shove', hero='SB', vs=[], allin_freq=FULL,
                          validated=True, mode='chip_ev', fmt='regular', stage='mid')])
    r = adv.advise(hero_cards=['7d', '2c'], hero_position='SB', stack_bb=12, mode='pko',
                   stage='mid', players=9, spot='open_shove', vs=())
    assert r.get('validated') is False
    assert any('NASH_SHADOW' in c for c in r.get('caveats', [])), r.get('caveats')
    assert not r.get('degenerate_jam'), 'sombra curta (<=12bb) NÃO pode marcar'
    assert r['recommended'] == 'all_in'


# ===========================================================================
# PARTE (2) — GUARDA na execução (suprema_act.plan_action): flag -> ABSTAIN
# ===========================================================================

def _table(gamer_prompt, bb_chips=500):
    t = SupremaTable(bb_chips=bb_chips)
    t.feed_json({"event": "prompt", "data": {"gamer_prompt": gamer_prompt}})
    return t


# cenário da linha viva do 74o: botão All-in LEGAL e disponível (o caminho que clicou)
FACING_OPEN = {"fold": True, "call": 5000, "raise": "range,10000,100000,2X,10000", "all_in": True}


def test_plan_action_degenerado_vira_abstain():
    """DEGENERADO: mesmo com botão All-in LEGAL, NÃO clica -> ABSTAIN (fallback sem clique)."""
    adv = dict(status='ADVICE', recommended='all_in', degenerate_jam=True,
               caveats=['DEGENERATE_JAM_ANY_TWO_169_15bb_BLOCKED_ATE_REGUA'])
    p = A.plan_action(adv, _table(FACING_OPEN))
    assert p['action'] == A.ABSTAIN
    assert p['reason'].startswith('DEGENERADO_JAM_ANY_TWO')


def test_plan_action_jam_legitimo_clica():
    """SENTIDO OPOSTO: all_in legítimo (sem flag) -> JAMA normal (clica)."""
    adv = dict(status='ADVICE', recommended='all_in')
    p = A.plan_action(adv, _table(FACING_OPEN))
    assert p['action'] == A.ALL_IN
    assert p['reason'] == 'all_in'


def test_plan_action_flag_falso_nao_afeta():
    """Regressão: degenerate_jam ausente/False não altera o fluxo (all-in normal)."""
    adv = dict(status='ADVICE', recommended='all_in', degenerate_jam=False)
    p = A.plan_action(adv, _table(FACING_OPEN))
    assert p['action'] == A.ALL_IN


def test_plan_action_fold_regressao():
    """Regressão: um fold comum não é tocado pela guarda."""
    adv = dict(status='ADVICE', recommended='fold')
    p = A.plan_action(adv, _table(FACING_OPEN))
    assert p['action'] in (A.FOLD, A.CHECK)             # fold (ou check grátis), nunca ABSTAIN pela guarda


# ===========================================================================
# PARTE (3) — ponta a ponta: advise() -> plan_action()
# ===========================================================================

def test_ponta_a_ponta_degenerado_abstain():
    """O nó degenerado servido pelo advise leva o plan_action a ABSTAIN (sem clique)."""
    adv = _advisor([_node(stack=15, spot='3bet_shove', hero='BB', vs=['SB'], allin_freq=FULL)])
    r = adv.advise(hero_cards=['4d', '7h'], hero_position='BB', stack_bb=15, mode='pko',   # 74o do log
                   stage='mid', players=9, spot='3bet_shove', vs=('SB',))
    p = A.plan_action(r, _table(FACING_OPEN))
    assert p['action'] == A.ABSTAIN
    assert p['reason'].startswith('DEGENERADO_JAM_ANY_TWO')


def test_ponta_a_ponta_curto_legitimo_jama():
    """O push/fold curto (10bb) servido pelo advise segue jamando no plan_action."""
    adv = _advisor([_node(stack=10, spot='open_shove', hero='SB', vs=[], allin_freq=FULL)])
    r = adv.advise(hero_cards=['Ad', 'Qs'], hero_position='SB', stack_bb=10, mode='pko',
                   stage='mid', players=9, spot='open_shove', vs=())
    p = A.plan_action(r, _table(FACING_OPEN))
    assert p['action'] == A.ALL_IN


if __name__ == '__main__':
    fails = 0
    for n in list(globals()):
        if n.startswith('test_'):
            try:
                globals()[n]()
                print('PASS', n)
            except AssertionError as e:
                fails += 1
                print('FAIL', n, repr(e))
            except Exception as e:
                fails += 1
                print('ERROR', n, repr(e))
    print('fails:', fails)
    sys.exit(1 if fails else 0)
