"""RUNNER DA GRADE do Henrique — o agente EXECUTA a grade programada sozinho.

É a peça MAIS SENSÍVEL do projeto: ela dispara o REGISTRO REAL em torneios. Por isso
toda a arquitetura é desenhada em torno da SEGURANÇA (metodologia preventiva):

  - NÚCLEO PURO (`run_tick`): só olha a grade (`store.next_due`), decide e DELEGA o
    registro a um `registrar` INJETÁVEL. Não lê relógio, não abre janela, não clica.
    O relógio (`now`), a data e o `registrar` são SEMPRE injetados -> 100% testável
    offline.
  - DRY POR DEFAULT: sem ARMADO, só LOGA "faria REGISTRO ..." e NÃO marca nada e NÃO
    clica. É o comportamento padrão do loop e do launcher.
  - CLIQUE REAL SÓ COM ARMADO *E* `execution_allowed()`: o `armed` é a decisão
    explícita do Eduardo; o árbitro de cursor / pausa do cockpit é um gate EXTRA
    re-checado na borda do clique (pausa é instantânea e SEMPRE vence). NADA auto-arma.
  - DEDUP garantido: ao acionar, `store.mark(id, INICIANDO)` fixa `manual=True`, o que
    tira o torneio de PROXIMO/INICIANDO -> `next_due` nunca o devolve de novo. Mesmo em
    falha/unknown o estado vira terminal/não-acionável, então nunca registramos 2x.
  - REUSA a maquinária existente (NÃO reinventa): o registrar REAL por plataforma
    (`PlatformRegistrar` + `make_pppoker_entry`) só COMPÕE `registrar_armado.py` (que já
    faz clube->cartão->Registrar->Entrar, gated pelo mesmo `BotControl`/CursorController).
    Enquanto a primitiva viva de uma plataforma não estiver ligada/validada, o registrar
    é HONESTO: devolve FALHA com motivo SEM_EXECUTOR (nunca mente sucesso, nunca clica).

Camadas:
  - PURA/testável : `run_tick`, `tick_from_path`, `_within_window`, `finalize_tournament`.
  - IO/loop/thread: `watch_grade` (varre a grade na janela de operação a cada `interval`s).
  - adaptador vivo: `PlatformRegistrar`, `make_pppoker_entry`, `make_bust_finalizer`.
"""
from __future__ import annotations

import os
import threading
import time

from grade_store import (
    GradeStore, INICIANDO, EM_EXECUCAO, REGISTRADO, FINALIZADO, NAO_ENCONTRADO, FALHA,
    DEFAULT_PATH, MAX_TABLES, _to_minutes,
)
from grind_planner import hhmm_to_min


# --------------------------------------------------------------------------- #
# Mapeamento do resultado do registrar -> status da grade.                      #
# --------------------------------------------------------------------------- #
# O registrar devolve um dict; a chave 'outcome' (ou 'status') diz como foi. Aceita
# tanto os próprios status da grade quanto rótulos tolerantes. Desconhecido -> FALHA
# (conservador: na dúvida NÃO marcamos "entrou").
_OK = frozenset({EM_EXECUCAO, 'ENTERED', 'ENTROU', 'REGISTERED', 'REGISTRADO', 'OK', 'EM_EXECUCAO'})
_NOTFOUND = frozenset({NAO_ENCONTRADO, 'NOT_FOUND', 'MISSING', 'NAO_ENCONTRADO', 'AUSENTE'})


def _outcome_to_status(outcome):
    """Normaliza o resultado do registrar para um status da grade (EM_EXECUCAO /
    NAO_ENCONTRADO / FALHA). Tolerante a None e a rótulos variados."""
    if outcome in _OK:
        return EM_EXECUCAO
    if outcome in _NOTFOUND:
        return NAO_ENCONTRADO
    o = str(outcome or '').strip().upper()
    if o in _OK:
        return EM_EXECUCAO
    if o in _NOTFOUND:
        return NAO_ENCONTRADO
    return FALHA


def _target_label(alvo):
    return '%s | %s | %s' % (alvo.get('name') or '?', alvo.get('platform') or '?',
                             alvo.get('time') or '?')


