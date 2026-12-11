"""Emissor de ASSENTOS (READ-ONLY): anexa no PPPoker, le os jogadores sentados
(uid+nick+stack por assento) e grava logs/live_seats.json {table_ref: {seat: uid}}
+ um sidecar logs/live_seats_rich.json (com nick/stack) p/ depuracao/plano vivo."""
import os, sys, json, time, tempfile, signal
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
import frida

# --- DESLIGAMENTO LIMPO (Eduardo 19/11: "fechar o Henrique dá fatal error no PPPoker") -------
# Host Frida morto no OSSO deixa os hooks IL2CPP pendurados no PPPoker -> CRASH. Então:
#  (a) tratamos SIGBREAK/SIGTERM/SIGINT como "pare e desanexe limpo";
#  (b) vigiamos o PAI (launcher): se ele morrer de qualquer jeito (Ctrl+C, fechar janela,
#      kill), nós mesmos fazemos script.unload()+session.detach() antes de sair.
_PARENT = int(os.environ.get("NVT_PARENT_PID", "0") or 0)
_stop = {"flag": False}


def _request_stop(*_a):
    _stop["flag"] = True


def _parent_gone():
    if not _PARENT:
        return False
    try:
        import psutil
        return not psutil.pid_exists(_PARENT)
    except Exception:
        return False


for _s in ("SIGBREAK", "SIGTERM", "SIGINT"):
    try:
        signal.signal(getattr(signal, _s), _request_stop)
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))


def _logs_base(here, frozen):
    """Pasta-base dos arquivos de SAÍDA (logs/estado_mesa.json, live_seats, bounty, log).
    FIX 11/12 (PPPoker CEGO): no FROZEN, __file__ cai na RAIZ do _internal, então
    here\\..\\.. estourava DOIS níveis acima (…\\pacote\\logs) enquanto o agente — que lê
    `logs\\estado_mesa.json` relativo ao cwd=_internal — procurava em …\\_internal\\logs.
    Resultado: o emitter escrevia o estado numa pasta e o agente lia em OUTRA -> nunca via a
    mesa -> ZERO clique. A pasta canônica de logs no frozen é o PRÓPRIO _internal (= here);
    no fonte é a raiz do repo (here\\..\\..). Assim emitter e agente COINCIDEM nos dois modos."""
    if frozen:
        return here
    return os.path.abspath(os.path.join(here, "..", ".."))


REPO = _logs_base(HERE, getattr(sys, "frozen", False))
if REPO not in sys.path:
    sys.path.insert(0, REPO)   # p/ importar ppp_cards sob `python -I`
# FROZEN (fix 11/12): módulo top-level no bundle -> HERE = raiz do _internal, mas o spec
# deposita os .js na RAIZ ('.'). find_data (app_paths) resolve nos dois (fonte E frozen),
# MESMO padrão do alerta_ft.js. Sem isto o `emitir` crashava (FileNotFoundError ...\_internal\emitir_seats.js).
from app_paths import find_data  # noqa: E402
OUT = os.path.join(REPO, "logs", "live_seats.json")
RICH = os.path.join(REPO, "logs", "live_seats_rich.json")
ESTADO = os.path.join(REPO, "logs", "estado_mesa.json")   # estado COMPLETO p/ percepcao protobuf
BOUNTY = os.path.join(REPO, "logs", "mtt_bounty.json")    # bounty PKO (leitura automatica)
HOLECARDS = os.path.join(REPO, "logs", "live_holecards.json")  # cartas do heroi POR MESA (multi-mesa)
SECONDS = float(sys.argv[1]) if len(sys.argv) > 1 else 0.0

# --- LOG EM ARQUIVO (Eduardo 26/11: o emitter era CEGO — só console, perdido quando o launcher fecha).
# TEE do stdout/stderr p/ logs/emitir_seats_<data>.log: na próxima queda/freeze dá p/ ver SE/QUANDO
# desanexamos, erro de hook, lock recusado, motivo do detach e exit. Best-effort; nunca quebra o emitter.
_LOGFILE = os.path.join(REPO, "logs", "emitir_seats_%s.log" % time.strftime("%Y-%m-%d"))
try:
    if os.environ.get("NVT_EMIT_NO_TEE") == "1":
        raise RuntimeError("TEE desativado (NVT_EMIT_NO_TEE=1) p/ import em teste")
    os.makedirs(os.path.dirname(_LOGFILE), exist_ok=True)
    _logfh = open(_LOGFILE, "a", encoding="utf-8", errors="replace")

    class _Tee:
        """Espelha um stream (stdout/stderr) para o console E para o arquivo de log."""
        def __init__(self, stream):
            self._s = stream

        def write(self, s):
            try:
                self._s.write(s)
            except Exception:
                pass
            try:
                _logfh.write(s); _logfh.flush()
            except Exception:
                pass
            return len(s)

        def flush(self):
            for t in (self._s, _logfh):
                try:
                    t.flush()
                except Exception:
                    pass

        def __getattr__(self, n):
            return getattr(self._s, n)

    sys.stdout = _Tee(sys.stdout); sys.stderr = _Tee(sys.stderr)
    print("[emit] ===== START pid=%d ppp_pid=%s argv=%s %s =====" % (
        os.getpid(), os.environ.get("NVT_PPP_PID", "?"), sys.argv[1:],
        time.strftime("%Y-%m-%d %H:%M:%S")), flush=True)
