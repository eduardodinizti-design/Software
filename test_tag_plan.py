"""Testes do roteador tag -> plano, e da resolução manual + sugestão."""
from player_tags import TagStore
from tag_plan import canonical, plan_for_tag, resolve


def test_aliases():
    # F9: canônico alinhado à LEI — station->fish, nvt/time/parceiro->amigo, durinho->nit
    assert canonical('bot') == 'bote' and canonical('Bote') == 'bote'
    assert canonical('time') == 'amigo' and canonical('parceiro') == 'amigo'
    assert canonical('nvt') == 'amigo'
    assert canonical('reg') == 'bom'
    assert canonical('station') == 'fish' and canonical('calling_station') == 'fish'
    assert canonical('paga_tudo') == 'fish'
    assert canonical('durinho') == 'nit'
    assert canonical('xyz') == 'xyz'        # custom passa reto (minúscula)
    assert canonical(None) is None


def test_canonical_normaliza_acento_e_caixa():
    # 'maníaco' é canônica da LEI; apelido/variação sem acento e em qualquer caixa casa
    assert canonical('maníaco') == 'maníaco'
    assert canonical('maniaco') == 'maníaco'
    assert canonical('MANIACO') == 'maníaco'
    assert canonical('  Maníaco  ') == 'maníaco'


def test_lei_canonical_so_devolve_canonica_da_lei():
    # as 6 canônicas resolvem; custom/desconhecido/vazio -> None (p/ a camada de cor)
    from tag_plan import CANONICAL_TAGS, lei_canonical
    assert set(CANONICAL_TAGS) == {'bote', 'bom', 'amigo', 'fish', 'maníaco', 'nit'}
    assert lei_canonical('station') == 'fish' and lei_canonical('nvt') == 'amigo'
    assert lei_canonical('MANIACO') == 'maníaco'
    assert lei_canonical('xyz') is None and lei_canonical('') is None
    assert lei_canonical(None) is None


def test_known_plans():
    p = plan_for_tag('bote')
    assert p['known'] and p['aggression'] == 'max' and p['hostile'] is True
    assert p['apply'] == 'bot_exploit.exploit_vs_bot'
    # F9: 'fish' é a canônica (station=apelido); mesma leitura de valor
    assert plan_for_tag('fish')['aggression'] == 'value' and plan_for_tag('fish')['tag'] == 'fish'
    assert plan_for_tag('station')['tag'] == 'fish'        # apelido resolve p/ fish
    assert plan_for_tag('station')['apply'] == 'postflop_exploit.exploit_postflop'
    assert plan_for_tag('bom')['hostile'] is False
    # F9: 'amigo' é a canônica (nvt=apelido); mesmo plano de retirada
    assert plan_for_tag('amigo')['hostile'] is False and plan_for_tag('amigo')['aggression'] == 'avoid'
    assert plan_for_tag('amigo')['apply'] == 'nvt_policy.apply'
    assert plan_for_tag('nvt')['tag'] == 'amigo'           # apelido resolve p/ amigo


def test_novas_categorias_maniaco_e_nit():
    # categorias NOVAS da LEI: reconhecidas (known), mas SEM hook de exploit (apply=None),
    # logo não-acionáveis em sombra até o Eduardo homologar o enforce.
    m = plan_for_tag('maníaco')
    assert m['known'] is True and m['needs_definition'] is False
    assert m['apply'] is None and m['hostile'] is True
    n = plan_for_tag('nit')
    assert n['known'] is True and n['needs_definition'] is False
    assert n['apply'] is None
    assert plan_for_tag('durinho')['tag'] == 'nit'         # durinho=apelido de nit


def test_custom_tag_needs_definition():
    p = plan_for_tag('agressivo_demais')
    assert p['known'] is False and p['needs_definition'] is True
    assert p['aggression'] == 'neutral' and p['apply'] is None


def test_resolve_manual_tag_wins():
    s = TagStore(); s.set('1', 'bote')
    bot_stats = {'limp_reraise': 50.0, 'limp_reraise_opp': 8}
    r = resolve('1', s, stats=bot_stats, club_is_bot=True)
    assert r['tag'] == 'bote' and r['plan']['aggression'] == 'max'
    # já marcado como bote -> a sugestão reconhece
    assert r['suggestion']['already_tagged'] is True


def test_resolve_suggests_when_unmarked():
    s = TagStore()                          # ninguém marcado
    bot_stats = {'limp_reraise': 50.0, 'limp_reraise_opp': 8}
    r = resolve('1', s, stats=bot_stats)
    assert r['tag'] is None and r['plan'] is None
    assert r['suggestion']['suggest_tag'] == 'bote'
    assert r['suggestion']['already_tagged'] is False


def test_resolve_no_stats_no_suggestion():
    s = TagStore(); s.set('1', 'station')
    r = resolve('1', s)
    assert r['plan']['aggression'] == 'value' and r['suggestion'] is None


def test_resolve_clean_player_no_plan_no_suggestion():
    s = TagStore()
    r = resolve('ghost', s, stats={'limp_reraise': 0.0, 'limp_reraise_opp': 5})
    assert r['tag'] is None and r['plan'] is None and r['suggestion'] is None
