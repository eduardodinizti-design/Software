"""Percepção AO VIVO da SUPREMA (Cocos/V8) via protocolo de REDE -> table_state genérico.

A Suprema fala com o servidor por WebSocket sobre TLS em JSON de TEXTO PURO (recon 20/11,
ver research/suprema_cocos/SUPREMA_PROTOCOL.md). Este módulo consome esses JSONs já
parseados (um por `feed_json`) e mantém o estado da mão VIVA, convertível no MESMO
`table_state` que `PreflopAdvisor.advise_from_reading` consome — decidido pelo MESMO
cérebro/roteamento/cobertura do PPPoker. Análogo a protobuf_state. READ-ONLY.

Schema (do recon):
  gameinfo.game_info: {dealer_seat, shared_cards:[int], pot, state}
  moveturn/prompt.game_seat: uid -> {seat, coins(=STACK atrás), cards, chips(=apostado), sitout, role}
      HERÓI = assento com `cards` de CÓDIGOS REAIS; oponente = null/[0,0] (oculto).
  prompt.gamer_prompt: {fold,check,call,raise,all_in,bet} — true(disp)/null(não)/string-range(raise).
  carta: decode REAL = rank=code%16 (2..14), suit=code//16 (1..4) — provado 31/31 showdowns
  (ver nvt-suprema-cartas-maior-59). NÃO é rank*4+suit (scheme antigo lia rank E naipe errados).
  STACK = coins ; aposta = chips. bb em fichas vem da stake da mesa (bb_chips).
"""
from __future__ import annotations

from protobuf_state import assign_positions, _CORE

ROLE_SB, ROLE_BB = 82, 93        # roles do stream na POSTAGEM (ancoram o cross-check de posição)
ROLE_FOLD = 40                   # role do stream quando o jogador FOLDOU a mão (confirmado por transição no dump cru 03/12)


def _positions_from_blinds(ids, sb_seat, bb_seat):
    """Posições ANCORADAS nos BLINDS VERDADEIROS (role 82/93 do stream = verdade terreno),
    imune a assento vazio/dealer mal-lido (bug 24/11: vazio deslocava a posição -> a SB que
    completa 1bb era mal-rotulada e virava LIMPER FANTASMA -> open 2x inflava p/ 3x no first-in).
    SB=sb_seat (1º, sentido horário por índice de assento), BB logo após; BTN por último.
    Devolve {} se inconsistente (o caller cai no assign_positions por dealer / abstém)."""
    ids = sorted(set(ids))
    n = len(ids)
    if n < 2 or n > 9 or sb_seat not in ids or bb_seat not in ids:
        return {}
    i = ids.index(sb_seat)
    order = ids[i:] + ids[:i]                      # SB 1º, horário, BTN por último
    if n >= 3 and order[1] != bb_seat:             # BB tem que ser o próximo ATIVO horário
        return {}
    labels = (('SB', 'BB') + _CORE[-n:-2]) if n > 2 else ('SB', 'BB')
    return dict(zip(order, labels))

_RANKS = {2: '2', 3: '3', 4: '4', 5: '5', 6: '6', 7: '7', 8: '8', 9: '9',
          10: 'T', 11: 'J', 12: 'Q', 13: 'K', 14: 'A'}
# Naipe = code//16 ∈ {1,2,3,4}. LETRAS CONFIRMADAS AO VIVO (22/11, leitura sincronizada e
# ANCORADA no hero_uid): 1=♦ (4♦ em K♣4♦), 2=♣ (K♣), 3=♥ (3♥ em J♠3♥), 4=♠ (J♠); reforçado
# por um showdown de FLUSH todo naipe 2. rank=code%16 também confirmado ao vivo (K,4,J,3).
# Nada mais provisório.
_SUITS = {1: 'd', 2: 'c', 3: 'h', 4: 's'}


def decode_card(code):
    """Código int da Suprema -> 'As'/'Td'/... ; None se oculto/inválido ([0,0], null).
    Encoding REAL: rank=code%16 (2..14), suit=code//16 (1..4). Provado 31/31 showdowns
    (ver nvt-suprema-cartas-maior-59). Os códigos antes tidos como '>59 revelados' são só o
    naipe 4 — cartas normais. Fora da faixa (rank/suit inválidos) = None (nunca chuta)."""
    if not isinstance(code, int) or code <= 0:
        return None                     # 0 / [0,0] / null = carta oculta
    rank, suit = code % 16, code // 16
    if rank in _RANKS and suit in _SUITS:
        return _RANKS[rank] + _SUITS[suit]
    return None


def decode_cards(codes):
    """Lista de códigos -> lista de strings; descarta ocultas. [0,0]/null viram []."""
    if not isinstance(codes, list):
        return []
    out = [decode_card(c) for c in codes]
    return [c for c in out if c]


UNKNOWN_CARD = '??'


def decode_board(codes):
    """Board DECODIFICADO POR POSIÇÃO: carta real quando decodifica; '??' (DESCONHECIDA, NÃO
    chutada) p/ código oculto/inválido. Preserva a CONTAGEM de cartas
    da rua — sem isso o board fica curto, o emissor PULA turn/river e DROPA o betting -> a mão
    não fecha o saldo (chip_imbalance) e é rejeitada do banco. Ver nvt-suprema-net-hook-funciona."""
    if not isinstance(codes, list):
        return []
    return [decode_card(c) or UNKNOWN_CARD for c in codes]


def parse_raise_range(s):
    """'range,4000,27900,2X,4000,3X,8000,4X,12000' -> {min, max, presets:{'2X':4000,...}}.
    Devolve None se não for string de range."""
    if not isinstance(s, str) or not s.startswith('range'):
        return None
    parts = s.split(',')
    out = {'min': None, 'max': None, 'presets': {}}
    try:
        out['min'] = float(parts[1]); out['max'] = float(parts[2])
    except (IndexError, ValueError):
        pass
    i = 3
    while i + 1 < len(parts):
        try:
            out['presets'][parts[i]] = float(parts[i + 1])
        except ValueError:
            pass
        i += 2
    return out


def parse_prompt(gp):
    """gamer_prompt -> {actions:set(acoes legais), call_amount, raise_range}. true=disponível,
    null=não, string=range (raise). Vazio se nenhuma ação (não é a vez do herói)."""
    out = {'actions': set(), 'call_amount': None, 'raise_range': None}
    if not isinstance(gp, dict):
        return out
    for act, v in gp.items():
        if v is None:
            continue
        if act in ('raise', 'bet') and isinstance(v, str):
            # PÓS-FLOP usa a chave 'bet' (sem aposta anterior) com presets de POTE
            # (1/2 POT, 2/3 POT, 1 POT); pré/facing-bet usa 'raise' (2X/3X/4X). Ambos são
            # string de range -> alimentam raise_range (o executor clica o mesmo botão Apostar/Aumentar).
            out['actions'].add(act); out['raise_range'] = parse_raise_range(v)
        elif act == 'call' and isinstance(v, (int, float)) and not isinstance(v, bool):
            # CUIDADO: em Python isinstance(True, int) é True. A Suprema manda call=True
            # (booleano = "pode pagar"), NÃO o valor. Tratar True como número dava
            # call_amount=1.0 -> to_call=0.0bb (bug 21/11). Booleano cai no ramo genérico
            # abaixo (vira ação legal) e o to_call é DERIVADO das apostas.
            out['actions'].add('call'); out['call_amount'] = float(v)
        elif v is True or isinstance(v, (int, float, str, dict)):
            out['actions'].add(act)
    return out


