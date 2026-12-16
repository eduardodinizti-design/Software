"""Shadow Mode / Monitoring — compara, em tempo real, a DECISÃO do Henrique com o range
ideal do solver (GTO) e sinaliza quando o 'Cérebro' sai dos trilhos na sessão.

Para cada decisão na vez do hero, registra um DecisionRecord (spot, nó, sugestão
GTO = ação recomendada do nó validado, ação de fato tomada, autoridade do B04) e
classifica a disparidade. Acumula um sinal rolante de saúde da sessão. Append-only
em JSONL (`logs/shadow/decisoes.jsonl`) p/ o componente de Auditoria ler.

Veredito:
  segue_gto          nó VALIDADO + ação == recomendada (segue o solver duro).
  segue_referencia   ação == recomendada, mas o nó é REFERÊNCIA/aproximação (authority
                     REFERENCE / POSTFLOP_FRACTION / não-validado): o motor SEGUIU o
                     conselho, só não havia nó duro. É saudável — NÃO é "fora dos trilhos".
  desvio_seguro      ação != recomendada, mas é piso de segurança (fold/check de
                     autoridade SAFETY_*/call-off) — desvio conhecido, sem risco.
  fora_dos_trilhos   COMPROMETEU ficha (call/raise/all_in) CONTRA a recomendação, OU
                     comprometeu SEM recomendação alguma -> o motor saiu dos trilhos.
  sem_no             abstenção / sem nó / sem ação.

Calibração 28/11 (de-ruído do alarme): antes, QUALQUER ação com nó não-validado que
comprometesse ficha virava `fora_dos_trilhos`, mesmo quando o bot COINCIDIA com a
recomendação de referência (gto=call & bot=call; gto=bet & bot=bet). Esses eram ARTEFATO
(a maioria dos 31 "fora dos trilhos" da amostra). Agora essa coincidência é `segue_referencia`
e `fora_dos_trilhos` fica reservado a divergência que comitou ficha (ou commit sem conselho).

RETROCOMPATIBILIDADE: linhas JÁ gravadas conservam o veredito antigo (load_recent lê como
está, não re-classifica). Só registros NOVOS recebem o veredito calibrado.

PURO: não captura tela nem clica; só recebe o que o operador reporta e grava.
"""
import json
import os
import re
from collections import deque
from datetime import datetime, timezone

DEFAULT_LOG = os.path.join('logs', 'shadow', 'decisoes.jsonl')

_COMMIT = ('call', 'raise', 'bet', 'all_in')
_NONCOMMIT = ('fold', 'check')
_AGGRO = ('raise', 'bet', 'all_in')

# Rótulo do cérebro -> FAMÍLIA canônica de ação. ESPELHA suprema_act._FAM_* (fonte da verdade):
# three_bet/four_bet/squeeze/isolate/open_raise = raise; limp/overlimp/complete = call;
# shove/open_shove/jam = all_in. SEM isto, o cérebro recomendando 'three_bet' e o bot executando
# 'raise' (ou 'limp' vs 'call') caía em `fora_dos_trilhos` FALSO — a MESMA ação com rótulos
# diferentes era contada como desvio e POLUÍA a auditoria (bug 02/12: 3/3 "fora" eram falsos).
_FAM_MAP = {
    'fold': 'fold', 'check': 'check',
    'call': 'call', 'limp': 'call', 'overlimp': 'call', 'complete': 'call',
    'raise': 'raise', 'raises': 'raise', 'bet': 'raise', 'bets': 'raise', 'open_raise': 'raise',
    'open': 'raise', 'min_raise': 'raise', 'reraise': 'raise', '3bet': 'raise', '4bet': 'raise',
    '5bet': 'raise', 'three_bet': 'raise', 'four_bet': 'raise', 'five_bet': 'raise',
    'squeeze': 'raise', 'isolate': 'raise', 'iso': 'raise',
    'all_in': 'all_in', 'allin': 'all_in', 'open_shove': 'all_in', 'shove': 'all_in', 'jam': 'all_in',
}


