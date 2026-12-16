"""TELEMETRIA DA GRADE (F5, Eduardo 16/12): registra os EVENTOS de execução da grade num log
append-only `grade_events.jsonl` e AGREGA por dia/semana/mês pelo modelo da spec §6b.

Separação clara de fontes (Regra 9): este módulo mede SÓ o lado PLANEJAMENTO/EXECUÇÃO da grade
(registros antecipados, entradas, falhas, séries, buy-in comprometido). O RESULTADO financeiro
(lucro/ROI) vive no `session_summary` do tracker (`logs/metrics/torneios_suprema.jsonl`) e NÃO é
duplicado aqui — `TRACKER_SOURCE` apenas o REFERENCIA para quem for cruzar.

Camadas:
  - PURO: `make_event`, `bucket_key`, `aggregate` (sem I/O, sem relógio salvo o `now` injetado).
  - I/O : `record_event` (append atômico-por-linha), `load_events` (tolerante).

Nada aqui clica, decide ou arma. É só observação."""
from __future__ import annotations

import datetime
import json
import os
import time

DEFAULT_EVENTS_PATH = os.path.join('logs', 'grade_events.jsonl')

# Onde mora o RESULTADO financeiro (tracker) — referência, não duplicação.
TRACKER_SOURCE = os.path.join('logs', 'metrics', 'torneios_suprema.jsonl')

# Status que contam como "compromisso firmado" (inscrição garantida / em mesa).
_COMMITTED = frozenset({'REGISTRADO', 'EM_EXECUCAO'})


def _num(x, default=0.0):
    try:
        v = float(x)
        return v if v == v else default
    except (TypeError, ValueError):
        return default


def make_event(kind, *, alvo=None, phase=None, status=None, reason=None, now=None):
    """Monta o dict de UM evento da grade (PURO; `now` injetável). `alvo` é o torneio da grade
    (dict); copiamos só o essencial p/ métrica (não vaza o objeto inteiro). ts epoch + iso + date."""
    now = time.time() if now is None else now
    try:
        dt = datetime.datetime.fromtimestamp(now)
        iso = dt.strftime('%Y-%m-%dT%H:%M:%S')
    except (ValueError, OverflowError, OSError):
        dt = None
        iso = ''
    a = alvo or {}
    date = str(a.get('date') or (dt.strftime('%Y-%m-%d') if dt else ''))
    return {
        'ts': float(now),
        'iso': iso,
        'date': date,
        'kind': str(kind or ''),            # 'normal' | 'time_chip'
        'phase': str(phase or ''),          # 'full' | 'register' | 'enter'
        'status': str(status or ''),        # EM_EXECUCAO | REGISTRADO | NAO_ENCONTRADO | FALHA
        'reason': str(reason or ''),
        'tid': str(a.get('id') or ''),
        'name': str(a.get('name') or ''),
        'platform': str(a.get('platform') or ''),
        'buyin': _num(a.get('buyin')),
        'fee': _num(a.get('fee')),
        'serie': bool(a.get('serie', False)),
    }


def record_event(path, kind, *, alvo=None, phase=None, status=None, reason=None, now=None):
    """Grava UM evento (append de 1 linha JSON) em `path`. Cria o diretório. Best-effort: devolve o
    evento gravado ou None (nunca levanta — telemetria jamais derruba o runner)."""
    try:
        ev = make_event(kind, alvo=alvo, phase=phase, status=status, reason=reason, now=now)
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(ev, ensure_ascii=False) + '\n')
        return ev
    except Exception:
        return None


def load_events(path):
    """Lê o jsonl (tolerante: arquivo ausente -> []; linha corrompida é pulada). Lista de dicts."""
    rows = []
    try:
        with open(path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if isinstance(obj, dict):
                    rows.append(obj)
    except (FileNotFoundError, OSError):
        return []
    return rows


def bucket_key(ev, period):
    """Chave do balde temporal do evento: 'day' -> 'YYYY-MM-DD'; 'week' -> 'YYYY-Www' (ISO);
    'month' -> 'YYYY-MM'. Usa o campo `date`; cai p/ a data do `iso`/`ts`. '' se indecifrável. PURO."""
    date = str((ev or {}).get('date') or '')
    if not date:
        iso = str((ev or {}).get('iso') or '')
        date = iso[:10] if iso else ''
    if not date:
        try:
            date = datetime.datetime.fromtimestamp(float(ev.get('ts'))).strftime('%Y-%m-%d')
        except (TypeError, ValueError, OverflowError, OSError):
            return ''
    try:
        d = datetime.date.fromisoformat(date)
    except (ValueError, TypeError):
        return ''
    if period == 'day':
        return d.isoformat()
    if period == 'week':
        y, w, _ = d.isocalendar()
        return '%04d-W%02d' % (y, w)
    if period == 'month':
        return '%04d-%02d' % (d.year, d.month)
    return d.isoformat()


def _blank_bucket():
    return {'registros': 0, 'entradas': 0, 'registros_full': 0,
            'falhas': 0, 'nao_encontrados': 0, 'series': 0,
            'buyin_comprometido': 0.0, 'total': 0}


def _classify(ev, acc):
    """Soma UM evento no acumulador `acc` (dict do balde). PURO."""
    st = str(ev.get('status') or '').upper()
    phase = str(ev.get('phase') or '').lower()
    acc['total'] += 1
    if st == 'REGISTRADO':
        acc['registros'] += 1
    elif st == 'EM_EXECUCAO':
        acc['entradas' if phase == 'enter' else 'registros_full'] += 1
    elif st == 'NAO_ENCONTRADO':
        acc['nao_encontrados'] += 1
    elif st == 'FALHA':
        acc['falhas'] += 1
    if ev.get('serie'):
        acc['series'] += 1
    if st in _COMMITTED:
        acc['buyin_comprometido'] = round(acc['buyin_comprometido']
                                          + _num(ev.get('buyin')) + _num(ev.get('fee')), 2)


def aggregate(events, period='day'):
    """Agrega os eventos em baldes do `period` ('day'|'week'|'month'). Devolve
    {bucket_key: {contadores do modelo §6b}}, ordenável pela chave. PURO.

    Contadores: registros (antecipados), entradas (time chip), registros_full (via normal direto),
    falhas, nao_encontrados, series, buyin_comprometido (só do que firmou), total."""
    out = {}
    for ev in (events or []):
        if not isinstance(ev, dict):
            continue
        k = bucket_key(ev, period)
        if not k:
            continue
        _classify(ev, out.setdefault(k, _blank_bucket()))
    return out


def metrics(path=DEFAULT_EVENTS_PATH):
    """Carrega o log e devolve as três agregações + a referência ao tracker (sem duplicar a fonte).
    Tolerante: arquivo ausente -> baldes vazios. Pronto p/ o cockpit servir no endpoint da Grade."""
    evs = load_events(path)
    return {
        'day': aggregate(evs, 'day'),
        'week': aggregate(evs, 'week'),
        'month': aggregate(evs, 'month'),
        'n_events': len(evs),
        'tracker_source': TRACKER_SOURCE,   # onde está lucro/ROI (referência; NÃO duplicado aqui)
    }
