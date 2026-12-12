"""Operar a mesa (passo 3) — lê, decide e CLICA Fold/Call/Check, com travas.

DEFAULT = DRY-RUN (não envia clique; só mostra a intenção). Com `--arm` usa o
cursor REAL, mas só clica com o BotControl em RUNNING. Começa PAUSADO: aperte
Ctrl+Alt+R para ARMAR, Ctrl+Alt+P para pausar (você assume), Ctrl+Alt+D desabilita.
Só Fold/Call/Check (clique único); Raise/Bet/all-in ficam de fora (sizing depois).
Uma ação por mão. Revalida na chegada e verifica o efeito.

Uso:
  python operar_mesa.py --hwnd 0x...              # dry-run (seguro)
  python operar_mesa.py --hwnd 0x... --arm        # arma (ainda precisa Ctrl+Alt+R)
"""
import argparse
import sys
import os
import time

import cv2

from table_reading.pipeline import configure_ocr
from table_reading.automatic_table_crops import detect_table_crops
from table_reading.action_buttons import read_action_buttons
from table_reading.hand_tracking import read_hand_id
from table_reading.community_cards import read_board
from table_advisor import advise_table
import bounty_reader

# Cache leve (TTL) do bounty AUTO-LIDO (logs/mtt_bounty.json, escrito pelo emissor). O
# flag --bounty-bb, se dado, tem precedência (override manual). Sem fonte -> None (cai no
# pko_icm sem desconto, como antes). Lei: o Henrique coleta o dado, não o Eduardo informa.
_BOUNTY_CACHE = {'v': None, 't': 0.0}


def _auto_bounty(manual, starting_stack=None, head_fraction=0.5, ttl=5.0):
    if manual is not None:
        return manual
    import time as _t
    now = _t.time()
    if now - _BOUNTY_CACHE['t'] > ttl:
        try:
            _BOUNTY_CACHE['v'] = bounty_reader.read_bounty_bb(
                starting_stack=starting_stack, head_fraction=head_fraction)
        except Exception:                        # noqa: BLE001 — nunca quebra o loop
            _BOUNTY_CACHE['v'] = None
        _BOUNTY_CACHE['t'] = now
    return _BOUNTY_CACHE['v']
from preflop_advisor import PreflopAdvisor
from preflop_context import PreflopAggressorTracker
from reader_cache import ReaderCache
from action_executor import ActionExecutor
from action_coordinator import DryRunInput, map_advice_to_action, decision_identity
from position_stabilizer import PositionStabilizer
from field_stabilizer import FieldStabilizer
from board_memory import BoardMemory
from screen_coords import rect_frame_to_screen
from raise_panel import target_multiplier, map_multiplier_to_preset, read_raise_panel
from raise_sequencer import RaiseSequencer
from cursor_input_win import WindowsCursorInput
from bot_control import BotControl, HotkeyListener, DISABLED, PAUSED, RUNNING
from window_capture_engine import WindowCaptureEngine
from table_discovery.pppoker import discover_pppoker
from status_overlay import StatusOverlay
from grade_reader import find_buyin_badges
from table_reading.tournament_end import detect_tournament_end
from table_reading.tournament import read_tournament
from table_reading.busted_table import detect_busted, BustedConfirmer
from tournament_metrics import record_tournament_end, parse_ranking
import field_live
import protobuf_state
import table_binding
import table_sticky_bind

_PB_STALE_S = 8.0   # estado protobuf mais velho que isso = ignorado (emissor re-emite a cada 2s)

# BINDING GRUDENTO pos->roomid (anti-crossing multi-mesa, atrás do flag --sticky-bind). Aprende
# por frame e reusa por posição; ver [[nvt-pppoker-sticky-bind]]. Estado por processo.
_STICKY = table_sticky_bind.StickyBinder()
_STICKY_FRAME = {'cycle': None, 'binds': {}, 'roomids': set(), 'n': 0}


def _sticky_batch(cycle, pos, crop_seats, fresh_map, n_crops):
    """Acumula o bind confiante deste crop no frame atual; quando o CICLO vira, descarrega o frame
    anterior no StickyBinder (observe) — assim ele aprende por frame e reusa no próximo (1 ciclo de
    lag, seguro). Não decide nada aqui; só alimenta o binder."""
    fr = _STICKY_FRAME
    if fr['cycle'] is None:
        fr['cycle'] = cycle
    elif cycle != fr['cycle']:
        _STICKY.observe(n_panels=fr['n'] or len(fr['binds']),
                        fresh_roomids=fr['roomids'], frame_binds=fr['binds'])
        fr['cycle'] = cycle
        fr['binds'] = {}
    ref, score = table_binding.best_crop_ref(crop_seats or {}, fresh_map)
    fr['binds'][pos] = (ref, score)
    fr['roomids'] = set(fresh_map)
    fr['n'] = n_crops


def _hero_turn_roomid(data, now):
    """roomid onde o PROTOCOLO diz ser a VEZ do hero (meta `_hero_turn` do emissor: actseat==
    heroseat), se fresco; senão None. Âncora anti-crossing: age só na mesa da vez (não na aparência)."""
    ht = (data or {}).get('_hero_turn') or {}
    ref = ht.get('ref')
    if ref is not None and (now - (ht.get('ts') or 0)) < _PB_STALE_S:
        return ref
    return None


def never_fold_free(recommended, br):
    """REGRA INVIOLÁVEL (Eduardo 18/11): NUNCA clicar FOLD tendo CHECK disponível.
    Se a recomendação é 'fold' e existe botão CHECK (to_call=0), devolve 'check'.
    Foldar de graça é sempre pior E dispara a popup 'tem certeza?' do PPPoker que
    cobre a mesa e TRAVA o Henrique. Vale pré e pós-flop. Caso contrário, não altera."""
    if (recommended == 'fold' and isinstance(br, dict)
            and br.get('status') == 'EXPERIMENTAL_BUTTON_ROW'
            and any(b.get('action') == 'CHECK' for b in (br.get('buttons') or []))):
        return 'check'
    return recommended


def _entry_hero_cards(entry):
    """Cartas do hero (strings, ex.: ['Ac','Ad']) de uma entry do estado protobuf,
    ou [] se não der p/ determinar. Usado p/ CASAR a mesa fresca com o crop atual."""
    try:
        players = entry.get('players') or []
        hs = protobuf_state.hero_seat(players)
        if hs is None:
            return []
        from ppp_cards import decode_cards as _dc
        for p in players:
            if p.get('seat') == hs:
                return _dc(p.get('cards') or [])
    except Exception:
        pass
    return []


def _match_fresh_table(fresh, match_hero, match_room, allow_room=True):
    """Escolhe a mesa fresca do protobuf que casa com o CROP atual, p/ NÃO cruzar
    mesas em multi-table (ver [[nvt-multitable-tiled-bug]]). Casa por sobreposição de
    carta do hero (>=1 carta igual às lidas por OCR no crop) ou, se as cartas do crop
    são desconhecidas e `allow_room`, pelo NOME DA SALA. Retorna a ÚNICA entry que casa,
    ou None (0 casamentos OU >1 ambíguo) -> o chamador usa OCR de reserva (nunca chuta).

    GUARDA MULTI-MESA (`allow_room=False`): a SALA/torneio NÃO é identidade ÚNICA por mesa
    (duas mesas do mesmo torneio/clube têm o MESMO nome). Se só a mesa ATIVA está fresca,
    casar por sala ligaria o crop errado à única fresca -> CRUZAMENTO silencioso (o pior
    erro). Logo, com >1 mesa na tela só vale sinal ÚNICO por mesa (carta do hero ou
    nameplate); sem ele, abstém (OCR reserva). A sala só amarra em single-table."""
    mh = {c for c in (match_hero or []) if c}
    if mh:
        hits = [e for e in fresh if mh & set(_entry_hero_cards(e))]
        return hits[0] if len(hits) == 1 else None
    if not allow_room:
        return None
    mr = (match_room or '').strip().upper()
    if mr:
        hits = [e for e in fresh if (e.get('room') or '').strip().upper() == mr]
        return hits[0] if len(hits) == 1 else None
    return None


def _protobuf_advice(advisor, mode, stage='mid', estado_path=None,
                     match_hero=None, match_room=None, n_crops=1, crop_seats=None,
                     pos=None, cycle=None, use_sticky=False):
    """Conselho PRE-FLOP **ou PÓS-FLOP** a partir do estado PROTOBUF (logs/estado_mesa.json;
    board/to_call/pote da MEMÓRIA via emitir_seats), ou None se não houver estado seguro.

    BINDING por NAMEPLATE (`crop_seats`): amarra ESTE crop ao ref do protobuf cujos NOMES de
    jogador casam com os nameplates lidos na tela — robusto, NÃO depende da carta do hero
    (resolve o HERO_CARDS_UNKNOWN multi-mesa). Se amarrar, usa ESSE ref. Senão cai no
    fallback: SINGLE-TABLE (n_crops<=1, 1 fresca) usa a única; MULTI exige casamento por
    carta/sala (nunca cruza). players=9 (tamanho real vira posições via derive)."""
    import json as _json
    try:
        path = estado_path or find_data('estado_mesa.json')
        with open(path, encoding='utf-8') as f:
            data = _json.load(f)
    except Exception:
        return None
    now = time.time()
    # Filtra a mesa FANTASMA "?" (leitura malformada intermitente do emissor: sbseat gigante,
    # maxraise absurdo) — senão o protobuf abstém à toa, caindo no OCR fraco.
    fresh_map = {key: e for key, e in (data or {}).items()
                 if key != '?' and isinstance(e, dict) and (now - (e.get('ts') or 0)) < _PB_STALE_S
                 and isinstance((e.get('table') or {}).get('sb'), (int, float))}
    fresh = list(fresh_map.values())
    if not fresh:
        return None
    # STICKY (multi-mesa, atrás de --sticky-bind): alimenta o binder por frame e PREFERE o roomid
    # grudado nesta posição (reusa quando o OCR do nameplate falha; invalida em re-tile; abstém se
    # incerto). OFF por padrão -> comportamento idêntico ao atual (zero regressão single-table).
    sel = None
    sel_ref = None
    if use_sticky and pos is not None and cycle is not None:
        _sticky_batch(cycle, pos, crop_seats, fresh_map, n_crops)
        _rid = _STICKY.roomid_for(pos, fresh_roomids=list(fresh_map))
        if _rid is not None and _rid in fresh_map:
            sel, sel_ref = fresh_map[_rid], _rid
    # 1) BINDING ROBUSTO por nameplate (multi-mesa): acha o ref deste crop pelos nomes.
    if sel is None and crop_seats:
        _ref = table_binding.bind_crop_to_ref(crop_seats, fresh_map)
        if _ref is not None:
            sel, sel_ref = fresh_map[_ref], _ref
    # 2) Fallback sem binding (sem nameplates legíveis OU sem casamento).
    if sel is None:
        if n_crops <= 1 and len(fresh) == 1:
            sel = fresh[0]            # single-table limpo: seguro (não há como cruzar)
        else:
            # GUARDA: com >1 mesa na tela a SALA não desambigua (não é única por mesa) ->
            # só carta do hero/nameplate amarram; sem eles, abstém (nunca cruza).
            sel = _match_fresh_table(fresh, match_hero, match_room,
                                     allow_room=(n_crops <= 1))
            if sel is None:
                return None
        sel_ref = next((k for k, v in fresh_map.items() if v is sel), sel_ref)
    # TURN-ANCHOR (anti-crossing, --sticky-bind): o emissor marca o roomid onde é a VEZ do hero
    # (actseat==heroseat). Se esse roomid é fresco e DIFERENTE do que amarramos a este crop, este
    # crop NÃO é a mesa da vez (ou o bind cruzou) -> ABSTÉM (nunca age na mesa errada).
    if use_sticky:
        _htr = _hero_turn_roomid(data, now)
        if _htr is not None and _htr in fresh_map and sel_ref is not None and sel_ref != _htr:
            return None
    return protobuf_state.advise_from_protobuf(sel, advisor, mode=(mode or 'chip_ev'),
                                               stage=(stage or 'mid'), players=9)

