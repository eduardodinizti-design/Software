"""DUMPER passivo do PPPoker (READ-ONLY) — AUTO-CAPTURA no instante da ação do hero.

LEI [[nvt-metodo-teste-autocaptura]]: NADA de captura sincronizada por "pronto/agora/vai" (o delay
humano↔shell sempre perde o instante). Quem está no tick certo é o código -> o código grava. Este
processo FICA RODANDO, lê logs/estado_mesa.json e, no EXATO tick em que `heroturn=true` numa mesa,
captura o frame da janela e roda a cadeia do clicker OFFLINE (projeção por roomid -> read_action_buttons
-> coord de tela), gravando um relatório + o recorte + o rodapé em logs/ppp_dumps/. UMA vez por decisão
(dedup por mão/rua/tocall). NUNCA clica, NUNCA escreve no estado (só leitores; não colide com o emitter).
Storage BOUNDED (mantém só os últimos N). Eu (assistente) inspeciono os dumps async, sem timing.

Uso:  python ppp_dump.py            (vigia contínuo; Ctrl+C/CTRL_BREAK p/ sair)
      python ppp_dump.py --once     (captura a próxima vez do hero e sai)
Tudo injetável p/ teste offline (load_state/capture/discover/read_buttons/clock/sleep).
"""
from __future__ import annotations

import argparse
import json
import os
import time

try:                                     # P-2: ancora o default numa RAIZ determinística
    from app_paths import anchor as _anchor
except Exception:                        # fallback: comportamento legado (relativo ao CWD)
    def _anchor(p):
        return p

# ANCORADO (P-2): antes relativo ao CWD. Casa com a raiz do app (base_dir/NVT_HOME).
DUMPS = _anchor(os.path.join('logs', 'ppp_dumps'))


def set_dpi_aware():
    import ctypes
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))   # PER_MONITOR_V2
        return True
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
            return True
        except Exception:
            return False


def _tbl(t):
    """O sub-dict `table` do objeto da mesa (heroturn/tocall/board/heroseat vivem AÍ no estado real
    {roomid:{ts,room,table,players,hero_cards_mt}}). Cai no próprio t se não houver (estado flat/teste)."""
    inner = (t or {}).get('table')
    return inner if isinstance(inner, dict) else (t or {})


def hand_sig(rid, t):
    """Chave de dedup: UMA captura por (mesa, cartas do hero, nº de cartas do board, to_call bucket).
    Muda a cada decisão nova (nova mão/rua/aposta); não re-grava o mesmo spot em todo tick. PURA."""
    tbl = _tbl(t)
    cards = tuple((t or {}).get('hero_cards_mt') or [])
    board_n = len(tbl.get('board') or [])
    tocall = round(float(tbl.get('tocall') or 0.0), 1)
    return (str(rid), cards, board_n, tocall)


def hero_turn_tables(state):
    """Lista de (roomid, obj-da-mesa) com heroturn=true no estado {roomid:{...,table:{heroturn}}}. PURA."""
    out = []
    for rid, t in (state or {}).items():
        if isinstance(t, dict) and _tbl(t).get('heroturn'):
            out.append((rid, t))
    return out


def prune_dumps(outdir, keep=40):
    """Mantém só os `keep` dumps mais novos (por mtime); remove os velhos. Conta por relatório .json."""
    try:
        reps = sorted((os.path.join(outdir, f) for f in os.listdir(outdir) if f.endswith('.json')),
                      key=os.path.getmtime)
    except FileNotFoundError:
        return
    for rep in reps[:-keep] if keep > 0 else []:
        stem = rep[:-5]
        for ext in ('.json', '.png', '_footer.png', '_crop.png'):
            try:
                os.remove(stem + ext)
            except OSError:
                pass


def _center_screen(box_in_crop, view, to_screen):
    """Centro de tela de um box (coords do CROP) via origin + to_screen. Devolve [cx, cy] inteiros."""
    bx, by, bw, bh = box_in_crop
    ox, oy = view['origin']
    sx, sy, sw, sh = to_screen((ox + bx, oy + by, bw, bh),
                               window_rect=view['window_rect'], frame_size=view['full_size'])
    return [int(sx + sw / 2), int(sy + sh / 2)]


