"""Registro de DESEMPENHO em torneios (métricas futuras). Append-only JSONL.

Ao cair de um torneio, a rotina fecha a mesa (clica 'Sair') e registra aqui o
resultado para análise posterior (ITM%, posição média, campo, e ROI). Não captura
nem clica; só grava. Puro/testável.

────────────────────────────────────────────────────────────────────────────────────────
SCHEMA (torneios.jsonl — append-only, 1 objeto JSON por linha)
────────────────────────────────────────────────────────────────────────────────────────
Alinhado ao contrato do painel (session_summary): o cálculo de ROI/winrate (henrique_stats.py,
OUTRO agente) lê estes campos; aqui só os PRODUZIMOS. "null" é tolerado (o agregador conta só o
que existe); invested/rebuys/addons são SEMPRE gravados de forma consistente p/ cálculo futuro.

  event        str     "tournament_end"
  ts           str     ISO-8601 UTC de quando foi gravado
  room         str     "PPPoker" (segmenta a sala no painel multiplataforma)
  tournament   str|None  nome do torneio    | name alias de `tournament` (contrato do painel)
  series       str|None  série/clube
  mode         str|None  "pko" | "regular" | None
  currency     str     unidade do dinheiro (PPPoker play money = "ppcoin" por padrão)
  buyin        num|None custo da inscrição          | rebuys int  | rebuy_cost num|None
  addons       int      nº de add-ons               | addon_cost num|None
  invested     num|None buyin + rebuys*rebuy_cost + addons*addon_cost (None só se buyin faltar)
  prize        num|None prêmio recebido (reaproveita MttRankInfo.current_reward_ppcoins da FT)
  bounty       num|None cash de bounty/KO acumulado (PKO)
  kos          int|None cabeças/KOs
  profit       num|None (prize + bounty) - invested; None quando falta todo dado de $
  ranking      str|None "posição/campo" cru (ex.: "65/272")
  placed       int|None posição final  | rank alias de `placed` (contrato do painel)
  field        int|None tamanho do campo
  places_paid  int|None lugares pagos (p/ ITM exato quando houver; reaproveita MttRankInfo)
  itm          bool|None entrou no dinheiro (placed<=places_paid; senão ~20% do campo)
  reached_ft   bool|None chegou à mesa final (<=9 vivos em algum momento)
  result       str     "busted" | "itm" | "won" | ...
  action       str     "closed_via_sair" | "closed_via_x" | "detected_dry_run"
  closed       bool|None a mesa foi de fato fechada (confirmado)
  table_key    str|None chave da mesa

Campos `extra` (ex.: reached_ft/itm_live/min_left) são mesclados por cima. RETROCOMPAT: as chaves
LEGADAS (placed/field/itm/ranking/buyin/...) continuam presentes com o mesmo significado, então
qualquer leitor do jsonl antigo segue funcionando.
"""
import json
import os
import re
from datetime import datetime, timezone

try:                                     # P-2: ancora o default numa RAIZ determinística
    from app_paths import anchor as _anchor
except Exception:                        # fallback: comportamento legado (relativo ao CWD)
    def _anchor(p):
        return p

# ANCORADO (P-2): antes relativo ao CWD. Agora casa com a raiz do app (base_dir/NVT_HOME)
# e com o mesmo arquivo que o painel lê (painel.METRICS_FILE = base_dir/logs/metrics/...).
DEFAULT_LOG = _anchor(os.path.join('logs', 'metrics', 'torneios.jsonl'))
_RANK = re.compile(r'(\d{1,6})\s*/\s*(\d{1,6})')


def parse_ranking(ranking):
    """'65/272' -> (65, 272); None/ilegível -> (None, None)."""
    if not ranking:
        return None, None
    m = _RANK.search(str(ranking))
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def fields_from_rank_info(info):
    """REUSA a percepção de FT (mtt_rank.MttRankInfo) p/ extrair placed/field/places_paid/prize REAIS
    do broadcast MttMyRankInfoBRC. `info` = MttRankInfo (ou None). PURA; só devolve o que for > 0."""
    if info is None:
        return {}
    out = {}
    rank = _num(getattr(info, 'rank', None))
    field = _num(getattr(info, 'total_player_num', None))
    places = _num(getattr(info, 'itm_player_num', None))
    reward = _num(getattr(info, 'current_reward_ppcoins', None))
    if rank:
        out['placed'] = int(rank)
    if field:
        out['field'] = int(field)
    if places:
        out['places_paid'] = int(places)
    if reward:
        out['prize'] = reward
    return out


