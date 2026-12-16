"""F15 — PREPARAR O FLIP DOS READS (preparar, NÃO executar). Prova OFFLINE, read-only:

  • condição (1) modo VISÍVEL no banner de abertura (lido de mode(), sem estado escondido);
  • condição (2) voltar pra shadow é um passo EXPLÍCITO e LOGADO (record kind='mode_banner' marca a transição);
  • condição (3) a cobertura (taxa de chegada ao vivo) é REPORTÁVEL do JSONL próprio pós-sessão;
  • CERCA: nada arma, nenhuma env var é setada pelo código sob teste, o banner é string/log puro.

Importa os módulos DESTA worktree (padrão F14 §5: as suítes da raiz fixam sys.path na raiz)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import villain_stats_shadow as VSS            # noqa: E402
import villain_coverage_report as RPT         # noqa: E402


# ------------------------------------------------- (1) banner VISÍVEL com o modo
def test_mode_banner_reflete_cada_modo(monkeypatch):
    monkeypatch.setenv('NVT_VILLAIN_STATS', 'armed')
    assert 'modo=armed' in VSS.mode_banner() and 'ARMADO' in VSS.mode_banner()
    monkeypatch.setenv('NVT_VILLAIN_STATS', 'shadow')
    assert 'modo=shadow' in VSS.mode_banner() and 'SHADOW' in VSS.mode_banner()
    monkeypatch.setenv('NVT_VILLAIN_STATS', 'off')
    assert 'modo=off' in VSS.mode_banner()


def test_mode_banner_invalido_cai_em_shadow(monkeypatch):
    monkeypatch.setenv('NVT_VILLAIN_STATS', 'LIXO')
    assert 'modo=shadow' in VSS.mode_banner()      # sem estado escondido: inválido = shadow (seguro)


def test_mode_banner_nao_seta_env(monkeypatch):
    # CERCA: ler/compor o banner NUNCA arma nem seta a env var.
    monkeypatch.delenv('NVT_VILLAIN_STATS', raising=False)
    VSS.mode_banner()
    assert os.environ.get('NVT_VILLAIN_STATS') is None


# ------------------------------------------- (1)+(2) emit loga o modo / a transição
def test_emit_banner_loga_record_de_modo(monkeypatch, tmp_path, capsys):
    log = tmp_path / 'cov.jsonl'
    monkeypatch.setenv('NVT_VILLAIN_STATS_LOG', str(log))
    monkeypatch.setenv('NVT_VILLAIN_STATS', 'armed')
    m = VSS.emit_mode_banner(reason='boot')
    assert m == 'armed'
    out = capsys.readouterr().out
    assert 'modo=armed' in out                     # VISÍVEL no stdout (log de abertura)
    recs = [json.loads(l) for l in log.read_text(encoding='utf-8').splitlines() if l.strip()]
    banner = next(r for r in recs if r['kind'] == 'mode_banner')
    assert banner['mode'] == 'armed' and banner['changed'] is False


def test_emit_banner_marca_volta_para_shadow(monkeypatch, tmp_path, capsys):
    log = tmp_path / 'cov.jsonl'
    monkeypatch.setenv('NVT_VILLAIN_STATS_LOG', str(log))
    monkeypatch.setenv('NVT_VILLAIN_STATS', 'shadow')
    # gesto EXPLÍCITO de volta: a sessão anterior era armed; agora abre em shadow.
    m = VSS.emit_mode_banner(previous='armed', reason='volta_shadow')
    assert m == 'shadow'
    out = capsys.readouterr().out
    assert 'transição: armed -> shadow' in out
    recs = [json.loads(l) for l in log.read_text(encoding='utf-8').splitlines() if l.strip()]
    b = next(r for r in recs if r['kind'] == 'mode_banner')
    assert b['changed'] is True and b['previous'] == 'armed' and b['mode'] == 'shadow'
    assert b['reason'] == 'volta_shadow'


# ----------------------------------------------- (3) reporter de cobertura pós-sessão
def _cov_rec(nonempty, cat, matched, mode='armed'):
    return dict(ts='2026-12-16T00:00:00', kind='coverage', site='suprema', mode=mode,
                matched=1, total=1, db_size=10, villain_matched=matched,
                profile_nonempty=nonempty, profile_category=cat)


def test_reporter_taxa_de_chegada(tmp_path):
    log = tmp_path / 'cov.jsonl'
    rows = [
        _cov_rec(True, 'fish', True), _cov_rec(True, 'reg', True),
        _cov_rec(False, None, False), _cov_rec(False, None, True),
        dict(ts='t', kind='delta', without={}, with_stats={}),
        dict(ts='t', kind='mode_banner', mode='armed', previous='shadow', changed=True),
    ]
    log.write_text('\n'.join(json.dumps(r) for r in rows) + '\n', encoding='utf-8')
    s = RPT.summarize(path=str(log))
    assert s['coverage_spots'] == 4
    assert s['arrival'] == 2 and abs(s['arrival_rate'] - 0.5) < 1e-9
    assert s['villain_matched'] == 3
    assert s['by_category'] == {'fish': 1, 'reg': 1}
    assert s['deltas'] == 1
    assert s['modes'] == {'armed': 4}
    assert len(s['banners']) == 1 and s['banners'][0]['changed'] is True
    txt = RPT.format_summary(s)
    assert 'CHEGADA AO VIVO' in txt and '50.00%' in txt
    assert 'TRANSIÇÃO shadow -> armed' in txt


def test_reporter_log_ausente_nao_quebra(tmp_path):
    s = RPT.summarize(path=str(tmp_path / 'nao_existe.jsonl'))
    assert s['coverage_spots'] == 0 and s['arrival_rate'] == 0.0
    assert RPT.format_summary(s)                   # formata sem levantar
    assert 'nenhum banner' in RPT.format_summary(s)


def test_reporter_consome_log_real_do_shadow(monkeypatch, tmp_path):
    # Ponta a ponta: o que villain_stats_shadow ESCREVE, o reporter LÊ.
    log = tmp_path / 'real.jsonl'
    monkeypatch.setenv('NVT_VILLAIN_STATS_LOG', str(log))
    monkeypatch.setenv('NVT_VILLAIN_STATS', 'armed')
    VSS.emit_mode_banner(reason='boot')
    s = RPT.summarize(path=str(log))
    assert len(s['banners']) == 1 and s['banners'][0]['mode'] == 'armed'


if __name__ == '__main__':
    import pytest
    raise SystemExit(pytest.main([__file__, '-q']))
