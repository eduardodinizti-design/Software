"""AGENTE AUTÔNOMO de PRODUÇÃO da Suprema — UM processo, UM hook de rede (SSL_read).

Funde, num só hook (o `run_live` só deixa 1 hook Frida por cliente — por isso o agente de hoje
NÃO salvava mãos: não dava pra rodar um capturador separado junto):
  (1) DECIDE + CLICA pré/pós-flop — cursor SUAVE, anti-thrash por (mão,rua), think-time humano;
  (2) SALVA as mãos em H2N — SupremaHandBuilder → HandAccumulator('SupremaPoker') → HandTextSink
      (.txt Hand2Note). Fecha o gap da auditoria (o operador não gravava hand history);
  (3) opcional (--rebuy): VIGIA rebuy em thread — Recompra SIMPLES se der tempo (política do Eduardo).

Segurança:
  - Default = DRY: observa + SALVA H2N + loga o PLANO, mas NÃO clica. Use --armed p/ jogar.
  - READ-ONLY no protocolo; ação só por clique externo (SendInput), nunca injeção.
  - Anti-thrash: 1 ação por (hand_id, rua) no pós-flop (o to_call pós-flop flicka).
  - Kill-switch: Ctrl+C / matar o processo.

Re-entrada (Eduardo 26/11): o vigia UNIFICADO de rebuy+add-on sobe por padrão (--no-reentry desliga).
Ele identifica a oferta, decide pela POLÍTICA (reentry_policy: add-on sempre; rebuy simples c/ gate de
stack) e clica só quando ARMADO/RUNNING — em DRY só loga "faria REBUY/ADDON".

Uso:
  python -I suprema_agente.py                      # DRY: salva H2N + loga o plano + "faria REBUY/ADDON"
  python -I suprema_agente.py --armed              # JOGA sozinho pré+pós, salva H2N e faz rebuy/add-on
  python -I suprema_agente.py --armed --rebuy-trigger-bb 30   # recompra só com stack <= 30bb
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import random
import signal
import sys
import threading
import time
import _thread
from datetime import datetime

os.environ.setdefault('NVT_FASE12_CAPTURE', '1')        # liga a auto-captura Fase 1/2 (barril deep / size-read) só no processo VIVO
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
_TRK = r"C:\Users\tacao\NvtVoz\nvttracker"          # parser estrito do tracker (p/ re-validar saldo)
if os.path.isdir(_TRK) and _TRK not in sys.path:
    sys.path.insert(0, _TRK)

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import suprema_act as A            # noqa: E402
import suprema_click as C          # noqa: E402
import suprema_net                 # noqa: E402
import shadow_mode                 # noqa: E402  (instrumentação: grava a decisão do hero p/ auditoria)
import exec_claim                  # noqa: E402  (F34: claim de execução única ENTRE PROCESSOS — anti-dupla)
from click_arbiter import click_lock, ClickBusy  # noqa: E402  (lock GLOBAL do cursor: multi-plataforma)
from hand_accumulator import HandAccumulator          # noqa: E402
from hand_text_sink import HandTextSink, DEFAULT_BASE  # noqa: E402
from suprema_hand_builder import SupremaHandBuilder    # noqa: E402
from suprema_operar import find_suprema_hwnd           # noqa: E402
from bot_control import BotControl, HotkeyListener, DISABLED  # noqa: E402  (plano de controle: RUNNING/PAUSED/DISABLED)
from status_overlay import StatusOverlay                # noqa: E402  (badge na tela: ARMADO/PAUSADO/DESABILITADO)

try:
    from nvttracker.parser.nlhe_text import parse_hand, ParseError   # noqa: E402
    _HAS_PARSER = True
except Exception:
    _HAS_PARSER = False
    parse_hand = None

    class ParseError(Exception):
        pass


class SaveStats:
    """Conta as mãos salvas e re-valida o saldo (0 = conserva fichas = pronta p/ o banco)."""
    def __init__(self):
        self.ok = self.bad = self.unbalanced = 0

    def on_hand(self, text, hand):
        hid = hand.get("hand_id")
        if not _HAS_PARSER:
            self.ok += 1
            print("  [H2N] mão #%s salva" % hid, flush=True)
            return
        try:
            h = parse_hand(text, check_chips=True)
            bal = h.chip_balance()
            if bal == 0:
                self.ok += 1
            else:
                self.unbalanced += 1
            print("  [H2N] mão #%s | %s" % (hid, "OK" if bal == 0 else "SALDO!=0 (%s)" % bal), flush=True)
        except ParseError as e:
            self.bad += 1
            print("  [H2N] mão #%s | PARSE FALHOU: %s" % (hid, e), flush=True)


def _rebuy_loop(hwnd, armed, seconds, stop):
    """Thread opcional: captura a tela, detecta o modal REBUY e clica Recompra (simples) se armado.
    Cooldown p/ não re-clicar o mesmo modal. Independente do hook de rede."""
    import cv2
    import numpy as np
    from PIL import ImageGrab
    import suprema_rebuy as RB
    t0 = time.time()
    last = 0.0
    while not stop.is_set() and (seconds <= 0 or time.time() - t0 < seconds):
        try:
            left, top, w, h = C.client_rect_screen(hwnd)
            img = ImageGrab.grab(bbox=(left, top, left + w, top + h), all_screens=True)
            r = RB.find_rebuy(cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR))
        except Exception:
            r = None
        if r and (time.time() - last) > 25:
            fx, fy = r["recompra"]
            x, y = C.frac_to_screen(hwnd, fx, fy)
            print("[REBUY] %s modal detectado -> Recompra (%d,%d)%s"
                  % (time.strftime("%H:%M:%S"), x, y, "" if armed else " [DRY]"), flush=True)
            if armed:
                C._click_sendinput(x, y)
                print("[REBUY] >>> CLIQUE Recompra executado (rebuy simples).", flush=True)
            last = time.time()
        time.sleep(1.5)


POSTFLOP_THINK_FLOOR_S = 3.0   # I1 (LEI Eduardo): pós-flop pondera >=3s (nunca insta). Pré-flop curto = desenho.


def _postflop_think_floor(think, posflop, floor=POSTFLOP_THINK_FLOOR_S):
    """HARD-GATE do piso de reflexão pós-flop (I1, laudo 8c87740). PURO/testável. Pós-flop nunca pondera
    menos que `floor`; pré-flop (posflop=False) passa INALTERADO (ritmo curto é desenho). NÃO encurta o
    piso — só IMPEDE clicar pós-flop com think abaixo dele."""
    return max(think, floor) if posflop else think


def _human_delay(posflop, act, tocall):
    """Delay HUMANIZADO e RANDOMIZADO (LEI Eduardo): varia por mão — às vezes insta, às vezes
    'hmm... foldo', e quanto mais COMPLEXA (3bet/4bet/squeeze) ou PÓS-FLOP, mais pondera. PÓS-FLOP
    NUNCA insta. Outliers ocasionais (tanque) p/ não virar padrão legível.

    FONTE ÚNICA (Eduardo 26/11): o timing agora vive em human_timing.human_delay, compartilhado com o
    PPPoker — as DUAS plataformas usam a MESMA distribuição (qualidade idêntica). A Suprema delega aqui;
    comportamento inalterado (A.FOLD='fold'/A.ALL_IN='all_in'; human_timing normaliza o case).

    I1 (laudo 8c87740): o valor do human_timing (acelerado por multi-tela) pode cair abaixo de 3s pós-flop
    (ex.: flop check 1.9s, turn raise 2.8s na Fase5). ESTE é o caminho de execução do agente Suprema (o
    worker e o fallback síncrono chamam só aqui antes de clicar); logo o piso ≥3s pós-flop é imposto como
    HARD-GATE AQUI, não só no desenho compartilhado do human_timing. Pré-flop inalterado."""
    import human_timing
    try:                                   # MOTOR DE ACELERAÇÃO (Eduardo 26/11): mais TELAS (Suprema+PPPoker)
        import screen_count                # -> decide mais rápido, p/ não estourar o tempo das outras mesas.
        _n = screen_count.total()
    except Exception:
        _n = 1
    return _postflop_think_floor(human_timing.human_delay(posflop, act, tocall, n_tables=_n), posflop)


def _click_worker(q, stats, stop, *, stale_s=6.0):
    """THREAD ÚNICA de clique (Eduardo 23/11): executa as ações que o auto_emit ENFILEIRA, UMA por vez
    (sem conflito de cursor entre mesas), com o delay humano. Tira o clique da thread do callback do Frida
    -> a percepção NUNCA bloqueia -> sem backlog/"mute"/sit-out (era a causa real do travamento). Pula a
    ação que esperou demais na fila (> stale_s): a janela de ação provavelmente já passou (não clica fora
    de hora). Em regime normal a fila fica ~vazia (a percepção não bloqueia mais), então quase nunca pula."""
    while not stop.is_set():
        try:
            item = q.get(timeout=0.5)
        except queue.Empty:
            continue
        # A1 (laudo 8c87740): 14º campo = closure que grava a decisão com o ESTADO REAL do desfecho.
        # EXECUTED só se o clique de fato saiu; TODO aborto (stale/lobby/visão/mão/rua) -> PLAN (aborto
        # nomeado NÃO vira EXECUTED). Item antigo (<14 campos) não tem o closure -> sem shadow (compat).
        _shadow_emit = item[13] if (isinstance(item, (tuple, list)) and len(item) > 13) else None
        _executed = False
        _res = None
        try:
            ts, plan, hwnd, ri, nr, posflop, act, tocall, delay, tag = item[:10]
            revalidate = item[10] if len(item) > 10 else None    # (revalidate_fn, mão_decidida) ou None
            tile_idx = item[11] if len(item) > 11 else None      # coluna do TILE (roteamento por banda de feltro)
            tile_cnt = item[12] if len(item) > 12 else None      # nº de tiles vivos (consistência: 1 banda/tile)
            waited = time.time() - ts
            if waited > stale_s:
                print("%s %s ação STALE na fila (%.1fs) -> pulo (não clica fora de hora)"
                      % (tag, time.strftime("%H:%M:%S"), waited), flush=True)
                continue
            # BLINDAGEM ANTI-LOBBY (bug 29/11, 2 contas): se a MESA não preenche a janela (Lobby ABERTO),
            # o clique de ação cairia na LISTA DE TORNEIOS do lobby ("clicando no chat"). ABSTÉM — não
            # clica no lobby (LEI: clicar errado é pior que abster; a próxima atualização re-tenta quando a
            # mesa estiver cheia). FAIL-OPEN se não der p/ medir. Ver suprema_lobby_guard.
            # CAPTURA ÚNICA (Eduardo 30/11): 1 screenshot da janela alimenta lobby-guard + evidência +
            # window_detect. Eram 3 ImageGrab de janela inteira POR CLIQUE — ~9s CEGOS no multi-conta
            # (contenção de CPU com 2 agentes) que estouravam o tempo da ação. _grab/_rect já existem nas
            # 3 funções. FAIL-OPEN: se a captura falhar, cada função recaptura sozinha (comportamento antigo).
            _oneshot = None
            _onerect = None
            _vist0 = time.time()
            try:
                import suprema_click as _C2
                from PIL import ImageGrab as _IG
                _ol, _ot, _ow, _oh = _C2.client_rect_screen(hwnd)
                if _ow > 0 and _oh > 0:
                    _img1 = _IG.grab(bbox=(_ol, _ot, _ol + _ow, _ot + _oh)).convert('RGB')
                    _onerect = (_ol, _ot, _ow, _oh)
                    _oneshot = (lambda *_a, _im=_img1: _im)
            except Exception:
                _oneshot = None
                _onerect = None
            try:
                import suprema_lobby_guard as _LG
                if not _LG.window_is_clean_table(hwnd, _grab=_oneshot, _rect=_onerect):
                    print("%s %s LOBBY ABERTO / mesa não preenche a janela -> ABSTÉM (não clico no lobby) [%s]"
                          % (tag, time.strftime("%H:%M:%S"), act), flush=True)
                    continue
            except Exception:
                pass
            try:
                import screen_count as _sc
                _ntel = _sc.total()
            except Exception:
                _ntel = 1
            think = _human_delay(posflop, act, tocall)         # timing humanizado (LEI Eduardo)
            if think > 0:
                time.sleep(think)
            # GRAVADOR DE EVIDÊNCIA (Eduardo 29/11: validar de verdade, não achar): salva o screenshot da
            # janela NO INSTANTE do clique, com o ponto exato marcado (geometria REAL do executor). Prova
            # onde o clique cai vs o botão. Default LIGADO (NVT_CLICK_SHOTS=0 desliga); cap de arquivos.
            if os.environ.get('NVT_CLICK_SHOTS', '1') != '0':
                try:
                    import suprema_evidence as _EV
                    _tfs = ''.join(ch if ch.isalnum() else '_' for ch in tag).strip('_')[:24]
                    _EV.save_click_shot(hwnd, plan, ri, nr,
                                        {'tag': tag, 'act': act, 'tocall': tocall, 'tagfs': _tfs},
                                        _grab=_oneshot, _rect=_onerect)
                except Exception:
                    pass
            # GUARDA DE PRÉ-CLIQUE POR VISÃO (Eduardo 29/11: "pare de achar, VALIDE"): VARRE a tela e
            # localiza a BARRA DE AÇÃO REAL onde quer que esteja (inclusive no rodapé de UMA coluna de uma
            # janela TILADA — achar a barra já cai na coluna certa). ABSTÉM se:
            #   (a) NÃO há UI de ação na tela -> o clique cairia no FELTRO (bug provado logs/click_shots);
            #   (b) só há o PAINEL DE APOSTA aberto e o plano é clique ÚNICO (fold/check/call) -> a fração
            #       cairia num preset ("1 POT"/"All In"), não num botão simples (bug provado *_check.png).
            # FAIL-OPEN: se não der p/ medir (ou vê ALGUMA barra), NÃO bloqueia -> não congela o bot. A
            # guarda só BLOQUEIA quando VÊ a UI errada/ausente. Ver suprema_action_vision + testes.
            _det = None
            _routed = None
            _col_vis = None             # coluna ATIVA por detecção POR COLUNA (tiling + binder sem coluna)
            _band_mode = False          # decidido pela BANDA de feltro (robusto ao Lobby; NÃO usa equal-columns)
            try:
                import suprema_action_vision as _AV
                if ri is None and nr and nr > 1:
                    # ROTA POR BANDA DE FELTRO (Eduardo 04/12): robusto ao LOBBY ocupando uma coluna (bug 28/11
                    # [mesa|Lobby|mesa]). felt_bands acha o span de cada MESA (o Lobby, sem feltro verde, vira
                    # GAP -> é pulado); a mesa da vez é a banda de `tile_idx`. SÓ quando a contagem bate (1 banda
                    # por tile vivo) cada banda == 1 mesa (sem CONFLATION das 2 barras, e o índice não escorrega
                    # pro Lobby). O det da banda alimenta route_click_screen (centro REAL do botão FOLD/CALL =
                    # independente de coluna/geometria). Validado offline: felt_bands acha 2 bandas no layout
                    # limpo E no [mesa|Lobby|mesa] (test_suprema_action_vision). Se a contagem NÃO bate -> cai
                    # no caminho antigo por coluna (NUNCA pior que hoje).
                    _bgr, _bl, _bt, _bw, _bh = _AV._grab_client(hwnd, _grab=_oneshot, _rect=_onerect)
                    if _bgr is not None and tile_cnt and tile_idx is not None:
                        _bands = _AV.felt_bands(_bgr[..., ::-1])          # BGR->RGB p/ a máscara de feltro
                        if len(_bands) == tile_cnt:
                            _bdets = _AV.detect_action_bands(_bgr, _bands)
                            for _bd in _bdets:
                                _bd['roi'] = (int(_bl), int(_bt), int(_bw), int(_bh))
                            _bi, _det = _AV.pick_table_band(_bdets, tile_idx)   # det da banda da mesa da vez
                            _band_mode = True    # banda decidiu: FOLD/CALL por visão real; resto ABSTÉM (nunca equal-col)
                    if not _band_mode:
                        # Fallback (banda != tiles): detecta a barra POR COLUNA (slice) -> sem CONFLATION
                        # quando 1 mesa pede ação; abstém quando ambíguo (2+). NUNCA pior que hoje.
                        _cold = _AV.window_detect_columns(hwnd, nr, _grab=_oneshot, _rect=_onerect)
                        _col_vis, _det = _AV.pick_active_column(_cold)
                        if _det is None:    # 0 ou >1 colunas com barra -> janela inteira (fail-open, não trava)
                            _det = _AV.window_detect(hwnd, _grab=_oneshot, _rect=_onerect)
                else:
                    _det = _AV.window_detect(hwnd, _grab=_oneshot, _rect=_onerect)
                _ok, _why = _AV.preclick_allows(act, _det)
                if not _ok:
                    print("%s %s VISÃO: UI de ação ausente/errada (%s) -> ABSTÉM (não clico no feltro/preset) [%s]"
                          % (tag, time.strftime("%H:%M:%S"), _why, act), flush=True)
                    # EVIDÊNCIA (Eduardo 02/12): abstenção de ação NÃO-fold (raise/check/call/all_in) é cara e
                    # pode ser FALSO-NEGATIVO da visão. Salva 1 frame com o que a visão viu -> diagnóstico do
                    # achado [1]/[2] na próxima sessão. Fold abstido = time-fold (mesmo desfecho) -> não grava.
                    if act != A.FOLD and os.environ.get('NVT_ABSTAIN_SHOTS', '1') != '0':
                        try:
                            import suprema_evidence as _EV2
                            _tfs2 = ''.join(ch if ch.isalnum() else '_' for ch in tag).strip('_')[:24]
                            _EV2.save_abstain_shot(hwnd, _det, {'act': act, 'why': _why, 'tagfs': _tfs2},
                                                   _grab=_oneshot, _rect=_onerect)
                        except Exception:
                            pass
                    continue
                _routed = _AV.route_click_screen(_det, act)   # FOLD/CALL -> centro REAL do botão (coluna certa)
            except Exception:
                pass
            # ROTEAMENTO POR VISÃO vs COLUNA (Eduardo 29/11, tiling): se a coluna NÃO foi localizada (binder
            # sem mapa — caso tilado/desigual) E a visão TAMBÉM não achou a barra p/ rotear -> ABSTÉM (LEI:
            # nunca clica às cegas numa coluna adivinhada). Se a visão achou a barra -> clica o CENTRO REAL
            # (já na coluna certa, sem depender do OCR do ID). Senão (mesa única mapeada) -> executor por fração.
            # COLUNA POR VISÃO quando o binder (OCR do ID do feltro) falhou no tiling (Eduardo 04/12):
            # deriva a coluna da posição x de uma BARRA LIMPA (ACTION_BAR de UMA mesa) e alimenta o
            # executor por fração (geometria validada de mesas iguais). NUNCA deriva de BET_PANEL — no
            # tiling as barras das 2 mesas podem se SOMAR e virar um painel falso (clicar ali = misclick
            # entre mesas). Assim raise/all-in/check deixam de ABSTER (= timeout = sit-out) quando há barra.
            ri_eff = ri
            if ri_eff is None and not _band_mode:      # BAND MODE: NUNCA equal-columns (o Lobby desloca a coluna);
                ri_eff = _col_vis                      # só o clique por coord REAL (route_click_screen) vale ali
                if ri_eff is None:
                    try:
                        ri_eff = _AV.column_from_bar(_det, nr)   # fallback: deriva da barra da janela inteira
                    except Exception:
                        ri_eff = None
            if _routed is None and ri_eff is None:
                print("%s %s sem coluna (binder sem mapa) e sem barra LIMPA p/ rotear -> ABSTÉM [%s]"
                      % (tag, time.strftime("%H:%M:%S"), act), flush=True)
                continue
            # RE-VALIDAÇÃO ANTI-STALE (Eduardo 29/11 CRÍTICO + ESTENDIDA 02/12): entre a decisão e o clique
            # (ao vivo chega a ~10-16s) a mão MUDA — um vilão dá RAISE/SHOVE. Clicar o plano ATUAL comete um
            # erro caro (bug real: decidiu call 1.33bb de Q7o na BB, chegou overshove no flop K-high, clicou
            # call = all-in, BUSTOU). Agora NÃO só CALL/CHECK: também RAISE e ALL_IN re-validam (gap documentado
            # "RAISE não re-valida"). Relê o estado VIVO: se a MÃO mudou OU o to_call SUBIU acima do decidido
            # (entrou aposta/3bet/shove depois da decisão), ABORTA — o plano ficou stale (ex.: raise planejado
            # vira 3bet de tamanho errado; call viraria pagar shove); o próximo prompt re-decide o spot novo.
            # Só ABORTA com sinal CONFIRMADO (hand/to_call numéricos); flicker None NÃO aborta (não trava ação).
            if revalidate is not None and act in (A.CALL, A.CHECK, A.RAISE, A.ALL_IN):
                try:
                    _rfn = revalidate[0] if revalidate else None
                    _dec_hand = revalidate[1] if len(revalidate) > 1 else None
                    _dec_board = revalidate[2] if len(revalidate) > 2 else None   # V3: board da DECISÃO
                    _snap = _rfn() if _rfn else None
                    if _snap is not None:
                        _live_hand, _live_tc = _snap[0], _snap[1]
                        _live_board = _snap[2] if len(_snap) > 2 else None        # V3: board VIVO no clique
                        if _dec_hand is not None and _live_hand is not None and _live_hand != _dec_hand:
                            print("%s %s ABORTA %s: mão mudou (decidiu h=%s, vivo h=%s) -> não clica stale"
                                  % (tag, time.strftime("%H:%M:%S"), act, _dec_hand, _live_hand), flush=True)
                            continue
                        # V3 (15/12, condição Camille): a MESMA mão pode ter TROCADO DE RUA entre a decisão e
                        # o clique (board cresceu: flop->turn->river). A re-validação por (mão, to_call) NÃO
                        # pega isso quando o to_call não sobe (ex.: CHECK do turn clicado já no river). Clicar
                        # o plano da rua VELHA é clique em rua stale -> ABORTA; a rua nova nasce do caminho
                        # normal (vez + SpotGate, já corrigidos no Passo 2), sem re-enfileirar daqui.
                        if (isinstance(_dec_board, int) and isinstance(_live_board, int)
                                and _live_board > _dec_board):
                            print("%s %s ABORTA %s: rua avançou (board %d->%d cartas após a decisão) -> não "
                                  "clica rua velha, re-decide"
                                  % (tag, time.strftime("%H:%M:%S"), act, _dec_board, _live_board), flush=True)
                            continue
                        _base = float(tocall) if isinstance(tocall, (int, float)) else 0.0
                        _thresh = max(_base, 0.0) + max(1.5, 0.5 * max(_base, 0.0))
                        if isinstance(_live_tc, (int, float)) and _live_tc > _thresh:
                            print("%s %s ABORTA %s: to_call %.1f->%.1fbb (raise/shove entrou após a decisão) "
                                  "-> plano stale, re-decide" % (tag, time.strftime("%H:%M:%S"), act, _base, _live_tc),
                                  flush=True)
                            continue
                except Exception:
                    pass
            # Tempo gasto no bloco de VISÃO (lobby-guard + evidência + window_detect), SEM o think-sleep.
            # Era o ponto cego que escondia ~9s/clique no multi-conta; agora é medido e logado (visão=).
            _vis = max(0.0, (time.time() - _vist0) - (think if think > 0 else 0.0))
            # ÁRBITRO DE CLIQUE (multi-plataforma): lock GLOBAL do cursor -> NÃO colide com o PPPoker
            # clicando ao mesmo tempo. Se o cursor estiver ocupado pela outra plataforma, PULA (não força).
            _t0 = time.time()
            try:
                with click_lock():
                    _tlock = time.time() - _t0            # espera pelo lock do árbitro (cursor de outra conta)
                    # MOTOR DE ACELERAÇÃO NO EXEC (Eduardo 02/12): o custo REAL da ação é o CURSOR + os
                    # step/panel-delays (exec ~4.7s), NÃO o think (0.8s) que o motor antigo comprimia. Passa o
                    # nº de TELAS vivas (_ntel, já medido/logado) ao executor p/ encurtar a DURAÇÃO do trajeto
                    # min-jerk + os delays, com piso conservador (suprema_click.exec_accel_factor). 1 tela = igual.
                    if _routed is not None:               # clique ÚNICO no centro REAL do botão (visão)
                        C._click_sendinput(int(_routed[0]), int(_routed[1]), speed_factor=C.exec_accel_factor(_ntel))
                        res = {'action': act, 'screen': [tuple(_routed)], 'clicked': True, 'reason': 'CLICOU_VISAO'}
                    else:                                  # coluna do binder OU derivada da barra -> executor por fração
                        res = C.execute(plan, hwnd, armed=True, step_delay=delay, room_index=ri_eff, n_rooms=nr,
                                        n_tables=_ntel)
            except ClickBusy:
                print("%s %s cursor ocupado (outra plataforma) -> pulo o clique [%s]"
                      % (tag, time.strftime("%H:%M:%S"), act), flush=True)
                continue
            _texec = time.time() - _t0                    # lock + movimento do cursor + cliques
            stats["acoes"] += 1
            print("%s %s CLIQUE[m%s/%s] (fila=%.1fs think=%.1fs visão=%.1fs lock=%.1fs exec=%.1fs telas=%s): %s"
                  % (tag, time.strftime("%H:%M:%S"), ri_eff, nr, waited, think, _vis, _tlock, _texec, _ntel, res), flush=True)
            _executed = True                      # A1: clique REALMENTE executado neste item
            _res = res
        except Exception as e:
            print("[AG] clique worker erro: %s" % e, flush=True)
        finally:
            if _shadow_emit is not None:          # A1: grava EXECUTED (com resultado) ou PLAN (aborto)
                try:
                    _shadow_emit("EXECUTED" if _executed else "PLAN", _res if _executed else None)
                except Exception:
                    pass
            try:
                q.task_done()
            except Exception:
                pass


def make_auto_emit(hwnd, *, armed, delay, stats, room=None, room_index_fn=None, n_rooms_fn=None,
                   control=None, overlay=None, click_q=None, shadow=None, revalidate_fn=None,
                   tile_index_fn=None, tile_count_fn=None, account_guard=None):
    """Fábrica do emit (por MESA): decide 1x por spot estável e, se armado, CLICA na COLUNA da
    mesa (room_index/n_rooms -> execute roteia). Cursor volta à posição (restore) p/ multi-mesa.
    Anti-thrash: 1 ação por (sala, hand_id, rua) no pós-flop."""
    acted = {}   # (sala, mão, rua) -> último to_call executado (trava: 1 tentativa, nunca re-clica)
    folded = set()   # (sala, mão) que o hero FOLDOU -> NUNCA mais age nela (bug Q5o: checava pós-flop
                     # uma mão já foldada pré-flop porque as cartas velhas não eram zeradas)
    _tag = ("[AG %s]" % room) if room else "[AG]"

    def auto_emit(state, advice, plan, hero):
        act = (plan or {}).get("action")
        board = (state or {}).get("board") or []
        pos = (state or {}).get("positions", {}).get("hero", "?")
        tocall = (state or {}).get("to_call", {}).get("to_call_bb")
        pot = (state or {}).get("pot", {}).get("pot_bb")
        preset = (plan or {}).get("preset")
        ts = time.strftime("%H:%M:%S")
        _t_enter = time.time()                 # p/ medir o tempo TOTAL até enfileirar (latência oculta)
        posflop = len(board) > 0
        fase = "POS" if posflop else "PRE"
        # TRAVA ABSOLUTA (LEI Eduardo): UMA tentativa por ação, JAMAIS re-clica a mesma. Marcada
        # ANTES de clicar -> se o clique NÃO pegou, ESQUECE e segue o jogo (não retenta). Só age de
        # novo na MESMA mão/rua se enfrentar aposta MAIOR (3bet/4bet real); flicker do to_call NÃO
        # re-dispara (mata o 'raise raise raise' e o mouse indo-e-voltando).
        hkey = (room, (state or {}).get("hand_id"))
        if hkey in folded:         # já FOLDOU esta mão -> nunca age de novo (nem check pós-flop)
            return
        akey = (room, (state or {}).get("hand_id"), (state or {}).get("street"))
        _tc = tocall if isinstance(tocall, (int, float)) else 0.0
        _last = acted.get(akey)
        if _last is not None and _tc <= _last + 1.0:
            print("%s %s %s mão=%s já agiu (to_call %.1f<=%.1f) -> IGNORA (1 tentativa só)"
                  % (_tag, ts, fase, (state or {}).get("hand_id"), _tc, _last), flush=True)
            return
        if act in (A.WAIT, A.ABSTAIN, None):
            print("%s %s %s pos=%s hero=%s board=%s -> %s (não age)" % (_tag, ts, fase, pos, hero, board, act), flush=True)
            return
        acted[akey] = _tc          # MARCA ANTES de clicar -> nunca re-clica a mesma ação
        # SHADOW (A1, laudo 8c87740): registra a DECISÃO do hero UMA vez, com o ESTADO REAL do desfecho.
        # Antes saía SEMPRE "PLAN" (até armado clicando) -> a prova da Fase 5 teve de vir do stdout, não
        # do decisoes.jsonl. Agora: PLAN = só planejada (DRY/PAUSADO) OU abortada ANTES do clique (inclui
        # o aborto NOMEADO do worker: rua stale/mão mudou/lobby/visão); EXECUTED = clique REALMENTE
        # executado, com o resultado. Emitido no DESFECHO (abaixo e no worker), não aqui -> também sai do
        # caminho de latência pré-enfileira (shadow deixa de pesar no hot path do callback do Frida).
        # 1 por ação (o anti-thrash acima já deduplica). Best-effort: nunca derruba o jogo.
        _sh_ms = 0.0
        _seats = (state or {}).get("seats") or {}

        def _emit_shadow(result_state, click_result=None):
            """Grava a decisão com o estado REAL do desfecho. Captura o contexto da decisão (fecho);
            chamável também do worker (thread do clique) p/ o caminho enfileirado."""
            if shadow is None:
                return
            # CONSERTO DE LOG (16/12, NEUTRO — só telemetria, não toca decisão/plano/clique/fila):
            # pós-flop é carve-out DELIBERADO do portão de autoridade (commit_authority.py:39, rótulo
            # 'POSTFLOP_FRACTION'). Antes o shadow logava authority=None/spot=None/node_id=None pós-flop,
            # o que lia como "agressão sem autoridade" (falso alarme da medição 16/12). Aqui só ROTULAMOS
            # a linha de telemetria quando é pós-flop e o advice não trouxe autoridade; preenchemos valor
            # ausente, nunca sobrescrevemos autoridade/nó reais quando o advice os tem.
            _adv = advice or {}
            _log_spot = _adv.get("spot")
            _log_node = _adv.get("node_id") or _adv.get("node")
            _log_authority = _adv.get("authority")
            if posflop and not _log_authority:
                _log_authority = "POSTFLOP_FRACTION"   # mesma string de commit_authority.commit_authority_label
                _st = (state or {}).get("street") or (
                    "river" if len(board) >= 5 else "turn" if len(board) == 4 else "flop")
                if not _log_spot:
                    _log_spot = "postflop"
                if not _log_node:
                    _log_node = "postflop|%s|%s" % (_st, pos if pos not in ("?", None) else "-")
            # PASSO B (16/12, telemetria): grava o tamanho DECIDIDO no click_result (bb/chips/preset),
            # p/ o laudo conferir decidido x aplicado. Rebind LOCAL (não muta o dict do executor);
            # só acrescenta campos — 'action'/'clicked'/'reason' (base do A1) ficam intactos.
            if isinstance(click_result, dict) and act in (A.RAISE, A.ALL_IN):
                _pl = plan or {}
                click_result = {**click_result, "size_bb": _pl.get("size_bb"),
                                "size_chips": _pl.get("chips"), "preset": _pl.get("preset")}
            # F12 (16/12, SÓ-LOG): campo anti-colisão — 🔴 amigo/time na mesa/mão + ação do herói.
            # Lido APENAS da sombra JÁ pendurada no advice (tag_plan_shadow/duo_avoid_shadow) + _seats
            # (ativos na mão), ambos já computados. PURO: não muta advice/plan, não toca decisão/clique.
            _anticol = None
            try:
                import anticollision_log
                _anticol = anticollision_log.anticollision_field(
                    advice or {}, hero_action=act, seats=_seats)
            except Exception:
                _anticol = None
            try:
                shadow.observe(
                    frame=(state or {}).get("hand_id"), table=room, hero_cards=hero,
                    position=(pos if pos not in ("?", None) else None),
                    stack_bb=((_seats.get("hero") or {}).get("stack_bb")),
                    to_call_bb=tocall, spot=_log_spot,
                    node_id=_log_node,
                    validated=(advice or {}).get("validated"),
                    gto_status=(advice or {}).get("status"),
                    gto_recommended=(advice or {}).get("recommended"),
                    bot_action=act, authority=_log_authority,
                    result_state=result_state, click_result=click_result,
                    anticollision=_anticol)
            except Exception:
                pass
        # COLUNA-na-tela (0-based) da mesa + nº de mesas vivas. Calculado e LOGADO também no DRY:
        # é o que o Eduardo confere na validação multi-tela (sala->coluna vs a tela) ANTES de armar.
        _tbi = time.time()
        ri = room_index_fn() if room_index_fn else 0
        nr = n_rooms_fn() if n_rooms_fn else 1
        _bi_ms = (time.time() - _tbi) * 1000.0
        # INSTRUMENTAÇÃO LATÊNCIA (Eduardo 04/12 "ora clica ora morre"): o log do CÉREBRO usa o ts do TOPO
        # do auto_emit, mas shadow.observe (grava telemetria) e o binder (OCR do ID do feltro) rodam ANTES
        # de enfileirar e NÃO entram nos buckets do worker (think/visão/exec). Se somarem segundos, a ação
        # chega velha ao clique (a vez já passou = sit-out). Puro log; dispara só quando passa de 0,5s.
        if _sh_ms > 500.0 or _bi_ms > 500.0:
            print("%s %s LATÊNCIA pré-enfileira: shadow=%.0fms binder=%.0fms [%s]"
                  % (_tag, time.strftime("%H:%M:%S"), _sh_ms, _bi_ms, act), flush=True)
        if ri is None:                     # coluna da mesa não localizada (binder+ordem falharam)
            # TILING (Eduardo 29/11→04/12): em vez de abster cego, ENFILEIRA mesmo sem coluna. FOLD/CALL o
            # worker acha a barra e clica o CENTRO REAL (a barra só aparece na mesa da vez). RAISE/ALL_IN/
            # CHECK: o worker DERIVA a coluna da posição x da barra LIMPA (column_from_bar) e usa o executor
            # por fração. Antes raise/all-in/check abstiam AQUI (=timeout=sit-out, bug 04/12). Se a visão
            # falhar lá, o worker abstém (LEI). Só fica de fora o que não dá p/ rotear com segurança.
            # raise/all-in/check só passam SEM coluna quando há FILA (click_q): a derivação da coluna pela
            # barra (column_from_bar) vive no WORKER. No caminho SÍNCRONO (sem worker) eles abstêm — sem
            # worker não há como derivar a coluna com segurança (clicaria room_index=None).
            _routavel = act in (A.FOLD, A.CALL) or (click_q is not None and act in (A.RAISE, A.ALL_IN, A.CHECK))
            if not _routavel:
                print("%s %s %s pos=%s hero=%s board=%s PLANO=%s -> ABSTÉM: coluna não localizada "
                      "(ação sem rota sem coluna)" % (_tag, ts, fase, pos, hero, board, act), flush=True)
                _emit_shadow("PLAN")       # A1: abortada antes do clique (sem rota) -> PLAN
                acted.pop(akey, None)      # desfaz a trava: ninguém agiu, a próxima atualização re-tenta
                return
            # sem coluna: NÃO aborta -> enfileira com ri=None; o worker roteia/deriva a coluna por visão.
        # TRAVA DE MÃO (bug 29/11, ao vivo multi-conta): FOLD ou ALL-IN = o hero SAIU / COMITOU ->
        # trava a mão INTEIRA (nunca age de novo nela). Sem isto, quando um vilão aposta ATRÁS (o
        # to_call PULA acima de _last+1), o re-disparo legítimo de 3bet/4bet re-ativava a ação numa
        # mão JÁ FOLDADA -> clique FORA DA VEZ do hero: cai na PRÉ-AÇÃO ('deixar Pagar marcado') ou na
        # coordenada do botão da mesa errada. O `folded` existia (L190/209) mas NUNCA era populado.
        if act in (A.FOLD, A.ALL_IN):
            folded.add(hkey)
        try:                               # reporta as telas da Suprema p/ o motor de aceleração (total
            import screen_count            # Suprema+PPPoker). Best-effort.
            # POR JANELA (bug 29/11, duo): no multi-CONTA cada agente é um PROCESSO com seu hwnd. Reportar
            # a chave fixa 'SUPREMA' fazia os 2 agentes gravarem o MESMO arquivo (n=1 cada), um sobrescrevendo
            # o outro -> total()=1 -> SEM aceleração (lento). Chave por hwnd -> os 2 SOMAM (total=2 -> ~0.62).
            screen_count.report('SUPREMA:%s' % hwnd, nr)
        except Exception:
            pass
        allowed = control.execution_allowed() if control is not None else armed
        _label = "" if allowed else ("  [%s: não clica]" % (control.state if control is not None else "DRY"))
        print("%s %s >>> %s col=m%s/%s pos=%s hero=%s board=%s pot=%sbb to_call=%sbb CÉREBRO=%s PLANO=%s%s%s%s"
              % (_tag, ts, fase, ri, nr, pos, hero, board, pot, tocall, advice.get("recommended"), act,
                 (" %s" % plan.get("chips")) if plan.get("chips") is not None else "",
                 (" [%s]" % preset) if preset else "", _label), flush=True)
        if overlay is not None:                          # BADGE na tela: última ação por mesa
            try:
                overlay.set_table("mesa %s" % (room or "?"), "%s %s %s -> %s%s" % (
                    ts, fase, pos, (advice.get("recommended") or act),
                    (" %s" % plan.get("chips")) if plan.get("chips") is not None else ""))
            except Exception:
                pass
        if not allowed:                                  # PAUSADO/DESABILITADO/DRY: loga+mostra, NÃO clica
            _emit_shadow("PLAN")                          # A1: só planejada (não clica) -> PLAN
            return
        # F34 (Eduardo — decisão 5, RAIZ): se ESTE processo é a 2ª instância do MESMO login
        # (perdeu o lock por conta), fica READ-ONLY — não clica nunca. Mata o dobro na origem.
        if account_guard is not None and not account_guard():
            print("%s %s %s ABSTÉM: 2ª instância do MESMO login (lock por conta) -> read-only [%s]"
                  % (_tag, ts, fase, act), flush=True)
            _emit_shadow("PLAN")                          # read-only -> só planejada
            return
        # F34 (Eduardo — decisão 4, CINTO): claim ATÔMICO ENTRE PROCESSOS por
        # (room, hand_id, street, to_call_tier). Fecha o spot p/ qualquer outra instância OU
        # re-percepção (cobre ×N). O latch em memória (acted/folded) já deduplicou ESTE
        # processo; o claim é a rede cruzada. to_call_tier evita barrar 3bet/4bet legítimo na
        # mesma rua (to_call sobe = tier novo). FAIL-OPEN: erro no claim NÃO congela o bot.
        try:
            _street = (state or {}).get("street") or (
                "river" if len(board) >= 5 else "turn" if len(board) == 4 else "flop" if board else "pre")
            if not exec_claim.claim(room, (state or {}).get("hand_id"), _street, to_call=tocall):
                print("%s %s %s ABSTÉM: spot já EXECUTADO por outra instância (F34 claim) [%s]"
                      % (_tag, ts, fase, act), flush=True)
                _emit_shadow("PLAN")                      # abortado antes do clique -> PLAN
                return
        except Exception:
            pass
        # CLIQUE DESACOPLADO (Eduardo 23/11): NÃO clica aqui — isto roda na THREAD DO CALLBACK do Frida;
        # clicar com sleeps BLOQUEIA a entrega de eventos -> backlog -> "mute"/sit-out (a causa real do
        # travamento). ENFILEIRA a ação p/ o worker de clique (1 por vez, sem conflito de cursor entre
        # mesas). A decisão/anti-thrash/log do CÉREBRO já saíram acima (síncronos, corretos). Sem fila
        # (teste/fallback) mantém o clique síncrono.
        if click_q is not None:
            _pre_ms = (time.time() - _t_enter) * 1000.0     # TOTAL do topo do auto_emit até enfileirar
            if _pre_ms > 1000.0:                             # >1s aqui = a ação já nasce velha (sit-out)
                print("%s %s LATÊNCIA auto_emit->fila: %.0fms (shadow=%.0f binder=%.0f) [%s]"
                      % (_tag, time.strftime("%H:%M:%S"), _pre_ms, _sh_ms, _bi_ms, act), flush=True)
            # 11º campo = (revalidate_fn, mão_decidida, board_decidido) p/ a RE-VALIDAÇÃO anti-stale no
            # worker (relê mão/to_call/BOARD VIVO no instante do clique; aborta CALL/CHECK/RAISE/ALL_IN se
            # mudou a mão, entrou raise/shove OU a rua avançou — V3, não clica rua velha).
            _tidx = tile_index_fn() if tile_index_fn else None     # coluna do TILE (roteamento por banda de feltro)
            _tcnt = tile_count_fn() if tile_count_fn else None     # nº de tiles vivos (consistência: 1 banda/tile)
            click_q.put((time.time(), plan, hwnd, ri, nr, posflop, act, tocall, delay, _tag,
                         (revalidate_fn, (state or {}).get("hand_id"), len(board)), _tidx, _tcnt,
                         _emit_shadow))       # 14º campo (A1): o worker emite EXECUTED/PLAN no desfecho
        else:
            think = _human_delay(posflop, act, tocall)
            if think > 0:
                time.sleep(think)
            try:                                   # mesmo motor de aceleração do exec no caminho síncrono
                import screen_count as _sc2
                _nt2 = _sc2.total()
            except Exception:
                _nt2 = 1
            res = C.execute(plan, hwnd, armed=True, step_delay=delay, room_index=ri, n_rooms=nr, n_tables=_nt2)
            stats["acoes"] += 1
            print("%s %s CLIQUE[m%s/%s]: %s" % (_tag, time.strftime("%H:%M:%S"), ri, nr, res), flush=True)
            _emit_shadow("EXECUTED", res)              # A1: clique de fato executado (caminho síncrono)

    return auto_emit


def _is_suprema_agent_proc(name, cmdline):
    """EXATO: casa SO processo PROVADO nosso que roda o agente da Suprema — FONTE
    (python.exe + 'suprema_agente.py' no cmdline) OU FROZEN (Henrique.exe + argumento EXATO
    'suprema-agente', hifen). A limpeza antiga so via a fonte -> no .exe o agente ARMADO anterior
    sobrevivia dono do mutex (laudo 8c87740, incidente c). Lei permanente (15/12, incidente do agente
    ARMADO do Eduardo): o casamento e executavel + ARGUMENTO; NUNCA varredura generica de
    python.exe/Henrique.exe."""
    nm = (name or '').lower()
    cl = cmdline or []
    if nm == 'python.exe' and 'suprema_agente.py' in ' '.join(cl):
        return True
    if nm == 'henrique.exe' and 'suprema-agente' in cl:   # token EXATO = subcomando (nao substring)
        return True
    return False


def _should_kill_agent(*, pid, name, cmdline, ppid, cohort, me, pp, my_cohort):
    """PURA/testável: True se `pid` é uma cópia ÓRFÃ do agente da Suprema (fonte OU frozen) que deve
    morrer na largada. NUNCA mata a si (me), o pai (pp), nem um IRMÃO do MESMO launch — num launch
    MULTI-CONTA (duo) os agentes são irmãos (mesmo pai = o launcher) e NÃO podem se matar (bug 29/11:
    c0 matava o c1 com 'matei cópias órfãs' -> 2ª conta nunca clicava). Irmão = mesmo pai (ppid==pp) OU
    mesmo cohort de launch (NVT_PARENT_PID igual). Só morre quem é de SESSÃO ANTERIOR (pai
    diferente/morto, cohort !=). Identidade por _is_suprema_agent_proc (casamento executavel+argumento,
    lei 15/12)."""
    if pid in (me, pp):
        return False
    if not _is_suprema_agent_proc(name, cmdline):
        return False
    if ppid is not None and ppid == pp:                 # irmão do mesmo launch (mesmo pai) -> não é órfão
        return False
    if my_cohort is not None and cohort is not None and cohort == my_cohort:   # mesmo cohort -> irmão
        return False
    return True


def _kill_other_agents():
    """ROTINA (LEI Eduardo 22/11): LIMPAR ANTES DE INICIAR. TaskStop/kill do launcher NÃO mata o
    filho python -> órfãos acumulam, TODOS hookados na Suprema, colidindo nos hooks SSL -> sit out.
    Na largada, o próprio agente mata as OUTRAS cópias de suprema_agente.py (nunca a si/pai/IRMÃO) antes
    de hookar, garantindo hook ÚNICO. Roda no processo do agente (não no terminal) -> sem bloqueio."""
    try:
        import psutil
        me, pp = os.getpid(), os.getppid()
        my_cohort = os.environ.get('NVT_PARENT_PID')    # launcher duo/multi carimba o cohort (= seu pid)
        killed = []
        for p in psutil.process_iter(['pid', 'name', 'cmdline', 'ppid']):
            try:
                info = p.info
                if info['pid'] in (me, pp):
                    continue
                if not _is_suprema_agent_proc(info.get('name'), info.get('cmdline')):
                    continue                              # identidade EXATA (fonte OU frozen), lei 15/12
                if info.get('ppid') == pp:               # IRMÃO (mesmo pai) -> nunca mata o duo
                    continue
                cohort = None
                if my_cohort is not None:                # só lê env (pode ser caro) se há cohort p/ comparar
                    try:
                        cohort = (p.environ() or {}).get('NVT_PARENT_PID')
                    except Exception:
                        cohort = None
                if not _should_kill_agent(pid=info['pid'], name=info.get('name'),
                                          cmdline=info.get('cmdline'), ppid=info.get('ppid'),
                                          cohort=cohort, me=me, pp=pp, my_cohort=my_cohort):
                    continue
                p.kill()
                killed.append(info['pid'])
            except Exception:
                pass
        if killed:
            import time as _t
            _t.sleep(1.0)      # deixa os hooks dos órfãos soltarem antes de hookar o novo
            print("[AG] limpeza de rotina: matei cópias órfãs %s (hook único garantido)" % killed, flush=True)
    except Exception:
        pass


def classify_mute(silence_evt, silence_read, minute, hook_gate=45, read_gate=30):
    """Classifica o estado do hook de rede a partir do silêncio de EVENTOS de jogo (silence_evt) e de
    BYTES CRUS lidos (silence_read), + o minuto do relógio (p/ janela de break). Puro p/ ser testável.

    Devolve (kind, msg):
      'ok'        -> dados fluindo (silêncio de eventos dentro do normal entre mãos).
      'break'     -> intervalo ~:55->:00: silêncio ESPERADO (todas as mesas param), não é mute.
      'hook_dead' -> 0 bytes crus há muito: hook MORTO. Reabrir a Suprema É a cura (re-injetar NÃO traz
                     dados — medido 24/11, ver suprema_net). Era o caso do c1 (ficou ~2h mudo, 01/12).
      'parser'    -> bytes chegam mas nenhum vira evento: parser/buffer travado. Costuma voltar sozinho
                     em ~3-4min (fix do '{' lixo); NÃO reabrir ainda."""
    if silence_evt <= hook_gate:
        return 'ok', ''
    if minute >= 53 or minute <= 2:
        return 'break', "BREAK (intervalo ~:55->:00) — silêncio esperado, não é hook mudo"
    if silence_read > read_gate:
        return 'hook_dead', ("HOOK MORTO há %ds (0 bytes crus) — FECHE E REABRA a Suprema desta conta "
                             "(re-injetar não traz dados)" % int(silence_evt))
    return 'parser', ("PARSER travado há %ds (bytes chegam, sem evento) — costuma voltar sozinho "
                      "~3-4min; NÃO reabra ainda" % int(silence_evt))


def _reentry_extra_fields(tables, *, tour_id, is_pko, now_minute):
    """F36-contrato (Eduardo): monta o dict `extra` do state_fn de RE-ENTRADA a partir das MESAS vivas.
    PURO/TESTÁVEL (sem Suprema viva). `tables` = iterável de (room, table); cada `table` expõe
    hero_seat, players{seat:{chips}}, bb() e mtt{starting_stack, addons}. Devolve o contrato enriquecido
    (reentry_watcher.build_suprema_estado só injeta no estado o que vier não-None):

      stack_bb      -> MENOR stack (bb) entre as mesas vivas (candidata ao rebuy/add-on).
      room          -> sala/janela dessa candidata — o claim do add-on distingue POR TORNEIO/janela.
      addons_count  -> nº de add-ons já feitos (maior 'addons' visto no stream: suprema_state 'addon'
                       ->'addons') — o claim do add-on distingue POR CONTAGEM.
      addon_break   -> True na janela de intervalo (~:55->:00, mesma régua do classify_mute), quando o
                       add-on fica liberado.
      tournament_id -> id do torneio (teto de 1 rebuy/torneio). format -> 'pko'/'freezeout' (gate
                       rebuy_pko_only). rebuy_stack_bb -> bb com que o hero VOLTARIA (gate dos 50bb).

    Best-effort: todo campo sem fonte viva sai AUSENTE (None) — nunca chuta."""
    best = None
    best_room = None
    start_ss = None                # stack inicial (fichas) do torneio
    cur_bb = None                  # bb atual (fichas)
    addons_seen = None             # maior 'addons' do stream entre as mesas (contagem viva)
    for room, t in tables:
        if t is None:
            continue
        hs = getattr(t, "hero_seat", None)
        players = getattr(t, "players", {}) or {}
        bb = t.bb() if hasattr(t, "bb") else None
        p = players.get(hs) if hs is not None else None
        chips = (p or {}).get("chips") if isinstance(p, dict) else None
        if chips is not None and bb and bb > 0:
            sbb = float(chips) / float(bb)
            if best is None or sbb < best:
                best, best_room = sbb, room     # candidata ao rebuy/add-on = a de MENOR stack
        mtt = getattr(t, "mtt", {}) or {}
        ss = mtt.get("starting_stack")
        if ss and bb and bb > 0:
            start_ss, cur_bb = float(ss), float(bb)
        ac = mtt.get("addons")                  # contagem viva (suprema_state: 'addon' -> 'addons')
        if ac is not None:
            try:
                ac = int(ac)
                addons_seen = ac if addons_seen is None else max(addons_seen, ac)
            except (TypeError, ValueError):
                pass
    out = {"stack_bb": best, "tournament_id": tour_id,
           "format": "pko" if is_pko else "freezeout"}        # gate rebuy_pko_only
    if best_room is not None:
        out["room"] = str(best_room)
    if addons_seen is not None:
        out["addons_count"] = addons_seen
    out["addon_break"] = bool(now_minute >= 53 or now_minute <= 2)  # janela de intervalo (~:55->:00)
    if start_ss and cur_bb:        # LEI Eduardo: bb com que o hero VOLTARIA se recomprar (gate dos 50bb)
        out["rebuy_stack_bb"] = start_ss / cur_bb
    return out


def main():
    _kill_other_agents()          # LIMPAR ANTES DE INICIAR (rotina) — hook único
    ap = argparse.ArgumentParser()
    ap.add_argument("--armed", action="store_true", help="CLICA de verdade (sem isso = DRY, só salva H2N + loga)")
    ap.add_argument("--rebuy", action="store_true", help="(LEGADO) vigia de rebuy sozinho — só vale com --no-reentry; o vigia unificado já cobre rebuy")
    ap.add_argument("--addon", action="store_true", help="(LEGADO) vigia de add-on sozinho — só vale com --no-reentry; o vigia unificado já cobre add-on")
    ap.add_argument("--no-reentry", dest="reentry", action="store_false",
                    help="DESLIGA o vigia UNIFICADO de re-entrada (rebuy+add-on). Default LIGADO: "
                         "identifica a oferta, decide pela política (reentry_policy) e CLICA só quando "
                         "ARMADO/RUNNING (DRY só loga 'faria REBUY/ADDON').")
    ap.add_argument("--rebuy-trigger-bb", dest="rebuy_trigger_bb", type=float, default=40.0,
                    help="CALIBRAR (POLÍTICA §4): recompra só com stack <= isto. Default 40bb.")
    ap.add_argument("--rebuy-pko-only", dest="rebuy_pko_only", action="store_true", default=True,
                    help="POLÍTICA §4 (Eduardo 26/11, LIGADO por default): recompra automática SÓ em PKO/"
                         "bounty. O formato é detectado pelo NOME do torneio (bounty/pko/ko/mystery/knockout). "
                         "Não-PKO -> recompra só MANUAL. Desligue com --no-rebuy-pko-only.")
    ap.add_argument("--no-rebuy-pko-only", dest="rebuy_pko_only", action="store_false",
                    help="DESLIGA o PKO-only: permite recompra automática em qualquer formato de rebuy.")
    ap.add_argument("--no-addon-auto", dest="addon_enabled", action="store_false",
                    help="NÃO fazer add-on automático (default: FAZER sempre que ofertado — +EV, play money).")
    ap.add_argument("--bb", type=float, default=600.0, help="BB semente (o estado usa o BB exato do game_info)")
    ap.add_argument("--seconds", type=float, default=0.0, help="0 = roda até Ctrl+C")
    ap.add_argument("--mode", default="chip_ev")
    ap.add_argument("--stage", default="mid")
    ap.add_argument("--hunt-bounty", dest="hunt_bounty", action="store_true",
                    help="caça de bounty PKO AUTO: injeta a cabeça (base+acumulado, lida do stream) "
                         "por vilão no call-off (alvo bountiado curto coberto -> menos equity). Só em "
                         "--mode pko/pko_icm. Default off (validar ao vivo).")
    ap.add_argument("--head-fraction", dest="head_fraction", type=float, default=0.5,
                    help="fração do buy-in na cabeça: 0.5 PKO (default), 0.75 super-PKO.")
    ap.add_argument("--starting-stack", dest="starting_stack", type=float, default=None,
                    help="stack inicial em fichas (override; senão detecta no começo pelo avgStack).")
    ap.add_argument("--delay", type=float, default=0.15)
    ap.add_argument("--base", default=DEFAULT_BASE, help="pasta base dos .txt H2N")
    ap.add_argument("--tournament", default=None)
    ap.add_argument("--process", default="SupremaPoker.exe")
    ap.add_argument("--pid", type=int, default=None,
                    help="PID do cliente Suprema ESPECÍFICO (MULTI-INSTÂNCIA: 2 contas = 2 agentes, um por "
                         "PID). Sem isso, anexa no maior SupremaPoker.exe (1 instância).")
    ap.add_argument("--hwnd", type=int, default=None,
                    help="HWND da janela do cliente (multi-instância: a janela DESTA conta). Sem isso, "
                         "find_suprema_hwnd escolhe a janela da Suprema.")
    ap.add_argument("--hud-dir", dest="hud_dir", default=None,
                    help="pasta _live p/ a HUD overlay: snapshot por assento, 1 arquivo por SALA "
                         "(table_id=sala). Sem isto NÃO alimenta a HUD (usado quando o launcher sobe o agente).")
    ap.add_argument("--dump-raw", dest="dump_raw", default=None,
                    help="espelha TODOS os eventos crus num .jsonl (evidência durável; paridade c/ o capturador).")
    ap.add_argument("--no-guardiao", dest="guardiao", action="store_false",
                    help="NÃO sobe o guardião de quedas. Default: LIGADO (alarme de crash da Suprema, "
                         "a MESMA regra do PPPoker — pedido do Eduardo 23/11).")
    ap.add_argument("--no-overlay", dest="overlay", action="store_false",
                    help="NÃO mostra o badge de estado na tela. Default: LIGADO (padrão do executável — "
                         "ARMADO/PAUSADO/DESABILITADO sempre-no-topo).")
    ap.add_argument("--no-hotkeys", dest="hotkeys", action="store_false",
                    help="NÃO liga os atalhos globais. Default: LIGADO (Ctrl+Alt+R arma / P pausa / D off "
                         "— você assume as mesas a qualquer hora).")
    ap.add_argument("--no-sitout-guard", dest="sitout_guard", action="store_false",
                    help="DESLIGA o anti-sit-out. Default LIGADO: detecta sit-out por OCR do texto do "
                         "botão 'Estou de volta' (NÃO por cor — cor dava falso-positivo nos botões de "
                         "ação verdes, Eduardo 23/11) e clica Voltar só quando RUNNING.")
    ap.add_argument("--no-bust-guard", dest="bust_guard", action="store_false",
                    help="DESLIGA o vigia de bust. Default LIGADO: detecta o pop-up de CLASSIFICAÇÃO "
                         "(caiu do torneio) por OCR do título + cor dos botões, e clica SAIR (fecha a "
                         "mesa) só quando RUNNING — calibrado no print real 23/11.")
    ap.add_argument("--stop-file", dest="stop_file",
                    default=os.path.join(_HERE, "logs", "suprema_stop.flag"),
                    help="arquivo-gatilho de PARADA LIMPA: ao aparecer, o agente faz unload+detach do "
                         "Frida e sai (sem hook pendurado -> pode relançar SEM fechar a Suprema).")
    args = ap.parse_args()
    if not args.tournament:
        args.tournament = "suprema_%s" % datetime.now().strftime("%Y-%m-%d")

    C.set_dpi_aware()

    # Encerramento LIMPO quando o launcher manda CTRL_BREAK (o agente sobe em grupo próprio): vira
    # KeyboardInterrupt -> propaga pelo run_live -> o finally faz unload+detach do Frida (sem hook
    # pendurado = sem sit out). Só Windows (SIGBREAK); Ctrl+C (SIGINT) segue igual.
    def _raise_kbint(*_a):
        raise KeyboardInterrupt
    _brk = getattr(signal, "SIGBREAK", None)
    if _brk is not None:
        try:
            signal.signal(_brk, _raise_kbint)
        except Exception:
            pass

    hwnd = args.hwnd if args.hwnd else find_suprema_hwnd(args.process)   # multi-instância: hwnd DESTA conta
    if not hwnd:
        print("[AG] janela da Suprema não encontrada.", flush=True)
        return 1
    left, top, w, h = C.client_rect_screen(hwnd)
    print("[AG] hwnd=%s client=%dx%d @ (%d,%d) calibrado=%s" % (hwnd, w, h, left, top, C._CALIBRATED), flush=True)

    # PLANO DE CONTROLE + BADGE NA TELA (padrão do executável, idêntico ao operar_mesa do PPPoker):
    # BotControl (RUNNING/PAUSED/DISABLED; default PAUSED=seguro) + StatusOverlay (faixa sempre-no-topo
    # ARMADO/PAUSADO/DESABILITADO) + HotkeyListener (Ctrl+Alt+R arma / P pausa / D off -> você assume as
    # mesas a qualquer hora, o clique é gated por execution_allowed()). --armed começa ARMADO (RUNNING).
    overlay = StatusOverlay(title="NVT Henrique — Suprema").start() if args.overlay else None

    def _clean_stop(reason):
        # PARADA LIMPA: interrompe a main thread -> KeyboardInterrupt -> o finally do run_live faz
        # unload+detach do Frida. SEM hook pendurado -> dá pra RELANÇAR sem fechar a Suprema (resolve
        # o "por que toda vez tem que fechar a Suprema": o restart era remendo de parada suja).
        print("[AG] parada LIMPA (%s) -> unload+detach do Frida." % reason, flush=True)
        if overlay:
            try:
                overlay.note("parando — detach limpo do Frida…")
            except Exception:
                pass
        _thread.interrupt_main()

    def _on_change(s):
        print("\n>>> HENRIQUE %s <<<\n" % s, flush=True)
        if overlay:
            overlay.set_state(s)
        if s == DISABLED:                 # Ctrl+Alt+D = kill-switch LIMPO (detach, nunca hard-kill)
            _clean_stop("Ctrl+Alt+D (DESABILITADO)")
    control = BotControl(on_change=_on_change)
    if overlay:
        overlay.set_state(control.state)
        overlay.note("Ctrl+Alt+R arma   Ctrl+Alt+P pausa   Ctrl+Alt+D desliga")
    if args.armed:
        control.resume()     # PAUSED -> RUNNING: começa ARMADO (regra Eduardo: teste ao vivo é clicando)
    listener = HotkeyListener(control) if args.hotkeys else None
    if listener:
        listener.start()

    # H2N + DECISÃO + CLIQUE por MESA (MULTI-MESA): SupremaRouter roteia por roomID -> 1 estado,
    # 1 cérebro e 1 builder POR SALA; o clique vai na COLUNA certa (room_index/n_rooms). 1 mesa =
    # idêntico ao de antes (n_rooms=1).
    sink = HandTextSink(base=args.base)
    save = SaveStats()
    # MÃOS OBSERVADAS (Eduardo 30/11, Fase 1): mãos SEM o hero (pós-bust / mesa só observada) são
    # reconstruídas e salvas num sink SEPARADO (base/observed) p/ alimentar stats de vilão, SEM poluir o
    # H2N do hero (importador estrito intacto). on_hand próprio (não revalida saldo do hero, que não existe).
    observed_sink = HandTextSink(base=os.path.join(args.base, 'observed'))
    _obs_count = [0]
    def _obs_on_hand(_text, _hand):
        _obs_count[0] += 1
        print("[H2N-OBS] mão observada #%d salva (vilão, sem hero)" % _obs_count[0], flush=True)
    tour_id = "".join(ch for ch in args.tournament if ch.isdigit()) or datetime.now().strftime("%Y%m%d")
    from assistir_suprema import load_advisor, make_on_state
    import suprema_multi
    advisor = load_advisor()
    stats = {"acoes": 0}
    # SHADOW MODE — instrumentação ARMADA POR PADRÃO em TODA sessão (o gap da auditoria: as
    # sessões 26/27 da Suprema não tinham registro porque o agente não armava o monitor). Grava
    # cada decisão do hero em logs/shadow/decisoes.jsonl. NÃO clica/nem Frida — só registra.
    # Kill-switch p/ DESLIGAR: NVT_SHADOW em {0,off,false,...} (ver shadow_mode.monitor_enabled).
    def _shadow_sink(rec):
        if rec.get("verdict") == "fora_dos_trilhos":
            print("[SHADOW] FORA DOS TRILHOS: %s pos=%s spot=%s | CÉREBRO=%s ação=%s autoridade=%s"
                  % (rec.get("hero_cards"), rec.get("position"), rec.get("spot"),
                     rec.get("gto_recommended"), rec.get("bot_action"), rec.get("authority")), flush=True)
    shadow = shadow_mode.ShadowMonitor(sink=_shadow_sink) if shadow_mode.monitor_enabled() else None
    print("[AG] SHADOW: registro %s (logs/shadow/decisoes.jsonl) — kill-switch NVT_SHADOW."
          % ("ATIVO" if shadow is not None else "DESLIGADO"), flush=True)
    # F34 (Eduardo — decisão 5, RAIZ da ação duplicada): LOCK POR CONTA. A conta só é
    # conhecida depois do stream revelar o hero_uid (bloco duo_partner, abaixo). Quando
    # souber, tomamos UM lock por login; se OUTRO processo vivo já o segura, ESTE é a 2ª
    # instância do MESMO login -> fica READ-ONLY (account_guard devolve False) e nunca clica.
    # NÃO derruba ninguém (regra 1): só se ABSTÉM. O lock libera sozinho na morte do dono.
    _acct = {"uid": None, "lock": None, "lost": False}

    def _ensure_account_lock(hero_uid):
        """Toma o lock da conta UMA vez (no 1º hero_uid conhecido). ClientBusy = 2ª instância
        do mesmo login -> marca lost=True (read-only). Best-effort; nunca derruba o jogo."""
        if hero_uid is None or _acct["uid"] is not None:
            return
        _acct["uid"] = hero_uid
        try:
            from client_lock import account_lock, ClientBusy
            lk = account_lock(hero_uid)
            try:
                lk.acquire()
                _acct["lock"] = lk
                print("[AG] LOCK-CONTA: conta %s AMARRADA a este processo (pid=%s)."
                      % (hero_uid, os.getpid()), flush=True)
            except ClientBusy as e:
                _acct["lost"] = True
                print("[AG] LOCK-CONTA: conta %s JÁ tem agente dono -> ESTE processo fica "
                      "READ-ONLY (não clica). %s" % (hero_uid, e), flush=True)
        except Exception as e:                       # qualquer falha -> não bloqueia (fail-open)
            print("[AG] LOCK-CONTA: indisponível (%s) — sigo sem lock por conta." % e, flush=True)

    def _account_guard():
        return not _acct["lost"]
    router = suprema_multi.SupremaRouter(bb_chips=args.bb)
    # Ordem roomID->COLUNA estável (append-only por 1ª aparição) + contagem de mesas VIVAS (poda
    # bustadas por staleness relativa). NÃO re-ordena (o sorted() antigo embaralhava colunas vivas
    # a cada mesa nova) e NÃO infla n_rooms com mesas que já bustaram. Não há sinal de posição no
    # protocolo (varredura do dump) -> ordem de 1ª aparição; L/R real a validar DRY ao vivo.
    order = suprema_multi.RoomOrder()
    import suprema_tile_binder
    # roomID -> COLUNA por VISÃO (OCR do ID no feltro de cada tile): ANCORA na realidade, não no
    # palpite de ordem de 1ª aparição (que clicava na mesa espelhada ao vivo). 1 mesa = atalho sem OCR.
    binder = suprema_tile_binder.TileBinder(hwnd)
    _ctx = {}                         # room -> {builder, on_state, acc, emit_hud}
    _last_evt = [time.time()]         # watchdog de HOOK MUDO: carimba cada evento recebido
    _last_read = [time.time()]        # carimba cada LEITURA CRUA (bytes SSL): separa 'hook morto (0 bytes)'
    #                                   de 'parser travado (bytes sem evento)' no watchdog (classify_mute)

    raw_fp = None
    if args.dump_raw:                 # evidência crua durável (paridade c/ o capturador)
        os.makedirs(os.path.dirname(os.path.abspath(args.dump_raw)) or ".", exist_ok=True)
        raw_fp = open(args.dump_raw, "a", encoding="utf-8")

    def _n_rooms():
        # TILE = 1 TORNEIO (Agente3 29/11): table-moves do MESMO torneio (roomIDs ..._2/_4/_5) NÃO são
        # 2 mesas tiladas — colapsam em 1 tile. `tile_count` conta TORNEIOS distintos na tela (fim da
        # inflação de live_rooms p/ 3 por table-move, que dava geometria de 3 colunas p/ 2 tiles físicos).
        if order.tile_count() <= 1:        # 1 torneio na tela: caminho de MESA ÚNICA (ancora à direita)
            return 1
        return binder.n_cols or order.tile_count()

    def _room_index(room):
        # NÃO-BLOQUEANTE (Eduardo 04/12): o OCR do binder (~8,8s sob contenção) JAMAIS trava a decisão —
        # refresca em background; a visão por-coluna do worker roteia enquanto o binder não casa. Era a
        # causa raiz do 'ora clica ora morre' (OCR de 8,8s por decisão quando o ID cinza não casava).
        binder.ensure(order.live_tiles(), blocking=False)   # 1 sala POR TORNEIO (tile) -> boxes do binder
        n = _n_rooms()
        col = binder.column_of(room)           # já vem clampado a 0..n-1 (ou None)
        if col is not None:
            return col
        # 1 MESA (sem ambiguidade de coluna): clica pelo caminho de MESA ÚNICA (frac_to_screen ancora à
        # DIREITA, que já pula o Lobby à esquerda — nvt-suprema-lobby-mesa-clique, validado). A blindagem
        # anti-Lobby abaixo só vale a partir de 2+ mesas (onde a coluna é ambígua). Sem isto, 1 mesa
        # abstinha e NÃO CLICAVA (regressão 28/11: "armado mas não clica").
        if order.tile_count() <= 1:
            return 0
        # SEM MAPA DE VISÃO (2+ mesas) -> ABSTÉM. NÃO usar fallback de ordem de 1ª aparição: quando a janela tem
        # o LOBBY ocupando uma coluna (layout real 28/11: [Lobby | mesa | mesa | mesa]), order.index
        # manda a 1ª sala p/ a COLUNA 0 = o LOBBY e o clique de Fold cai no Lobby/chat (bug ao vivo
        # 28/11). A ordem de aparição NÃO sabe onde está o Lobby, logo é insegura. LEI: leitura ruim
        # não clica — clicar a coluna errada/Lobby é pior que abster; a próxima atualização re-tenta.
        print("[AG] binder SEM mapa p/ sala %s (read_tile_ids=0? Lobby na grade?) -> ABSTÉM "
              "(NÃO uso ordem às cegas: col0 pode ser o Lobby)" % room, flush=True)
        return None

    def _live_snap(room):
        """(hand_id, to_call_bb, board_len) VIVO da sala p/ a RE-VALIDAÇÃO anti-stale no instante do
        clique (o worker aborta CALL/CHECK/RAISE/ALL_IN se a mão mudou, o to_call subiu OU a rua
        avançou — V3 — entre a decisão e o clique)."""
        try:
            t = router.table(room)
            if t is None:
                return None
            st, _r = t.to_table_state()
            if st is None:
                return None
            return (st.get("hand_id"), (st.get("to_call") or {}).get("to_call_bb"),
                    len(st.get("board") or []))
        except Exception:
            return None

    def _make_advice_hook(room):
        """ANTI-COLISÃO DUO EM SOMBRA (defensivo/anti-colusão): quando a OUTRA conta do operador
        está sentada NESTA mesma mesa (room real igual), ANOTA no advice o que a política de
        RETIRADA PASSIVA faria (`advice['duo_avoid_shadow']`), SEM alterar `recommended`/plano.
        JAMAIS compara cartas nem escolhe "a melhor mão" (isso seria colusão) — só evita que as
        próprias contas se enfrentem. Tudo best-effort/blindado; o seam em make_on_state já roda
        este hook dentro de try/except. Ver duo_partner.py + duo_avoid.py."""
        _seen = {"hand": None}            # loga 1x por MÃO detectada (sem spam)

        def _hook(table, state, advice):
            # SHADOW pós-flop (Eduardo 03/12): anti-spew (dois pares contrafeitos) + range-bet (vantagem de
            # range). Rodam em TODA mão, ANTES do gate de parceiro. Best-effort e NUNCA alteram
            # recommended/plano — só gravam *_shadow em `advice` e logam 1 linha quando disparam. Homologados
            # offline ([[nvt-posflop-antispew...]], [[nvt-posflop-rangebet...]]); AINDA não armados.
            try:
                _sd = state if isinstance(state, dict) else {}
                _board = _sd.get("board") or []
                _hseat = getattr(table, "hero_seat", None)
                _hp = (getattr(table, "players", {}) or {}).get(_hseat) or {}
                _hcards = _hp.get("cards")
                _pos = (_sd.get("positions") or {}).get("hero")
                _tc = (_sd.get("to_call") or {}).get("to_call_bb")
                _stk = _hp.get("stack_bb")
                _rec = advice.get("recommended") if isinstance(advice, dict) else None
                _pfr = (getattr(table, "preflop_aggressor_seat", None) is not None
                        and getattr(table, "preflop_aggressor_seat", None) == _hseat)
                if _hcards and _board:
                    import postflop_antispew
                    postflop_antispew.attach_shadow(advice, _hcards, _board, action=_rec)
                if _board:
                    import postflop_rangebet_shadow
                    postflop_rangebet_shadow.attach_shadow(
                        advice, board=_board, aggressor=("hero" if _pfr else "other"),
                        to_call=_tc, hero_pos=(_pos if _pos not in ("?", None) else None),
                        hero_stack=_stk, planned_action=_rec)
                if _board:
                    # F18 (OF-1 EM SOMBRA VIVA, SO-LOG): computa a divergencia do no OF-1
                    # (variante p1, gate de textura OFF) sobre o advice pos-flop VIVO e grava
                    # 1 linha por spot em logs/shadow/of1_shadow.jsonl. READ-ONLY: observe_live
                    # NAO muta o advice (recommended/sizing/plan/caveats intocados -> decisao
                    # viva byte-identica on/off) e e best-effort. Kill-switch NVT_OF1_SHADOW.
                    # Pos-flop only (dentro do if _board) -> isolado da sombra PRE-FLOP (F19).
                    import of1_shadow_live
                    of1_shadow_live.observe_live(
                        advice, _sd, table=room, hand_id=_sd.get("hand_id"))
                if _board:
                    # F23 (CBETS EM SOMBRA COMPARATIVA, SO-LOG): computa a recomendacao dos
                    # motores de c-bet (cbet-IP: solver + teoria c-bet vs BB; cbet-OOP:
                    # disciplina de check-range vs contrafactual naive) sobre o advice pos-flop
                    # VIVO e grava 1 linha por FAMILIA em logs/shadow/cbet_shadow.jsonl.
                    # READ-ONLY: observe_live NAO muta o advice (recommended/sizing/plan/caveats
                    # intocados -> decisao viva byte-identica on/off) e e best-effort. Kill-switch
                    # NVT_CBET_SHADOW. Pos-flop only (dentro do if _board) -> isolado do PRE-FLOP (F19).
                    import cbet_shadow_live
                    cbet_shadow_live.observe_live(
                        advice, _sd, table=room, hand_id=_sd.get("hand_id"))
                if isinstance(advice, dict) and (advice.get("antispew_shadow") or advice.get("rangebet_shadow")):
                    _asp = advice.get("antispew_shadow") or {}
                    _rb = advice.get("rangebet_shadow") or {}
                    print("[SHADOW-POSFLOP] mesa=%s board=%s rec=%s | anti-spew=%s | range-bet=%s "
                          "(recommended INALTERADO)" % (room, _board, _rec,
                          _asp.get("would"), _rb.get("would")), flush=True)
            except Exception:
                pass
            import duo_partner
            import duo_avoid
            hero_uid = getattr(table, "hero_uid", None)
            if hero_uid is None:          # sem uid do herói -> no-op silencioso
                return
            _ensure_account_lock(hero_uid)   # F34 (decisão 5): amarra a conta a ESTE processo (ou vira read-only)
            # (a) publica a identidade DESTA conta (pid + room real + uid do herói)
            duo_partner.publish_identity(hero_uid, room, pid=args.pid)
            # (b) registry fresco (poda contas que saíram/bustaram) + uids das OUTRAS contas
            registry = duo_partner.stale_prune(duo_partner.read_registry())
            partner_uids = duo_partner.partner_hero_uids(registry, args.pid)
            partners = duo_partner.detect_partners_at_table(
                table.seat_to_id(), hero_uid, partner_uids, my_room=room, registry=registry)
            if not partners:              # nenhuma outra conta nesta mesa -> no-op silencioso
                return
            # (c) best-effort honesto p/ 'hero foi o agressor inicial' (pré-flop): assento do último
            # raise pré == assento do herói. Na dúvida, False — a sombra carrega validated=False.
            hero_was_first_aggressor = bool(
                getattr(table, "preflop_aggressor_seat", None) is not None
                and getattr(table, "preflop_aggressor_seat", None) == getattr(table, "hero_seat", None))
            to_call = None
            if isinstance(state, dict):
                to_call = (state.get("to_call") or {}).get("to_call_bb")
            duo_avoid.attach_avoid_shadow(
                advice, partners_in_hand=partners,
                hero_was_first_aggressor=hero_was_first_aggressor, to_call=to_call)
            # (d) log UMA linha por mão detectada (sem spam)
            _hand = (state or {}).get("hand_id") if isinstance(state, dict) else None
            if _hand != _seen["hand"]:
                _seen["hand"] = _hand
                _shadow = (advice.get("duo_avoid_shadow") or {}) if isinstance(advice, dict) else {}
                print("[ANTI-COLISÃO] parceiro(s) na mesa %s: seats=%s -> sombra=%s (recommended INALTERADO=%s)"
                      % (room, [p.get("seat") for p in partners], _shadow.get("would_recommend"),
                         (advice or {}).get("recommended") if isinstance(advice, dict) else None), flush=True)

        return _hook

    def _ctx_for(room):
        c = _ctx.get(room)
        if c is None:
            acc = HandAccumulator(room="SupremaPoker", tournament_id=tour_id,
                                  table_tag="%s_%s" % (args.tournament, room), max_seats=9,
                                  sink=sink, on_hand=save.on_hand)
            observed_acc = HandAccumulator(room="SupremaPoker", tournament_id=tour_id,
                                           table_tag="%s_%s_obs" % (args.tournament, room), max_seats=9,
                                           sink=observed_sink, on_hand=_obs_on_hand)
            emit = make_auto_emit(hwnd, armed=args.armed, delay=args.delay, stats=stats, room=room,
                                  room_index_fn=(lambda r=room: _room_index(r)), n_rooms_fn=_n_rooms,
                                  control=control, overlay=overlay, click_q=_click_q, shadow=shadow,
                                  revalidate_fn=(lambda r=room: _live_snap(r)),
                                  tile_index_fn=(lambda r=room: order.tile_index(r)),
                                  tile_count_fn=(lambda: order.tile_count()),
                                  account_guard=_account_guard)   # F34 (decisão 5): 2ª instância do login = read-only
            emit_hud = None
            if args.hud_dir:          # 1 snapshot por SALA (table_id=sala) -> a HUD overlay desenha cada mesa
                try:
                    from suprema_live_emit import SupremaLiveEmitter
                    emit_hud = SupremaLiveEmitter(args.hud_dir, table_id=room)
                except Exception:
                    emit_hud = None
            c = {"acc": acc, "builder": SupremaHandBuilder(acc, observed_acc=observed_acc), "emit_hud": emit_hud,
                 "on_state": make_on_state(advisor, mode=args.mode, stage=args.stage, emit=emit,
                                           hunt_bounty=args.hunt_bounty, head_fraction=args.head_fraction,
                                           starting_stack=args.starting_stack,
                                           advice_hook=_make_advice_hook(room))}
            _ctx[room] = c
        return c

    def on_read(_n):                                     # BYTES CRUS do hook (NET-DIAG read) -> hook VIVO
        _last_read[0] = time.time()                      # (mesmo que não virem evento -> separa dos 2 mutes)

    def on_message(msg):
        _last_evt[0] = time.time()                       # hook VIVO (qualquer evento de jogo recebido)
        room = suprema_multi.room_of(msg)
        if room is None:
            return
        if raw_fp is not None:                           # evidência crua durável (paridade capturador)
            try:
                raw_fp.write(json.dumps({"ts": time.time(), "msg": msg}, ensure_ascii=False) + "\n")
                raw_fp.flush()
            except Exception:
                pass
        order.touch(room, suprema_multi.event_ts(msg))   # ordem estável + liveness (poda bustadas)
        c = _ctx_for(room)
        try:
            c["builder"].feed(msg)
        except Exception:
            pass
        router.feed_json(msg)
        t = router.table(room)
        if t is not None:
            try:
                c["on_state"](t)
            except Exception:
                pass
            if c["emit_hud"] is not None:                # alimenta a HUD overlay (snapshot da sala)
                try:
                    c["emit_hud"](t)
                except Exception:
                    pass

    stop = threading.Event()

    # CLIQUE DESACOPLADO (Eduardo 23/11): fila + 1 thread worker que executa TODOS os cliques (de todas as
    # mesas), UMA ação por vez. Tira o clique da thread do callback do Frida -> a percepção nunca bloqueia
    # -> sem backlog/"mute"/sit-out. O auto_emit (no callback) só decide e ENFILEIRA. Ver _click_worker.
    _click_q = queue.Queue()
    threading.Thread(target=_click_worker, args=(_click_q, stats, stop), daemon=True).start()

    # PARADA LIMPA por ARQUIVO-GATILHO: quem quiser parar o agente só cria `args.stop_file` (ex.: eu,
    # do terminal: `touch logs/suprema_stop.flag`). O watcher remove o arquivo e dispara o _clean_stop
    # (unload+detach). Substitui o hard-kill (TaskStop) que deixava o hook pendurado e exigia reabrir a
    # Suprema. Se o arquivo já existe de uma sessão anterior, limpa na largada p/ não parar na hora.
    try:
        if os.path.exists(args.stop_file):
            os.remove(args.stop_file)
    except Exception:
        pass
    try:                                   # F34: higiene — remove claims de pid morto/antigos na largada
        _swept = exec_claim.sweep()
        if _swept:
            print("[AG] F34 exec_claim: %d claim(s) stale varridos na largada." % _swept, flush=True)
    except Exception:
        pass

    def _stop_file_watcher():
        while not stop.wait(1.0):
            try:
                if os.path.exists(args.stop_file):
                    try:
                        os.remove(args.stop_file)
                    except Exception:
                        pass
                    _clean_stop("stop-file")
                    return
            except Exception:
                pass
    threading.Thread(target=_stop_file_watcher, daemon=True).start()

    if args.guardiao:
        # ALARME DE QUEDA (LEI Eduardo 23/11: a MESMA regra do PPPoker, agora na Suprema). O
        # guardiao.py já vigia SupremaPoker.exe (CLIENTS) — detecta crash/fechamento, registra a
        # assinatura WER e TOCA O ALARME sonoro. Sobe junto, em thread daemon, stand_down=False
        # (só avisa; não desanexa o nosso stack no meio do jogo). Ver [[nvt-guardiao-crashes]].
        try:
            import guardiao
            threading.Thread(target=guardiao.run, kwargs=dict(interval=2.0, stand_down=False),
                             daemon=True).start()
            print("[AG] guardião de quedas ATIVO — alarme de crash (PPPoker+Suprema).", flush=True)
        except Exception as e:
            print("[AG] guardião NÃO subiu (%s) — sigo sem alarme de crash." % e, flush=True)
    # VIGIA UNIFICADO de RE-ENTRADA (rebuy + add-on) — Eduardo 26/11. Identifica a oferta (imagem),
    # decide pela POLÍTICA (reentry_policy, deduplicada + logada) e CLICA só quando ARMADO/RUNNING
    # (DRY loga "faria REBUY/ADDON"). Default LIGADO (--no-reentry desliga -> cai nos vigias legados).
    # O clique é gated por control.execution_allowed() e passa pelo árbitro de cursor (não colide com
    # o PPPoker). Fonte de stack VIVA (best-effort): menor stack_bb entre as mesas vivas (candidata ao
    # rebuy). F36-contrato: o state_fn também expõe room+addons_count+addon_break (claim do add-on por
    # torneio/janela e por contagem) e format (gate pko); fase ainda não exposta -> None (gate não
    # barra). Contrato enriquecido em _reentry_extra_fields. Ver reentry_policy / reentry_watcher.
    if args.reentry:
        # FORMATO p/ o gate rebuy_pko_only (LEI Eduardo 26/11): PKO detectado pelo NOME do torneio
        # (bounty/pko/ko/mystery/knockout) — o sinal mais confiável e sob controle do Eduardo (cadastro).
        import re as _re
        _tour_is_pko = bool(_re.search(r"bounty|pko|mystery|knockout|ca[çc]a|\bko\b",
                                       (args.tournament or "").lower()))

        def _reentry_state_fn():
            # F36-contrato: superfície do state_fn (F34). Coleta as mesas vivas e delega o contrato ao
            # helper PURO _reentry_extra_fields (expõe stack_bb/room/addons_count/addon_break/format/
            # tournament_id/rebuy_stack_bb — room+addons_count p/ o claim do add-on da F36).
            try:
                tables = ((room, router.table(room)) for room in order.live_rooms())
                return _reentry_extra_fields(tables, tour_id=tour_id, is_pko=_tour_is_pko,
                                             now_minute=datetime.now().minute)
            except Exception:
                return {}
        try:
            import reentry_watcher
            import reentry_policy
            _rcfg = reentry_policy.ReentryConfig(
                addon_enabled=args.addon_enabled,
                rebuy_trigger_bb=args.rebuy_trigger_bb,
                rebuy_pko_only=args.rebuy_pko_only)
            threading.Thread(
                target=reentry_watcher.watch_suprema_reentry,
                args=(hwnd, C),
                kwargs=dict(armed=args.armed, control=control, cfg=_rcfg, seconds=args.seconds,
                            state_fn=_reentry_state_fn, stop=stop,
                            log=lambda m: print(m, flush=True)),
                daemon=True).start()
            print("[AG] vigia de RE-ENTRADA (rebuy+add-on) ATIVO%s — política: add-on=%s, rebuy<=%.0fbb"
                  "%s. Decisão deduplicada+logada; clique gated por RUNNING + árbitro de cursor."
                  % ("" if args.armed else " [DRY]", "SIM" if args.addon_enabled else "NÃO",
                     args.rebuy_trigger_bb, " (PKO only)" if args.rebuy_pko_only else ""), flush=True)
        except Exception as e:
            print("[AG] vigia de re-entrada NÃO subiu (%s)." % e, flush=True)
        if args.rebuy or args.addon:
            print("[AG] (--rebuy/--addon LEGADOS ignorados: o vigia unificado já cobre os dois; "
                  "use --no-reentry p/ voltar aos antigos.)", flush=True)
    else:
        # LEGADO (--no-reentry): os dois vigias antigos, independentes (sem núcleo de política).
        if args.rebuy:
            threading.Thread(target=_rebuy_loop, args=(hwnd, args.armed, args.seconds, stop), daemon=True).start()
        if args.addon:
            try:
                import suprema_addon as ADD
                threading.Thread(
                    target=ADD.watch_and_addon,
                    args=(hwnd, C),
                    kwargs=dict(armed=args.armed, timeout_s=(args.seconds or 1e9), stop=stop),
                    daemon=True).start()
                print("[AG] vigia de ADD-ON/re-entrada (LEGADO) ATIVO%s (não clica se o botão estiver "
                      "cortado — alargue a janela)." % ("" if args.armed else " [DRY]"), flush=True)
            except Exception as e:
                print("[AG] vigia de add-on NÃO subiu (%s)." % e, flush=True)

    # WATCHDOG DE HOOK MUDO: se nenhum evento chega há >15s, o hook pode estar pendurado (religou com
    # a Suprema aberta = o bug recorrente). Em vez de ficar parado em silêncio, AVISA na tela (badge)
    # e no log; some quando os eventos voltam. Mata o mistério "não clica e não sei por quê".
    def _mute_watchdog():
        # 45s: lull normal entre mãos (herói espera) NÃO alarma; mute de verdade = silêncio permanente.
        # Distingue a CAUSA pelo byte cru (on_read, via classify_mute): HOOK MORTO (0 bytes -> reabrir a
        # Suprema É a cura) vs PARSER travado (bytes chegam, sem evento -> recupera sozinho ~3-4min).
        # ESCALA: re-avisa a cada 60s enquanto persiste. (c1 ficou ~2h mudo com UM aviso só que passou
        # batido, 01/12 — o aviso 1x-e-silêncio era o buraco real.) Break: avisa 1x calmo, sem escalar.
        REWARN = 60.0
        last_warn = [0.0]                 # ts do último print do episódio de mute (0 = fora de episódio)
        in_break = [False]
        while not stop.wait(3.0):
            now = time.time()
            silence = now - _last_evt[0]
            kind, m = classify_mute(silence, now - _last_read[0], datetime.now().minute)
            if kind == 'ok':
                if last_warn[0] or in_break[0]:        # recuperou -> limpa badge e rearma o episódio
                    if overlay:
                        try: overlay.note("")
                        except Exception: pass
                    if not in_break[0]:
                        print("[AG] ✓ dados de volta (silêncio encerrado).", flush=True)
                    last_warn[0], in_break[0] = 0.0, False
                continue
            if kind == 'break':
                if overlay:
                    try: overlay.note("⏸ " + m)
                    except Exception: pass
                if not in_break[0]:
                    print("[AG] ⏸ %s" % m, flush=True)
                    in_break[0] = True
                continue
            in_break[0] = False                        # hook_dead | parser: badge + ESCALA a cada 60s
            if overlay:
                try: overlay.note("⚠ " + m)
                except Exception: pass
            if (now - last_warn[0]) >= REWARN:          # 1º aviso e depois a cada 60s -> NÃO passa batido
                print("[AG] ⚠ %s" % m, flush=True)
                last_warn[0] = now
    threading.Thread(target=_mute_watchdog, daemon=True).start()

    # HEARTBEAT do contador de TELAS (bug 29/11, duo): o report só saía quando o agente DECIDIA; se
    # uma conta passava >25s sem decidir, seu arquivo vencia (stale) e a OUTRA voltava a ver 1 tela ->
    # aceleração oscilava. Este pulso mantém 'SUPREMA:<hwnd>' FRESCO com o nº de mesas vivas, sempre que
    # a mesa está aberta (independe de decidir) -> telas=2 estável enquanto as 2 contas rodam.
    def _screens_heartbeat():
        try:
            import screen_count as _sc
        except Exception:
            return
        while not stop.wait(5.0):
            try:
                _sc.report('SUPREMA:%s' % hwnd, _n_rooms())
            except Exception:
                pass
    threading.Thread(target=_screens_heartbeat, daemon=True).start()

    # ANTI-SIT-OUT (LEI Eduardo 23/11): vigia a TELA (independente do hook); se o hero fica SIT-OUT,
    # clica "Estou de volta" p/ reentrar. Default LIGADO (--no-sitout-guard desliga). DETECÇÃO POR OCR
    # do TEXTO do botão ('volta' presente = sit-out), NÃO por cor — a 1ª versão por cor dava falso-
    # positivo nos botões de ação verdes (Pagar/Aumentar) e clicava antes da ação chegar. Validado nos
    # pixels reais (sit-out='Estou de volta'; sua vez='Desistir/Pagar...'). Ver suprema_sitout.
    if args.sitout_guard:
        try:
            import suprema_sitout
            threading.Thread(target=suprema_sitout.sitout_watch, args=(hwnd, control, stop),
                             kwargs=dict(seconds=args.seconds), daemon=True).start()
            print("[AG] anti-sit-out ATIVO (--sitout-guard).", flush=True)
        except Exception as e:
            print("[AG] anti-sit-out NÃO subiu (%s)." % e, flush=True)

    # VIGIA DE BUST (Eduardo 23/11): caiu do torneio -> pop-up CLASSIFICAÇÃO -> clica SAIR (fecha a
    # mesa). Independente do hook; calibrado no print real (título por OCR + botões por cor). Só age
    # ARMADO. Default LIGADO (--no-bust-guard desliga). Ver suprema_bust.
    if getattr(args, "bust_guard", True):
        try:
            import suprema_bust
            # REGISTRO DE RESULTADO (painel diário): ao bustar, grava 1 linha por torneio/coluna no
            # jsonl que o painel lê (session_summary). Vale em DRY também (o bust aconteceu). Best-effort:
            # lê mtt/bounty direto dos atributos da mesa viva (estável; o método de decisão retorna None
            # sem cartas do hero no bust) + buy-in da Grade do Dia. Ver suprema_results.
            import suprema_results as _RES
            _sess_id = _RES.new_session_id()
            # F20 Passo 2 (registro): o nome/id/buy-in do torneio saem da GRADE REAL do gestor
            # (grade_store/logs/grade.json), casando o torneio JOGADO por HORÁRIO DE LARGADA (+ tipo
            # vivo no bust). NÃO lê mais o grade_do_dia.json (inexistente na instalação -> sempre None).
            # Snapshot read-only da grade na largada; a largada ~ o início do torneio é a chave honesta.
            _grade_date = datetime.now().strftime("%Y-%m-%d")
            _launch_min = datetime.now().hour * 60 + datetime.now().minute
            try:
                import grade_store as _GS
                _grade = _GS.GradeStore.load()
            except Exception as _e:
                _GS, _grade = None, None
                print("[AG] grade real p/ registro NÃO carregou (%s) — nome/id/buy-in ficam sintéticos."
                      % _e, flush=True)

            def _resolve_real(live_type=None):
                """Casa o torneio jogado com a grade REAL (horário de largada + tipo vivo) -> (name,
                tournament_id, buyin). Sem casamento confiável -> devolve o SINTÉTICO (nome do
                lançador + tour_id) e buyin None (NUNCA chuta). Best-effort: nunca lança no vigia."""
                try:
                    if _grade is not None:
                        hit = _grade.resolve_played(_grade_date, _launch_min, mtt_type=live_type)
                        if hit:
                            nm = (str(hit.get("name") or "").strip() or args.tournament)
                            rid = (str(hit.get("tournament_id") or "").strip()
                                   or str(hit.get("id") or "").strip() or tour_id)
                            bi = hit.get("buyin")
                            bi = (bi if isinstance(bi, (int, float)) and not isinstance(bi, bool)
                                  and bi > 0 else None)
                            return nm, rid, bi
                except Exception:
                    pass
                return args.tournament, tour_id, None

            # CONTA (c0/c1 no DUO): derivada do nome da pasta base (.../live/c0). Carimba cada linha
            # p/ as métricas POR CONTA do painel (Eduardo 03/12). Fora do DUO vira o nome da base.
            _account = os.path.basename(os.path.normpath(args.base)) or None
            _bust_recorded = set()
            _FT_SEATS = 9           # mesa final da Suprema (9-max); abaixo disso = resultado importante

            def _state_for_column(col):
                try:
                    live = order.live_rooms()
                    room = next((r for r in live if binder.column_of(r) == col), None)
                    if room is None and live:
                        room = live[-1]
                    t = router.table(room) if room else None
                    if t is None:
                        return None
                    return {'mtt': dict(getattr(t, 'mtt', {}) or {}),
                            'players': getattr(t, 'players', {}) or {},
                            'hero_seat': getattr(t, 'hero_seat', None)}
                except Exception:
                    return None

            def _resultado_importante(row):
                # Eduardo 03/12: galeria SÓ guarda resultado importante (ITM / mesa final / com prêmio).
                # Cair ANTES do ITM não rende print. Sem sinal de importância -> NÃO captura (evita ruído).
                if not isinstance(row, dict):
                    return False
                if row.get('itm') is True or row.get('reached_ft'):
                    return True
                p = row.get('prize')
                if isinstance(p, (int, float)) and not isinstance(p, bool) and p > 0:
                    return True
                rk = row.get('rank')
                return isinstance(rk, int) and rk <= _FT_SEATS

            _real_logged = set()

            def _on_bust(column=None, tile=None):
                # Registra PRIMEIRO (daí temos rank/itm), DEPOIS captura o print — mas só se for importante.
                # F20 Passo 2: resolve o nome/id/buy-in REAIS da grade pelo horário de largada + TIPO VIVO
                # (lido do stream desta coluna no bust). O estado é buscado UMA vez e reusado no gravador.
                _st = _state_for_column(column)
                _live_type = ((_st or {}).get("mtt") or {}).get("type")
                _nm, _rid, _bi = _resolve_real(_live_type)
                if column not in _real_logged:
                    _real_logged.add(column)
                    _sint = (_rid == tour_id and _nm == args.tournament)
                    print("[AG] registro col%s: torneio=%r id=%s buyin=%s (%s)"
                          % (column, _nm, _rid, _bi,
                             "SINTÉTICO — sem casamento na grade" if _sint else "REAL (grade)"),
                          flush=True)
                rec = _RES.make_bust_recorder(
                    session_id=_sess_id, tournament_id=_rid, name=_nm,
                    buyin=_bi, get_state=(lambda s=_st: s),
                    recorded=_bust_recorded, account=_account)
                row = rec(column=column, tile=tile)
                # GALERIA DE PRÊMIOS (Eduardo 29/11, gate 03/12): print da CLASSIFICAÇÃO numa pasta durável
                # (<base>/premios/), só quando o resultado é importante. Best-effort, nunca quebra o registro.
                try:
                    if _resultado_importante(row):
                        import suprema_galeria
                        _gal = os.path.dirname(args.base) or args.base   # galeria COMPARTILHADA (.../live/premios)
                        _p = suprema_galeria.save_prize_shot(_gal, hwnd=hwnd, tile=tile)
                        if _p:
                            print("[AG] 🏆 PRÊMIO salvo na galeria (resultado importante): %s" % _p, flush=True)
                except Exception:
                    pass
                return row

            threading.Thread(target=suprema_bust.bust_watch, args=(hwnd, control, stop),
                             kwargs=dict(seconds=args.seconds, on_bust=_on_bust), daemon=True).start()
            print("[AG] vigia de BUST ATIVO (--bust-guard) + registro de resultado (sessão %s)."
                  % _sess_id, flush=True)
        except Exception as e:
            print("[AG] vigia de bust NÃO subiu (%s)." % e, flush=True)

    # ESTADO VIVO p/ ALARMES (Eduardo 26/11): grava {room:{table:{mtt}}} no MESMO shape do estado_mesa.json
    # do PPPoker, com os campos CANÔNICOS (places_paid->itm_player_num, players_total->total_player_num,
    # players_left->alive_player_num) p/ o guardião tocar FT/ITM/QUEDA (alarmes.snapshot_suprema_multi).
    # SPLIT POR CONTA (01/12, anti-clobber): cada agente grava o SEU `estado_suprema_<pid>.json`. Antes os 2
    # agentes do duo gravavam o MESMO `estado_suprema.json` (1 slot) -> com c0 ITM/bustando e c1 congelado
    # (hook morto) o slot PISCAVA e o guardião GRITAVA QUEDA/ITM a cada tick. Arquivos separados => c0 e c1
    # rastreados INDEPENDENTES pelo AlarmeWatcher (chaves 'sup:<pid>:<room>'); 1 QUEDA por conta no bust real.
    def _estado_suprema_loop():
        import json as _json, tempfile as _tmp
        _acct = int(args.pid or os.getpid())
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs",
                            "estado_suprema_%d.json" % _acct)

        def _canon(m):
            m = m or {}
            return {"rank": m.get("rank", 0), "itm_player_num": m.get("places_paid", 0),
                    "total_player_num": m.get("players_total", 0),
                    "alive_player_num": m.get("players_left", 0),
                    "current_reward_ppcoins": m.get("prize", m.get("_min_reward", 0))}

        while not stop.is_set():
            try:
                est = {}
                for room in order.live_rooms():
                    t = router.table(room)
                    m = dict(getattr(t, "mtt", {}) or {}) if t is not None else {}
                    if m.get("players_left") or m.get("players_total"):
                        est[str(room)] = {"table": {"mtt": _canon(m)}}
                d = os.path.dirname(path)
                os.makedirs(d, exist_ok=True)
                fd, tmp = _tmp.mkstemp(dir=d, suffix=".tmp")
                os.close(fd)
                with open(tmp, "w", encoding="utf-8") as f:
                    _json.dump(est, f, ensure_ascii=False)
                os.replace(tmp, path)
            except Exception:
                pass
            stop.wait(2.5)
    threading.Thread(target=_estado_suprema_loop, daemon=True).start()

    print("[AG] AGENTE no ar MULTI-MESA (estado=%s). Salva H2N em %s %s%s" % (
        control.state, sink.base, "| re-entrada ON" if args.reentry else "| re-entrada OFF",
        "" if _HAS_PARSER else " | (sem parser)"), flush=True)
    # BANNER ICM/ITM no startup (Eduardo 01/12: "já ter a percepção do ITM e jogar ICM perto da bolha").
    # A percepção é AUTOMÁTICA e default-on: o agente sobe com (chip_ev,mid) = o SINAL de auto; o
    # suprema_icm_stage lê a mesa VIVA (players_left/places_paid) e sobe p/ ICM na aproximação (pré-ITM),
    # bolha e mesa final. Só este print é novo — a lógica já existia; o c1 ficou sem ICM por DADO (hook
    # morto), não por estar desligado. Deixa VISÍVEL a cada abertura p/ confirmar que está armado.
    try:
        import suprema_icm_stage as _sis
        if args.mode == 'chip_ev' and args.stage == 'mid':
            if _sis.auto_enabled():
                print("[AG] ICM/ITM: percepção AUTOMÁTICA LIGADA — lê a mesa (players_left/places_paid) "
                      "e sobe p/ ICM na aproximação (pré-ITM), na bolha e na mesa final.", flush=True)
            else:
                print("[AG] ICM/ITM: auto-estágio DESLIGADO (NVT_SUPREMA_AUTO_STAGE) — chip-EV fixo. "
                      "Remova a env p/ religar.", flush=True)
        else:
            print("[AG] ICM/ITM: OVERRIDE MANUAL (--mode %s --stage %s) — auto-estágio não sobrescreve."
                  % (args.mode, args.stage), flush=True)
    except Exception:
        pass
    # F15 (flip): modo de villain_stats VISÍVEL no log de abertura (sem estado escondido).
    try:
        import villain_stats_shadow as _vss_boot
        _vss_boot.emit_mode_banner(reason='boot')
    except Exception:
        pass
    try:
        suprema_net.run_live(bb_chips=args.bb, on_message=on_message, on_state=None,
                             seconds=args.seconds, process=args.process, pid=args.pid,
                             on_read=on_read)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        for c in _ctx.values():
            try:
                c["acc"].on_hand_over()
            except Exception:
                pass
        if raw_fp is not None:
            try:
                raw_fp.close()
            except Exception:
                pass
        if listener is not None:
            try: listener.stop()
            except Exception: pass
        if overlay is not None:
            try: overlay.stop()
            except Exception: pass
    print("[AG] fim. ações=%d | salas(vivas)=%s | todas=%s | mãos H2N: %d OK, %d saldo!=0, %d falha | arquivos: %d"
          % (stats["acoes"], order.live_rooms(), order.all_rooms(),
             save.ok, save.unbalanced, save.bad, len(sink.written)), flush=True)
    # F15 (flip): cobertura de reads (taxa de chegada ao vivo) reportada ao fim da sessão.
    try:
        import villain_coverage_report as _vcr
        print(_vcr.report(), flush=True)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
