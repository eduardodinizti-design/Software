"""Percepção PRÉ-FLOP via PROTOBUF (não OCR).

Converte o estado lido da memória do PPPoker (HoldemManager, emitido por
research/ppp_il2cpp/emitir_seats.* em logs/estado_mesa.json) para o MESMO
`table_state` que `PreflopAdvisor.advise_from_reading` consome — e decide pelo
MESMO cérebro/roteamento. Objetivo: acabar a classe "não leu a ação/carta"
(gaveta errada) — aqui cartas, apostas e posições vêm EXATAS da memória.

Entrada (uma mesa do estado_mesa.json):
  {ts, room, table:{dealer, sbseat, bbseat, sb, minraise, maxraise},
   players:[{seat, uid, name, stack(_handChips), sit(_isSittingOut),
             bet(_betChips), act(_actionType), hascard, cards:[int,...]}]}

Saída: um table_state {positions, seats, bets, phase} + hero_cards decodificadas.
O hero é o assento com 2 cartas FACE-UP (as únicas visíveis). Posições vêm do
dealer/SB/BB que o protobuf JÁ dá; se a derivação não bater com o SB/BB do
protobuf -> ABSTÉM (não chuta posição). READ-ONLY; nenhuma ação aqui.
"""
from __future__ import annotations

from ppp_cards import decode_cards

# Ordem canônica RangeLab (idêntica a table_reading.dealer_button._CORE e
# hrc_ingest.POSITIONS; um teste trava a igualdade p/ não divergirem).
_CORE = ('UTG', 'UTG+1', 'UTG+2', 'LJ', 'HJ', 'CO', 'BTN', 'SB', 'BB')


class _InitiativeTracker:
    """Rastreia o AGRESSOR pré-flop por mesa, CROSS-FRAME — espelha o
    `preflop_aggressor_seat` da Suprema (suprema_state ~455/~284). O caminho protobuf é
    STATELESS (um snapshot por chamada): deduzir a iniciativa só do `act==7` do frame
    corrente PERDE a informação quando o `act` do hero não reflete mais o raise pré (vem
    None/sobrescrito) -> aggressor=None -> _hia None -> PISO CHECK (shadow SAFETY_NONCOMMIT),
    chegando a checar QQ/JJ/AQ IP. Aqui ACUMULAMOS, entre frames, quem deu o último
    bet/raise PRÉ-FLOP (act==7, aposta acima do BB), por UID, e carregamos essa iniciativa
    para o pós-flop — de modo que um hero que DEU RAISE pré chegue ao flop com aggressor
    confiável. Um hero que só PAGOU (cold-call: act==3) NUNCA vira agressor (continua na
    linha passiva correta)."""

    def __init__(self):
        self._t = {}          # table_key -> {agg_uid, max_bet_bb, sig, board_len}

    def _reset(self, sig, board_len):
        return {'agg_uid': None, 'max_bet_bb': 0.0, 'raises': 0, 'sig': sig, 'board_len': board_len}

    def observe(self, table_key, *, bb, hero_uid, hero_sig, dealer, board_len, players):
        """Alimenta um frame e devolve o UID do agressor pré-flop conhecido (ou None).
        `hero_sig` = assinatura da MÃO (cartas do hero + dealer) p/ detectar mão nova."""
        key = table_key if table_key is not None else 'mesa'
        st = self._t.get(key)
        # MÃO NOVA: assinatura (cartas do hero + dealer) mudou, OU o board ENCOLHEU (pós->pré =
        # novo deal). O board só cresce dentro de uma mão, então board_len < registrado = mão nova.
        if st is None or st['sig'] != hero_sig or board_len < st['board_len']:
            st = self._reset(hero_sig, board_len)
            self._t[key] = st
        st['board_len'] = max(st['board_len'], board_len)
        # Rastreia o agressor SÓ no PRÉ-FLOP (board vazio): o jogador com act==7 (bet/raise) e a
        # MAIOR aposta acima do BB. act==7 separa o RAISER do CALLER (act==3) no MESMO frame — mata
        # o falso-positivo de cold-call (hero e vilão com a mesma aposta, mas só o raiser tem act==7).
        if board_len == 0 and bb:
            for p in players:
                if p.get('act') != 7:
                    continue
                b = p.get('bet')
                if not isinstance(b, (int, float)):
                    continue
                bet_bb = float(b) / bb
                if bet_bb > 1.0 + 1e-9 and bet_bb > st['max_bet_bb'] + 1e-9:
                    st['max_bet_bb'] = bet_bb
                    st['agg_uid'] = p.get('uid')
                    # P0-2 (3bet pot): cada ESCALADA do topo acima do BB = 1 raise (open=1, 3bet=2...).
                    # Cross-frame: acumula entre snapshots. Call (act!=7 ou bet não acima do topo) não
                    # conta -> NUNCA superconta um pote single-raised; SUBconta se perder um nível entre
                    # frames (stateless) -> conservador (cai p/ single_raised, comportamento atual).
                    st['raises'] += 1
        return st['agg_uid']

    def preflop_raises(self, table_key):
        """Nº de raises pré-flop acumulados cross-frame p/ esta mesa (0 se desconhecido)."""
        st = self._t.get(table_key if table_key is not None else 'mesa')
        return st['raises'] if st else 0

    def reset(self, table_key=None):
        if table_key is None:
            self._t.clear()
        else:
            self._t.pop(table_key, None)


