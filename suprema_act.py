"""Fase 2 (execução) da SUPREMA — PLANEJADOR de ação (lógica pura, testável offline).

Traduz a decisão do cérebro (advise_from_suprema -> {recommended, sizing,...}) + o `prompt`
da Suprema (ações legais + raise_range + call_amount) num PLANO DE AÇÃO concreto, GATED pelas
ações LEGAIS (nunca tenta o que o servidor não ofereceu). NÃO executa — só decide o QUE fazer;
o COMO (clique no botão/overlay da Suprema) é a camada ao vivo (mesma filosofia do PPPoker:
ação externa, nunca injeção de comando de rede em conta real — ver nvt-hotkeys-politica).

Regras herdadas do PPPoker:
  - NUNCA foldar de graça: se o cérebro diz fold e CHECK está disponível -> check.
  - RAISE sem a ação legal -> cai p/ CALL (se legal) ou CHECK; nunca trava.
  - size do raise clampado a [min,max] do prompt; >= max (ou all_in pedido) -> all_in.
"""
from __future__ import annotations

# rótulos de ação do PLANO (o executor ao vivo mapeia p/ o botão da Suprema)
FOLD, CHECK, CALL, RAISE, ALL_IN, WAIT, ABSTAIN = \
    'fold', 'check', 'call', 'raise', 'all_in', 'wait', 'abstain'


# Vocabulário do cérebro -> família de ação (ALINHADO ao action_coordinator._MAP: 3bet/
# 4bet/three_bet/four_bet/squeeze/isolate/iso/open_raise = RAISE; shove/open_shove = ALL_IN;
# limp = CALL). Faltar aqui fazia o `three_bet` cair em ABSTAIN:REC_DESCONHECIDO (bug 21/11).
_FAM_FOLD = frozenset({'fold'})
_FAM_CHECK = frozenset({'check'})
_FAM_CALL = frozenset({'call', 'limp', 'overlimp', 'complete'})
_FAM_ALLIN = frozenset({'all_in', 'allin', 'open_shove', 'shove', 'jam'})
_FAM_RAISE = frozenset({'raise', 'raises', 'bet', 'bets', 'open_raise', 'open', 'min_raise',
                        'reraise', '3bet', '4bet', '5bet', 'three_bet', 'four_bet', 'five_bet',
                        'squeeze', 'isolate', 'iso'})


def _rec_family(rec):
    """Normaliza o `recommended` do cérebro p/ família de ação. Vocabulário alinhado ao
    action_coordinator; com rede de segurança por substring p/ variantes não listadas."""
    r = (rec or '').lower().replace('-', '_')
    if r in _FAM_FOLD:
        return FOLD
    if r in _FAM_CHECK:
        return CHECK
    if r in _FAM_CALL:
        return CALL
    if r in _FAM_ALLIN:
        return ALL_IN
    if r in _FAM_RAISE:
        return RAISE
    # rede de segurança: variante não catalogada mas reconhecível
    if any(k in r for k in ('shove', 'jam', 'allin', 'all_in')):
        return ALL_IN
    if any(k in r for k in ('raise', 'bet', 'squeeze', 'iso')):
        return RAISE
    return None


def _target_chips(advice, table):
    """Fichas-alvo do raise a partir do size do cérebro. Prioriza sizing.size_bb (×bb);
    senão o multiplicador (sizing.multiplier × bb); senão None (usa min-raise)."""
    bb = table.bb()
    sizing = (advice or {}).get('sizing') or {}
    size_bb = sizing.get('size_bb')
    if isinstance(size_bb, (int, float)) and bb:
        return float(size_bb) * bb
    mult = sizing.get('multiplier') or advice.get('target_multiplier')
    if isinstance(mult, (int, float)) and bb:
        return float(mult) * bb
    return None


def _hero_stack_chips(table):
    """Fichas do próprio hero (p/ dimensionar o all-in quando o slider não foi lido). None se não der."""
    try:
        hs = getattr(table, 'hero_seat', None)
        players = getattr(table, 'players', None) or {}
        if hs is not None and hs in players:
            c = players[hs].get('chips')
            if isinstance(c, (int, float)) and c > 0:
                return float(c)
    except Exception:
        pass
    return None