# --------------------------------------------------------------------------- #
# NÚCLEO PURO — decide e (só se ARMADO) delega o registro.                       #
# --------------------------------------------------------------------------- #
def run_tick(store, date, now, *, armed, registrar=None, log=None, mark=None, save=True,
             grind_stop=None):
    """Processa UM tick da grade (PURO: `now`/`date`/`registrar` injetados).

    Pega o alvo de `store.next_due(date, now)` (active+auto_join e PROXIMO/INICIANDO;
    prefere INICIANDO). Então:
      - sem alvo               -> não faz nada.
      - alvo + NÃO armado (DRY)-> só LOGA "faria REGISTRO ..."; NÃO marca, NÃO clica.
      - alvo + ARMADO          -> marca INICIANDO, chama `registrar(alvo)` 1x e, pelo
                                  resultado, marca EM_EXECUCAO / NAO_ENCONTRADO / FALHA;
                                  grava (`store.save()`) para o cockpit refletir e para a
                                  DEDUP persistir entre ticks.

    `grind_stop` (N4, opt-in): quando truthy (reason de GrindPlanner.should_stop), é o GATE
    PRÉ-REGISTRO — ARMADO vira DRY e NÃO registra (loga o motivo). None = sem freio (inalterado).

    `mark` (injetável p/ teste) substitui `store.mark`. Devolve um dict de resultado
    ({'action': 'NONE'|'DRY'|'ARMED', ...}). NUNCA levanta por erro do registrar (um erro
    vira FALHA, nunca derruba a sessão)."""
    log = log or (lambda *a, **k: None)
    marker = mark if mark is not None else store.mark

    alvo = store.next_due(date, now)
    if alvo is None:
        return {'action': 'NONE', 'target': None}

    label = _target_label(alvo)
    if not armed:
        log('[GRADE][DRY] faria REGISTRO: %s' % label)
        return {'action': 'DRY', 'target': alvo}

    if grind_stop:
        # GATE PRÉ-REGISTRO (N4): orçamento/stop-loss atingido -> NÃO registra (vira DRY).
        log('[GRADE][GRIND-STOP] registro suprimido (%s): %s' % (grind_stop, label))
        return {'action': 'DRY', 'target': alvo, 'grind_stop': grind_stop,
                'reason': 'grind-stop: %s' % grind_stop}

    # ---- ARMADO: dispara o registro real (gated pelo registrar) --------------
    if registrar is None:
        # Armado mas sem executor ligado: NÃO clica, NÃO queima o torneio. Loga como DRY
        # honesto (a primitiva viva ainda não foi passada).
        log('[GRADE][ARMADO] SEM registrar ligado -> apenas LOGO (faria): %s' % label)
        return {'action': 'DRY', 'target': alvo, 'reason': 'sem registrar'}

    marker(alvo['id'], INICIANDO)                 # DEDUP: sai de PROXIMO/INICIANDO já aqui
    log('[GRADE][ARMADO] acionando REGISTRO: %s' % label)
    try:
        res = registrar(alvo) or {}
    except Exception as e:                        # registrar nunca derruba o runner
        res = {'outcome': FALHA, 'reason': 'exceção no registrar: %s' % e}
    status = _outcome_to_status(res.get('outcome', res.get('status')))
    marker(alvo['id'], status)
    if save:
        try:
            store.save()
        except Exception as e:
            log('[GRADE] save falhou (%s) — estado só em memória neste tick.' % e)
    log('[GRADE][ARMADO] %s -> %s (%s)' % (label, status, res.get('reason') or ''))
    return {'action': 'ARMED', 'target': alvo, 'status': status, 'result': res}


def _safe_save(store, log):
    try:
        store.save()
    except Exception as e:
        log('[GRADE] save falhou (%s) — estado só em memória neste tick.' % e)


def _default_count_tables():
    """Contagem VIVA de telas/mesas abertas (teto de 4). Reusa screen_count.total() (mesma fonte do
    cockpit 'mesas_ativas'). Import tardio; falha -> 0 (não bloqueia a entrada — trade-off documentado;
    a validação ao vivo supervisiona)."""
    try:
        import screen_count
        n = screen_count.total()
        return int(n) if n is not None else 0
    except Exception:
        return 0


def run_timechip_tick(store, date, now, *, armed, registrar=None, tables_active=0,
                      max_tables=MAX_TABLES, log=None, save=True, grind_stop=None):
    """UM tick da via TIME CHIP (PURO; `now`/`tables_active`/`registrar` injetados). Uma ação ARMADA
    por tick, com PRIORIDADE a ENTRAR (torneio já inscrito cuja hora chegou e há VAGA de tela) antes
    de REGISTRAR (antecipado). DRY = só loga. Mesmo contrato defensivo do run_tick (nunca levanta).

    Devolve {'action':'NONE'|'DRY'|'ARMED', 'phase':'enter'|'register'|None, ...}."""
    log = log or (lambda *a, **k: None)

    def _dispatch(alvo, phase, verb, ok_outcomes, mark_fn, done_status):
        label = _target_label(alvo)
        if not armed:
            log('[GRADE][DRY] faria %s (time chip): %s' % (verb, label))
            return {'action': 'DRY', 'phase': phase, 'target': alvo}
        if registrar is None:
            log('[GRADE][ARMADO] %s sem registrar ligado -> apenas LOGO: %s' % (verb, label))
            return {'action': 'DRY', 'phase': phase, 'target': alvo, 'reason': 'sem registrar'}
        alvo2 = dict(alvo)
        alvo2['_phase'] = phase
        log('[GRADE][ARMADO] %s (time chip): %s' % (verb, label))
        try:
            res = registrar(alvo2) or {}
        except Exception as e:
            res = {'outcome': FALHA, 'reason': 'exceção no registrar: %s' % e}
        oc = res.get('outcome', res.get('status'))
        if oc in ok_outcomes:
            mark_fn(alvo['id'])
            if save:
                _safe_save(store, log)
            log('[GRADE][ARMADO] %s OK: %s -> %s' % (verb, label, done_status))
            return {'action': 'ARMED', 'phase': phase, 'target': alvo, 'status': done_status, 'result': res}
        # não confirmou: NÃO queima o torneio -> segue no estado anterior p/ nova tentativa no próximo tick
        log('[GRADE][ARMADO] %s não confirmado (%s) -> re-tenta: %s' % (verb, res.get('reason'), label))
        return {'action': 'ARMED', 'phase': phase, 'target': alvo, 'status': 'RETRY', 'result': res}

    # 1) ENTRAR tem prioridade (hora sensível; teto de telas já checado no next_enter_due).
    alvo = store.next_enter_due(date, now, tables_active=tables_active, max_tables=max_tables)
    if alvo is not None:
        return _dispatch(alvo, 'enter', 'ENTRAR', ('ENTERED', 'EM_EXECUCAO', EM_EXECUCAO),
                         store.mark_entered, EM_EXECUCAO)
    # 2) REGISTRAR antecipado (janela [início-lead .. início)). GATE PRÉ-REGISTRO (N4): se o
    # grind mandou PARAR, NÃO registra NOVO (vira DRY). O ENTRAR acima NÃO é afetado — é a
    # execução de um torneio JÁ inscrito (não compromete dinheiro novo).
    alvo = store.next_register_due(date, now)
    if alvo is not None:
        if grind_stop:
            label = _target_label(alvo)
            log('[GRADE][GRIND-STOP] registro antecipado suprimido (%s): %s' % (grind_stop, label))
            return {'action': 'DRY', 'phase': 'register', 'target': alvo,
                    'grind_stop': grind_stop, 'reason': 'grind-stop: %s' % grind_stop}
        return _dispatch(alvo, 'register', 'REGISTRO ANTECIPADO', ('REGISTERED', 'REGISTRADO', REGISTRADO),
                         store.mark_registered, REGISTRADO)
    return {'action': 'NONE', 'target': None}


