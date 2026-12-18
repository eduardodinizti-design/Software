"""F62 — Micro-prova da guarda anti-degenerado (F46) CONTRA O PACK VIVO.

Diferença da F46 (que usa nós SINTÉTICOS): aqui a prova é DECISIVA e ALCANÇÁVEL — roda contra o
nó REAL do pack vivo que a F53 mediu como degenerado e alcançável: `icm|bubble|15|open_shove|SB`
(all_in=1.0 em TODAS as 169 classes). O Eduardo armou esse nó de propósito (bubble/15bb/SB jama
any-two); a guarda F46 tem que barrar o CLIQUE (ABSTAIN) sem alterar o nó (vai pra régua).

PROVA nos DOIS sentidos, contra o pack vivo:
  (A) icm/bubble/15bb/SB open_shove com 72o -> degenerate_jam=True E plano SEM CLIQUE (ABSTAIN).
  (B) O MESMO spot a 12bb (==PUSHFOLD_MAX_BB) -> NÃO flaga (push/fold curto ≈ Nash, por design)
      e segue jamando no plano (clica all-in).

Read-only sobre o pack vivo (NUNCA escreve). Se o nó não existir / não for mais degenerado no pack
vivo (pack consertado), os testes de DETECÇÃO pulam com mensagem clara — a guarda vira inócua e não
há o que provar aqui; o teste continua honesto.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import preflop_advisor as PA
from preflop_advisor import PreflopAdvisor
from suprema_state import SupremaTable
import suprema_act as A

# Pack VIVO — SOMENTE LEITURA. Nunca é escrito por este teste.
LIVE_PACK = os.environ.get(
    'NVT_LIVE_PACK',
    r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json')

# Cenário da linha viva: botão All-in LEGAL e disponível (o caminho que clicaria).
FACING_OPEN = {"fold": True, "call": 5000, "raise": "range,10000,100000,2X,10000", "all_in": True}

# Contexto do nó-alvo que a F53 mediu degenerado e alcançável.
NODE_ID_15 = 'icm|bubble|15|open_shove|SB||-'
NODE_ID_12 = 'icm|bubble|12|open_shove|SB||-'
SPOT_KW = dict(hero_position='SB', mode='icm', stage='bubble', players=9,
               spot='open_shove', vs=())
TRASH_72o = ['7d', '2c']            # 72o — o pior lixo offsuit


def _load_live():
    if not os.path.exists(LIVE_PACK):
        return None
    # strict=False: o pack vivo é merge de fontes (pode reexportar nós curtos).
    return PreflopAdvisor.from_file(LIVE_PACK, strict=False)


def _node_by_id(adv, nid):
    for n in adv.nodes:
        if n.get('id') == nid:
            return n
    return None


def _is_degenerate_169(node):
    """Nó degenerado = all_in >= DEGENERATE_JAM_FREQ em TODAS as 169 classes."""
    if node is None:
        return False
    ai = (node.get('freq') or {}).get('all_in') or []
    return (len(ai) == 169
            and all(isinstance(x, (int, float)) and x >= PA.DEGENERATE_JAM_FREQ for x in ai))


def _table():
    t = SupremaTable(bb_chips=500)
    t.feed_json({"event": "prompt", "data": {"gamer_prompt": FACING_OPEN}})
    return t


def _advise(adv, stack):
    return adv.advise(hero_cards=TRASH_72o, stack_bb=stack, **SPOT_KW)


# ===========================================================================
# PRECONDIÇÕES — o nó-alvo existe e é degenerado no pack vivo (senão: skip claro)
# ===========================================================================

def _precondition_live():
    adv = _load_live()
    if adv is None:
        print('SKIP: pack vivo ausente em %s' % LIVE_PACK)
        return None, None, None
    n15 = _node_by_id(adv, NODE_ID_15)
    n12 = _node_by_id(adv, NODE_ID_12)
    return adv, n15, n12


# ===========================================================================
# (A) 15bb SB bubble icm open_shove com 72o -> degenerate_jam=True + SEM CLIQUE
# ===========================================================================

def test_vivo_15bb_SB_bubble_72o_marca_e_abstem():
    adv, n15, _ = _precondition_live()
    if adv is None:
        return
    if not _is_degenerate_169(n15):
        print('SKIP(A): nó %s inexistente/não-degenerado no pack vivo (guarda inócua)' % NODE_ID_15)
        return
    r = _advise(adv, 15)
    # o nó-alvo foi servido DIRETO (validado, sem borrow/sombra)
    assert r['status'] == 'ADVICE', r.get('status')
    assert r.get('node_id') == NODE_ID_15, r.get('node_id')
    assert r.get('validated') is True, r.get('validated')
    assert r.get('stack_bucket') == 15, r.get('stack_bucket')
    # DETECÇÃO: flag posto, nó intacto (recommended segue all_in -> vai pra régua)
    assert r.get('degenerate_jam') is True, 'esperava degenerate_jam=True, veio %r' % r.get('degenerate_jam')
    assert r['recommended'] == 'all_in', r['recommended']
    assert any('DEGENERATE_JAM_ANY_TWO_169' in c for c in r.get('caveats', [])), r.get('caveats')
    # GUARDA: plano SEM CLIQUE (ABSTAIN), mesmo com botão All-in legal
    p = A.plan_action(r, _table())
    assert p['action'] == A.ABSTAIN, 'esperava ABSTAIN, veio %r (reason=%r)' % (p['action'], p.get('reason'))
    assert p['reason'].startswith('DEGENERADO_JAM_ANY_TWO'), p.get('reason')


# ===========================================================================
# (B) MESMO spot a 12bb -> NÃO flaga (Nash por design) e segue jamando (clica)
# ===========================================================================

def test_vivo_12bb_SB_bubble_72o_NAO_marca_e_jama():
    adv, _, n12 = _precondition_live()
    if adv is None:
        return
    if not _is_degenerate_169(n12):
        print('SKIP(B): nó %s inexistente/não-degenerado no pack vivo' % NODE_ID_12)
        return
    r = _advise(adv, 12)
    assert r['status'] == 'ADVICE', r.get('status')
    assert r.get('node_id') == NODE_ID_12, r.get('node_id')
    assert r.get('stack_bucket') == 12, r.get('stack_bucket')
    # 12bb == PUSHFOLD_MAX_BB: zona de push/fold puro -> NÃO flaga (por design)
    assert not r.get('degenerate_jam'), 'esperava SEM flag a 12bb, veio %r' % r.get('degenerate_jam')
    assert r['recommended'] == 'all_in', r['recommended']
    # GUARDA: plano JAMA normal (clica all-in)
    p = A.plan_action(r, _table())
    assert p['action'] == A.ALL_IN, 'esperava ALL_IN, veio %r (reason=%r)' % (p['action'], p.get('reason'))


# ===========================================================================
# Sanidade da fronteira: DEGENERATE_JAM_MIN_BB herda PUSHFOLD_MAX_BB (=12)
# ===========================================================================

def test_fronteira_constantes():
    assert PA.DEGENERATE_JAM_MIN_BB == PA.PUSHFOLD_MAX_BB == 12
    assert PA.DEGENERATE_JAM_FREQ == 0.99


if __name__ == '__main__':
    fails = 0
    for name in list(globals()):
        if name.startswith('test_'):
            try:
                globals()[name]()
                print('PASS', name)
            except AssertionError as e:
                fails += 1
                print('FAIL', name, repr(e))
            except Exception as e:       # noqa: BLE001
                fails += 1
                print('ERROR', name, repr(e))
    print('fails:', fails)
    sys.exit(1 if fails else 0)
