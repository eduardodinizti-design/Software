"""MODELO DE DADOS da GRADE/AGENDA do Henrique (planejador operacional).

É o estado persistente que o gestor edita (janela de operação + torneios do dia) e
que o cérebro/agentes consultam para saber "que torneio entrar AGORA". Complementa,
sem duplicar, os módulos puros já existentes:

  - grind_planner.GrindPlanner  -> DECISÃO de inscrição/parada (puro, sem I/O).
  - grade_do_dia.load_grade     -> loader/validador fail-safe da grade estática.

Aqui mora o CICLO DE VIDA de cada torneio ao longo do dia (PROGRAMADO -> AGUARDANDO
-> PROXIMO -> INICIANDO -> EM_EXECUCAO -> FINALIZADO) e os overrides manuais do
gestor (CANCELADO/FALHA/IGNORADO). Reusa `hhmm_to_min` do grind_planner — a mesma
convenção de tempo (minutos desde a meia-noite) dos demais módulos.

METODOLOGIA PREVENTIVA: núcleo PURO/testável (o relógio `now` é SEMPRE injetado,
nunca lido de datetime.now() aqui dentro), persistência JSON atômica e tolerante.
`compute_states` não inventa nem sobrescreve decisão do gestor: respeita override
manual e estados terminais.
"""
import datetime
import json
import os
import re
import tempfile
import uuid

from grind_planner import hhmm_to_min

# --- Estados do ciclo de vida (constantes; a API/HTML consomem estes nomes) ------
PROGRAMADO = 'PROGRAMADO'        # cadastrado; janela de operação ainda não abriu
AGUARDANDO = 'AGUARDANDO'        # operando, mas o início ainda está distante
PROXIMO = 'PROXIMO'              # faltam <= PROXIMO_LEAD_MIN para o início
INICIANDO = 'INICIANDO'          # na janela do horário de início (hora de ACIONAR)
EM_EXECUCAO = 'EM_EXECUCAO'      # início já passou e não foi marcado terminal
# --- TIME CHIP (Eduardo 02/12): registro ANTECIPADO p/ pegar o bônus de fichas. O torneio
# marcado `time_chip` é REGISTRADO antes do início (sem abrir mesa) e, só na hora de entrar,
# ENTRA na mesa em andamento. Dois estados novos capturam esse ciclo decoplado:
REGISTRADO = 'REGISTRADO'        # inscrito ANTECIPADO (time chip); mesa ainda não aberta, aguarda a hora de entrar
AGUARDA_MESA = 'AGUARDA_MESA'    # hora de entrar chegou, mas as 4 telas estão cheias -> espera cair uma (transiente)
FINALIZADO = 'FINALIZADO'        # terminou (terminal)
CANCELADO = 'CANCELADO'          # cancelado pelo gestor (terminal / override)
NAO_ENCONTRADO = 'NAO_ENCONTRADO'  # runner não achou o torneio no lobby
FALHA = 'FALHA'                  # falha de execução (terminal / override)
IGNORADO = 'IGNORADO'            # gestor mandou pular (override)

STATUSES = (PROGRAMADO, AGUARDANDO, PROXIMO, INICIANDO, EM_EXECUCAO, REGISTRADO, AGUARDA_MESA,
            FINALIZADO, CANCELADO, NAO_ENCONTRADO, FALHA, IGNORADO)

# Estados que compute_states NUNCA reescreve (terminou de fato).
_TERMINAL = frozenset({FINALIZADO, CANCELADO, FALHA})
# Estados de PROGRESSO do runner que compute_states PRESERVA (não volta p/ PROXIMO/INICIANDO):
# uma vez REGISTRADO antecipado, só o runner avança (AGUARDA_MESA/EM_EXECUCAO) — a regra de
# tempo não "desfaz" o registro.
_RUNNER_HELD = frozenset({REGISTRADO, AGUARDA_MESA})

# --- Limiares de tempo de compute_states (documentados como constantes) ----------
PROXIMO_LEAD_MIN = 15    # dentro de <=15min do início -> PROXIMO
INICIANDO_SPAN_MIN = 3   # de 0 a 3min DEPOIS do horário -> INICIANDO (hora de clicar)

# --- TIME CHIP: defaults (editáveis por torneio no painel) ------------------------
DEFAULT_REG_LEAD_MIN = 15    # registra o time-chip 15min ANTES do início (lead fixo; editável)
DEFAULT_ENTRY_DELAY_MIN = 5  # sem horário de entrada definido -> entra 5min APÓS o início (regra do Eduardo)
MAX_TABLES = 4               # teto de telas simultâneas; cheio -> aguarda cair uma p/ entrar no inscrito

DEFAULT_PATH = 'logs/grade.json'