_GRADE_CACHE = {'mtime': None, 'map': {}}


def _grade_buyin(name):
    """Buy-in (BB) do torneio pelo NOME, lido da grade_do_dia.json (cache por mtime).
    Casa exato ou por substring (o nome lido pode ter ruído). None se não achar."""
    if not name:
        return None
    try:
        import json as _json
        p = find_data('grade_do_dia.json')
        mt = os.path.getmtime(p)
        if _GRADE_CACHE['mtime'] != mt:
            with open(p, encoding='utf-8') as f:
                rows = _json.load(f)
            _GRADE_CACHE['map'] = {str(r.get('name', '')).strip().lower(): r.get('buyin_bb')
                                   for r in rows if isinstance(r, dict) and r.get('name')}
            _GRADE_CACHE['mtime'] = mt
    except Exception:
        return None
    nm = str(name).strip().lower()
    m = _GRADE_CACHE['map']
    if nm in m:
        return m[nm]
    for k, v in m.items():
        if k and (k in nm or nm in k):
            return v
    return None


def _save_table_print(frame, tag='torneio'):
    """Salva um PNG da TELA (registro visual do resultado + FONTE p/ o Henrique ler
    posição/prêmio e gravar os dados sozinho). Em logs/prints/. Eduardo 19/11:
    'caiu de uma mesa final tira o print, fecha a tela' — e os dados o HENRIQUE coleta,
    não o usuário informa. Nunca quebra o loop."""
    try:
        import cv2
        import re as _re
        d = data_dir('prints')
        safe = (_re.sub(r'[^A-Za-z0-9_-]+', '_', str(tag))[:48].strip('_')) or 'torneio'
        path = os.path.join(d, '%s_%s.png' % (time.strftime('%Y%m%d_%H%M%S'), safe))
        cv2.imwrite(path, frame)
        print('[print] tela salva: %s' % path, flush=True)
        return path
    except Exception as exc:                 # noqa: BLE001
        print('[print] falhou: %s' % exc, flush=True)
        return None


def _tour_extra(track, tr=None):
    """Monta buyin + extra (reached_ft, itm, nome) p/ o record_tournament_end a
    partir do rastreio por mesa (track) e, se houver, da leitura fresca (tr)."""
    t = dict(track or {})
    if tr:
        pl = tr.get('players_left')
        if isinstance(pl, int):
            t['min_left'] = pl if t.get('min_left') is None else min(t['min_left'], pl)
        t['name'] = tr.get('name') or t.get('name')
        t['itm'] = t.get('itm') or bool(tr.get('in_money'))
    name = t.get('name')
    buyin = _grade_buyin(name)
    reached_ft = isinstance(t.get('min_left'), int) and t['min_left'] <= 9
    return name, buyin, dict(reached_ft=reached_ft, itm_live=bool(t.get('itm')),
                             min_left=t.get('min_left'))


def _rank_info_from(track, tr=None, ranking=None):
    """Monta um mtt_rank.MttRankInfo com a MESMA percepção que o operador já tem do
    torneio (OCR 'Lugares pagos'/'Minha posição' do read_tournament -> `tr`, o rastreio
    por mesa -> `track`, e o 'Ranking N/M' do pop-up de fim -> `ranking`), p/ o
    record_tournament_end derivar placed/field/places_paid REAIS via
    fields_from_rank_info. Isso liga o `places_paid` (= 'Lugares pagos') que o caminho
    LEGADO não passava -> ITM exato + ROI consistente. O PRÊMIO fica 0: o caminho
    OCR/legado NÃO lê o valor do prêmio (só o MttMyRankInfoBRC do emitter o traz), então
    record grava prize=None (NÃO inventa). Devolve None quando nada foi percebido
    (preserva o comportamento atual: campos null)."""
    from mtt_rank import MttRankInfo
    t = dict(track or {})
    placed, field = parse_ranking(ranking)
    rank = (tr.get('hero_rank') if tr else None) or placed
    alive = (tr.get('players_left') if tr else None) or t.get('min_left')
    paid = t.get('paid') or (tr.get('paid') if tr else None)
    if not any((rank, field, alive, paid)):
        return None
    return MttRankInfo.from_fields(
        rank=rank or 0, total_player_num=field or 0,
        alive_player_num=alive or 0, itm_player_num=paid or 0)
from latency_metrics import LatencyMetrics
from shadow_mode import ShadowMonitor, monitor_enabled
from operator_robustness import BoundedKeySet, CaptureWatch, raise_outcome, reconcile_targets
from anticipation import AnticipationStore, available_actions, TurnEpochTracker
from hero_card_memory import HeroCardMemory

from app_paths import find_data, data_dir
DEFAULT_RANGES = find_data('nvt-ranges-validados.json')   # portátil (qualquer PC)
DEFAULT_DEEP = find_data('nvt-ranges-deep.json')
# Reg-Life (ranges transcritos): preenche gaps de bucket (12/50/60bb RFI, BB vs SB, shove).
# Prefere o pack HOMOLOGADO (GTOWizard promovido a validated=True; PKO segue sombra); se não
# existir, cai no sombra cru. ÚLTIMO pack no merge -> a verdade já validada sempre vence.
_REG_LIFE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'strategy_data')
DEFAULT_REG_LIFE = next((p for p in (
    os.path.join(_REG_LIFE_DIR, 'ranges_reg_life_homologado.json'),
    os.path.join(_REG_LIFE_DIR, 'ranges_reg_life_shadow.json')) if os.path.exists(p)), None)

# SHOVE (push/fold): o all-in NÃO tem "multiplicador" — é "tudo". Um alvo-sentinela
# bem acima de qualquer preset e do piso de shove (SHOVE_FLOOR_MULT=8.0) faz
# plan_raise rotear pra SHOVE -> o sequenciador arrasta o slider até o all-in.
# Sem isso, target_multiplier devolvia None e o operador ABSTINHA no shove.
_SHOVE_TARGET_MULT = 1000.0


def _discover_rect(hwnd):
    """Geometria lógica ATUAL da janela (None se sumiu) — p/ continuidade entre etapas."""
    ws = [w for w in discover_pppoker().get('windows', []) if w['hwnd'] == hwnd]
    return (ws[0]['x'], ws[0]['y'], ws[0]['w'], ws[0]['h']) if ws else None


