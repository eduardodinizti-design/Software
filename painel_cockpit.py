"""COCKPIT do Henrique (Eduardo 26/11, LAYOUT/PROMPT LAYOUT.txt) — gerador do painel PREMIUM em HTML.

Substitui o visual Tkinter por um cockpit dark profissional (ver LAYOUT/PAINEL.png / PAINEL2.png).
HEADLESS (não importa tkinter): lê o MESMO dado real (logs/metrics/torneios_suprema.jsonl) pelo CONTRATO
`session_summary`, computa os KPIs por período (Hoje / 7 dias / 30 dias), injeta no template
`painel_cockpit.html` e abre no navegador. Os números são 100% do dado real do agente (vazio = mostra o
estado "sem dados"; enche conforme o Henrique joga).

FASE 1 = tela "Visão Geral" (cockpit): KPIs, evolução do lucro, volume/hora, por plataforma, torneios
recentes, e o painel "Agente (Ao Vivo)" (best-effort dos arquivos de estado). Grade/agenda, cadastro,
carreira/histórico e os controles do agente (Pausar/Parar/Iniciar) são as fases seguintes.

    python painel_cockpit.py            # SERVIDOR local (sobe API + abre http://127.0.0.1:8777)
    python painel_cockpit.py --serve    # idem (explícito); --port N p/ trocar a porta
    python painel_cockpit.py --no-open  # modo ESTÁTICO: só gera o HTML (logs/cockpit.html)
    python painel_cockpit.py --demo      # modo ESTÁTICO com dados ilustrativos (abre o arquivo)

Modo SERVIDOR (stdlib http.server, SEM Flask/deps) — serve o SPA + a API JSON do MESMO dado real:
    GET  /                         -> painel_cockpit.html (sem injetar dados; o SPA busca a API)
    GET  /api/data[?period=…]      -> build_data() inteiro (os 3 períodos; o front filtra)
    GET  /api/agent                -> _agent() (status ao vivo + paused/health/conexao/ultima_captura)
    GET  /api/decisions            -> {decisoes} (shadow_mode.load_recent, READ-ONLY)
    GET  /api/hands                -> {hands}    (hand_recorder.load_hands, READ-ONLY)
    GET  /api/hand?id=…            -> mão adaptada p/ o replayer (sem motor de EV; valores em bb)
    POST /api/agent/arm            -> salva presets do dia + enfileira 'arm' (INICIAR SESSÃO, armado)
    POST /api/agent/{start|pause|resume|stop}  -> enfileira agent_cmd.json (seq++); {"ok":true}
    GET  /api/grade[?date=…]       -> {window, tournaments, summary} (grade_store, import tolerante)
    POST /api/grade  (torneio)     -> {id}         | PUT /api/grade/<id> | DELETE /api/grade/<id>
    POST /api/grade/window {date,start,end}
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import webbrowser
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

import session_summary as ss

_HERE = os.path.dirname(os.path.abspath(__file__))
_TEMPLATE = os.path.join(_HERE, "painel_cockpit.html")
_OUT = os.path.join(_HERE, "logs", "cockpit.html")
_ESTADO = os.path.join(_HERE, "logs", "estado_mesa.json")
_PPP_HANDS = os.path.join(_HERE, "logs", "pppoker_hands", "pppoker_hands.jsonl")
# CONTROLE AO VIVO (item 3): o cockpit NÃO mexe em processo direto — só ENFILEIRA um comando em
# `agent_cmd.json` (seq incremental) que o launcher (iniciar_henrique) executa. `agent_pause.flag` é
# escrito pelo launcher no PAUSAR e lido pelos agentes (bot_control.execution_allowed) e por _agent().
_CMD = os.path.join(_HERE, "logs", "agent_cmd.json")
_PAUSE_FLAG = os.path.join(_HERE, "logs", "agent_pause.flag")
# STOP canônico do DUO: o iniciar_suprema_duo observa este arquivo (default) e encerra LIMPO (desanexa
# o Frida de cada conta). O cockpit cria no Parar. Ver iniciar_suprema_duo (--stop-file).
_DUO_STOP = os.path.join(_HERE, "logs", "suprema_duo_stop.flag")
_EDITS = os.path.join(_HERE, "logs", "metrics", "result_edits.json")
# GALERIA: prints de premiação salvos no bust (suprema_galeria). No DUO vão p/ <liveroot>/premios.
_LIVEROOT = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "NvtTracker", "live")
_GALERIA_DIRS = (os.path.join(_LIVEROOT, "premios"),
                 os.path.join(_HERE, "logs", "premios"))
_DAY_PRESETS = os.path.join(_HERE, "logs", "day_presets.json")
# FONTES REAIS p/ Decisões / Distribuição de Ações / Sessão ao vivo (replayer) — leitura PURA:
# shadow_mode grava cada decisão na vez do Henrique; hand_recorder grava cada mão jogada.
_SHADOW_LOG = os.path.join(_HERE, "logs", "shadow", "decisoes.jsonl")
_MAOS_LOG = os.path.join(_HERE, "logs", "maos", "maos.jsonl")
# 'arm' = Iniciar AUTÔNOMO pelo Dashboard (presets do dia); o launcher executa ARMADO (ver
# iniciar_henrique._run_command). 'start' segue DRY (legado). Ambos passam pela mesma ponte/seq.
_CMD_ACTIONS = ("start", "arm", "pause", "resume", "stop")
_MARK_A, _MARK_B = "/*__NVT_DATA__*/", "/*__END__*/"


# --------------------------------------------------------------------------- dados
def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _rows():
    """Linhas reais dos torneios (contrato session_summary). Prefere o real; cai no SAMPLE no dev."""
    cands = [os.path.join(_HERE, "logs", "metrics", "torneios_suprema.jsonl"),
             os.path.join(_HERE, "logs", "metrics", "torneios_suprema.SAMPLE.jsonl")]
    try:
        from app_paths import find_data
        cands.insert(1, find_data("torneios_suprema.jsonl",
                                  subdirs=("", "logs", os.path.join("logs", "metrics"))))
    except Exception:
        pass
    for p in cands:
        try:
            if p and os.path.exists(p) and os.path.getsize(p) > 0:
                return ss.load_rows(p)
        except Exception:
            continue
    return []


def _day(r):
    return ss.day_key(r)


def _period_rows(rows, kind, today=None):
    today = today or datetime.now().strftime("%Y-%m-%d")
    if kind == "hoje":
        return [r for r in rows if _day(r) == today]
    ndays = 7 if kind == "7d" else 30
    try:
        cut = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=ndays - 1)).strftime("%Y-%m-%d")
    except Exception:
        return rows
    return [r for r in rows if (_day(r) or "") >= cut]


def _ts(r):
    t = r.get("ts") or r.get("date")
    if not t:
        return None
    try:
        # NORMALIZA p/ naive: linhas reais têm ts aware (+00:00) e linhas manuais só `date` (naive);
        # misturar os dois estoura ao ordenar. Dropar o tzinfo deixa todas comparáveis.
        return datetime.fromisoformat(str(t).replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        return None


def _kpis(rows):
    s = ss.summarize(rows)
    return dict(
        torneios=s.n, volume=s.n,
        buyin_total=round(s.invested, 2) if s.invested else 0.0,
        abi=round(s.invested / s.n, 2) if s.n else None,
        prize=round(s.prize, 2), bounty=round(s.bounty, 2),
        lucro=round(s.profit, 2) if s.n_with_money else None,
        roi=round(s.roi * 100, 1) if s.roi is not None else None,
        itm=round(s.itm_pct, 1) if s.itm_pct is not None else None,
        ft=round(s.ft_pct, 1) if s.ft_pct is not None else None,
        pos_media=round(s.avg_pos_pct, 1) if s.avg_pos_pct is not None else None,
    )


def _by_room(rows):
    out = []
    for room, s in ss.summarize_by_room(rows).items():
        out.append(dict(room=room, n=s.n,
                        itm=round(s.itm_pct, 1) if s.itm_pct is not None else None,
                        roi=round(s.roi * 100, 1) if s.roi is not None else None,
                        lucro=round(s.profit, 2) if s.n_with_money else None))
    return out


def _by_account(rows):
    """Métricas por CONTA (c0/c1 no DUO) — espelha _by_room. Lista vazia se nenhuma linha tem conta."""
    out = []
    for acc, s in ss.summarize_by_account(rows).items():
        out.append(dict(account=acc, n=s.n,
                        abi=round(s.abi, 2) if s.abi is not None else None,
                        buyin_total=round(s.invested, 2) if s.invested else 0.0,
                        itm=round(s.itm_pct, 1) if s.itm_pct is not None else None,
                        roi=round(s.roi * 100, 1) if s.roi is not None else None,
                        prize=round(s.prize, 2), bounty=round(s.bounty, 2),
                        lucro=round(s.profit, 2) if s.n_with_money else None))
    return out


def _results(rows, n=60):
    """Lista de torneios (recentes primeiro) com a CHAVE de edição e o flag `needs_confirm`
    (falta prêmio e/ou buy-in) — alimenta a seção 'Resultados a confirmar' e a edição manual."""
    import result_edits as _RE
    seq = sorted(rows, key=lambda r: (_ts(r) or datetime.min), reverse=True)[:n]
    out = []
    for r in seq:
        inv = ss.invested_of(r)
        pf = ss.profit_of(r)
        prize = _num(r.get("prize"))
        needs = (prize is None) or (_num(r.get("buyin")) is None)
        roi = (round(pf / inv * 100, 1) if (pf is not None and inv) else None)
        out.append(dict(
            key=_RE.edit_key(r), account=r.get("account"), room=r.get("room") or "Suprema",
            name=str(r.get("name") or r.get("tournament_id") or "—"),
            date=ss.day_key(r), session_id=r.get("session_id"),
            tournament_id=r.get("tournament_id"), mode=r.get("mode"),
            buyin=_num(r.get("buyin")), prize=prize, bounty=_num(r.get("bounty")),
            kos=r.get("kos"), rank=r.get("rank"), field=r.get("field"),
            itm=r.get("itm"), profit=pf, invested=inv, roi=roi,
            needs_confirm=bool(needs), manual=bool(r.get("_manual"))))
    return out


def _by_hour(rows):
    hours = {}
    for r in rows:
        t = _ts(r)
        if t:
            hours[t.hour] = hours.get(t.hour, 0) + 1
    if not hours:
        return []
    lo, hi = min(hours), max(hours)
    return [dict(hour="%02dh" % h, n=hours.get(h, 0)) for h in range(lo, hi + 1)]


def _cumulative(rows):
    seq = sorted(rows, key=lambda r: (_ts(r) or datetime.min))
    acc, out = 0.0, []
    for r in seq:
        pf = _num(r.get("profit"))
        if pf is None:
            continue
        acc += pf
        out.append(dict(profit=round(acc, 2)))
    return out


def _recent(rows, n=12):
    seq = sorted(rows, key=lambda r: (_ts(r) or datetime.min), reverse=True)[:n]
    out = []
    for r in seq:
        t = _ts(r)
        inv = _num(r.get("invested"))
        if inv is None:
            inv = _num(r.get("buyin"))
        pf = _num(r.get("profit"))
        roi = (round(pf / inv * 100, 1) if (pf is not None and inv) else None)
        closed = r.get("closed")
        status = "Em andamento" if closed is False else "Finalizado"
        name = r.get("event") or r.get("name") or r.get("tournament_id") or "—"
        out.append(dict(
            name=str(name), room=r.get("room") or "—",
            start=(t.strftime("%H:%M") if t else "—"),
            buyin=inv, field=r.get("field"),
            pos=r.get("rank"), itm=r.get("itm"),
            bounty=_num(r.get("bounty")), prize=_num(r.get("prize")),
            lucro=pf, roi=roi, status=status))
    return out


def _write_cmd(action, extra=None):
    """ENFILEIRA um comando de controle pro launcher (iniciar_henrique) executar. Grava
    `logs/agent_cmd.json` = {"action", "ts", "seq": <incrementa>, **extra} de forma ATÔMICA (tmp +
    os.replace). O cockpit NÃO controla processo direto: só escreve o comando; o launcher age no seq
    NOVO. `extra` (ex.: presets do 'arm') é mesclado no payload. ValueError p/ ação desconhecida."""
    if action not in _CMD_ACTIONS:
        raise ValueError("ação de controle desconhecida: %s" % action)
    os.makedirs(os.path.dirname(_CMD), exist_ok=True)
    seq = 0
    try:
        with open(_CMD, encoding="utf-8") as fh:
            prev = json.load(fh)
        if isinstance(prev, dict):
            seq = int(prev.get("seq") or 0)
    except Exception:
        seq = 0
    cmd = {"action": action, "ts": time.time(), "seq": seq + 1}
    if isinstance(extra, dict):
        cmd.update(extra)
    tmp = _CMD + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cmd, fh, ensure_ascii=False)
    os.replace(tmp, _CMD)
    return cmd


def _set_pause(on):
    """Escreve/remove `agent_pause.flag` DIRETO. É o que torna Pausar REAL mesmo no DUO: cada agente
    (suprema_agente) consulta bot_control.execution_allowed() -> pause_flag_present() antes de TODO
    clique, então a pausa é instantânea e vale para qualquer launcher. Best-effort."""
    try:
        os.makedirs(os.path.dirname(_PAUSE_FLAG), exist_ok=True)
        if on:
            with open(_PAUSE_FLAG, "w", encoding="utf-8") as fh:
                fh.write(str(time.time()))
        elif os.path.exists(_PAUSE_FLAG):
            os.remove(_PAUSE_FLAG)
    except Exception:
        pass


def _touch_duo_stop():
    """Cria o stop-file canônico do DUO -> o iniciar_suprema_duo encerra LIMPO (desanexa o Frida)."""
    try:
        os.makedirs(os.path.dirname(_DUO_STOP), exist_ok=True)
        with open(_DUO_STOP, "w", encoding="utf-8") as fh:
            fh.write(str(time.time()))
    except Exception:
        pass


def _control(action):
    """Controle AO VIVO dos botões do cockpit. Além de enfileirar o comando (legado p/ iniciar_henrique),
    aplica o EFEITO REAL que funciona no DUO: pausar escreve a flag (agentes param de clicar já);
    retomar/iniciar removem a flag; parar remove a flag e toca o stop-file canônico do DUO."""
    _write_cmd(action)
    if action == "pause":
        _set_pause(True)
    elif action in ("resume", "start", "arm"):
        _set_pause(False)
    elif action == "stop":
        _set_pause(False)
        _touch_duo_stop()
    return {"ok": True}


# --------------------------------------------------------------------------- presets do dia
_PRESET_NUM = ("bankroll_bi", "daily_budget", "max_entry")
_PRESET_PLATFORMS = ("suprema", "suprema_duo", "pppoker", "xpoker")


def _normalize_presets(body):
    """Normaliza/sanea os PRESETS DO DIA que o Dashboard envia (financeiro + vilões + plataformas +
    armar-grade). Números inválidos viram None (em branco = BLOQUEADO, nunca 0 — igual à política)."""
    body = body if isinstance(body, dict) else {}
    out = {}
    for k in _PRESET_NUM:
        v = body.get(k)
        try:
            out[k] = float(v) if v not in (None, "") else None
        except (TypeError, ValueError):
            out[k] = None
    out["currency"] = str(body.get("currency") or "FICHA")
    out["explore_villains"] = bool(body.get("explore_villains"))
    out["arm_grade"] = bool(body.get("arm_grade", True))
    plats = body.get("platforms")
    out["platforms"] = [p for p in (plats or []) if p in _PRESET_PLATFORMS]
    return out


def _read_day_presets():
    """Presets do dia salvos (logs/day_presets.json). Ausente/ilegível -> defaults normalizados."""
    try:
        with open(_DAY_PRESETS, encoding="utf-8") as fh:
            d = json.load(fh)
        return _normalize_presets(d)
    except Exception:
        return _normalize_presets({})


def _save_day_presets(body):
    """Grava os presets do dia (atômico). Devolve o dict normalizado salvo."""
    data = _normalize_presets(body)
    os.makedirs(os.path.dirname(_DAY_PRESETS), exist_ok=True)
    tmp = _DAY_PRESETS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, _DAY_PRESETS)
    return data


def _arm_day(body):
    """Iniciar AUTÔNOMO pelo Dashboard: salva os presets e ENFILEIRA o comando 'arm' com os presets
    embutidos (o launcher aplica env + sobe ARMADO + grade armada). Devolve {ok, presets}."""
    presets = _save_day_presets(body)
    _write_cmd("arm", extra={"presets": presets})
    _set_pause(False)   # iniciar armado limpa qualquer pausa anterior (não nasce pausado)
    return {"ok": True, "presets": presets}


def _pythonw_exe():
    """pythonw.exe (SEM console) p/ abrir o launcher técnico sem CMD. Cai p/ o python corrente."""
    if os.name == "nt":
        cand = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if os.path.exists(cand):
            return cand
    return sys.executable


def _launcher_gui_cmd():
    """Comando p/ abrir o LAUNCHER TÉCNICO (Tkinter). FROZEN (.exe PyInstaller): re-invoca o PRÓPRIO
    Henrique.exe pelo SUBCOMANDO 'launcher-gui' do despachante (nvtbot_main). Passar o caminho
    iniciar_henrique.py como argv faz o despachante NÃO reconhecer o subcomando e cair no else ->
    _detecta_e_sobe -> ABRE OUTRO COCKPIT (bug 'painel abriu' ao clicar 'launcher técnico', 11/12), nunca o
    Tkinter. No FONTE roda o .py --gui direto. Espelha iniciar_multi/_agent_head (head=subcomando se frozen)."""
    if bool(getattr(sys, "frozen", False)):
        return [sys.executable, "launcher-gui"]
    return [_pythonw_exe(), os.path.join(_HERE, "iniciar_henrique.py"), "--gui"]


def _open_launcher_gui():
    """Abre o LAUNCHER TÉCNICO (iniciar_henrique.py --gui) — a tela clássica (checkboxes/Armar), onde se
    ARMA o clique. É a 'tela antiga preservada e acessível internamente' pedida no plano: o dashboard é a
    tela principal, mas daqui o Eduardo chega ao launcher p/ armar/avançado. Best-effort, SEM console."""
    try:
        flags = (subprocess.CREATE_NO_WINDOW
                 if (os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW")) else 0)
        subprocess.Popen(_launcher_gui_cmd(), cwd=_HERE, creationflags=flags)
        return {"ok": True}
    except Exception as e:
        raise RuntimeError("não consegui abrir o launcher técnico: %s" % e)


def _tables_active():
    """Contagem VIVA de telas/mesas abertas (teto de 4 do time chip). Mesma fonte do 'mesas_ativas'
    (screen_count.total). Falha -> 0 (não bloqueia a leitura; só o 'aguardando vaga' do painel)."""
    try:
        import screen_count
        n = screen_count.total()
        return int(n) if n is not None else 0
    except Exception:
        return 0


def _agent():
    """Status AO VIVO best-effort: lê os arquivos de estado. Inclui o CONTROLE AO VIVO (item 3):
    `paused` (flag do cockpit presente), `ultima_captura`, `conexao` (estado fresco?) e `health` —
    uma lista de checagens best-effort pelos arquivos de estado. Campo sem base -> ok:None (NÃO inventa)."""
    ag = dict(status="OFFLINE", platform=None, current_tournament=None, next_tournament=None,
              mesas_ativas=None, torneios_detectados=None, maos_capturadas=None,
              ultima_acao=None, saude=None, paused=False, ultima_captura=None,
              conexao=None, health=[])
    try:
        ag["paused"] = os.path.exists(_PAUSE_FLAG)
    except Exception:
        pass
    try:
        import screen_count
        n = screen_count.total()
        if n:
            ag["mesas_ativas"] = n
    except Exception:
        pass
    estado_exists = False
    estado_fresh = False
    cards_ok = None
    try:
        estado_exists = os.path.exists(_ESTADO)
        if estado_exists:
            mtime = os.path.getmtime(_ESTADO)
            estado_fresh = (time.time() - mtime) < 90
            ag["status"] = "ONLINE" if estado_fresh else "OFFLINE"
            try:
                ag["ultima_captura"] = datetime.fromtimestamp(mtime).strftime("%H:%M:%S")
            except Exception:
                pass
            if estado_fresh:
                ag["saude"] = 100
                with open(_ESTADO, encoding="utf-8") as fh:
                    est = json.load(fh)
                if isinstance(est, dict):
                    ag["torneios_detectados"] = len(est)
                    for tbl in est.values():
                        if isinstance(tbl, dict) and tbl.get("hero_cards_mt"):
                            cards_ok = True   # alguma mesa com cartas do Henrique lidas
                            break
    except Exception:
        pass
    ag["conexao"] = estado_fresh if estado_exists else None
    try:
        if os.path.exists(_PPP_HANDS):
            with open(_PPP_HANDS, encoding="utf-8") as fh:
                ag["maos_capturadas"] = sum(1 for _ in fh)
    except Exception:
        pass
    # SAÚDE: best-effort pelos arquivos de estado. ok=True/False só quando há base; senão None ("—" no front).
    ag["health"] = [
        {"label": "Captura de mesa", "ok": (estado_fresh if estado_exists else None)},
        {"label": "Leitura de cartas", "ok": cards_ok},
        {"label": "Execução de ações", "ok": None},
        {"label": "Conexão", "ok": (estado_fresh if estado_exists else None)},
    ]
    return ag


def _demo_rows():
    """Linhas ILUSTRATIVAS (dos mockups LAYOUT/) p/ o Eduardo avaliar o VISUAL populado. Passam pelo
    MESMO pipeline do dado real — NÃO são gravadas nas métricas. Só `--demo`."""
    base = datetime.now().replace(minute=0, second=0, microsecond=0)
    def iso(h, m):
        return base.replace(hour=h, minute=m).isoformat()
    D = [("BINGO R$100K GTD", "Suprema", 14, 10, 100, 172, 30, True, 50, 320, 220, False, "Regular"),
         ("MICRO LUDIKA", "Suprema", 12, 45, 50, 88, 89, False, 0, 0, -50, True, "Regular"),
         ("MINI FREEZE", "Suprema", 11, 30, 75, 71, 24, True, 25, 210, 135, True, "Regular"),
         ("BOXING KO", "Suprema", 10, 5, 150, 116, 29, False, 0, 0, -150, True, "PKO"),
         ("26x0", "PPPoker", 9, 20, 200, 258, 52, False, 0, 0, -200, True, "Bounty"),
         ("37x1", "PPPoker", 9, 10, 300, 312, 37, False, 0, 0, -300, True, "PKO")]
    rows = []
    for nm, rm, h, m, bi, fld, pos, itm, bty, pz, pf, closed, mode in D:
        rows.append(dict(ts=iso(h, m), room=rm, event=nm, invested=float(bi), buyin=float(bi),
                         field=fld, rank=pos, itm=itm, bounty=float(bty), prize=float(pz),
                         profit=float(pf), closed=closed, mode=mode, currency="R$",
                         reached_ft=(pos <= max(2, int(fld * 0.011)))))
    return rows


def _hist_range(rows, lo, hi):
    """Linhas com day_key no intervalo [lo, hi] INCLUSIVO (strings 'YYYY-MM-DD', ordenáveis)."""
    return [r for r in rows if lo <= (_day(r) or "") <= hi]


def _hist_month(rows, ym):
    """Linhas cujo day_key cai no mês-calendário `ym` ('YYYY-MM')."""
    return [r for r in rows if (_day(r) or "")[:7] == ym]


def _history(rows, today=None, now=None):
    """HISTÓRICO: comparações por período nomeado. Cada valor = {"label": str, "kpis": <shape de _kpis>}.
    CONVENÇÃO (documentada): `semana`=últimos 7 dias INCL. hoje; `semana_ant`=os 7 dias imediatamente
    anteriores; `mes`/`mes_ant`=mês-CALENDÁRIO corrente/anterior; `d30`/`d30_ant`=janelas de 30 dias
    (incl. hoje / os 30 anteriores). Intervalos não se sobrepõem. O front escolhe A/B e calcula o delta.
    `today`/`now` injetáveis p/ teste determinístico (segue o padrão de _period_rows(today=...))."""
    today = today or (now.strftime("%Y-%m-%d") if now else datetime.now().strftime("%Y-%m-%d"))
    try:
        base = datetime.strptime(today, "%Y-%m-%d")
    except Exception:
        base = datetime.now()
        today = base.strftime("%Y-%m-%d")

    def d(delta):
        return (base + timedelta(days=delta)).strftime("%Y-%m-%d")

    ym = today[:7]
    ym_ant = (base.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    return {
        "hoje": {"label": "Hoje", "kpis": _kpis(_hist_range(rows, today, today))},
        "ontem": {"label": "Ontem", "kpis": _kpis(_hist_range(rows, d(-1), d(-1)))},
        "semana": {"label": "Últimos 7 dias", "kpis": _kpis(_hist_range(rows, d(-6), today))},
        "semana_ant": {"label": "7 dias anteriores", "kpis": _kpis(_hist_range(rows, d(-13), d(-7)))},
        "mes": {"label": "Mês atual", "kpis": _kpis(_hist_month(rows, ym))},
        "mes_ant": {"label": "Mês anterior", "kpis": _kpis(_hist_month(rows, ym_ant))},
        "d30": {"label": "Últimos 30 dias", "kpis": _kpis(_hist_range(rows, d(-29), today))},
        "d30_ant": {"label": "30 dias anteriores", "kpis": _kpis(_hist_range(rows, d(-59), d(-30)))},
    }


def _career(rows):
    """CARREIRA: perfil estatístico VITALÍCIO (todas as linhas). Agregados pelo contrato ss.summarize;
    extremos / contagens / por-mês varrendo as linhas (usa ss.profit_of/ss.invested_of p/ coerência).
    Campos sem dado -> None."""
    s = ss.summarize(rows)
    vitorias = ft_count = 0
    fields, by_day, by_month = [], {}, {}
    best_profit = best_roi = None
    for r in rows:
        if r.get("rank") == 1:
            vitorias += 1
        if r.get("reached_ft") is True:
            ft_count += 1
        fld = r.get("field")
        if isinstance(fld, int) and not isinstance(fld, bool) and fld > 0:
            fields.append(fld)
        pf = ss.profit_of(r)
        if pf is not None and (best_profit is None or pf > best_profit):
            best_profit = pf
        inv = ss.invested_of(r)
        if pf is not None and inv and inv > 0:
            roi = pf / inv * 100.0
            if best_roi is None or roi > best_roi:
                best_roi = roi
        day = _day(r)
        if day and day != "?":
            by_day[day] = by_day.get(day, 0) + 1
            b = by_month.setdefault(day[:7], [0, 0.0])
            b[0] += 1
            if pf is not None:
                b[1] += pf
    por_mes = [{"mes": ym, "n": b[0], "lucro": round(b[1], 2)} for ym, b in sorted(by_month.items())]
    return dict(
        torneios=s.n, volume=s.n,
        buyin_total=round(s.invested, 2) if s.invested else 0.0,
        abi=round(s.invested / s.n, 2) if s.n else None,
        premiacoes=round(s.prize, 2), bounty=round(s.bounty, 2),
        lucro=round(s.profit, 2) if s.n_with_money else None,
        roi=round(s.roi * 100, 1) if s.roi is not None else None,
        itm=round(s.itm_pct, 1) if s.itm_pct is not None else None,
        ft_count=ft_count, vitorias=vitorias,
        media_jogadores=round(sum(fields) / len(fields), 1) if fields else None,
        melhor_resultado=round(best_profit, 2) if best_profit is not None else None,
        maior_premio=round(s.best_prize, 2) if s.best_prize is not None else None,
        melhor_roi=round(best_roi, 1) if best_roi is not None else None,
        maior_volume_diario=max(by_day.values()) if by_day else None,
        por_mes=por_mes,
    )


# --------------------------------------------------------------------------- decisões / ações (shadow)
_VERDICT_LABEL = {
    "segue_gto": "Segue GTO", "segue_referencia": "Segue referência",
    "desvio_seguro": "Desvio seguro", "fora_dos_trilhos": "Fora dos trilhos", "sem_no": "Sem nó",
}
_ACTION_LABEL = {"fold": "Fold", "check": "Check", "call": "Call",
                 "raise": "Aumento/Aposta", "all_in": "All-in"}
_ACTION_ORDER = ("fold", "check", "call", "raise", "all_in")


def _fmt_cards(c):
    if isinstance(c, (list, tuple)):
        return " ".join(str(x) for x in c)
    return str(c) if c else ""


def _hhmm(ts):
    if not ts:
        return "—"
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).strftime("%H:%M")
    except Exception:
        return "—"


def _shadow_rows(n=400):
    """Decisões gravadas pelo Shadow Mode (logs/shadow/decisoes.jsonl), mais recentes por último.
    Tolerante: módulo/arquivo ausente ou erro -> [] (NÃO quebra o painel; vira 'sem dados')."""
    try:
        import shadow_mode as _sm
    except Exception:
        return []
    try:
        return _sm.load_recent(_SHADOW_LOG, n=n) or []
    except Exception:
        return []


def _decisoes(n=60):
    """Decisões recentes (shadow) formatadas p/ a UI, mais recente PRIMEIRO. [] quando sem dados."""
    out = []
    for r in reversed(_shadow_rows(n)):
        out.append(dict(
            hora=_hhmm(r.get("ts")), mesa=r.get("table") or "—",
            cartas=_fmt_cards(r.get("hero_cards")) or "—",
            posicao=r.get("position") or "—", spot=r.get("spot") or "—",
            acao=(r.get("bot_action") or "—"), gto=(r.get("gto_recommended") or "—"),
            autoridade=(r.get("authority") or "—"),
            veredito=(r.get("verdict") or "sem_no")))
    return out


def _by_action(n=400):
    """Distribuição das ações do Henrique por FAMÍLIA canônica (fold/check/call/raise/all_in),
    a partir das decisões reais do shadow. Lista vazia = sem dados (o front mostra o estado honesto)."""
    try:
        import shadow_mode as _sm
        norm = _sm._norm_fam
    except Exception:
        norm = lambda a: a  # noqa: E731 — sem shadow, usa o rótulo bruto
    counts = {}
    for r in _shadow_rows(n):
        a = r.get("bot_action")
        if not a:
            continue
        try:
            fam = norm(a) or a
        except Exception:
            fam = a
        counts[fam] = counts.get(fam, 0) + 1
    out = [dict(label=_ACTION_LABEL.get(k, k), n=counts[k]) for k in _ACTION_ORDER if k in counts]
    for k, v in counts.items():
        if k not in _ACTION_ORDER:
            out.append(dict(label=_ACTION_LABEL.get(k, k), n=v))
    return out


# --------------------------------------------------------------------------- mãos jogadas (replayer)
def _load_maos(n=None):
    """Mãos gravadas (hand_recorder.load_hands) — leitura PURA. Tolerante: módulo/arquivo ausente -> []."""
    try:
        import hand_recorder as _hr
    except Exception:
        return []
    try:
        rows = _hr.load_hands(_MAOS_LOG) or []
    except Exception:
        return []
    return rows[-n:] if n else rows


def _final_board(streets):
    """Board acumulado (flat) a partir do dict por-rua do hand_recorder. Aceita board cumulativo OU
    incremental por rua (usa o mais longo e completa com cartas novas), sem inventar nada."""
    board = []
    for st in ("preflop", "flop", "turn", "river"):
        cards = (streets.get(st) or {}).get("board") or []
        if not cards:
            continue
        if len(cards) >= len(board):
            board = list(cards)
        else:
            for c in cards:
                if c not in board:
                    board.append(c)
    return board


def _hands(n=80):
    """Lista de mãos jogadas p/ a 'Sessão ao vivo' (mais recente primeiro). Campos honestos: o que o
    hand_recorder gravou; 'EV'/resultado = delta_bb realizado. [] quando sem dados."""
    out = []
    rows = _load_maos(n)
    for i, r in enumerate(rows):
        hero = r.get("hero") or {}
        res = r.get("result") or {}
        streets = r.get("streets") or {}
        out.append(dict(
            id=str(r.get("hand_id") if r.get("hand_id") is not None else i),
            hand_no=r.get("hand_id"),
            table=(r.get("table_key") or "—"),
            pos=(hero.get("position") or "—"),
            hole=(hero.get("cards") or hero.get("hole") or []),
            board=_final_board(streets),
            outcome=(res.get("outcome") or "unknown"),
            net_bb=res.get("delta_bb"),
            showdown=bool(res.get("showdown")),
            reached=(r.get("reached_street") or "preflop")))
    out.reverse()
    return out


def _hand_detail(hand_id):
    """Adapta UMA mão do hand_recorder para o formato do replayer (players/actions/board), SEM motor de
    EV: valores já vêm em bb (bb=1), 'resultado' = delta_bb realizado. None se a mão não existe."""
    rec = None
    for r in _load_maos():
        if str(r.get("hand_id")) == str(hand_id):
            rec = r   # mantém a última ocorrência (mão mais recente com o mesmo id)
    if rec is None:
        return None
    hero = rec.get("hero") or {}
    opps = rec.get("opponents") or []
    streets = rec.get("streets") or {}
    res = rec.get("result") or {}

    def _as_int(raw, fallback):
        try:
            return int(raw)
        except (TypeError, ValueError):
            return fallback

    hseat = _as_int(hero.get("seat"), 0)
    seat_by_key = {}
    players = [dict(seat=hseat, nickname="Henrique", position=hero.get("position"), is_hero=True,
                    hole=(hero.get("cards") or hero.get("hole") or []),
                    stack_start_bb=(hero.get("stack_bb") or hero.get("stack")),
                    net_bb=res.get("delta_bb"), won=(res.get("outcome") == "won"),
                    went_to_showdown=bool(res.get("showdown")))]
    for key in ("hero", hero.get("position"), hseat):
        if key is not None:
            seat_by_key.setdefault(str(key), hseat)
    used = {hseat}
    nxt = 1
    for o in opps:
        s = _as_int(o.get("seat"), None)
        if s is None or s in used:
            while nxt in used:
                nxt += 1
            s = nxt
        used.add(s)
        players.append(dict(seat=s, nickname=(o.get("id") or ("Lugar %s" % s)),
                            position=o.get("position"), is_hero=False,
                            stack_start_bb=(o.get("stack_bb") or o.get("stack"))))
        for key in (o.get("id"), o.get("position"), o.get("seat")):
            if key is not None:
                seat_by_key.setdefault(str(key), s)

    actions, board = [], []
    for st in ("preflop", "flop", "turn", "river"):
        sd = streets.get(st) or {}
        cards = sd.get("board") or []
        if cards:
            if len(cards) >= len(board):
                board = list(cards)
            else:
                for c in cards:
                    if c not in board:
                        board.append(c)
        for a in sd.get("actions") or []:
            actor = "hero" if a.get("player_id") == "hero" else a.get("actor")
            seat = seat_by_key.get(str(actor))
            actions.append(dict(seat=(seat if seat is not None else hseat), street=st,
                                action=str(a.get("action") or "").lower(),
                                amount=a.get("amount_bb")))

    tour = rec.get("tournament") or {}
    showdown = res.get("showdown") if isinstance(res.get("showdown"), dict) else None
    return dict(
        hand_no=rec.get("hand_id"), table_id=rec.get("table_key"),
        table_name=tour.get("name") or rec.get("table_key"),
        table_size="%d-max" % len(players) if players else None,
        bb=1, sb=(tour.get("sb") if isinstance(tour.get("sb"), (int, float)) else 0),
        ante=(tour.get("ante") if isinstance(tour.get("ante"), (int, float)) else 0),
        button_seat=None, players=players, actions=actions, board=board,
        pot_final=(showdown.get("pot") if showdown else None),
        went_to_showdown_hand=bool(showdown), showdown=showdown)


def build_data(rows=None):
    rows = _rows() if rows is None else rows
    periods = {}
    for kind in ("hoje", "7d", "30d"):
        pr = _period_rows(rows, kind)
        periods[kind] = dict(kpis=_kpis(pr), by_room=_by_room(pr), by_account=_by_account(pr),
                             cumulative=_cumulative(pr), by_hour=_by_hour(pr), recent=_recent(pr),
                             results=_results(pr))
    results_all = _results(rows)
    pendentes = [r for r in results_all if r["needs_confirm"]]
    return dict(generated_at=datetime.now().strftime("%d/%m/%Y %H:%M"),
                scope="Henrique · MTT", agent=_agent(), periods=periods,
                results=results_all, pendentes=pendentes, n_pendentes=len(pendentes),
                history=_history(rows), career=_career(rows),
                # NOVO (aditivo): fontes reais p/ a UI aprovada — Distribuição de Ações, Decisões,
                # Sessão ao vivo. Os consumidores antigos (periods/history/career) seguem intactos.
                by_action=_by_action(), decisoes=_decisoes(), hands=_hands())


# --------------------------------------------------------------------------- render
def render(out=_OUT, demo=False):
    with open(_TEMPLATE, encoding="utf-8") as fh:
        html = fh.read()
    i, j = html.find(_MARK_A), html.find(_MARK_B)
    if i < 0 or j < 0 or j < i:
        raise RuntimeError("marcadores de dados não encontrados no template painel_cockpit.html")
    bundle = build_data(_demo_rows() if demo else None)
    if demo:
        bundle["scope"] = "Suprema e PPPoker · DEMO (visual)"
    data = json.dumps(bundle, ensure_ascii=False)
    html = html[:i + len(_MARK_A)] + data + html[j:]
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(html)
    return out


# --------------------------------------------------------------------------- grade (import tolerante)
# O módulo `grade_store` é de OUTRO agente e pode AINDA não existir. Nunca quebramos por isso: o read
# devolve a forma vazia e a escrita responde 500 (via RuntimeError) — o servidor segue de pé.
_GRADE_EMPTY = {"window": {}, "tournaments": [], "summary": {}}


def _grade_store():
    """Instância tolerante do GradeStore (ou None). Prefere .load() (lê disco) e cai p/ GradeStore()."""
    try:
        import grade_store as _g
    except Exception:
        return None
    Store = getattr(_g, "GradeStore", None)
    if Store is None:
        return None
    loader = getattr(Store, "load", None)
    for maker in ([loader] if callable(loader) else []) + [Store]:
        try:
            return maker()
        except Exception:
            continue
    return None


def _grade_save(store):
    """Persiste após cada escrita (best-effort: save/flush/persist, o que o store expuser)."""
    for name in ("save", "flush", "persist"):
        fn = getattr(store, name, None)
        if callable(fn):
            try:
                fn()
            except Exception:
                pass
            return


def _grade_payload(date):
    """{window, tournaments, summary} do grade_store. compute_states(date, now) ANTES de listar.
    Tudo tolerante: módulo ausente ou qualquer erro -> forma vazia (NÃO quebra)."""
    store = _grade_store()
    if store is None:
        return dict(_GRADE_EMPTY)
    # MODELOS (Fase 3): ao abrir a grade do dia, materializa os torneios recorrentes que ainda não
    # existem nesse dia (idempotente). Assim a grade "se reaproveita" sozinha dia após dia.
    try:
        if hasattr(store, "apply_templates"):
            if store.apply_templates(date):
                _grade_save(store)
    except Exception:
        pass
    try:
        now = datetime.now()
        # PREFERIDO (time chip): list_annotated devolve os torneios com estados + campos de display
        # (reg_eta/entry_eta/waiting_table). Passa a contagem VIVA de telas p/ o 'aguardando vaga'.
        la = getattr(store, "list_annotated", None)
        gw = getattr(store, "get_window", None)
        sm = getattr(store, "summary", None)
        if callable(la):
            try:
                tables = _tables_active()
                tours = la(date, now, tables_active=tables)
                window = gw(date) if callable(gw) else {}
                summary = sm(date, now) if callable(sm) else {}
                return {"window": window or {}, "tournaments": tours or [], "summary": summary or {}}
            except Exception:
                pass
        cs = getattr(store, "compute_states", None)
        res = cs(date, now) if callable(cs) else None
        if isinstance(res, dict) and ("tournaments" in res or "window" in res or "summary" in res):
            return {"window": res.get("window") or {},
                    "tournaments": res.get("tournaments") or [],
                    "summary": res.get("summary") or {}}

        def _get(*names):
            for n in names:
                fn = getattr(store, n, None)
                if callable(fn):
                    # summary(date, now) precisa de 2 args; list/get_window ignoram o 'now' extra
                    # (TypeError) e caem em (date,). Daí (date, now) vir PRIMEIRO.
                    for args in ((date, now), (date,), ()):
                        try:
                            return fn(*args)
                        except TypeError:
                            continue
                        except Exception:
                            return None
                elif fn is not None:
                    return fn
            return None

        return {"window": _get("window", "get_window") or {},
                "tournaments": _get("tournaments", "list", "list_tournaments") or [],
                "summary": _get("summary", "summarize") or {}}
    except Exception:
        return dict(_GRADE_EMPTY)


# --------------------------------------------------------------------------- resultados (edição/confirmação)
def _results_edit(body):
    """Salva a confirmação/edição de um resultado (prêmio, buy-in, rank...) na camada result_edits.
    `key` identifica o torneio (session_id|tournament_id|account). Lucro/ROI recalculam na carga."""
    import result_edits as _RE
    body = body if isinstance(body, dict) else {}
    key = body.get("key")
    if not key:
        raise RuntimeError("key do resultado ausente")
    fields = body.get("fields") if isinstance(body.get("fields"), dict) else \
        {k: v for k, v in body.items() if k != "key"}
    _RE.save_edit(key, fields, path=_EDITS)
    return {"ok": True, "key": key}


def _results_manual(body):
    """Adiciona à mão um torneio que o vigia de bust não registrou (caso 'joguei 2, apareceu 1').
    Gera uma chave própria e marca `_manual` p/ o agregador materializar como linha nova."""
    import result_edits as _RE
    import uuid as _uuid
    f = dict(body if isinstance(body, dict) else {})
    f["_manual"] = True
    date = f.get("date") or datetime.now().strftime("%Y-%m-%d")
    f["date"] = date
    sid = f.get("session_id") or ("%s#manual" % date)
    tid = f.get("tournament_id") or ("man-%s" % _uuid.uuid4().hex[:8])
    acc = str(f.get("account") or "")
    f["session_id"], f["tournament_id"] = sid, tid
    key = "%s|%s|%s" % (sid, tid, acc)
    _RE.save_edit(key, f, path=_EDITS)
    return {"ok": True, "key": key}


def _results_delete(key):
    """Remove a edição/linha manual `key` (volta ao bruto, ou some se era manual)."""
    import result_edits as _RE
    _RE.delete_edit(key, path=_EDITS)
    return {"ok": True, "key": key}


# --------------------------------------------------------------------------- galeria (prints de premiação)
def _galeria_list():
    """Lista os prints de premiação (todas as pastas candidatas), recentes primeiro. Cada item:
    {file, dir_idx, ts ('dd/mm HH:MM'), size_kb, url}. Tolerante: pasta ausente -> ignora."""
    items = []
    for di, d in enumerate(_GALERIA_DIRS):
        try:
            if not os.path.isdir(d):
                continue
            for fn in os.listdir(d):
                if not fn.lower().endswith((".png", ".jpg", ".jpeg")):
                    continue
                fp = os.path.join(d, fn)
                try:
                    stv = os.stat(fp)
                except OSError:
                    continue
                items.append(dict(file=fn, dir_idx=di, _m=stv.st_mtime,
                                  ts=datetime.fromtimestamp(stv.st_mtime).strftime("%d/%m %H:%M"),
                                  size_kb=round(stv.st_size / 1024.0, 1),
                                  url="/api/galeria/img?d=%d&f=%s" % (di, fn)))
        except Exception:
            continue
    items.sort(key=lambda x: x["_m"], reverse=True)
    for it in items:
        it.pop("_m", None)
    return {"items": items, "n": len(items)}


def _galeria_img(dir_idx, fname):
    """Bytes de um print da galeria (content-type por extensão). Trava path-traversal: só o basename
    dentro da pasta candidata `dir_idx`. Devolve (bytes, ctype) ou (None, None)."""
    try:
        di = int(dir_idx)
        if not (0 <= di < len(_GALERIA_DIRS)):
            return None, None
        base = _GALERIA_DIRS[di]
        safe = os.path.basename(fname or "")
        if not safe or safe != fname:
            return None, None
        fp = os.path.join(base, safe)
        if not os.path.isfile(fp) or os.path.dirname(os.path.abspath(fp)) != os.path.abspath(base):
            return None, None
        ctype = "image/png" if safe.lower().endswith(".png") else "image/jpeg"
        with open(fp, "rb") as fh:
            return fh.read(), ctype
    except Exception:
        return None, None


def _galeria_delete(dir_idx, fname):
    """Remove um print da galeria (housekeeping). Mesma trava de path-traversal do _galeria_img."""
    try:
        di = int(dir_idx)
        if not (0 <= di < len(_GALERIA_DIRS)):
            return {"ok": False}
        base = _GALERIA_DIRS[di]
        safe = os.path.basename(fname or "")
        if not safe or safe != fname:
            return {"ok": False}
        fp = os.path.join(base, safe)
        if os.path.isfile(fp) and os.path.dirname(os.path.abspath(fp)) == os.path.abspath(base):
            os.remove(fp)
            return {"ok": True}
    except Exception:
        pass
    return {"ok": False}


def _grade_add(body):
    store = _grade_store()
    if store is None:
        raise RuntimeError("grade_store indisponível")
    tid = store.add(body)
    _grade_save(store)
    return {"id": tid}


def _grade_update(tid, body):
    store = _grade_store()
    if store is None:
        raise RuntimeError("grade_store indisponível")
    store.update(tid, body)
    _grade_save(store)
    return {"id": tid}


def _grade_remove(tid):
    store = _grade_store()
    if store is None:
        raise RuntimeError("grade_store indisponível")
    store.remove(tid)
    _grade_save(store)
    return {"id": tid}


# --------------------------------------------------------------------------- modelos (grade reutilizável)
def _tpl_payload():
    """{templates:[...]} do grade_store. Tolerante: módulo/método ausente -> lista vazia."""
    store = _grade_store()
    if store is None or not hasattr(store, "list_templates"):
        return {"templates": []}
    try:
        return {"templates": store.list_templates() or []}
    except Exception:
        return {"templates": []}


def _tpl_add(body):
    store = _grade_store()
    if store is None or not hasattr(store, "add_template"):
        raise RuntimeError("modelos indisponíveis no grade_store")
    tid = store.add_template(body)
    _grade_save(store)
    return {"tid": tid}


def _tpl_update(tid, body):
    store = _grade_store()
    if store is None or not hasattr(store, "update_template"):
        raise RuntimeError("modelos indisponíveis no grade_store")
    store.update_template(tid, body)
    _grade_save(store)
    return {"tid": tid}


def _tpl_remove(tid):
    store = _grade_store()
    if store is None or not hasattr(store, "remove_template"):
        raise RuntimeError("modelos indisponíveis no grade_store")
    store.remove_template(tid)
    _grade_save(store)
    return {"tid": tid}


def _grade_apply(date):
    """Materializa AGORA os modelos recorrentes do dia `date` (idempotente). Devolve os ids criados."""
    store = _grade_store()
    if store is None or not hasattr(store, "apply_templates"):
        raise RuntimeError("modelos indisponíveis no grade_store")
    created = store.apply_templates(date)
    if created:
        _grade_save(store)
    return {"created": created, "n": len(created)}


def _grade_set_window(body):
    store = _grade_store()
    if store is None:
        raise RuntimeError("grade_store indisponível")
    store.set_window(body.get("date"), body.get("start"), body.get("end"))
    _grade_save(store)
    return {"ok": True}


# --------------------------------------------------------------------------- servidor (stdlib)
def _read_template():
    with open(_TEMPLATE, encoding="utf-8") as fh:
        return fh.read()


class _CockpitHandler(BaseHTTPRequestHandler):
    """Rotas do cockpit. LOCAL (127.0.0.1), read-mostly -> sem auth. Toda rota é try/except -> 500 JSON;
    JSON sempre com content-type próprio e sem cache; caminho fora das rotas -> 404."""

    server_version = "NVTCockpit/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):  # silencia (sob pythonw stderr pode ser None)
        pass

    # ---- envio ----
    def _send(self, body_bytes, ctype, status=200):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body_bytes)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body_bytes)

    def _json(self, obj, status=200):
        self._send(json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8", status)

    def _html(self, html, status=200):
        self._send(html.encode("utf-8"), "text/html; charset=utf-8", status)

    def _err(self, status, msg):
        self._json({"error": str(msg)}, status=status)

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            n = 0
        raw = self.rfile.read(n) if n > 0 else b""
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    # ---- métodos ----
    def do_GET(self):
        try:
            u = urlparse(self.path)
            path = u.path.rstrip("/") or "/"
            qs = parse_qs(u.query)
            if path == "/":
                return self._html(_read_template())
            if path == "/api/data":
                return self._json(build_data())
            if path == "/api/agent":
                return self._json(_agent())
            if path == "/api/decisions":
                # LEVE: só as decisões recentes do shadow (Decisões / Visão Geral). READ-ONLY.
                return self._json({"decisoes": _decisoes(),
                                   "generated_at": datetime.now().strftime("%d/%m/%Y %H:%M")})
            if path == "/api/hands":
                # LEVE: só relê as mãos gravadas (Sessão ao vivo) — não roda o build_data inteiro. READ-ONLY.
                return self._json({"hands": _hands(),
                                   "generated_at": datetime.now().strftime("%d/%m/%Y %H:%M")})
            if path == "/api/hand":
                # UMA mão adaptada p/ o replayer (de hand_recorder.load_hands). READ-ONLY, sem motor de EV.
                rec = _hand_detail((qs.get("id") or [""])[0])
                if rec is None:
                    return self._err(404, "mão não encontrada")
                return self._json(rec)
            if path == "/api/grade":
                date = (qs.get("date") or [datetime.now().strftime("%Y-%m-%d")])[0]
                return self._json(_grade_payload(date))
            if path == "/api/templates":
                return self._json(_tpl_payload())
            if path == "/api/day":
                return self._json(_read_day_presets())
            if path == "/api/galeria":
                return self._json(_galeria_list())
            if path == "/api/galeria/img":
                data, ctype = _galeria_img((qs.get("d") or ["0"])[0], (qs.get("f") or [""])[0])
                if data is None:
                    return self._err(404, "imagem não encontrada")
                return self._send(data, ctype)
            return self._err(404, "not found: %s" % u.path)
        except Exception as e:
            return self._err(500, e)

    do_HEAD = do_GET

    def do_POST(self):
        try:
            u = urlparse(self.path)
            path = u.path.rstrip("/") or "/"
            if path == "/api/agent/arm":
                # INICIAR AUTÔNOMO (Dashboard): salva presets do dia + enfileira 'arm' (ARMADO).
                return self._json(_arm_day(self._body()))
            if path == "/api/day":
                return self._json(_save_day_presets(self._body()))
            m = re.match(r"^/api/agent/(start|pause|resume|stop)$", path)
            if m:
                # Enfileira o comando E aplica o efeito real (flag de pausa / stop-file do DUO) — ver _control.
                return self._json(_control(m.group(1)))
            if path == "/api/launcher/gui":
                # abre o LAUNCHER TÉCNICO (armar / avançado). NÃO arma nada por si: só mostra a tela.
                return self._json(_open_launcher_gui())
            if path == "/api/grade/window":
                return self._json(_grade_set_window(self._body()))
            if path == "/api/grade/apply":
                body = self._body()
                date = body.get("date") if isinstance(body, dict) else None
                return self._json(_grade_apply(date or datetime.now().strftime("%Y-%m-%d")))
            if path == "/api/grade":
                return self._json(_grade_add(self._body()))
            if path == "/api/templates":
                return self._json(_tpl_add(self._body()))
            if path == "/api/results/edit":
                return self._json(_results_edit(self._body()))
            if path == "/api/results/manual":
                return self._json(_results_manual(self._body()))
            return self._err(404, "not found: %s" % u.path)
        except Exception as e:
            return self._err(500, e)

    def do_PUT(self):
        try:
            u = urlparse(self.path)
            mt = re.match(r"^/api/templates/([^/]+)$", u.path.rstrip("/"))
            if mt:
                return self._json(_tpl_update(unquote(mt.group(1)), self._body()))
            m = re.match(r"^/api/grade/([^/]+)$", u.path.rstrip("/"))
            if m:
                return self._json(_grade_update(unquote(m.group(1)), self._body()))
            return self._err(404, "not found: %s" % u.path)
        except Exception as e:
            return self._err(500, e)

    def do_DELETE(self):
        try:
            u = urlparse(self.path)
            qs = parse_qs(u.query)
            if u.path.rstrip("/") == "/api/results/edit":
                key = (qs.get("key") or [""])[0]
                return self._json(_results_delete(unquote(key)))
            if u.path.rstrip("/") == "/api/galeria/img":
                return self._json(_galeria_delete((qs.get("d") or ["0"])[0],
                                                  unquote((qs.get("f") or [""])[0])))
            mt = re.match(r"^/api/templates/([^/]+)$", u.path.rstrip("/"))
            if mt:
                return self._json(_tpl_remove(unquote(mt.group(1))))
            m = re.match(r"^/api/grade/([^/]+)$", u.path.rstrip("/"))
            if m:
                return self._json(_grade_remove(unquote(m.group(1))))
            return self._err(404, "not found: %s" % u.path)
        except Exception as e:
            return self._err(500, e)


def make_server(port=8777):
    """ThreadingHTTPServer em 127.0.0.1. port=0 -> porta efêmera (usado nos testes)."""
    return ThreadingHTTPServer(("127.0.0.1", port), _CockpitHandler)


def serve(port=8777, open_browser=True):
    httpd = make_server(port)
    url = "http://127.0.0.1:%d/" % httpd.server_address[1]
    _say("[cockpit] servidor no ar em %s (Ctrl+C para parar)" % url)
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception as e:
            _say("[cockpit] não abriu o navegador: %s" % e)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        _say("[cockpit] encerrando...")
    finally:
        httpd.server_close()
    return 0


def app(title="NVT Henrique", width=1440, height=920):
    """Abre o cockpit numa JANELA NATIVA do app (pywebview/WebView2) — SEM navegador/aba. Sobe o servidor
    local numa thread (porta EFÊMERA, sem conflito) e aponta a janela p/ ele; fecha o servidor ao fechar a
    janela. Fallback p/ o navegador se a webview não subir (ex.: WebView2 ausente)."""
    import threading
    httpd = make_server(0)
    url = "http://127.0.0.1:%d/" % httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    _say("[cockpit] janela nativa em %s" % url)
    try:
        import webview  # pywebview
        webview.create_window(title, url, width=width, height=height, min_size=(1100, 720))
        webview.start()                       # bloqueia até fechar a janela (loop GUI nativo da webview)
    except Exception as e:
        _say("[cockpit] janela nativa indisponível (%s) -> abrindo no navegador." % e)
        try:
            webbrowser.open(url)
            import time as _t
            while True:
                _t.sleep(3600)
        except KeyboardInterrupt:
            pass
    finally:
        try:
            httpd.shutdown(); httpd.server_close()
        except Exception:
            pass
    return 0


def _arg_port(argv, default=8777):
    if "--port" in argv:
        i = argv.index("--port")
        if i + 1 < len(argv):
            try:
                return int(argv[i + 1])
            except ValueError:
                pass
    for a in argv:
        if a.startswith("--port="):
            try:
                return int(a.split("=", 1)[1])
            except ValueError:
                pass
    return default


def _say(msg):
    """print tolerante: sob pythonw (GUI, sem console) sys.stdout é None -> nunca derruba o gerador."""
    try:
        print(msg)
    except Exception:
        pass


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    no_open = "--no-open" in argv
    demo = "--demo" in argv
    if "--app" in argv:                       # JANELA NATIVA (pywebview) — sem navegador
        return app()
    # DEFAULT = SERVIDOR. Só cai no modo ESTÁTICO (comportamento antigo) quando pedido por --demo/--no-open
    # e sem --serve explícito. --serve força o servidor; --no-open também suprime o abrir do navegador nele.
    if "--serve" in argv or (not demo and not no_open):
        return serve(port=_arg_port(argv), open_browser=not no_open)
    path = render(demo=demo)
    if not no_open:
        try:
            webbrowser.open("file:///" + path.replace("\\", "/"))
        except Exception as e:
            _say("[cockpit] gerado em %s (não abriu o navegador: %s)" % (path, e))
            return 0
    _say("[cockpit] %s" % path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