def _within_window(store, date, now):
    """True se `now` está DENTRO da janela de operação do dia (`store.get_window`).
    Sem janela definida -> True (opera, igual à convenção do compute_states). PURO."""
    nm = _to_minutes(now)
    if nm is None:
        return False
    w = store.get_window(date)
    s = hhmm_to_min(w.get('start'))
    e = hhmm_to_min(w.get('end'))
    if s is None and e is None:
        return True
    if s is not None and nm < s:
        return False
    if e is not None and nm >= e:
        return False
    return True


def _gate_open(bot_control):
    """execution_allowed() seguro: na dúvida (erro), o gate fica FECHADO (não clica)."""
    if bot_control is None:
        return True
    try:
        return bool(bot_control.execution_allowed())
    except Exception:
        return False


def _grind_should_stop(planner, ledger, log):
    """FREIO EXTRA pré-registro (N4): devolve a `reason` de GrindPlanner.should_stop (ou None).

    OPT-IN: sem `planner` injetado -> None (DORMANT; nada muda). `spent_bb` vem de
    RegistrationLedger.committed() (confirmado+pendente) — na MESMA unidade que o
    `daily_budget_bb` do planner (responsabilidade do chamador; NÃO convertemos moeda aqui,
    nada é inventado). `pnl_bb` fica 0.0: o feed de PnL do dia AINDA NÃO existe cabeado, então
    o STOP-LOSS é PENDÊNCIA EXPLÍCITA e nunca dispara por este caminho (honesto: não finge um
    freio armado). Em ERRO (committed()/should_stop) FALHA FECHADO -> PARA por precaução,
    mesma filosofia do _gate_open (na dúvida, NÃO registra)."""
    if planner is None:
        return None
    try:
        spent_bb = 0.0
        if ledger is not None:
            confirmed, pending, _ = ledger.committed()
            spent_bb = float(confirmed) + float(pending)
        stop, reason = planner.should_stop(spent_bb=spent_bb, pnl_bb=0.0)
    except Exception as e:
        log('[GRADE][GRIND-GATE] erro ao avaliar (%s) -> PARAR por precaução (DRY).' % e)
        return 'GRIND_GATE_ERRO'
    if stop:
        log('[GRADE][GRIND-GATE] PARAR registro: %s (spent_bb=%s; pnl_bb pendente).'
            % (reason, spent_bb))
        return reason
    return None