def _norm_fam(a):
    """Rótulo de ação -> família canônica (fold/check/call/raise/all_in). Rede de segurança por
    substring p/ variantes não catalogadas; desconhecido devolve o próprio (comparação literal)."""
    if not a:
        return None
    r = a.lower().replace('-', '_')
    if r in _FAM_MAP:
        return _FAM_MAP[r]
    if any(k in r for k in ('shove', 'jam', 'allin', 'all_in')):
        return 'all_in'
    if any(k in r for k in ('raise', 'bet', 'squeeze', 'iso')):
        return 'raise'
    if 'limp' in r or 'complete' in r:
        return 'call'
    return r

# Kill-switch do Shadow Mode: LIGADO por padrão (a instrumentação tem de armar em TODA
# sessão). Para DESLIGAR, defina NVT_SHADOW em {0,off,false,no,nao,disable}. Nunca é preciso
# ligar nada — o default já grava. (LEI: o kill-switch é p/ DESLIGAR, não p/ ligar.)
_OFF_VALUES = frozenset({'0', 'off', 'false', 'no', 'nao', 'n', 'disable', 'disabled'})


def monitor_enabled(env=None):
    """O Shadow Mode deve gravar? True por padrão; False só se NVT_SHADOW for um valor de
    desligamento explícito. Centraliza o kill-switch p/ Suprema e PPPoker usarem o MESMO sinal."""
    env = env if env is not None else os.environ
    val = str(env.get('NVT_SHADOW', '') or '').strip().lower()
    return val not in _OFF_VALUES


def _same_family(act, gto):
    """A ação executada SEGUE a recomendação? Normaliza AMBOS os rótulos p/ família canônica
    (three_bet==raise, limp==call, open_shove==all_in) e compara. raise/all_in continuam
    intercambiáveis: a mesma intenção de AGRESSÃO; o size/all-in concreto é da camada de execução."""
    if not act or not gto:
        return False
    na, ng = _norm_fam(act), _norm_fam(gto)
    if na == ng:
        return True
    return na in ('raise', 'all_in') and ng in ('raise', 'all_in')


def classify_decision(rec):
    """Veredito da disparidade Henrique×GTO (ver módulo). Usa gto_recommended (sugestão
    do nó), bot_action (executada), validated e authority."""
    gto = (rec.get('gto_recommended') or '').lower() or None
    act = (rec.get('bot_action') or '').lower() or None
    authority = (rec.get('authority') or '').upper()
    if act is None:
        return 'sem_no'
    follows = _same_family(act, gto)                    # a ação COINCIDE com a recomendação?
    if rec.get('validated') and gto is not None:
        if follows:
            return 'segue_gto'
        # Ação difere da recomendação VALIDADA.
        if act in _NONCOMMIT and authority.startswith('SAFETY'):
            return 'desvio_seguro'
        return 'fora_dos_trilhos'                       # desviou comprometendo o nó validado
    # Sem nó validado (REFERENCE / POSTFLOP_FRACTION / aproximação):
    if follows:
        return 'segue_referencia'                       # SEGUIU a referência — saudável, não é desvio
    if act in _COMMIT and authority not in ('VALIDATED', 'CALL_OFF'):
        return 'fora_dos_trilhos'                       # comitou ficha CONTRA a referência (ou sem conselho)
    if act in _NONCOMMIT:
        return 'desvio_seguro'                          # piso seguro sem nó
    return 'sem_no'