def chain_report(rid, entry, decision, view, *, read_buttons, to_screen, resolve=None):
    """Resultado PURO da cadeia dado o VIEW (ppp_grab.build_view) + a DECISÃO do cérebro: lê a barra de
    botões, mapeia cada botão p/ coord de TELA e (se `resolve`) marca QUAL botão o agente clicaria p/ o
    `recommended` e ONDE na tela. Dict serializável (sem imagem). NÃO clica."""
    tbl = _tbl(entry)
    d = decision or {}
    rep = {'roomid': str(rid), 'recommended': d.get('recommended'), 'pos': d.get('pos'),
           'hero': d.get('hero') or entry.get('hero_cards_mt'), 'to_call_bb': d.get('to_call_bb'),
           'tocall': tbl.get('tocall'), 'board_n': len(tbl.get('board') or []),
           'window_rect': list(view['window_rect']), 'crop_box': list(view['box'])}
    br = read_buttons(view['crop'])
    rep['buttons_status'] = br.get('status')
    btns = br.get('buttons') or []
    rep['buttons'] = [{'label': b.get('label'), 'crop_box': list(b['box']),
                       'screen_center': _center_screen(b['box'], view, to_screen)}
                      for b in btns if b.get('box')]
    rep['n_buttons'] = len(rep['buttons'])
    if resolve is not None:                          # o que o AGENTE faria com esta barra + recommended
        r = resolve(d.get('recommended'), br, to_call_bb=d.get('to_call_bb'))
        rep['resolve_kind'] = r.get('kind')
        rep['resolve_action'] = r.get('action')
        rep['resolve_reason'] = r.get('reason')
        if r.get('kind') == 'single' and r.get('box'):
            rep['click_screen'] = _center_screen(r['box'], view, to_screen)   # ONDE o clique cairia
    return rep


def _save_dump(outdir, rid, frame, view, rep, keep):
    """Grava relatório .json + recorte + rodapé (bounded). Só IO (não testado offline)."""
    from PIL import Image
    os.makedirs(outdir, exist_ok=True)
    stem = os.path.join(outdir, '%s_%s' % (time.strftime('%Y%m%d_%H%M%S'), rid))
    with open(stem + '.json', 'w', encoding='utf-8') as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)
    try:
        x, y, w, h = view['box']
        crop = frame[y:y + h, x:x + w]
        Image.fromarray(crop).save(stem + '_crop.png')
        Image.fromarray(crop[int(h * 0.78):h, :]).save(stem + '_footer.png')   # rodapé (barra de botões)
    except Exception:
        pass
    prune_dumps(outdir, keep)
    return stem


def _grab_view(rid, frame, wr, render, tiles, log):
    """VIEW da mesa `rid`: projeção por roomid (robusto a mesas coladas) e, se não houver tile, cai no
    single (maior feltro). Ambos ancorados na janela (window_rect REAL). None se abstém."""
    import ppp_grab as G
    if render and tiles and (str(rid) in tiles or rid in tiles):
        gp = G.make_grab_window_proj(0, tiles_source=lambda: (render, tiles),
                                     capture=lambda r: frame, discover_rect=lambda h: wr,
                                     log=lambda *a, **k: None)
        v = gp(rid)
        if v is not None:
            return v
    gs = G.make_grab_window(0, capture=lambda r: frame, discover_rect=lambda h: wr,
                            detect=lambda rgb, max_tables=6: [], log=lambda *a, **k: None)
    return gs()