def tick_from_path(store_path, date, now, *, armed, registrar=None, bot_control=None,
                   count_tables=None, max_tables=MAX_TABLES, log=None,
                   planner=None, ledger=None):
    """Carrega a grade do disco, respeita a JANELA e o GATE (pausa/RUNNING) e roda UM tick.
    Recarregar do disco a cada tick faz a DEDUP persistir (o mark gravado no tick anterior já
    exclui o torneio). Fora da janela -> nada. PURO quanto a relógio (recebe `date`/`now`); o I/O
    é o load/save do JSON + a contagem de telas (`count_tables`, injetável).

    Ordem: a via TIME CHIP (ENTRAR o já inscrito cuja hora chegou / REGISTRAR antecipado) corre
    PRIMEIRO; se ela tratou algo, é a ação do tick. Senão, a via NORMAL (run_tick: registrar+entrar
    no início de torneios NÃO time-chip). Gate EXTRA: mesmo ARMADO, pausa/não-RUNNING -> DRY.

    GATE PRÉ-REGISTRO (N4, opt-in): com `planner` (GrindPlanner) + `ledger` (RegistrationLedger)
    injetados, consulta should_stop como FREIO EXTRA — orçamento/stop-loss -> o registro das DUAS
    vias vira DRY (não registra). Só é avaliado quando eff_armed (execution_allowed já venceu; se
    barrou, NEM chega aqui). Sem `planner` -> DORMANT (comportamento inalterado)."""
    log = log or (lambda *a, **k: None)
    store = GradeStore.load(store_path)
    if not _within_window(store, date, now):
        return {'action': 'OUT_OF_WINDOW', 'target': None}
    eff_armed = bool(armed) and _gate_open(bot_control)
    if armed and not eff_armed:
        log('[GRADE] ARMADO porém gate FECHADO (pausa/não-RUNNING) -> tick em DRY.')
    grind_stop = _grind_should_stop(planner, ledger, log) if eff_armed else None
    counter = count_tables if count_tables is not None else _default_count_tables
    try:
        tables = int(counter())
    except Exception:
        tables = 0
    tc = run_timechip_tick(store, date, now, armed=eff_armed, registrar=registrar,
                           tables_active=tables, max_tables=max_tables, log=log,
                           grind_stop=grind_stop)
    if tc.get('action') != 'NONE':
        tc['via'] = 'time_chip'
        return tc
    res = run_tick(store, date, now, armed=eff_armed, registrar=registrar, log=log,
                   grind_stop=grind_stop)
    res['via'] = 'normal'
    return res


# --------------------------------------------------------------------------- #
# LOOP / THREAD — varre a grade periodicamente dentro da janela de operação.    #
# --------------------------------------------------------------------------- #
def _today_str():
    return time.strftime('%Y-%m-%d')


def _now_hhmm():
    return time.strftime('%H:%M')


def watch_grade(store_path=DEFAULT_PATH, *, armed=False, registrar=None, bot_control=None,
                count_tables=None, max_tables=MAX_TABLES,
                date_fn=_today_str, now_fn=_now_hhmm, interval=20.0, stop=None,
                log=None, sleep=None, planner=None, ledger=None):
    """LOOP (feito p/ rodar numa thread): a cada `interval`s roda `tick_from_path` até o
    `stop` (threading.Event) ser setado. DRY por default. Respeita janela + pausa/armed.
    Best-effort: um erro num tick vira log, nunca mata o loop. `sleep`/`now_fn`/`date_fn`
    injetáveis para teste. Dedup do log em DRY (só loga quando o alvo muda).

    `planner`/`ledger` (N4, opt-in): repassados a `tick_from_path` como FREIO EXTRA pré-registro
    (DORMANT sem `planner`)."""
    log = log or print
    stop = stop or threading.Event()
    sleep_fn = sleep if sleep is not None else stop.wait
    last_dry = [None]

    def _tick():
        res = tick_from_path(store_path, date_fn(), now_fn(), armed=armed,
                             registrar=registrar, bot_control=bot_control,
                             count_tables=count_tables, max_tables=max_tables,
                             log=_dry_dedup_log, planner=planner, ledger=ledger)
        return res

    def _dry_dedup_log(msg):
        # evita spamar "faria REGISTRO" a cada tick enquanto o alvo não muda
        if '[DRY] faria REGISTRO' in msg:
            tid = msg
            if tid == last_dry[0]:
                return
            last_dry[0] = tid
        else:
            last_dry[0] = None
        log(msg)

    log('[GRADE] runner no ar (%s) — grade=%s interval=%ss.'
        % ('ARMADO' if armed else 'DRY', store_path, interval))
    while not stop.is_set():
        try:
            _tick()
        except Exception as e:
            log('[GRADE] tick falhou (%s) -> sigo de pé.' % e)
        if stop.is_set():
            break
        try:
            sleep_fn(interval)
        except Exception:
            time.sleep(interval)
    log('[GRADE] runner parado.')


# --------------------------------------------------------------------------- #
# TRANSIÇÃO FINAL — marcar FINALIZADO quando um torneio da grade termina/busta.  #
# --------------------------------------------------------------------------- #
def finalize_tournament(store_path, tid, *, log=None, save=True):
    """Marca o torneio `tid` da grade como FINALIZADO (terminal) e grava. PURO quanto a
    relógio; só I/O do JSON. Devolve True se marcou, False se o id não existe."""
    log = log or (lambda *a, **k: None)
    store = GradeStore.load(store_path)
    out = store.mark(tid, FINALIZADO)
    if out is None:
        log('[GRADE] FINALIZADO ignorado: id %r não está na grade.' % tid)
        return False
    if save:
        store.save()
    log('[GRADE] torneio %r marcado FINALIZADO.' % tid)
    return True