def _itm(placed, places_paid, field):
    """ITM: placed<=places_paid quando houver lugares pagos; senão ~20% do campo (heurística legada)."""
    if isinstance(placed, int) and isinstance(places_paid, int) and places_paid > 0:
        return placed <= places_paid
    if isinstance(placed, int) and isinstance(field, int) and field > 0:
        return placed <= max(1, field // 5)
    return None


def record_tournament_end(*, ranking=None, tournament=None, series=None, buyin=None,
                          mode=None, result='busted', action='closed_via_sair',
                          closed=None, table_key=None, extra=None,
                          room='PPPoker', tournament_id=None, player_id=None, prize=None,
                          bounty=None, kos=None, rebuys=0, rebuy_cost=None, addons=0,
                          addon_cost=None, places_paid=None, rank_info=None,
                          currency='ppcoin', path=DEFAULT_LOG, now=None):
    """Acrescenta uma linha JSON ao log de métricas e devolve o registro.

    `ranking` = 'posição/campo' (ex.: '65/272'). `closed` = a mesa foi de fato fechada
    (confirmado). `now` injetável p/ teste. `rank_info` = MttRankInfo (percepção de FT): quando
    dado, PREENCHE placed/field/places_paid/prize REAIS (reaproveita o que mtt_rank lê), sem
    sobrescrever um valor já passado explicitamente. Dinheiro ausente -> fica None, MAS
    invested/rebuys/addons são gravados consistentes p/ o ROI acender assim que o prêmio chegar.

    PONTE p/ o NVT Tracker: se `room`+`tournament_id`+`player_id` vierem, reporta
    colocação/field/prêmio ao ledger de torneios (best-effort, nunca quebra a rotina).
    O `prize` costuma chegar DEPOIS (captura do banner) — o ledger é idempotente e
    preserva os campos já gravados, então pode-se reportar em 2 tempos."""
    placed, field = parse_ranking(ranking)
    # REUSO da percepção de FT: só preenche o que o chamador NÃO forneceu (explícito vence).
    ri = fields_from_rank_info(rank_info)
    if placed is None:
        placed = ri.get('placed')
    if field is None:
        field = ri.get('field')
    if places_paid is None:
        places_paid = ri.get('places_paid')
    if prize is None:
        prize = ri.get('prize')

    bi = _num(buyin)
    rebuys = int(rebuys or 0)
    addons = int(addons or 0)
    invested = None
    if bi is not None:
        invested = bi + (_num(rebuy_cost) or 0) * rebuys + (_num(addon_cost) or 0) * addons
    prize_n, bounty_n = _num(prize), _num(bounty)
    profit = None
    if invested is not None or prize_n is not None or bounty_n is not None:
        profit = (prize_n or 0) + (bounty_n or 0) - (invested or 0)

    row = dict(ts=(now or (lambda: datetime.now(timezone.utc).isoformat()))(),
               event='tournament_end', room=room, tournament=tournament, name=tournament,
               series=series, mode=mode, currency=currency,
               buyin=bi, rebuys=rebuys, rebuy_cost=_num(rebuy_cost),
               addons=addons, addon_cost=_num(addon_cost), invested=invested,
               prize=prize_n, bounty=bounty_n, kos=(int(kos) if isinstance(kos, int) else None),
               profit=profit, result=result, ranking=ranking,
               placed=placed, rank=placed, field=field, places_paid=places_paid,
               itm=_itm(placed, places_paid, field),
               reached_ft=None, action=action, closed=closed, table_key=table_key)
    if extra:
        row.update(extra)
    # ponte captura -> ledger do NVT Tracker (opcional, best-effort)
    if room and tournament_id and player_id:
        try:
            from ledger_bridge import report_tournament_end as _led_report
            _led_report(room, tournament_id, player_id, rank=placed, field=field,
                        prize=prize_n, name=tournament)
        except Exception:
            pass
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + '\n')
    return row