def _clamp_and_preset(chips, rr):
    """Clampa `chips` a [min,max] da raise_range e acha o preset (label) mais próximo."""
    lo, hi = rr.get('min'), rr.get('max')
    if isinstance(lo, (int, float)):
        chips = max(chips, lo)
    if isinstance(hi, (int, float)):
        chips = min(chips, hi)
    preset = None
    presets = rr.get('presets') or {}
    if presets:
        preset = min(presets.items(), key=lambda kv: abs(kv[1] - chips))[0]
    return round(chips, 2), preset


def _checking_is_free(legal, table):
    """CHECK só é de graça quando NÃO há aposta pendente. Discriminador robusto: 'call' NÃO é
    ação legal (o servidor só OFERECE call quando há aposta a pagar) E não há call_amount>0.
    A Suprema manda call como BOOLEANO True no facing-bet (call_amount fica None), então gatear
    só em call_amount deixava o buraco aberto -> usamos 'CALL in legal' como sinal primário.
    Protege o FOLD->CHECK/CHECK contra estado VELHO onde 'check' e 'call' aparecem juntos:
    nesse caso checar clicaria o botão check/CALL = PAGAR (bug Ah5d #26, 25/11)."""
    if CALL in legal:
        return False
    return ((table.prompt.get('call_amount') or 0) <= 0)