def make_bust_finalizer(store_path, *, resolve_id=None, log=None):
    """Fábrica do callback de FIM DE TORNEIO, compatível com o `on_bust(column, tile)` do
    `suprema_bust.bust_watch` (e análogos). Quando o vigia detecta o bust, resolve QUAL
    torneio da grade é (via `resolve_id`) e marca FINALIZADO.

    `resolve_id(column, tile) -> tid|None` é a PRIMITIVA VIVA de atribuição (ligar um tile
    que bustou ao id da grade). Ela depende do binding mesa<->grade, que ainda NÃO está
    capturado/validado -> default None: nesse caso o callback só LOGA que viu um bust mas
    não soube atribuí-lo (honesto; nunca marca o torneio errado)."""
    log = log or (lambda *a, **k: None)

    def on_bust(column=None, tile=None, **_):
        try:
            tid = resolve_id(column=column, tile=tile) if resolve_id is not None else None
        except Exception as e:
            log('[GRADE] resolve_id falhou no bust (%s).' % e)
            tid = None
        if not tid:
            log('[GRADE] bust detectado (coluna %s) porém SEM atribuição à grade '
                '(resolve_id pendente) — não marco FINALIZADO.' % column)
            return None
        finalize_tournament(store_path, tid, log=log)
        return tid

    return on_bust


# --------------------------------------------------------------------------- #
# RESOLVE_ID — casa a IDENTIDADE que o bust JÁ produz com um item da grade.      #
# --------------------------------------------------------------------------- #
# O bust JÁ produz uma identidade: a MESMA linha de *_results (sala/torneio/dia) que o
# recorder grava. `make_grade_resolver` devolve um resolve_id(**_) compatível com
# make_bust_finalizer que, a partir dessa identidade FIXA (fechada na fábrica = o torneio
# que ESTE agente opera), acha o `id` INTERNO do item da grade a finalizar. NÃO usa
# column/tile (índice de tela / imagem não dizem QUAL torneio é). Fail-safe no espírito do
# club_grid.match_club: >1 candidato equivalente = AMBÍGUO -> None (NÃO finaliza, só loga);
# nenhum -> None. NUNCA chuta entre torneios parecidos.
def _gnorm(s):
    """Forma canônica p/ comparar nome/plataforma: só alfanumérico, minúsculo. '' se vazio.
    Mesma convenção do suprema_results._norm (precedente de casamento por nome na grade)."""
    return ''.join(ch for ch in str(s or '').lower() if ch.isalnum())


def match_grade_row(rows, *, platform=None, name=None, tournament_id=None, date=None):
    """PURA/testável: acha o item da grade cuja identidade (sala/torneio/dia) casa com a do
    bust. Devolve dict(id, ambiguous, reason) à la club_grid.match_club — NUNCA chuta entre
    torneios parecidos.

    Escopo (sala+dia): só são candidatos os itens do mesmo `date` (dia) e da mesma `platform`
    (sala) — a comparação de plataforma só EXCLUI quando AMBOS os lados têm o campo e diferem.
    Torneio: `tournament_id` EXATO (quando não-vazio dos dois lados) tem prioridade; senão o
    NOME normalizado — igual e, por fim, substring (MESMO critério do suprema_results.
    buyin_from_grade, que já casa a grade por nome). Em cada etapa: exatamente 1 -> casa;
    >1 equivalentes -> ambiguous=True, id=None; a próxima etapa só roda se a anterior deu 0."""
    pf, nn, tid = _gnorm(platform), _gnorm(name), _gnorm(tournament_id)
    cand = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        if date and r.get('date') and str(r.get('date')) != str(date):
            continue
        rpf = _gnorm(r.get('platform'))
        if pf and rpf and rpf != pf:
            continue
        cand.append(r)
    if not cand:
        return dict(id=None, ambiguous=False, reason='SEM_CANDIDATOS')
    if tid:
        byid = [r for r in cand if _gnorm(r.get('tournament_id')) == tid]
        if len(byid) == 1:
            return dict(id=byid[0].get('id'), ambiguous=False, reason='TOURNAMENT_ID')
        if len(byid) > 1:
            return dict(id=None, ambiguous=True, reason='TOURNAMENT_ID_AMBIGUO')
    if nn:
        exact = [r for r in cand if _gnorm(r.get('name')) == nn]
        if len(exact) == 1:
            return dict(id=exact[0].get('id'), ambiguous=False, reason='NOME_EXATO')
        if len(exact) > 1:
            return dict(id=None, ambiguous=True, reason='NOME_AMBIGUO')
        sub = [r for r in cand
               if _gnorm(r.get('name')) and (nn in _gnorm(r.get('name'))
                                             or _gnorm(r.get('name')) in nn)]
        if len(sub) == 1:
            return dict(id=sub[0].get('id'), ambiguous=False, reason='NOME_SUBSTRING')
        if len(sub) > 1:
            return dict(id=None, ambiguous=True, reason='NOME_SUBSTRING_AMBIGUO')
    return dict(id=None, ambiguous=False, reason='NAO_ENCONTRADO')