_INITIATIVE = _InitiativeTracker()


def reset_initiative(table_key=None):
    """Zera o rastreio de iniciativa pré-flop (tudo ou uma mesa). Para testes e p/ o
    operador limpar ao trocar de sessão/mesa."""
    _INITIATIVE.reset(table_key)


def bb_chips(table) -> float | None:
    """Fichas por BIG BLIND = 2 * small blind (_smallBlind). None se desconhecido."""
    sb = (table or {}).get('sb')
    if not isinstance(sb, (int, float)) or sb <= 0:
        return None
    return 2.0 * float(sb)


def _active(players):
    """Jogadores NA MÃO = que RECEBERAM cartas nesta mão (_hasCard). Sentados-fora /
    esperando têm hascard=0 e NÃO entram — senão um assento vazio entre o SB e o BB
    quebraria a ordem das posições (visto ao vivo: s1/s7 com hascard=0 fora da mão)."""
    return [p for p in (players or []) if p.get('uid') and p.get('hascard')]


def assign_positions(occupied_ids, dealer, sbseat, bbseat):
    """Rotula os assentos ATIVOS (ids numéricos do protobuf) com as posições RangeLab,
    ancorando no DEALER (botão), em ordem horária, com os rótulos canônicos (_CORE) —
    igual table_reading.dealer_button.derive_positions (labels=('SB','BB')+_CORE[-n:-2];
    dealer=BTN por último; heads-up: dealer=SB).

    Ancora no DEALER, NÃO no SB: o botão está SEMPRE num jogador ativo (confiável),
    enquanto `_nowSmallBlindSeat`/`_nowBigBlindSeat` do protobuf podem ficar STALE num
    assento que acabou de bustar (visto no HU: sb apontava p/ um assento fora da mão
    -> abstinha). Cross-check LEVE com o bbseat quando ele está ativo. Devolve {} se
    não der (dealer ausente/contagem inválida) — aí abstém, nunca chuta posição."""
    ids = sorted(set(occupied_ids))
    n = len(ids)
    if n < 2 or n > 9 or dealer not in ids:
        return {}
    i = ids.index(dealer)
    if n == 2:
        order, labels = [ids[i], ids[(i + 1) % n]], ('SB', 'BB')   # HU: o dealer é o SB
    else:
        order = ids[i + 1:] + ids[:i + 1]          # dealer por ÚLTIMO (BTN)
        labels = ('SB', 'BB') + _CORE[-n:-2]
    pos = dict(zip(order, labels))
    # cross-check leve: se o BB do protobuf está ATIVO e não bate, descarta (não chuta).
    # (se o bbseat também estiver stale/fora dos ativos, ignora e confia no dealer.)
    if bbseat in ids and pos.get(bbseat) != 'BB':
        return {}
    return pos


def hero_seat(players):
    """O assento do HERO = o único com 2 cartas FACE-UP (decodificáveis). None se
    nenhum/ambíguo (0 ou >1 com 2 cartas -> não dá p/ saber)."""
    cand = [p for p in (players or [])
            if len(decode_cards(p.get('cards') or [])) == 2]
    return cand[0].get('seat') if len(cand) == 1 else None


def seat_to_id_from_entry(entry):
    """{seat_key: uid} no MESMO esquema de chaves de build_table_state ('hero' p/ o assento do
    hero, 'seatN' p/ os vilões) — p/ casar com state['positions']/['seats']. P1(b): alimenta o
    villain_stats SHADOW (ponte uid->exploit_db). {} se não der p/ resolver o hero."""
    if not isinstance(entry, dict):
        return {}
    players = _active(entry.get('players'))
    hs = hero_seat(players)
    out = {}
    for p in players:
        uid = p.get('uid')
        if uid is None:
            continue
        out['hero' if p['seat'] == hs else 'seat%s' % p['seat']] = uid
    return out