def make_record(*, frame=None, table=None, hero_cards=None, position=None,
                stack_bb=None, to_call_bb=None, spot=None, node_id=None,
                validated=None, gto_status=None, gto_recommended=None,
                bot_action=None, authority=None, result_state=None, click_result=None,
                anticollision=None, ts=None):
    # click_result (A1, 15/12): resultado REAL do clique quando result_state='EXECUTED' (dict do executor:
    # action/clicked/reason). None quando só planejada/abortada ('PLAN'). Opcional -> compat com callers antigos.
    rec = dict(ts=ts or datetime.now(timezone.utc).isoformat(), frame=frame, table=table,
               hero_cards=hero_cards, position=position, stack_bb=stack_bb,
               to_call_bb=to_call_bb, spot=spot, node_id=node_id, validated=validated,
               gto_status=gto_status, gto_recommended=gto_recommended,
               bot_action=bot_action, authority=authority, result_state=result_state,
               click_result=click_result)
    # anticollision (F12, 16/12): CAMPO de telemetria SÓ-LOG — presença de 🔴 amigo/time na mesa/
    # na mão + ação do herói contra ele (ver anticollision_log.anticollision_field). Instrumentação
    # PURA: NÃO entra em classify_decision (verdict abaixo é calculado sem ele) e NÃO toca a decisão.
    # Omitido-quando-None -> linhas sem parceiro ficam byte-idênticas ao formato anterior.
    if anticollision is not None:
        rec['anticollision'] = anticollision
    rec['verdict'] = classify_decision(rec)
    return rec