def make_grade_resolver(store_path, *, platform=None, name=None, tournament_id=None,
                        date=None, log=None):
    """Fábrica do `resolve_id` p/ make_bust_finalizer. Lê a grade do disco A CADA bust (pega o
    estado corrente — mesma `store_path`/grade.json do runner) e casa a IDENTIDADE FIXA deste
    agente (sala/torneio/dia) com um item, via match_grade_row (fail-safe club_grid). Devolve
    o `id` INTERNO da grade, ou None (ambíguo / sem match -> só LOGA, NÃO finaliza). Ignora
    column/tile de propósito: a identidade não vem da tela, vem do torneio que o agente opera."""
    log = log or (lambda *a, **k: None)

    def resolve_id(column=None, tile=None, **_):
        try:
            store = GradeStore.load(store_path)
            rows = store.list(date) if date else store.list()
        except Exception as e:
            log('[GRADE] resolver: falha ao ler a grade (%s) -> NÃO finalizo.' % e)
            return None
        m = match_grade_row(rows, platform=platform, name=name,
                            tournament_id=tournament_id, date=date)
        ident = 'sala=%s torneio=%s/%s dia=%s' % (platform, name, tournament_id, date)
        if m.get('ambiguous'):
            log('[GRADE] bust AMBÍGUO na grade (%s; %s) -> NÃO finalizo (fail-safe).'
                % (m.get('reason'), ident))
            return None
        if not m.get('id'):
            log('[GRADE] bust SEM item casável na grade (%s; %s) -> não finalizo.'
                % (m.get('reason'), ident))
            return None
        return m['id']

    return resolve_id


def finalize_on_bust_gated(finalize, control, *, column=None, tile=None):
    """Composição GATE+FINALIZE do suprema_agente._on_bust, EXTRAÍDA p/ ser testável offline
    (sem Frida/janela). Chama `finalize(column, tile)` (ex.: o callback de make_bust_finalizer)
    SOMENTE atrás do gate de execução — `control.execution_allowed()`; `control` None = sem gate
    (finaliza). É o MESMO gate do clique SAIR: em DRY/pausado NÃO muta a grade. Best-effort:
    QUALQUER exceção — na avaliação do gate OU no finalizador — é ENGOLIDA (nunca derruba o vigia
    de bust nem impede o SAIR), exatamente como o bloco inline que substitui. Devolve o retorno de
    `finalize` quando ele é chamado; senão None (retorno descartado pelo chamador — sem efeito)."""
    try:
        if control is None or control.execution_allowed():
            return finalize(column=column, tile=tile)
    except Exception:
        pass
    return None


# --------------------------------------------------------------------------- #
# REGISTRAR REAL — compõe a maquinária existente, gated e HONESTO.              #
# --------------------------------------------------------------------------- #
class PlatformRegistrar:
    """Registrar REAL por plataforma — um dispatcher gated. Cada plataforma pluga uma
    primitiva viva `entry(alvo)->dict` (ex.: `make_pppoker_entry`). Enquanto a primitiva
    não está ligada, devolve FALHA honesta (SEM_EXECUTOR) — nunca clica, nunca mente.

    Gate FINAL na borda: re-checa `execution_allowed()` imediatamente antes de delegar
    (pausa é instantânea e sempre vence)."""

    def __init__(self, *, bot_control=None, entries=None, log=None):
        self._control = bot_control
        self._entries = {str(k).strip().lower(): v for k, v in dict(entries or {}).items()}
        self._log = log or (lambda *a, **k: None)

    def __call__(self, alvo):
        if not _gate_open(self._control):
            return {'outcome': FALHA,
                    'reason': 'GATE_FECHADO: não-RUNNING/pausado — não clica'}
        plat = (alvo.get('platform') or '').strip().lower()
        entry = self._entries.get(plat)
        if entry is None:
            return {'outcome': FALHA,
                    'reason': 'SEM_EXECUTOR: inscrição da plataforma %r ainda não '
                              'ligada/validada ao vivo (pendente de captura)' % plat}
        try:
            return entry(alvo) or {'outcome': FALHA, 'reason': 'entry sem retorno'}
        except Exception as e:
            return {'outcome': FALHA, 'reason': 'erro no entry %r: %s' % (plat, e)}


# --------------------------------------------------------------------------- #
# PARAMS PROVIDER PPPoker — monta os params VIVOS que o registrar_armado exige.  #
# --------------------------------------------------------------------------- #
# Moeda play-money do PPPoker: NÃO é inventada por torneio — é um default FIXO e
# documentado (fichas), overridável por alvo['currency'] ou pela fábrica. O registrar
# exige --currency explícito; esta é a única "moeda confirmada" do ambiente play money.
PPPOKER_PLAY_CURRENCY = 'FICHA'


def _default_find_pppoker_lobby_hwnd():
    """HWND vivo da janela de LOBBY do PPPoker: a 1ª janela PPPoker (MESMA convenção do
    `pppoker_agente`/`iniciar_pppoker` -> discover_pppoker()['windows'][0]). Devolve None
    quando não há janela viva. Import TARDIO (win32/ctypes via table_discovery) p/ não
    pesar nos testes offline — por isso o localizador é SEMPRE injetável."""
    try:
        from table_discovery.pppoker import discover_pppoker
        wins = discover_pppoker().get('windows', [])
        return int(wins[0]['hwnd']) if wins else None
    except Exception:
        return None


def _finite_nonneg(v):
    """float finito e >= 0, ou None (inválido/ausente). Um financeiro inválido NUNCA vira
    0 (igual à política: campo em branco = BLOQUEADO, nunca zero)."""
    import math as _m
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if _m.isfinite(v) and v >= 0 else None


