"""F19 — consumo de TAG MANUAL no pré-flop em SOMBRA (classe iso vs limp primeiro).

Prova (padrão F9/F12/F14):
  • a regra iso-vs-bote é o teto QQ+/AK EXATO (ditado homologado);
  • DIFF ENUMERADO sobre a grade de 169 mãos (iso de hoje × iso sob a regra);
  • FALLBACK byte-a-byte: sem tag / tag != bote -> verdito sem modulação (decisão intocada);
  • o HOOK de sombra NÃO altera `recommended` (SHADOW); OFF é no-op;
  • medição das demais classes é estruturada e rotulada (fundado × PENDENTE).

Importa o módulo DA worktree (sem hardcode de sys.path): o pytest da worktree resolve aqui.
"""
import tag_preflop_shadow as T


def _mode(monkeypatch, value):
    if value is None:
        monkeypatch.delenv('NVT_TAG_PREFLOP', raising=False)
    else:
        monkeypatch.setenv('NVT_TAG_PREFLOP', value)
    T.reset()


# ------------------------------------------------------- grade / teto de valor
def test_169_hands_completo_e_unico():
    hs = T.all_hands()
    assert len(hs) == 169
    assert len(set(hs)) == 169
    # 13 pares + 78 suited + 78 offsuit
    assert sum(1 for h in hs if len(h) == 2) == 13
    assert sum(1 for h in hs if h.endswith('s')) == 78
    assert sum(1 for h in hs if h.endswith('o')) == 78


def test_iso_value_vs_bote_eh_QQ_AK_exato():
    val = {h for h in T.all_hands() if T.is_iso_value_vs_bote(h)}
    assert val == {'QQ', 'KK', 'AA', 'AKs', 'AKo'}
    # AQs NÃO entra (o ditado iso-vs-bote é QQ+/AK, mais apertado que o 3bet-valor)
    assert not T.is_iso_value_vs_bote('AQs')


# ------------------------------------------------------- DIFF ENUMERADO (F9)
def test_diff_enumerado_iso_vs_bote():
    d = T.enumerate_iso_vs_limp_diff()
    assert d['total_hands'] == 169
    # a régua tight de HOJE isola 27 mãos; a regra mantém só as 5 de QQ+/AK; 22 demotadas.
    assert set(d['rule_iso']) == {'QQ', 'KK', 'AA', 'AKs', 'AKo'}
    assert d['n_today'] == 27
    assert d['n_rule'] == 5
    assert d['n_demoted'] == 22
    # a regra é SUBCONJUNTO (só APERTA, nunca alarga): rule_iso ⊂ today_iso
    assert set(d['rule_iso']).issubset(set(d['today_iso']))
    assert set(d['rule_iso']).isdisjoint(set(d['demoted']))
    # demotadas conhecidas (pares não-QQ+, ases suited, broadways, offsuit AK-)
    for h in ('66', 'JJ', 'A5s', 'A9s', 'AQs', 'KQs', 'JTs', 'AQo', 'AJo', 'KQo'):
        assert h in d['demoted']


def test_qq_ak_mantem_iso_demais_demotam():
    for h in ('QQ', 'KK', 'AA', 'AKs', 'AKo'):
        v = T.iso_vs_limp_verdict(h, 'bote')
        assert v['would_modulate'] is False
        assert v['shadow'] == 'iso_raise'
        assert v['reason'] == 'ISO_VALUE_QQ_AK_KEPT'
    for h in ('66', 'TT', 'JJ', 'A5s', 'KQs', 'AJo'):
        v = T.iso_vs_limp_verdict(h, 'bote')
        assert v['would_modulate'] is True
        assert v['base'] == 'iso_raise' and v['shadow'] == 'limp_behind'
        assert v['reason'] == 'ISO_PUNISH_VS_BOTE_CAP_QQ_AK'
        assert v['magnitude'] == '[QQ+/AK]'


