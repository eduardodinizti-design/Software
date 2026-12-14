"""LABORATÓRIO L1 — modo CONSULTA de cenário (Eduardo 14/12). ZERO toque na decisão viva.

Recebe um cenário (ranges dos dois lados / papéis pré-flop, board, stacks/SPR, tipo de
pote, perfil do vilão) e devolve, LADO A LADO, três colunas:

  (1) EQUITY range×range por Monte Carlo — REUSA `preflop_equity.equity_vs_range`
      (o avaliador eval7 do projeto), orquestrado sobre a range do hero × a range do
      vilão, com board (serve pré E pós). Nenhum motor novo.
  (2) GUIA_BASE — distribuição de ações de referência do nó, com PROVENIÊNCIA
      (SOLVER / HEURÍSTICA / GAP). Cadeia de resolução:
        a) `tabelas_solver.json` (nó) -> SOLVER;
        b) `exemplos_posflop.jsonl` (exemplo) -> HEURÍSTICA(exemplo);
        c) módulo heurístico do projeto (ex. `postflop_cbet_bb`) -> HEURÍSTICA(módulo);
        d) nada -> GAP (nomeado).
      Nos spots PRÉ-FLOP, a referência do NVT Range Lab (HRC/Nash) viaja como a
      distribuição do próprio nó consultado pelo motor, com a proveniência
      (validado=SOLVER/Nash × aproximação) anexada.
  (3) MOTOR REAL do Henrique naquele spot, em consulta (sem clique, sem mesa):
      `preflop_advisor.advise_from_reading` / `.advise_call_off` (pré) e
      `postflop_advisor.advise_postflop` (pós).

E NOMEIA a diferença entre (3) e (2).

ACHADO (14/12, na main): `exemplos_posflop.jsonl` e `tabelas_solver.json` NÃO existem em
git algum. A coluna (2) pós-flop cai na cadeia (c)/(d): HEURÍSTICA de módulo onde há,
GAP onde não há. O loader já suporta os arquivos reais para quando forem exportados.

PURO / CONSULTA: não captura tela, não clica, não altera o advisor. Só lê os motores.
"""
import json
import os

import preflop_equity as pe


# ----------------------------------------------------------------------------- famílias
_FAM = {
    'fold': 'fold', 'check': 'check',
    'call': 'call', 'limp': 'call', 'complete': 'call', 'overlimp': 'call',
    'bet': 'bet', 'raise': 'raise', 'open': 'raise', 'open_raise': 'raise',
    'three_bet': 'raise', 'four_bet': 'raise', 'squeeze': 'raise', 'isolate': 'raise',
    'reraise': 'raise', '3bet': 'raise', '4bet': 'raise', 'cbet': 'bet', 'probe': 'bet',
    'all_in': 'all_in', 'allin': 'all_in', 'shove': 'all_in', 'jam': 'all_in',
    'open_shove': 'all_in', 'check_raise': 'raise', 'checkraise': 'raise',
}


def _fam(a):
    if not a:
        return None
    r = str(a).lower().replace('-', '_').replace(' ', '_')
    if r in _FAM:
        return _FAM[r]
    if any(k in r for k in ('shove', 'jam', 'allin', 'all_in')):
        return 'all_in'
    if any(k in r for k in ('raise', 'squeeze', 'iso', '3bet', '4bet')):
        return 'raise'
    if 'bet' in r or 'cbet' in r or 'probe' in r:
        return 'bet'
    if 'limp' in r or 'complete' in r:
        return 'call'
    return r


def _same_fam(a, b):
    fa, fb = _fam(a), _fam(b)
    if fa == fb:
        return True
    # bet/raise/all_in são todos AGRESSÃO — intercambiáveis p/ efeito de "segue o topo".
    aggr = {'bet', 'raise', 'all_in'}
    return fa in aggr and fb in aggr