class SupremaTable:
    """Estado vivo de UMA mesa da Suprema, alimentado por mensagens JSON via `feed_json`."""

    def __init__(self, bb_chips=None, hero_uid=None):
        self.bb_chips = bb_chips          # fichas por BIG BLIND (stake da mesa)
        self.hero_uid = hero_uid          # uid do herói (da raiz da msg; ID definitivo)
        self.reset()

    def reset(self):
        self.players = {}                 # seat -> {coins, chips, cards[str], sitout, uid}
        self.bb_live = None               # BB em fichas LIDO do gamestart (auto-ajusta por nível)
        self._counter = None              # game_counter da mão atual (p/ não resetar em gamestart redundante)
        self._hand_seats = set()          # assentos DISTRIBUÍDOS nesta mão (posição estável, não desliza ao foldar)
        self.dealer_seat = None
        self.board = []
        self.pot_chips = None
        self.state = None
        self.hero_seat = None
        self.prompt = {'actions': set(), 'call_amount': None, 'raise_range': None}
        self.hero_turn_active = False     # True SÓ na vez do herói (prompt real liga; countdown de vilão desliga)
        self._turn_seat = None            # último countdown.seat visto (assento no relógio) — diagnóstico
        self.mtt = {}                     # contexto do torneio lido do game_info (p/ ICM + bounty)
        self.mtt_bb = None                # BB EXATO do game_info.blinds (autoridade sobre role-derive)
        self._street_bet = {}             # por RUA pós-flop (3/4/5): max chips_round visto = detecta check-check (villain_line)
        self._pot_at_street = {}          # pote (fichas) no INÍCIO de cada rua pós-flop (antes da ação) -> hero_size_line
        self._derived_pot_used = None     # P0 leitura 15/12: pote DERIVADO pré-flop exposto numa leitura (p/ validar vs oficial)
        self._pot_divergences = 0         # nº de vezes que o pot oficial divergiu do derivado (oficial GOVERNA; só métrica)

    def _reset_hand(self):
        """Nova mão: zera cartas/board/pot/prompt (mantém bb, hero_uid e os stacks)."""
        for p in self.players.values():
            p['cards'] = []
            p['role'] = 0        # zera o FOLD da mão anterior (role==40) p/ não vazar p/ a nova mão (active_seats)
        self.board, self.pot_chips, self.state, self.hero_seat = [], None, None, None
        self.prompt = {'actions': set(), 'call_amount': None, 'raise_range': None}
        self.hero_turn_active = False     # nova mão: ninguém na vez até o 1º prompt real
        self._turn_seat = None
        self._hand_seats = set()          # nova mão: reconta os assentos distribuídos
        # INICIATIVA: quem fez o último RAISE pré-flop = agressor pré-flop. Dá a iniciativa ao
        # pós-flop (destrava c-bet-range/barril/ataque-scare, que são gated em aggressor='hero').
        self.preflop_aggressor_seat = None
        self._pf_max_bet = 0.0
        self._street_bet = {}             # zera o rastro de ação pós-flop por rua
        self._pot_at_street = {}          # zera o pote-início-de-rua (hero_size_line)
        self._derived_pot_used = None     # nova mão: zera o rastro do pote derivado (validação contínua)
        # BLINDS REAIS do stream (role 82=SB, 93=BB no gamestart): ancoram o cross-check de posição
        # p/ o assign_positions não deslocar (bug 24/11: assento vazio -> BB mal-rotulado -> o post
        # de 1bb virava LIMPER FANTASMA -> open 2x inflava p/ iso 3x no first-in).
        self.sb_seat = None
        self.bb_seat = None

    # ---- ingestão ----
    def feed_json(self, msg):
        """Consome UMA mensagem JSON já parseada ({route,uid?,event,data,...}). Ignora ruído."""
        if not isinstance(msg, dict):
            return
        # uid na RAIZ da mensagem = o herói (a quem o servidor endereça o prompt/cartas).
        if msg.get('uid') is not None:
            self.hero_uid = msg['uid']
        ev = msg.get('event')
        data = msg.get('data') or {}
        if ev == 'gamestart':
            # Só reseta a mão quando o game_counter MUDA (mão nova). A Suprema manda
            # gamestart REDUNDANTE em rajada (counter=None e repetidos); resetar nesses
            # APAGAVA as cartas do herói já recebidas no prompt de 'deal' -> a vez chegava
            # sem cartas -> HERO_CARDS_UNKNOWN -> abstenção (bug 21/11). Mesma regra do builder.
            c = (data.get('game_info') or {}).get('game_counter')
            if c is not None and c != self._counter:
                self._counter = c
                self._reset_hand()
            self._update_blinds(data.get('game_seat'))
        # BOARD DEFASADO (morte pós-flop 15/12 — condição Camille V2b, "board velho"): o board
        # (shared_cards) vinha SÓ de `gameinfo`, mas o `moveturn`/`prompt` que ABRE a vez da rua nova
        # JÁ carrega o board novo (replay 4dKd: o moveturn das 22:19:21 traz 4 cartas + relógio no
        # herói; o `gameinfo` com 4 cartas só chega ~22:19:45). Ignorar o board do moveturn mantinha o
        # board VELHO por dezenas de segundos -> a assinatura do spot seguia a da rua anterior (já
        # decidida) e a vez passava. Agora, fora do `gameinfo`, ingere SÓ o board (nunca o pote: o pote
        # tem o tratamento P0 próprio — antecipá-lo quebraria o fallback pré-flop).
        if ev == 'gameinfo':
            self._gameinfo(data.get('game_info') or {})
        elif isinstance(data.get('game_info'), dict):
            self._ingest_board(data['game_info'])
        if isinstance(data.get('kodata'), list):
            self._kodata(data['kodata'])
        elif ev in ('moveturn', 'prompt'):
            if isinstance(data.get('game_seat'), dict):
                self._seats(data['game_seat'])
        if ev == 'prompt' and isinstance(data.get('gamer_prompt'), dict):
            self.prompt = parse_prompt(data['gamer_prompt'])
        # TURN-GATE. Bug 29/11 (ao vivo, 2 contas): o `prompt` do herói ficava STALE — o servidor NEM
        # SEMPRE manda o prompt-vazio de limpeza, então legal_actions() seguia CHEIO por dezenas de
        # `moveturn` de vilão (até 22 seguidos) -> o agente re-clicava FORA DA VEZ (caía no chat).
        # MORTE PÓS-FLOP 15/12: o conserto de 29/11 usava `countdown.seat` como INTERRUPTOR (desligava
        # a vez quando o relógio ia a um vilão), mas o relógio é RUIDOSO — pula p/ um vilão DURANTE a
        # vez REAL do herói (replay 4dKd: 22:19:21 prompt no herói + board do turn; 22:19:43
        # countdown.seat=1 de vilão com o prompt ABERTO e NÃO agido) -> a vez morria e a mão passava
        # ~46s sem decisão.
        # REGRA (condição Camille V1 15/12): o relógio é SÓ CONSULTIVO (gate de LIGAR). Ele NÃO desliga
        # mais a vez. A vez LIGA com um `prompt` de ações REAIS cujo relógio NÃO aponta comprovadamente
        # um vilão (o servidor só manda as ações legais ao PEDIR a ação; a Suprema oferece PRÉ-AÇÃO com
        # o relógio num vilão -> não liga, LEI "clica só na vez"). A vez SÓ TERMINA por PROVA POSITIVA:
        # prompt zerado (herói agiu), troca de rua (_gameinfo), mão nova (_reset_hand) ou gameover.
        # Ver legal_actions() e [[nvt-click-so-na-vez-henrique]].
        cd = data.get('countdown')
        cd_seat = cd.get('seat') if isinstance(cd, dict) else None
        if isinstance(cd_seat, int):
            self._turn_seat = cd_seat      # sinal CONSULTIVO (gate de LIGAR); NUNCA desliga a vez
        if ev == 'prompt':
            if self.prompt.get('actions'):
                _ts = self._turn_seat
                if _ts is None or _ts < 0 or (self.hero_seat is not None and _ts == self.hero_seat):
                    self.hero_turn_active = True
            else:
                # PROVA POSITIVA de FIM da vez: prompt ZERADO (sem ações) = a janela de ação do herói
                # FECHOU (herói agiu / tempo passou). Não depende do relógio.
                self.hero_turn_active = False
        # O relógio só CONFIRMA a vez (nunca a mata — V1): se aponta o HERÓI e há um prompt ABERTO com
        # ações, é a vez. Handoff pré-ação->vez observado nos dumps (29/11, 02/12): o servidor manda a
        # pré-ação com o relógio num VILÃO (o prompt-ON acima NÃO liga) e depois SÓ MOVE o relógio p/ o
        # herói, sem reenviar o prompt. LIGAR nessa direção é BENIGNO (o oposto da morte pós-flop, que
        # era DESLIGAR quando o relógio ia a um vilão).
        if (isinstance(cd_seat, int) and self.hero_seat is not None
                and cd_seat == self.hero_seat and self.prompt.get('actions')):
            self.hero_turn_active = True
        if ev in ('gameover', 'handover', 'gameResult', 'settle'):
            self.board, self.pot_chips, self.state = [], None, None
            self.prompt = {'actions': set(), 'call_amount': None, 'raise_range': None}
            self.hero_turn_active = False
            self._turn_seat = None

    def _kodata(self, kd):
        """Eventos de KO: `reward` = metade da CABEÇA da vítima (cash ganho). A menor reward vista
        = KO de cabeça FRESCA -> base da cabeça do torneio = 2×min(reward). (O campo seat.bounty é
        o cash ACUMULADO, 0 p/ fresco; a CABEÇA de um jogador = base + acumulado.)"""
        for e in kd:
            if not isinstance(e, dict):
                continue
            r = e.get('reward')
            if isinstance(r, (int, float)) and r > 0:
                prev = self.mtt.get('_min_reward')
                if prev is None or r < prev:
                    self.mtt['_min_reward'] = float(r)
                    self.mtt['bounty_base'] = round(2.0 * float(r), 4)

    def _ingest_board(self, gi):
        """Ingere SÓ o board (shared_cards) — de `gameinfo` E dos `moveturn`/`prompt` que já trazem o
        board da rua nova (board defasado 15/12). NÃO toca pote/dealer/validação: o pote tem o
        tratamento P0 (fallback pré-flop) e NÃO pode ser antecipado por aqui."""
        if isinstance(gi.get('shared_cards'), list):
            nb = decode_cards(gi['shared_cards'])
            if len(nb) >= len(self.board):   # board só CRESCE na mão: ignora leitura PARCIAL do flop (2 de 3)
                if len(nb) > len(self.board):
                    # NOVA rua = PROVA POSITIVA de fim da vez anterior (V1 15/12): com o relógio agora
                    # só consultivo, a vez LIGADA na rua anterior sobreviveria à troca de rua e deixaria
                    # o agente decidir a rua nova ANTES do prompt dela (clique fora da vez = regressão
                    # 29/11). Desliga aqui; o `prompt` da rua nova religa quando for de fato a vez.
                    self.hero_turn_active = False
                    if isinstance(self.pot_chips, (int, float)):
                        # fotografa o pote ANTES da ação (pot_chips ainda é o do FIM da rua anterior =
                        # pote-início da nova rua). hero_size_line.
                        self._pot_at_street[len(nb)] = self.pot_chips
                self.board = nb

    def _gameinfo(self, gi):
        if gi.get('dealer_seat') is not None:
            self.dealer_seat = gi['dealer_seat']
        self._ingest_board(gi)
        if isinstance(gi.get('pot'), (int, float)):
            # VALIDAÇÃO CONTÍNUA (P0 leitura 15/12, condição Camille): o pot OFICIAL GOVERNA sempre.
            # Se uma leitura usou o DERIVADO pré-flop nesta mão, registra o delta vs o oficial que
            # chega agora e conta a divergência (decisão sobre derivado que se prove torto APARECE no log).
            _official = float(gi['pot'])
            _du = self._derived_pot_used
            if _du is not None and abs(_official - _du) > 1e-9:
                self._pot_divergences += 1
                try:
                    print('[POT-VALID] derivado=%.0f oficial=%.0f delta=%+.0f (divergencias=%d) -> oficial governa'
                          % (_du, _official, _official - _du, self._pot_divergences), flush=True)
                except Exception:
                    pass
            self._derived_pot_used = None   # consumido: só compara até o 1º oficial da mão
            self.pot_chips = _official
        if gi.get('state') is not None:
            self.state = gi['state']
        # Contexto MTT: BB EXATO + dados de ICM/bounty (vivos, pagos, avgStack, nível, tipo).
        # blinds = big blind (fichas); autoridade sobre a derivação por role.
        if isinstance(gi.get('blinds'), (int, float)) and gi['blinds'] > 0:
            self.mtt_bb = float(gi['blinds'])
        for src, dst in (('smallblinds', 'sb'), ('blinds', 'bb'), ('blindsLevel', 'level'),
                         ('avgStack', 'avg_stack'), ('playerCount', 'players_left'),
                         ('totalPlayerCount', 'players_total'), ('mttprizecount', 'places_paid'),
                         ('rebuy', 'rebuys'), ('addon', 'addons'), ('remainTables', 'tables_left'),
                         ('type', 'type'), ('nextAnteFix', 'next_ante')):
            if gi.get(src) is not None:
                self.mtt[dst] = gi[src]
        # STACK INICIAL detectado NO COMEÇO: o avgStack é MÍNIMO no início (antes dos bustes
        # elevarem a média); no nível 1 sem bustes, avgStack == stack inicial EXATO. Guarda o
        # MENOR avgStack visto + o nível em que ocorreu (ss_level=1 => exato). Reseta em novo torneio.
        av = gi.get('avgStack')
        if isinstance(av, (int, float)) and av > 0:
            cur = self.mtt.get('starting_stack')
            if cur is None or av < cur:
                self.mtt['starting_stack'] = float(av)
                self.mtt['ss_level'] = gi.get('blindsLevel')
        if isinstance(gi.get('game_seat'), dict):
            self._seats(gi['game_seat'])

    def _seats(self, game_seat):
        # Quantos assentos têm 2 cartas REAIS face-up AGORA. Em jogo normal só o HERÓI mostra
        # cartas (=1); num all-in/showdown os vilões viram face-up (>1). Guard do fallback sem
        # uid: só ancora o herói quando há UMA mão face-up — senão um reveal SEQUESTRARIA o
        # hero_seat p/ um vilão (bug: li KK de vilão em all-in vs AK antes do 1º prompt).
        revealed = sum(1 for _s, q in game_seat.items()
                       if isinstance(q, dict) and len(decode_cards(q.get('cards') or [])) == 2)
        for _uid, p in game_seat.items():
            if not isinstance(p, dict):
                continue
            seat = p.get('seat')
            if seat is None:
                continue
            self._hand_seats.add(seat)     # distribuído nesta mão (p/ posição não deslizar quando gente folda)
            cards = decode_cards(p.get('cards') or [])
            rec = self.players.setdefault(seat, {})
            uid = p.get('uid')
            if uid is not None:
                rec['uid'] = uid
            if isinstance(p.get('coins'), (int, float)):
                rec['coins'] = float(p['coins'])
            if isinstance(p.get('chips'), (int, float)):
                rec['chips'] = float(p['chips'])
            if isinstance(p.get('chips_round'), (int, float)):
                rec['chips_round'] = float(p['chips_round'])   # aposta da RUA (reseta por street)
                # INICIATIVA PRÉ-FLOP: o ÚLTIMO a raisar (chips_round acima do BB e do topo visto
                # nesta mão) é o agressor pré-flop -> iniciativa no pós-flop. Só no pré (board vazio;
                # no pós o chips_round é da rua corrente e não deve sobrescrever a iniciativa).
                if not self.board:
                    _bbv = self.bb()
                    _cr = rec['chips_round']
                    if _bbv and _cr > _bbv + 1e-9 and _cr > getattr(self, '_pf_max_bet', 0.0) + 1e-9:
                        self._pf_max_bet = _cr
                        self.preflop_aggressor_seat = seat
                else:
                    # PÓS-FLOP (Eduardo 24/11): rastreia a aposta da RUA p/ derivar villain_line
                    # (probe/delayed/bet-check-bet). chips_round reseta por rua, então max==0 no fim
                    # da rua = CHECK-CHECK (confiável). `first` = 1º assento visto pondo fichas na rua
                    # (bettor/agressor da rua) — usado só p/ o bet-check-bet.
                    _st = len(self.board)                 # 3=flop, 4=turn, 5=river
                    _cr = rec['chips_round']
                    _sb = self._street_bet.setdefault(_st, {'max': 0.0, 'first': None, 'first_amt': 0.0})
                    if _cr > 1e-9:
                        if _cr > _sb['max'] + 1e-9:
                            _sb['max'] = _cr
                        if _sb['first'] is None:
                            _sb['first'] = seat
                            _sb['first_amt'] = _cr      # tamanho da 1ª aposta da rua (do agressor) p/ hero_size_line
            # BOUNTY PKO: valor CRU da cabeça (unidade escalada do stream; a TELA mostra em
            # fichas) + nº de KOs do jogador. A conversão cru->fichas é calibrada na tela
            # (suprema_bounty.BOUNTY_CHIP_SCALE). Guarda o cru aqui; a matemática fica fora.
            if isinstance(p.get('bounty'), (int, float)):
                rec['bounty_raw'] = float(p['bounty'])
            if isinstance(p.get('ko'), (int, float)):
                rec['ko'] = int(p['ko'])
            if 'sitout' in p:
                rec['sitout'] = bool(p.get('sitout'))
            rec['role'] = p.get('role')
            if len(cards) == 2:                 # cartas reais presentes -> guarda (persistem na mão)
                rec['cards'] = cards
            elif 'cards' not in rec:
                rec['cards'] = []
            # HERÓI: assento do hero_uid (DEFINITIVO). O fallback por "2 cartas reais" vale SÓ
            # enquanto o uid é DESCONHECIDO — senão uma REVELAÇÃO de oponente (showdown/all-in)
            # SEQUESTRA o hero_seat e o Henrique lê a mão do vilão (bug 21/11: tinha 8d3c, leu 6d8s).
            if self.hero_uid is not None:
                if uid == self.hero_uid:
                    self.hero_seat = seat
            elif len(cards) == 2 and revealed == 1:
                self.hero_seat = seat

    def _update_blinds(self, game_seat):
        """Lê o BB (em fichas) do gamestart: role 93 = BIG BLIND, role 0 = ante; bb = chips do
        BB menos o ante (igual ao suprema_hand_builder). Atualiza self.bb_live só com valor
        positivo (mantém o último bom) — assim o BB acompanha o aumento de nível sozinho."""
        if not isinstance(game_seat, dict):
            return
        by_role = {}
        for _u, p in game_seat.items():
            if isinstance(p, dict) and p.get('seat') is not None:
                by_role.setdefault(p.get('role'), []).append(float(p.get('chips') or 0))
                # captura o assento do SB (82) e BB (93) na POSTAGEM (set-once por mão) p/ ancorar
                # o cross-check de posição. Os roles mudam quando o jogador age, então pega o 1º.
                if p.get('role') == ROLE_SB and self.sb_seat is None:
                    self.sb_seat = p['seat']
                elif p.get('role') == ROLE_BB and self.bb_seat is None:
                    self.bb_seat = p['seat']
        ante = min(by_role[0]) if by_role.get(0) else 0.0
        bb_chips = by_role.get(93)                      # role 93 = BB
        if bb_chips:
            bb = max(bb_chips) - ante
            if bb > 0:
                self.bb_live = bb

    # ---- conversão p/ o cérebro ----
    def bb(self):
        # BB EXATO do game_info.blinds tem prioridade máxima (autoridade); depois o derivado
        # por role do gamestart; por fim a semente bb_chips.
        if isinstance(self.mtt_bb, (int, float)) and self.mtt_bb > 0:
            return float(self.mtt_bb)
        if isinstance(self.bb_live, (int, float)) and self.bb_live > 0:
            return float(self.bb_live)
        if isinstance(self.bb_chips, (int, float)) and self.bb_chips > 0:
            return float(self.bb_chips)
        return None

    def active_seats(self):
        # ATIVOS = sentados, NÃO sit-out e que NÃO FOLDARAM a mão (role != 40). Sem o filtro de
        # fold, TODO spot pós-flop contava todos os sentados -> virava multiway N-way -> o motor
        # (postflop_advisor) BLOQUEAVA c-bet/semi-blefe (>2 opp) + penalidade de equity enorme ->
        # check/fold (só ~3% de agressão pós-flop ao vivo; cérebro certo, INPUT mentiroso).
        # role==40=FOLDOU confirmado por transição no dump cru (replay_suprema_raw).
        # Ver [[nvt-posflop-multiway-active-seats-0312]].
        return [s for s, p in self.players.items()
                if not p.get('sitout') and p.get('role') != ROLE_FOLD]

    def seat_to_id(self):
        """{seat_key: uid} no MESMO esquema de chaves de to_table_state ('hero' p/ o hero, 'seatN'
        p/ os vilões) — p/ a ponte uid->exploit_db do villain_stats SHADOW (P1(b)). {} se nenhum uid.
        OBS: o uid da Suprema pode viver num ESPAÇO DE ID diferente do da DB (construída do PPPoker);
        a cobertura logada é exatamente o que diz se os uid batem — Eduardo valida ao vivo."""
        out = {}
        for seat, p in self.players.items():
            uid = p.get('uid')
            if uid is None:
                continue
            out['hero' if seat == self.hero_seat else 'seat%s' % seat] = uid
        return out

    def legal_actions(self):
        """Ações legais do herói na vez atual (p/ a EXECUÇÃO/Fase 2). Vazio = não é a vez.
        GATED por hero_turn_active (prompt real liga; countdown.seat de vilão desliga): sem isto o
        prompt STALE fazia o agente agir FORA DA VEZ (clique no chat). Ver feed_json (bug 29/11)."""
        if not self.hero_turn_active:
            return set()
        return set(self.prompt.get('actions') or set())

    def _derived_preflop_pot(self):
        """PRÉ-FLOP (P0 leitura 15/12): pote EXATO quando o game_info.pot ainda não chegou.
        = Σ chips_round(assentos DA MÃO) + nextAnteFix × nº-de-jogadores-da-mão.
        O ante conta SÓ quem está na mão (`_hand_seats` = quem postou ante), NUNCA os assentos da
        mesa. Devolve (derived|None, n_ante, ante_total, bets_chips); None se derivado <= 0."""
        n_ante = len(self._hand_seats)
        _ante = self.mtt.get('next_ante')
        ante_total = (float(_ante) * n_ante) if isinstance(_ante, (int, float)) else 0.0
        bets_chips = sum(float(self.players[s]['chips_round'])
                         for s in self._hand_seats
                         if isinstance(self.players.get(s, {}).get('chips_round'), (int, float)))
        derived = bets_chips + ante_total
        return (derived if derived > 0 else None), n_ante, ante_total, bets_chips

    def to_table_state(self):
        """(table_state, hero_cards) p/ advise_from_reading, ou (None, motivo)."""
        bb = self.bb()
        if bb is None:
            return None, 'BB_DESCONHECIDO'
        active = self.active_seats()
        # SIT-OUT (LEI Eduardo, nvt-regra-sitout-nunca-walk): o jogador SIT-OUT sai dos ATIVOS
        # (auto-folda a blind), mas a MÃO ainda existe — p/ o override "nunca dar WALK a sit-out"
        # o estado precisa ser montado mesmo num blind-war onde o(s) defensor(es) estão TODOS
        # sit-out (active cai a 1). Conta os sit-out NO gate de nº de jogadores.
        sitout_others = [s for s, p in self.players.items()
                         if p.get('sitout') and s != self.hero_seat]
        in_hand = set(active) | set(sitout_others)
        if self.hero_seat is not None:
            in_hand.add(self.hero_seat)
        if len(in_hand) < 2:
            return None, 'POUCOS_JOGADORES'
        if self.hero_seat is None or self.hero_seat not in self.players:
            return None, 'HERO_CARDS_UNKNOWN'
        hero_cards = list(self.players[self.hero_seat].get('cards') or [])
        if len(hero_cards) != 2:
            return None, 'HERO_CARDS_UNKNOWN'
        if self.hero_seat not in active:
            active.append(self.hero_seat)
        # Posição ANCORADA nos assentos DISTRIBUÍDOS na mão (união monotônica), não nos
        # ATIVOS do momento: senão o rótulo DESLIZA quando gente folda (BB virava SB na rua).
        # inclui os ATIVOS no conjunto de posições (senão um assento ativo que não entrou em
        # _hand_seats fica sem posição -> KeyError, engolido pelo run_live -> decisão some).
        dealt = sorted(self._hand_seats | set(active) | set(sitout_others) | {self.hero_seat})
        # POSIÇÃO ancorada nos BLINDS VERDADEIROS (role 82/93) primeiro — imune a assento vazio/
        # dealer mal-lido (mata o limper fantasma -> open 3x do first-in). Só cai no assign_positions
        # (dealer) se os blinds forem desconhecidos/inconsistentes; esse ainda cross-checa o BB.
        _sbs, _bbs = getattr(self, 'sb_seat', None), getattr(self, 'bb_seat', None)
        pos_by_seat = (_positions_from_blinds(dealt, _sbs, _bbs)
                       or assign_positions(dealt, self.dealer_seat, _sbs, _bbs))
        if not pos_by_seat or self.hero_seat not in pos_by_seat:
            return None, 'POSICOES_INCONSISTENTES'

        def key(seat):
            return 'hero' if seat == self.hero_seat else 'seat%s' % seat

        positions, seats, bets = {}, {}, []
        for seat in active:
            if seat not in pos_by_seat:          # guarda à prova de KeyError (nunca estoura a decisão)
                continue
            p = self.players[seat]
            k = key(seat)
            positions[k] = pos_by_seat[seat]
            coins = p.get('coins')
            seats[k] = dict(stack_bb=(coins / bb if isinstance(coins, (int, float)) else None),
                            occupied=True, source='suprema', sitout=bool(p.get('sitout')),
                            bounty_raw=p.get('bounty_raw'), ko=p.get('ko'))
            # bet da RUA = chips_round (reseta por street -> to_call certo no PÓS-FLOP);
            # fallback p/ chips quando chips_round ausente (pré-flop o ante cancela, dá igual).
            _cr = p.get('chips_round')
            _bet = float(_cr if isinstance(_cr, (int, float)) else (p.get('chips') or 0.0))
            bets.append(dict(seat=k, bet_bb=round(_bet / bb, 4)))

        n = len(self.board)
        # BLINDAGEM board PARCIAL (Eduardo 04/12): 1-2 cartas = estado IMPOSSÍVEL -> abstém (frame
        # parcial; re-lê no próximo tick). Paralelo ao guard do protobuf_state. LEI "abstém se incerto".
        if n in (1, 2):
            return None, 'BOARD_PARCIAL_len%d' % n
        street = ('RIVER' if n >= 5 else 'TURN' if n == 4 else 'FLOP' if n == 3 else 'PREFLOP')
        # to_call: prioriza o valor EXATO do prompt (a vez do herói); senão deriva das apostas.
        # RECONCILIAÇÃO 02/12 (achado nº3): quando o servidor OFERECE check e NÃO oferece call, não há
        # NADA a pagar -> to_call=0, ignorando a derivação max_bet-hero_bet (STALE entre ruas: dava 3.75
        # num spot de check grátis -> cérebro planejava check mas o log/gate commit_authority via 3.75,
        # desincronizado). Mesma autoridade do _checking_is_free (prompt manda). Só mexe no caso check-
        # sem-call; o estado-velho 'check E call juntos' cai no ramo normal (não tocado) e segue blindado.
        _pacts = self.prompt.get('actions') or set()
        if isinstance(self.prompt.get('call_amount'), (int, float)):
            to_call_bb = round(self.prompt['call_amount'] / bb, 2)
        elif ('check' in _pacts) and ('call' not in _pacts):
            to_call_bb = 0.0
        else:
            max_bet = max((b['bet_bb'] for b in bets), default=0.0)
            hero_bet = next((b['bet_bb'] for b in bets if b['seat'] == 'hero'), 0.0)
            to_call_bb = round(max(0.0, max_bet - hero_bet), 2)
        # POTE (P0 leitura 15/12): oficial manda; na falta dele FECHA o pote só no PRÉ-FLOP, exato,
        # pelas apostas que o estado já rastreia + antes (o game_info.pot chega com atraso no início da
        # mão). PÓS-FLOP a derivação é não-confiável (replay mediu 13x/0.01x) -> mantém None e o advisor
        # abstém por CANNOT_COMPUTE_POT_ODDS (melhor que inventar pote). pot_source marca a procedência.
        if isinstance(self.pot_chips, (int, float)):
            pot_chips_eff, pot_source = self.pot_chips, 'official'
        elif not self.board:                 # PRÉ-FLOP sem pote oficial -> deriva exato (ver _derived_preflop_pot)
            _derived, _, _, _ = self._derived_preflop_pot()
            if _derived is not None:
                pot_chips_eff, pot_source = _derived, 'derived_preflop'
                self._derived_pot_used = _derived   # validação contínua: compara vs o oficial quando chegar
            else:
                pot_chips_eff, pot_source = None, None
        else:                                  # PÓS-FLOP sem oficial -> None (abstém; não inventa)
            pot_chips_eff, pot_source = None, None
        pot_bb = (round(pot_chips_eff / bb, 2) if isinstance(pot_chips_eff, (int, float)) else None)
        # SIT-OUT exposto SEM quebrar posição: posições dos VILÕES sit-out ainda na mão (os
        # ATIVOS/`positions` seguem só com os não-sit-out, p/ não alterar o que o cérebro vê no
        # multiway). `sitout_positions` alimenta o override "nunca dar WALK a sit-out"; `hero_sitout`
        # é o flag do PRÓPRIO hero (p/ log/tratamento posterior).
        sitout_positions = sorted({pos_by_seat[s] for s in sitout_others if s in pos_by_seat})
        hero_sitout = bool(self.players.get(self.hero_seat, {}).get('sitout'))
        # INICIATIVA + TIPO DE POTE p/ o pós-flop: resolve o agressor pré-flop (assento->rótulo
        # 'hero'/posição) e marca multiway. Sem isto o advise_postflop recebia aggressor=None ->
        # _hia=None -> TODO o motor de c-bet-range/barril/ataque-scare ficava morto -> passivão.
        _pfa = getattr(self, 'preflop_aggressor_seat', None)
        aggressor = ('hero' if _pfa == self.hero_seat else pos_by_seat.get(_pfa)) if _pfa is not None else None
        pot_type = 'multiway' if len(in_hand) > 2 else None
        # VILLAIN_LINE (Eduardo 24/11): deriva a LINHA pós-flop p/ LIGAR probe/delayed/bet-check-bet
        # (antes ficavam MORTAS ao vivo: villain_line=None). Base = CHECK-CHECK por rua (max
        # chips_round==0, confiável pois reseta por rua) + quem foi o PFR. Conservador: só seta no
        # padrão CLARO; senão None (comportamento atual). HU só (multiway não entra nessas linhas).
        villain_line = None
        _sb = getattr(self, '_street_bet', {})
        # TRAVA ANTI-SPEW: só afirma "check-check" se a rua foi OBSERVADA (há entrada em _sb[rua]).
        # Se o estado nunca viu o flop (pulou pro turn), NÃO inventa checked_through -> villain_line
        # None (seguro). Idem o 'flop teve aposta' do bet-check-bet exige o flop observado com max>0.
        _flop_cc = (3 in _sb and _sb[3].get('max', 0.0) <= 1e-9)   # flop OBSERVADO e check-check
        _flop_bet = (3 in _sb and _sb[3].get('max', 0.0) > 1e-9)   # flop OBSERVADO com aposta
        _turn_cc = (4 in _sb and _sb[4].get('max', 0.0) <= 1e-9)   # turn OBSERVADO e check-check
        _hero_pfr = (_pfa is not None and _pfa == self.hero_seat)
        if len(in_hand) <= 2:                                      # só heads-up
            if street == 'TURN' and _flop_cc:
                # flop check-check: hero=PFR -> DELAYED c-bet; vilão=PFR (check back) -> PROBE
                villain_line = 'delayed' if _hero_pfr else 'checked_back'
            elif street == 'RIVER' and _hero_pfr and _flop_bet and _turn_cc:
                villain_line = 'checked_turn'                      # hero c-betou flop, checou turn -> valor fino
        # HERO_SIZE_LINE (Eduardo 04/12, lição AsQs): a FRAÇÃO que o HERÓI apostou por rua passada
        # (big/small) -> o cérebro lê o range do vilão pelo NOSSO size (betei big e ele pagou = range
        # FORTE = blefa MENOS; betei small e ele pagou = range CAPADO = blefa MAIS). Só HU. Só conta a
        # PRÓPRIA aposta do hero (`first`==hero + `first_amt`) e SÓ quando NÃO foi re-raisada (max≈first_amt):
        # se o vilão deu raise, o 'nós betamos e ele pagou' não vale (ele é o agressor) -> não classifica.
        hero_size_line = {}
        _pas = getattr(self, '_pot_at_street', {})
        if len(in_hand) <= 2 and self.hero_seat is not None:
            for _stn, _lbl in ((3, 'flop'), (4, 'turn')):
                _sbx = _sb.get(_stn)
                _pst = _pas.get(_stn)
                if (_sbx and _sbx.get('first') == self.hero_seat
                        and _sbx.get('first_amt', 0.0) > 1e-9
                        and _sbx.get('max', 0.0) <= _sbx.get('first_amt', 0.0) + 1e-9   # NÃO re-raisada
                        and isinstance(_pst, (int, float)) and _pst > 0):
                    _frac = _sbx['first_amt'] / _pst
                    hero_size_line[_lbl] = ('big' if _frac >= 0.55
                                            else ('small' if _frac <= 0.45 else 'mid'))
        # FASE 2 #4 (Eduardo 04/12): tomamos RAISE depois do NOSSO size-ALTO na rua CORRENTE -> o field
        # não blefa-raise size alto, continua só valor -> fold tranquilo (draw/marginal). Sinaliza quando
        # na rua atual: first==hero, nossa 1ª aposta era BIG (>=0.55 pote) E foi RE-RAISADA (max>first_amt).
        hero_raised_after_big = False
        _cur = len(self.board)
        if len(in_hand) <= 2 and self.hero_seat is not None and _cur >= 3:
            _sbc = _sb.get(_cur)
            _pstc = _pas.get(_cur)
            if (_sbc and _sbc.get('first') == self.hero_seat and _sbc.get('first_amt', 0.0) > 1e-9
                    and _sbc.get('max', 0.0) > _sbc.get('first_amt', 0.0) + 1e-9          # re-raisada
                    and isinstance(_pstc, (int, float)) and _pstc > 0
                    and _sbc['first_amt'] / _pstc >= 0.55):                               # nossa aposta era BIG
                hero_raised_after_big = True
        state = dict(positions=positions, seats=seats, bets=bets, phase='mid',
                     source='suprema', room='SupremaPoker', hand_id=self._counter, bb_chips=bb,
                     scope=('POSTFLOP_SUPREMA' if n >= 3 else 'PREFLOP_SUPREMA'),
                     board=list(self.board), street=street, aggressor=aggressor, pot_type=pot_type,
                     villain_line=villain_line, hero_size_line=(hero_size_line or None),
                     hero_raised_after_big=hero_raised_after_big,
                     legal_actions=sorted(self.legal_actions()),
                     to_call={'to_call_bb': to_call_bb}, pot={'pot_bb': pot_bb, 'source': pot_source},
                     sitout_positions=sitout_positions, hero_sitout=hero_sitout,
                     mtt=dict(self.mtt))
        return state, hero_cards