def _table_key(x, y):
    """Chave estável de mesa pela origem do crop (robusta a jitter de poucos px).
    NÃO é índice do recorte (que pode reordenar)."""
    return '%dx%d' % (x // 100, y // 100)


def _close_tournament_table(frame, crop_box, te, hwnd, adapter, engine, armed):
    """ROTINA ao cair do torneio: fecha a mesa clicando 'Sair'. Move+clica (o 1º
    clique só FOCA a janela; por isso move_to antes). Confirma relendo a MESMA
    região do crop. Em dry-run não clica (só mira). Devolve True se o fechamento
    foi confirmado (a tela de fim sumiu)."""
    box = te.get('sair_box')
    if not box:
        return False
    x, y, cbw, cbh = crop_box
    fh, fw = frame.shape[:2]
    bx, by, bw, bh = x + box[0], y + box[1], box[2], box[3]
    rect = rect_frame_to_screen((bx, by, bw, bh), window_rect=_discover_rect(hwnd),
                                frame_size=(fw, fh))
    if rect is None:
        return False
    cx, cy = int(rect[0] + rect[2] / 2), int(rect[1] + rect[3] / 2)
    if not armed:
        return False                                   # dry-run: só detecta/registra
    try:
        adapter.move_to(cx, cy)
        time.sleep(0.15)
        adapter.click_once(cx, cy)
        time.sleep(0.9)
    except Exception as exc:                           # noqa: BLE001
        print('   (falha ao clicar Sair: %s)' % str(exc)[:80], flush=True)
        return False
    f2, _ = engine.capture_frame(hwnd=hwnd)
    if f2 is None:
        return True
    return detect_tournament_end(f2[y:y + cbh, x:x + cbw]).get('status') != 'TOURNAMENT_END'


def _close_busted_observer(frame, crop_box, hwnd, adapter, engine, armed):
    """Fecha uma mesa BUSTADA em modo OBSERVADOR (herói eliminado, SEM o pop-up
    Ranking/Sair). Não há botão 'Sair' — fecha clicando o X da barra de título da
    mesa interna (desenhada pelo Unity numa janela única; o processo tem 1 HWND,
    0 filhas — WM_CLOSE não serve). Posição do X medida ao vivo 18/11 (mesa do
    meio): x ≈ borda_direita_do_feltro + ~0,08·largura; y ≈ faixa do topo
    (~0,037·altura do frame). O X fica no TOPO, longe dos botões de ação (embaixo),
    então não dispara fold/call. move_to antes do click (1º clique só foca).
    Confirma recapturando: a posição não lê mais rank>restantes ali.
    PENDENTE: calibração multi-layout do X (medido em 1 tile só)."""
    x, y, cbw, cbh = crop_box
    fh, fw = frame.shape[:2]
    fx = x + cbw + int(round(0.08 * cbw))
    fy = int(round(0.037 * fh))
    rect = rect_frame_to_screen((fx, fy, 2, 2), window_rect=_discover_rect(hwnd),
                                frame_size=(fw, fh))
    if rect is None:
        return False
    cx, cy = int(rect[0] + rect[2] / 2), int(rect[1] + rect[3] / 2)
    if not armed:
        return False                                   # dry-run: só detecta/registra
    try:
        adapter.move_to(cx, cy)
        time.sleep(0.15)
        adapter.click_once(cx, cy)
        time.sleep(0.9)
    except Exception as exc:                           # noqa: BLE001
        print('   (falha ao fechar mesa bustada: %s)' % str(exc)[:80], flush=True)
        return False
    f2, _ = engine.capture_frame(hwnd=hwnd)
    if f2 is None:
        return True
    tr2 = read_tournament(f2[y:y + cbh, x:x + cbw])
    return detect_busted(tr2.get('hero_rank'),
                         tr2.get('players_left')).get('status') != 'BUSTED'


_RANKS = '23456789TJQKA'


def _board_sig(board):
    """Assinatura barata da RUA/board p/ a impressão digital da antecipação. Uma
    decisão pré-flop (preparada sem board) NÃO pode ser reusada depois do flop:
    mesma mão/época mas rua nova muda esta assinatura -> invalida o payload. Usa
    rua + nº de cartas do board (robusto a leitura parcial)."""
    board = board or {}
    return (board.get('street'), len(board.get('cards') or []))


def _postflop_bet_route(adv, board):
    """A decisão de sizing deve ir ao EXECUTOR DE FRAÇÃO de pote (apostar pós-flop)?

    PRESERVA o comportamento antigo: `phase=='postflop'` -> sempre True (igual a antes).
    ADICIONA a rota que faltava (causa do act=None / "bet que não saía"): um BET/RAISE
    pós-flop cujo advisor NÃO marcou phase='postflop' caía no sequenciador ×BB, onde o
    target_multiplier vinha None -> "abstém" -> a aposta SUMIA. Aqui o pós-flop é detectado
    pelo BOARD (>=3 cartas), então a aposta vai ao painel de fração mesmo sem a tag.
    SHOVE NÃO entra (segue o caminho do slider all-in via _SHOVE_TARGET_MULT); pré-flop
    (board vazio) nunca entra. PURO/TESTÁVEL."""
    adv = adv or {}
    if adv.get('phase') == 'postflop':
        return True                                   # comportamento original, intacto
    rec = str(adv.get('recommended') or '').lower()
    if rec not in ('bet', 'raise'):                   # só aposta/aumento de fração (shove fora)
        return False
    if isinstance(board, dict):
        cards = board.get('cards') or []
    elif isinstance(board, (list, tuple)):
        cards = board
    else:
        cards = []
    return len(cards) >= 3                             # flop/turn/river = pós-flop


def _is_premium(cards):
    """Mão PREMIUM pré-flop (NUNCA foldar no fallback): par TT+ ou AK/AQ. Foldar um
    monstro (KK/AA) por falta de nó é o pior erro possível — este guarda evita isso."""
    if not cards or len(cards) != 2:
        return False
    try:
        a, b = (_RANKS.index(cards[0][0]), _RANKS.index(cards[1][0]))
    except (ValueError, IndexError):
        return False
    hi, lo = max(a, b), min(a, b)
    if a == b and a >= _RANKS.index('T'):          # par TT, JJ, QQ, KK, AA
        return True
    if hi == _RANKS.index('A') and lo >= _RANKS.index('Q'):   # AK, AQ
        return True
    return False


def _first_button_row(frame, max_tables):
    """(crop_origin, buttons_result) do 1º crop que é vez do hero, ou (None,None)."""
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    for prop in detect_table_crops(rgb, max_tables=max_tables):
        x, y, bw, bh = map(int, prop.box)
        br = read_action_buttons(frame[y:y + bh, x:x + bw])
        if br['status'] == 'EXPERIMENTAL_BUTTON_ROW':
            return (x, y), br
    return None, None


def _find_table_by_key(frame, max_tables, want_key):
    """Acha o crop cuja chave bate com `want_key` (a MESMA mesa), ou None. Não usa
    a 1ª linha de botões qualquer — não valida uma mesa com os botões de outra."""
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    for prop in detect_table_crops(rgb, max_tables=max_tables):
        x, y, bw, bh = map(int, prop.box)
        if _table_key(x, y) == want_key:
            return (x, y, bw, bh)
    return None


def make_validator(engine, hwnd, max_tables):
    """Revalidação ligada à INTENÇÃO: mesma janela (geometria FRESCA), MESMA mesa
    (por chave), vez do hero, o botão da ação e o VALOR esperado. Devolve
    `target_rect` (coord de tela com a geometria atual) e `identity` (assinatura da
    decisão) — o CursorController cancela em TARGET_MOVED/IDENTITY_CHANGED, inclusive
    quando o valor do Call muda com o botão na mesma coordenada."""
    def validator(intent, now):
        exp = intent.expected or {}
        want_key = exp.get('table_key')
        wins = [w for w in discover_pppoker().get('windows', []) if w['hwnd'] == hwnd]
        if not wins:
            return dict(ok=False, reasons=['JANELA_SUMIU'])         # geometria velha não vale
        w = wins[0]
        win_rect = (w['x'], w['y'], w['w'], w['h'])
        frame, _ = engine.capture_frame(hwnd=hwnd)
        if frame is None:
            return dict(ok=False, reasons=['RECAPTURE_FAILED'])
        fh, fw = frame.shape[:2]
        box = _find_table_by_key(frame, max_tables, want_key)
        if box is None:
            return dict(ok=False, reasons=['MESA_ALVO_NAO_ENCONTRADA'])
        x, y, bw, bh = box
        br = read_action_buttons(frame[y:y + bh, x:x + bw])
        if br['status'] != 'EXPERIMENTAL_BUTTON_ROW':
            return dict(ok=False, reasons=['NAO_E_VEZ_DO_HERO'])
        btn = next((b for b in br['buttons'] if b.get('action') == intent.action), None)
        if btn is None:
            return dict(ok=False, reasons=['BOTAO_SUMIU'])
        tx, ty, tw, th = btn['box']
        rect = rect_frame_to_screen((x + tx, y + ty, tw, th), window_rect=win_rect,
                                    frame_size=(fw, fh))
        # RELÊ a mão na chegada (não ecoa a esperada): se a mão mudou, a identidade
        # diverge do source_key e o controlador cancela (IDENTITY_CHANGED) — não clica
        # numa mão nova. Mão ilegível vira identidade != esperada -> também cancela.
        cur = read_hand_id(frame[y:y + bh, x:x + bw])
        cur_hand = cur.get('hand_id') or cur.get('hand_number')
        identity = decision_identity(want_key, cur_hand, intent.action,
                                     btn.get('amount'), btn.get('unit'))
        return dict(ok=True, target_rect=rect, identity=identity)
    return validator


# Leituras que PROVAM positivamente que a linha de ação sumiu numa mesa legível
# (não é a vez do hero). Erros de leitura (INVALID_CROP/CROP_TOO_SMALL) e a linha
# ainda presente NÃO contam — ausência por OCR/cobertura != ação executada.
_ROW_GONE_STATUSES = ('NO_BUTTON_ROW', 'PRESELECTION_ROW')


def make_verifier(engine, hwnd, max_tables):
    """Efeito na MESMA mesa: a linha de ação sumiu, com evidência POSITIVA. Ausência
    de botões por OCR/cobertura/troca de tela NÃO confirma (confirmed=False) — só um
    read limpo sem linha de ação (NO_BUTTON_ROW/PRESELECTION_ROW) confirma. O
    controlador trata não-confirmado como UNKNOWN_RESULT e não repete."""
    def verifier(intent, now):
        time.sleep(0.3)
        exp = intent.expected or {}
        frame, _ = engine.capture_frame(hwnd=hwnd)
        if frame is None:
            return dict(confirmed=False)
        box = _find_table_by_key(frame, max_tables, exp.get('table_key'))
        if box is None:
            return dict(confirmed=False)                 # não achei a mesa -> não confirmo
        x, y, bw, bh = box
        br = read_action_buttons(frame[y:y + bh, x:x + bw])
        return dict(confirmed=br.get('status') in _ROW_GONE_STATUSES)
    return verifier


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--hwnd', type=lambda s: int(s, 0), nargs='+', required=True,
                   help='Um ou mais HWND de janelas de mesa (2 mesas = 2 HWND).')
    p.add_argument('--ranges', default=DEFAULT_RANGES)
    p.add_argument('--deep', default=None)
    p.add_argument('--frames', type=int, default=0, help='0 = até Ctrl+C/Disable')
    p.add_argument('--intervalo', type=float, default=1.0)
    p.add_argument('--max-tables', type=int, default=6)
    p.add_argument('--rediscover', action='store_true',
                   help='D1: re-descobre janelas periodicamente (pega mesas novas de '
                        'balanceamento MTT e dropa as fechadas). Off por padrao.')
    p.add_argument('--rediscover-every', type=int, default=200,
                   help='ciclos entre re-descobertas (com --rediscover)')
    p.add_argument('--bounty-bb', type=float, default=None,
                   help='PKO: valor do bounty em BB p/ o overlay de call-off (override MANUAL; sem isso, auto)')
    p.add_argument('--starting-stack', dest='starting_stack', type=float, default=None,
                   help='PKO: stack inicial em fichas. Com isso, o bounty BASE vira auto pelo BRIDGE '
                        'moeda-premio->fichas (correto); o call-off caca pelo bounty por assento (OCR).')
    p.add_argument('--head-fraction', dest='head_fraction', type=float, default=0.5,
                   help='PKO: fracao do buy-in na cabeca (0.5 PKO default, 0.75 super-PKO).')
    p.add_argument('--mode', choices=('chip_ev', 'icm', 'pko', 'pko_icm'), default=None,
                   help='Forca o modo do torneio (sobrepoe a deteccao por nome; ex. PKO quando o skin nao mostra no nome)')
    p.add_argument('--stage', choices=('pre_itm', 'bubble', 'ft', 'mid'), default=None,
                   help='Forca a fase do torneio (sobrepoe a deteccao)')
    p.add_argument('--hud', action='store_true',
                   help='Le o HUD VIP (8 stats por vilao) p/ exploit no pos-flop')
    p.add_argument('--arm', action='store_true', help='Usa o cursor REAL (ainda gated)')
    p.add_argument('--nao-pagar', dest='nao_pagar', action='store_true',
                   help='EMERGENCIA: desliga o CALL (so FOLD/CHECK). Por PADRAO o call esta '
                        'HABILITADO e a decisao pagar/foldar vem do RANGE. O "Pagar" de PRE-ACAO '
                        '(junto do F/C) continua nulado SEMPRE; isto so afeta o call da VEZ REAL.')
    p.add_argument('--overlay', action='store_true',
                   help='Faixa de status SEMPRE-NO-TOPO (feedback visível: ARMADO/PAUSADO + ações)')
    p.add_argument('--auto-arm', action='store_true',
                   help='Comeca JA ARMADO (RUNNING), sem precisar do Ctrl+Alt+R. '
                        'Ctrl+Alt+P ainda pausa e Ctrl+Alt+D desabilita a qualquer momento.')
    p.add_argument('--no-hotkeys', dest='hotkeys', action='store_false')
    p.add_argument('--auto-fechar-bustada', dest='auto_fechar_bustada', action='store_true',
                   help='Fecha mesa BUSTADA em observador (gatilho rank>restantes, debounced) '
                        'clicando o X da janela. Opt-in ate o X ser calibrado multi-layout ao vivo.')
    p.add_argument('--field-exploit', dest='field_exploit', action='store_true',
                   help='Usa NOSSA DB (exploit_db.json) p/ exploit ao vivo: le seat->ID de '
                        'logs/live_seats.json (escrito pelo tracker) e alimenta o exploit por vilao.')
    p.add_argument('--exploit-db', default=find_data('exploit_db.json'))
    p.add_argument('--live-seats', default='logs/live_seats.json')
    p.add_argument('--live-rich', default='logs/live_seats_rich.json')
    p.add_argument('--posflop', dest='posflop', action='store_true',
                   help='JOGAR TUDO: executa a recomendacao POS-FLOP (fold/check/call/bet/raise, '
                        'EXPLORATORIA/heuristica). Sem isso, pos-flop so faz CHECK gratis.')
    p.add_argument('--antecipar', action='store_true',
                   help='A1: reaproveita a decisao SEGURA (fold/check) ja computada entre '
                        'frames da MESMA vez do hero, pulando o cerebro (~330ms) em revisitas. '
                        'Nunca antecipa call/raise. Default off.')
    p.add_argument('--protobuf', dest='protobuf', action='store_true',
                   help='PERCEPCAO PROTOBUF (pre-flop): a decisao pre-flop vem do estado lido '
                        'da memoria do PPPoker (logs/estado_mesa.json, via emitir_seats) -- '
                        'cartas/apostas/posicoes EXATAS, sem OCR. OCR fica de reserva. Loga '
                        'PARIDADE (protobuf x OCR). Precisa do emissor rodando. Default off.')
    p.add_argument('--sticky-bind', dest='sticky_bind', action='store_true',
                   help='BINDING GRUDENTO pos->roomid (anti-crossing multi-mesa tilado): aprende a '
                        'posicao de cada mesa pelos nameplates e REUSA por posicao quando o OCR '
                        'falha; invalida em re-tile; abstem se incerto. Default off (comportamento '
                        'atual). Validar com 2+ mesas ao vivo antes de confiar. Ver sticky-bind.')
    args = p.parse_args(argv)

    import os
    configure_ocr()
    deep = args.deep or (DEFAULT_DEEP if os.path.exists(DEFAULT_DEEP) else None)
    packs = [args.ranges]
    if deep:
        packs.append(deep)
    if DEFAULT_REG_LIFE and os.path.exists(DEFAULT_REG_LIFE):
        packs.append(DEFAULT_REG_LIFE)      # ÚLTIMO: sombra transcrita (validado/deep vencem)
    advisor = (PreflopAdvisor.from_files(*packs) if len(packs) > 1
               else PreflopAdvisor.from_file(packs[0]))
    # B01/B02: proveniência auditável no startup — quais pack(s) por sha256 alimentam
    # o cérebro, cobertura de nós e colisões de chave resolvidas SEM sombra silenciosa.
    _mani = advisor.manifest()
    print('[CEREBRO] fontes: ' + ', '.join(
        '%s(%s.. %dn/%dval)' % (os.path.basename(s['path']), s['sha256'][:8], s['nodes'], s['validated'])
        for s in _mani['sources']) +
        ' | chaves=%d nos=%d colisoes=%d (0 sombra silenciosa)' % (
            _mani['index_keys'], _mani['total_nodes'], len(_mani['collisions'])), flush=True)
    engine = WindowCaptureEngine()
    overlay = StatusOverlay().start() if args.overlay else None

    def _on_change(s):
        print('\n>>> HENRIQUE %s <<<\n' % s, flush=True)
        if overlay:
            overlay.set_state(s)
    control = BotControl(on_change=_on_change)
    if overlay:
        overlay.set_state(control.state)
        overlay.note('DRY-RUN (sem clique)' if not args.arm else 'ARMADO: Ctrl+Alt+R para liberar o clique')
    listener = HotkeyListener(control) if args.hotkeys else None
    if listener:
        listener.start()
    if args.auto_arm and args.arm:
        control.resume()   # PAUSED -> RUNNING: comeca ARMADO (sem depender do Ctrl+Alt+R)
        print('>>> AUTO-ARM: iniciando ARMADO (RUNNING). Ctrl+Alt+P pausa; Ctrl+Alt+D desabilita.', flush=True)
    adapter = WindowsCursorInput() if args.arm else DryRunInput()
    # Uma entrada por janela (HWND): geometria + executor + validator/verifier próprios.
    per = {}

    def _build_entry(hwnd, w):
        wr = (w['x'], w['y'], w['w'], w['h'])
        return dict(executor=ActionExecutor(window_rect=wr, bot_control=control, armed=args.arm,
                                            allow_commit=not args.nao_pagar),
                    validator=make_validator(engine, hwnd, args.max_tables),
                    verifier=make_verifier(engine, hwnd, args.max_tables))

    wins_all = discover_pppoker().get('windows', [])
    for hwnd in args.hwnd:
        w = next((x for x in wins_all if x['hwnd'] == hwnd), None)
        if w is None:
            print('Janela %#x nao encontrada; ignorada.' % hwnd, flush=True)
            continue
        per[hwnd] = _build_entry(hwnd, w)
    if not per:
        print('Nenhuma janela valida.'); return 1
    targets = list(per)
    raise_done = BoundedKeySet(2048)   # (mesa_global, mao): LRU p/ não vazar em horas (D3)
    raise_attempts = {}                # D4: tentativas de raise por (mesa,mao) p/ cap de re-try
    hero_mem = HeroCardMemory()   # memória temporal por-slot das cartas do hero (anti HERO_CARDS_UNKNOWN)
    stabilizer = PositionStabilizer()   # suaviza posições (anti-flicker HJ<->UTG+2)
    field_memory = FieldStabilizer()    # preenche buracos de pot/to_call/stack na mesma mão (anti POT_UNKNOWN/STACK_UNKNOWN)
    board_memory = BoardMemory()        # segura o board confirmado na mão (anti BOARD_PRESENT_BUT_UNREADABLE)
    aggr_tracker = PreflopAggressorTracker()   # agressor pré-flop por mesa (p/ equity pós-flop)
    read_cache = ReaderCache()                 # cache de HUD/bounty (latência: relê a cada N frames)

    print('OPERAR MESA | modo=%s | %s' % (
        'ARMADO (cursor REAL)' if args.arm else 'DRY-RUN (sem clique)',
        'comeca PAUSADO: Ctrl+Alt+R arma, P pausa, D desabilita' if args.hotkeys
        else 'sem hotkeys'), flush=True)
    print('Travas: so Fold/Call/Check; 1 acao por mao; revalida na chegada; verifica efeito.',
          flush=True)
    print('Janelas monitoradas: %d (round-robin, 1 por ciclo). Com 2 mesas use --intervalo menor.'
          % len(per), flush=True)
    # GUARDA multi-mesa + protobuf (ver [[nvt-multitable-tiled-bug]]): o protobuf só é
    # SEGURO com 1 mesa. Com várias mesas tiladas numa janela, o estado é amarrado ao crop
    # SÓ por sinal ÚNICO por mesa (carta do hero / nameplate); a sala não desambigua e é
    # ignorada, então uma mesa sem leitura cai p/ OCR (nunca cruza). Avisa em alto e bom som.
    if args.protobuf and args.max_tables > 1:
        print('[GUARDA] --protobuf com --max-tables=%d: multi-mesa tilado NAO e validado. '
              'O protobuf so decide um crop com casamento POSITIVO por carta/nameplate; '
              'sem casar, usa OCR de reserva. Para garantia total rode 1 mesa (--max-tables 1).'
              % args.max_tables, flush=True)

    n = 0
    tourneys_closed = BoundedKeySet(512)   # (hwnd, table_key): LRU p/ não vazar em horas (D3)
    busted_confirmer = BustedConfirmer(need=3)   # debounce do bust em observador (rank>restantes)
    tour_track = {}   # tkey_local -> {name, min_left, itm} p/ capturar buyin/FT/ITM no bust

    def _track_tour(tkey, tour):
        if not tour:
            return
        prev = tour_track.get(tkey, {})
        pl = tour.get('players_left')
        minpl = prev.get('min_left')
        if isinstance(pl, int):
            minpl = pl if minpl is None else min(minpl, pl)
        tour_track[tkey] = dict(name=tour.get('name') or prev.get('name'),
                                min_left=minpl,
                                itm=prev.get('itm') or bool(tour.get('in_money')),
                                paid=tour.get('paid') or prev.get('paid'))
    field_db = field_live.load_exploit_db(args.exploit_db) if args.field_exploit else {}
    if args.field_exploit:
        print('[field] exploit_db: %d viloes carregados de %s (ponte seat->ID->exploit)'
              % (len(field_db), args.exploit_db), flush=True)
    capture_watch = CaptureWatch()  # D2: vigia janela morta (captura None consecutiva) sem silêncio
    advise_watch = CaptureWatch(alert_after=3, repeat=20)  # D7: circuit-breaker de exceção do advise_table
    latency = LatencyMetrics()      # A0: instrumentação de latência real (p50/p95/p99)
    # A1 (antecipação, só com --antecipar): reaproveita a decisão SEGURA entre frames
    # da MESMA vez do hero. Época = cada vez que a ação (re)chega à mesa; dentro de uma
    # época o adversário NÃO pode agir (é a vez do hero), então a decisão fica congelada
    # e reusá-la é seguro. O store trava fold/check; call/raise sempre recomputam.
    anticip = AnticipationStore()
    anticip_turns = TurnEpochTracker()   # A2: debounce da vez (pisca da linha de botões)
    anticip_payload = {}            # (tkey, hkey, época) -> (result, adv) p/ pular advise_table
    # Shadow Mode / Monitoring: compara Henrique x GTO em tempo real e avisa quando o
    # cérebro sai dos trilhos na sessão (grava logs/shadow/decisoes.jsonl).
    def _shadow_sink(rec):
        if rec['verdict'] == 'fora_dos_trilhos':
            print('[SHADOW] FORA DOS TRILHOS: %s %s %s | GTO=%s acao=%s autoridade=%s'
                  % (rec.get('hero_cards'), rec.get('position'), rec.get('spot'),
                     rec.get('gto_recommended'), rec.get('bot_action'), rec.get('authority')),
                  flush=True)
    # ARMADO POR PADRÃO (instrumentação em TODA sessão): só NÃO grava se o kill-switch
    # NVT_SHADOW estiver desligado explicitamente (ver shadow_mode.monitor_enabled).
    shadow = ShadowMonitor(sink=_shadow_sink) if monitor_enabled() else None
    print('[SHADOW] registro %s (logs/shadow/decisoes.jsonl) — kill-switch NVT_SHADOW'
          % ('ATIVO' if shadow is not None else 'DESLIGADO'), flush=True)

    def _emit_shadow(result, adv, action, out=None):
        if shadow is None:
            return
        ts = result.get('table_state') or {}
        _, health = shadow.observe(
            frame=n, table=tkey_local, hero_cards=result.get('hero_cards'),
            position=(ts.get('positions') or {}).get('hero'),
            stack_bb=adv.get('stack_bb'), to_call_bb=ts.get('to_call_bb'),
            spot=adv.get('spot'), node_id=adv.get('node_id'), validated=adv.get('validated'),
            gto_status=adv.get('status'), gto_recommended=adv.get('recommended'),
            bot_action=action, authority=(out or {}).get('authority'),
            result_state=(out or {}).get('state'))
        if health['status'] == 'off_rails':
            print('[SHADOW] *** CEREBRO FORA DOS TRILHOS *** %d/%d das ultimas decisoes comprometeram ficha contra o GTO'
                  % (health['off_rails'], health['window']), flush=True)
    try:
        while args.frames == 0 or n < args.frames:
            n += 1
            t0 = time.monotonic()
            if control.state == DISABLED:
                print('Desabilitado. Encerrando. Nenhum clique a mais.', flush=True)
                break
            # D1: re-descoberta periódica (opt-in). Pega mesas NOVAS (balanceamento MTT
            # abre HWND novo) e dropa as fechadas, sem o humano re-alimentar a lista.
            if (args.rediscover and args.rediscover_every > 0
                    and n > 1 and n % args.rediscover_every == 1):
                try:
                    _disc = discover_pppoker().get('windows', [])
                except Exception as _e:               # noqa: BLE001
                    _disc = None
                    print('[%03d] [AVISO] re-descoberta falhou: %s' % (n, str(_e)[:80]), flush=True)
                if _disc is not None:
                    _add, _drop, _by = reconcile_targets(targets, _disc, max_targets=max(4, args.max_tables * 2))
                    for _h in _add:
                        per[_h] = _build_entry(_h, _by[_h])
                        targets.append(_h)
                        print('[%03d] mesa NOVA 0x%x -> entra no round-robin (balanceamento?)' % (n, _h), flush=True)
                    for _h in _drop:
                        per.pop(_h, None)
                        if _h in targets:
                            targets.remove(_h)
                        capture_watch.ok(_h)
                        print('[%03d] mesa 0x%x sumiu -> removida do round-robin' % (n, _h), flush=True)
                    if not targets:
                        print('[%03d] Nenhuma mesa restante apos re-descoberta. Encerrando.' % n, flush=True)
                        break
            hwnd = targets[(n - 1) % len(targets)]     # round-robin: 1 janela por ciclo
            ph = per[hwnd]
            executor, validator, verifier = ph['executor'], ph['validator'], ph['verifier']
            _tcap = time.monotonic()
            frame, meta = engine.capture_frame(hwnd=hwnd)
            latency.record('captura', (time.monotonic() - _tcap) * 1000)
            cap_ts = time.monotonic()            # A0: referência p/ idade do snapshot
            if frame is None:
                # D2: não fica em silêncio indefinido — conta falhas consecutivas por
                # janela e avisa quando parece MORTA (minimizada/fechada/coberta/GDI).
                fails, alert = capture_watch.fail(hwnd)
                if alert:
                    print('[%03d] [AVISO] janela 0x%x sem captura ha %d ciclos (morta/'
                          'minimizada/coberta?) meta=%s' % (n, hwnd, fails, (meta or {}).get('status')),
                          flush=True)
                time.sleep(max(0.1, args.intervalo - (time.monotonic() - t0)))
                continue
            capture_watch.ok(hwnd)   # captura voltou -> zera o contador da janela
            fh, fw = frame.shape[:2]
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            crops = list(detect_table_crops(rgb, max_tables=args.max_tables))
            # FILTRA O LOBBY (falso-positivo de "mesa"): o painel do lobby tem BADGES de
            # buy-in (cartões de torneio) e o detector o conta como mesa (mesas=2 quando
            # só há 1). Mesa de jogo não tem badge. Remove o lobby p/ contagem/log corretos.
            _real = []
            for p in crops:
                _x, _y, _bw, _bh = map(int, p.box)
                if len(find_buyin_badges(frame[_y:_y + _bh, _x:_x + _bw])) == 0:
                    _real.append(p)
                else:
                    print('[%03d] LOBBY ignorado (crop x=%d, tem badges de buy-in)' % (n, _x), flush=True)
            crops = _real
            hero_turn_seen = False
            for prop in crops:
                x, y, bw, bh = map(int, prop.box)
                crop = frame[y:y + bh, x:x + bw]
                tkey_local = _table_key(x, y)
                tkey = '%x:%s' % (hwnd, tkey_local)    # chave GLOBAL (isola entre janelas)
                # ROTINA: FIM DE TORNEIO (eliminação). A tela Ranking+Ficar/Sair NÃO é
                # linha de ação, então o fast-path a pularia p/ sempre (o agente ficava
                # ocioso numa mesa morta). Detecta ANTES: ao cair, FECHA a mesa (clica
                # 'Sair') e REGISTRA a métrica de desempenho (ranking/posição/campo).
                te = detect_tournament_end(crop)
                if te['status'] == 'TOURNAMENT_END':
                    tk = tkey_local
                    anticip.invalidate(tkey)           # mesa morta: esquece preparações
                    anticip_turns.close(tkey)
                    hero_mem.invalidate(tkey)
                    if (hwnd, tk) in tourneys_closed:
                        continue
                    # Autorização de input AO VIVO: só fecha (clica 'Sair') se ARMADO
                    # E o controle permitir agora. PAUSADO/DESABILITADO -> dry-run, mesmo
                    # com --arm (o fechamento é input e respeita a pausa como o clique).
                    # PRINT do RESULTADO (banner) antes de fechar — registro + fonte p/ o
                    # Henrique ler posição/prêmio sozinho. (Ao clicar p/ fechar, a premiação
                    # aparece em seguida; o print do banner + calibração guiam a captura.)
                    _ftp = isinstance((tour_track.get(tk) or {}).get('min_left'), int) and tour_track[tk]['min_left'] <= 9
                    _save_table_print(frame, ('FT_' if _ftp else 'fim_') + str(te.get('ranking') or 'torneio').replace('/', '-'))
                    close_armed = args.arm and control.execution_allowed()
                    closed = _close_tournament_table(frame, (x, y, bw, bh), te, hwnd,
                                                     adapter, engine, close_armed)
                    _nm, _bi, _ex = _tour_extra(tour_track.get(tk))
                    record_tournament_end(
                        ranking=te.get('ranking'), result='busted', mode=args.mode,
                        tournament=_nm, buyin=_bi, extra=_ex,
                        action='closed_via_sair' if close_armed else 'detected_dry_run',
                        closed=closed, table_key=tk,
                        rank_info=_rank_info_from(tour_track.get(tk), ranking=te.get('ranking')))
                    tourneys_closed.add((hwnd, tk))
                    print('[%03d] >>> TORNEIO ENCERRADO (ranking %s) -> %s | metrica registrada'
                          % (n, te.get('ranking'),
                             ('SAIR clicado, fechado=%s' % closed) if args.arm else 'DRY-RUN (so detecta)'),
                          flush=True)
                    continue
                # D9/D17: mesa VIVA num slot (hwnd+tkey) que estava marcado como FECHADO
                # = re-entry / novo torneio no HWND reusado. Limpa o marcador (senão o fim
                # do NOVO torneio seria ignorado) e INVALIDA a memória da mesa antiga
                # (cartas/agressor/antecipação não vazam p/ o torneio novo).
                if (hwnd, tkey_local) in tourneys_closed:
                    tourneys_closed.discard((hwnd, tkey_local))
                    hero_mem.invalidate(tkey)
                    anticip.invalidate(tkey)
                    anticip_turns.close(tkey)
                    print('[%03d] mesa reaberta no slot %s (hwnd 0x%x) -> novo torneio: '
                          'marcador/limpo, memoria invalidada' % (n, tkey_local, hwnd), flush=True)
                # FAST-PATH (agilidade): read_action_buttons custa ~1ms; advise_table
                # ~330ms. Como o operador só AGE na vez do hero, pulamos a leitura
                # pesada quando NÃO é a vez — ciclo ocioso cai de ~900ms p/ ~250ms.
                # (Trade-off: sem advise_table fora da vez, não se rastreia o agressor
                #  pré-flop entre frames; a decisão na vez relê as apostas do frame atual.)
                br0 = read_action_buttons(crop)
                if br0['status'] != 'EXPERIMENTAL_BUTTON_ROW':
                    anticip_turns.on_nonturn(tkey)     # A2: pisca isolado NÃO fecha a época
                    # ROTINA: mesa BUSTADA em OBSERVADOR (herói eliminado, SEM pop-up
                    # Ranking/Sair). Aqui NÃO há botões de ação (has_action=False), então
                    # é seguro testar o gatilho rank>restantes (impossível vivo), debounced.
                    # Opt-in (--auto-fechar-bustada) até o X ser calibrado multi-layout.
                    if args.auto_fechar_bustada and (hwnd, tkey_local) not in tourneys_closed:
                        tr = read_tournament(crop)
                        _track_tour(tkey_local, tr)
                        det = detect_busted(tr.get('hero_rank'), tr.get('players_left'),
                                            has_action=False)
                        if busted_confirmer.update(tkey, det):
                            # PRINT do resultado antes de fechar (registro + fonte p/ ler
                            # posição/prêmio). Marca FT quando chegou na mesa final.
                            _ftp = (isinstance((tour_track.get(tkey_local) or {}).get('min_left'), int)
                                    and tour_track[tkey_local]['min_left'] <= 9) or ((tr.get('hero_rank') or 99) <= 9)
                            _save_table_print(frame, ('FT_' if _ftp else 'fim_')
                                              + ('%s-%s' % (tr.get('hero_rank'), tr.get('players_left'))))
                            close_armed = args.arm and control.execution_allowed()
                            closed = _close_busted_observer(frame, (x, y, bw, bh), hwnd,
                                                            adapter, engine, close_armed)
                            _nm, _bi, _ex = _tour_extra(tour_track.get(tkey_local), tr)
                            record_tournament_end(
                                ranking='%s/%s' % (tr.get('hero_rank'), tr.get('players_left')),
                                result='busted', mode=args.mode, tournament=_nm, buyin=_bi, extra=_ex,
                                action='closed_via_x' if close_armed else 'detected_dry_run',
                                closed=closed, table_key=tkey_local,
                                rank_info=_rank_info_from(tour_track.get(tkey_local), tr))
                            busted_confirmer.mark_done(tkey)
                            tourneys_closed.add((hwnd, tkey_local))
                            print('[%03d] >>> MESA BUSTADA em observador (pos %s/%s) -> %s'
                                  % (n, tr.get('hero_rank'), tr.get('players_left'),
                                     ('X clicado, fechado=%s' % closed) if close_armed
                                     else 'DRY-RUN (so detecta)'), flush=True)
                    continue
                hero_turn_seen = True
                # Memória de cartas do hero por mão (imutáveis): fallback quando um
                # frame não lê, evitando HERO_CARDS_UNKNOWN por falha pontual.
                hk = read_hand_id(crop)
                hkey = hk.get('hand_id') or hk.get('hand_number')
                # A1/A2 (época de decisão): a vez está presente. O tracker incrementa a
                # época só quando a vez (re)abre de verdade (após `debounce` visitas fora)
                # ou a mão muda — um pisca isolado mantém a época -> reusa em vez de
                # recomputar. Dentro da época o vilão não pode agir: decisão congelada.
                epoch = anticip_turns.on_turn(tkey, hkey)
                override = hero_mem.pair(tkey, hkey) if hkey else None
                # A1: REUSO. Se já há decisão SEGURA (fold/check) preparada p/ esta mesma
                # vez (mesma época), pula o cérebro (~330ms). O store revalida: cartas
                # batendo + ação ainda oferecida AGORA. call/raise/pós-flop nunca entram
                # no store -> recomputam. Só com --antecipar.
                reuse = None
                if args.antecipar and hkey is not None and (tkey, hkey, epoch) in anticip_payload:
                    # Lê o board (barato) só aqui: um flop novo na MESMA época invalida a
                    # decisão pré-flop preparada — a impressão digital inclui a rua.
                    _bsig = _board_sig(read_board(crop, hero_cards=override or [None, None]))
                    reuse = anticip.take(tkey, (hkey, epoch), (epoch, _bsig),
                                         available_actions(br0.get('buttons')), override)
                if reuse is not None:
                    result, _ = anticip_payload[(tkey, hkey, epoch)]
                    latency.incr('antecipado')
                    print('[%03d] A1 ANTECIPADO: reusa %s (mesa %s epoca %d) sem repagar o cerebro'
                          % (n, reuse['action'].upper(), tkey_local, epoch), flush=True)
                else:
                    # PONTE field->exploit: passa os players do emissor (uid+nick) e a DB;
                    # o advisor casa por NICK contra o nameplate de cada assento.
                    field_players = (field_live.read_live_players(args.live_rich) if field_db else None)
                    try:
                        with latency.span('percepcao_cerebro'):
                            result = advise_table(crop, advisor, stabilizer=stabilizer,
                                                  table_key=tkey, hero_override=override,
                                                  tracker=aggr_tracker,
                                                  bounty_bb=_auto_bounty(args.bounty_bb, args.starting_stack, args.head_fraction),
                                                  mode=args.mode, stage=args.stage, enable_hud=args.hud,
                                                  read_cache=read_cache, field_memory=field_memory,
                                                  board_memory=board_memory,
                                                  field_players=field_players, field_db=field_db)
                        advise_watch.ok(tkey)   # D7: leitura/cérebro voltou nesta mesa
                        _track_tour(tkey_local, (result or {}).get('tournament'))  # captura buyin/FT/ITM
                    except Exception as e:                 # noqa: BLE001
                        # NUNCA silencioso (regra do Eduardo: logar TUDO): registra o erro
                        # da leitura/cérebro e PULA p/ a próxima mão/mesa — o fluxo não quebra.
                        # D7: circuit-breaker — se a MESMA mesa falha sempre (layout novo/
                        # skin), escala o aviso em vez de perder a mão em silêncio a cada vez.
                        fails, alert = advise_watch.fail(tkey)
                        tag = ' [*** MESA TRAVADA: %d falhas seguidas ***]' % fails if alert else ''
                        print('[%03d] ERRO advise_table mesa(%d,%d): %s -> pula p/ proxima%s'
                              % (n, x, y, str(e)[:90], tag), flush=True)
                        continue
                    # A1: guarda a decisão SEGURA desta vez p/ reusar em revisitas da mesma
                    # época. prepare() só aceita fold/check pré-flop ADVICE (nunca fold de
                    # premium); o payload guarda o result inteiro p/ o downstream intacto.
                    if args.antecipar and result.get('is_table') and hkey is not None:
                        _adv = result.get('advice') or {}
                        if anticip.prepare(tkey, (hkey, epoch), _adv,
                                           (epoch, _board_sig(result.get('board'))),
                                           result.get('hero_cards'), is_premium=_is_premium):
                            anticip_payload[(tkey, hkey, epoch)] = (result, _adv)
                            while len(anticip_payload) > 256:
                                anticip_payload.pop(next(iter(anticip_payload)))
                if not result.get('is_table'):
                    continue
                # Memória temporal por-slot: alimenta com os candidatos deste frame (só
                # quando o cérebro rodou de verdade; no reuso A1 o result é cacheado e
                # recontaria o mesmo frame). Recupera o par quando um slot pisca AMBÍGUO
                # num frame e lê no outro -> override na próxima vez, sem inventar carta.
                if hkey and reuse is None:
                    hero_mem.observe(tkey, hkey, result.get('hero_slots') or [None, None])
                # O rastreador do agressor pré-flop e o recálculo do pós-flop em contexto
                # (pot_type/iniciativa/range do vilão) agora ficam DENTRO de advise_table
                # (tracker=aggr_tracker), compartilhados com os observadores contínuos.
                br = read_action_buttons(crop)
                if br['status'] == 'EXPERIMENTAL_BUTTON_ROW':
                    hero_turn_seen = True
                hid = hkey
                adv = result.get('advice') or {}
                # PERCEPCAO PROTOBUF (pre E pos-flop): a decisao vem do estado lido da
                # MEMORIA — cartas/apostas/posicoes/BOARD/to_call/pote EXATOS (to_call
                # derivado, exato; board do RoundStartBRC). OCR de reserva. Eduardo 19/11:
                # terminar a leitura por memoria (mata o to_call null e o board ilegivel).
                if args.protobuf:
                    # MULTI-TABLE: amarra ESTE crop ao ref do protobuf pelos NAMEPLATES
                    # (robusto; não depende da carta do hero -> resolve HERO_CARDS_UNKNOWN).
                    # Fallback: carta do hero/sala. Nunca cruza mesas.
                    # G-PD3-1 (fiacao torneio): usa o mode/stage JA derivado por advise_table
                    # (tournament_context sobre players_left/paid; respeita override do CLI via
                    # use_mode=mode or auto_mode). Antes passava args.mode/args.stage estaticos ->
                    # o protobuf ignorava a auto-fase ICM/PKO e podia DISCORDAR do caminho OCR
                    # (que ja usava use_mode/use_stage). Paridade com a Suprema (suprema_icm_stage).
                    _ctx_ms = result.get('context') or {}
                    _pb = _protobuf_advice(advisor, _ctx_ms.get('mode') or args.mode,
                                           _ctx_ms.get('stage') or args.stage,
                                           match_hero=result.get('hero_cards'),
                                           match_room=(result.get('tournament') or {}).get('name')
                                           if isinstance(result.get('tournament'), dict) else None,
                                           n_crops=len(crops),
                                           crop_seats=(result.get('table_state') or {}).get('seats'),
                                           pos=tkey_local, cycle=n, use_sticky=args.sticky_bind)
                    if _pb is not None:
                        _pbr = _pb.get('recommended') if _pb.get('status') == 'ADVICE' \
                            else 'ABSTAIN:%s' % _pb.get('reason')
                        _ocrr = adv.get('recommended') if adv.get('status') == 'ADVICE' \
                            else 'ABSTAIN:%s' % adv.get('reason')
                        _pbhc = ''.join(_pb.get('hero_cards') or []) or '??'
                        _ocrhc = ''.join(result.get('hero_cards') or []) or '??'
                        _ocrpos = ((result.get('table_state') or {}).get('positions') or {}).get('hero', '?')
                        print('[%03d] PARIDADE: PB[%s %s %s]=%s | OCR[%s %s]=%s%s'
                              % (n, _pbhc, _pb.get('hero_position') or '?', _pb.get('spot') or '?', _pbr,
                                 _ocrhc, _ocrpos, _ocrr,
                                 '' if str(_pbr) == str(_ocrr) else '   <-- DIVERGE'), flush=True)
                        if _pb.get('status') == 'ADVICE':
                            adv = dict(_pb, perception='protobuf')   # protobuf PREFERIDO
                            result = dict(result, advice=adv,
                                          hero_cards=_pb.get('hero_cards') or result.get('hero_cards'))
                        # protobuf ABSTEM -> mantem o OCR (reserva)
                if adv.get('phase') == 'postflop':
                    has_check = br['status'] == 'EXPERIMENTAL_BUTTON_ROW' and any(
                        b.get('action') == 'CHECK' for b in br.get('buttons', []))
                    _rec = adv.get('recommended')
                    _exec_pf = (args.posflop and br['status'] == 'EXPERIMENTAL_BUTTON_ROW'
                                and adv.get('status') == 'ADVICE'
                                and _rec in ('fold', 'check', 'call', 'bet', 'raise'))
                    if _exec_pf:
                        # MODO JOGAR TUDO (--posflop, EXPLORATÓRIO): executa a recomendação
                        # pós-flop. Marca posflop_exec -> o executor dispensa o gate de nó
                        # validado p/ esta decisão (allow_commit e clique-único seguem). Cai
                        # no caminho de execução abaixo (fold/check/call = executor; bet/raise
                        # = sequenciador). Heurístico -> corrigir os erros no teste ao vivo.
                        adv = dict(adv, posflop_exec=True)
                        result = dict(result, advice=adv)
                        eqtxt = (' | eq=%.0f%% vs %.0f%%' % (adv['equity'] * 100,
                                 (adv.get('pot_odds') or 0) * 100)) if adv.get('equity') is not None else ''
                        print('[%03d] POS-FLOP (%s) EXECUTA: %s%s%s' % (
                            n, adv.get('street'), str(_rec).upper(), adv.get('made') or '', eqtxt),
                            flush=True)
                        # NÃO continua: segue p/ o caminho de execução.
                    else:
                        # Comportamento seguro (sem --posflop ou ABSTAIN): só CHECK grátis
                        # anti-freeze; nunca comita nem folda cego pós-flop.
                        if br['status'] == 'EXPERIMENTAL_BUTTON_ROW' and adv.get('status') == 'ADVICE':
                            eqtxt = ''
                            if adv.get('equity') is not None:
                                eqtxt = ' | eq=%.0f%% vs pot_odds=%.0f%%' % (
                                    adv['equity'] * 100, (adv.get('pot_odds') or 0) * 100)
                            print('[%03d] vez do hero PÓS-FLOP (%s): %s %s%s | estrategia nao executa%s'
                                  % (n, adv.get('street'), str(_rec).upper(),
                                     adv.get('made') or '', eqtxt,
                                     ' (CHECK gratis anti-freeze)' if has_check else ''), flush=True)
                        elif br['status'] == 'EXPERIMENTAL_BUTTON_ROW':
                            print('[%03d] vez do hero PÓS-FLOP (%s): ABSTEM %s | mao=%s%s'
                                  % (n, adv.get('street'), adv.get('reason'), adv.get('made'),
                                     ' | CHECK gratis anti-freeze' if has_check else ' | sem execucao'), flush=True)
                        if has_check:
                            check_adv = dict(status='ADVICE', recommended='check', validated=False,
                                             phase='postflop', anti_freeze=True)
                            out = executor.execute(dict(result, advice=check_adv), br, origin=(x, y),
                                                   frame_size=(fw, fh), input_adapter=adapter,
                                                   validator=validator, verifier=verifier,
                                                   hand_id=hid, table_key=tkey_local)
                            if out.get('acted'):
                                print('[%03d] >>> POS-FLOP anti-freeze: CHECK %s'
                                      % (n, 'DRY-RUN' if out['dry_run'] else 'REAL'), flush=True)
                                _emit_shadow(result, adv, 'check', out)
                        continue
                # LOG DO CÉREBRO (toda vez do hero, pré-flop): grava POR QUE a decisão
                # saiu — hero, posição, to_call, apostas, spot, nó, validated, equity/req.
                # Sem isto não dá pra auditar erros graves (ex.: cold-call de Q6o) no fim
                # da sessão. É a base pra achar/consertar o erro com FATO.
                if br['status'] == 'EXPERIMENTAL_BUTTON_ROW':
                    _ts = result.get('table_state') or {}
                    _p = _ts.get('positions') or {}
                    _bets = [(_p.get(b.get('seat')), b.get('bet_bb')) for b in (_ts.get('bets') or [])]
                    print('[%03d] CEREBRO m%s hero=%s pos=%s to_call=%s bets=%s | spot=%s node=%s val=%s eq=%s req=%s -> %s %s' % (
                        n, tkey_local, result.get('hero_cards'), _p.get('hero'),
                        _ts.get('to_call_bb'), _bets, adv.get('spot'), adv.get('node_id'),
                        adv.get('validated'), adv.get('equity'),
                        adv.get('required_equity_icm') or adv.get('required_equity'),
                        adv.get('status'), adv.get('recommended') or adv.get('reason') or ''), flush=True)
                # COBERTURA (Eduardo 18/11, LEI): tabelas/RangeLab/solver sao REFERENCIA,
                # nao regra. O Henrique pega o bucket MAIS PROXIMO por EV (bucket_stack ja faz:
                # 95->100, 50->50, 4->5, 2000->100) e JOGA a decisao da range — em QUALQUER
                # profundidade. NAO existe trava "no nao-validado/deep -> fold". A antiga
                # GUARDA DEEP foldava decisoes certas, CEGA pra carta (AK 3bet deep virava
                # fold) — REMOVIDA. Lixo (Q6o) e controlado pela PROPRIA range (que nao o
                # lista como call), nunca por marreta. Abstencao so por LEITURA ruim
                # (cartas/board ilegiveis), que e outra coisa.
                # PREMIUM NO SHOVE ZONE = JAM (regra do Eduardo: "era shove claro").
                # Multiway curto não tem nó validado -> o cérebro abstém (SHOVE_ZONE).
                # Premium curto manda ALL-IN, NUNCA paga. Roteia pelo sequenciador de
                # shove (não pelo CALL do fallback anti-freeze). Autoridade separada
                # (safety_premium_shove), sem mentir validated=True.
                if (br['status'] == 'EXPERIMENTAL_BUTTON_ROW'
                        and isinstance(adv, dict) and adv.get('status') == 'ABSTAIN'
                        and 'SHOVE_ZONE' in str(adv.get('reason', ''))
                        and _is_premium(result.get('hero_cards'))):
                    adv = dict(adv, status='ADVICE', recommended='all_in', validated=False,
                               phase='preflop', safety_premium_shove=True, fallback=True)
                    result = dict(result, advice=adv)
                    print('[%03d] BLINDAGEM PREMIUM (shove zone): %s sem no -> ALL-IN (jam, nao call)'
                          % (n, result.get('hero_cards')), flush=True)
                # REGRA INVIOLAVEL: nunca foldar com CHECK disponivel (never_fold_free).
                _nff = never_fold_free(adv.get('recommended'), br)
                if _nff != adv.get('recommended'):
                    print('[%03d] REGRA: fold com CHECK disponivel -> CHECK (evita popup/freeze)'
                          % n, flush=True)
                    adv = dict(adv, recommended=_nff)
                    result = dict(result, advice=adv)
                _, caveats = map_advice_to_action(adv.get('recommended'))
                is_raise = 'REQUIRES_SIZING_MULTISTEP' in caveats
                is_shove = 'ALL_IN' in caveats
                # RAISE = fluxo multi-etapa (sequenciador). Só executa ARMADO (em
                # dry-run os cliques não abrem o painel de verdade).
                if (br['status'] == 'EXPERIMENTAL_BUTTON_ROW' and adv.get('status') == 'ADVICE'
                        and is_raise and (tkey, hid) not in raise_done
                        and _postflop_bet_route(adv, result.get('board'))):
                    # APOSTA PÓS-FLOP (Eduardo 19/11): painel de FRAÇÃO de pote, não ×BB.
                    # Executor dedicado clica o preset da fração (1/3,1/2,2/3,allin) +
                    # confirmar. Antes caía no sequenciador ×BB -> preset não casava -> não
                    # clicava (o bug que te obrigou a apostar na mão).
                    _bk = (adv.get('sizing') or {}).get('bucket') or '1/2'
                    if not args.arm:
                        print('[%03d] POS-FLOP BET (dry): bucket=%s' % (n, _bk), flush=True)
                    elif not control.execution_allowed():
                        print('[%03d] POS-FLOP BET mas HENRIQUE PAUSADO' % n, flush=True)
                    else:
                        import postflop_bet_executor as _pfbe
                        res = _pfbe.execute_postflop_bet(
                            engine, hwnd, _bk, adapter=adapter, control=control,
                            discover_rect=lambda h=hwnd: _discover_rect(h))
                        _extra = (' labels=%s' % res.get('labels')) if res.get('state') in (
                            'NO_FRACTION_BUTTON', 'NO_BET_PANEL') else ''
                        print('[%03d] >>> POS-FLOP BET %s -> %s preset=%s%s' % (
                            n, _bk, res.get('state'), res.get('preset'), _extra), flush=True)
                        if res.get('state') in ('DONE', 'PARTIAL'):
                            raise_done.add((tkey, hid))
                        _emit_shadow(result, adv, adv.get('recommended') or 'bet',
                                     {'authority': 'POSTFLOP_FRACTION', 'state': res.get('state')})
                    continue
                # RAISE = fluxo multi-etapa (sequenciador). Só executa ARMADO (em
                # dry-run os cliques não abrem o painel de verdade).
                if (br['status'] == 'EXPERIMENTAL_BUTTON_ROW' and adv.get('status') == 'ADVICE'
                        and is_raise and (tkey, hid) not in raise_done):
                    # SHOVE (push/fold): all-in não tem multiplicador de sizing -> alvo
                    # sentinela grande roteia o sequenciador pro slider all-in. Sem isso o
                    # target_multiplier dava None e o operador ABSTINHA (caía no fold/check
                    # anti-freeze) = o bug do A3s 8bb que nunca jammava.
                    tmult = _SHOVE_TARGET_MULT if is_shove \
                        else target_multiplier(adv, result.get('table_state'))
                    if tmult is None:
                        print('[%03d] vez do hero: RAISE sem target de size -> abstem' % n, flush=True)
                    elif not args.arm:
                        pr = map_multiplier_to_preset(tmult, read_raise_panel(crop).get('presets') or [])
                        print('[%03d] vez do hero: RAISE alvo %.2fx (preset %s) | DRY-RUN: sequencia so executa armada'
                              % (n, tmult, (pr and pr['label']) or '?'), flush=True)
                    elif not control.execution_allowed():
                        print('[%03d] RAISE mas HENRIQUE PAUSADO' % n, flush=True)
                    else:
                        # COBERTURA (Eduardo 18/11): referencia manda. RAISE de nó deep/
                        # não-validado EXECUTA (não é "só estuda"). A range é a autoridade
                        # em qualquer bb; sem trava val-based aqui. Segue gated por
                        # ARME + pausa + alvo de size + dedup (raise_done).
                        seq = RaiseSequencer(capture=lambda h=hwnd: engine.capture_frame(hwnd=h),
                                             window_rect=lambda h=hwnd: _discover_rect(h),
                                             input_adapter=adapter, target_mult=tmult,
                                             bot_control=control, table_key=tkey_local, hand=hid,
                                             max_tables=args.max_tables)
                        res = seq.run()
                        key = (tkey, hid)
                        # D4: ok=True = aposta submetida -> feito, NUNCA re-tenta. ok=False
                        # = nada submetido (o passo 0 do seq revalida a vez) -> re-tenta no
                        # próximo ciclo, com CAP p/ não travar. Nunca duplica raise.
                        decision, raise_attempts[key] = raise_outcome(res, raise_attempts.get(key, 0))
                        if decision != 'retry':
                            raise_done.add(key)
                            raise_attempts.pop(key, None)
                        if decision == 'done':
                            print('[%03d] >>> RAISE sequencia: preset %sx confirmado=%s' % (
                                n, res.get('preset'), res.get('confirmed')), flush=True)
                        elif decision == 'giveup':
                            print('[%03d] [*** RAISE sem efeito apos cap: %s -> desiste (mao pode '
                                  'precisar de atencao) ***]' % (n, res.get('reason')), flush=True)
                        else:
                            print('[%03d] RAISE sem efeito (%s) -> re-tenta no proximo ciclo '
                                  '(seq revalida a vez)' % (n, res.get('reason')), flush=True)
                        _emit_shadow(result, adv, adv.get('recommended') or 'raise',
                                     {'authority': 'VALIDATED', 'state': res.get('reason')
                                      or ('confirmado=%s' % res.get('confirmed'))})
                    continue
                out = executor.execute(result, br, origin=(x, y), frame_size=(fw, fh),
                                       input_adapter=adapter, validator=validator,
                                       verifier=verifier, hand_id=hid, table_key=tkey_local)
                # FALLBACK ANTI-FREEZE (crítico): se o advisor ABSTEVE (sem nó validado
                # p/ a rota), o operador NUNCA pode congelar na vez do hero — ele morreria
                # no relógio e perderia a mão. Joga o SEGURO: CHECK se há (grátis), senão
                # FOLD. Garante que o hero SEMPRE age. Só pré-flop (pós-flop e raise saem
                # antes), só armado, e só quando a razão foi abstenção (não 'já agiu'/pausa).
                # NUNCA FOLDAR ÀS CEGAS: o fallback só age se as CARTAS do hero foram
                # LIDAS. Sem leitura (hero_cards None), ABSTÉM e tenta de novo no próximo
                # frame (a leitura quase sempre volta; a hero_mem reaproveita a mão).
                # Foldar sem ver as cartas largava PREMIUM (ex.: KK) — erro gravíssimo.
                if (not out.get('acted')
                        and str(out.get('reason', '')).startswith('SEM_ACAO_RECOMENDADA')
                        and br['status'] == 'EXPERIMENTAL_BUTTON_ROW'
                        and result.get('hero_cards')):
                    has_check = any(b.get('action') == 'CHECK' for b in br.get('buttons', []))
                    fb = 'check' if has_check else 'fold'
                    # BLINDAGEM DE PREMIUM: NUNCA foldar um monstro (KK/AA/AK...) por falta
                    # de nó. Se o fallback foldaria e a mão é premium, PAGA (call) em vez
                    # de largar — ex.: 3bet KK, tomou 4bet shove, sem nó -> CALL, não fold.
                    premium_commit = False
                    if fb == 'fold' and _is_premium(result.get('hero_cards')):
                        fb = 'call'
                        premium_commit = True
                        print('[%03d] BLINDAGEM PREMIUM: %s sem no -> CALL (NUNCA folda monstro)'
                              % (n, result.get('hero_cards')), flush=True)
                    # B04: o fallback NÃO fabrica validated=True. check/fold = piso de
                    # não-commit (contrato autoriza por SAFETY_NONCOMMIT). O CALL premium
                    # é autoridade SEPARADA e NÃO-validada (safety_premium, Opção A do
                    # usuário): paga o monstro, mas sem mentir validade -> marca lacuna
                    # de cobertura p/ resolver no P1.
                    fb_adv = dict(status='ADVICE', recommended=fb, validated=False,
                                  phase='preflop', fallback=True)
                    if premium_commit:
                        fb_adv['safety_premium'] = True
                    fb_result = dict(result, advice=fb_adv)
                    out = executor.execute(fb_result, br, origin=(x, y), frame_size=(fw, fh),
                                           input_adapter=adapter, validator=validator,
                                           verifier=verifier, hand_id=hid, table_key=tkey_local)
                    if out.get('acted'):
                        print('[%03d] >>> FALLBACK anti-freeze: %s | autoridade=%s%s'
                              % (n, fb.upper(), out.get('authority'),
                                 ' (LACUNA DE COBERTURA premium -> P1)' if premium_commit else ''),
                              flush=True)
                        if overlay:
                            overlay.set_table('mesa %s' % tkey_local, '>>> FALLBACK %s' % fb.upper())
                if out.get('acted'):
                    latency.note('idade_snapshot', (time.monotonic() - cap_ts) * 1000)
                    pl = out['plan']
                    print('[%03d] >>> AGIU: %s em %s | autoridade=%s estado=%s %s %s' % (
                        n, pl['action'],
                        tuple(round(c) for c in pl.get('screen_center', pl['center'])),
                        out.get('authority'),
                        out['state'], 'DRY-RUN' if out['dry_run'] else 'REAL',
                        out['reasons'] or ''), flush=True)
                    if overlay:
                        overlay.set_table('mesa %s' % tkey_local, '>>> %s %s (%s)' % (
                            pl['action'], result.get('hero_cards') or '',
                            'DRY' if out['dry_run'] else 'REAL'))
                    _emit_shadow(result, adv, pl['action'].lower(), out)
                elif br['status'] == 'EXPERIMENTAL_BUTTON_ROW':
                    # Vez do hero mas NÃO agiu (raise multi-etapa / abstenção / já agiu):
                    # mostra a decisão para a demo.
                    adv = result.get('advice') or {}
                    _emit_shadow(result, adv, None, out)
                    pos = (result.get('table_state', {}).get('positions') or {}).get('hero')
                    print('[%03d] vez do hero: %s %s | conselho=%s %s | executor: %s' % (
                        n, result.get('hero_cards'), pos, adv.get('status'),
                        adv.get('recommended') or adv.get('reason') or '',
                        out.get('reason')), flush=True)
                    if overlay:
                        overlay.set_table('mesa %s' % tkey_local, '%s %s -> %s %s' % (
                            result.get('hero_cards') or '?', pos or '',
                            adv.get('status'), adv.get('recommended') or adv.get('reason') or ''))
            # heartbeat: a cada ~8 frames sem vez-do-hero, mostra que está vivo
            if not hero_turn_seen and n % 8 == 0:
                print('[%03d] . vivo | mesas=%d | sua vez: nao | estado=%s'
                      % (n, len(crops), control.state), flush=True)
            latency.record('ciclo', (time.monotonic() - t0) * 1000)
            if n % 50 == 0:                      # A0: resumo periódico de latência
                print(latency.format_report('LATENCIA (A0) @ciclo %d' % n), flush=True)
            time.sleep(max(0.1, args.intervalo - (time.monotonic() - t0)))
    except KeyboardInterrupt:
        print('Encerrado pelo usuario.', flush=True)
    finally:
        if listener:
            listener.stop()
        if overlay:
            overlay.stop()
        print(latency.format_report('LATENCIA (A0) — resumo final'), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
