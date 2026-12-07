"""PAINEL DE GESTAO do NVT Henrique (Tkinter, estilo NVT Mesas). 3 abas:
  - Grade do Dia: define quais torneios jogar e quando (grava grade_do_dia.json).
  - Desempenho: metricas reais de logs/metrics/torneios.jsonl (nº torneios, buy-in
    medio, ITM%, posicao media, resultado).
  - Controle: liga/desliga o agente (iniciar_bot).
Le/grava dados que o Henrique ja usa; portatil (app_paths). Roda do fonte ou do .exe.
"""
import json
import os
import subprocess
import sys
from datetime import datetime

import tkinter as tk
from tkinter import ttk, messagebox

try:
    from app_paths import base_dir, find_data
except Exception:
    def base_dir():
        return os.path.dirname(os.path.abspath(__file__))

    def find_data(name, **k):
        return os.path.join(base_dir(), name)

import session_summary as _ss  # CONTRATO: agregador de desempenho da Suprema (Play money R$). Só consumo.

BG, FG, ACCENT = '#111111', '#f5f5f5', '#ff7a00'
GREEN, RED = '#2ecc71', '#e06c5a'              # lucro >=0 / <0 (R$)
GRADE_FILE = os.path.join(base_dir(), 'grade_do_dia.json')
METRICS_FILE = os.path.join(base_dir(), 'logs', 'metrics', 'torneios.jsonl')
# Suprema (play-money): tudo em R$ (play money). Arquivo REAL alimentado pelo pipeline; SAMPLE p/ dev.
SUPREMA_LOG = os.path.join(base_dir(), 'logs', 'metrics', 'torneios_suprema.jsonl')
SUPREMA_SAMPLE = os.path.join(base_dir(), 'logs', 'metrics', 'torneios_suprema.SAMPLE.jsonl')


# ----------------------------- dados ------------------------------------------
# GRADE UNIFICADA (O-5): a fonte de verdade da grade é o MESMO store do cockpit
# (grade_store -> logs/grade.json). Esta aba PROJETA/edita o recorte de HOJE daquele
# store nos 4 campos simples (nome/início/buy-in/insc. abre), PRESERVANDO os campos
# ricos (plataforma, time_chip, status, template_id) dos torneios existentes — casa por
# `id`. O antigo grade_do_dia.json (lista chata) passa a ser uma PROJEÇÃO DERIVADA
# (compat) p/ quem casa buy-in por NOME (operar_mesa/suprema_results), até migrarem.
def _today():
    return datetime.now().strftime('%Y-%m-%d')


def _grade_store():
    """Store unificado (grade_store.GradeStore.load() SEM path = DEFAULT_PATH
    'logs/grade.json', IDÊNTICO ao cockpit/runner). Tolerante: módulo/erro ausente ->
    None (a aba cai no legado chato)."""
    try:
        import grade_store as _gs
    except Exception:
        return None
    Store = getattr(_gs, 'GradeStore', None)
    if Store is None:
        return None
    try:
        return Store.load()
    except Exception:
        try:
            return Store()
        except Exception:
            return None


