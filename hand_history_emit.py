"""Emissor de HAND HISTORY no formato PokerStars-style que o Hand2Note importa
(espelha os .txt reais de C:\\Hand2Note4Hh\\PPPoker). Recebe uma mão estruturada (o
acumulador da fase 2 do tracker preenche a partir dos dados IL2CPP) e devolve o TEXTO.

PURO: só formata. Valida com `hand_history.parse_hand_histories` (round-trip).

Mão esperada (dict), fichas em CHIPS:
  hand_id, tournament_id, buyin='$30 USD', sb, bb, ante, datetime='YYYY/MM/DD H:MM:SS',
  club_id, table_tag='PPP_13745315 0', max_seats=8, button_seat=2,
  seats=[{seat,player,chips}], hero=<player>, hero_cards=['Qh','6h'],
  posts=[{player,kind('ante'|'sb'|'bb'),amount}],
  streets={'preflop':[{player,action,amount?,to?}], 'flop':[...], 'turn':[...], 'river':[...]},
  board={'flop':['Tc','Ac','3h'],'turn':['Qd'],'river':['2s']},
  uncalled=(amount,player)|None, collected=[{player,amount}], total_pot, rake=0,
  end_datetime,
  showdown=True|False|None   # None => INFERIDO (2+ jogadores não-foldaram chegam ao fim)
  shown=[{player,cards:['5c','4c'],desc?,mucked?}]  # cartas de VILÃO reveladas (se houver)

Showdown (recupera WTSD + resultado realizado do hero):
  Ao final da mão, se houve showdown, emite `*** SHOW DOWN ***` com linhas
  `NOME: shows [Xx Yx]` (ou `NOME: mucks hand [Xx Yx]`) SÓ para quem temos cartas —
  o hero (sempre) e vilões em `shown`. Vilão sem cartas conhecidas: linha OMITIDA
  (nunca inventa). O parser lê essas linhas (fallback de cartas do hero + marcador de
  showdown) e as linhas `collected`, tornando WTSD/resultado extraíveis.

  NÃO emitimos linhas `Seat N: ... folded/collected/showed` no SUMMARY: o parser
  (`hand_history._parse_block`) casa o regex `Seat N: NOME (...)` em TODA linha e
  re-registraria esses jogadores com stack 0 / nomes-lixo, corrompendo players/stacks.
  Os .txt reais da H2N também não trazem Seat no SUMMARY — só Total pot + Board.
"""
_STREETS = ('preflop', 'flop', 'turn', 'river')


def _cards(cs):
    return ' '.join(cs or [])


def _street_header(street, board):
    if street == 'flop':
        return '*** FLOP *** [%s]' % _cards(board.get('flop'))
    if street == 'turn':
        return '*** TURN *** [%s] [%s]' % (_cards(board.get('flop')), _cards(board.get('turn')))
    if street == 'river':
        return '*** RIVER *** [%s] [%s]' % (
            _cards((board.get('flop') or []) + (board.get('turn') or [])), _cards(board.get('river')))
    return None


def _action_line(a):
    p, act = a['player'], a['action']
    if act in ('folds', 'checks'):
        return '%s: %s' % (p, act)
    if act == 'calls':
        return '%s: calls %s' % (p, a['amount'])
    if act == 'bets':
        return '%s: bets %s' % (p, a['amount'])
    if act == 'raises':
        return '%s: raises %s to %s' % (p, a.get('amount', a.get('to')), a['to'])
    if act == 'all-in':
        return '%s: bets %s and is all-in' % (p, a['amount'])
    return '%s: %s' % (p, act)


def _players_in_hand(h):
    """Jogadores que PARTICIPARAM (postaram blind/ante ou agiram) — base para contar
    quem chegou ao showdown. Usa nomes já resolvidos (iguais aos `Seat N:`)."""
    seen = []
    for post in h.get('posts', []):
        if post.get('player') not in seen:
            seen.append(post['player'])
    for street in _STREETS:
        for a in h.get('streets', {}).get(street) or []:
            if a.get('player') not in seen:
                seen.append(a['player'])
    return seen


def _folded_players(h):
    folded = set()
    for street in _STREETS:
        for a in h.get('streets', {}).get(street) or []:
            if a.get('action') == 'folds':
                folded.add(a['player'])
    return folded


def _went_to_showdown(h):
    """True se a mão foi ao showdown. `h['showdown']` (bool) força o valor; senão INFERE:
    showdown = 2+ participantes NÃO foldaram (chegaram ao fim). Uma mão ganha por todo
    mundo foldar deixa 1 só e NÃO é showdown (WTSD do hero = False, corretamente)."""
    explicit = h.get('showdown')
    if explicit is not None:
        return bool(explicit)
    contenders = [p for p in _players_in_hand(h) if p not in _folded_players(h)]
    return len(contenders) >= 2


