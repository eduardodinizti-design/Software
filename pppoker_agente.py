"""AGENTE de produção do PPPoker (percepção por DADOS/protobuf, nos moldes do suprema_agente).

Fluxo por mesa: estado da memória (protobuf) -> MESMO cérebro (advise_from_protobuf) -> PLANO
(ação de botão via action_coordinator) -> executa SÓ se ARMADO. DRY por padrão (BotControl começa
PAUSED: execution_allowed()=False), igual à Suprema.

OFFLINE-FIRST / testável: a percepção é um `state_source()` injetável (arquivo estado_mesa.json ao
vivo, OU uma captura no --once) e a execução é um `execute()` injetável. Nada aqui lê tela nem
clica: o CLICKER VIVO (operar_mesa/cursor, que precisa das coords dos botões por OCR) é a camada
viva que se pluga como `execute` ao ARMAR — construída e validada à parte, por ordem do Eduardo.

Anti-thrash (igual suprema): UMA ação por (mesa, mão, rua). A "mão" é a dupla de cartas do hero
(muda a cada mão nova); a "rua" vem do board. Só re-age na mesma mão/rua se enfrentar aposta MAIOR
(to_call subiu > 1bb) — flicker não re-dispara.
"""
from __future__ import annotations

import argparse
import os
import queue
import threading
import time

from action_coordinator import map_advice_to_action
from pppoker_replay import decide_entry, load_capture, format_line

_REFIRE_EPS_BB = 1.0           # só re-age na mesma mão/rua se to_call subir mais que isto
_STALE_S = 6.0                 # item que esperou TANTO na fila -> janela de ação passou, dropa (não clica fora de hora)
_GIVEUP_S = 8.0               # spot que não conseguiu clicar há tanto tempo -> desiste (não gira infinito)
_FRESH_WAIT_S = 2.0           # revalidação (Camille 11/12): relógio p/ obter um estado ATUAL legível no
_FRESH_POLL_S = 0.05          # clique; sem ele dentro do relógio -> ABORT_STALE/READ (contado, nunca mudo)

# TURN-GATE (LEI INVIOLÁVEL do Eduardo: CLICK só na vez do hero). STRICT (default): só age com a vez
# CONFIRMADA (YES do estado: actseat==heroseat OU heroturn=True). Vez INCERTA (emitter ainda não resolve
# a vez) -> NÃO age (fail-safe: antes o UNKNOWN PROSSEGUIA e o Henrique clicava ANTES da vez). 'soft'
# (env NVT_PPP_TURNGATE=soft) volta ao antigo (só NO explícito bloqueia) — escape se o STRICT congelar
# tudo antes de acharmos o campo da vez no emitter (ver o log [emit] VEZ-DIAG). [[nvt-click-so-na-vez-henrique]]
_TURNGATE_STRICT = os.environ.get('NVT_PPP_TURNGATE', 'strict').strip().lower() != 'soft'


def _turn_blocks(signal):
    """True = NÃO age (vez não confirmada). STRICT: só 'YES' passa (INCERTO/'NO' bloqueiam). soft: só o 'NO'
    explícito bloqueia (comportamento antigo). Decide o fail-safe da LEI 'click só na vez do hero'."""
    return signal != 'YES' if _TURNGATE_STRICT else signal == 'NO'