def make_pppoker_params_provider(*, bankroll_bi, daily_budget, max_entry,
                                 currency=PPPOKER_PLAY_CURRENCY, club=None,
                                 max_simultaneous=4, find_lobby_hwnd=None, log=None):
    """Fábrica do `params_provider(alvo)->dict|None` que `make_pppoker_entry` consome.

    Monta, NO MOMENTO DO ACIONAMENTO, os parâmetros VIVOS que `registrar_armado.py` exige
    a partir do ALVO da grade + da POLÍTICA (perfil do Eduardo; POLITICA_SELECAO_E_BANKROLL.md,
    ~100-200 BI, moderado). DE ONDE VEM CADA PARAM:

      - hwnd ........... localizador de janela VIVO (`find_lobby_hwnd`, default = 1ª janela
                         PPPoker, mesma convenção do pppoker_agente). É o dado ESSENCIAL:
                         SEM janela viva -> None (registrar vira NAO_ENCONTRADO honesto;
                         NUNCA clica às cegas).
      - authorized_cost  do ALVO: buyin + fee (custo da entrada daquele torneio). Sem buyin
                         conhecido -> None (não se autoriza custo às cegas).
      - max_entry ...... teto por inscrição (POLÍTICA §2.2). Fornecido pelo operador (currency).
      - budget ......... orçamento diário de inscrição (POLÍTICA §3.1). Fornecido pelo operador.
      - bankroll ....... banca em BUY-INS (POLÍTICA §2.1; mínimo por formato). Fornecido pelo
                         operador (perfil 100-200 BI).
      - currency ....... moeda EXPLÍCITA (nunca inventada por torneio): default play-money
                         PPPoker, overridável por alvo['currency'].
      - club ........... do ALVO (rótulo p/ registro; NÃO restringe — seleção = grade).

    Devolve None (e LOGA o motivo) sempre que falta dado ESSENCIAL — janela de lobby viva,
    buyin do alvo, ou QUALQUER financeiro da política em branco/ inválido. None -> o
    `make_pppoker_entry` devolve NAO_ENCONTRADO e NÃO dispara o subprocess: o registrar
    fica HONESTO e NUNCA clica. Puro quanto a I/O exceto a chamada ao localizador (injetável)."""
    log = log or (lambda *a, **k: None)
    locate = find_lobby_hwnd or _default_find_pppoker_lobby_hwnd

    def provider(alvo):
        alvo = alvo or {}
        # 1) FINANCEIRO da política — em branco/inválido = BLOQUEADO (não inventa número).
        bk = _finite_nonneg(bankroll_bi)
        bg = _finite_nonneg(daily_budget)
        me = _finite_nonneg(max_entry)
        if bk is None or bg is None or me is None:
            log('[GRADE][params] financeiro da política incompleto/ inválido '
                '(bankroll=%r budget=%r max_entry=%r) -> sem params (NÃO clica).'
                % (bankroll_bi, daily_budget, max_entry))
            return None
        # 2) CUSTO AUTORIZADO do alvo (buyin + fee). Sem buyin conhecido -> não autoriza.
        buyin = _finite_nonneg(alvo.get('buyin'))
        if buyin is None:
            log('[GRADE][params] alvo %r sem buyin conhecido -> sem params (NÃO clica).'
                % (alvo.get('name') or '?'))
            return None
        fee = _finite_nonneg(alvo.get('fee')) or 0.0
        authorized_cost = buyin + fee
        # 3) JANELA DE LOBBY VIVA — essencial; sem ela, nada de clique.
        try:
            hwnd = locate()
        except Exception as e:
            log('[GRADE][params] localizador de janela falhou (%s) -> sem params.' % e)
            hwnd = None
        if not hwnd:
            log('[GRADE][params] sem janela de lobby PPPoker viva -> sem params (NÃO clica).')
            return None
        return dict(hwnd=hwnd, currency=(alvo.get('currency') or currency),
                    max_entry=me, budget=bg, bankroll=bk,
                    authorized_cost=authorized_cost,
                    club=(alvo.get('club') or club),
                    max_simultaneous=max_simultaneous)

    return provider


# --------------------------------------------------------------------------- #
# SUPREMA — MESMO registrar_armado (OCR), apontado para a JANELA da Suprema.     #
# --------------------------------------------------------------------------- #
# ATENÇÃO (Eduardo 26/11): o registrar_armado foi TUNADO no lobby do PPPoker. A
# Suprema é client Cocos — os detectores OCR (cartão do torneio / botão verde
# "Registrar" / "Entrar" / "Informações do jogo") PODEM precisar de ajuste. O
# cabeamento reusa tudo; o que se valida AO VIVO é se o OCR acha os alvos no lobby
# da Suprema (se não achar -> NAO_ENCONTRADO honesto, nunca clica errado).
SUPREMA_PLAY_CURRENCY = 'FICHA'


def _default_find_suprema_hwnd():
    """HWND vivo da janela da Suprema (lobby e mesa = a MESMA janela do client). Reusa
    suprema_operar.find_suprema_hwnd (mesma convenção do suprema_agente). Import tardio;
    SEMPRE injetável p/ teste."""
    try:
        from suprema_operar import find_suprema_hwnd
        return find_suprema_hwnd("SupremaPoker.exe")
    except Exception:
        return None


