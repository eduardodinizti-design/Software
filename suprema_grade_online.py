"""IMPORTAÇÃO DA GRADE DO DIA DA SUPREMA direto do site oficial.

O site supremapoker.com.br/torneios monta a tabela "Grade do dia" a partir de uma
API JSON PÚBLICA (sem login):

    GET https://api.pokerbyte.com.br/mtt/list/106/all/AAAA-MM-DD/guaranteed/desc
        -> {"data": [ {torneio}, ... ]}   (106 = liga "Suprema")

Cada torneio traz, estruturado, exatamente o que a grade do Henrique precisa:
    name  date(ISO UTC, início)  late(ISO UTC, fim do registro)  buyin(R$)
    guaranteed(GTD)  type(NLH/PLO5/PLO4)  isKO  stack  tournament(série)  status

Este módulo é a camada de BUSCA + NORMALIZAÇÃO. O núcleo (`normalize`) é PURO
(sem rede, sem relógio) — recebe as linhas cruas e devolve dicts prontos para o
`grade_store.add` / `grade_store.import_day`. A busca (`fetch_raw`) isola o I/O de
rede e é injetável, para os testes rodarem offline sobre o fixture real.

METODOLOGIA: nada é inventado. Linha sem horário de início válido é DESCARTADA com
motivo (reportável), nunca "chuta" um horário. Falha de rede NÃO explode: devolve
lista vazia + erro, e o chamador decide o que mostrar.

Convenção de fuso: a Suprema opera no horário de Brasília (UTC-3, sem horário de
verão desde 2019). `TZ_BRASILIA` é fixo -3; override possível para teste.
"""
import datetime
import json
import urllib.request

URL_TEMPLATE = "https://api.pokerbyte.com.br/mtt/list/106/all/{date}/guaranteed/desc"
LIGA_SUPREMA = "106"
PLATFORM = "Suprema"
SOURCE = "suprema_online"
TZ_BRASILIA = datetime.timezone(datetime.timedelta(hours=-3))

# Faixas de buy-in (R$) — decisão do Eduardo (15/12): Micro <=40, Low 41..80.
BAND_MICRO_MAX = 40
BAND_LOW_MAX = 80


def band_for(buyin):
    """Faixa da grade pelo buy-in em R$: 'MICRO' (<=40) / 'LOW' (41..80) / 'ACIMA' (>80). PURO."""
    try:
        b = float(buyin)
    except (TypeError, ValueError):
        return ""
    if b <= BAND_MICRO_MAX:
        return "MICRO"
    if b <= BAND_LOW_MAX:
        return "LOW"
    return "ACIMA"


def is_serie(row):
    """True se é torneio de SÉRIE (prioridade do Eduardo). A Suprema marca a série
    com o prefixo '#' no nome (ex.: '#FS Plus', '#FS Bounty'). PURO."""
    name = str((row or {}).get("name") or "").strip()
    return name.startswith("#")


def _type_label(row):
    """Mapeia para os tipos que o painel já conhece (Regular/PKO/Mystery/Turbo/Hyper).
    isKO manda; senão tenta reconhecer pelo nome. PURO."""
    name = str((row or {}).get("name") or "").lower()
    if "mystery" in name:
        return "Mystery"
    if (row or {}).get("isKO"):
        return "PKO"
    if "hyper" in name:
        return "Hyper"
    if "turbo" in name:
        return "Turbo"
    return "Regular"


def _parse_iso_utc(s):
    """ISO '...Z' -> datetime aware (UTC). None se vazio/inválido. PURO."""
    if not s or not isinstance(s, str):
        return None
    try:
        return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def _local(dt, tz):
    return dt.astimezone(tz) if dt is not None else None


def normalize_row(row, tz=TZ_BRASILIA):
    """(dict pronto p/ grade_store | None, motivo). PURO. Não inventa horário:
    torneio sem início válido é descartado com motivo."""
    if not isinstance(row, dict):
        return None, "linha não é objeto JSON"
    start = _local(_parse_iso_utc(row.get("date")), tz)
    if start is None:
        return None, "sem horário de início válido (campo date): %r" % (row.get("date"),)
    late = _local(_parse_iso_utc(row.get("late")), tz)
    guaranteed = row.get("guaranteed")
    try:
        gtd = float(guaranteed) if guaranteed is not None else 0.0
    except (TypeError, ValueError):
        gtd = 0.0
    try:
        buyin = float(row.get("buyin"))
    except (TypeError, ValueError):
        buyin = 0.0
    game = str(row.get("type") or "").upper()          # NLH / PLO5 / PLO4
    serie = is_serie(row)
    prefix = str(row.get("moneyPrefix") or "R$ ").strip()
    serie_tag = "série" if serie else "comum"
    obs = "%s · %s · GTD %s%s" % (game or "?", serie_tag, prefix + " ", int(gtd) if gtd == int(gtd) else gtd)
    out = {
        "name": str(row.get("name") or "").strip(),
        "platform": PLATFORM,
        "club": str(row.get("ligaName") or "Suprema"),
        "tournament_id": str(row.get("id") or ""),
        "date": start.strftime("%Y-%m-%d"),
        "time": start.strftime("%H:%M"),
        "reg_time": "",                                  # abertura do registro não vem na API
        "late_reg": late.strftime("%H:%M") if late is not None else "",
        "buyin": buyin,
        "fee": 0.0,
        "type": _type_label(row),
        "stack": row.get("stack") or 0,
        "players_est": 0,
        "obs": obs,
        # --- campos novos (planejamento no painel) ---
        "game": game,                                    # NLH / PLO5 / PLO4
        "gtd": gtd,                                       # garantido (R$)
        "serie": serie,                                   # prioridade do Eduardo
        "band": band_for(buyin),                          # MICRO / LOW / ACIMA
        "source": SOURCE,                                 # veio da importação do site
        "imported": True,
        # importa em modo PLANEJAMENTO: não entra sozinho; Eduardo seleciona manualmente
        # (teto de 4 é escolha manual) ligando 'Participar automaticamente' nos escolhidos.
        "auto_join": False,
        "active": True,
    }
    return out, ""


