"""R-P0-1 (Parte B) — testes dirigidos da spec §9.1: nós de range TRUNCADOS (soma-0).

Um nó HRC veio truncado: uma mão que deveria ter freq ficou com TODAS as freqs = 0
(nem fold). O nó EXISTE, então antes do fix nem o fallback nem o call-off disparavam ->
`advise()` devolvia OUT_OF_RANGE -> `plan_action` SEM_ADVICE -> o bot NÃO agia (omissão
silenciosa = time-fold da plataforma). O fix (§5, D-C4=(c)) converte OUT_OF_RANGE em
ABSTAIN com reason NOVO `ZERO_SUM_IN_EXISTING_NODE` em 2 pontos (núcleo a montante do
call-off p/ vs_3bet/vs_open_shove; wrapper ANTES do teste do fallback p/ o resto),
estende o portão do call-off p/ aceitar o reason novo, e fecha a aresta latente (mão
soma-0 FORA de outOfRange -> OUT_OF_RANGE, nunca ADVICE com mix=[]). `advise()` segue
devolvendo OUT_OF_RANGE (contrato intacto); a conversão vive só na camada de leitura.

IMPORTANTE (sombra Stable): este arquivo FORÇA a resolução do `preflop_advisor`/`suprema_act`
para o repo Next (patchado) inserindo o diretório deste teste no início do sys.path ANTES
dos imports — nunca inserimos o path do Stable (que não tem o fix). Assim o teste exercita
SEMPRE o advisor com o patch, mesmo rodando dentro da suíte completa.

Os nós reais (R1/R1b/R2/R5/R8) vêm dos packs de range (fora do repo, só no lab) — os testes
que dependem deles PULAM com motivo registrado se os packs não existirem (nunca silenciam).
Os testes de mecanismo (R3/R4/R6/R7) usam pack sintético e rodam sempre.
"""
import os
import sys

# --- Blindagem anti-sombra: Next (este dir) tem precedência sobre qualquer insert do Stable.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

from preflop_study import RANKS
from preflop_advisor import PreflopAdvisor, infer_live_spot
from suprema_state import SupremaTable
import suprema_act as A
import auditar_cobertura_preflop as aud

# O advisor importado DEVE ser o do Next (com o fix). Se a sombra do Stable venceu o import,
# o método do fix não existe -> falha ALTO aqui em vez de testar o módulo errado em silêncio.
assert hasattr(PreflopAdvisor, '_out_of_range_to_abstain'), (
    "preflop_advisor SEM o fix R-P0-1 (sombra do Stable?): %s" % PreflopAdvisor.__module__)

HANDS = ([r + r for r in RANKS]
         + [a + b + s for i, a in enumerate(RANKS) for b in RANKS[i + 1:] for s in ('s', 'o')])

VAL = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
DEEP = r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json'
_PACKS = [p for p in (VAL, DEEP) if os.path.exists(p)]
_need_packs = pytest.mark.skipif(not _PACKS, reason="packs de range reais ausentes (lab) — skip REGISTRADO")

# Nós reais soma-0 confirmados (leitura dos packs):
NODE_R1 = 'pko|mid|40|vs_3bet|UTG|UTG+2|-'          # Q7s/K3s soma-0, in outOfRange
NODE_R1B = 'chip_ev|mid|25|vs_3bet|UTG|UTG+1|-'      # K6s soma-0 (banda 21-25)
NODE_R8 = 'chip_ev|mid|25|limp_call|SB||-'           # AA soma-0 (premium)

Q7s = ['Qh', '7h']
K3s = ['Kh', '3h']
K6s = ['Kh', '6h']
AA = ['Ah', 'As']

# prompt facing-bet típico: fold/call(500)/raise(range)/all-in — p/ plan_action
FACING = {"fold": True, "check": None, "call": 500,
          "raise": "range,1000,10000,2X,1000,3X,1500,4X,2000", "all_in": True}


def _adv_real():
    return PreflopAdvisor.from_files(*_PACKS)


