"""Prova do AUDITOR DE REPLAY (squeeze). Offline/puro. A fidelidade de fonte só é exigida
quando a base do guia (S0) é alcançável; a convergência do amostrador roda sempre."""
import replay_auditor as ra


def test_fidelidade_de_fonte_bate_com_a_base_do_guia():
    f = ra.audit_source_fidelity()
    if not f['available']:
        # a base da S0 não está acessível neste checkout — nada a comparar (não é falha).
        import pytest
        pytest.skip("base do guia (S0) não encontrada neste checkout")
    assert f['checked'] == 100                    # 5 spots × 4 stacks × 5 campos
    assert f['mismatches'] == []                  # spec == extração independente do PDF


def test_convergencia_do_amostrador():
    # n menor p/ teste rápido; tolerância coerente com o volume.
    c = ra.audit_sampler_convergence(n=8000, tol=0.03)
    assert c['all_ok'] is True
    assert c['worst'] <= 0.03


def test_parse_spot_label_e_num():
    assert ra.parse_spot_label('CO abre, BTN paga -> BB') == ('CO', 'BTN', 'BB')
    assert ra.parse_spot_label('UTG abre, HJ paga -> BTN') == ('UTG', 'HJ', 'BTN')
    assert abs(ra._num('3,0%') - 3.0) < 1e-9      # _num NÃO divide; load_guia_cap15 divide /100
    assert ra._num('�') == 0.0               # '—' extraído como replacement char -> 0
    assert abs(ra._num('6,8bb') - 6.8) < 1e-9