def build_table_state(entry, table_key=None):
    """(table_state, hero_cards) pronto p/ advise_from_reading, ou (None, motivo).

    table_state = {positions:{seat_key->pos, 'hero'->pos}, seats:{seat_key->
    {stack_bb, occupied}}, bets:[{seat, bet_bb}], phase}. O hero usa a chave
    literal 'hero' (exigida por advise_from_reading/from_table_state)."""
    if not isinstance(entry, dict):
        return None, 'ENTRY_INVALIDO'
    table = entry.get('table') or {}
    bb = bb_chips(table)
    if bb is None:
        return None, 'SB_DESCONHECIDO'
    players = _active(entry.get('players'))
    if len(players) < 2:
        return None, 'POUCOS_JOGADORES'
    hs = hero_seat(players)
    if hs is None:
        return None, 'HERO_CARDS_UNKNOWN'          # mesma semântica do OCR
    pos_by_seat = assign_positions([p['seat'] for p in players],
                                   table.get('dealer'), table.get('sbseat'), table.get('bbseat'))
    if not pos_by_seat or hs not in pos_by_seat:
        return None, 'POSICOES_INCONSISTENTES'     # não chuta -> abstém

    def key(p):
        return 'hero' if p['seat'] == hs else 'seat%s' % p['seat']

    positions, seats, bets = {}, {}, []
    for p in players:
        k = key(p)
        positions[k] = pos_by_seat[p['seat']]
        stack = p.get('stack')
        seats[k] = dict(stack_bb=(float(stack) / bb if isinstance(stack, (int, float)) else None),
                        occupied=True, source='protobuf')
        bet = p.get('bet')
        bets.append(dict(seat=k, bet_bb=(float(bet) / bb if isinstance(bet, (int, float)) else 0.0)))

    hero_cards = decode_cards(next(p['cards'] for p in players if p['seat'] == hs))
    # POS-FLOP por MEMORIA (Eduardo 19/11): board + to_call + pote vindos do protobuf
    # (emitir_seats). to_call é EXATO; pote é derivado (carry+bets); board = RoundStartBRC.
    board_ints = [x for x in (table.get('board') or [])
                  if isinstance(x, int) and 2 <= (x & 0xff) <= 14]
    board_cards = decode_cards(board_ints) if board_ints else []
    n = len(board_cards)
    # BLINDAGEM board PARCIAL (Eduardo 04/12): 1-2 cartas = estado IMPOSSÍVEL no poker (frame capturado
    # no meio da escrita do emitter). Decidir nele = misplay (rua pós-flop lida como anterior pelo
    # len(board)). ABSTÉM -> re-lê no próximo tick; nunca decide em board quebrado. LEI "abstém se incerto".
    if n in (1, 2):
        return None, 'BOARD_PARCIAL_len%d' % n
    street = ('RIVER' if n >= 5 else 'TURN' if n == 4 else 'FLOP' if n == 3 else 'PREFLOP')
    tocall, pot = table.get('tocall'), table.get('pot')
    to_call_bb = (round(float(tocall) / bb, 2) if isinstance(tocall, (int, float)) and tocall > 0 else None)
    # DERIVA DE RESERVA (Eduardo 19/11): quando o emissor NÃO dá o tocall pós-flop, calcula do
    # protobuf = MAIOR aposta − aposta do HERO (as apostas por assento são EXATAS). Mata o
    # to_call=None que quebrava mãos ENFRENTANDO aposta (JJ/ATs: spot=None -> "bet" confuso ->
    # NO_BET_PANEL / mis-fold). 0.0 é válido (nada a pagar -> pode dar check).
    if to_call_bb is None and bets:
        _maxbet = max(b['bet_bb'] for b in bets)
        _herobet = next((b['bet_bb'] for b in bets if b['seat'] == 'hero'), 0.0)
        to_call_bb = round(max(0.0, _maxbet - _herobet), 2)
    pot_bb = (round(float(pot) / bb, 2) if isinstance(pot, (int, float)) and pot else None)
    # INICIATIVA + TIPO DE POTE p/ o PÓS-FLOP (P1 cabeamento — Eduardo 26/11): LIGA o motor
    # agressivo que JÁ existe no advise_postflop mas chegava MORTO pelo PPPoker — aggressor=None
    # -> _hia None -> c-bet-RANGE do flop desligada E o gate anti-donk forçava CHECK (postflop_advisor
    # ~969/~925). Espelha o que suprema_state.to_table_state já faz (lá o agressor vem do _pf_max_bet
    # rastreado cross-frame).
    #   aggressor='hero' quando o ÚLTIMO ato do hero é bet/raise (_actionType==7): no INSTANTE da
    #   decisão do hero ele ainda NÃO agiu nesta rua, então o `act` dele reflete a última ação de rua
    #   anterior = o raise pré-flop. Sinal SEGURO de iniciativa num único snapshot (se fosse só caller,
    #   act==3). O agressor-VILÃO NÃO é derivável com segurança de um snapshot (o `act` do vilão é
    #   sobrescrito pela ação da rua corrente) -> fica None (= comportamento atual, conservador).
    #   [[enum _actionType: 1=fold 2=check 3=call 7=bet/raise 8=postSB 9=postBB 10=postAnte]]
    _hero_p = next((p for p in players if p['seat'] == hs), None)
    _hero_uid = _hero_p.get('uid') if _hero_p else None
    # INICIATIVA CROSS-FRAME (P1 — Eduardo 26/11, robustez): rastreia o agressor pré-flop ENTRE
    # frames (espelha suprema_state.preflop_aggressor_seat). Mata a perda de iniciativa do caminho
    # STATELESS: um hero que deu RAISE pré chega ao pós com aggressor='hero' de forma confiável e
    # alcança a c-bet de range — mesmo que o `act` do hero neste snapshot já não seja 7. O tracker
    # alimenta-se deste frame e devolve o UID do último raiser pré conhecido.
    _hero_sig = (tuple(hero_cards) if hero_cards else None, table.get('dealer'))
    _agg_uid = _INITIATIVE.observe(table_key, bb=bb, hero_uid=_hero_uid, hero_sig=_hero_sig,
                                   dealer=table.get('dealer'), board_len=n, players=players)
    if _agg_uid is not None:
        if _agg_uid == _hero_uid:
            aggressor = 'hero'                              # hero foi o PFR -> iniciativa
        else:
            # agressor VILÃO conhecido -> rótulo de posição do assento dele (igual à Suprema:
            # pos_by_seat.get(_pfa)); _hia=False no advisor -> hero defende (linha passiva correta).
            _agg_seat = next((p['seat'] for p in players if p.get('uid') == _agg_uid), None)
            aggressor = pos_by_seat.get(_agg_seat) if _agg_seat is not None else None
    else:
        # SEM rastro cross-frame (agente entrou no pós, ou captura de 1 snapshot/offline): mantém a
        # heurística conservadora de 1 frame — act==7 do hero = iniciativa (ele ainda não agiu nesta
        # rua, então o `act` reflete o raise pré). Preserva o comportamento legado quando não há série.
        aggressor = 'hero' if (_hero_p and _hero_p.get('act') == 7) else None
    # pot_type: MULTIWAY quando >2 jogadores NA MÃO (igual à Suprema: 'multiway' if len(in_hand)>2).
    # HU -> None (single_raised/unknown tratados pelo advisor). villain_line (probe/delayed/bet-check-bet)
    # exige rastreio cross-frame de check-check por rua (o _street_bet stateful da Suprema), que o
    # caminho protobuf STATELESS não tem -> None explícito (lacuna relatada, não chuta).
    # P0-2 (3bet pot): multiway domina (>2 na mão); senão HU com >=2 raises pré (cross-frame) = three_bet.
    # Espelha suprema_state/hand_history. Stateless pode SUBcontar (conservador); nunca superconta.
    _pf_raises = _INITIATIVE.preflop_raises(table_key)
    pot_type = ('multiway' if len(players) > 2
                else ('three_bet' if _pf_raises >= 2 else None))
    villain_line = None
    state = dict(positions=positions, seats=seats, bets=bets, phase='mid',
                 source='protobuf', scope=('POSTFLOP_PROTOBUF' if n >= 3 else 'PREFLOP_PROTOBUF'),
                 board=board_cards, street=street, aggressor=aggressor, pot_type=pot_type,
                 villain_line=villain_line,
                 to_call={'to_call_bb': to_call_bb}, pot={'pot_bb': pot_bb})
    return state, hero_cards