def _facing_table(bb=500):
    t = SupremaTable(bb_chips=bb)
    t.feed_json({"event": "prompt", "data": {"gamer_prompt": FACING}})
    return t


def _vs3bet_table(hero_pos, stk, opener, opener_bet=8.0, hero_open=2.5):
    """Mesa facing-3bet: o hero abriu (hero_open) e `opener` deu 3bet (opener_bet)."""
    return aud._table(hero_pos, stk, 'iguais',
                      [(hero_pos, hero_open), (opener, opener_bet), ('SB', 0.5), ('BB', 1.0)])


def _syn_pack(zero_hand, oor=(), hero='BTN', spot='open_raise', stack=25):
    """Pack SINTÉTICO: AA sempre raise; `zero_hand` com TODAS as freqs = 0 (soma-0).
    `oor` controla se `zero_hand` está (ou não) em outOfRange — p/ separar a borda
    latente (R7: soma-0 FORA de outOfRange) de um out-of-range declarado."""
    iaa, iz = HANDS.index('AA'), HANDS.index(zero_hand)
    raise_f = [1.0 if k == iaa else 0.0 for k in range(169)]
    fold_f = [0.0 if k in (iaa, iz) else 1.0 for k in range(169)]
    node = dict(id='syn_' + spot,
                context=dict(mode='chip_ev', format='regular', stage='mid', players=9, stack=stack),
                spot=spot, hero=hero, vs=[], validated=True, evUnit='bb',
                legalActions=['fold', 'raise'], actions=['raise', 'fold'],
                freq={'raise': raise_f, 'fold': fold_f},
                ev={'raise': [0.0] * 169, 'fold': [0.0] * 169},
                outOfRange=list(oor), source='test')
    return dict(format='nvt-range-export', version=1, engineCommit='test', hands=HANDS, nodes=[node])


# ===========================================================================
# R1 — mão real soma-0 vs_3bet (deep, 40bb pko): roteamento + não-omissão + proveniência
# ===========================================================================
@_need_packs
@pytest.mark.parametrize("cards", [Q7s, K3s], ids=['Q7s', 'K3s'])
def test_R1_vs3bet_somazero_roteia_nao_omite_e_registra_proveniencia(cards):
    adv = _adv_real()
    st = _vs3bet_table('UTG', 40, 'UTG+2')
    # roteamento: facing-3bet (min-3bet, NÃO all-in), opener UTG+2
    spot = infer_live_spot(st)
    assert spot['spot'] == 'vs_3bet' and spot['opener'] == 'UTG+2' and spot['allin'] is False
    # to_call >= 2bb (opener 8 - hero 2.5 = 5.5): é um facing-bet de verdade
    tc = (adv._derive_to_call(st).get('to_call') or {}).get('to_call_bb')
    assert isinstance(tc, (int, float)) and tc >= 2.0
    # ORIGEM soma-0: advise() no nó real devolve OUT_OF_RANGE (o nó EXISTE)
    oor = adv.advise(hero_cards=cards, hero_position='UTG', stack_bb=40, mode='pko',
                     stage='mid', spot='vs_3bet', vs=('UTG+2',))
    assert oor['status'] == 'OUT_OF_RANGE' and oor['node_id'] == NODE_R1
    # PROVENIÊNCIA (núcleo, a montante do fallback): converte p/ ABSTAIN(ZERO_SUM),
    # node_id preservado + marca de conversão.
    core = adv._advise_from_reading_core(st, cards, mode='pko', stage='mid')
    assert core['status'] == 'ABSTAIN'
    assert core['reason'] == 'ZERO_SUM_IN_EXISTING_NODE'
    assert core['node_id'] == NODE_R1
    assert core['converted_from'] == 'OUT_OF_RANGE'
    assert core['context']['zero_sum_converted'] is True
    assert core['context']['node_id'] == NODE_R1
    # NÃO-OMISSÃO (wrapper completo): vira uma DECISÃO (fallback nearest-theory), nunca
    # OUT_OF_RANGE/omissão; a origem da conversão sobrevive no caveat.
    full = adv.advise_from_reading(st, cards, mode='pko', stage='mid')
    assert full['status'] == 'ADVICE'
    assert any('GAP_APROX_ZERO_SUM_IN_EXISTING_NODE' in c for c in (full.get('caveats') or []))
    # plan_action NÃO devolve SEM_ADVICE (a omissão deixou de existir)
    p = A.plan_action(dict(full, hero_cards=cards), _facing_table())
    assert p['action'] != A.ABSTAIN
    assert p.get('reason') != 'SEM_ADVICE'