# ----------------------------------------------------------------------------- COLUNA 1
def _expand(hands):
    """Lista de mãos ('AKs',('As','7h'),...) -> lista de combos (tuplas de (rank,suit))."""
    combos = []
    for h in hands:
        if isinstance(h, (list, tuple)) and len(h) == 2 and all(isinstance(c, str) for c in h):
            combos.append(tuple(pe.parse_card(c) for c in h))      # combo concreto 'As','7h'
        else:
            for fs in pe.hand_to_combos(str(h)):
                combos.append(tuple(fs))
    return combos


def mc_equity_range_vs_range(hero_hands, villain_hands, *, board=(), iters=1500,
                             seed=0, max_hero_combos=16):
    """Equity (win+tie/2) média da RANGE do hero × a RANGE do vilão, por Monte Carlo.

    Reusa `preflop_equity.equity_vs_range` (um combo do hero vs range do vilão) e faz a
    média sobre os combos do hero. Para custo limitado, amostra até `max_hero_combos`
    combos do hero (determinístico pela ordem). Descarta colisões de cartas.
    Devolve dict {hero_equity, n_hero_combos, n_villain_combos, iters_por_combo, board}."""
    hero_combos = _expand(hero_hands)
    vill_combos = _expand(villain_hands)
    board_dead = {pe.parse_card(c) if isinstance(c, str) else tuple(c) for c in board}
    vr = [(frozenset(c), 1.0) for c in vill_combos if not (set(c) & board_dead)]
    if not vr or not hero_combos:
        return {'hero_equity': None, 'n_hero_combos': 0, 'n_villain_combos': len(vr),
                'iters_por_combo': iters, 'board': list(board)}
    # amostra determinística dos combos do hero (passo uniforme) p/ custo controlado
    if len(hero_combos) > max_hero_combos:
        step = len(hero_combos) / max_hero_combos
        hero_combos = [hero_combos[int(i * step)] for i in range(max_hero_combos)]
    eqs = []
    for i, hc in enumerate(hero_combos):
        if set(hc) & board_dead:
            continue
        eq = pe.equity_vs_range(hc, vr, iters=iters, seed=seed + i, board=tuple(board))
        if eq is not None:
            eqs.append(eq)
    hero_eq = round(sum(eqs) / len(eqs), 4) if eqs else None
    return {'hero_equity': hero_eq, 'n_hero_combos': len(eqs),
            'n_villain_combos': len(vr), 'iters_por_combo': iters, 'board': list(board)}


# ----------------------------------------------------------------------------- COLUNA 2
# Resolução do GUIA_BASE no schema REAL (export do Oráculo, pousado na main):
#   tabelas_solver.json = {cap -> {tabela -> {proveniencia, colunas, linhas}}} (tabelas SOLVER
#       por textura/classe, com % por ação nas colunas);
#   exemplos_posflop.jsonl = linhas {cap,num,situacao,board,classe,mao,jogada,frequencia,
#       proveniencia,...} (exemplos por mão -> HEURÍSTICA(exemplo)).
_RANKV = {str(n): n for n in range(2, 10)}
_RANKV.update({'T': 10, 'J': 11, 'Q': 12, 'K': 13, 'A': 14})


def _pct(s):
    """'71%' -> 0.71; '0' -> 0.0; valores não-% devolvem None."""
    try:
        return round(float(str(s).strip().replace('%', '')) / 100.0, 4)
    except (TypeError, ValueError):
        return None


def _board_texture(board):
    """Flop (3 cartas 'As','7d'...) -> rótulo de textura das tabelas do guia:
    'Monotone' | 'Pareado' | 'A-alto' | 'K/Q-alto' | 'J/T-alto' | 'Baixo (9 ou menos)'.
    Devolve None se não for um flop de 3 cartas reconhecível."""
    cards = [c for c in (board or []) if isinstance(c, str) and len(c) >= 2]
    if len(cards) < 3:
        return None
    ranks = [c[0].upper() for c in cards[:3]]
    suits = [c[1].lower() for c in cards[:3]]
    if len(set(suits)) == 1:
        return 'Monotone'
    if len(set(ranks)) < 3:
        return 'Pareado'
    hi = max(_RANKV.get(r, 0) for r in ranks)
    if hi == 14:
        return 'A-alto'
    if hi in (13, 12):
        return 'K/Q-alto'
    if hi in (11, 10):
        return 'J/T-alto'
    return 'Baixo (9 ou menos)'