except Exception as _e:
    try:
        sys.__stderr__.write("[emit] log em arquivo indisponível: %s\n" % _e)
    except Exception:
        pass

_tables = {}        # ref -> {seat: uid}
_rich = {}          # ref -> {room, players:[...]}
_estado = {}        # ref -> {ts, room, table:{dealer,sb/bb seats,sb,...}, players:[full]}
_holecards = {}     # ref -> {ts, cards:[int], decoded:[str]} (do MultipleTableHoleCardRSP, multi-mesa)


def _write_atomic(path, obj):
    d = os.path.dirname(path); os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp"); os.close(fd)
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


def _on_bounty(p):
    """Grava logs/mtt_bounty.json. Campo cujo NOME diz 'bounty' (>0) é confiado como
    bounty do hero (auto/calibrated=True); reward/prize/ko ficam como candidatos crus
    (calibrar ao vivo). Sem risco: se nada confiável, calibrated=False e o reader devolve
    None (operador cai no pko_icm sem desconto)."""
    sb = p.get("sb")
    bb_chips = (sb * 2) if isinstance(sb, (int, float)) and sb > 0 else None
    bounty = p.get("bounty") or {}
    other = p.get("other") or {}
    hero_chips = next((v for v in bounty.values() if isinstance(v, (int, float)) and v > 0), None)
    obj = {"ts": time.time(), "cls": p.get("cls"), "bb_chips": bb_chips,
           "candidates": dict(**bounty, **other), "calibrated": hero_chips is not None}
    if hero_chips is not None:
        obj["hero_bounty_chips"] = hero_chips
    _write_atomic(BOUNTY, obj)
    print("[emit] bounty %s: hero=%s bb_chips=%s cand=%s" % (
        p.get("cls"), hero_chips, bb_chips, list(obj["candidates"].keys())), flush=True)


def on_msg(m, data):
    if m.get("type") != "send":
        if m.get("type") == "error":
            print("[emit] JS erro:", m.get("stack") or m.get("description"))
        return
    p = m.get("payload") or {}
    if p.get("t") == "bounty":
        _on_bounty(p)
        return
    if p.get("t") == "holecards":
        # cartas do heroi POR MESA (multi-mesa) via MultipleTableHoleCardRSP -> cacheia por ref,
        # mesmo a mesa NAO estando ativa. Chave p/ o agente multi-torneio.
        from ppp_cards import decode_cards
        ref = p.get("ref") or "?"
        codes = p.get("cards") or []
        dec = decode_cards(codes)
        _holecards[ref] = {"ts": time.time(), "cards": codes, "decoded": dec}
        _write_atomic(HOLECARDS, _holecards)
        # MERGE no estado por mesa: cada mesa (mesmo NÃO-ativa) passa a ter as cartas do herói.
        _estado.setdefault(ref, {"ts": time.time(), "room": "", "table": {}, "players": []})
        _estado[ref]["hero_cards_mt"] = dec
        _write_atomic(ESTADO, _estado)
        print("[emit] HOLECARDS mesa %s: %s (todas as mesas cacheadas: %s)"
              % (ref, " ".join(dec), list(_holecards.keys())), flush=True)
        return
    if p.get("t") != "seats":
        return
    ref = p.get("ref") or "?"
    players = p.get("players") or []
    table = p.get("table") or {}
    _tables[ref] = {str(pl["seat"]): str(pl["uid"]) for pl in players if pl.get("uid")}
    _rich[ref] = {"room": p.get("room", ""), "players": players}
    _estado[ref] = {"ts": time.time(), "room": p.get("room", ""), "table": table, "players": players}
    if ref in _holecards:                       # anexa as cartas multi-mesa se já cacheadas
        _estado[ref]["hero_cards_mt"] = _holecards[ref]["decoded"]
    # VEZ DO HERÓI (anti-crossing): meta-chave _hero_turn={ref,ts} = roomid onde o protocolo diz
    # ser a vez do hero (actseat==heroseat). O operador ancora a ação nesse roomid (não na aparência).
    if table.get("heroturn"):
        _estado["_hero_turn"] = {"ref": ref, "ts": time.time()}
    _write_atomic(OUT, _tables)
    _write_atomic(RICH, _rich)
    _write_atomic(ESTADO, _estado)
    # validacao ao vivo: dealer + cartas do heroi (quem tem 2 cartas face-up)
    hero = next((pl for pl in players if pl.get("cards") and len(pl["cards"]) == 2), None)
    from ppp_cards import decode_cards  # decodifica int->'Qh'
    hc = (" | HERO s%s cards=%s" % (hero.get("seat"), " ".join(decode_cards(hero["cards"])))) if hero else ""
    print("[emit] mesa %s: %dj dealer=s%s sb=%s%s" % (
        ref, len(players), table.get("dealer"), table.get("sb"), hc), flush=True)