class ClickState:
    """Estado COMPARTILHADO entre o laço de percepção (emit) e a thread de clique (worker). Igualar a
    qualidade da Suprema: o emit só ENFILEIRA o spot; o worker aplica o think-time humano e clica, e SÓ
    marca 'agiu' quando o clique DE FATO sai. Protegido por `lock` (emit e worker em threads distintas)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.acted = {}          # akey -> último to_call RESOLVIDO (clicou / deu giveup / DRY) = anti-thrash
        self.inflight = set()    # akey atualmente na fila/processando -> não re-enfileira (sem duplicar)
        self.first_seen = {}     # akey -> ts do 1º enfileiramento -> base do giveup (não gira p/ sempre)


def _delay_action(plan):
    """Ação NORMALIZADA p/ o think-time: all_in vem como RAISE + caveat 'ALL_IN' (map_advice_to_action);
    p/ o timing isso é um shove -> 'ALL_IN' (pondera como 3bet/4bet). Senão, a própria ação do plano."""
    cav = (plan or {}).get('caveats') or []
    return 'ALL_IN' if 'ALL_IN' in cav else (plan or {}).get('action')


def street_of(entry):
    """Rua pela contagem do board (protobuf dá o board EXATO): 0=PRE,3=FLOP,4=TURN,5=RIVER."""
    board = ((entry or {}).get('table') or {}).get('board') or []
    n = len(board)
    return {0: 'PRE', 3: 'FLOP', 4: 'TURN', 5: 'RIVER'}.get(n, 'PRE' if n == 0 else 'POS')


def _hero_turn_signal(entry):
    """Verdict de VEZ do hero pelo estado protobuf: 'YES' / 'NO' / 'UNKNOWN'. LEI Eduardo: CLICK só na
    vez do hero. Usa actseat==heroseat quando AMBOS conhecidos (sinal forte); senão heroturn==True.
    UNKNOWN quando o emitter não resolve a vez (heroseat/actseat None, heroturn não-True) -> NÃO bloqueia
    aqui (senão o Henrique nunca agiria com o emitter atual), MAS a RE-VALIDAÇÃO no instante do clique +
    a barra de botões on-screen (só aparece na vez do hero) garantem a LEI. Só o 'NO' EXPLÍCITO barra."""
    t = (entry or {}).get('table') or {}
    actseat = t.get('actseat')
    heroseat = t.get('heroseat')
    if actseat is not None and heroseat is not None:
        return 'YES' if actseat == heroseat else 'NO'
    if t.get('heroturn') is True:
        return 'YES'
    return 'UNKNOWN'


def _hero_codes(entry):
    """Cartas do hero (codes do protobuf) pelo assento heroseat; () se não houver. No protobuf só o hero
    tem cartas próprias (vilões vazios até showdown) -> fallback = 1º player com cartas. Serve p/ provar
    'mão mudou' / 'hero fora da mão' na revalidação (comparação code-a-code, sem decodificar)."""
    t = (entry or {}).get('table') or {}
    hs = t.get('heroseat')
    pls = (entry or {}).get('players') or []
    for p in pls:
        if p.get('seat') == hs:
            return tuple(p.get('cards') or ())
    for p in pls:
        c = p.get('cards') or []
        if c:
            return tuple(c)
    return ()


def _to_call_bb(entry):
    """to_call em BB direto do estado (tocall em fichas, bb=2*sb). None se faltar sb/tocall. Usado na
    revalidação p/ a prova 'entrou raise/shove' sem re-rodar o cérebro (a prova é o estado)."""
    t = (entry or {}).get('table') or {}
    sb = t.get('sb') or 0
    tc = t.get('tocall')
    try:
        return (float(tc) / (2.0 * float(sb))) if (sb and tc is not None) else None
    except Exception:
        return None


def plan_from_decision(d):
    """Traduz a decisão do cérebro (d['recommended']) no PLANO de botão do PPPoker (puro).
    {action: FOLD/CHECK/CALL/BET/RAISE, caveats:[...], size, recommended} ou None se não mapear."""
    action, caveats = map_advice_to_action(d.get('recommended'))
    if action is None:
        return None
    return dict(action=action, caveats=caveats, size=d.get('size'), bucket=d.get('bucket'),
                recommended=d.get('recommended'), to_call_bb=d.get('to_call_bb'))


def make_table_emit(advisor, *, control=None, click_q=None, state=None, stats=None, log=print,
                    mode='chip_ev', stage='mid', env=None, multi_bind=False, guards=None, recorder=None,
                    results_recorder=None, giveup_s=_GIVEUP_S, clock=time.time):
    """Fábrica do emit por mesa: decide 1x por spot (anti-thrash) e, se ARMADO, ENFILEIRA o clique em
    `click_q` (o worker aplica o think-time humano e clica). NÃO clica inline nem dorme — assim a
    percepção (este laço) NUNCA trava (igual à Suprema, que tira o clique da thread de eventos). DRY
    (sem `click_q` ou execução não permitida): só decide/loga. `state` (ClickState) é compartilhado com
    o worker; None = cria um novo. Devolve emit(table_key, entry) -> dict da decisão (com 'plan'/'queued').

    MARK-ON-SUCCESS: o emit NÃO marca 'agiu' — quem marca é o worker, e só quando o clique SAI (ou o
    spot dá giveup). Se o grab falhar num tick, o spot volta à fila e re-tenta ENQUANTO for a vez do hero
    (até `giveup_s`), em vez de 'morrer' na 1ª falha (bug antigo: marcava antes de clicar).

    GUARDA ANTI-CROSS: `env['n_tables']` (nº de mesas vivas). Com 2+ mesas E sem binding por tile
    (`multi_bind=False`), o grab single-table não sabe QUAL recorte é a mesa -> NÃO enfileira (abstém).
    GUARDAS+H2N (opcionais): `guards` bust/sit-out ANTES de decidir; `recorder` grava passivo."""
    state = state if state is not None else ClickState()
    stats = stats if stats is not None else {}
    env = env if env is not None else {}

    def _resolve(akey, tc):      # spot encerrado (não re-enfileira): clicou, deu giveup, DRY, anti-cross
        with state.lock:
            state.acted[akey] = tc
            state.inflight.discard(akey)
            state.first_seen.pop(akey, None)

    def emit(table_key, entry):
        if recorder is not None:                 # H2N: grava a mão (passivo, nunca atrapalha)
            try:
                recorder.observe_table(table_key, entry)
            except Exception as e:
                log('[PPP %s] H2N falhou: %s' % (table_key, e))
        if guards is not None:                   # GUARDAS: bust/sit-out ANTES de decidir/clicar
            try:
                gd = guards.update(entry, table_key)
            except Exception as e:
                gd = None
                log('[PPP %s] guarda falhou: %s' % (table_key, e))
            if gd and gd.get('action') == 'STOP':
                log('[PPP %s] GUARDA: bust do hero -> PARA a mesa (%s)' % (table_key, gd.get('reason')))
                stats['bust'] = stats.get('bust', 0) + 1
                if results_recorder is not None:      # grava a LINHA de resultado do torneio (painel)
                    try:
                        rr = results_recorder(table_key, entry)
                        if rr:
                            log('[PPP %s] resultado gravado (painel): vol+1 rank=%s prize=%s'
                                % (table_key, rr.get('rank'), rr.get('prize')))
                    except Exception as e:
                        log('[PPP %s] results falhou: %s' % (table_key, e))
                return {'status': 'GUARD_STOP', 'reason': gd.get('reason'), 'plan': None, 'fired': False}
            if gd and gd.get('action') == 'SITOUT_RETURN':
                log('[PPP %s] GUARDA: sit-out do hero -> VOLTAR (nunca foldar p/ walk)' % table_key)
                stats['sitout'] = stats.get('sitout', 0) + 1
                # o clique "Voltar" é do agente; locator do botão ainda não plugado -> por ora só sinaliza
                return {'status': 'GUARD_SITOUT', 'plan': None, 'fired': False}
        d = decide_entry(table_key, entry, advisor, mode=mode, stage=stage)
        d['plan'] = None
        d['fired'] = False
        d['queued'] = False
        if d.get('status') != 'ADVICE' or not d.get('recommended'):
            log('[PPP %s] %s (não age: %s)' % (table_key, d.get('status'), d.get('reason')))
            return d
        hand_key = tuple(d['hero']) if d.get('hero') else None
        street = street_of(entry)
        akey = (table_key, hand_key, street)
        tc = d.get('to_call_bb') or 0.0
        with state.lock:
            last = state.acted.get(akey)
            inflight = akey in state.inflight
        if last is not None and tc <= last + _REFIRE_EPS_BB:
            log('[PPP %s] mão=%s %s já resolvido (to_call %.1f<=%.1f) -> IGNORA'
                % (table_key, hand_key, street, tc, last))
            return d
        if inflight:
            return d             # spot já na fila/processando -> não duplica (worker vai clicar)
        plan = plan_from_decision(d)
        d['plan'] = plan
        allowed = control.execution_allowed() if control is not None else False
        armed = bool(allowed and click_q is not None and plan and plan.get('action'))
        tag = '' if armed else '  [DRY: não clica]'
        log('%s  CÉREBRO=%s PLANO=%s%s%s' % (
            format_line(d), d.get('recommended'),
            (plan or {}).get('action'),
            (' %s' % plan['size']) if plan and plan.get('size') is not None else '', tag))
        if not armed:
            _resolve(akey, tc)   # DRY: decide 1x por spot (dedup de log), não enfileira
            return d
        n_tables = int(env.get('n_tables', 1) or 1)
        if n_tables > 1 and not multi_bind:
            log('[PPP %s] %d mesas vivas e SEM binding por tile -> NÃO clica (anti-cross)'
                % (table_key, n_tables))
            _resolve(akey, tc)   # abstenção deliberada: marca p/ não repetir o aviso toda hora
            return d
        # TURN GATE (LEI Eduardo: CLICK só na vez do hero). STRICT (default): só enfileira com a vez
        # CONFIRMADA (YES); vez INCERTA (emitter não resolve actseat/heroturn) -> NÃO age (fail-safe — era
        # o UNKNOWN prosseguindo que fazia o Henrique agir ANTES da vez). Loga p/ o Eduardo ver o
        # [emit] VEZ-DIAG e plugarmos o campo exato da vez. (soft via env NVT_PPP_TURNGATE=soft = escape.)
        _sig = _hero_turn_signal(entry)
        if _turn_blocks(_sig):
            log('[PPP %s] vez NÃO confirmada (sig=%s strict=%s) -> NÃO age (LEI: só na vez; veja '
                '[emit] VEZ-DIAG)' % (table_key, _sig, _TURNGATE_STRICT))
            return d
        now = clock()
        with state.lock:
            fs = state.first_seen.get(akey)
            if fs is not None and now - fs > giveup_s:
                state.acted[akey] = tc            # não clicou a tempo -> desiste (não gira infinito)
                state.first_seen.pop(akey, None)
                log('[PPP %s] spot sem clicar há %.1fs -> DESISTE (não clica fora de hora)'
                    % (table_key, now - fs))
                return d
            if fs is None:
                state.first_seen[akey] = now
            state.inflight.add(akey)              # marca 'na fila' -> emit não re-enfileira até o worker soltar
        click_q.put((now, plan, table_key, entry, street != 'PRE', _delay_action(plan), tc, akey, tc))
        d['queued'] = True
        return d

    return emit


def make_click_worker(execute, state, *, revalidate=None, stats=None, log=print, stale_s=_STALE_S,
                      human_delay=None, n_tables_src=None, sleep=time.sleep, clock=time.time):
    """Worker de clique (1 thread, no espírito do suprema_agente._click_worker): tira o clique+think-time
    do laço de percepção. Devolve `process(item)` que trata UM item da fila:
      - DROP se esperou demais na fila (> stale_s): a janela de ação já passou (não clica fora de hora);
      - senão espera o THINK-TIME humano (human_timing — nunca insta) e chama `execute(plan, k, entry)`;
      - MARK-ON-SUCCESS: só marca acted se execute deu 'CLICKED' (ou 'SIZING_NAO_PLUGADO' = não dá p/
        clicar, encerra); qualquer outro estado (NO_VIEW/SEM_BOTOES/erro) = reententável -> solta o spot
        p/ o emit re-enfileirar no próximo tick (até o giveup). `execute`/`sleep`/`clock`/`human_delay`
        injetáveis p/ teste OFFLINE. Item: (ts, plan, table_key, entry, posflop, action, tocall, akey, tc)."""
    if human_delay is None:
        from human_timing import human_delay as human_delay
    if n_tables_src is None:                              # MOTOR DE ACELERAÇÃO: total de telas (Suprema+PPP)
        from screen_count import total as n_tables_src    # -> mais telas, decide mais rápido (sem timeout)
    stats = stats if stats is not None else {}

    def _resolve(akey, tc):
        with state.lock:
            state.acted[akey] = tc
            state.inflight.discard(akey)
            state.first_seen.pop(akey, None)

    def _release(akey):          # reententável: solta 'inflight' (mantém first_seen p/ o giveup do emit)
        with state.lock:
            state.inflight.discard(akey)

    def process(item):
        ts, plan, table_key, entry, posflop, action, tocall, akey, tc = item
        waited = clock() - ts
        if waited > stale_s:
            log('[PPP %s] ação STALE na fila (%.1fs) -> dropa (não clica fora de hora)'
                % (table_key, waited))
            _resolve(akey, tc)
            stats['stale'] = stats.get('stale', 0) + 1
            return {'state': 'STALE'}
        # think-time humanizado (LEI Eduardo — nunca insta) ACELERADO pelo nº de TELAS (mais telas = mais
        # rápido, p/ não estourar o tempo das outras mesas). n_tables_src = screen_count.total().
        try:
            _ntab = int(n_tables_src() or 1)
        except Exception:
            _ntab = 1
        think = human_delay(posflop, action, tocall, n_tables=_ntab)
        if think and think > 0:
            sleep(think)
        # RE-VALIDA NO INSTANTE DO CLIQUE (LEI Eduardo: CLICK só na vez do hero): entre a DECISÃO e o
        # clique passou o think-time; relê o estado VIVO e ABORTA se o spot MUDOU — (a) não é mais a
        # vez/mão/rua do hero, ou (b) o to_call SUBIU (entrou raise/SHOVE). JAMAIS commita um 'call'
        # stale num pote que virou shove (o pior caso que o Eduardo alertou). Aborto = solta o spot ->
        # o emit re-decide o estado NOVO (fold do shove). Sem revalidate (teste puro) -> segue direto.
        if revalidate is not None:
            verdict = revalidate(table_key, tocall, akey, entry)
            if verdict != 'OK':
                log('[PPP %s] estado MUDOU (%s) entre decisão e clique -> ABORTA (não commita stale)'
                    % (table_key, verdict))
                _release(akey)
                stats[verdict.lower()] = stats.get(verdict.lower(), 0) + 1
                return {'state': verdict}
        try:
            res = execute(plan, table_key, entry) or {}
        except Exception as e:
            log('[PPP %s] execução falhou: %s -> re-tenta' % (table_key, e))
            _release(akey)
            return {'state': 'EXC'}
        st = (res or {}).get('state')
        if st == 'CLICKED':
            _resolve(akey, tc)
            stats['acoes'] = stats.get('acoes', 0) + 1
            log('[PPP %s] CLIQUE %s OK %s' % (table_key, action, res.get('xy')))
        elif st == 'SIZING_NAO_PLUGADO':
            _resolve(akey, tc)        # raise/bet sem sizing calibrado: não dá p/ clicar -> encerra
            log('[PPP %s] %s multi-etapa sem sizing -> encerra (não re-tenta)' % (table_key, action))
        else:
            _release(akey)            # NO_VIEW/SEM_BOTOES/etc -> re-tenta no próximo tick (não morre na 1ª)
            log('[PPP %s] clique não saiu (%s) -> re-tenta no próximo tick' % (table_key, st))
        return res

    return process


def worker_loop(process, click_q, stop, *, log=print):
    """Laço da thread de clique: drena `click_q` e chama `process(item)`, um de cada vez. Para no `stop`.
    Nunca propaga exceção (um erro num item não derruba o worker)."""
    while not stop.is_set():
        try:
            item = click_q.get(timeout=0.3)
        except queue.Empty:
            continue
        try:
            process(item)
        except Exception as e:
            log('[PPP] worker de clique erro: %s' % e)
        finally:
            try:
                click_q.task_done()
            except Exception:
                pass


def run_once(entries, emit):
    """Processa um lote de (table_key, entry) UMA vez (offline: uma captura). Devolve as decisões."""
    return [emit(k, e) for k, e in entries]


def make_revalidator(state_source, advisor=None, *, mode='chip_ev', stage='mid', eps=_REFIRE_EPS_BB,
                     fresh_wait_s=_FRESH_WAIT_S, poll_s=_FRESH_POLL_S, clock=time.time, sleep=time.sleep):
    """Re-leitura no INSTANTE do clique, DEPOIS do think-time COMPLETO (o think ≥3s é INTOCÁVEL — regra
    absoluta do projeto [[nvt-lei-think-obrigatorio-river5s]]; esta função NÃO encurta nada).

    CORREÇÃO Camille 11/12 (INVESTIGACAO_VEZ_PPPOKER): FOTO VELHA NÃO É PROVA de vez perdida. O clique
    confere o estado MAIS FRESCO disponível e aborta SÓ com PROVA POSITIVA de vez perdida:
      ABORT_HERO_OUT  mesa sumiu / hero sem cartas;   ABORT_HAND   cartas do hero mudaram;
      ABORT_STREET    a rua avançou;                  ABORT_PASSED frame atual diz actseat!=heroseat;
      ABORT_RAISE     to_call subiu > eps (entrou raise/SHOVE — impede 'cliquei call e veio shove').
    Se o frame atual AINDA é a vez do hero (mesma mão/rua, to_call igual) -> 'OK' (CLICA), mesmo que o
    estado não tenha mudado desde a decisão: o emitter escreve ON-MESSAGE (não por timer), então durante
    o hero PENSANDO o `ts` legitimamente congela — logo 'atual' = `ts` NÃO anterior à decisão (>=), não
    estritamente maior; exigir > abortaria falsamente um turno saudável.
    Sem prova positiva E sem estado ATUAL legível dentro do relógio (`fresh_wait_s`): ABORT_STALE (ou
    ABORT_READ se nem ler deu). Tudo contado nos stats + logado em disco — nunca silencioso.

    Devolve revalidate(table_key, decided_tc, akey, dec_entry=None). `dec_entry` = o estado da DECISÃO
    (traz o `ts` de referência e as cartas do hero); None (offline/compat) -> avalia o frame atual uma
    vez, sem relógio. `advisor` reservado (NÃO re-decide: a prova é o ESTADO, não a opinião do cérebro).
    clock/sleep/fresh_wait_s/poll_s injetáveis p/ teste determinístico."""
    def _read(table_key):
        try:
            entries = dict(state_source() or [])
            return (entries.get(table_key) or entries.get(str(table_key))), True
        except Exception:
            return None, False

    def _judge(entry, decided_tc, akey, dec_codes):
        cur_codes = _hero_codes(entry)
        if dec_codes and not cur_codes:
            return 'ABORT_HERO_OUT'                 # hero saiu da mão (sem cartas)
        if dec_codes and cur_codes and cur_codes != dec_codes:
            return 'ABORT_HAND'                     # mão mudou (hero com outras cartas)
        if street_of(entry) != akey[2]:
            return 'ABORT_STREET'                   # a ação avançou de rua
        if _hero_turn_signal(entry) == 'NO':
            return 'ABORT_PASSED'                   # frame atual: actseat!=heroseat -> a vez passou
        cur_tc = _to_call_bb(entry)
        if cur_tc is not None and cur_tc > (decided_tc or 0.0) + eps:
            return 'ABORT_RAISE'                    # entrou raise/SHOVE entre a decisão e o clique
        return 'OK'

    def revalidate(table_key, decided_tc, akey, dec_entry=None):
        dec_ts = (dec_entry or {}).get('ts') if dec_entry else None
        dec_codes = _hero_codes(dec_entry) if dec_entry else ()
        if dec_entry is None:                       # offline/compat: sem relógio, avalia uma vez
            entry, read_ok = _read(table_key)
            if not read_ok:
                return 'ABORT_READ'
            if entry is None:
                return 'ABORT_HERO_OUT'
            return _judge(entry, decided_tc, akey, dec_codes)
        deadline = clock() + max(0.0, fresh_wait_s)  # VIVO: obtém o estado ATUAL dentro do relógio
        while True:
            entry, read_ok = _read(table_key)
            if not read_ok:                         # arquivo sendo reescrito (atômico) -> re-tenta
                if clock() >= deadline:
                    return 'ABORT_READ'
                sleep(poll_s); continue
            if entry is None:                        # mesa ausente do frame -> pode ser transiente
                if clock() >= deadline:
                    return 'ABORT_HERO_OUT'
                sleep(poll_s); continue
            cur_ts = entry.get('ts')
            if dec_ts is not None and isinstance(cur_ts, (int, float)) and cur_ts < dec_ts:
                if clock() >= deadline:              # só foto ANTERIOR à decisão dentro do relógio
                    return 'ABORT_STALE'
                sleep(poll_s); continue
            return _judge(entry, decided_tc, akey, dec_codes)
    return revalidate


def file_state_source(path):
    """state_source() que relê o estado_mesa.json a cada tick (o emitter Frida reescreve ao vivo).
    Devolve lista de (table_key, entry); [] se o arquivo sumiu/corrompeu (nunca lança)."""
    def source():
        try:
            return load_capture(path)
        except Exception:
            return []
    return source


def run(state_source, emit, stop, *, interval=1.0, seconds=0.0, env=None):
    """Laço vivo: a cada `interval`s pega o estado atual e roda o emit por mesa. Para quando `stop`
    é setado (ou após `seconds`, se >0). `stop` tem .is_set()/.wait() (threading.Event).
    Atualiza env['n_tables'] (nº de mesas vivas no frame) p/ a guarda anti-cross do emit."""
    t0 = time.time()
    while not stop.is_set() and (seconds <= 0 or time.time() - t0 < seconds):
        entries = state_source()
        if env is not None:
            env['n_tables'] = len(entries)
        try:                                 # MOTOR DE ACELERAÇÃO: reporta as telas PPPoker vivas (o worker
            import screen_count              # soma Suprema+PPPoker e acelera o think-time proporcionalmente)
            screen_count.report('PPPOKER', len(entries))
        except Exception:
            pass
        for table_key, entry in entries:
            try:
                emit(table_key, entry)
            except Exception:
                pass
        stop.wait(interval)


def build_live_execute(hwnd, *, control=None, grab_frame=None, adapter=None, on_sizing=None,
                       enable_sizing=False, log=print):
    """Monta o CLICKER VIVO (ppp_execute.make_execute) com as peças reais e VALIDADAS:
      - grab_frame = ppp_grab.make_grab(hwnd) (captura+crop da mesa; single-table ok, multi abstém);
      - adapter = WindowsCursorInput() (cursor FÍSICO, SendInput);
      - on_sizing = ppp_sizing.make_on_sizing(hwnd) (RAISE/BET: RaiseSequencer pré + postflop_bet
        pós, captura ImageGrab) — montado quando `control` é dado; sem ele, RAISE/BET não clica.
    Só use isto com o Henrique ARMADO, por ordem do Eduardo [[nvt-regra-master-sem-autonomia]]."""
    import ppp_execute
    # DPI-AWARE (PER_MONITOR_V2) ANTES de qualquer captura/cursor: sem isto a captura (ImageGrab) e o
    # cursor (SendInput/desktop virtual) falam GRADES DE PIXEL diferentes quando a janela sai do monitor
    # 1 ou a escala != 100% -> clique torto (bug MULTIPLATAFORMA). A Suprema já faz isso
    # (suprema_click.set_dpi_aware @ suprema_agente); reusamos o MESMO p/ o clique PPPoker casar a tela
    # REAL em qualquer monitor/escala.
    try:
        from suprema_click import set_dpi_aware
        set_dpi_aware()
    except Exception as e:
        log('[PPP] DPI-aware falhou (%s) -> coords podem desalinhar multi-monitor' % e)
    if grab_frame is None:
        import ppp_grab
        # ANCORADO NA JANELA (fix multiplataforma): captura o rect REAL da janela PPPoker (discover_rect)
        # e carimba o window_rect verdadeiro -> rect_frame_to_screen mapeia pixel-da-janela -> TELA por
        # razão janela/frame (= 1/DPI), igual à Suprema (ClientToScreen + DPI-aware). Robusto a QUALQUER
        # monitor/escala/posição — sem a suposição monitor-principal/identidade que caía quando o Henrique
        # jogava em mais de uma plataforma. AUTO escolhe mesa única (maior blob de feltro) ou multi-mesa
        # (binding por ordem via tiles.json do emitter). Sem tiles.json a grab fica single-table.
        grab_frame = ppp_grab.make_grab_window_auto(
            hwnd, tiles_source=ppp_grab.make_tiles_screen_source(), log=log)
    if adapter is None:
        # CURSOR EM CURVA (LEI do Eduardo: ver o mouse se movendo, nunca teleporte). SmoothCursor
        # envolve o WindowsCursorInput físico com min-jerk+Bézier (mesmo padrão da Suprema).
        from smooth_cursor import SmoothCursor
        adapter = SmoothCursor()
        # ÁRBITRO DE CURSOR GLOBAL: serializa TODO move/click/drag com a Suprema (mutex nomeado +
        # fila in-process) -> sem BRIGA DE CURSOR quando as duas plataformas jogam juntas pelo launcher.
        # Solo, o mutex é descontendido (sem custo). Em cursor ocupado, o adapter PULA o clique (não força).
        try:
            from cursor_arbiter import make_arbitrated_adapter
            adapter = make_arbitrated_adapter(adapter, plataforma='PPPOKER')
        except Exception as e:
            log('[PPP] árbitro de cursor off (%s) -> cursor direto' % e)
    # SEGURANÇA: o sizing (raise/bet) só é plugado com enable_sizing=True. Por padrão NÃO — o painel
    # de aposta ainda não foi calibrado ao vivo; sem on_sizing, raise/bet NÃO clica (loga e pula).
    if on_sizing is None and enable_sizing and control is not None:
        import ppp_sizing
        on_sizing = ppp_sizing.make_on_sizing(hwnd, adapter=adapter, control=control, log=log)
    return ppp_execute.make_execute(hwnd, adapter, grab_frame=grab_frame, on_sizing=on_sizing, log=log)


def _load_advisor():
    from assistir_suprema import load_advisor
    return load_advisor()


DEFAULT_CAPTURE = os.path.join('research', 'ppp_il2cpp', 'estado_mesa_multitable_20261120.json')
DEFAULT_LIVE = os.path.join('logs', 'estado_mesa.json')


class _TeeStdout:
    """Tee do stdout do agente p/ um arquivo de log (instrumentação 11/12). MOTIVO: o build frozen
    (`console=False`, LEI instalação profissional) descarta o stdout -> as decisões (CÉREBRO=/PLANO=),
    cliques (CLIQUE OK) e abortos (ABORT_TURN/RAISE/READ) do agente sumiam, cegando o monitoramento ao
    vivo (prova armada 11/12 -> `INVESTIGACAO_VEZ_PPPOKER`). Escreve SEMPRE no arquivo (flush por linha,
    p/ tail ao vivo) e também no stdout original quando existir. NUNCA lança (defensivo)."""
    def __init__(self, path, orig=None):
        self._orig = orig
        try:
            self._f = open(path, 'a', encoding='utf-8', errors='replace')
        except Exception:
            self._f = None

    def write(self, s):
        if self._f is not None:
            try:
                self._f.write(s); self._f.flush()
            except Exception:
                pass
        if self._orig is not None:
            try:
                self._orig.write(s)
            except Exception:
                pass

    def flush(self):
        for t in (self._f, self._orig):
            if t is not None:
                try:
                    t.flush()
                except Exception:
                    pass


def main(argv=None):
    ap = argparse.ArgumentParser(description='Agente PPPoker por dados (protobuf). DRY por padrão.')
    ap.add_argument('--once', metavar='CAPTURA', nargs='?', const=DEFAULT_CAPTURE,
                    help='processa UMA captura estado_mesa*.json e sai (offline, DRY). '
                         'Sem valor usa a captura de exemplo do repo.')
    ap.add_argument('--live', metavar='ARQUIVO', default=DEFAULT_LIVE,
                    help='estado_mesa.json escrito pelo emitter Frida (laço vivo).')
    ap.add_argument('--interval', type=float, default=0.4,
                    help='período do laço de percepção (s). Menor = detecta a vez do hero e re-tenta '
                         'mais rápido (clique+think-time ficam no worker, não travam este laço).')
    ap.add_argument('--seconds', type=float, default=0.0)
    ap.add_argument('--armar', action='store_true',
                    help='ARMA: monta o CLICKER FÍSICO (WindowsCursorInput) e control=RUNNING -> '
                         'CLICA de verdade na mesa. Por padrão SÓ single-click (fold/check/call).')
    ap.add_argument('--sizing', action='store_true',
                    help='(com --armar) também clica RAISE/BET (painel multi-etapa). OFF por padrão: '
                         'o painel de aposta ainda não foi calibrado ao vivo.')
    ap.add_argument('--hwnd', type=int, default=0,
                    help='(com --armar) FIXA a janela-alvo (multi-instância). 0 = primeira achada.')
    ap.add_argument('--addon', action='store_true',
                    help='(com --armar) sobe o vigia de ADD-ON de torneio (addon_runner, provado ao '
                         'vivo 20/11): detecta o pop-up e confirma o add-on SIMPLES. Off por padrão. '
                         'REBUY no PPPoker ainda NÃO tem detector de modal (ver relatório) -> não liga.')
    ap.add_argument('--addon-max-cost', dest='addon_max_cost', type=int, default=10,
                    help='(com --addon) custo máx. em Fichas PP do add-on simples (barra Duplo/Triplo).')
    ap.add_argument('--no-guards', action='store_true', help='desliga as guardas de bust/sit-out.')
    ap.add_argument('--no-h2n', action='store_true', help='desliga o tracker de mãos (H2N).')
    ap.add_argument('--observe-villains', action='store_true',
                    help='TAMBÉM grava as mãos OBSERVADAS (herói fora da mão) num store separado '
                         '(pppoker_hands_observed.jsonl) p/ stats de vilão. Default: só mãos do herói.')
    args = ap.parse_args(argv)

    # INSTRUMENTAÇÃO (11/12): tee do stdout p/ DISCO antes de qualquer log. O build windowed engolia as
    # decisões/cliques/abortos do agente -> monitoramento cego. Grava ao lado do estado_mesa.json (mesma
    # pasta logs/). Não muda NENHUMA lógica de vez/decisão/clique; só torna o fluxo observável em disco.
    try:
        import sys, datetime as _dt     # sys NÃO é importado no topo deste módulo -> importa aqui
        _logdir = os.path.dirname(args.live) or '.'
        os.makedirs(_logdir, exist_ok=True)
        _agent_log = os.path.join(_logdir, 'pppoker_agente_%s.log' % _dt.date.today().isoformat())
        sys.stdout = _TeeStdout(_agent_log, getattr(sys, '__stdout__', None))
        sys.stderr = sys.stdout
        print('[PPP] === log de decisão/clique em disco: %s (instrumentação 11/12) ===' % _agent_log)
    except Exception:
        pass     # instrumentação é best-effort: NUNCA pode derrubar o agente

    from bot_control import BotControl
    control = BotControl()       # default PAUSED = DRY
    execute = None
    if args.armar:
        control.resume()         # PAUSED -> RUNNING (execution_allowed True)
        try:
            import operar_mesa
            wins = operar_mesa.discover_pppoker().get('windows', [])
            if not wins:
                print('[PPP] --armar: nenhuma janela PPPoker -> não arma.')
                return 1
            if args.hwnd:
                if args.hwnd not in [w['hwnd'] for w in wins]:
                    print('[PPP] --hwnd %s não está entre as janelas abertas -> não arma.' % args.hwnd)
                    return 1
                hwnd = args.hwnd
            else:
                hwnd = wins[0]['hwnd']
            execute = build_live_execute(hwnd, control=control, enable_sizing=args.sizing)
            print('[PPP] ARMADO: clicker FÍSICO no hwnd %s | sizing=%s | single-table. '
                  'O cursor vai CLICAR. Mexa o mouse p/ assumir.'
                  % (hwnd, 'ON' if args.sizing else 'OFF (raise/bet não clica)'))
        except Exception as e:
            print('[PPP] --armar falhou ao montar o clicker: %s -> segue DRY' % e)
            execute = None

    advisor = _load_advisor()
    env = {'n_tables': 1}        # run() atualiza; emit usa p/ a guarda anti-cross
    stats = {}                   # compartilhado entre emit e worker (acoes/stale/bust/sitout)
    state = ClickState()         # acted/inflight/first_seen compartilhados emit<->worker
    # GUARDAS (bust/sit-out) + H2N (tracker de mãos). Passivos e seguros; grava o histórico mesmo em DRY.
    guards = recorder = None
    if not args.no_guards:
        try:
            import ppp_guards
            guards = ppp_guards.GuardMonitor(need=3)
        except Exception as e:
            print('[PPP] guardas off (%s)' % e)
    if not args.no_h2n:
        try:
            import ppp_h2n
            recorder = ppp_h2n.HandRecorder(observe_villains=args.observe_villains)
        except Exception as e:
            print('[PPP] H2N off (%s)' % e)
    # RESULTADOS de torneio (room="PPPoker") -> MESMO jsonl do painel multiplataforma (session_summary):
    # no bust do hero (guarda), grava 1 linha -> VOLUME + lucro acumulado do PPPoker aparecem no painel.
    # Passivo (grava mesmo em DRY, como o H2N). rank/prize REAIS quando o emitter expuser o MttMyRankInfoBRC.
    results_rec = None
    try:
        import pppoker_results as PR
        _sess = PR.new_session_id_ppp()
        # ppcoin_to_rs=1.0 (Eduardo 26/11: proporção 1 para 1) -> grava em R$ -> AGREGA com a Suprema no
        # "Henrique—Hoje". [[nvt-painel-multiplataforma-henrique]]
        results_rec = PR.make_bust_recorder(session_id=_sess, ppcoin_to_rs=1.0)
        print('[PPP] resultados: sessão %s -> %s (room=PPPoker, R$ 1:1)' % (_sess, PR.DEFAULT_LOG))
    except Exception as e:
        print('[PPP] resultados off (%s)' % e)

    if args.once is not None:                # OFFLINE (DRY): decide-only, sem fila/worker
        emit = make_table_emit(advisor, control=control, click_q=None, state=state, env=env,
                               multi_bind=False, guards=guards, recorder=recorder,
                               results_recorder=results_rec, stats=stats)
        path = args.once
        if not os.path.exists(path):
            print('(captura ausente: %s)' % path)
            return 1
        print('== --once %s ==' % path)
        run_once(load_capture(path), emit)
        if recorder is not None:
            recorder.flush()
        return 0

    # VIVO: worker de clique numa thread (think-time humano + mark-on-success), só se ARMADO. O emit
    # (laço de percepção) só ENFILEIRA -> a leitura nunca trava. [[nvt-regra-timing-decisao]]
    stop = threading.Event()
    click_q = worker_thread = None
    if execute is not None:
        click_q = queue.Queue()
        # RE-VALIDAÇÃO no instante do clique: relê o MESMO estado_mesa.json vivo (fonte independente do
        # laço) p/ o worker abortar clique stale (não é mais a vez / to_call subiu = shove). [[LEI: só na vez]]
        revalidate = make_revalidator(file_state_source(args.live), advisor)
        process = make_click_worker(execute, state, stats=stats, revalidate=revalidate)
        worker_thread = threading.Thread(target=worker_loop, args=(process, click_q, stop), daemon=True)
        worker_thread.start()
    # com o clicker vivo montado, a grab casa a mesa por tiles.json -> multi-mesa é seguro (multi_bind).
    emit = make_table_emit(advisor, control=control, click_q=click_q, state=state, env=env,
                           multi_bind=bool(execute), guards=guards, recorder=recorder,
                           results_recorder=results_rec, stats=stats)
    # VIGIA DE ADD-ON (opcional, off por padrão): reusa a rotina PROVADA addon_runner (detecta o
    # pop-up de add-on por imagem/OCR e confirma o SIMPLES, barrando Duplo/Triplo pelo custo). Só com
    # --armar + --addon e uma janela PPPoker. Thread daemon, defensiva: se falhar, loga e segue. O
    # REBUY no PPPoker NÃO tem detector de modal ainda -> não é ligado aqui (ver relatório/README).
    if args.addon and execute is not None:
        def _addon_watch():
            try:
                import addon_runner
                from bot_control import BotControl as _BC
                from cursor_input_win import WindowsCursorInput
                from table_reading.pipeline import configure_ocr
                from window_capture_engine import WindowCaptureEngine
                configure_ocr()
                _eng = WindowCaptureEngine()
                _ad = WindowsCursorInput()
                try:                                  # arbitra o cursor (não colide com a Suprema)
                    from cursor_arbiter import make_arbitrated_adapter
                    _ad = make_arbitrated_adapter(_ad, plataforma='PPPOKER')
                except Exception:
                    pass
                res = addon_runner.watch_and_addon(_eng, hwnd, control=control, adapter=_ad,
                                                   timeout_s=(args.seconds or 1e9), poll_s=2.0,
                                                   max_cost_pp=args.addon_max_cost, on_log=print)
                print('[PPP] add-on watcher encerrou:', {k: res.get(k) for k in ('state', 'modal_closed')})
            except Exception as e:
                print('[PPP] vigia de add-on NÃO subiu (%s).' % e)
        threading.Thread(target=_addon_watch, daemon=True).start()
        print('[PPP] vigia de ADD-ON ATIVO (addon_runner) — confirma o add-on simples (max_cost_pp=%d).'
              % args.addon_max_cost)

    print('== PPPoker agente VIVO (DRY=%s) lendo %s a cada %.1fs ==  (Ctrl+C para sair)'
          % (not control.execution_allowed(), args.live, args.interval))
    try:
        run(file_state_source(args.live), emit, stop, interval=args.interval, seconds=args.seconds, env=env)
    except KeyboardInterrupt:
        stop.set()
    finally:
        stop.set()
        if worker_thread is not None:
            worker_thread.join(timeout=2.0)
        if recorder is not None:
            try:
                recorder.flush()        # fecha/grava as mãos abertas ao encerrar a sessão
            except Exception:
                pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