# Rótulos de AÇÃO do guia (PT, colunas de tabela e `jogada` de exemplo) -> chave canônica que
# `_fam` entende (preserva pequeno/grande como família 'bet'; o size viaja no rótulo/nota).
def _canon_action(label):
    r = str(label).strip().lower()
    if 'check-raise' in r or 'checkraise' in r or 'check raise' in r:
        return 'check_raise'
    if r in ('check',) or r.startswith('check'):
        return 'check'
    if 'aposta_pequena' in r or 'aposta pequena' in r or ('aposta' in r and 'pequen' in r):
        return 'bet_pequeno'
    if 'aposta_grande' in r or 'aposta grande' in r or ('aposta' in r and 'grand' in r):
        return 'bet_grande'
    if r.startswith('aposta') or r.startswith('bet') or 'aposta' in r:
        return 'bet'
    if r.startswith('raise') or 'aumenta' in r or r == 'raise':
        return 'raise'
    if r.startswith('fold') or 'desist' in r or 'fold' in r:
        return 'fold'
    if r.startswith('call') or 'paga' in r or r == 'call':
        return 'call'
    return r.replace(' ', '_')


class GuiaBase:
    """Resolve a distribuição de ações de referência de um nó, com proveniência.
    Carrega `tabelas_solver.json` / `exemplos_posflop.jsonl` se existirem; senão cai no
    módulo heurístico do projeto; senão GAP."""

    def __init__(self, tabelas=None, exemplos=None, dir_tentado=None):
        self.tabelas = tabelas or {}
        self.exemplos = exemplos or []
        self.dir_tentado = dir_tentado
        self.arquivos_presentes = bool(tabelas) or bool(exemplos)

    @classmethod
    def load(cls, guia_dir=None):
        """Carrega os arquivos do guia_base se presentes. guia_dir=None -> tenta o cwd e
        subpasta 'guia_base'. Ausência é registrada (achado válido), não é erro."""
        tabelas, exemplos = {}, []
        cands = [guia_dir] if guia_dir else ['.', 'guia_base', os.path.join('docs', 'guia_base')]
        tentado = []
        for d in cands:
            if not d:
                continue
            tentado.append(d)
            ft = os.path.join(d, 'tabelas_solver.json')
            fe = os.path.join(d, 'exemplos_posflop.jsonl')
            if os.path.exists(ft):
                try:
                    tabelas = json.loads(open(ft, encoding='utf-8').read())
                except (ValueError, OSError):
                    pass
            if os.path.exists(fe):
                try:
                    exemplos = [json.loads(l) for l in open(fe, encoding='utf-8') if l.strip()]
                except (ValueError, OSError):
                    pass
        return cls(tabelas=tabelas, exemplos=exemplos, dir_tentado=tentado)

    def resolve(self, spot_key, *, builtin=None):
        """spot_key -> {distribution, provenance, source, note}. `builtin` é um callable
        opcional (dist, source) p/ a heurística de módulo do projeto (ex. c-bet freq)."""
        node = self.tabelas.get(spot_key) if isinstance(self.tabelas, dict) else None
        if node and isinstance(node, dict) and node.get('distribution'):
            return {'distribution': node['distribution'], 'provenance': 'SOLVER',
                    'source': 'tabelas_solver.json', 'note': node.get('note')}
        for ex in self.exemplos:
            if ex.get('spot_key') == spot_key and ex.get('distribution'):
                return {'distribution': ex['distribution'], 'provenance': 'HEURÍSTICA',
                        'source': 'exemplos_posflop.jsonl', 'note': ex.get('note')}
        if builtin:
            b = builtin()
            if b and b.get('distribution'):
                return {'distribution': b['distribution'], 'provenance': 'HEURÍSTICA',
                        'source': b.get('source', 'módulo'), 'note': b.get('note')}
        return {'distribution': None, 'provenance': 'GAP', 'source': None,
                'note': 'guia_base ausente para este nó (tabelas_solver.json/'
                        'exemplos_posflop.jsonl não encontrados; sem módulo heurístico)'}

    # --- resolução no schema REAL do export (tabelas por capítulo / exemplos por mão) ---
    def resolve_query(self, query, *, builtin=None):
        """Resolve a coluna (2) a partir do schema REAL do guia_base.
        query['kind'] == 'tabela': lê tabelas_solver.json[cap][tabela], escolhe a LINHA pela
            textura do board (query['board']) ou por query['linha'] literal, e monta a
            distribuição das COLUNAS de ação (%). Proveniência = a da tabela (SOLVER).
        query['kind'] == 'exemplos': filtra exemplos_posflop.jsonl por cap + substrings
            (situacao_contem/classe_contem), agrega `jogada` (peso=frequencia se numérica,
            senão contagem) -> distribuição. Proveniência = HEURÍSTICA(exemplo).
        Sempre anexa query['nota_aprox'] (a APROXIMAÇÃO do mapeamento) à nota — nomeada, não
        suavizada. Cai no `resolve` legado (builtin) se os dados reais não cobrirem."""
        kind = (query or {}).get('kind')
        aprox = (query or {}).get('nota_aprox')
        if kind == 'tabela':
            res = self._from_tabela(query)
        elif kind == 'exemplos':
            res = self._from_exemplos(query)
        else:
            res = None
        if res and res.get('distribution'):
            if aprox:
                res['note'] = ('%s · APROX: %s' % (res.get('note') or '', aprox)).strip(' ·')
            return res
        # dados reais não cobriram -> cadeia legada (builtin/GAP), preservando a aproximação.
        fb = self.resolve(query.get('spot_key') if isinstance(query, dict) else None, builtin=builtin)
        if aprox and fb.get('note'):
            fb['note'] = '%s · (tentou schema real: %s)' % (fb['note'], aprox)
        return fb

    def _from_tabela(self, query):
        cap = self.tabelas.get(query.get('cap')) if isinstance(self.tabelas, dict) else None
        tab = cap.get(query.get('tabela')) if isinstance(cap, dict) else None
        if not isinstance(tab, dict) or not tab.get('colunas') or not tab.get('linhas'):
            return None
        cols = tab['colunas']
        alvo = query.get('linha') or _board_texture(query.get('board'))
        if not alvo:
            return None
        linha = next((ln for ln in tab['linhas'] if ln and str(ln[0]).strip() == str(alvo).strip()), None)
        if linha is None:
            return None
        dist = {}
        for col, val in zip(cols[1:], linha[1:]):      # cols[0] é o rótulo da linha (flop/mão)
            p = _pct(val)
            if p is None:
                continue
            dist[_canon_action(col)] = dist.get(_canon_action(col), 0.0) + p
        if not dist:
            return None
        return {'distribution': {k: round(v, 4) for k, v in dist.items()},
                'provenance': tab.get('proveniencia', 'SOLVER'),
                'source': 'tabelas_solver.json: %s/%s/linha=%s'
                          % (query.get('cap'), query.get('tabela'), alvo),
                'note': tab.get('nota')}

    def _from_exemplos(self, query):
        cap = query.get('cap')
        sc = (query.get('situacao_contem') or '').lower()
        cc = (query.get('classe_contem') or '').lower()
        hits, provs = [], set()
        for ex in self.exemplos:
            if cap is not None and ex.get('cap') != cap:
                continue
            if sc and sc not in str(ex.get('situacao', '')).lower():
                continue
            if cc and cc not in str(ex.get('classe', '')).lower():
                continue
            hits.append(ex)
            provs.add(ex.get('proveniencia'))
        if not hits:
            return None
        dist = {}
        for ex in hits:
            act = _canon_action(ex.get('jogada'))
            f = ex.get('frequencia')
            try:
                w = float(f)
            except (TypeError, ValueError):
                w = 1.0                                # frequencia ausente -> conta como 1 (categórico)
            dist[act] = dist.get(act, 0.0) + w
        total = sum(dist.values())
        if total <= 0:
            return None
        dist = {k: round(v / total, 4) for k, v in dist.items()}
        prov_txt = '/'.join(sorted(p for p in provs if p)) or 'exemplo'
        escopo = ('cap%s' % cap) if cap is not None else ('situação~%r' % sc)
        return {'distribution': dist, 'provenance': 'HEURÍSTICA',
                'source': 'exemplos_posflop.jsonl: %s, %d exemplos (prov subjacente: %s)'
                          % (escopo, len(hits), prov_txt),
                'note': 'distribuição agregada de exemplos (peso=frequencia ou contagem)'}