def normalize(rows, tz=TZ_BRASILIA):
    """Lista crua -> (itens normalizados, descartados[(índice, motivo)]). Ordena por horário. PURO."""
    items, dropped = [], []
    for i, row in enumerate(rows or []):
        it, why = normalize_row(row, tz=tz)
        if it is None:
            dropped.append((i, why))
        else:
            items.append(it)
    items.sort(key=lambda t: (t.get("time") or "99:99", t.get("name") or ""))
    return items, dropped


# ---------------------------------------------------------------- I/O de rede
def _default_opener(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def fetch_raw(date, opener=None):
    """Busca as linhas cruas da API para o dia `date` ('YYYY-MM-DD').
    (rows, erro). Tolerante: erro de rede/JSON -> ([], mensagem), NÃO explode. `opener` injetável
    (None -> _default_opener resolvido em TEMPO DE CHAMADA, para o monkeypatch dos testes valer)."""
    op = opener or _default_opener
    url = URL_TEMPLATE.format(date=date)
    try:
        text = op(url)
    except Exception as ex:   # rede/timeout/HTTP
        return [], "falha ao consultar a Suprema: %s" % ex
    try:
        data = json.loads(text)
    except ValueError as ex:
        return [], "resposta da Suprema não é JSON: %s" % ex
    rows = data.get("data") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        return [], "resposta da Suprema sem lista 'data'"
    return rows, ""


def build_grade(date=None, opener=None, tz=TZ_BRASILIA):
    """Busca + normaliza a grade do dia. Devolve dict:
        {ok, date, items:[...], dropped:[...], error, counts:{...}}
    `date` None -> hoje (horário de Brasília). Nunca explode."""
    if date is None:
        date = datetime.datetime.now(tz).strftime("%Y-%m-%d")
    rows, err = fetch_raw(date, opener=opener)
    if err:
        return {"ok": False, "date": date, "items": [], "dropped": [], "error": err, "counts": {}}
    items, dropped = normalize(rows, tz=tz)
    return {"ok": True, "date": date, "items": items, "dropped": dropped, "error": "",
            "counts": summarize(items)}


def summarize(items):
    """Contagens para o painel/CLI: total, por faixa, por jogo, séries, NLH<=80."""
    c = {"total": len(items), "MICRO": 0, "LOW": 0, "ACIMA": 0,
         "NLH": 0, "PLO": 0, "serie": 0, "nlh_ate_80": 0}
    for t in items:
        c[t.get("band") or "ACIMA"] = c.get(t.get("band") or "ACIMA", 0) + 1
        g = t.get("game") or ""
        if g == "NLH":
            c["NLH"] += 1
            if (t.get("band") in ("MICRO", "LOW")):
                c["nlh_ate_80"] += 1
        elif g.startswith("PLO"):
            c["PLO"] += 1
        if t.get("serie"):
            c["serie"] += 1
    return c


# --------------------------------------------------------------------- CLI
def _main(argv):
    import sys
    date = argv[1] if len(argv) > 1 else None
    # fixture local p/ teste offline: `python suprema_grade_online.py 2026-12-15 --fixture`
    if "--fixture" in argv:
        path = "fixtures/suprema_mtt/mtt_%s.json" % (date or "2026-12-15")
        with open(path, encoding="utf-8") as f:
            rows = json.load(f)["data"]
        items, dropped = normalize(rows)
        res = {"ok": True, "date": date, "items": items, "dropped": dropped, "counts": summarize(items)}
    else:
        res = build_grade(date)
    if not res["ok"]:
        print("ERRO:", res["error"])
        return 1
    print("Grade Suprema %s — %s" % (res.get("date"), res["counts"]))
    for t in res["items"]:
        if (t.get("game") == "NLH") and t.get("band") in ("MICRO", "LOW"):
            star = "*" if t.get("serie") else " "
            print(" %s %s %-5s R$%-4s GTD R$%-8s %-7s %s"
                  % (star, t["time"], t["band"], int(t["buyin"]), int(t["gtd"]), t["type"], t["name"]))
    if res["dropped"]:
        print("descartados:", len(res["dropped"]))
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(_main(sys.argv))
