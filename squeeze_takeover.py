"""TAKEOVER do PILOTO squeeze (Despacho D3, Camille 14/12) — CONSTRUÍDO atrás da flag,
default OFF. Implementa o `CONTRATO_TAKEOVER_PILOTO_SQUEEZE_2026-12-14.md`.

Camada FINA e SEPARADA sobre a decisão do cérebro (`advise_from_reading`). Enquanto OFF
(default de produção), é NO-OP: a decisão viva fica IDÊNTICA (final == base). Só quando
`armed` E homologado E o spot é inequivocamente squeeze E há política amostrável, a AÇÃO
final passa a ser a AÇÃO AMOSTRADA da política — reusando `squeeze_shadow.sample_action` e a
MESMA semente por spot (`squeeze_shadow._spot_seed`), para casar com o que a sombra loga.

Fail-closed por construção: QUALQUER dúvida/exceção → cérebro antigo (base). A sombra
(`squeeze_shadow.py`, log-only) continua existindo e logando por baixo; este módulo NÃO a
altera. Size/sizing continua vindo do cérebro (LEI: nunca chutar size) — o takeover escolhe
só a AÇÃO da família.

Controles de RUNTIME (env, lidos uma vez por decisão):
- `NVT_TAKEOVER_KILL` (global): ligado → TODO takeover volta ao cérebro antigo. Verificado
  ANTES da flag por família. Precedência: kill > flag-família > homologação > amostragem.
- `NVT_TAKEOVER_SQUEEZE`: off (default) | shadow | armed. Por FAMÍLIA (não liga outras).

Porta de HOMOLOGAÇÃO (§7) — NÃO é env var; é ARTEFATO AUDITÁVEL versionado:
- `takeover_homolog.json` (commitado no repo): registro por família
  {homologado, data, por, evidencia, nota}. `armed` sem homologação registrada — arquivo
  ausente, família ausente, ou `homologado:false` — é REJEITADO → cai p/ shadow com caveat
  `TAKEOVER_NAO_HOMOLOGADO`. Nasce com squeeze `homologado:false`: homologar é ato da Camille
  após o replay do auditor, e fica registrado (quem/quando/evidência), não numa variável de
  ambiente efêmera.

Log base×final em `logs/shadow/squeeze_takeover.jsonl` (append-only) p/ o auditor medir
frequência de takeover, motivos de fallback e "zero surpresa".
"""
import json
import os
import squeeze_shadow
from datetime import datetime, timezone

DEFAULT_LOG = os.path.join('logs', 'shadow', 'squeeze_takeover.jsonl')
# Registro de homologação VERSIONADO (commitado no repo, ao lado deste módulo).
DEFAULT_HOMOLOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'takeover_homolog.json')
FAMILY = 'squeeze'

_TRUE = frozenset({'1', 'on', 'true', 'yes', 'sim', 's', 'y', 'armed', 'arm', 'armado'})

# contador de exceções engolidas (fail-closed CONTADO — padrão de sombra §6 do contrato)
_exception_count = 0


def exception_count():
    return _exception_count


def reset_exception_count():
    global _exception_count
    _exception_count = 0


def _truthy(val):
    return str(val or '').strip().lower() in _TRUE


def kill_active(env=None):
    """Kill switch global ligado? (freio de emergência, acima de tudo)."""
    env = env if env is not None else os.environ
    return _truthy(env.get('NVT_TAKEOVER_KILL'))


def flag_state(env=None):
    """Estado da flag POR FAMÍLIA do squeeze: 'off' (default) | 'shadow' | 'armed'."""
    env = env if env is not None else os.environ
    v = str(env.get('NVT_TAKEOVER_SQUEEZE', '') or '').strip().lower()
    if v == 'shadow':
        return 'shadow'
    if v in _TRUE:
        return 'armed'
    return 'off'


def load_homolog(path=DEFAULT_HOMOLOG):
    """Lê o registro de homologação versionado. Fail-closed: qualquer problema → {}."""
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
        fams = data.get('familias') if isinstance(data, dict) else None
        return fams if isinstance(fams, dict) else {}
    except Exception:   # noqa: BLE001 — arquivo ausente/ilegível ⇒ nada homologado
        return {}


def is_homologated(family=FAMILY, path=DEFAULT_HOMOLOG):
    """A família foi homologada p/ takeover? (porta §7 do contrato). NÃO é env var: lê o
    REGISTRO VERSIONADO `takeover_homolog.json`. Default: NÃO (arquivo ausente, família
    ausente, ou `homologado:false` ⇒ False). Fail-closed por construção."""
    entry = load_homolog(path).get(family)
    if not isinstance(entry, dict):
        return False
    return entry.get('homologado') is True


def _seed_for(spot, table_state, hero_cards):
    """MESMA semente por spot que a sombra usa (reprodutível; casa com sampled_action logado)."""
    table_state = table_state or {}
    positions = table_state.get('positions') or {}
    hero_pos = positions.get('hero')
    hero_seat = (table_state.get('seats') or {}).get('hero') or {}
    stack_bb = hero_seat.get('stack_bb')
    return squeeze_shadow._spot_seed(hero_cards=hero_cards, hero_pos=hero_pos,
                                     stack_bb=stack_bb, spot=spot)