# --- MODELOS reutilizáveis: recorrência (Eduardo 03/12) ---------------------------
# Um MODELO guarda a estrutura fixa de um torneio (nome/buy-in/horário/…); a cada dia vira uma
# OCORRÊNCIA nova (id próprio, tournament_id vazio — o id da Suprema muda). `recur` diz em que dias.
RECUR_CHOICES = ('daily', 'weekdays', 'weekend', 'none')  # ou lista de weekdays (0=seg..6=dom)


def _norm_recur(v):
    """Normaliza a recorrência: um de RECUR_CHOICES, OU lista de weekdays 0..6. Inválido -> 'none'. PURO."""
    if isinstance(v, (list, tuple)):
        out = sorted({int(x) for x in v
                      if isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= int(x) <= 6})
        return out or 'none'
    s = str(v if v is not None else 'none').lower()
    return s if s in RECUR_CHOICES else 'none'


def recur_due(recur, date):
    """True se um modelo com recorrência `recur` deve existir no dia `date` ('YYYY-MM-DD'). PURO.
    weekday: 0=segunda..6=domingo (datetime.date.weekday). 'none'/'once' nunca materializa sozinho."""
    recur = _norm_recur(recur)
    if recur == 'none':
        return False
    try:
        wd = datetime.date.fromisoformat(str(date)).weekday()
    except (ValueError, TypeError):
        return False
    if recur == 'daily':
        return True
    if recur == 'weekdays':
        return wd < 5
    if recur == 'weekend':
        return wd >= 5
    if isinstance(recur, list):
        return wd in recur
    return False


def _to_minutes(now):
    """`now` injetado -> minutos desde a meia-noite. Aceita datetime/time, 'HH:MM'
    ou int/float (já em minutos). Devolve None se não der para interpretar."""
    if isinstance(now, bool):
        return None
    if isinstance(now, (datetime.datetime, datetime.time)):
        return now.hour * 60 + now.minute
    if isinstance(now, (int, float)):
        return int(now)
    if isinstance(now, str):
        return hhmm_to_min(now)
    return None