def advise_from_protobuf(entry, advisor, table_key=None, **kwargs):
    """Decide o PRÉ-FLOP a partir do estado protobuf, pelo MESMO roteamento do OCR
    (advise_from_reading). Devolve o dict do advisor, ou uma ABSTENÇÃO explícita
    {status:'ABSTAIN', reason} quando o estado não dá p/ decidir (sem chutar).

    `table_key` identifica a mesa p/ o rastreio CROSS-FRAME da iniciativa pré-flop
    (multi-mesa: cada mesa tem seu próprio agressor); None usa o `room` do entry."""
    if table_key is None:
        table_key = entry.get('room') if isinstance(entry, dict) else None
    state, hero_or_reason = build_table_state(entry, table_key=table_key)
    if state is None:
        return dict(status='ABSTAIN', reason=hero_or_reason, source='protobuf')
    board = state.get('board') or []
    if len(board) >= 3:
        # POS-FLOP por memória: board/to_call/pote EXATOS -> advise_postflop (não OCR).
        from postflop_advisor import advise_postflop
        import postflop_sizing
        # CABEAMENTO P1 (Eduardo 26/11): passa INICIATIVA (aggressor), TIPO DE POTE (pot_type) e CAMPO
        # MOLE (soft_field) p/ o advise_postflop — igual ao caminho da Suprema (suprema_state ~545). Sem
        # isto o PPPoker ficava passivo: nunca c-betava range no flop e over-foldava 2º par (campo DURO).
        # soft_field = campo MOLE do Eduardo (play money que sobre-blefa) no início; FT/bolha = conservador.
        _stage = kwargs.get('stage', 'mid')
        _soft = _stage in ('early', 'mid', 'pre_itm')
        _mode = kwargs.get('mode', 'chip_ev')

        # P0-3 (equity viva): deriva o villain_range dos ranges pré-flop JÁ CALIBRADOS do advisor
        # (open/flat por posição) — NÃO inventa. Só HU single-raised rende range; 3bet/multiway/sem
        # nó -> None (Fase 1, equity=None como antes). Antes o PPPoker passava villain_range=None SEMPRE
        # -> equity=None -> buckets nuts/strong/value mortos ao vivo.
        from preflop_context import villain_range_from_state
        _vr, _vr_meta = villain_range_from_state(advisor, state, mode=_mode, stage=_stage)

        # P1(b) villain_stats SHADOW: um CLOSURE roda o advise_postflop + enforce; o
        # villain_stats_shadow decide se passa o stat do vilão (ARMED) ou None (SHADOW/OFF) e loga
        # cobertura/delta. INVARIANTE: em shadow/off a decisão viva = advise_postflop(villain_stats=None),
        # idêntica ao legado (follow-up b do P1 — ADITIVO, não arma por default).
        def _advise(_vstats):
            a = advise_postflop(state, hero_or_reason, board, street=state.get('street'),
                                mode=_mode, stage=_stage,
                                aggressor=state.get('aggressor'), pot_type=state.get('pot_type'),
                                villain_line=state.get('villain_line'), soft_field=_soft,
                                villain_range=(_vr or None), narrow_range=True,
                                villain_stats=_vstats)
            if isinstance(a, dict):
                a['villain_range_source'] = _vr_meta if _vr else {'reason': _vr_meta}
                _hs = (state.get('seats', {}).get('hero') or {}).get('stack_bb')
                postflop_sizing.enforce(a, pot_bb=(state.get('pot') or {}).get('pot_bb'),
                                        stack_bb=_hs, spr=a.get('spr'))
            return a

        import villain_stats_shadow
        try:
            _s2i = seat_to_id_from_entry(entry)
            _db = villain_stats_shadow.load_db()
        except Exception:                                   # noqa: BLE001 — ponte nunca derruba o vivo
            _s2i, _db = {}, {}
        adv, _ = villain_stats_shadow.apply(
            site='pppoker', table_key=(entry.get('room') or 'mesa'),
            state=state, hero=hero_or_reason, board=board,
            seat_to_id=_s2i, db=_db, advise_fn=_advise)
    else:
        adv = advisor.advise_from_reading(state, hero_or_reason, **kwargs)
    if isinstance(adv, dict):
        # carrega as cartas EXATAS (protobuf) na decisão -> o executor/contrato usam a
        # leitura da memória, não a do OCR (que pode ter falhado).
        adv.setdefault('hero_cards', hero_or_reason)
        adv['perception'] = 'protobuf'
    return adv