def _table_is_pko(table):
    """True se a mesa é PKO (caça de bounty faz sentido): o stream expôs bounty_base (de um KO) OU
    algum assento tem bounty_raw (o servidor só manda 'bounty' em torneio de cabeça)."""
    try:
        if isinstance((table.mtt or {}).get('bounty_base'), (int, float)):
            return True
        return any(isinstance(p.get('bounty_raw'), (int, float)) for p in table.players.values())
    except Exception:
        return False


def _auto_calibrate_bounty_scale(table, head_fraction, starting_stack):
    """Calibra o scale cru->fichas do bounty (se ainda não) pela estrutura: starting_stack + a cabeça
    FRESCA crua (bounty_base = 2×menor reward de KO). Sem um dos dois (ex. nenhum KO ainda), não força."""
    try:
        import suprema_bounty
        if suprema_bounty.BOUNTY_CHIP_SCALE:
            return                                         # já calibrado
        ss = starting_stack if isinstance(starting_stack, (int, float)) else (table.mtt or {}).get('starting_stack')
        base = (table.mtt or {}).get('bounty_base')        # cabeça fresca crua (precisa de >=1 KO visto)
        if isinstance(ss, (int, float)) and isinstance(base, (int, float)) and ss > 0 and base > 0:
            sc = suprema_bounty.scale_from_structure(ss, base, head_fraction=head_fraction)
            if sc:
                suprema_bounty.set_scale(sc)
    except Exception:
        pass


