"""Testes do PORTÃO DE PERSISTÊNCIA de tags (F11) — prova das 4 propriedades + cercas.

CONSTRUIR != LIGAR: o flip (rotear o fluxo vivo pela gate) é GATED; aqui provamos que o
MECANISMO está correto (escritor único, atômico, auditoria append-only, rollback, overlay
separado, exploit_db intocado, marcar != armar), com o flip DESLIGADO por default.
"""
import json
import os

import pytest

import tag_store_gate as G
from client_lock import ClientLock
from player_tags import TagStore


def _gate(tmp_path, **kw):
    base = str(tmp_path)
    return G.TagGate(
        tags_path=os.path.join(base, 'player_tags.json'),
        audit_path=os.path.join(base, 'tags_audit.jsonl'),
        snap_dir=os.path.join(base, 'tags_snapshots'),
        overlay_path=os.path.join(base, 'manual_tags_overlay.json'),
        writer_key='test_f11_%d' % (abs(hash(base)) % 10_000_000),
        **kw)


def _cleanup_lock(gate):
    try:
        os.remove(os.path.join(G._REPO, 'logs', 'locks', gate.writer_key + '.lock'))
    except OSError:
        pass


# ----------------------------------------------------------------- escrita básica
def test_set_persiste_e_formato_compativel_com_tagstore(tmp_path):
    g = _gate(tmp_path)
    r = g.set('11592929', 'Bote', note='limp-reraise', actor='eduardo')
    _cleanup_lock(g)
    assert r['ok'] and r['from'] is None and r['to'] == 'bote'
    # byte-compatível com a base viva: TagStore lê sem adaptação.
    s = TagStore.load(g.tags_path)
    assert s.tag_of('11592929') == 'bote'
    assert s.get('11592929')['note'] == 'limp-reraise'
    assert s.get('11592929')['source'] == 'cockpit'


def test_marcar_nao_arma_registro_so_tem_campos_de_tag(tmp_path):
    """Marcar != armar: o registro gravado NÃO carrega apply/exploit/decisão — só a etiqueta."""
    g = _gate(tmp_path)
    g.set('1', 'station')
    _cleanup_lock(g)
    rec = TagStore.load(g.tags_path).get('1')
    assert set(rec.keys()) == {'tag', 'note', 'source', 'updated'}
    assert 'apply' not in rec and 'exploit' not in rec and 'recommended' not in rec


def test_uid_vazio_e_tag_vazia_nao_gravam(tmp_path):
    g = _gate(tmp_path)
    assert g.set('', 'bote')['skipped'] is True
    assert g.set('1', '')['skipped'] is True
    assert g.set('1', None)['skipped'] is True
    _cleanup_lock(g)
    assert not os.path.exists(g.tags_path)   # nada foi escrito


# --------------------------------------------------------- §1 escritor único
def test_segundo_escritor_recusa(tmp_path):
    """2 escritas concorrentes: a 2ª RECUSA (TagGateBusy), nunca escreve por cima."""
    g = _gate(tmp_path)
    holder = ClientLock(g.writer_key, owner='rival')
    holder.acquire()
    try:
        with pytest.raises(G.TagGateBusy):
            g.set('1', 'bote')
    finally:
        holder.release()
        _cleanup_lock(g)
    assert not os.path.exists(g.tags_path)   # a recusa não corrompeu/criou base


def test_rmw_relê_do_disco_anti_lost_update(tmp_path):
    """RMW sob lock: uma escrita 'concorrente' feita no disco entre duas operações é
    PRESERVADA — a gate relê o disco, não confia em cópia em memória."""
    g = _gate(tmp_path)
    g.set('1', 'bote')
    # "outro processo" adiciona uid 2 direto no disco (bypass), simulando concorrência.
    data = json.loads(open(g.tags_path, encoding='utf-8').read())
    data['2'] = dict(tag='fish', note='', source='cockpit', updated='x')
    open(g.tags_path, 'w', encoding='utf-8').write(json.dumps(data))
    g.set('3', 'nit')          # se confiasse na memória, apagaria o uid 2
    _cleanup_lock(g)
    s = TagStore.load(g.tags_path)
    assert s.tag_of('1') == 'bote' and s.tag_of('2') == 'fish' and s.tag_of('3') == 'nit'