# ===========================================================================
# R1b — mão real soma-0 vs_3bet CURTO (banda 21-25bb): roteia p/ o CALL-OFF (cover)
# ===========================================================================
@_need_packs
def test_R1b_vs3bet_somazero_curto_roteia_calloff_cover_21_25():
    adv = _adv_real()
    # ORIGEM soma-0 no nó curto (bucket 25): advise() -> OUT_OF_RANGE
    oor = adv.advise(hero_cards=K6s, hero_position='UTG', stack_bb=25, mode='chip_ev',
                     stage='mid', spot='vs_3bet', vs=('UTG+1',))
    assert oor['status'] == 'OUT_OF_RANGE' and oor['node_id'] == NODE_R1B
    st = _vs3bet_table('UTG', 25, 'UTG+1')
    assert infer_live_spot(st)['spot'] == 'vs_3bet'
    full = adv.advise_from_reading(st, K6s, mode='chip_ev', stage='mid')
    # NÃO-OMISSÃO + ORIGEM call-off: na banda 21-25 o call-off abstém e a COVER (commit-band)
    # decide. A marca `COLD_3BET_COMMIT_BAND_21_25` prova que o gate (iv) aceitou o reason novo
    # e roteou pela TRILHA DO CALL-OFF — NÃO pelo fallback genérico (que carimbaria
    # GAP_APROX_ZERO_SUM). A ausência desse caveat é o discriminador.
    assert full['status'] == 'ADVICE'
    cav = full.get('caveats') or []
    assert any('COLD_3BET_COMMIT_BAND_21_25' in c for c in cav)
    assert not any('GAP_APROX_ZERO_SUM_IN_EXISTING_NODE' in c for c in cav)


# ===========================================================================
# R2 — recomendação VÁLIDA inalterada (controle): mão IN-RANGE segue ADVICE, sem conversão
# ===========================================================================
@_need_packs
def test_R2_mao_in_range_segue_advice_sem_conversao():
    adv = _adv_real()
    # AA está IN-RANGE no MESMO nó real do R1 (call) -> não é soma-0 -> patch é no-op
    r = adv.advise(hero_cards=AA, hero_position='UTG', stack_bb=40, mode='pko',
                   stage='mid', spot='vs_3bet', vs=('UTG+2',))
    assert r['status'] == 'ADVICE' and r['recommended'] == 'call' and r['node_id'] == NODE_R1
    assert 'converted_from' not in r
    full = adv.advise_from_reading(_vs3bet_table('UTG', 40, 'UTG+2'), AA, mode='pko', stage='mid')
    assert full['status'] == 'ADVICE' and full['recommended'] == 'call'
    assert full.get('converted_from') is None
    assert not any('ZERO_SUM' in c for c in (full.get('caveats') or []))


# ===========================================================================
# R5 — regressão PPPoker (caminho de conselho FORA da Suprema) inalterado pela política.
# ===========================================================================
# PADRÃO USADO (declarado): injeção de advisor no estilo dos testes PPPoker existentes
# (test_pppoker_agente.FakeAdvisor), porém com um ADAPTADOR que delega ao PreflopAdvisor REAL
# (patchado) — o consumidor de produção `decide_entry` (pppoker_replay -> advise_from_protobuf
# -> advisor.advise_from_reading) fica 100% no laço, com o conselho vindo do cérebro real e o
# hero DECODIFICADO pelo próprio consumidor. Verifica (§9.1 R5): (1) um conselho VÁLIDO via o
# caminho PPPoker permanece o que era; (2) um caso soma-0 FORA da Suprema é roteado pela MESMA
# política (conversão -> mecanismo preexistente), SEM fold direto produzido pela regra nova.
class _RealBrainPPP:
    def __init__(self, adv, table, kw):
        self._adv, self._table, self._kw = adv, table, kw

    def advise_from_reading(self, state, hero, **kw):
        # usa o hero DECODIFICADO pelo consumidor PPPoker + a mesa-alvo real
        return self._adv.advise_from_reading(self._table, hero, **self._kw)