def cbet_builtin(hero_pos, hero_stack):
    """Referência HEURÍSTICA de c-bet vs BB do próprio projeto (`postflop_cbet_bb`),
    quando disponível. Converte a freq em distribuição {bet, check}. Provenância do nó
    é HEURÍSTICA (não é solve). Devolve None se o módulo/pos não cobre."""
    try:
        from postflop_cbet_bb import cbet_freq_vs_bb
        f = (cbet_freq_vs_bb(hero_pos, hero_stack) or {}).get('freq')
    except Exception:
        return None
    if not f:
        return None
    return {'distribution': {'bet': round(float(f), 3), 'check': round(1 - float(f), 3)},
            'source': 'postflop_cbet_bb.cbet_freq_vs_bb', 'note': 'freq c-bet vs BB por pos/stack'}


def preflop_reference_from_engine(result):
    """Referência (2) PRÉ-FLOP = a distribuição do NÓ consultado pelo motor (NVT Range Lab),
    com proveniência: validado => SOLVER/Nash; senão => APROXIMAÇÃO. É a referência que o
    motor LEU, antes dos overlays/pisos que a coluna (3) aplica."""
    mix = result.get('mix') or []
    dist = {}
    for it in mix:
        if isinstance(it, dict) and it.get('action'):
            dist[it['action']] = round(float(it.get('frequency') or it.get('freq') or 0.0), 3)
    validado = bool(result.get('validated'))
    prov = 'SOLVER/Nash' if validado else 'APROXIMAÇÃO'
    return {'distribution': dist or None,
            'provenance': 'SOLVER' if validado else 'HEURÍSTICA',
            'source': 'NVT Range Lab (pack) — nó consultado pelo motor',
            'note': 'proveniência do nó: %s (authority=%s)' % (prov, result.get('authority'))}


