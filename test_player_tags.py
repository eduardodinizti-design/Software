"""Testes do registro manual de tags (uid -> tag)."""
import os

from player_tags import TagStore


def test_set_get_tag_of():
    s = TagStore()
    s.set('11592929', 'Bote', note='limp-reraise clássico')
    r = s.get('11592929')
    assert r['tag'] == 'bote' and r['note'] == 'limp-reraise clássico'
    assert r['source'] == 'manual' and 'updated' in r
    assert s.tag_of('11592929') == 'bote'


def test_unknown_uid_is_none():
    assert TagStore().get('nope') is None and TagStore().tag_of('nope') is None


def test_by_tag_and_tags_in_use():
    s = TagStore()
    s.set('1', 'bote'); s.set('2', 'station'); s.set('3', 'bote')
    assert sorted(s.by_tag('bote')) == ['1', '3']
    assert s.tags_in_use() == ['bote', 'station']


def test_overwrite_and_remove():
    s = TagStore()
    s.set('1', 'bote')
    s.set('1', 'bom')                       # re-marca
    assert s.tag_of('1') == 'bom'
    assert s.remove('1') is True and s.get('1') is None
    assert s.remove('1') is False


def test_uid_coerced_to_str():
    s = TagStore()
    s.set(11592929, 'bote')                 # uid numérico
    assert s.tag_of('11592929') == 'bote'


def test_save_load_roundtrip(tmp_path):
    p = os.path.join(str(tmp_path), 'tags.json')
    s = TagStore(path=p)
    s.set('1', 'bote', note='x'); s.set('2', 'nvt')
    s.save()
    s2 = TagStore.load(p)
    assert s2.tag_of('1') == 'bote' and s2.get('1')['note'] == 'x'
    assert s2.tag_of('2') == 'nvt'


def test_load_missing_file_is_empty(tmp_path):
    s = TagStore.load(os.path.join(str(tmp_path), 'none.json'))
    assert s.all() == {}


# ----------------------------------------------------------------- LEI DAS CORES

def test_set_with_color_and_nickname():
    s = TagStore()
    s.set('87399', 'fish', note='paga river leve', nickname='Renan2209', color='Roxo')
    r = s.get('87399')
    assert r['tag'] == 'fish' and r['note'] == 'paga river leve'
    assert r['color'] == 'roxo' and r['nickname'] == 'Renan2209'
    assert set(r) == {'tag', 'note', 'color', 'nickname', 'source', 'updated'}


def test_color_of_hex_label():
    s = TagStore()
    s.set('1', color='roxo')
    assert s.color_of('1') == 'roxo'
    assert s.color_hex('1') == '#8e4ec6'
    assert s.color_label('1') == 'Fish'
    assert s.nickname_of('1') is None


def test_color_hex_free_hex_passthrough():
    s = TagStore()
    s.set('2', color='#FF0000')                 # hex livre, normaliza minúsculo
    assert s.color_of('2') == '#ff0000'
    assert s.color_hex('2') == '#ff0000'         # volta como veio
    assert s.color_label('2') == '#ff0000'       # sem preset -> devolve o próprio valor


def test_untagged_vs_cinza():
    """Ordem Camille: NÃO-TAGUEADO (color_of=None) != 'cinza' (durinho, marcado à mão)."""
    s = TagStore()
    s.set('nocolor', 'bote')                     # tagueado mas SEM cor
    assert s.color_of('nocolor') is None
    assert s.color_of('nunca-visto') is None     # sem registro nenhum
    s.set('nit', color='cinza')                  # cinza só quando marcado
    assert s.color_of('nit') == 'cinza'
    assert s.color_hex('nit') == '#8b8d98'
    assert s.color_label('nit') == 'Durinho (nit)'


def test_set_preserves_other_fields():
    s = TagStore()
    s.set('1', 'bote', note='x', color='azul')
    s.set('1', color='laranja')                  # só troca a cor
    r = s.get('1')
    assert r['tag'] == 'bote' and r['note'] == 'x' and r['color'] == 'laranja'


def test_clear_color_with_empty_string():
    s = TagStore()
    s.set('1', 'bote', color='roxo')
    s.set('1', color='')                         # limpa a cor
    assert s.color_of('1') is None
    assert s.tag_of('1') == 'bote'               # tag intacta


def test_backward_compat_record_without_color(tmp_path):
    """Registro antigo (sem color/nickname) carrega sem quebrar; color_of=None."""
    import json
    p = os.path.join(str(tmp_path), 'old.json')
    old = {'555': {'tag': 'bom', 'note': 'reg', 'source': 'manual',
                   'updated': '2026-12-01T10:00:00'}}
    with open(p, 'w', encoding='utf-8') as fh:
        json.dump(old, fh)
    s = TagStore.load(p)
    assert s.tag_of('555') == 'bom'
    assert s.color_of('555') is None
    assert s.color_hex('555') is None and s.color_label('555') is None
    assert s.nickname_of('555') is None


def test_color_roundtrip_save_load(tmp_path):
    p = os.path.join(str(tmp_path), 'tags.json')
    s = TagStore(path=p)
    s.set('1', 'fish', color='roxo', nickname='Zé')
    s.save()
    s2 = TagStore.load(p)
    assert s2.color_of('1') == 'roxo' and s2.color_hex('1') == '#8e4ec6'
    assert s2.nickname_of('1') == 'Zé'