_FASE12_CAVEATS = frozenset({
    'SEMI_BLUFF_DEEP_POLAR_BIG', 'CBET_VS_BB_SIZE_1_3', 'RIVER_THIRD_BARREL',
    'RIVER_BLUFF_RANGE_CAPADO', 'RIVER_BLUFF_CAMPO_DURO', 'RIVER_BLUFF_POLAR',
    'FOLD_VS_RAISE_APOS_SIZE_ALTO'})


def _capture_fase12(state, advice):
    """AUTO-CAPTURA (LEI nvt-metodo-teste-autocaptura): grava o spot toda vez que o hero_size_line
    deriva OU um caveat da Fase 1/2 (barril deep / leitura por size) dispara ao vivo, p/ conferência
    posterior sem reprocessar. Gated por env NVT_FASE12_CAPTURE (só o agente VIVO liga; o replay/offline
    fica mudo, sem poluir). READ-ONLY, nunca derruba o vivo. Ver [[nvt-posflop-barril-deep-size-read-0412]]."""
    import os
    if not os.environ.get('NVT_FASE12_CAPTURE') or not isinstance(advice, dict):
        return
    try:
        cavs = [c for c in (advice.get('caveats') or []) if c in _FASE12_CAVEATS]
        hsl = state.get('hero_size_line')
        hra = state.get('hero_raised_after_big')
        if not (cavs or hsl or hra):
            return
        import json
        import time
        rec = dict(ts=time.strftime('%Y-%m-%dT%H:%M:%S'),
                   hand_id=state.get('hand_id'), street=state.get('street'),
                   board=list(state.get('board') or []),
                   pos=(state.get('positions') or {}).get('hero'),
                   hero=list(advice.get('hero_cards') or []),
                   recommended=advice.get('recommended'), fraction=advice.get('fraction'),
                   hero_size_line=hsl, hero_raised_after_big=hra,
                   fase_caveats=cavs, pot_bb=(state.get('pot') or {}).get('pot_bb'),
                   to_call_bb=(state.get('to_call') or {}).get('to_call_bb'), pid=os.getpid())
        path = os.path.join('logs', 'shadow', 'fase12_fires.jsonl')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception:                                    # noqa: BLE001 — captura nunca derruba o vivo
        pass