def plan_action(advice, table):
    """Devolve o plano: {action, chips?, preset?, reason}. `advice` = dict do cérebro;
    `table` = SupremaTable (legal_actions/prompt/bb). action=WAIT se não é a vez; ABSTAIN se
    o cérebro não deu conselho executável."""
    legal = set(table.legal_actions())
    if not legal:
        return dict(action=WAIT, reason='NAO_E_A_VEZ')
    if not isinstance(advice, dict) or advice.get('status') != 'ADVICE':
        return dict(action=ABSTAIN, reason='SEM_ADVICE')
    fam = _rec_family(advice.get('recommended'))
    if fam is None:
        return dict(action=ABSTAIN, reason='REC_DESCONHECIDO:%s' % advice.get('recommended'))

    # GUARDA ANTI-DEGENERADO (F46): o cérebro (preflop_advisor) marcou o nó servido como
    # DEGENERADO — ação `all_in` com freq=1.0 em TODAS as 169 classes (jam any-two, incl. lixo),
    # num shove VALIDADO servido direto ACIMA da zona de push/fold puro (>12bb). Prova (F44): um
    # 3bet-jam de 74o CLICOU ao vivo (PKO 15bb, BB vs SB). NÃO clica: FALLBACK SEM CLIQUE (ABSTAIN)
    # até a adjudicação da régua — o nó NÃO é alterado (vai pra régua). Hunk DISJUNTO das guardas
    # F41 (four_bet deep, dentro de fam==RAISE) e F43 (all_in deep via sizing.blocked, dentro de
    # fam==ALL_IN): este é anterior ao dispatch de fam e keya num flag próprio (degenerate_jam),
    # nunca em sizing.blocked. O push/fold curto Nash (<=12bb) e as sombras NÃO vêm com o flag ->
    # jamam normal abaixo.
    if advice.get('degenerate_jam'):
        return dict(action=ABSTAIN, reason='DEGENERADO_JAM_ANY_TWO_BLOQUEADO')

    # FOLD: só vira CHECK quando checar é REALMENTE de graça (sem aposta pendente). Se há algo a
    # pagar e o CHECK aparece como legal por estado VELHO/flicker, "checar" CLICA o botão
    # check/CALL = PAGAR o fold -> atrocidade (bug Ah5d #26, 25/11: fold no turn virou call de
    # 3189 com ás-alto, pote multiway). Gate em _checking_is_free -> nunca paga um fold.
    if fam == FOLD:
        if CHECK in legal and _checking_is_free(legal, table):
            return dict(action=CHECK, reason='FOLD->CHECK_GRATIS')
        if FOLD in legal:
            return dict(action=FOLD, reason='fold')
        return dict(action=ABSTAIN, reason='FOLD_SEM_BOTAO')

    if fam == CHECK:
        # mesma blindagem: 'check' só clica o botão quando é de graça; com aposta pendente (CALL
        # legal ou call_amount>0) "checar" pagaria. Cai p/ CALL0 (se for check-via-call de graça)
        # ou ABSTAIN -> JAMAIS converte um check em call pago.
        if CHECK in legal and _checking_is_free(legal, table):
            return dict(action=CHECK, reason='check')
        if CALL in legal and (table.prompt.get('call_amount') or 0) <= 0:
            return dict(action=CALL, reason='CHECK->CALL0')
        return dict(action=ABSTAIN, reason='CHECK_INDISPONIVEL')

    if fam == CALL:
        # GATE DE AUTORIDADE (Eduardo 30/11, Fase 0 — defesa em profundidade): o advise_from_suprema já
        # rebaixa o `call` sem autoridade pro fold, mas o plan_action NUNCA paga um call-off sem
        # autoridade (commit_authorized=False) — é o crime Q6o/Q4o. Pagamento de graça/complete não entra
        # aqui (só quando há ficha de verdade a pagar). Piso seguro: check grátis, senão fold.
        if advice.get('commit_authorized') is False and (table.prompt.get('call_amount') or 0) > 0:
            if CHECK in legal and _checking_is_free(legal, table):
                return dict(action=CHECK, reason='CALL_SEM_AUTORIDADE->CHECK')
            if FOLD in legal:
                return dict(action=FOLD, reason='CALL_SEM_AUTORIDADE->FOLD')
        if CALL in legal:
            return dict(action=CALL, chips=table.prompt.get('call_amount'), reason='call')
        if CHECK in legal:
            return dict(action=CHECK, reason='CALL->CHECK')
        return dict(action=ABSTAIN, reason='CALL_INDISPONIVEL')

    want_jam = False
    if fam == ALL_IN:
        # GUARDA ALL-IN DEEP (F43): o cerebro recomendou 'all_in' num no DEEP (vs_open/vs_3bet) e o
        # sizing marcou BLOQUEADO (efetivo >= sizing.DEEP_ALLIN_MAX_BB, sem sizing solved de all_in
        # generico). NAO clica all-in nem rebaixa: cai em FALLBACK SEM CLIQUE (ABSTAIN) ate a
        # adjudicacao da regua. Reutiliza o contrato blocked->ABSTAIN da F41 (sizing devolve
        # blocked=True); hunk DISTINTO do da F41, que trata four_bet/five_bet dentro de fam==RAISE.
        # O all_in CURTO (push/fold) e os shoves explicitos NAO vem blocked -> jamam normal abaixo.
        _sz = (advice or {}).get('sizing') or {}
        if _sz.get('blocked'):
            return dict(action=ABSTAIN,
                        reason='ALLIN_DEEP_BLOQUEADO:%s' % (_sz.get('basis') or _sz.get('action')))
        if ALL_IN in legal:
            return dict(action=ALL_IN, reason='all_in')
        # sem botão all-in: JAMMA pelo slider no MÁXIMO. JAMAIS rebaixa um shove a um flat/min-raise
        # (bug QQ 25/11: CÉREBRO=all_in caía p/ CALL porque o slider não foi lido -> flatou QQ).
        want_jam = True
        fam = RAISE

    if fam == RAISE:
        # GUARDA 4BET/5BET DEEP (F41): o cerebro marcou o sizing como BLOQUEADO (4bet/5bet no DEEP,
        # efetivo >= sizing.FOURBET_ALLIN_MAX_BB, sem sizing solved). NAO clica: cai em FALLBACK SEM
        # CLIQUE (ABSTAIN). Nunca min-raise nem all-in automatico de um 4bet deep. O 4bet CURTO nao
        # vem blocked (sizing devolve all-in) -> segue o fluxo normal e jama. want_jam (ALL_IN->RAISE
        # por slider nao lido) NUNCA e um 4bet deep, entao nao e afetado.
        _sz = (advice or {}).get('sizing') or {}
        if _sz.get('blocked') and not want_jam:
            return dict(action=ABSTAIN,
                        reason='4BET_DEEP_BLOQUEADO:%s' % (_sz.get('basis') or _sz.get('action')))
        rr = table.prompt.get('raise_range') or {}
        # PÓS-FLOP: quando não há aposta anterior, a ação legal é 'bet' (não 'raise'); é o MESMO
        # botão (Apostar/Aumentar) e o mesmo raise_range. 'bet' legal => o hero PODE apostar.
        can_aggress = (RAISE in legal or 'bet' in legal)
        if can_aggress:
            _jam_via_stack = False
            if want_jam:
                target = rr.get('max')                 # JAM = topo do slider (all-in via Aumentar)
                if target is None:                     # slider NÃO lido -> all-in = TODAS as fichas do hero
                    target = _hero_stack_chips(table)
                    _jam_via_stack = True              # fallback: jam pelo STACK (não pelo slider)
            else:
                target = _target_chips(advice, table)
                if target is None:
                    target = rr.get('min')
            # FIX P1 (Eduardo 26/11 — bet pós-flop virava CHECK): quando 'bet'/'raise' É LEGAL mas o
            # raise_range NÃO foi parseado (veio booleano/string não-'range') e o cérebro não deu size,
            # o `target` fica None. ANTES isso caía no fallback e REBAIXAVA a aposta recomendada a CHECK
            # (o leak passivo: cérebro=bet -> plano=check -> ação some = act=None/sem_no no shadow).
            # Agora EMITE a aposta mesmo assim (chips=None): o executor vivo resolve o size pelo
            # painel/slider. JAMAIS transforma um bet LEGAL recomendado em check.
            if target is None:
                return dict(action=RAISE, chips=None, preset=None, size_bb=None,
                            reason=('jam_size_nao_lido' if want_jam else 'BET_SIZE_NAO_LIDO'))
            chips, preset = _clamp_and_preset(float(target), rr)
            # se bateu o teto (all-in efetivo) e o botão all_in existe, prefere all_in
            hi = rr.get('max')
            if ALL_IN in legal and isinstance(hi, (int, float)) and chips >= hi:
                return dict(action=ALL_IN, reason='RAISE_NO_TETO->ALL_IN')
            # TELEMETRIA (Passo B, 16/12): size DECIDIDO em bb — echo de chips/bb calculado AQUI, onde o
            # bb em fichas existe (table.bb()). Campo ADITIVO: o executor lê action/chips/preset; size_bb
            # é só para o click_result/shadow registrarem "decidido x aplicado". NÃO muda comportamento.
            _bb = table.bb()
            return dict(action=RAISE, chips=chips, preset=preset,
                        size_bb=(round(chips / _bb, 2) if isinstance(_bb, (int, float)) and _bb else None),
                        reason=(('jam_STACK_max' if _jam_via_stack else 'jam_slider_max')
                                if want_jam else 'raise'))
        # SEM botão de aumentar/apostar (o hero NÃO pode agredir agora) -> call (põe fichas, JAMAIS
        # folda o premium); senão check (de graça). Só AQUI é legítimo não apostar.
        # GATE DE AUTORIDADE (Eduardo 30/11, Fase 0): a intenção era AGREDIR (raise/jam) com a range de
        # agressão; se o único caminho é PAGAR e a mão NÃO tem autoridade de commit (commit_authorized=
        # False, stampado no advise_from_suprema), isso é um call-off com a range ERRADA (irmão do Q6o).
        # Rebaixa pro PISO SEGURO: check se de graça, senão fold — NUNCA paga às cegas. Premium vem
        # commit_authorized=True (carve-out), então a regra "jamais folda premium" segue intacta.
        if advice.get('commit_authorized') is False:
            if CHECK in legal and _checking_is_free(legal, table):
                return dict(action=CHECK, reason='AGRESSAO_SEM_BOTAO_SEM_AUTORIDADE->CHECK')
            if FOLD in legal:
                return dict(action=FOLD, reason='AGRESSAO_SEM_BOTAO_SEM_AUTORIDADE->FOLD')
        if CALL in legal:
            return dict(action=CALL, chips=table.prompt.get('call_amount'),
                        reason=('JAM_SEM_AUMENTO->CALL' if want_jam else 'RAISE_SEM_BOTAO->CALL'))
        if CHECK in legal:
            return dict(action=CHECK, reason='RAISE_SEM_BOTAO->CHECK')
        return dict(action=ABSTAIN, reason='RAISE_SEM_BOTAO_NEM_CALL')

    return dict(action=ABSTAIN, reason='SEM_MAPA')