def _fmt_min(m):
    """Minutos desde a meia-noite -> 'HH:MM' (clampa no mesmo dia 00:00..23:59). None -> None."""
    if m is None:
        return None
    m = max(0, min(23 * 60 + 59, int(m)))
    return '%02d:%02d' % (m // 60, m % 60)


def _num(x, default=0.0):
    try:
        v = float(x)
        return v if v == v else default   # NaN -> default
    except (TypeError, ValueError):
        return default


def _intnum(x, default=0):
    try:
        return int(x)
    except (TypeError, ValueError):
        try:
            return int(float(x))
        except (TypeError, ValueError):
            return default


def reg_eta_min(t):
    """TIME CHIP — minutos do REGISTRO ANTECIPADO: início(`time`) - `reg_lead_min` (clamp >=0).
    None se o torneio não tem horário de início. PURO."""
    start = _to_minutes(t.get('time'))
    if start is None:
        return None
    lead = _intnum(t.get('reg_lead_min'), DEFAULT_REG_LEAD_MIN)
    return max(0, start - max(0, lead))


def entry_eta_min(t):
    """TIME CHIP — minutos da ENTRADA na mesa: `entry_time` explícito (definido no painel) se houver;
    senão início + DEFAULT_ENTRY_DELAY_MIN (regra do Eduardo: 5min após o início). None se sem início
    e sem entry_time. PURO."""
    et = _to_minutes(t.get('entry_time'))
    if et is not None:
        return et
    start = _to_minutes(t.get('time'))
    if start is None:
        return None
    return start + DEFAULT_ENTRY_DELAY_MIN


# --- F20 Passo 2: casar o torneio JOGADO (registro de bust) com a grade REAL ------
# O agente de DECISÃO nasce com um nome/id SINTÉTICO ('suprema_c<conta>_<data>', de
# iniciar_suprema_duo). O registro de fim-de-torneio precisa do nome/id REAIS p/ o painel e
# p/ qualquer casamento com prêmio. A chave honesta disponível no registro é o HORÁRIO
# (largada do agente ~ início do torneio), desempatado pelo TIPO (classe pko/regular, lida
# do stream vivo no bust) e, quando sabido, pelo BUY-IN. NUNCA chuta: sem candidato na
# tolerância, ou empate indivisível entre torneios distintos, devolve None — o chamador
# mantém o sintético e o painel marca `needs_confirm`. PURO (sem rede/relógio/IO).
MATCH_TOL_MIN = 30   # distância máxima (min) entre a largada e o início agendado p/ casar


def _type_class(t):
    """Classe GROSSEIRA do tipo p/ casar grade ('PKO'/'Mystery'/...) x stream ('bounty
    hunter', 'knockout', ...): 'pko' se houver sinal de bounty/ko/mystery, senão 'regular'.
    '' / None -> None (sem sinal; o chamador trata como 'sem preferência'). PURO."""
    s = str(t or '').strip().lower()
    if not s:
        return None
    if ('pko' in s or 'bounty' in s or 'knockout' in s or 'mystery' in s
            or re.search(r'\bko\b', s)):
        return 'pko'
    return 'regular'


def match_played(rows, *, now_min, mtt_type=None, buyin=None, tol_min=MATCH_TOL_MIN):
    """PURA. Casa o torneio jogado com a grade REAL pelo HORÁRIO de início (`time`), próximo
    de `now_min` (minutos da largada do agente). O TIPO (classe pko/regular) e o BUY-IN, quando
    informados, DESEMPATAM (preferência, não filtro — um tipo divergente nunca bloqueia um
    casamento de horário claro). Devolve o dict do torneio casado (name/tournament_id/buyin/type
    reais) ou None quando nada cai na tolerância OU o melhor casamento é um EMPATE indivisível
    entre torneios DISTINTOS (nunca chuta). `rows` já vêm filtrados por data/plataforma."""
    if now_min is None:
        return None
    wanted_cls = _type_class(mtt_type)
    scored = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        start = _to_minutes(r.get('time'))
        if start is None:
            continue
        dist = abs(start - now_min)
        if dist > tol_min:
            continue
        type_pen = 0 if (wanted_cls is None or _type_class(r.get('type')) == wanted_cls) else 1
        if buyin is None:
            buy_pen = 0
        else:
            try:
                buy_pen = 0 if abs(float(r.get('buyin') or 0) - float(buyin)) <= 0.5 else 1
            except (TypeError, ValueError):
                buy_pen = 1
        score = (type_pen, buy_pen, dist)
        scored.append((score, r))
    if not scored:
        return None
    scored.sort(key=lambda x: (x[0], str(x[1].get('tournament_id') or x[1].get('id') or '')))
    best_score = scored[0][0]
    best = [r for sc, r in scored if sc == best_score]
    if len(best) > 1:
        # empate no score: só casa se for o MESMO torneio real; distintos -> ambíguo -> None.
        ids = {(str(r.get('tournament_id') or '').strip() or str(r.get('id') or '')) for r in best}
        if len(ids) > 1:
            return None
    return dict(best[0])


class GradeStore:
    """Estado da grade do dia. Puro quanto ao relógio (`now` sempre injetado)."""

    def __init__(self, tournaments=None, windows=None, path=None, templates=None):
        self._tours = list(tournaments or [])
        self._windows = dict(windows or {})
        self._templates = list(templates or [])   # MODELOS reutilizáveis (recorrência); ver add_template
        self._path = path

    # ------------------------------------------------------------------ I/O
    @classmethod
    def load(cls, path=DEFAULT_PATH):
        """Lê o JSON. Tolerante: arquivo ausente/ilegível/corrompido -> grade VAZIA
        (nunca explode). Guarda o caminho para `save()` sem argumento."""
        tours, windows, templates = [], {}, []
        try:
            with open(path, 'r', encoding='utf-8') as f:
                raw = json.load(f)
        except (FileNotFoundError, OSError, ValueError):
            return cls(tournaments=[], windows={}, path=path)
        if isinstance(raw, dict):
            raw_tours = raw.get('tournaments')
            tours = [dict(t) for t in raw_tours if isinstance(t, dict)] if isinstance(raw_tours, list) else []
            raw_tpl = raw.get('templates')
            templates = [dict(t) for t in raw_tpl if isinstance(t, dict)] if isinstance(raw_tpl, list) else []
            win = raw.get('windows')
            if isinstance(win, dict):
                for d, w in win.items():
                    if isinstance(w, dict):
                        windows[d] = {'start': w.get('start'), 'end': w.get('end')}
        elif isinstance(raw, list):   # compat: lista pura de torneios
            tours = [dict(t) for t in raw if isinstance(t, dict)]
        return cls(tournaments=tours, windows=windows, path=path, templates=templates)

    def save(self, path=None):
        """Grava atômico (tmp + os.replace). Cria o diretório se preciso."""
        path = path or self._path or DEFAULT_PATH
        self._path = path
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        payload = {'windows': self._windows, 'tournaments': self._tours, 'templates': self._templates}
        fd, tmp = tempfile.mkstemp(suffix='.tmp', prefix='grade_', dir=d or None)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        return path

    def to_dict(self):
        """Snapshot serializável (para o servidor devolver ao HTML)."""
        return {'windows': dict(self._windows),
                'tournaments': [dict(t) for t in self._tours],
                'templates': [dict(t) for t in self._templates]}

    # -------------------------------------------------------------- janela
    def get_window(self, date):
        """Janela de operação do dia -> {'start','end'} (None/None se não definida)."""
        w = self._windows.get(date)
        if isinstance(w, dict):
            return {'start': w.get('start'), 'end': w.get('end')}
        return {'start': None, 'end': None}

    def set_window(self, date, start, end):
        """Define a janela de operação (ex.: '08:00'..'18:00') do dia."""
        self._windows[date] = {'start': start, 'end': end}
        return self.get_window(date)

    # ------------------------------------------------------------ CRUD
    def list(self, date=None):
        """Torneios (todos, ou só do `date`), ordenados por horário de início."""
        items = [t for t in self._tours if date is None or t.get('date') == date]
        return sorted((dict(t) for t in items),
                      key=lambda t: (_to_minutes(t.get('time')) if _to_minutes(t.get('time')) is not None else 10 ** 9,
                                     str(t.get('id') or '')))

    def _find(self, id):
        for t in self._tours:
            if t.get('id') == id:
                return t
        return None

    def get(self, id):
        t = self._find(id)
        return dict(t) if t is not None else None

    def add(self, data):
        """Cadastra um torneio. Preenche defaults dos campos documentados e gera `id`
        se ausente. Devolve o id."""
        data = dict(data or {})
        tid = data.get('id')
        if not isinstance(tid, str) or not tid.strip():
            tid = uuid.uuid4().hex[:12]
        else:
            tid = tid.strip()
        while self._find(tid) is not None:   # garante unicidade
            tid = uuid.uuid4().hex[:12]
        t = {
            'id': tid,
            'name': str(data.get('name') or ''),
            'platform': str(data.get('platform') or ''),
            'club': str(data.get('club') or ''),
            'tournament_id': str(data.get('tournament_id') or ''),
            'date': str(data.get('date') or ''),
            'time': str(data.get('time') or ''),
            'reg_time': str(data.get('reg_time') or ''),
            'late_reg': str(data.get('late_reg') or ''),
            'buyin': _num(data.get('buyin')),
            'fee': _num(data.get('fee')),
            'abi': _num(data.get('abi')),
            'type': str(data.get('type') or 'Regular'),
            'stack': _intnum(data.get('stack')),
            'players_est': _intnum(data.get('players_est')),
            'obs': str(data.get('obs') or ''),
            'active': bool(data.get('active', True)),
            'auto_join': bool(data.get('auto_join', True)),
            # TIME CHIP (registro antecipado): quando marcado, registra `reg_lead_min` antes do início
            # (sem abrir mesa) e entra na mesa no `entry_time` (ou início + DEFAULT_ENTRY_DELAY_MIN).
            'time_chip': bool(data.get('time_chip', False)),
            'reg_lead_min': _intnum(data.get('reg_lead_min'), DEFAULT_REG_LEAD_MIN),
            'entry_time': str(data.get('entry_time') or ''),   # '' -> usa início + DEFAULT_ENTRY_DELAY_MIN
            'status': data.get('status') if data.get('status') in STATUSES else PROGRAMADO,
            'manual': bool(data.get('manual', False)),
            # vínculo com o MODELO que gerou esta ocorrência (None = cadastrado à mão). Usado p/ a
            # materialização idempotente de apply_templates (não recria o mesmo modelo no mesmo dia).
            'template_id': (str(data['template_id']) if data.get('template_id') else None),
            # --- PLANEJAMENTO (importação da grade online da Suprema; ver suprema_grade_online) ---
            'game': str(data.get('game') or ''),          # NLH / PLO5 / PLO4 (modalidade)
            'gtd': _num(data.get('gtd')),                  # garantido (R$)
            'serie': bool(data.get('serie', False)),       # torneio de série (prioridade do Eduardo)
            'band': str(data.get('band') or ''),           # MICRO / LOW / ACIMA (faixa de buy-in)
            'source': str(data.get('source') or ''),       # origem ('suprema_online' = importado do site)
            'imported': bool(data.get('imported', False)), # veio da importação automática
        }
        self._tours.append(t)
        return tid

    def update(self, id, data):
        """Mescla os campos de `data` no torneio. Normaliza numéricos/booleanos.
        Devolve o dict atualizado, ou None se o id não existir."""
        t = self._find(id)
        if t is None:
            return None
        data = dict(data or {})
        data.pop('id', None)   # id é imutável
        for k, v in data.items():
            if k in ('buyin', 'fee', 'abi', 'gtd'):
                t[k] = _num(v)
            elif k == 'reg_lead_min':
                t[k] = _intnum(v, DEFAULT_REG_LEAD_MIN)
            elif k in ('stack', 'players_est'):
                t[k] = _intnum(v)
            elif k in ('active', 'auto_join', 'manual', 'time_chip', 'serie', 'imported'):
                t[k] = bool(v)
            else:
                t[k] = v
        return dict(t)

    def remove(self, id):
        """Remove o torneio. Devolve True se removeu, False se não existia."""
        t = self._find(id)
        if t is None:
            return False
        self._tours.remove(t)
        return True

    # --------------------------------------- F20 Passo 2: casar o jogado com a grade
    def resolve_played(self, date, now, *, mtt_type=None, buyin=None,
                       tol_min=MATCH_TOL_MIN, platform='Suprema'):
        """Casa o torneio JOGADO (registro de bust) com a grade REAL deste `date`/plataforma
        pelo horário de largada `now` (+ tipo/buy-in, quando sabidos). Fino wrapper READ-ONLY
        sobre `match_played` (não altera a grade). Devolve o dict real (name/tournament_id/
        buyin/type) ou None (nunca chuta). PURO quanto ao relógio (`now` injetado)."""
        rows = [t for t in self._tours
                if t.get('date') == date and str(t.get('platform') or '') == platform]
        return match_played(rows, now_min=_to_minutes(now), mtt_type=mtt_type,
                            buyin=buyin, tol_min=tol_min)

    # --------------------------------------------- IMPORTAÇÃO da grade online (Suprema)
    # Campos informativos que a reimportação pode COMPLETAR num torneio preservado se
    # estiverem vazios (nunca sobrescreve o que o gestor já tem).
    _IMPORT_FILL = ('late_reg', 'reg_time', 'stack', 'game', 'gtd', 'serie', 'band',
                    'tournament_id', 'obs', 'type')

    def import_day(self, date, items, platform='Suprema'):
        """Importa a GRADE DO DIA do `date` (itens de suprema_grade_online.build_grade).
        Idempotente e NÃO-destrutivo com o planejamento manual. CASA um torneio novo com um
        já existente por (platform, tournament_id) OU por (platform, name, time) — assim um
        cadastro manual sem id ainda casa com o importado (e até ganha o id).
          - casou -> PRESERVA o existente: seleção manual (auto_join), edições, status e progresso
            do runner; só COMPLETA campos informativos vazios (_IMPORT_FILL).
          - importado antes que sumiu da grade nova E ainda intocado (imported, não-manual, status
            não terminal / não em progresso) -> REMOVIDO (a grade se "limpa" a cada import).
          - os realmente novos entram via add().
        Devolve {'added':[ids], 'kept':int, 'removed':[ids], 'n_in':int}. PURO (sem rede/relógio)."""
        items = [dict(it) for it in (items or [])]
        for it in items:
            it.setdefault('date', date)
        # índices da grade NOVA: por id e por nome+horário (apontam p/ o índice do item)
        inc_by_id, inc_by_nm = {}, {}
        for idx, it in enumerate(items):
            plat = str(it.get('platform') or '')
            tid = str(it.get('tournament_id') or '').strip()
            if tid:
                inc_by_id[(plat, tid)] = idx
            inc_by_nm[(plat, str(it.get('name') or ''), str(it.get('time') or ''))] = idx

        kept, removed_ids, matched_idx = 0, [], set()
        # 1) percorre o que já existe no dia/plataforma
        for t in list(self._tours):
            if t.get('date') != date or str(t.get('platform') or '') != platform:
                continue
            tid = str(t.get('tournament_id') or '').strip()
            nmk = (platform, str(t.get('name') or ''), str(t.get('time') or ''))
            idx = inc_by_id.get((platform, tid)) if tid else None
            if idx is None:
                idx = inc_by_nm.get(nmk)
            if idx is not None:
                matched_idx.add(idx)
                kept += 1
                src = items[idx]
                for f in self._IMPORT_FILL:                 # completa só o que está vazio
                    if t.get(f) in (None, '', 0, 0.0, False) and src.get(f) not in (None, '', 0, 0.0, False):
                        t[f] = src[f]
                continue
            # sumiu da grade nova: só remove se foi IMPORTADO e ainda está intocado
            protected = (t.get('manual') or t.get('status') in _TERMINAL
                         or t.get('status') in _RUNNER_HELD
                         or t.get('status') in (EM_EXECUCAO, INICIANDO))
            if t.get('imported') and not protected:
                self._tours.remove(t)
                removed_ids.append(t.get('id'))

        # 2) adiciona os genuinamente novos
        added = [self.add(it) for idx, it in enumerate(items) if idx not in matched_idx]
        return {'added': added, 'kept': kept, 'removed': removed_ids, 'n_in': len(items)}

    # ------------------------------------------------------ MODELOS (recorrência)
    def list_templates(self):
        """Modelos cadastrados (cópias)."""
        return [dict(t) for t in self._templates]

    def _find_tpl(self, tid):
        for t in self._templates:
            if t.get('tid') == tid:
                return t
        return None

    def get_template(self, tid):
        t = self._find_tpl(tid)
        return dict(t) if t is not None else None

    def add_template(self, data):
        """Cadastra um MODELO reutilizável (estrutura fixa + `recur`). Gera `tid` se ausente. Devolve o tid.
        `recur`: 'daily'|'weekdays'|'weekend'|'none' ou lista de weekdays 0..6."""
        data = dict(data or {})
        tid = data.get('tid')
        if not isinstance(tid, str) or not tid.strip():
            tid = uuid.uuid4().hex[:12]
        else:
            tid = tid.strip()
        while self._find_tpl(tid) is not None:
            tid = uuid.uuid4().hex[:12]
        t = {
            'tid': tid,
            'name': str(data.get('name') or ''),
            'platform': str(data.get('platform') or ''),
            'club': str(data.get('club') or ''),
            'tournament_id': str(data.get('tournament_id') or ''),
            'type': str(data.get('type') or 'Regular'),
            'time': str(data.get('time') or ''),
            'reg_time': str(data.get('reg_time') or ''),
            'late_reg': str(data.get('late_reg') or ''),
            'entry_time': str(data.get('entry_time') or ''),
            'reg_lead_min': _intnum(data.get('reg_lead_min'), DEFAULT_REG_LEAD_MIN),
            'buyin': _num(data.get('buyin')),
            'fee': _num(data.get('fee')),
            'abi': _num(data.get('abi')),
            'stack': _intnum(data.get('stack')),
            'players_est': _intnum(data.get('players_est')),
            'obs': str(data.get('obs') or ''),
            'time_chip': bool(data.get('time_chip', False)),
            'auto_join': bool(data.get('auto_join', True)),
            'active': bool(data.get('active', True)),
            'recur': _norm_recur(data.get('recur', 'daily')),
        }
        self._templates.append(t)
        return tid

    def update_template(self, tid, data):
        """Mescla campos no modelo. Normaliza numéricos/booleanos/recur. Devolve o dict ou None."""
        t = self._find_tpl(tid)
        if t is None:
            return None
        data = dict(data or {})
        data.pop('tid', None)
        for k, v in data.items():
            if k in ('buyin', 'fee', 'abi'):
                t[k] = _num(v)
            elif k == 'reg_lead_min':
                t[k] = _intnum(v, DEFAULT_REG_LEAD_MIN)
            elif k in ('stack', 'players_est'):
                t[k] = _intnum(v)
            elif k in ('time_chip', 'auto_join', 'active'):
                t[k] = bool(v)
            elif k == 'recur':
                t[k] = _norm_recur(v)
            else:
                t[k] = v
        return dict(t)

    def remove_template(self, tid):
        """Remove o modelo. True se removeu."""
        t = self._find_tpl(tid)
        if t is None:
            return False
        self._templates.remove(t)
        return True

    # Campos do modelo copiados p/ a ocorrência (tudo menos tid/recur/active-do-modelo/date/status).
    _TPL_COPY = ('name', 'platform', 'club', 'tournament_id', 'type', 'time', 'reg_time', 'late_reg',
                 'entry_time', 'reg_lead_min', 'buyin', 'fee', 'abi', 'stack', 'players_est', 'obs',
                 'time_chip', 'auto_join')

    def apply_templates(self, date):
        """Materializa no dia `date` os modelos ATIVOS cuja recorrência inclui o dia. IDEMPOTENTE: não
        recria um torneio já gerado pelo mesmo modelo nesse dia (casa por template_id+date). Cada
        ocorrência nasce com id NOVO e tournament_id do modelo (vazio por padrão — o id da Suprema muda
        a cada dia; o runner/gestor preenche). Devolve a lista de ids criados. PURO (sem relógio)."""
        created = []
        existing = {(t.get('template_id'), t.get('date')) for t in self._tours if t.get('template_id')}
        for tpl in self._templates:
            if not tpl.get('active', True) or not recur_due(tpl.get('recur'), date):
                continue
            if (tpl.get('tid'), date) in existing:
                continue
            data = {k: tpl.get(k) for k in self._TPL_COPY}
            data['date'] = date
            data['template_id'] = tpl.get('tid')
            created.append(self.add(data))
        return created

    def mark(self, id, status):
        """Override MANUAL do gestor (cancelar/falha/ignorado/etc.). Fixa o status e
        marca `manual=True` para que compute_states NÃO o sobrescreva. Devolve o dict
        atualizado, ou None se id/status inválidos."""
        t = self._find(id)
        if t is None or status not in STATUSES:
            return None
        t['status'] = status
        t['manual'] = True
        return dict(t)

    def mark_registered(self, id):
        """TIME CHIP — marca REGISTRADO (inscrito ANTECIPADO; mesa ainda não aberta). É PROGRESSO do
        runner, NÃO override manual (`manual` fica como está) — compute_states PRESERVA o REGISTRADO
        (_RUNNER_HELD) p/ a regra de tempo não desfazer o registro. Devolve o dict ou None."""
        t = self._find(id)
        if t is None:
            return None
        t['status'] = REGISTRADO
        return dict(t)

    def mark_entered(self, id):
        """TIME CHIP — marca EM_EXECUCAO (entrou na mesa em andamento, após o registro antecipado).
        Progresso do runner. Devolve o dict ou None."""
        t = self._find(id)
        if t is None:
            return None
        t['status'] = EM_EXECUCAO
        return dict(t)

    # ------------------------------------------------------ estados por tempo
    def _state_for(self, t, now_min, win_start_min):
        """Status que o torneio DEVE ter dado `now` (PURO). Respeita override manual e
        terminais; não sobrescreve decisão do gestor."""
        cur = t.get('status')
        if t.get('manual') or cur in _TERMINAL or cur in _RUNNER_HELD:
            # override do gestor, terminal, OU progresso do runner (REGISTRADO/AGUARDA_MESA):
            # a regra de tempo NÃO desfaz um registro antecipado já feito.
            return cur if cur in STATUSES else PROGRAMADO
        tstart = _to_minutes(t.get('time'))
        if tstart is None or now_min is None:
            return cur if cur in STATUSES else PROGRAMADO
        delta = tstart - now_min
        if delta > PROXIMO_LEAD_MIN:
            # ainda distante: PROGRAMADO antes de a janela de operação abrir,
            # AGUARDANDO quando já estamos operando (ou sem janela definida).
            if win_start_min is not None and now_min < win_start_min:
                return PROGRAMADO
            return AGUARDANDO
        if delta > 0:
            return PROXIMO
        if delta >= -INICIANDO_SPAN_MIN:
            return INICIANDO
        return EM_EXECUCAO

    def compute_states(self, date, now):
        """Aplica, IN-PLACE, o status de cada torneio NÃO-terminal do `date` pela regra
        de tempo dado `now` (injetado). Respeita override manual e terminais. None."""
        now_min = _to_minutes(now)
        win_start_min = hhmm_to_min(self.get_window(date).get('start'))
        for t in self._tours:
            if t.get('date') != date:
                continue
            t['status'] = self._state_for(t, now_min, win_start_min)
        return None

    def summary(self, date, now):
        """Resumo do dia dado `now` (sem efeito colateral: calcula os estados numa
        cópia). Conta programados/concluídos/em_andamento/aguardando e soma buy-ins."""
        now_min = _to_minutes(now)
        win_start_min = hhmm_to_min(self.get_window(date).get('start'))
        programados = concluidos = em_andamento = aguardando = 0
        buyins = 0.0
        for t in self._tours:
            if t.get('date') != date:
                continue
            st = self._state_for(t, now_min, win_start_min)
            if st == CANCELADO:
                continue                      # cancelado sai da conta do dia
            programados += 1
            buyins += _num(t.get('buyin')) + _num(t.get('fee'))
            if st == FINALIZADO:
                concluidos += 1
            elif st in (INICIANDO, EM_EXECUCAO):
                em_andamento += 1
            elif st in (PROGRAMADO, AGUARDANDO, PROXIMO):
                aguardando += 1
        return {'programados': programados, 'concluidos': concluidos,
                'em_andamento': em_andamento, 'aguardando': aguardando,
                'buyins_programados': round(buyins, 2)}

    def next_due(self, date, now, tables_active=0, max_tables=MAX_TABLES):
        """Torneio que o agente deve ACIONAR agora: active + auto_join e status
        (computado) PROXIMO ou INICIANDO. Devolve o dict, ou None. É o gancho grade->runner;
        o clique real vem depois (operar_mesa/handoff de HWND).

        TETO DE 4 (Eduardo 16/12, F5): a via NORMAL também respeita o teto de telas — se as telas
        já estão cheias (`tables_active >= max_tables`), NÃO abre torneio novo (devolve None); o
        torneio segue PROXIMO/INICIANDO e volta a ser elegível quando uma mesa cair. `tables_active`
        é injetado (contagem viva de telas); default 0/MAX_TABLES preserva o comportamento antigo.

        ORDEM DE PRIORIDADE (exata): INICIANDO antes de PROXIMO -> SÉRIE antes de comum ->
        horário mais cedo -> id."""
        if (tables_active is not None and max_tables is not None
                and tables_active >= max_tables):
            return None                         # telas cheias -> nada de novo (reta segura do teto)
        now_min = _to_minutes(now)
        win_start_min = hhmm_to_min(self.get_window(date).get('start'))
        best = None
        best_key = None
        for t in self._tours:
            if t.get('date') != date:
                continue
            if not t.get('active', True) or not t.get('auto_join'):
                continue
            if t.get('time_chip'):
                continue   # time-chip vai pela via de 2 fases (next_register_due / next_enter_due)
            st = self._state_for(t, now_min, win_start_min)
            if st not in (PROXIMO, INICIANDO):
                continue
            tstart = _to_minutes(t.get('time'))
            key = (0 if st == INICIANDO else 1,
                   0 if t.get('serie') else 1,           # SÉRIE antes de comum (prioridade do Eduardo)
                   tstart if tstart is not None else 10 ** 9,
                   str(t.get('id') or ''))
            if best_key is None or key < best_key:
                best_key, best = key, t
        return dict(best) if best is not None else None

    # --------------------------------------------- TIME CHIP: registro cedo + entrada
    def next_register_due(self, date, now):
        """TIME CHIP — torneio a REGISTRAR ANTECIPADO agora: active+auto_join+time_chip, ainda em
        pré-registro (não REGISTRADO/terminal/manual), e `now` já na janela de registro antecipado
        [reg_eta .. início) (reg_eta = início - reg_lead_min). Prefere o reg_eta mais cedo. Devolve o
        dict (p/ o runner registrar-só, SEM abrir mesa) ou None. PURO."""
        now_min = _to_minutes(now)
        if now_min is None:
            return None
        best = best_key = None
        for t in self._tours:
            if t.get('date') != date or not t.get('time_chip'):
                continue
            if not t.get('active', True) or not t.get('auto_join') or t.get('manual'):
                continue
            st = t.get('status')
            if st in _TERMINAL or st in _RUNNER_HELD:
                continue                                   # já registrado ou terminal
            reg = reg_eta_min(t)
            start = _to_minutes(t.get('time'))
            if reg is None or start is None or not (reg <= now_min < start):
                continue                                   # fora da janela de registro antecipado
            key = (0 if t.get('serie') else 1, reg, str(t.get('id') or ''))  # SÉRIE antes de comum
            if best_key is None or key < best_key:
                best_key, best = key, t
        return dict(best) if best is not None else None

    def next_enter_due(self, date, now, tables_active=0, max_tables=MAX_TABLES):
        """TIME CHIP — torneio já REGISTRADO a ENTRAR na mesa agora: status REGISTRADO, active+auto_join,
        entry_eta <= now, E há VAGA de tela (tables_active < max_tables). Prefere SÉRIE, depois entry_eta
        mais cedo.

        RETA SEGURA (regra formal, Eduardo 16/12 F5): telas CHEIAS -> None, MAS o torneio PERMANECE
        REGISTRADO (a inscrição NUNCA é abandonada; o store só promove p/ EM_EXECUCAO quando entra de
        fato). A vaga fica garantida na Suprema e a entrada só acontece quando uma mesa cair — nunca
        estourando o teto de `max_tables`. `tables_active` é injetado (contagem viva de telas). Devolve
        o dict ou None. PURO."""
        now_min = _to_minutes(now)
        if now_min is None:
            return None
        if tables_active is not None and max_tables is not None and tables_active >= max_tables:
            return None                                    # 4 telas cheias -> espera cair uma (reta segura)
        best = best_key = None
        for t in self._tours:
            if t.get('date') != date or t.get('status') != REGISTRADO:
                continue
            if not t.get('active', True) or not t.get('auto_join'):
                continue
            eta = entry_eta_min(t)
            if eta is None or now_min < eta:
                continue                                   # ainda não é hora de entrar
            key = (0 if t.get('serie') else 1, eta, str(t.get('id') or ''))  # SÉRIE antes de comum
            if best_key is None or key < best_key:
                best_key, best = key, t
        return dict(best) if best is not None else None

    def list_annotated(self, date, now, tables_active=None, max_tables=MAX_TABLES):
        """list(date) com estados computados + campos de DISPLAY do time chip (p/ o painel):
        `reg_eta`/`entry_eta` ('HH:MM') e `waiting_table` (REGISTRADO cuja entrada já venceu mas as
        telas estão cheias). NÃO persiste os campos de display (só o status, via compute_states)."""
        self.compute_states(date, now)
        now_min = _to_minutes(now)
        full = (tables_active is not None and max_tables is not None and tables_active >= max_tables)
        out = []
        for t in self.list(date):
            ent = entry_eta_min(t)
            t['reg_eta'] = _fmt_min(reg_eta_min(t)) if t.get('time_chip') else None
            t['entry_eta'] = _fmt_min(ent) if t.get('time_chip') else None
            t['waiting_table'] = bool(t.get('status') == REGISTRADO and ent is not None
                                      and now_min is not None and now_min >= ent and full)
            out.append(t)
        return out