def decide(r, *, spot, table_state=None, hero_cards=None, mode=None, stage=None, env=None,
           homolog_path=DEFAULT_HOMOLOG):
    """Decide PURAMENTE (sem gravar, sem mutar `r`) o veredito do takeover. Devolve o
    DecisionRecord base×final: {familia, flag_estado, base, final, tomou_controle,
    motivo_fallback, seed, policy, ...}. `final == base` sempre que NÃO assume o controle.

    Ordem do contrato (§9): kill > flag==armed > homologado > squeeze inequívoco + política
    amostrável > amostragem. Qualquer "não" → fallback ao cérebro antigo (base)."""
    base = r.get('recommended') if isinstance(r, dict) else None
    state = flag_state(env)
    rec = {
        'ts': datetime.now(timezone.utc).isoformat(),
        'kind': 'takeover',
        'familia': FAMILY,
        'flag_estado': state,
        'mode': mode,
        'stage': stage,
        'base': base,
        'final': base,              # default: fallback total ao cérebro antigo
        'tomou_controle': False,
        'motivo_fallback': None,
        'seed': None,
        'policy': None,
    }
    # 1) kill switch — ANTES da flag por família
    if kill_active(env):
        rec['motivo_fallback'] = 'kill_switch'
        return rec
    # 2) flag por família
    if state != 'armed':
        rec['motivo_fallback'] = 'flag_%s' % state   # flag_off (default) | flag_shadow
        return rec
    # 3) homologação (porta §7): armed sem homologação REGISTRADA (arquivo versionado) é
    #    REJEITADO -> shadow + caveat. A homologação é artefato auditável, não env var.
    if not is_homologated(FAMILY, homolog_path):
        rec['motivo_fallback'] = 'nao_homologado'
        rec['rejeitado_armed'] = True
        return rec
    # 4) spot inequivocamente squeeze + status ADVICE + política amostrável
    if not isinstance(r, dict) or r.get('status') != 'ADVICE':
        rec['motivo_fallback'] = 'status_%s' % (r.get('status') if isinstance(r, dict) else 'nao_dict')
        return rec
    if not squeeze_shadow.is_squeeze_spot(spot):
        rec['motivo_fallback'] = 'spot_nao_squeeze'
        return rec
    mix = squeeze_shadow._normalize_mix(r.get('mix'))
    if not mix:
        rec['motivo_fallback'] = 'mix_nao_amostravel'
        return rec
    # 5) amostragem NO NÓ (mesma semente da sombra)
    seed = _seed_for(spot, table_state, hero_cards)
    sampled = squeeze_shadow.sample_action(mix, seed)
    rec['seed'] = seed
    rec['policy'] = mix
    # sanidade: a ação amostrada tem de pertencer à família (às ações da política)
    if sampled is None or sampled not in {it['action'] for it in mix}:
        rec['motivo_fallback'] = 'amostra_fora_familia'
        return rec
    rec['final'] = sampled
    rec['tomou_controle'] = True
    return rec


def _write(rec, path):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + '\n')


def apply(r, *, spot, table_state=None, hero_cards=None, mode=None, stage=None,
          env=None, path=DEFAULT_LOG, log=True, homolog_path=DEFAULT_HOMOLOG):
    """Aplica o takeover sobre `r` (a decisão viva) conforme o contrato. Devolve `r`.

    - Default OFF (produção): NO-OP — `r` fica IDÊNTICO (recommended/mix/sizing intactos).
    - `armed` + homologado + squeeze amostrável: substitui `r['recommended']` pela AÇÃO
      amostrada (size continua do cérebro); carimba caveat `TAKEOVER_SQUEEZE_ARMADO`.
    - `armed` sem homologação: NÃO assume; carimba caveat `TAKEOVER_NAO_HOMOLOGADO`.
    - Qualquer exceção: ENGOLIDA e CONTADA; `r` volta ao cérebro antigo (base). Fail-closed.

    Grava o registro base×final (quando `log`), p/ o auditor. NUNCA levanta."""
    global _exception_count
    try:
        rec = decide(r, spot=spot, table_state=table_state, hero_cards=hero_cards,
                     mode=mode, stage=stage, env=env, homolog_path=homolog_path)
        if isinstance(r, dict):
            if rec.get('tomou_controle'):
                r['recommended'] = rec['final']
                cav = r.get('caveats')
                if isinstance(cav, list):
                    cav.append('TAKEOVER_SQUEEZE_ARMADO')
            elif rec.get('motivo_fallback') == 'nao_homologado':
                cav = r.get('caveats')
                if isinstance(cav, list) and 'TAKEOVER_NAO_HOMOLOGADO' not in cav:
                    cav.append('TAKEOVER_NAO_HOMOLOGADO')
        if log and path:
            _write(rec, path)
        return r
    except Exception:   # noqa: BLE001 — takeover NUNCA derruba/espúrio a decisão viva
        _exception_count += 1
        return r        # fail-closed: cérebro antigo (base)


def load_records(path=DEFAULT_LOG):
    """Registros base×final do JSONL (mais recente por último)."""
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
    return rows
