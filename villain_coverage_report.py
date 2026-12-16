"""Reporter PÓS-SESSÃO da cobertura de reads de vilão (F15 — preparar o flip).

Lê o log PRÓPRIO da camada de reads (`logs/shadow/villain_stats_shadow.jsonl`, escrito por
`villain_stats_shadow`) e resume a **TAXA DE CHEGADA AO VIVO** (profile NÃO-VAZIO) que alimentaria
a decisão quando ARMADO — padrão de instrumentação do F12/F14. É a condição (3) do flip: depois da
sessão, a cobertura volta REPORTÁVEL.

READ-ONLY e INERTE: só LÊ um arquivo de log. NÃO arma, NÃO seta env var, NÃO liga flag, NÃO toca o
caminho de clique nem a política base. Pode rodar a qualquer momento (durante ou depois da sessão).

Uso:
    python -I villain_coverage_report.py                       # usa o log default
    python -I villain_coverage_report.py caminho/do/log.jsonl  # log explícito
    python -I villain_coverage_report.py --json                # resumo em JSON

Ou importado:
    import villain_coverage_report as R
    print(R.format_summary(R.summarize()))
"""
from __future__ import annotations

import json
import os


def _default_log_path():
    """Mesmo caminho que villain_stats_shadow escreve (respeita NVT_VILLAIN_STATS_LOG)."""
    try:
        import villain_stats_shadow
        return villain_stats_shadow._log_path()
    except Exception:                                       # noqa: BLE001
        return os.environ.get('NVT_VILLAIN_STATS_LOG') or os.path.join(
            'logs', 'shadow', 'villain_stats_shadow.jsonl')


def load_records(path=None):
    """Lê o JSONL e devolve a lista de records (dicts). Arquivo ausente/linha inválida -> pula
    (nunca levanta). `path` None -> caminho default."""
    path = path or _default_log_path()
    out = []
    try:
        with open(path, encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict):
                    out.append(rec)
    except OSError:
        pass
    return out


def summarize(records=None, *, path=None):
    """Resume a cobertura. `records` lista pronta, ou None -> carrega de `path`/default.

    Devolve dict com:
      log_path, total_records,
      coverage_spots      — nº de records kind='coverage' (spots pós-flop medidos, 1x/spot),
      arrival             — nº desses com profile_nonempty (o perfil CHEGARIA à decisão),
      arrival_rate        — arrival / coverage_spots (a 'taxa de chegada ao vivo'),
      villain_matched     — nº de spots com o vilão-alvo casado na base (uid bateu),
      villain_matched_rate,
      by_category         — {category: contagem} entre os que chegaram,
      deltas              — nº de records kind='delta' (sombra divergiu do vivo),
      modes               — modos vistos nos records de cobertura (armed/shadow/off),
      banners             — últimos records kind='mode_banner' (abertura/transição de modo)."""
    recs = records if records is not None else load_records(path)
    cov = [r for r in recs if r.get('kind') == 'coverage']
    deltas = [r for r in recs if r.get('kind') == 'delta']
    banners = [r for r in recs if r.get('kind') == 'mode_banner']
    n_cov = len(cov)
    arrival = sum(1 for r in cov if r.get('profile_nonempty'))
    matched = sum(1 for r in cov if r.get('villain_matched'))
    by_cat = {}
    for r in cov:
        if r.get('profile_nonempty'):
            c = r.get('profile_category') or 'unknown'
            by_cat[c] = by_cat.get(c, 0) + 1
    modes = {}
    for r in cov:
        m = r.get('mode')
        if m:
            modes[m] = modes.get(m, 0) + 1
    return dict(
        log_path=(path or _default_log_path()),
        total_records=len(recs),
        coverage_spots=n_cov,
        arrival=arrival,
        arrival_rate=(arrival / n_cov if n_cov else 0.0),
        villain_matched=matched,
        villain_matched_rate=(matched / n_cov if n_cov else 0.0),
        by_category=by_cat,
        deltas=len(deltas),
        modes=modes,
        banners=banners[-5:],
    )


def _pct(x):
    return '%.2f%%' % (100.0 * x)


def format_summary(summary):
    """Resumo humano (multi-linha) p/ o fim da sessão / inspeção."""
    s = summary
    lines = [
        '=== COBERTURA DE READS DE VILÃO (villain_stats) — pós-sessão ===',
        'log ................... %s' % s['log_path'],
        'records totais ........ %d' % s['total_records'],
        'spots medidos ......... %d  (coverage, 1x por spot pós-flop)' % s['coverage_spots'],
        'CHEGADA AO VIVO ....... %d  (%s das spots — profile NÃO-VAZIO alimentaria a decisão)'
        % (s['arrival'], _pct(s['arrival_rate'])),
        'vilão casado (uid) .... %d  (%s)' % (s['villain_matched'], _pct(s['villain_matched_rate'])),
    ]
    if s['by_category']:
        cats = ', '.join('%s:%d' % (k, v) for k, v in sorted(s['by_category'].items()))
        lines.append('por categoria ......... {%s}' % cats)
    if s['modes']:
        md = ', '.join('%s:%d' % (k, v) for k, v in sorted(s['modes'].items()))
        lines.append('modos nos spots ....... {%s}' % md)
    lines.append('deltas (sombra!=vivo) .. %d  (só logam em shadow; não alteram o vivo)' % s['deltas'])
    if s['banners']:
        lines.append('aberturas/transições:')
        for b in s['banners']:
            tag = ''
            if b.get('changed'):
                tag = '  TRANSIÇÃO %s -> %s' % (b.get('previous'), b.get('mode'))
            lines.append('  [%s] modo=%s%s' % (b.get('ts', '?'), b.get('mode'), tag))
    else:
        lines.append('aberturas/transições:  (nenhum banner de modo logado nesta janela)')
    return '\n'.join(lines)


def report(path=None, *, as_json=False):
    """Carrega + resume + formata. Devolve a string (humana ou JSON)."""
    s = summarize(path=path)
    return json.dumps(s, ensure_ascii=False, indent=2) if as_json else format_summary(s)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='Reporter pós-sessão da cobertura de reads de vilão (READ-ONLY).')
    ap.add_argument('log', nargs='?', default=None, help='caminho do JSONL (default: log de villain_stats_shadow)')
    ap.add_argument('--json', action='store_true', help='saída em JSON')
    args = ap.parse_args(argv)
    print(report(path=args.log, as_json=args.json))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