def _legacy_rows():
    """Lê o grade_do_dia.json LEGADO (lista chata), tolerante. [] se ausente/ilegível."""
    for p in (GRADE_FILE, find_data('grade_do_dia.json')):
        try:
            with open(p, encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
        except Exception:
            continue
    return []


def _row_from_tour(t):
    """Projeta um torneio do store nos 4 campos da aba (+ `id` p/ preservar o rico)."""
    return {'id': t.get('id'), 'name': t.get('name', ''), 'start': t.get('time', ''),
            'buyin_bb': t.get('buyin', ''), 'reg_opens': t.get('reg_time', '')}


def load_grade():
    """Linhas simples da grade de HOJE, do store unificado. Store vazio + legado presente
    -> IMPORTA o legado p/ o store (migração única; date=hoje; start->time, buyin_bb->buyin,
    reg_opens->reg_time) e devolve o resultado. Sem store disponível -> cai no legado chato."""
    store = _grade_store()
    if store is None:
        return [{'name': r.get('name', ''), 'start': r.get('start', ''),
                 'buyin_bb': r.get('buyin_bb', ''), 'reg_opens': r.get('reg_opens', '')}
                for r in _legacy_rows() if isinstance(r, dict)]
    today = _today()
    tours = store.list(today)
    if not tours:
        legacy = [r for r in _legacy_rows() if isinstance(r, dict)]
        if legacy:
            for r in legacy:
                store.add({'name': r.get('name', ''), 'time': r.get('start', ''),
                           'buyin': r.get('buyin_bb'), 'reg_time': r.get('reg_opens', ''),
                           'date': today})
            try:
                store.save()
            except Exception:
                pass
            tours = store.list(today)
    return [_row_from_tour(t) for t in tours]


def _write_legacy_projection(rows):
    """Regrava o grade_do_dia.json DERIVADO (compat name->buyin de operar_mesa/
    suprema_results). Projeção dos 4 campos; NÃO é a fonte de verdade."""
    proj = []
    for r in rows:
        row = {'name': r.get('name', ''), 'start': r.get('start', '')}
        try:
            row['buyin_bb'] = float(r.get('buyin_bb'))
        except Exception:
            row['buyin_bb'] = 0
        if str(r.get('reg_opens') or '').strip():
            row['reg_opens'] = r.get('reg_opens')
        proj.append(row)
    os.makedirs(os.path.dirname(GRADE_FILE) or '.', exist_ok=True)
    with open(GRADE_FILE, 'w', encoding='utf-8') as f:
        json.dump(proj, f, ensure_ascii=False, indent=2)


def save_grade(rows):
    """Persiste as linhas (cada uma pode trazer `id` de um torneio existente) no store
    unificado, recorte de HOJE: UPDATE dos 4 campos quando há `id` conhecido (preserva
    plataforma/time_chip/status/template_id), ADD quando novo, REMOVE os de hoje ausentes.
    Depois regrava a PROJEÇÃO legada (compat). Sem store -> grava só o legado chato."""
    store = _grade_store()
    if store is None:
        _write_legacy_projection(rows)
        return
    today = _today()
    kept = set()
    existing = {t.get('id') for t in store.list(today)}
    for r in rows:
        fields = {'name': r.get('name', ''), 'time': r.get('start', ''),
                  'buyin': r.get('buyin_bb'), 'reg_time': r.get('reg_opens', '')}
        rid = r.get('id')
        if rid and rid in existing:
            store.update(rid, fields)
            kept.add(rid)
        else:
            fields['date'] = today
            kept.add(store.add(fields))
    for tid in existing - kept:
        store.remove(tid)
    store.save()
    _write_legacy_projection([_row_from_tour(t) for t in store.list(today)])


def load_metrics():
    rows = []
    for p in (METRICS_FILE, find_data('torneios.jsonl', subdirs=('', 'logs', os.path.join('logs', 'metrics')))):
        if not os.path.exists(p):
            continue
        try:
            with open(p, encoding='utf-8') as f:
                for ln in f:
                    ln = ln.strip()
                    if ln:
                        rows.append(json.loads(ln))
            break
        except Exception:
            continue
    return rows


def summarize(rows):
    n = len(rows)
    buyins = [r['buyin'] for r in rows if isinstance(r.get('buyin'), (int, float))]
    itms = [r['itm'] for r in rows if r.get('itm') is not None]
    poss = [(r['placed'], r['field']) for r in rows
            if isinstance(r.get('placed'), int) and isinstance(r.get('field'), int) and r['field'] > 0]
    fts = [r.get('reached_ft') for r in rows if r.get('reached_ft') is not None]
    avg_buyin = sum(buyins) / len(buyins) if buyins else None
    itm_pct = 100.0 * sum(1 for x in itms if x) / len(itms) if itms else None
    ft_pct = 100.0 * sum(1 for x in fts if x) / len(fts) if fts else None
    avg_pos = 100.0 * sum(p / f for p, f in poss) / len(poss) if poss else None  # % do campo (menor=melhor)
    from collections import Counter
    res = Counter(r.get('result') or '?' for r in rows)
    return dict(n=n, avg_buyin=avg_buyin, itm_pct=itm_pct, ft_pct=ft_pct, avg_pos=avg_pos, res=dict(res))


# ----------------------- dados/desempenho SUPREMA (Play money R$) --------------------
def suprema_log_path():
    """Caminho do jsonl da Suprema. Prefere o REAL (de produção) quando existe e tem
    conteúdo; senão cai no SAMPLE (dev), p/ o painel nunca abrir vazio durante o dev.
    Portátil (procura via app_paths em fonte e .exe)."""
    real = [SUPREMA_LOG, find_data('torneios_suprema.jsonl',
                                   subdirs=('', 'logs', os.path.join('logs', 'metrics')))]
    for p in real:
        try:
            if p and os.path.exists(p) and os.path.getsize(p) > 0:
                return p
        except Exception:
            continue
    sample = [SUPREMA_SAMPLE, find_data('torneios_suprema.SAMPLE.jsonl',
                                        subdirs=('', 'logs', os.path.join('logs', 'metrics')))]
    for p in sample:
        try:
            if p and os.path.exists(p):
                return p
        except Exception:
            continue
    return SUPREMA_LOG  # nada ainda -> estado "sem dados"


def load_suprema_rows():
    """Lê os torneios da Suprema via o CONTRATO (session_summary). Nunca faz parsing na mão."""
    return _ss.load_rows(suprema_log_path())


def _fmt_rs(n):
    """Play money R$ no padrão pt-BR: 1250 -> 'R$ 1.250,00'. Negativo ganha '-'. None/inválido -> '--'."""
    if n is None:
        return '--'
    try:
        v = float(n)
    except (TypeError, ValueError):
        return '--'
    s = format(abs(v), ',.2f').replace(',', 'X').replace('.', ',').replace('X', '.')
    return ('-R$ ' if v < 0 else 'R$ ') + s


def _fmt_lucro(n):
    """Lucro em R$ com SINAL explícito: +R$ 1.250,00 / -R$ 1.000,00. None -> '--'."""
    if n is None:
        return '--'
    try:
        v = float(n)
    except (TypeError, ValueError):
        return '--'
    return ('+' if v >= 0 else '-') + _fmt_rs(abs(v))


def _fmt_roi(roi):
    """ROI (fração) -> '305%'. None -> '--'."""
    if roi is None:
        return '--'
    try:
        return '%.0f%%' % (float(roi) * 100)
    except (TypeError, ValueError):
        return '--'


def _fmt_pct(x):
    """Percentual 0..100 -> '33%'. None -> '--'."""
    if x is None:
        return '--'
    try:
        return '%.0f%%' % float(x)
    except (TypeError, ValueError):
        return '--'


def _lucro_sinal(n):
    """Classifica o lucro p/ cor: 'pos' (>=0, verde), 'neg' (<0, vermelho), 'neutro' (None)."""
    if n is None:
        return 'neutro'
    try:
        return 'pos' if float(n) >= 0 else 'neg'
    except (TypeError, ValueError):
        return 'neutro'


def _kpi_values(summary):
    """Linha de KPIs (label, valor, sinal) a partir de um Summary (ou seu as_dict()).
    Tudo em R$ (play money). `sinal` só pinta Lucro/ROI (pos=verde, neg=vermelho); resto=neutro."""
    d = summary.as_dict() if hasattr(summary, 'as_dict') else dict(summary)
    lucro = d.get('profit')
    roi = d.get('roi')
    pos = d.get('avg_pos_pct')
    return [
        ('Torneios', str(d.get('n') or 0), 'neutro'),
        ('Investido (R$)', _fmt_rs(d.get('invested')), 'neutro'),
        ('Prêmios (R$)', _fmt_rs(d.get('prize')), 'neutro'),
        ('Bounty / KOs', '%s / %d' % (_fmt_rs(d.get('bounty')), int(d.get('kos') or 0)), 'neutro'),
        ('Lucro (R$)', _fmt_lucro(lucro), _lucro_sinal(lucro)),
        ('ROI', _fmt_roi(roi), (_lucro_sinal(roi) if roi is not None else 'neutro')),
        ('ITM%', _fmt_pct(d.get('itm_pct')), 'neutro'),
        ('Mesa Final%', _fmt_pct(d.get('ft_pct')), 'neutro'),
        ('Posição média', (_fmt_pct(pos) + ' do campo') if pos is not None else '--', 'neutro'),
    ]


# colunas da tabela de torneios da Suprema (id, título, largura)
SUPREMA_COLS = (
    ('torneio', 'Torneio', 220), ('modo', 'Modo', 80), ('investido', 'Investido', 90),
    ('premio', 'Prêmio', 90), ('bounty', 'Bounty', 80), ('kos', 'KOs', 50),
    ('pos', 'Posição', 90), ('itm', 'ITM', 50), ('lucro', 'Lucro', 100),
)


def _row_to_cells(row):
    """Converte um registro cru de torneio nas células da tabela (em R$). Puro/testável."""
    rank, fld = row.get('rank'), row.get('field')
    pos = ('%d/%d' % (rank, fld)) if isinstance(rank, int) and isinstance(fld, int) and fld > 0 else '--'
    itm = row.get('itm')
    itm_txt = 'Sim' if itm else ('Não' if itm is not None else '--')
    kos = row.get('kos')
    return (
        row.get('name') or row.get('tournament_id') or '?',
        row.get('mode') or '--',
        _fmt_rs(_ss.invested_of(row)),
        _fmt_rs(row.get('prize')),
        _fmt_rs(row.get('bounty')),
        (str(kos) if isinstance(kos, int) else '--'),
        pos,
        itm_txt,
        _fmt_lucro(_ss.profit_of(row)),
    )


# MULTIPLATAFORMA (Henrique—Hoje): mesmas colunas da Suprema + SALA na frente.
HENRIQUE_COLS = (('sala', 'Sala', 90),) + SUPREMA_COLS


def _row_to_cells_multi(row):
    """Célula da tabela multiplataforma: SALA + as células padrão do torneio. Puro/testável."""
    return (row.get('room') or '--',) + _row_to_cells(row)


# recortes padrão (chave interna -> rótulo)
RECORTE_HOJE, RECORTE_TUDO = '__hoje__', '__tudo__'


def _filter_by_recorte(rows, recorte, today=None):
    """Filtra as linhas pelo recorte escolhido: Hoje / Tudo / um session_id. Puro/testável."""
    if recorte == RECORTE_TUDO:
        return list(rows)
    if recorte == RECORTE_HOJE:
        day = today or datetime.now().strftime('%Y-%m-%d')
        return [r for r in rows if _ss.day_key(r) == day]
    return [r for r in rows if r.get('session_id') == recorte]


def _recorte_options(rows):
    """Lista de (rótulo, chave) p/ o seletor: Hoje, Tudo e cada sessão (mais recente 1º)."""
    opts = [('Hoje', RECORTE_HOJE), ('Tudo (histórico)', RECORTE_TUDO)]
    for sid in _ss.sessions(rows):
        opts.append(('Sessão %s' % sid, sid))
    return opts


# ----------------------------- UI ---------------------------------------------
class Painel:
    def __init__(self, root, select_tab=None):
        self.root = root
        root.title('NVT Henrique — Painel de Gestão')
        root.geometry('980x660')
        root.minsize(820, 560)
        try:
            root.configure(bg=BG)
            st = ttk.Style(); st.theme_use('clam')
            st.configure('.', background=BG, foreground=FG, fieldbackground='#1b1b1b')
            st.configure('TNotebook', background=BG)
            st.configure('TNotebook.Tab', background='#222', foreground=FG, padding=(14, 6))
            st.map('TNotebook.Tab', background=[('selected', ACCENT)], foreground=[('selected', '#000')])
            st.configure('Accent.TButton', background=ACCENT, foreground='#000', font=('Segoe UI', 10, 'bold'))
            st.configure('Treeview', background='#1b1b1b', fieldbackground='#1b1b1b', foreground=FG)
        except Exception:
            pass
        nb = ttk.Notebook(root); nb.pack(fill='both', expand=True, padx=8, pady=8)
        self.nb = nb
        self._tab_frames = {}
        self._tab_henrique(nb)      # 🏆 Henrique — Hoje: MULTIPLATAFORMA (Suprema + PPPoker); volume + lucro
        self._tab_suprema(nb)       # 📊 Suprema — Hoje (R$): resultados do dia/histórico
        self._tab_grade(nb)
        self._tab_desempenho(nb)    # Desempenho do PPPoker (schema antigo) — intacto
        self._tab_controle(nb)
        if select_tab and select_tab in self._tab_frames:
            try:
                nb.select(self._tab_frames[select_tab])
            except Exception:
                pass

    # --- aba Suprema (R$): resultados do dia + histórico ---
    def _tab_suprema(self, nb):
        f = ttk.Frame(nb, padding=10); nb.add(f, text='📊 Suprema — Hoje')
        self._tab_frames['suprema'] = f

        top = ttk.Frame(f); top.pack(fill='x')
        ttk.Label(top, text='Recorte:', font=('Segoe UI', 10, 'bold')).pack(side='left')
        self.s_recorte = ttk.Combobox(top, state='readonly', width=22)
        self.s_recorte.pack(side='left', padx=(6, 12))
        self.s_recorte.bind('<<ComboboxSelected>>', lambda _e: self._suprema_render())
        ttk.Button(top, text='↻ Atualizar', command=self._suprema_refresh).pack(side='left')
        self.s_source = ttk.Label(top, text='', foreground='#888', font=('Segoe UI', 8))
        self.s_source.pack(side='right')

        self.s_kpis = ttk.Frame(f); self.s_kpis.pack(fill='x', pady=10)

        ttk.Label(f, text='Lucro acumulado em R$ (play money) no tempo (linha do zero tracejada; '
                  'verde = lucro, vermelho = prejuízo)', foreground='#aaa').pack(anchor='w')
        self.s_chart = tk.Canvas(f, height=150, bg='#1b1b1b', highlightthickness=0)
        self.s_chart.pack(fill='x', pady=(2, 8))

        cols = tuple(c for c, _t, _w in SUPREMA_COLS)
        self.s_tree = ttk.Treeview(f, columns=cols, show='headings', height=9)
        for c, t, w in SUPREMA_COLS:
            self.s_tree.heading(c, text=t); self.s_tree.column(c, width=w, anchor='w')
        self.s_tree.tag_configure('pos', foreground=GREEN)
        self.s_tree.tag_configure('neg', foreground=RED)
        self.s_tree.pack(fill='both', expand=True)

        self._suprema_rows = []
        self._suprema_refresh()

    def _suprema_refresh(self):
        """Relê o jsonl, repopula o seletor de recorte (mantendo a escolha) e redesenha."""
        self._suprema_rows = load_suprema_rows()
        try:
            src = suprema_log_path()
            tag = 'AMOSTRA (dev)' if src.upper().endswith('.SAMPLE.JSONL') else 'produção'
            self.s_source.config(text='fonte: %s' % tag)
        except Exception:
            pass
        opts = _recorte_options(self._suprema_rows)
        self._recorte_keys = [k for _lbl, k in opts]
        labels = [lbl for lbl, _k in opts]
        cur = self.s_recorte.get()
        self.s_recorte['values'] = labels
        if cur in labels:
            self.s_recorte.set(cur)
        else:
            self.s_recorte.set(labels[0])   # 'Hoje' por padrão
        self._suprema_render()

    def _suprema_render(self):
        """Aplica o recorte escolhido aos KPIs, à tabela e ao gráfico de lucro."""
        idx = self.s_recorte.current()
        recorte = self._recorte_keys[idx] if 0 <= idx < len(self._recorte_keys) else RECORTE_HOJE
        rows = _filter_by_recorte(self._suprema_rows, recorte)
        summary = _ss.summarize(rows)

        for w in self.s_kpis.winfo_children():
            w.destroy()
        for label, value, sinal in _kpi_values(summary):
            self._kpi(self.s_kpis, label, value, sinal=sinal)

        for i in self.s_tree.get_children():
            self.s_tree.delete(i)
        ordered = sorted(rows, key=lambda r: r.get('ts') or '', reverse=True)  # mais recentes 1º
        for r in ordered:
            tag = _lucro_sinal(_ss.profit_of(r))
            self.s_tree.insert('', 'end', values=_row_to_cells(r),
                               tags=((tag,) if tag in ('pos', 'neg') else ()))
        self._draw_profit_chart(rows)

    def _draw_profit_chart(self, rows, canvas=None):
        """Lucro ACUMULADO em R$ no tempo (Canvas puro, sem libs). Linha do zero
        tracejada; cor pela posição final (verde lucro / vermelho prejuízo).
        `canvas` opcional (default: o da aba Suprema) -> reusado pela aba Henrique."""
        c = canvas if canvas is not None else self.s_chart
        c.delete('all')
        W = max(c.winfo_width(), 400)
        H = max(c.winfo_height(), 150)
        pad = 28
        serie = _ss.cumulative_profit(rows)   # [(ts, lucro_acumulado)]
        if not serie:
            c.create_text(W // 2, H // 2, text='(sem dados de lucro ainda)', fill='#777')
            return
        ys = [v for _ts, v in serie]
        lo, hi = min(ys + [0.0]), max(ys + [0.0])
        if hi == lo:
            hi = lo + 1.0

        def X(i):
            return pad + (W - 2 * pad) * (i / max(len(serie) - 1, 1))

        def Y(v):
            return pad + (H - 2 * pad) * (1 - (v - lo) / (hi - lo))

        zy = Y(0.0)
        c.create_line(pad, zy, W - pad, zy, fill='#555', dash=(3, 3))
        c.create_text(W - pad, zy - 8, text='0', fill='#888', anchor='e', font=('Segoe UI', 7))
        final = ys[-1]
        col = GREEN if final >= 0 else RED
        pts = []
        for i, v in enumerate(ys):
            pts += [X(i), Y(v)]
        if len(pts) >= 4:
            c.create_line(*pts, fill=col, width=2, smooth=True)
        for i, v in enumerate(ys):
            c.create_oval(X(i) - 2, Y(v) - 2, X(i) + 2, Y(v) + 2,
                          fill=(GREEN if v >= 0 else RED), outline='')
        ty = Y(final) - 10 if final >= 0 else Y(final) + 10
        c.create_text(X(len(ys) - 1), max(10, min(H - 10, ty)),
                      text=_fmt_lucro(final), fill=col, anchor='e',
                      font=('Segoe UI', 8, 'bold'))

    # --- aba Henrique — Hoje (MULTIPLATAFORMA: Suprema + PPPoker) ---
    def _kpi_big(self, parent, title, value, sub, sinal='neutro'):
        """Card GIGANTE de destaque (headline). sinal pinta o valor (pos=verde/neg=vermelho/neutro=laranja)."""
        fg = {'pos': GREEN, 'neg': RED}.get(sinal, ACCENT)
        card = tk.Frame(parent, bg='#1b1b1b', padx=24, pady=16)
        card.pack(side='left', padx=8, fill='x', expand=True)
        tk.Label(card, text=title, bg='#1b1b1b', fg='#aaa', font=('Segoe UI', 11, 'bold')).pack()
        tk.Label(card, text=value, bg='#1b1b1b', fg=fg, font=('Segoe UI', 30, 'bold')).pack()
        tk.Label(card, text=sub, bg='#1b1b1b', fg='#888', font=('Segoe UI', 9)).pack()

    def _tab_henrique(self, nb):
        f = ttk.Frame(nb, padding=10); nb.add(f, text='🏆 Henrique — Hoje')
        self._tab_frames['henrique'] = f

        top = ttk.Frame(f); top.pack(fill='x')
        ttk.Label(top, text='Recorte:', font=('Segoe UI', 10, 'bold')).pack(side='left')
        self.h_recorte = ttk.Combobox(top, state='readonly', width=22)
        self.h_recorte.pack(side='left', padx=(6, 12))
        self.h_recorte.bind('<<ComboboxSelected>>', lambda _e: self._henrique_render())
        ttk.Button(top, text='↻ Atualizar', command=self._henrique_refresh).pack(side='left')
        self.h_source = ttk.Label(top, text='', foreground='#888', font=('Segoe UI', 8))
        self.h_source.pack(side='right')

        # HEADLINE (prioridade do Eduardo): VOLUME + LUCRO ACUMULADO em destaque
        self.h_headline = ttk.Frame(f); self.h_headline.pack(fill='x', pady=(10, 2))
        # quebra POR SALA (Suprema / PPPoker)
        self.h_rooms = ttk.Frame(f); self.h_rooms.pack(fill='x', pady=(2, 8))

        ttk.Label(f, text='Lucro acumulado em R$ (Suprema + PPPoker) no tempo', foreground='#aaa').pack(anchor='w')
        self.h_chart = tk.Canvas(f, height=140, bg='#1b1b1b', highlightthickness=0)
        self.h_chart.pack(fill='x', pady=(2, 8))

        cols = tuple(c for c, _t, _w in HENRIQUE_COLS)
        self.h_tree = ttk.Treeview(f, columns=cols, show='headings', height=8)
        for c, t, w in HENRIQUE_COLS:
            self.h_tree.heading(c, text=t); self.h_tree.column(c, width=w, anchor='w')
        self.h_tree.tag_configure('pos', foreground=GREEN)
        self.h_tree.tag_configure('neg', foreground=RED)
        self.h_tree.pack(fill='both', expand=True)

        self._henrique_rows = []
        self._henrique_refresh()

    def _henrique_refresh(self):
        """Relê o jsonl COMPARTILHADO (Suprema+PPPoker), repopula o recorte e redesenha."""
        self._henrique_rows = load_suprema_rows()   # jsonl compartilhado (segmentado por room)
        try:
            src = suprema_log_path()
            tag = 'AMOSTRA (dev)' if src.upper().endswith('.SAMPLE.JSONL') else 'produção'
            self.h_source.config(text='fonte: %s' % tag)
        except Exception:
            pass
        opts = _recorte_options(self._henrique_rows)
        self._h_recorte_keys = [k for _lbl, k in opts]
        labels = [lbl for lbl, _k in opts]
        cur = self.h_recorte.get()
        self.h_recorte['values'] = labels
        self.h_recorte.set(cur if cur in labels else labels[0])   # 'Hoje' por padrão
        self._henrique_render()

    def _henrique_render(self):
        """Headline VOLUME+LUCRO agregado + quebra por sala + gráfico agregado + tabela com Sala."""
        idx = self.h_recorte.current()
        recorte = self._h_recorte_keys[idx] if 0 <= idx < len(self._h_recorte_keys) else RECORTE_HOJE
        rows = _filter_by_recorte(self._henrique_rows, recorte)
        agg = _ss.summarize(rows)                   # AGREGADO (todas as salas)

        # HEADLINE: VOLUME (nº torneios) + LUCRO ACUMULADO (R$)
        for w in self.h_headline.winfo_children():
            w.destroy()
        self._kpi_big(self.h_headline, 'VOLUME', str(agg.n or 0),
                      'torneios (Suprema + PPPoker)', 'neutro')
        self._kpi_big(self.h_headline, 'LUCRO ACUMULADO', _fmt_lucro(agg.profit),
                      'R$ play money', _lucro_sinal(agg.profit))

        # quebra POR SALA (volume + lucro de cada)
        for w in self.h_rooms.winfo_children():
            w.destroy()
        by = _ss.summarize_by_room(rows)
        if by:
            for room, s in by.items():
                self._kpi(self.h_rooms, '%s · %d torn.' % (room, s.n or 0),
                          _fmt_lucro(s.profit), sinal=_lucro_sinal(s.profit))
        else:
            ttk.Label(self.h_rooms, text='(sem torneios no recorte)', foreground='#777').pack(side='left')

        # tabela de torneios (com Sala), mais recentes primeiro
        for i in self.h_tree.get_children():
            self.h_tree.delete(i)
        for r in sorted(rows, key=lambda r: r.get('ts') or '', reverse=True):
            tag = _lucro_sinal(_ss.profit_of(r))
            self.h_tree.insert('', 'end', values=_row_to_cells_multi(r),
                               tags=((tag,) if tag in ('pos', 'neg') else ()))

        self._draw_profit_chart(rows, canvas=self.h_chart)   # lucro acumulado AGREGADO

    # --- aba Grade do Dia ---
    def _tab_grade(self, nb):
        f = ttk.Frame(nb, padding=10); nb.add(f, text='🗓️ Grade do Dia')
        ttk.Label(f, text='Torneios do dia (o Henrique registra/entra na hora):',
                  font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        cols = ('name', 'start', 'buyin_bb', 'reg_opens')
        self.gtree = ttk.Treeview(f, columns=cols, show='headings', height=12)
        for c, t, w in (('name', 'Torneio', 300), ('start', 'Início', 90),
                        ('buyin_bb', 'Buy-in (BB)', 110), ('reg_opens', 'Insc. abre', 110)):
            self.gtree.heading(c, text=t); self.gtree.column(c, width=w)
        self.gtree.pack(fill='both', expand=True, pady=6)
        form = ttk.Frame(f); form.pack(fill='x')
        self.e_name = ttk.Entry(form, width=30); self.e_start = ttk.Entry(form, width=8)
        self.e_buyin = ttk.Entry(form, width=10); self.e_reg = ttk.Entry(form, width=8)
        for lbl, w in (('Torneio', self.e_name), ('Início HH:MM', self.e_start),
                       ('Buy-in BB', self.e_buyin), ('Insc. abre HH:MM', self.e_reg)):
            ttk.Label(form, text=lbl).pack(side='left', padx=(6, 2)); w.pack(side='left')
        ttk.Button(form, text='＋ Adicionar', command=self._grade_add).pack(side='left', padx=8)
        bar = ttk.Frame(f); bar.pack(fill='x', pady=(6, 0))
        ttk.Button(bar, text='Remover selecionado', command=self._grade_del).pack(side='left')
        ttk.Button(bar, text='💾 Salvar grade', style='Accent.TButton', command=self._grade_save).pack(side='right')
        self.grade_status = ttk.Label(bar, text='', foreground=ACCENT); self.grade_status.pack(side='right', padx=8)
        self._grade_fill()

    def _grade_fill(self):
        """(Re)carrega a árvore do store unificado (recorte de HOJE). Usa iid = `id` do
        torneio p/ o save CASAR e preservar os campos ricos (plataforma/time_chip/status);
        linhas novas (digitadas na aba) entram com iid automático e viram ADD no save."""
        for i in self.gtree.get_children():
            self.gtree.delete(i)
        for r in load_grade():
            self.gtree.insert('', 'end', iid=(r.get('id') or None),
                              values=(r.get('name', ''), r.get('start', ''),
                                      r.get('buyin_bb', ''), r.get('reg_opens', '')))

    def _grade_add(self):
        name = self.e_name.get().strip()
        if not name:
            return
        self.gtree.insert('', 'end', values=(name, self.e_start.get().strip(),
                          self.e_buyin.get().strip(), self.e_reg.get().strip()))
        for w in (self.e_name, self.e_start, self.e_buyin, self.e_reg):
            w.delete(0, 'end')

    def _grade_del(self):
        for i in self.gtree.selection():
            self.gtree.delete(i)

    def _grade_save(self):
        rows = []
        for i in self.gtree.get_children():
            name, start, buyin, reg = self.gtree.item(i, 'values')
            # `i` é o iid da linha: para torneios já no store ele É o `id` (save casa e
            # preserva os campos ricos); para linhas novas é um iid automático (vira ADD).
            row = {'id': i, 'name': name, 'start': start}
            try:
                row['buyin_bb'] = float(buyin)
            except Exception:
                row['buyin_bb'] = 0
            if str(reg).strip():
                row['reg_opens'] = reg
            rows.append(row)
        try:
            save_grade(rows)
            self._grade_fill()   # recarrega com os ids canônicos (evita re-ADD no 2º save)
            self.grade_status.config(text='Grade salva (%d torneios).' % len(rows))
        except Exception as e:
            messagebox.showerror('Erro', 'Não salvou: %s' % e)

    # --- aba Desempenho ---
    def _tab_desempenho(self, nb):
        f = ttk.Frame(nb, padding=10); nb.add(f, text='📊 Desempenho')
        top = ttk.Frame(f); top.pack(fill='x')
        ttk.Button(top, text='↻ Atualizar', command=self._desemp_refresh).pack(side='left')
        self.kpis = ttk.Frame(f); self.kpis.pack(fill='x', pady=10)
        ttk.Label(f, text='Evolução — posição por torneio (% do campo; MENOR = melhor; '
                  'linha laranja = média)', foreground='#aaa').pack(anchor='w')
        self.chart = tk.Canvas(f, height=150, bg='#1b1b1b', highlightthickness=0)
        self.chart.pack(fill='x', pady=(2, 8))
        self.dtree = ttk.Treeview(f, columns=('torneio', 'buyin', 'pos', 'itm', 'result'),
                                  show='headings', height=9)
        for c, t, w in (('torneio', 'Torneio', 280), ('buyin', 'Buy-in', 90),
                        ('pos', 'Posição', 100), ('itm', 'ITM', 60), ('result', 'Resultado', 110)):
            self.dtree.heading(c, text=t); self.dtree.column(c, width=w)
        self.dtree.pack(fill='both', expand=True)
        self._desemp_refresh()

    def _kpi(self, parent, label, value, sinal='neutro'):
        """Card de KPI. sinal: 'pos' (verde), 'neg' (vermelho) ou 'neutro' (laranja)."""
        fg = {'pos': GREEN, 'neg': RED}.get(sinal, ACCENT)
        card = tk.Frame(parent, bg='#1b1b1b', padx=12, pady=10)
        card.pack(side='left', padx=5)
        tk.Label(card, text=value, bg='#1b1b1b', fg=fg, font=('Segoe UI', 16, 'bold')).pack()
        tk.Label(card, text=label, bg='#1b1b1b', fg='#aaa', font=('Segoe UI', 9)).pack()

    def _desemp_refresh(self):
        for w in self.kpis.winfo_children():
            w.destroy()
        for i in self.dtree.get_children():
            self.dtree.delete(i)
        rows = load_metrics()
        s = summarize(rows)
        self._kpi(self.kpis, 'Torneios jogados', str(s['n']))
        self._kpi(self.kpis, 'Buy-in médio', '%.1f BB' % s['avg_buyin'] if s['avg_buyin'] is not None else '--')
        self._kpi(self.kpis, 'ITM%', '%.0f%%' % s['itm_pct'] if s['itm_pct'] is not None else '--')
        self._kpi(self.kpis, 'Mesa Final%', '%.0f%%' % s['ft_pct'] if s.get('ft_pct') is not None else '--')
        self._kpi(self.kpis, 'Posição média', '%.0f%% do campo' % s['avg_pos'] if s['avg_pos'] is not None else '--')
        self._draw_chart(rows)
        for r in rows[-200:][::-1]:
            self.dtree.insert('', 'end', values=(
                r.get('tournament') or r.get('table_key') or '?',
                r.get('buyin') if r.get('buyin') is not None else '--',
                r.get('ranking') or '--',
                'Sim' if r.get('itm') else ('Não' if r.get('itm') is not None else '--'),
                r.get('result') or '--'))

    def _draw_chart(self, rows):
        """Linha da POSIÇÃO (% do campo) por torneio, no tempo. Menor = melhor
        (ponto mais alto). Linha laranja = média. Sem matplotlib (Canvas puro).
        Quando houver PRÊMIO gravado, vira gráfico de lucro/ROI acumulado."""
        c = self.chart
        c.delete('all')
        W = max(c.winfo_width(), 400)
        H = max(c.winfo_height(), 150)
        pad = 24
        serie = [100.0 * r['placed'] / r['field'] for r in rows
                 if isinstance(r.get('placed'), int) and isinstance(r.get('field'), int) and r['field'] > 0]
        if not serie:
            c.create_text(W // 2, H // 2, text='(sem dados de posição ainda)', fill='#777')
            return
        # eixo: 0% (topo=melhor) .. 100% (base=pior). faixa ITM ~20%.
        def X(i):
            return pad + (W - 2 * pad) * (i / max(len(serie) - 1, 1))

        def Y(v):
            return pad + (H - 2 * pad) * (min(max(v, 0), 100) / 100.0)

        c.create_line(pad, Y(20), W - pad, Y(20), fill='#2e7d32', dash=(3, 3))  # linha ITM 20%
        c.create_text(W - pad, Y(20) - 8, text='ITM 20%', fill='#4caf50', anchor='e', font=('Segoe UI', 7))
        pts = []
        for i, v in enumerate(serie):
            pts += [X(i), Y(v)]
        if len(pts) >= 4:
            c.create_line(*pts, fill='#5aa9ff', width=2, smooth=True)
        for i, v in enumerate(serie):
            col = '#4caf50' if v <= 20 else '#f5f5f5'
            c.create_oval(X(i) - 2, Y(v) - 2, X(i) + 2, Y(v) + 2, fill=col, outline='')
        avg = sum(serie) / len(serie)
        c.create_line(pad, Y(avg), W - pad, Y(avg), fill='#ff7a00', width=1)
        c.create_text(pad + 2, Y(avg) - 8, text='média %.0f%%' % avg, fill='#ff7a00',
                      anchor='w', font=('Segoe UI', 7))

    # --- aba Controle ---
    def _tab_controle(self, nb):
        f = ttk.Frame(nb, padding=16); nb.add(f, text='🎛️ Controle')
        ttk.Label(f, text='Controle do Agente', font=('Segoe UI', 13, 'bold')).pack(anchor='w')
        ttk.Label(f, text='Liga o Henrique (operador + exploit do field + captura de mãos + fecha '
                  'bustada). Precisa do PPPoker aberto na mesa.', foreground='#aaa',
                  wraplength=700, justify='left').pack(anchor='w', pady=(4, 12))
        self.ctl_proc = None
        ttk.Button(f, text='▶ INICIAR AGENTE', style='Accent.TButton',
                   command=self._ctl_start).pack(anchor='w', ipadx=10, ipady=6)
        ttk.Button(f, text='■ Parar agente', command=self._ctl_stop).pack(anchor='w', pady=(8, 0))
        self.ctl_status = ttk.Label(f, text='parado.', foreground=ACCENT)
        self.ctl_status.pack(anchor='w', pady=12)

    def _ctl_start(self):
        if self.ctl_proc and self.ctl_proc.poll() is None:
            self.ctl_status.config(text='já está rodando.'); return
        frozen = getattr(sys, 'frozen', False)
        cmd = [sys.executable, 'iniciar'] if frozen else [sys.executable, 'iniciar_bot.py']
        try:
            self.ctl_proc = subprocess.Popen(cmd, cwd=base_dir(),
                                             creationflags=getattr(subprocess, 'CREATE_NEW_CONSOLE', 0))
            self.ctl_status.config(text='AGENTE RODANDO (veja as janelas do Henrique).')
        except Exception as e:
            self.ctl_status.config(text='erro ao iniciar: %s' % e)

    def _ctl_stop(self):
        if self.ctl_proc and self.ctl_proc.poll() is None:
            try:
                self.ctl_proc.terminate()
            except Exception:
                pass
            self.ctl_status.config(text='parado (feche as janelas do Henrique se sobraram).')
        else:
            self.ctl_status.config(text='não estava rodando.')


def main():
    # --multi/--henrique abre na aba MULTIPLATAFORMA (Suprema+PPPoker); --suprema na aba da Suprema.
    args = sys.argv[1:]
    if '--multi' in args or '--henrique' in args:
        select = 'henrique'
    elif '--suprema' in args:
        select = 'suprema'
    else:
        select = None
    root = tk.Tk()
    Painel(root, select_tab=select)
    root.mainloop()


if __name__ == '__main__':
    main()