# ----------------------------------------------------------------------------- COLUNA 3
def engine_postflop(cenario):
    """Decisão do motor REAL pós-flop (consulta). cenario: dict com hero, board, etc."""
    import postflop_advisor as pa
    return pa.advise_postflop(
        cenario.get('table_state') or {}, cenario['hero'], cenario['board'],
        street=cenario.get('street'), mode=cenario.get('mode', 'chip_ev'),
        stage=cenario.get('stage', 'mid'), aggressor=cenario.get('aggressor'),
        villain_range=cenario.get('villain_range'), pot_type=cenario.get('pot_type'),
        villain_stats=cenario.get('villain_stats'), iters=cenario.get('iters', 3000),
        seed=cenario.get('seed', 0))


def engine_preflop(cenario, advisor):
    """Decisão do motor REAL pré-flop (consulta). Precisa de um `advisor` (PreflopAdvisor
    com pack carregado). call_off quando cenario['call_off']=True."""
    if advisor is None:
        return {'status': 'SEM_ADVISOR',
                'reason': 'pré-flop requer PreflopAdvisor(pack) — não carregado nesta execução'}
    if cenario.get('call_off'):
        c = cenario['call_off']
        return advisor.advise_call_off(
            hero_cards=cenario['hero'], hero_position=c['hero_position'],
            villain_position=c['villain_position'], stack_bb=c['stack_bb'],
            to_call_bb=c['to_call_bb'], pot_bb=c['pot_bb'], mode=cenario.get('mode', 'chip_ev'),
            stage=cenario.get('stage', 'mid'), shove_spot=c.get('shove_spot', 'open_shove'),
            villain_vs=c.get('villain_vs'), bounty_bb=c.get('bounty_bb'))
    return advisor.advise_from_reading(cenario['table_state'], cenario['hero'],
                                       mode=cenario.get('mode', 'chip_ev'),
                                       stage=cenario.get('stage', 'mid'))