def _seat_of(h):
    return {s['player']: s['seat'] for s in h.get('seats', [])}


def _showdown_lines(h):
    """Linhas do bloco `*** SHOW DOWN ***` (sem o header). Emite `shows`/`mucks hand`
    só para quem temos cartas: o hero (sempre que soubermos) e vilões em `shown`. Ordem
    por assento. Vilão sem cartas = sem linha (não inventa)."""
    collected_players = {c['player'] for c in h.get('collected', [])}
    folded = _folded_players(h)
    seat = _seat_of(h)
    # mapa jogador -> (cards, mucked?, desc?)
    entries = {}
    hero, hero_cards = h.get('hero'), h.get('hero_cards')
    if hero and hero_cards and hero not in folded:
        # vencedor mostra; perdedor normalmente dá muck — ambos carregam as cartas, o que
        # recupera WTSD e as cartas do hero no parser de qualquer forma.
        entries[hero] = (list(hero_cards), hero not in collected_players, None)
    for sh in h.get('shown', []) or []:
        p = sh.get('player')
        if not p or not sh.get('cards') or p in folded:
            continue
        entries[p] = (list(sh['cards']), bool(sh.get('mucked')), sh.get('desc'))
    lines = []
    for p in sorted(entries, key=lambda n: seat.get(n, 1 << 30)):
        cards, mucked, desc = entries[p]
        verb = 'mucks hand' if mucked else 'shows'
        line = '%s: %s [%s]' % (p, verb, _cards(cards))
        if desc:
            line += ' (%s)' % desc
        lines.append(line)
    return lines


def emit_hand(h):
    """Devolve o texto da mão no formato do Hand2Note (uma mão).

    `room` é o token da sala no cabeçalho (`PPPoker`, `SupremaPoker`, `Xpoker`...). O
    parser do NvtTracker lê a sala desse token (`\\S+`), então a MESMA pipeline
    (acumulador→emit→sink→watcher) serve qualquer sala — só muda o `room`."""
    L = []
    room = h.get('room') or 'PPPoker'
    buyin = h.get('buyin', '$0 USD')
    L.append("%s Hand #%s:  Tournament #%s, %s Hold'em No Limit - Level  (%s/%s - Ante %s) - %s UTC"
             % (room, h['hand_id'], h.get('tournament_id', ''), buyin, h['sb'], h['bb'],
                h.get('ante', 0), h.get('datetime', '')))
    L.append("Table 'ClubId:%s,Table:%s' %d-max Seat #%d is the button"
             % (h.get('club_id', ''), h.get('table_tag', ''), h.get('max_seats', 8), h['button_seat']))
    for s in h['seats']:
        L.append('Seat %d: %s (%s in chips)' % (s['seat'], s['player'], s['chips']))
    for post in h.get('posts', []):
        kind = {'ante': 'the ante', 'sb': 'small blind', 'bb': 'big blind'}.get(post['kind'], post['kind'])
        L.append('%s: posts %s %s' % (post['player'], kind, post['amount']))
    L.append('*** HOLE CARDS ***')
    if h.get('hero') and h.get('hero_cards'):
        L.append('Dealt to %s [%s]' % (h['hero'], _cards(h['hero_cards'])))
    board = h.get('board', {})
    for street in _STREETS:
        acts = h.get('streets', {}).get(street) or []
        if street != 'preflop':
            if not board.get(street) and not acts:
                continue                       # rua não alcançada (sem board E sem ação)
            L.append(_street_header(street, board))   # emite se houve board OU ação (não dropa betting)
        for a in acts:
            L.append(_action_line(a))
    if h.get('uncalled'):
        amt, who = h['uncalled']
        L.append('Uncalled bet (%s) returned to %s' % (amt, who))
    if _went_to_showdown(h):
        sd = _showdown_lines(h)
        # Só emite o marcador quando há alguma carta revelável; sem isso o bloco ficaria
        # vazio e não agregaria sinal de WTSD (mão vai como não-showdown por falta de dado).
        if sd:
            L.append('*** SHOW DOWN ***')
            L.extend(sd)
    for c in h.get('collected', []):
        L.append('%s collected %s from pot' % (c['player'], c['amount']))
    L.append('*** SUMMARY ***')
    L.append('Total pot %s | Rake %s' % (h.get('total_pot', 0), h.get('rake', 0)))
    allb = [c for cs in (board.get('flop'), board.get('turn'), board.get('river')) for c in (cs or [])]
    if allb:
        L.append('Board [%s]' % _cards(allb))
    if h.get('end_datetime'):
        L.append('Hand ended at %s' % h['end_datetime'])
    return '\n'.join(L)