def test_mao_que_nao_isola_hoje_nao_modula_nem_vs_bote():
    # 72o/J4o não entram na régua de iso de hoje -> nada a apertar (não inventa modulação)
    for h in ('72o', 'J4o', 'A6s', '55'):
        v = T.iso_vs_limp_verdict(h, 'bote')
        assert v['base'] == 'limp_behind_or_fold'
        if h in ('55',):  # 55 não entra (só 66+)
            assert v['would_modulate'] is False
        assert v['would_modulate'] is False


# ------------------------------------------- FALLBACK byte-a-byte (invariância)
def test_fallback_sem_tag_e_tag_nao_bote_nunca_modula():
    bad = []
    for h in T.all_hands():
        for tg in (None, '', 'fish', 'nit', 'amigo', 'maníaco', 'bom', 'station', 'nvt'):
            v = T.iso_vs_limp_verdict(h, tg)
            if v['would_modulate'] or v['base'] != v['shadow']:
                bad.append((h, tg))
    assert bad == []


def test_aliases_de_bote_resolvem(monkeypatch):
    # 'bot'/'robo'/'robô' canonizam p/ bote (via tag_plan.canonical) -> modulam igual.
    for alias in ('bot', 'robo', 'robô', 'BOTE'):
        v = T.iso_vs_limp_verdict('77', alias)
        assert v['tag'] == 'bote' and v['would_modulate'] is True


# ------------------------------------------- HOOK de sombra não altera decisão
def test_attach_shadow_nao_altera_recommended(monkeypatch):
    _mode(monkeypatch, 'shadow')
    adv = dict(status='ADVICE', recommended='raise',
               mix=[dict(action='raise', frequency=1.0)], sizing=dict(size_bb=3.0))
    before = dict(adv)
    out = T.attach_shadow(adv, spot='first_in', hand='77', tag='bote', hero_pos='BTN')
    # recommended / mix / sizing INTOCADOS; só ANEXOU o campo de sombra
    assert out['recommended'] == before['recommended']
    assert out['mix'] == before['mix']
    assert out['sizing'] == before['sizing']
    assert out['tag_preflop_shadow']['iso_vs_limp']['would_modulate'] is True
    assert out['tag_preflop_shadow']['validated'] is False


def test_attach_shadow_off_eh_noop(monkeypatch):
    _mode(monkeypatch, 'off')
    adv = dict(status='ADVICE', recommended='raise')
    out = T.attach_shadow(adv, spot='first_in', hand='77', tag='bote')
    assert 'tag_preflop_shadow' not in out
    assert out['recommended'] == 'raise'


def test_attach_shadow_sem_bote_anexa_sem_modular(monkeypatch):
    _mode(monkeypatch, 'shadow')
    adv = dict(status='ADVICE', recommended='raise')
    out = T.attach_shadow(adv, spot='first_in', hand='77', tag='fish', hero_pos='BTN')
    v = out['tag_preflop_shadow']['iso_vs_limp']
    assert v['would_modulate'] is False
    assert out['recommended'] == 'raise'


def test_mode_default_shadow(monkeypatch):
    _mode(monkeypatch, None)
    assert T.mode() == 'shadow'
    _mode(monkeypatch, 'LIXO')
    assert T.mode() == 'shadow'
    _mode(monkeypatch, 'armed')
    assert T.mode() == 'armed'


# ------------------------------------------------------- medição das classes
def test_measure_classes_cobre_todas_e_rotula_fundamento():
    m = T.measure_classes()
    # as 7 classes do despacho F16 estão medidas
    for klass in ('abertura', 'vs_abertura', 'vs_3bet', 'squeeze', 'iso_vs_limp',
                  'defesa_blind', 'call_off'):
        assert klass in m
        assert m[klass]['n_reads'] >= 1
    # SÓ iso_vs_limp tem regra armável agora (ditado homologado); as demais = 0
    assert m['iso_vs_limp']['n_armable_now'] == 1
    for klass in ('abertura', 'vs_abertura', 'vs_3bet', 'squeeze', 'defesa_blind', 'call_off'):
        assert m[klass]['n_armable_now'] == 0
    # há PENDENTE declarado (ex.: maníaco apply=None em várias classes)
    assert m['vs_3bet']['n_pending'] >= 1