def _ppp_card(rank, suit):
    return suit * 256 + rank


def _ppp_entry(hero_cards, tocall=550):
    """Entry protobuf (3-handed, hero=BTN seat2, vez do hero), no shape da suíte PPPoker."""
    return {'ts': 0, 'room': 'T',
            'table': {'dealer': 2, 'sbseat': 0, 'bbseat': 1, 'sb': 50, 'minraise': 100,
                      'maxraise': 1000000, 'board': [], 'stage': 0, 'tocall': tocall, 'pot': 1050,
                      'heroseat': 2, 'actseat': 2, 'heroturn': True},
            'players': [
                {'seat': 0, 'uid': 1, 'name': 'sb', 'stack': 4000, 'sit': 0, 'bet': 50, 'act': 0, 'hascard': 1, 'cards': []},
                {'seat': 1, 'uid': 2, 'name': 'bb', 'stack': 4000, 'sit': 0, 'bet': 100, 'act': 0, 'hascard': 1, 'cards': []},
                {'seat': 2, 'uid': 3, 'name': 'hero', 'stack': 4000, 'sit': 0, 'bet': 0, 'act': 0, 'hascard': 1, 'cards': hero_cards}]}


@_need_packs
def test_R5_pppoker_caminho_fora_suprema_inalterado_e_somazero_roteado():
    from pppoker_replay import decide_entry       # lazy: só R5 depende das deps da PPPoker
    adv = _adv_real()
    table_R1 = _vs3bet_table('UTG', 40, 'UTG+2')
    brain = _RealBrainPPP(adv, table_R1, dict(mode='pko', stage='mid'))

    # (1) CONSELHO VÁLIDO via PPPoker permanece o que era: AA in-range -> ADVICE/call,
    # idêntico ao que o cérebro dá direto (patch é no-op p/ não-soma-0).
    AA_ppp = [_ppp_card(14, 4), _ppp_card(14, 3)]
    d_ok = decide_entry('m', _ppp_entry(AA_ppp), brain)
    assert d_ok['status'] == 'ADVICE' and d_ok['recommended'] == 'call'
    direto = adv.advise_from_reading(table_R1, ['Ah', 'As'], mode='pko', stage='mid')
    assert d_ok['recommended'] == direto['recommended']      # inalterado

    # (2) CASO SOMA-0 fora da Suprema roteado pela MESMA política: Q7s soma-0 -> o consumidor
    # PPPoker recebe ADVICE (não-omissão: status != OUT_OF_RANGE -> o agente NÃO cai no "não age").
    Q7s_ppp = [_ppp_card(12, 4), _ppp_card(7, 4)]
    d_zs = decide_entry('m', _ppp_entry(Q7s_ppp), brain)
    assert d_zs['status'] == 'ADVICE'                        # roteado, nunca OUT_OF_RANGE/omissão

    # SEM FOLD DIRETO PRODUZIDO PELA REGRA NOVA (R-A no contexto PPPoker): a conversão só
    # relabela (ABSTAIN/ZERO_SUM, sem 'recommended'); quem decide é o mecanismo preexistente
    # (fallback -> caveat GAP_APROX_ZERO_SUM). O fold de Q7s, se houver, vem do fallback.
    core = adv._advise_from_reading_core(table_R1, ['Qs', '7s'], mode='pko', stage='mid')
    assert core['status'] == 'ABSTAIN' and core['reason'] == 'ZERO_SUM_IN_EXISTING_NODE'
    assert 'recommended' not in core                         # a regra nova NÃO folda direto
    full = adv.advise_from_reading(table_R1, ['Qs', '7s'], mode='pko', stage='mid')
    assert any('GAP_APROX_ZERO_SUM_IN_EXISTING_NODE' in c for c in (full.get('caveats') or []))