def run(*, entries_source, decide, capture, discover_rect, tiles_source, read_buttons=None,
        to_screen=None, resolve=None, outdir=DUMPS, keep=40, interval=0.25, once=False, stop=None,
        clock=time.time, sleep=time.sleep, log=print):
    """Laço vigia: a cada `interval`s lê as mesas (entries_source -> [(roomid, entry)]) e roda o CÉREBRO
    (decide(roomid, entry) -> dict). Quando status=='ADVICE' com recommended (= a MESMA condição em que o
    agente AGE) e a mão é NOVA (hand_sig), captura o frame e grava o dump da cadeia completa (projeção ->
    read_action_buttons -> resolve_click -> coord de tela). Dispara pelo CÉREBRO, não pelo flag heroturn
    cru (que não resolve o assento). Tudo injetável. Para no `stop` ou, se `once`, após o 1º dump. NÃO
    clica. Devolve o nº de dumps."""
    if read_buttons is None:
        from table_reading.action_buttons import read_action_buttons as read_buttons
    if to_screen is None:
        from screen_coords import rect_frame_to_screen as to_screen
    if resolve is None:
        from ppp_execute import resolve_click as resolve
    seen = set()
    done = 0
    log('[dump] vigia ATIVO (read-only). Jogue normal; gravo sozinho na sua vez. outdir=%s' % outdir)
    while stop is None or not stop.is_set():
        try:
            entries = entries_source()
        except Exception:
            entries = []
        for rid, entry in entries:
            try:
                d = decide(rid, entry)
            except Exception as e:
                log('[dump] %s decide falhou: %s' % (rid, e)); continue
            if not d or d.get('status') != 'ADVICE' or not d.get('recommended'):
                continue
            sig = hand_sig(rid, entry)
            if sig in seen:
                continue
            seen.add(sig)
            wr = discover_rect()
            frame = capture(wr) if wr is not None else None
            if frame is None:
                log('[dump] %s vez do hero mas sem frame/rect -> pulo' % rid); continue
            try:
                render, tiles = tiles_source()
            except Exception:
                render, tiles = (None, {})
            view = _grab_view(rid, frame, wr, render, tiles, log)
            if view is None:
                log('[dump] %s vez do hero mas grab=None (ocluído/sem tile) -> pulo' % rid); continue
            rep = chain_report(rid, entry, d, view, read_buttons=read_buttons,
                               to_screen=to_screen, resolve=resolve)
            stem = _save_dump(outdir, rid, frame, view, rep, keep)
            done += 1
            log('[dump] GRAVADO %s rec=%s | botoes=%s n=%d resolve=%s click=%s | %s' % (
                rid, rep.get('recommended'), rep['buttons_status'], rep['n_buttons'],
                rep.get('resolve_action') or rep.get('resolve_reason'), rep.get('click_screen'),
                os.path.basename(stem)))
            if once:
                return done
        if once and done:
            return done
        sleep(interval)
    return done


def _load_advisor():
    """Cérebro compartilhado (mesmos packs da Suprema/PPPoker) — fonte da verdade única."""
    from assistir_suprema import load_advisor
    return load_advisor()


def main(argv=None):
    ap = argparse.ArgumentParser(description='Dumper passivo PPPoker (auto-captura na vez do hero).')
    ap.add_argument('--once', action='store_true', help='captura a próxima vez do hero e sai.')
    ap.add_argument('--interval', type=float, default=0.25)
    ap.add_argument('--keep', type=int, default=40, help='nº de dumps a manter (bounded).')
    ap.add_argument('--live', default=os.path.join('logs', 'estado_mesa.json'))
    ap.add_argument('--tiles', default=os.path.join('logs', 'tiles.json'))
    args = ap.parse_args(argv)
    set_dpi_aware()
    import ppp_grab as G
    import operar_mesa
    from pppoker_replay import decide_entry, load_capture
    advisor = _load_advisor()

    def entries_source():
        try:
            return load_capture(args.live)
        except Exception:
            return []

    def decide(rid, entry):
        return decide_entry(rid, entry, advisor)

    def discover_rect():
        wins = operar_mesa.discover_pppoker().get('windows', [])
        return operar_mesa._discover_rect(wins[0]['hwnd']) if wins else None

    import threading
    stop = threading.Event()

    def _log(*a):
        print(*a, flush=True)          # flush: stdout redirecionado a arquivo bufferiza senão

    try:
        run(entries_source=entries_source, decide=decide, capture=G.imagegrab_capture,
            discover_rect=discover_rect, tiles_source=lambda: G.load_tiles_screen(args.tiles),
            outdir=DUMPS, keep=args.keep, interval=args.interval, once=args.once, stop=stop, log=_log)
    except KeyboardInterrupt:
        stop.set()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