# ----------------------------------------------------------------------------- DIFERENÇA
def _top(dist):
    if not dist:
        return None
    return max(dist.items(), key=lambda kv: kv[1])[0]


def _mixed(dist, thr=0.15):
    return dist and sum(1 for v in dist.values() if v >= thr) >= 2


def name_difference(col2, col3_action):
    """NOMEIA a diferença entre (3) [ação do motor] e (2) [topo da referência]."""
    if not col2 or col2.get('provenance') == 'GAP' or not col2.get('distribution'):
        return ('REFERÊNCIA_INDISPONÍVEL',
                '(2) indisponível (%s) — diferença não computável' %
                (col2.get('note') if col2 else 'sem referência'))
    dist = col2['distribution']
    top = _top(dist)
    if col3_action is None:
        return ('MOTOR_SEM_ACAO', 'motor não produziu ação; referência topo=%s' % top)
    if _same_fam(col3_action, top):
        if _mixed(dist):
            return ('SEGUE_TOPO_COLAPSANDO',
                    'motor segue o TOPO (%s) mas COLAPSA a mistura da referência %s para ação pura'
                    % (top, dist))
        return ('COINCIDE', 'motor (%s) coincide com o topo da referência (%s)' % (col3_action, top))
    return ('DIVERGE',
            'motor %s ONDE a referência tem topo %s (dist %s) — divergência de ação'
            % (col3_action, top, dist))


# ----------------------------------------------------------------------------- CONSULTA
def _col3_action(dec):
    if not isinstance(dec, dict):
        return None
    return dec.get('recommended') or dec.get('action')


def consultar(cenario, *, advisor=None, guia=None):
    """Monta as 3 colunas de um cenário + a diferença nomeada (3)×(2).

    cenario['tipo'] in {'postflop','preflop'}; demais campos conforme engine_*.
    cenario['equity'] = {'hero','villain','board'} (ranges p/ a coluna 1).
    cenario['spot_key'] + cenario['builtin'] (callable) alimentam a coluna 2 pós-flop.
    """
    guia = guia or GuiaBase.load()
    out = {'nome': cenario.get('nome'), 'tipo': cenario.get('tipo')}

    # COLUNA 1 — equity range×range
    eq = cenario.get('equity')
    out['col1_equity'] = (mc_equity_range_vs_range(
        eq['hero'], eq['villain'], board=eq.get('board', cenario.get('board', ())),
        iters=cenario.get('eq_iters', 1200), seed=cenario.get('seed', 0)) if eq else None)

    # COLUNA 3 — motor real
    if cenario.get('tipo') == 'preflop':
        dec = engine_preflop(cenario, advisor)
    else:
        dec = engine_postflop(cenario)
    out['col3_motor'] = dec
    act3 = _col3_action(dec)

    # COLUNA 2 — guia_base / referência.
    # Pré-flop com nó (`mix`): a referência é o nó do NVT Range Lab consultado pelo motor,
    # SALVO quando o cenário pede explicitamente o limiar chipEV (`col2_force_builtin`) — é
    # o caso do call-off PKO, onde a referência de contraste é a decisão chipEV PURA (sem
    # bounty), p/ que a diferença (3)×(2) exponha o alargamento por bounty.
    if (cenario.get('tipo') == 'preflop' and isinstance(dec, dict) and dec.get('mix')
            and not cenario.get('col2_force_builtin')):
        col2 = preflop_reference_from_engine(dec)
    elif cenario.get('guia_query'):
        col2 = guia.resolve_query(cenario['guia_query'], builtin=cenario.get('builtin'))
    else:
        col2 = guia.resolve(cenario.get('spot_key'), builtin=cenario.get('builtin'))
    out['col2_guia'] = col2

    # DIFERENÇA (3)×(2)
    code, texto = name_difference(col2, act3)
    out['diferenca'] = {'codigo': code, 'texto': texto, 'motor_acao': act3,
                        'referencia_topo': _top(col2.get('distribution'))}
    return out