class ShadowMonitor:
    """Monitor em tempo real: grava cada decisão e mantém um sinal rolante de saúde
    (quantos 'fora_dos_trilhos' nas últimas `window` decisões)."""

    def __init__(self, path=DEFAULT_LOG, *, window=20, warn=2, off=4, sink=None,
                 max_bytes=50_000_000, backups=2):
        self.path = path
        self._recent = deque(maxlen=window)
        self.warn, self.off = warn, off
        self._sink = sink                              # callable(record) opcional (overlay/print)
        # D16: rotação por tamanho p/ o jsonl não crescer sem limite em sessões de horas.
        self.max_bytes = int(max_bytes) if max_bytes else 0
        self.backups = max(1, int(backups))

    def _rotate_if_needed(self):
        """Rotaciona o jsonl quando passa de max_bytes: path -> path.1 -> ... -> path.N
        (o mais antigo é descartado). Nunca levanta: rotação é best-effort."""
        if not (self.max_bytes and self.path) or not os.path.exists(self.path):
            return
        try:
            if os.path.getsize(self.path) < self.max_bytes:
                return
        except OSError:
            return
        for i in range(self.backups, 0, -1):          # do mais antigo p/ o mais novo
            src = self.path if i == 1 else '%s.%d' % (self.path, i - 1)
            dst = '%s.%d' % (self.path, i)
            if os.path.exists(src):
                try:
                    os.replace(src, dst)              # sobrescreve o backup mais antigo
                except OSError:
                    pass

    def observe(self, **fields):
        """Registra UMA decisão (campos de make_record). Grava no JSONL, atualiza o
        rolante e devolve (record, health)."""
        rec = make_record(**fields)
        if self.path:
            directory = os.path.dirname(self.path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            self._rotate_if_needed()
            with open(self.path, 'a', encoding='utf-8') as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
        self._recent.append(rec['verdict'])
        if self._sink:
            try:
                self._sink(rec)
            except Exception:                          # noqa: BLE001
                pass
        return rec, self.health()

    def health(self):
        """{status, off_rails, deviations, references, window, recent}. status: on_rails|warning|
        off_rails. SÓ `fora_dos_trilhos` escala o alarme — `segue_referencia` é saudável (seguiu o
        conselho) e NÃO conta como desvio, senão o alarme volta a ser poluído pelos artefatos."""
        off = sum(v == 'fora_dos_trilhos' for v in self._recent)
        dev = sum(v in ('fora_dos_trilhos', 'desvio_seguro') for v in self._recent)
        refs = sum(v == 'segue_referencia' for v in self._recent)
        status = 'off_rails' if off >= self.off else ('warning' if off >= self.warn else 'on_rails')
        return dict(status=status, off_rails=off, deviations=dev, references=refs,
                    window=len(self._recent), recent=list(self._recent))


def load_recent(path=DEFAULT_LOG, n=10):
    """Últimas `n` decisões do JSONL (mais recente por último)."""
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    return rows[-n:]


# --------- backfill: extrai decisões do log de stdout do operador ---------
_CEREBRO = re.compile(
    r"\[(?P<frame>\d+)\] CEREBRO m(?P<table>\S+) hero=(?P<hero>\[[^\]]*\]|None) "
    r"pos=(?P<pos>\S+) to_call=(?P<tocall>\S+) bets=.*? \| spot=(?P<spot>\S+) "
    r"node=(?P<node>\S+) val=(?P<val>\S+) eq=\S+ req=\S+ -> (?P<status>\w+) (?P<tail>.*)")
_AGIU = re.compile(r"\[(?P<frame>\d+)\] >>> AGIU: (?P<action>\w+) .*?autoridade=(?P<auth>\w+) estado=(?P<state>\w+)")
_RAISE = re.compile(r"\[(?P<frame>\d+)\] >>> RAISE sequencia: preset (?P<preset>\S+) confirmado=(?P<ok>\w+)")
_FALL = re.compile(r"\[(?P<frame>\d+)\] >>> FALLBACK anti-freeze: (?P<action>\w+) \| autoridade=(?P<auth>\w+)")


def _bool(s):
    return {'true': True, 'false': False}.get(str(s).lower())


def parse_operator_log(text):
    """Extrai DecisionRecords das linhas CEREBRO + AGIU/RAISE/FALLBACK (mesma frame)
    do stdout do operador. Útil p/ popular o Shadow Mode com decisões REAIS de uma
    sessão. Ignora CEREBRO sem cartas (hero=None)."""
    by_frame = {}
    order = []
    for line in text.splitlines():
        m = _CEREBRO.search(line)
        if m and m.group('hero') != 'None':
            fr = m.group('frame')
            status = m.group('status')
            tail = m.group('tail').strip()
            try:
                cards = json.loads(m.group('hero').replace("'", '"'))
            except ValueError:
                cards = None
            node = m.group('node') if m.group('node') != 'None' else None
            stack = None
            if node:
                parts = node.split('|')
                if len(parts) > 2 and parts[2].isdigit():
                    stack = int(parts[2])
            rec = dict(frame=int(fr), table=m.group('table'), hero_cards=cards,
                       position=m.group('pos'),
                       to_call_bb=None if m.group('tocall') == 'None' else m.group('tocall'),
                       spot=m.group('spot') if m.group('spot') != 'None' else None,
                       node_id=node, stack_bb=stack, validated=_bool(m.group('val')),
                       gto_status=status,
                       gto_recommended=tail if status == 'ADVICE' else None,
                       bot_action=None, authority=None, result_state=None)
            by_frame[fr] = rec
            order.append(fr)
            continue
        for rx, kind in ((_AGIU, 'agiu'), (_RAISE, 'raise'), (_FALL, 'fall')):
            m = rx.search(line)
            if not m:
                continue
            fr = m.group('frame')
            rec = by_frame.get(fr)
            if rec is None:
                break
            if kind == 'agiu':
                rec['bot_action'] = m.group('action').lower()
                rec['authority'] = m.group('auth')
                rec['result_state'] = m.group('state')
            elif kind == 'raise':
                rec['bot_action'] = 'all_in' if m.group('preset').upper().startswith('ALL_IN') else 'raise'
                rec['authority'] = rec['authority'] or 'VALIDATED'
            elif kind == 'fall' and rec.get('bot_action') is None:
                rec['bot_action'] = m.group('action').lower()
                rec['authority'] = m.group('auth')
            break
    return [make_record(**by_frame[fr]) for fr in order if fr in by_frame]