def main():
    dev = frida.get_local_device()
    procs = [x for x in dev.enumerate_processes() if x.name.lower() == "pppoker.exe"]
    if not procs:
        print("[emit] PPPoker fechado."); return
    # Multi-instância: NVT_PPP_PID fixa o processo a anexar (o dono da janela-alvo). Sem ele, 1º.
    want = int(os.environ.get("NVT_PPP_PID", "0") or 0)
    chosen = next((p for p in procs if p.pid == want), None) if want else None
    if want and chosen is None:
        print("[emit] NVT_PPP_PID=%d não está entre os PPPoker abertos -> aborta (não anexa errado)." % want)
        return
    target = chosen or procs[0]
    # LOCK DE INSTÂNCIA ÚNICA POR CLIENTE: recusa um 2º hook Frida no MESMO PPPoker.exe. Injeção dupla
    # no mesmo processo IL2CPP 32-bit = crash/FREEZE — foi o que TRAVOU 26/11 (4 emitters no mesmo pid).
    # Mutex nomeado por PID: duas INSTÂNCIAS distintas do PPPoker ainda podem ter 1 hook cada.
    _lock = None
    try:
        from client_lock import ClientLock, ClientBusy
        _lock = ClientLock("pppoker_%d" % target.pid)
        _lock.acquire()
    except ClientBusy as e:
        print("[emit] JÁ HÁ um emitter anexado neste PPPoker (pid %d) -> ABORTA (nunca 2º hook). %s"
              % (target.pid, e), flush=True)
        return
    except Exception as e:
        print("[emit] lock de instância indisponível (%s) -> segue sem ele." % e, flush=True)
        _lock = None
    s = dev.attach(target.pid)
    with open(find_data("emitir_seats.js"), encoding="utf-8") as fh:
        sc = s.create_script(fh.read())
    sc.set_log_handler(lambda l, t: print(t, flush=True))
    sc.on("message", on_msg)
    def _on_detached(reason=None, *a):              # loga o MOTIVO (process-terminated? connection? crash?)
        try:                                        # -> na próxima queda sabemos se foi o cliente ou o nosso lado
            print("[emit] SESSÃO DETACHED (reason=%r) -> encerrando." % (reason,), flush=True)
        except Exception:
            pass
        _request_stop()                             # PPPoker fechou/caiu -> para sem tentar detach morto
    s.on("detached", _on_detached)
    sc.load()
    print("[emit] anexado (pid %d). Gravando %s. Ctrl+C p/ sair." % (target.pid, OUT), flush=True)
    # TILES (binding multi-mesa v228): 2º script na MESMA sessão + thread que grava logs/tiles.json
    # (FloatingWindowController._tableId@52=roomid + _rectTransform@64; ver readTiles2/emitir_tiles).
    tiles_sc = None
    try:
        with open(find_data("ler_tiles.js"), encoding="utf-8") as fh:
            tiles_sc = s.create_script(fh.read())
        tiles_sc.on("message", lambda m, d: None)     # ignora os sends do hook do ler_tiles
        tiles_sc.load()
        import threading
        TILES_OUT = os.path.join(REPO, "logs", "tiles.json")

        def _tiles_loop():
            last = None
            while not _stop["flag"]:
                try:
                    r = tiles_sc.exports_sync.readtilesscreen()   # rect de TELA Unity (px físico, Y up)
                    tiles = {}
                    for t in (r or {}).get("tiles") or []:
                        tid, sr = t.get("tableId"), t.get("srect")
                        if isinstance(tid, int) and tid > 0 and isinstance(sr, list) and len(sr) == 4:
                            tiles[str(tid)] = [float(v) for v in sr]
                    obj = {"render": [r.get("screenW"), r.get("screenH")], "tiles": tiles}
                    if obj != last:
                        os.makedirs(os.path.dirname(TILES_OUT), exist_ok=True)
                        tmp = TILES_OUT + ".tmp"
                        with open(tmp, "w", encoding="utf-8") as f:
                            json.dump(obj, f, ensure_ascii=False)
                        os.replace(tmp, TILES_OUT)
                        print("[emit] tiles.json: %d mesa(s) %s (render %s)" % (
                            len(tiles), sorted(tiles), obj["render"]), flush=True)
                        last = obj
                except Exception:
                    pass
                time.sleep(2.0)

        threading.Thread(target=_tiles_loop, daemon=True).start()
        print("[emit] TILES ativo (binding multi-mesa v228) -> %s" % TILES_OUT, flush=True)
    except Exception as e:
        print("[emit] tiles NÃO subiu (%s) -> segue SEM binding multi-mesa." % e, flush=True)
    # HAND HISTORY H2N .txt (Eduardo 26/11): 3º script na MESMA sessão Frida. capturar_maos.js emite os
    # EVENTOS de mão (round_start/action/hand_card/winner/dealer); RoomRouter -> HandAccumulator(room=
    # "PPPoker") -> HandTextSink grava .txt no padrão Hand2Note (importável), EVENT-BASED/completo (ação por
    # ação), diferente do nosso JSONL por polling do ppp_h2n (que CONTINUA, é o DB de estudo). ADITIVO e
    # best-effort: se falhar, o emitter segue gravando seats/estado/tiles/mtt normalmente.
    hands_sc = None
    hands_router = None
    try:
        from capturar_maos import RoomRouter
        from hand_text_sink import HandTextSink
        # importar capturar_maos RE-REGISTRA os sinais p/ os handlers DELE (_GSTOP) -> restaura os do
        # EMITTER (_request_stop -> _stop) senão o Ctrl+C/CTRL_BREAK não encerraria LIMPO o emitter.
        for _s in ("SIGBREAK", "SIGTERM", "SIGINT"):
            try:
                signal.signal(getattr(signal, _s), _request_stop)
            except Exception:
                pass
        _h2n_base = os.environ.get("NVT_H2N_BASE") or r"C:\Hand2Note4Hh\PPPoker"
        _tourn = os.environ.get("NVT_TOURNAMENT") or ("sessao_%s" % time.strftime("%Y-%m-%d"))
        hands_router = RoomRouter(HandTextSink(base=_h2n_base), _tourn)
        with open(find_data("capturar_maos.js"), encoding="utf-8") as fh:
            hands_sc = s.create_script(fh.read())
        hands_sc.set_log_handler(lambda l, t: print(t, flush=True))
        hands_sc.on("message", lambda m, d: (hands_router.route(m["payload"])
                    if m.get("type") == "send" and isinstance(m.get("payload"), dict) else None))
        hands_sc.load()
        print("[emit] HAND HISTORY H2N .txt ativo (PPPoker -> %s)" % _h2n_base, flush=True)
    except Exception as e:
        print("[emit] H2N .txt NÃO subiu (%s) -> segue sem hand history em texto." % e, flush=True)
    t0 = time.time()
    try:
        while not _stop["flag"] and (not SECONDS or (time.time() - t0) < SECONDS):
            if _parent_gone():
                print("[emit] launcher encerrou -> desanexando LIMPO.", flush=True)
                break
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        # unload ANTES do detach: reverte os hooks IL2CPP com a conexão viva -> sem crash.
        # HAND HISTORY: fecha a mão aberta de cada mesa e descarrega o hook de mãos ANTES do detach.
        try:
            if hands_router is not None:
                hands_router.close_all()
        except Exception: pass
        try:
            if hands_sc is not None:
                hands_sc.unload()
        except Exception: pass
        try:
            if tiles_sc is not None:
                tiles_sc.unload()
        except Exception: pass
        try: sc.unload()
        except Exception: pass
        try: s.detach()
        except Exception: pass
        try:
            if _lock is not None:
                _lock.release()         # libera o mutex de instância única (permite re-anexar depois)
        except Exception: pass
    print("[emit] fim (desanexado limpo). Mesas capturadas:", list(_tables.keys()), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        print("[emit] EXCEÇÃO FATAL no main:\n%s" % traceback.format_exc(), flush=True)
        raise
    finally:
        print("[emit] ===== EXIT pid=%d %s =====" % (
            os.getpid(), time.strftime("%Y-%m-%d %H:%M:%S")), flush=True)