def make_suprema_params_provider(*, bankroll_bi, daily_budget, max_entry,
                                 currency=SUPREMA_PLAY_CURRENCY, club=None,
                                 max_simultaneous=4, find_lobby_hwnd=None, log=None):
    """params_provider da SUPREMA: IDÊNTICO ao do PPPoker (mesmos gates de financeiro/buyin),
    mas a janela vem de `find_suprema_hwnd` (a janela do client Suprema, que mostra lobby ou
    mesa). Devolve None quando falta janela viva/buyin/financeiro (NÃO clica às cegas)."""
    return make_pppoker_params_provider(
        bankroll_bi=bankroll_bi, daily_budget=daily_budget, max_entry=max_entry,
        currency=currency, club=club, max_simultaneous=max_simultaneous,
        find_lobby_hwnd=(find_lobby_hwnd or _default_find_suprema_hwnd), log=log)


def make_pppoker_entry(params_provider, *, spawn=None, arm=True, log=None, label='PPPoker'):
    """Primitiva de inscrição PPPoker: COMPÕE `registrar_armado.py` (clube->cartão->
    Registrar->Entrar, mesmo BotControl/CursorController). NÃO reimplementa nada.

    `params_provider(alvo) -> dict|None` fornece os parâmetros VIVOS que a grade não tem
    (hwnd da janela, currency, max_entry, budget, bankroll, authorized_cost). None -> não
    dá p/ inscrever agora (NAO_ENCONTRADO honesto). `spawn(cmd) -> proc` injetável (default
    subprocess); o mapeamento do código de saída do registrar_armado:
        rc 0 -> EM_EXECUCAO (inscrito/Entrar confirmado)
        rc 1 -> NAO_ENCONTRADO (alvo não achado / bloqueado por política)
        rc 2 -> FALHA (clique enviado mas inscrição NÃO confirmada — verificar no cliente)
    (ESTE mapeamento e o fluxo real são EXATAMENTE o ponto a validar ao vivo.)"""
    log = log or (lambda *a, **k: None)

    def _spawn(cmd):
        if spawn is not None:
            return spawn(cmd)
        import subprocess
        return subprocess.Popen(cmd, cwd=os.path.dirname(os.path.abspath(__file__)))

    def entry(alvo):
        params = params_provider(alvo) if callable(params_provider) else params_provider
        if not params:
            return {'outcome': NAO_ENCONTRADO,
                    'reason': 'sem params vivos (hwnd/moeda/orçamento) p/ inscrever agora'}
        target = alvo.get('name') or ''
        # TIME CHIP: a FASE decide o modo do registrar_armado e como o rc 0 é interpretado.
        #   'register' -> --register-only (pega o bônus; NÃO abre mesa)  rc0 = REGISTRADO
        #   'enter'    -> --enter-only    (abre a mesa do já inscrito)   rc0 = EM_EXECUCAO
        #   'full'/None-> fluxo completo (registrar->Entrar)             rc0 = EM_EXECUCAO
        phase = (alvo.get('_phase') or 'full')
        import sys
        cmd = [sys.executable, 'registrar_armado.py',
               '--hwnd', str(params['hwnd']),
               '--currency', str(params['currency']),
               '--max-entry', str(params.get('max_entry', params.get('authorized_cost', 0))),
               '--budget', str(params['budget']),
               '--bankroll', str(params['bankroll']),
               '--target', target,
               '--authorized-cost', str(params.get('authorized_cost',
                                                    alvo.get('buyin', 0))),
               '--no-hotkeys']
        if phase == 'register':
            cmd.append('--register-only')
        elif phase == 'enter':
            cmd.append('--enter-only')
        if alvo.get('club') or params.get('club'):
            cmd += ['--club', str(alvo.get('club') or params.get('club'))]
        if arm:
            cmd.append('--arm')
        log('[GRADE][%s][%s] registrar_armado: %s' % (label, phase, ' '.join(cmd)))
        proc = _spawn(cmd)
        rc = proc.wait() if hasattr(proc, 'wait') else proc
        rc = int(rc) if rc is not None else 2
        ok0 = REGISTRADO if phase == 'register' else EM_EXECUCAO
        status = {0: ok0, 1: NAO_ENCONTRADO}.get(rc, FALHA)
        reason = {
            'register': {0: 'registro antecipado OK (time chip)', 1: 'alvo não encontrado / bloqueado',
                         2: 'clique enviado, registro NÃO confirmado — verificar'},
            'enter': {0: 'entrou na mesa (torneio já inscrito)', 1: 'alvo não encontrado',
                      2: 'Entrar NÃO confirmado — verificar'},
            'full': {0: 'inscrito (Entrar confirmado)', 1: 'alvo não encontrado / bloqueado',
                     2: 'clique enviado, inscrição NÃO confirmada — verificar'},
        }.get(phase, {}).get(rc, 'rc=%s' % rc)
        return {'outcome': status, 'reason': reason, 'rc': rc}

    return entry


def default_registrar(bot_control=None, *, log=None):
    """Registrar de produção SEGURO: dispatcher SEM primitivas vivas ligadas. Em ARMADO,
    devolve FALHA honesta (SEM_EXECUTOR) até o Eduardo plugar `make_pppoker_entry`/etc. e
    validar ao vivo. Garante que o runner NUNCA clica por conta própria."""
    return PlatformRegistrar(bot_control=bot_control, entries={}, log=log)