# ===========================================================================
# R3 — outros reasons de ABSTAIN mantêm o tratamento original (NO_VALIDATED inalterado)
# ===========================================================================
def test_R3_no_validated_node_tratamento_original_inalterado():
    # contexto SEM nó (pack sintético só tem open_raise BTN 25) -> ABSTAIN NO_VALIDATED,
    # NUNCA OUT_OF_RANGE/ZERO_SUM. O reason legado passa intacto (fallback existente decide).
    adv = PreflopAdvisor(_syn_pack('K2o'))
    r = adv.advise(hero_cards=AA, hero_position='UTG', stack_bb=60, mode='chip_ev',
                   stage='mid', spot='vs_open', vs=('CO',))
    assert r['status'] == 'ABSTAIN'
    assert r['reason'] == 'NO_VALIDATED_NODE_FOR_CONTEXT'
    assert r.get('converted_from') is None
    assert r.get('reason') != 'ZERO_SUM_IN_EXISTING_NODE'


# ===========================================================================
# R4 — erro de lookup (nó AUSENTE) nunca recebe o reason novo nem vira decisão (R-B)
# ===========================================================================
def test_R4_lookup_miss_nunca_vira_zero_sum_nem_decisao():
    # Só um nó EXISTENTE com mão soma-0 produz ZERO_SUM. Um nó AUSENTE -> ABSTAIN de
    # cobertura (status != OUT_OF_RANGE) -> a conversão (que só chaveia em OUT_OF_RANGE)
    # NUNCA o toca. R-B: um erro de lookup jamais vira decisão pela política nova.
    adv = PreflopAdvisor(_syn_pack('K2o'))
    r = adv.advise(hero_cards=K3s, hero_position='UTG', stack_bb=60, mode='chip_ev',
                   stage='mid', spot='vs_3bet', vs=('CO',))
    assert r['status'] != 'OUT_OF_RANGE'
    assert r.get('reason') != 'ZERO_SUM_IN_EXISTING_NODE'
    # e a conversão aplicada a um ABSTAIN (não-OUT_OF_RANGE) seria indevida: o wrapper só
    # converte status=='OUT_OF_RANGE', então este resultado chega ao fallback sem marca.
    conv_would_apply = (r.get('status') == 'OUT_OF_RANGE')
    assert conv_would_apply is False


# ===========================================================================
# R6 — a regra nova NÃO decide: só muda status/reason e roteia (R-A)
# ===========================================================================
def test_R6_conversao_nao_inventa_recommended_nem_sizing():
    adv = PreflopAdvisor(_syn_pack('K2o'))
    oor = adv.advise(hero_cards=['Kh', '2d'], hero_position='BTN', stack_bb=25,
                     mode='chip_ev', stage='mid', spot='open_raise', vs=())
    # (o nó sintético tem K2o com todas as freqs 0; cai na guarda -> OUT_OF_RANGE)
    assert oor['status'] == 'OUT_OF_RANGE'
    conv = adv._out_of_range_to_abstain(oor, 'open_raise')
    assert conv['status'] == 'ABSTAIN'
    assert conv['reason'] == 'ZERO_SUM_IN_EXISTING_NODE'
    assert conv['converted_from'] == 'OUT_OF_RANGE'
    assert conv['node_id'] == oor['node_id']           # proveniência preservada
    # R-A: a conversão NUNCA fabrica uma ação — quem decide é o mecanismo preexistente.
    assert 'recommended' not in conv
    assert 'sizing' not in conv
    assert conv.get('execution_allowed') is False