# --------------------------------------------------------- §2 atomicidade
def test_falha_no_replace_mantem_base_intacta_sem_tmp(tmp_path, monkeypatch):
    g = _gate(tmp_path)
    g.set('1', 'bote')                 # base v1 válida
    before = open(g.tags_path, 'rb').read()
    monkeypatch.setattr(G.os, 'replace', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('boom')))
    with pytest.raises(RuntimeError):
        g.set('2', 'fish')
    _cleanup_lock(g)
    assert open(g.tags_path, 'rb').read() == before          # base antiga intacta
    leftovers = [f for f in os.listdir(str(tmp_path)) if f.endswith('.tmp')]
    assert leftovers == []                                    # tmp removido


def test_round_trip_rejeita_payload_invalido(tmp_path, monkeypatch):
    g = _gate(tmp_path)
    g.set('1', 'bote')
    before = open(g.tags_path, 'rb').read()
    monkeypatch.setattr(G.TagGate, '_serialize', staticmethod(lambda data: b'{nao eh json'))
    with pytest.raises(ValueError):
        g.set('2', 'fish')
    _cleanup_lock(g)
    assert open(g.tags_path, 'rb').read() == before          # validação barrou antes do replace


# --------------------------------------------------------- §3 auditoria
def _audit_lines(path):
    return [json.loads(l) for l in open(path, encoding='utf-8').read().splitlines() if l.strip()]


def test_auditoria_append_only_campos_e_actor(tmp_path):
    g = _gate(tmp_path)
    g.set('1', 'station', note='paga tudo', seat=4, table='mesaA')
    g.set('1', 'fish')
    _cleanup_lock(g)
    lines = _audit_lines(g.audit_path)
    assert len(lines) == 2
    a, b = lines
    assert a['actor'] == 'eduardo' and a['source'] == 'cockpit'
    assert a['uid'] == '1' and a['seat'] == 4 and a['table'] == 'mesaA'
    assert a['action'] == 'set' and a['from'] is None and a['to'] == 'station'
    # canonical() nesta worktree = vocab PRÉ-F9 (station->station); o mapa 6-chaves (fish/...)
    # depende do merge do F9 (spec §7). O portão resolve o que canonical() der.
    assert a['from_canon'] is None and a['to_canon'] == 'station'
    assert 'writer_pid' in a and a['base_version'] is None and a['new_version']
    # 2ª transição amarra v_antes->v_depois verificável
    assert b['from'] == 'station' and b['to'] == 'fish'
    assert b['base_version'] == a['new_version']


def test_auditoria_append_only_nunca_reescreve_primeira_linha(tmp_path):
    g = _gate(tmp_path)
    g.set('1', 'bote')
    first = open(g.audit_path, encoding='utf-8').read()
    g.set('2', 'nit')
    _cleanup_lock(g)
    after = open(g.audit_path, encoding='utf-8').read()
    assert after.startswith(first)          # 1ª linha preservada literalmente (append-only)


def test_falha_de_auditoria_nao_derruba_escrita(tmp_path):
    """Audit best-effort: se o append falhar, a ESCRITA da base persiste (ok=True, audit_ok=False)."""
    g = _gate(tmp_path)
    # aponta o diário p/ um caminho impossível (um arquivo no lugar do diretório pai).
    blocker = os.path.join(str(tmp_path), 'blocker')
    open(blocker, 'w').close()
    g.audit_path = os.path.join(blocker, 'nope', 'audit.jsonl')
    r = g.set('1', 'bote')
    _cleanup_lock(g)
    assert r['ok'] is True and r['audit_ok'] is False
    assert TagStore.load(g.tags_path).tag_of('1') == 'bote'


# --------------------------------------------------------- §4 rollback
def test_undo_por_uid_gera_rollback_sem_apagar_historico(tmp_path):
    g = _gate(tmp_path)
    g.set('1', 'bote')
    g.set('1', 'fish')
    u = g.undo('1')
    _cleanup_lock(g)
    assert u['ok'] and u['to'] == 'bote'
    assert TagStore.load(g.tags_path).tag_of('1') == 'bote'
    lines = _audit_lines(g.audit_path)
    assert len(lines) == 3 and lines[-1]['action'] == 'rollback'
    assert lines[-1]['to'] == 'bote' and u['rolled_back_ts'] == lines[1]['ts']