def advise_from_suprema(table, advisor, *, hunt_bounty=False, head_fraction=0.5,
                        starting_stack=None, **kwargs):
    """Decide a partir do estado vivo da Suprema, pelo MESMO roteamento do OCR/protobuf.
    `table` é um SupremaTable alimentado. Devolve o dict do advisor, ou {status:'ABSTAIN'}.

    BOUNTY PKO AUTO (hunt_bounty): em pko/pko_icm, calcula a CABEÇA (base+acumulado, lida do stream)
    por vilão via suprema_bounty e injeta no call-off do advisor — `state['bounties']={seat: head_bb}`
    + `bounty_bb`=cabeça fresca. Substitui o --bounty-bb MANUAL: o alvo bountiado curto que a gente
    cobre passa a precisar de MENOS equity (caça). Default off até validar ao vivo (LEI: não armar
    sem green)."""
    state, hero_or_reason = table.to_table_state()
    if state is None:
        return dict(status='ABSTAIN', reason=hero_or_reason, source='suprema')
    # AUTO-ARMA A CAÇA DE BOUNTY (Eduardo 24/11): detecta PKO pelo PRÓPRIO stream e LIGA hunt_bounty +
    # pko_icm + calibra o scale — sem precisar de flag. Antes a caça ficava PARADA no default (chip_ev,
    # hunt off): os dados entravam mas o cérebro ignorava. Sinal de PKO = bounty_base (lido de um KO) OU
    # algum assento com bounty_raw (o stream só manda 'bounty' em PKO). Preserva um pko/pko_icm explícito.
    if not hunt_bounty and _table_is_pko(table):
        hunt_bounty = True
        if kwargs.get('mode') not in ('pko', 'pko_icm'):
            # STAGE decide (Eduardo 24/11 — "caçar mais wide no early"): early/mid = `pko` (chip-EV +
            # bounty, SEM aperto de ICM = caça mais larga); bolha/reta final = `pko_icm` (ICM entra).
            _stg = str(kwargs.get('stage', 'mid')).lower()
            kwargs['mode'] = 'pko_icm' if _stg in ('ft', 'bubble') else 'pko'
        if starting_stack is None:
            starting_stack = table.mtt.get('starting_stack')
        _auto_calibrate_bounty_scale(table, head_fraction, starting_stack)
    # PÓS-FLOP (board>=3): religa o MOTOR PÓS-FLOP (23/11). ANTES a Suprema decidia TODO pós-flop com
    # lógica PRÉ-FLOP (advise_from_reading) -> supervalorizava underpair (ex. QQ em K-alto virava
    # call-off premium -> perdeu ~50k, H2N #61). Espelha protobuf_state.advise_from_protobuf: board/
    # pote/to_call EXATOS do stream -> advise_postflop + postflop_sizing.enforce. SHADOW (validated=
    # False, heurístico) até homologar. Pré-flop segue idêntico (bounty/sitout são só pré-flop).
    board = state.get('board') or []
    if len(board) >= 3:
        from postflop_advisor import advise_postflop
        import postflop_sizing
        # CAMPO MOLE por STAGE (Eduardo 24/11): início (early/mid/pre_itm) = play money ruim que
        # SOBRE-blefa -> bluff-catch mais largo (paga o lixo deles). Bolha/reta final = ICM +
        # callstation value-heavy -> conservador. Modula o over-fold sem virar spew.
        _stage = kwargs.get('stage', 'mid')
        _soft = _stage in ('early', 'mid', 'pre_itm')
        _mode = kwargs.get('mode', 'chip_ev')

        # P1(b) villain_stats SHADOW: CLOSURE com advise_postflop + enforce + marcação de proveniência.
        # O villain_stats_shadow decide se passa o stat do vilão (ARMED) ou None (SHADOW/OFF) e loga
        # cobertura/delta. INVARIANTE: em shadow/off a decisão viva = villain_stats=None (idêntica ao legado).
        def _advise(_vstats):
            a = advise_postflop(state, hero_or_reason, board, street=state.get('street'),
                                mode=_mode, stage=_stage,
                                aggressor=state.get('aggressor'), pot_type=state.get('pot_type'),
                                villain_line=state.get('villain_line'), soft_field=_soft,
                                hero_size_line=state.get('hero_size_line'),
                                hero_raised_after_big=state.get('hero_raised_after_big', False),
                                villain_stats=_vstats)
            if isinstance(a, dict):
                _stk = (state.get('seats', {}).get('hero') or {}).get('stack_bb')
                postflop_sizing.enforce(a, pot_bb=(state.get('pot') or {}).get('pot_bb'),
                                        stack_bb=_stk, spr=a.get('spr'))
                a['source'] = 'suprema_postflop'
                a.setdefault('validated', False)        # heurístico -> shadow até homologar
                a.setdefault('hero_cards', hero_or_reason)
            return a

        import villain_stats_shadow
        try:
            _s2i = table.seat_to_id()
            # F14 P2: a Suprema lê a base da SUA população (uid Suprema), NUNCA a cash PPPoker
            # (populações não se misturam). Base ausente -> {} -> profile vazio -> comportamento
            # de hoje byte a byte. Em shadow/off (default) isto só muda a MEDIÇÃO de sombra; o
            # vivo segue advise_fn(None). O flip que alimenta decisão é flag (Eduardo).
            _db = villain_stats_shadow.load_db(filename=villain_stats_shadow.SUPREMA_DB)
        except Exception:                               # noqa: BLE001 — ponte nunca derruba o vivo
            _s2i, _db = {}, {}
        advice, _ = villain_stats_shadow.apply(
            site='suprema', table_key=state.get('hand_id') or state.get('room') or 'mesa',
            state=state, hero=hero_or_reason, board=board,
            seat_to_id=_s2i, db=_db, advise_fn=_advise)
        # Anti-over-fold por PREÇO BARATO (SHADOW): pendura cheap_call_shadow quando
        # um par folda a pot_odds baixíssimo; NÃO altera recommended. Homologar antes de armar.
        try:
            import postflop_cheap_defense
            postflop_cheap_defense.attach_cheap_defense_shadow(advice)
        except Exception:                               # noqa: BLE001 — ponte nunca derruba o vivo
            pass
        _capture_fase12(state, advice)                  # AUTO-CAPTURA Fase 1/2 (gated por env, só vivo)
        return advice
    if hunt_bounty and kwargs.get('mode') in ('pko', 'pko_icm'):
        try:
            import suprema_bounty
            hs = suprema_bounty.hunt(state, head_fraction=head_fraction, starting_stack=starting_stack)
            if hs.get('calibrated'):
                bts = {t['seat']: t['head_bb'] for t in hs.get('targets', []) if t.get('head_bb')}
                if bts:
                    state['bounties'] = bts                       # cabeça por vilão (BB-equiv)
                    kwargs.setdefault('bounty_bb', min(bts.values()))   # base = cabeça fresca
        except Exception:
            pass
    # F (Eduardo 30/11): injeta os stats de vilão no estado PRÉ-flop p/ o exploit_preflop/call-off usarem
    # NOSSA DB (hud_from_seats já filtra vilão com <30 mãos = ruído). SÓ quando ARMADO
    # (NVT_VILLAIN_STATS=armed) -> shadow/off ficam IDÊNTICOS ao legado (sem hud = cai na base). O pós-flop
    # tem a própria ponte (villain_stats_shadow). Best-effort: qualquer falha -> sem hud, nunca derruba.
    try:
        import villain_stats_shadow as _vss
        if _vss.mode() == 'armed':
            import field_live as _fl
            # F14 P2: base SUPREMA-only (uid Suprema), nunca a cash. SÓ em armed -> shadow/off
            # ficam IDÊNTICOS ao legado (sem hud = cai na base). Flag = Eduardo.
            _hud = _fl.hud_from_seats(table.seat_to_id(), _vss.load_db(filename=_vss.SUPREMA_DB))
            if _hud:
                state['hud'] = _hud
    except Exception:
        pass
    if advisor is None:
        # FAIL-CLOSED (Camille 15/12): pré-flop SEM cérebro ligado = NÃO há decisão -> ABSTÉM nomeado,
        # jamais crasha o agente (o pós-flop acima não usa advisor). Espelha o abstain de `state is None`
        # (linha ~708). LEI "abstém se incerto" / [[nvt-regra-master-sem-autonomia]].
        return dict(status='ABSTAIN', reason='ADVISOR_NONE', source='suprema',
                    caveats=['ADVISOR_NONE_FAIL_CLOSED'])
    advice = advisor.advise_from_reading(state, hero_or_reason, **kwargs)
    # ALARGAR O OPEN pra caçar (bounded): em spot de open com alvo curto bountiado coberto, promove
    # fold->raise só se o GTO já abre a mão em freq mista. O call largo já veio do call-off.
    if hunt_bounty and kwargs.get('mode') in ('pko', 'pko_icm') and state.get('bounties'):
        try:
            import bounty_open
            advice = bounty_open.widen_open(advice, state)
        except Exception:
            pass
    # NUNCA dar WALK a um jogador SIT-OUT (LEI Eduardo, nvt-regra-sitout-nunca-walk): se a
    # recomendação é FOLD e o único caminho é ceder a blind a defensor(es) SIT-OUT (que
    # auto-foldam), promove fold->raise (ROUBA). Bounded; não mexe se há oponente ATIVO vivo.
    try:
        import sitout_steal
        advice = sitout_steal.never_walk_sitout(advice, state)
        # PONTO 2 (Eduardo 24/11): outro jogador abriu com um BLIND sit-out (dead money) -> opener mais
        # largo -> re-stealamos mais largo (fold->3bet só se o GTO já 3beta misto). Bounded.
        advice = sitout_steal.widen_defense_vs_sitout(advice, state)
    except Exception:
        pass
    # SB-complete: JAMAIS foldar por poucos blinds (LEI Eduardo 25/11, pós-mortem): foldar KQo/A7o no
    # SB pagando <=0,75bb (complete vs BB, odds 5:1+) é a atrocidade. Promove fold->raise (se o GTO
    # abre misto) ou fold->complete. Bounded; só toca um FOLD no SB com to_call irrisório.
    try:
        import sb_complete
        advice = sb_complete.never_fold_sb_complete(advice, state)
    except Exception:
        pass
    # TRAP pré-flop (LEI Eduardo 24/11): premium (AA/KK/QQ) DEEP vs OPEN com resteal CURTO atrás que o
    # hero cobre -> FLAT em vez de 3bet (induz o short a shovar fraco; o hero atola dominando). Bounded.
    try:
        import trap_premium
        advice = trap_premium.trap_flat(advice, state, hero_or_reason)
    except Exception:
        pass
    # PORTÃO DE AUTORIDADE DE COMMIT (Eduardo 30/11, Fase 0): fecha a classe do crime Q6o/Q4o — PAGAR
    # ficha significativa SEM autoridade (nó validado/referência/call-off). Rebaixa o `call` sem
    # autoridade pro PISO SEGURO (fold) em vez de clicar às cegas; NÃO abstém. Carve-outs (LEIS) ficam
    # protegidos dentro de commit_authority (complete pequeno, premium, pós-flop). SÓ pré-flop: o pós-flop
    # retorna acima (board>=3) e tem trilha própria. Stampa a flag p/ o plan_action usar no jam->CALL.
    try:
        import commit_authority
        _tc = (state.get('to_call') or {}).get('to_call_bb')
        _hc = hero_or_reason if isinstance(hero_or_reason, (list, tuple)) else None
        if isinstance(advice, dict) and advice.get('status') == 'ADVICE':
            _auth = commit_authority.commit_authorized(advice, to_call_bb=_tc, hero_cards=_hc)
            advice['commit_authorized'] = _auth
            # Stampa TAMBÉM a STRING de autoridade p/ o shadow/auditoria (antes era só o booleano -> o
            # shadow logava authority=None e marcava call-off autorizado como fora_dos_trilhos falso).
            advice['authority'] = commit_authority.commit_authority_label(advice, to_call_bb=_tc, hero_cards=_hc)
            if not _auth and advice.get('recommended') == 'call':
                advice = dict(advice, recommended='fold', mix=[{'action': 'fold', 'frequency': 1.0}])
                advice.setdefault('caveats', []).append('SAFE_FLOOR_CALL_SEM_AUTORIDADE_FASE0')
                advice['commit_authorized'] = False
                advice['authority'] = 'SAFETY_NONCOMMIT'       # rebaixado pro piso seguro (fold)
    except Exception:
        pass
    # F19 — SEAM DE SOMBRA do consumo de TAG no PRÉ-FLOP (padrão F14, SÓ em shadow). Anexa
    # `advice['tag_preflop_shadow']` (a regra iso-vs-bote QQ+/AK + a classe medida) e loga no log
    # PRÓPRIO; NUNCA muta recommended/mix/sizing/roteamento (prova de invariância byte-a-byte).
    # off (NVT_TAG_PREFLOP=off) = no-op. Decisão/clique/ranges/decisoes.jsonl intocados. Nada arma.
    try:
        import tag_preflop_shadow as _tps
        _tps.attach_live_shadow(advice, state=state, hero_cards=hero_or_reason,
                                seat_to_id=table.seat_to_id())
    except Exception:                                   # noqa: BLE001 — sombra nunca derruba o vivo
        pass
    return advice