# ===========================================================================
# R7 — aresta latente: soma-0 FORA de outOfRange -> OUT_OF_RANGE (nunca ADVICE mix=[])
# ===========================================================================
def test_R7_borda_latente_somazero_fora_de_outofrange_vira_out_of_range():
    # K2o tem todas as freqs 0 mas NÃO está em outOfRange. Sem a guarda fail-closed,
    # o advise() seguiria p/ um ADVICE com mix=[]/recommended=None (agir sem range).
    adv = PreflopAdvisor(_syn_pack('K2o', oor=()))
    r = adv.advise(hero_cards=['Kh', '2d'], hero_position='BTN', stack_bb=25,
                   mode='chip_ev', stage='mid', spot='open_raise', vs=())
    assert r['status'] == 'OUT_OF_RANGE'
    assert 'recommended' not in r                      # nunca ADVICE vazio
    assert not r.get('mix')
    # e a política converte/roteia: via wrapper (first-in BTN) vira uma DECISÃO rastreável
    st = aud._table('BTN', 25, 'iguais', [('SB', 0.5), ('BB', 1.0)])
    full = adv.advise_from_reading(st, ['Kh', '2d'], mode='chip_ev', stage='mid')
    assert full['status'] == 'ADVICE'
    assert any('GAP_APROX_ZERO_SUM_IN_EXISTING_NODE' in c for c in (full.get('caveats') or []))


# ===========================================================================
# R8 — PRESERVAÇÃO PREMIUM: AA real soma-0 -> decisão do fallback, != fold, != omissão.
#       (condição de parada §12.1: se falhar, PARAR tudo e reportar)
# ===========================================================================
# NOTA DE FIDELIDADE: o nó `chip_ev|mid|25|limp_call|SB||-` é DORMENTE — `infer_live_spot`
# nunca produz o spot 'limp_call' e nenhum caminho vivo chama advise(spot='limp_call'), então
# ele não é alcançável fim-a-fim por advise_from_reading. R8 obtém o OUT_OF_RANGE GENUÍNO do nó
# real via advise() e então exercita EXATAMENTE a sequência que o wrapper aplica no Ponto 2:
# _out_of_range_to_abstain (helper novo) + _never_abstain_fallback (inalterado). Mecanismo e nó
# são os de produção; a invariante (premium nunca vira fold/omissão) é verificada no nó real.
@_need_packs
def test_R8_premium_AA_somazero_fallback_nao_folda_nao_omite():
    adv = _adv_real()
    oor = adv.advise(hero_cards=AA, hero_position='SB', stack_bb=25, mode='chip_ev',
                     stage='mid', spot='limp_call', vs=())
    assert oor['status'] == 'OUT_OF_RANGE', "AA deveria ser soma-0 no nó real %s" % NODE_R8
    assert oor['node_id'] == NODE_R8
    # Ponto 2 (wrapper): converte ANTES do teste do fallback -> ABSTAIN(ZERO_SUM), node_id preservado
    conv = adv._out_of_range_to_abstain(oor, 'limp_call')
    assert conv['status'] == 'ABSTAIN' and conv['reason'] == 'ZERO_SUM_IN_EXISTING_NODE'
    assert conv['node_id'] == NODE_R8 and conv['converted_from'] == 'OUT_OF_RANGE'
    # ZERO_SUM NÃO é falha de percepção -> atravessa o dispatch e o fallback DECIDE
    assert conv['reason'] not in adv._PERCEPTION_ABSTAINS
    st = aud._table('SB', 25, 'iguais', [('SB', 1.0), ('BB', 1.0)])
    fb = adv._never_abstain_fallback(st, AA, conv)
    # PRESERVAÇÃO PREMIUM: AA (tier premium, first-in-ish, 25bb não-curto) -> raise, NUNCA fold
    assert fb['status'] == 'ADVICE'
    assert fb['recommended'] != 'fold', "R8 FALHOU: AA premium virou fold (PARAR e reportar §12.1)"
    assert fb['recommended'] in ('raise', 'all_in')
    # e não é omissão: plan_action de uma ação premium nunca é SEM_ADVICE
    p = A.plan_action(dict(fb, hero_cards=AA), _facing_table())
    assert p.get('reason') != 'SEM_ADVICE'