def test_undo_de_primeira_marcacao_remove(tmp_path):
    g = _gate(tmp_path)
    g.set('1', 'bote')          # from era None
    u = g.undo('1')
    _cleanup_lock(g)
    assert u['ok'] and u['to'] is None
    assert TagStore.load(g.tags_path).get('1') is None
    assert _audit_lines(g.audit_path)[-1]['action'] == 'rollback'


def test_snapshots_retidos_ate_o_limite(tmp_path):
    g = _gate(tmp_path, snap_keep=3)
    for i in range(6):
        g.set('u', 'bote' if i % 2 else 'fish')
    _cleanup_lock(g)
    snaps = os.listdir(g.snap_dir)
    assert 0 < len(snaps) <= 3


def test_replay_reconstroi_a_base(tmp_path):
    g = _gate(tmp_path)
    g.set('1', 'bote', note='x')
    g.set('2', 'station')
    g.set('1', 'fish')
    g.remove('2')
    g.set('3', 'nit')
    _cleanup_lock(g)
    rebuilt = G.replay_rebuild(g.audit_path)
    live = TagStore.load(g.tags_path).all()
    assert set(rebuilt) == set(live)                      # mesmos uids
    for uid in live:
        assert rebuilt[uid]['tag'] == live[uid]['tag']    # mesma tag por uid
        assert rebuilt[uid]['note'] == live[uid]['note']  # note reconstruída do diário


# --------------------------------------------------------- cercas (Regra 9 / F11 §6.F)
def test_exploit_db_nunca_e_escrito_e_overlay_e_arquivo_separado(tmp_path):
    g = _gate(tmp_path)
    exploit = os.path.join(str(tmp_path), 'exploit_db.json')
    sentinel = '{"keep":1}'
    open(exploit, 'w').write(sentinel)
    before = (os.path.getmtime(exploit), open(exploit).read())
    g.set('1', 'bote')
    g.set('2', 'station')
    ov = g.export_overlay()
    _cleanup_lock(g)
    # exploit_db intocado; overlay é OUTRO arquivo.
    assert open(exploit).read() == sentinel and os.path.getmtime(exploit) == before[0]
    assert os.path.abspath(ov) != os.path.abspath(exploit)
    overlay = json.loads(open(ov, encoding='utf-8').read())
    assert overlay == {'1': 'bote', '2': 'station'}       # uid -> canônica (pré-F9), separado


def test_flip_desligado_por_default(tmp_path, monkeypatch):
    monkeypatch.delenv('NVT_TAG_GATE', raising=False)
    assert G.enabled() is False
    r = G.mark_via_gate('1', 'bote')
    assert r['ok'] is False and r['skipped'] is True and r['reason'] == 'tag_gate_off'


def test_flip_ligado_so_com_kill_switch_on(tmp_path, monkeypatch):
    monkeypatch.setenv('NVT_TAG_GATE', 'on')
    assert G.enabled() is True
    # redireciona os artefatos p/ o tmp (não sujar logs reais).
    monkeypatch.setattr(G, 'DEFAULT_TAGS_PATH', os.path.join(str(tmp_path), 'player_tags.json'))
    monkeypatch.setattr(G, 'DEFAULT_AUDIT_PATH', os.path.join(str(tmp_path), 'audit.jsonl'))
    monkeypatch.setattr(G, 'DEFAULT_SNAP_DIR', os.path.join(str(tmp_path), 'snaps'))
    monkeypatch.setattr(G, 'DEFAULT_OVERLAY_PATH', os.path.join(str(tmp_path), 'overlay.json'))
    key = 'test_f11_flip'
    monkeypatch.setattr(G, 'WRITER_KEY', key)
    r = G.mark_via_gate('1', 'bote')
    try:
        os.remove(os.path.join(G._REPO, 'logs', 'locks', key + '.lock'))
    except OSError:
        pass
    assert r['ok'] is True and r['to'] == 'bote'
