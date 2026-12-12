"""Testes offline de henrique_stats (fixtures, sem logs reais, sem Frida/tela).

Prova: (a) WTSD/W$SD passam a ser MEDIDOS quando o .txt tem *** SHOW DOWN ***/
SUMMARY (emissor novo), e (b) são marcados INDISPONÍVEL quando não têm.
Rode com:  python -m pytest test_henrique_stats.py -q
"""
import json
import os

import henrique_stats as hs

# -------------------------------------------------------------------- fixtures H2N
# Mão COM showdown/summary: hero (1754193) abre, c-beta 3 ruas e ganha no showdown.
HAND_SHOWDOWN = """SupremaPoker Hand #1:  Tournament #1, $0 USD Hold'em No Limit - Level  (100/200 - Ante 0) - 2026/11/28 00:00:00 UTC
Table 'ClubId:,Table:test' 9-max Seat #2 is the button
Seat 0: 1754193 (10000 in chips)
Seat 1: villainA (10000 in chips)
Seat 2: villainB (10000 in chips)
1754193: posts small blind 100
villainA: posts big blind 200
*** HOLE CARDS ***
Dealt to 1754193 [As Ks]
villainB: folds
1754193: raises 400 to 600
villainA: calls 400
*** FLOP *** [Ah 7d 2c]
1754193: bets 500
villainA: calls 500
*** TURN *** [Ah 7d 2c] [3h]
1754193: bets 1000
villainA: calls 1000
*** RIVER *** [Ah 7d 2c 3h] [9s]
1754193: bets 2000
villainA: calls 2000
*** SHOW DOWN ***
1754193: shows [As Ks] (a pair of Aces)
villainA: mucks hand
1754193 collected 8200 from pot
*** SUMMARY ***
Total pot 8200 | Rake 0
Board [Ah 7d 2c 3h 9s]
Seat 0: 1754193 (small blind) showed [As Ks] and won (8200) with a pair of Aces
Seat 1: villainA (big blind) mucked
Hand ended
"""

# Mão SEM showdown/summary-com-seat (formato atual do emissor): hero folda no pré.
HAND_NO_SHOWDOWN = """SupremaPoker Hand #2:  Tournament #1, $0 USD Hold'em No Limit - Level  (100/200 - Ante 0) - 2026/11/28 00:05:00 UTC
Table 'ClubId:,Table:test' 9-max Seat #0 is the button
Seat 0: 1754193 (10000 in chips)
Seat 1: villainA (10000 in chips)
Seat 2: villainB (10000 in chips)
1754193: posts the ante 20
villainA: posts the ante 20
villainB: posts the ante 20
villainA: posts small blind 100
villainB: posts big blind 200
*** HOLE CARDS ***
Dealt to 1754193 [9c 2s]
1754193: folds
villainA: folds
villainB collected 300 from pot
*** SUMMARY ***
Total pot 300 | Rake 0
Hand ended
"""

# Mão 6-max para checar derivação de POSIÇÃO: hero = CO (offset do botão).
HAND_POSITION = """SupremaPoker Hand #3:  Tournament #1, $0 USD Hold'em No Limit - Level  (50/100 - Ante 0) - 2026/11/28 00:10:00 UTC
Table 'ClubId:,Table:test' 6-max Seat #1 is the button
Seat 0: villainX (10000 in chips)
Seat 1: villainBTN (10000 in chips)
Seat 2: villainSB (10000 in chips)
Seat 3: villainBB (10000 in chips)
Seat 4: villainUTG (10000 in chips)
Seat 5: 1754193 (10000 in chips)
villainSB: posts small blind 50
villainBB: posts big blind 100
*** HOLE CARDS ***
Dealt to 1754193 [Qs Qd]
villainUTG: folds
1754193: raises 200 to 300
villainX: folds
villainBTN: folds
villainSB: folds
villainBB: folds
Uncalled bet (200) returned to 1754193
1754193 collected 350 from pot
"""


def test_showdown_hand_measured():
    r = hs.parse_hand(HAND_SHOWDOWN)
    assert r is not None
    assert r['hero'] == '1754193' and r['room'] == 'suprema'
    assert r['vpip'] and r['pfr']
    assert r['cbet_opp'] and r['cbet']           # abriu e apostou no flop
    assert r['saw_flop']
    assert r['showdown_marker'] is True
    assert r['went_sd'] is True
    assert r['won_sd'] is True                   # 'collected' + summary 'won ('


def test_no_showdown_hand_unavailable():
    r = hs.parse_hand(HAND_NO_SHOWDOWN)
    assert r is not None
    assert r['showdown_marker'] is False
    assert r['went_sd'] is False
    assert r['won_sd'] is False
    assert r['vpip'] is False and r['pfr'] is False   # hero foldou no pré


def test_position_derivation():
    r = hs.parse_hand(HAND_POSITION)
    assert r is not None
    # botão=seat1, hero=seat5; ordem [0..5], offset=(5-1)%6=4 -> HJ (6-max: UTG,HJ,CO,BTN,SB,BB)
    assert r['position'] == 'HJ'
    assert r['pfr'] is True


def test_stat_block_showdown_availability():
    # só mãos SEM showdown -> WTSD/W$SD indisponível (None), NUNCA 0
    only_no = [hs.parse_hand(HAND_NO_SHOWDOWN) for _ in range(3)]
    b = hs._stat_block(only_no)
    assert b['showdown']['available'] is False
    assert b['showdown']['wtsd_pct'] is None
    assert b['showdown']['wsd_pct'] is None
    assert b['showdown']['note']

    # incluindo mão COM showdown -> passa a MEDIR
    mixed = only_no + [hs.parse_hand(HAND_SHOWDOWN)]
    b2 = hs._stat_block(mixed)
    assert b2['showdown']['available'] is True
    assert b2['showdown']['wtsd_pct'] is not None    # mede WTSD
    assert b2['showdown']['wsd_pct'] == 100.0        # 1/1 ganhou no showdown


def test_low_sample_flag():
    b = hs._stat_block([hs.parse_hand(HAND_SHOWDOWN)])
    assert b['low_sample'] is True                   # 1 < MIN_SAMPLE


def test_aggregate_h2n_shapes():
    hands = [hs.parse_hand(HAND_SHOWDOWN), hs.parse_hand(HAND_NO_SHOWDOWN),
             hs.parse_hand(HAND_POSITION)]
    agg = hs.aggregate_h2n(hands)
    assert 'overall' in agg and 'by_position' in agg and 'by_stack' in agg
    assert agg['overall']['n_hands'] == 3
    assert 'HJ' in agg['by_position']
    # todos ~>40bb (10000/100=100bb; 10000/200=50bb) -> bucket d
    assert any(k.startswith('d_') for k in agg['by_stack'])


def test_load_h2n_from_disk(tmp_path):
    d = tmp_path / '2026' / '11' / '28'
    d.mkdir(parents=True)
    (d / 'sessao.txt').write_text(HAND_SHOWDOWN + '\n' + HAND_NO_SHOWDOWN, encoding='utf-8')
    # arquivo *trace* deve ser ignorado
    (d / 'suprema_trace.txt').write_text(HAND_POSITION, encoding='utf-8')
    hands = hs.load_h2n_hands(root=str(tmp_path))
    assert len(hands) == 2


# -------------------------------------------------------------------- shadow
def test_summarize_shadow(tmp_path):
    rows = [
        # comparáveis
        {'verdict': 'segue_gto', 'spot': 'vs_open', 'authority': 'VALIDATED',
         'bot_action': 'call', 'gto_recommended': 'call'},
        {'verdict': 'segue_gto', 'spot': 'vs_open', 'authority': 'VALIDATED',
         'bot_action': 'fold', 'gto_recommended': 'fold'},
        {'verdict': 'desvio_seguro', 'spot': 'open_raise', 'authority': 'SAFETY_NONCOMMIT',
         'bot_action': 'fold', 'gto_recommended': 'raise'},
        {'verdict': 'desvio_seguro', 'spot': 'vs_open', 'authority': 'SAFETY_NONCOMMIT',
         'bot_action': 'check', 'gto_recommended': 'call'},
        # fora ARTEFATO (authority REFERENCE + bot==gto)
        {'verdict': 'fora_dos_trilhos', 'spot': 'flop', 'authority': 'REFERENCE',
         'bot_action': 'bet', 'gto_recommended': 'bet'},
        # fora REAL (desvio de fato)
        {'verdict': 'fora_dos_trilhos', 'spot': 'turn', 'authority': 'VALIDATED',
         'bot_action': 'raise', 'gto_recommended': 'fold'},
        # não comparável
        {'verdict': 'sem_no', 'spot': None, 'authority': None,
         'bot_action': None, 'gto_recommended': None},
    ]
    p = tmp_path / 'decisoes.jsonl'
    p.write_text('\n'.join(json.dumps(r) for r in rows), encoding='utf-8')
    s = hs.summarize_shadow(path=str(p))
    assert s['available'] is True
    assert s['comparaveis'] == 6                     # exclui o sem_no
    assert s['segue_gto_pct'] == round(100 * 2 / 6, 1)
    assert s['fora_dos_trilhos']['total'] == 2
    assert s['fora_dos_trilhos']['artefato'] == 1
    assert s['fora_dos_trilhos']['real'] == 1
    assert s['sem_no'] == 1
    spots = {x['spot'] for x in s['top_piso_seguro']}
    assert 'open_raise' in spots and 'vs_open' in spots


def test_summarize_shadow_missing():
    s = hs.summarize_shadow(path='/nao/existe/decisoes.jsonl')
    assert s['available'] is False


# -------------------------------------------------------------------- torneios / ROI
def test_summarize_tournaments(tmp_path):
    rows = [
        # com valor -> ROI mensurável
        {'event': 'tournament_end', 'mode': 'pko', 'itm': True,
         'buyin': 10.0, 'prize': 25.0},
        {'event': 'tournament_end', 'mode': 'pko', 'itm': False,
         'buyin': 10.0, 'prize': 0.0},
        # sem valor -> contribui p/ ITM, mas não p/ ROI
        {'event': 'tournament_end', 'mode': 'regular', 'itm': False,
         'buyin': None, 'prize': None},
        # dry-run deve ser ignorado
        {'event': 'tournament_end', 'mode': None, 'action': 'detected_dry_run'},
    ]
    p = tmp_path / 'torneios.jsonl'
    p.write_text('\n'.join(json.dumps(r) for r in rows), encoding='utf-8')
    t = hs.summarize_tournaments(paths=[str(p)])
    ov = t['overall']
    assert ov['n_torneios'] == 3                     # dry-run fora
    assert ov['itm_pct'] == round(100 * 1 / 3, 1)
    assert ov['roi']['available'] is True
    assert ov['roi']['investido'] == 20.0
    assert ov['roi']['lucro'] == 5.0                 # (25-10)+(0-10)
    assert ov['roi']['roi_pct'] == 25.0
    assert t['by_mode']['pko']['itm_pct'] == 50.0


def test_tournaments_roi_unavailable(tmp_path):
    rows = [{'event': 'tournament_end', 'mode': 'regular', 'itm': True,
             'buyin': None, 'prize': None}]
    p = tmp_path / 'torneios.jsonl'
    p.write_text('\n'.join(json.dumps(r) for r in rows), encoding='utf-8')
    t = hs.summarize_tournaments(paths=[str(p)])
    assert t['overall']['roi']['available'] is False
    assert t['overall']['roi']['roi_pct'] is None
    assert t['overall']['itm_pct'] == 100.0          # ITM ainda mensurável


# -------------------------------------------------------------------- PPPoker protobuf
def test_aggregate_pppoker():
    rows = [
        {'hero': {'position': 'CO'}, 'actions': [
            {'is_hero': True, 'act': 7, 'street': 'preflop'},    # aggr -> VPIP+PFR
            {'is_hero': True, 'act': 7, 'street': 'flop'},       # aggr pós
            {'is_hero': False, 'act': 3, 'street': 'preflop'},
        ]},
        {'hero': {'position': 'BB'}, 'actions': [
            {'is_hero': True, 'act': 3, 'street': 'preflop'},    # call -> VPIP, não PFR
            {'is_hero': True, 'act': 2, 'street': 'flop'},       # check pós
        ]},
        {'hero': {'position': 'UTG'}, 'actions': [
            {'is_hero': True, 'act': 1, 'street': 'preflop'},    # fold -> nada
        ]},
    ]
    a = hs.aggregate_pppoker(rows)
    assert a['n_hands'] == 3
    assert a['vpip_pct'] == round(100 * 2 / 3, 1)
    assert a['pfr_pct'] == round(100 * 1 / 3, 1)
    assert a['por_posicao']['CO'] == 1


# -------------------------------------------------------------------- build / persist
def test_write_report_idempotent(tmp_path):
    report = {'schema': 1, 'generated_at': 'x', 'sources': {}, 'min_sample': 20}
    p = tmp_path / 'henrique_stats.json'
    hs.write_report(report, path=str(p))
    hs.write_report(report, path=str(p))             # sobrescreve sem erro
    loaded = json.loads(p.read_text(encoding='utf-8'))
    assert loaded['schema'] == 1


def test_fmt_runs_on_real_build():
    # build_report lê os logs reais do repo; _fmt não pode quebrar com indisponíveis
    report = hs.build_report()
    txt = hs._fmt(report)
    assert 'HENRIQUE' in txt
    assert isinstance(report['h2n']['overall']['n_hands'], int)


# ----------------------------------------------------------- gap #1: HERO_IDS configurável
# Mão de uma CONTA NOVA (ex.: 2ª conta Suprema), id que NÃO está no DEFAULT.
HAND_NEW_ACCOUNT = HAND_SHOWDOWN.replace('1754193', '1890001')


def test_new_account_skipped_by_default():
    # Com o default {1754193, Hero}, a mão da conta nova é PULADA (o bug do gap #1).
    assert hs.parse_hand(HAND_NEW_ACCOUNT) is None


def test_new_account_counted_when_configured():
    # Registrando o id, a mão é contada e cai na sala certa.
    r = hs.parse_hand(HAND_NEW_ACCOUNT, hero_ids={'1890001': 'suprema'})
    assert r is not None
    assert r['hero'] == '1890001'
    assert r['room'] == 'suprema'
    assert r['vpip'] is True and r['pfr'] is True


def test_parse_hero_env_formats():
    assert hs._parse_hero_env('1890001:suprema,Hero2:pppoker') == {
        '1890001': 'suprema', 'Hero2': 'pppoker'}
    # token sem ':' assume sala suprema; vazios e espaços ignorados
    assert hs._parse_hero_env(' 777 , ') == {'777': 'suprema'}
    assert hs._parse_hero_env(None) == {}
    assert hs._parse_hero_env('x:') == {'x': 'suprema'}   # sala vazia -> default


def test_resolve_precedence_default_file_env(tmp_path):
    # default sozinho
    base = hs.resolve_hero_ids(env='', path=str(tmp_path / 'nao_existe.json'))
    assert base == hs.DEFAULT_HERO_IDS and base is not hs.DEFAULT_HERO_IDS
    # arquivo nos dois formatos: {id:sala} e {sala:[id,...]}
    f1 = tmp_path / 'ids.json'
    f1.write_text(json.dumps({'1890001': 'suprema'}), encoding='utf-8')
    assert hs.resolve_hero_ids(env='', path=str(f1))['1890001'] == 'suprema'
    f2 = tmp_path / 'ids2.json'
    f2.write_text(json.dumps({'pppoker': ['HeroX', 'HeroY']}), encoding='utf-8')
    got = hs.resolve_hero_ids(env='', path=str(f2))
    assert got['HeroX'] == 'pppoker' and got['HeroY'] == 'pppoker'
    # env SOBREPÕE arquivo p/ o mesmo id
    over = hs.resolve_hero_ids(env='1890001:pppoker', path=str(f1))
    assert over['1890001'] == 'pppoker'


def test_parse_hero_file_bad_json_ignored(tmp_path):
    bad = tmp_path / 'bad.json'
    bad.write_text('{nao e json', encoding='utf-8')
    assert hs._parse_hero_file(str(bad)) == {}
    assert hs._parse_hero_file(str(tmp_path / 'ausente.json')) == {}


def test_build_report_threads_hero_ids(tmp_path, monkeypatch):
    # Grava a mão da conta nova no disco e confirma que só é contada quando configurada.
    root = tmp_path / 'maos_h2n' / '2026' / '11' / '28'
    root.mkdir(parents=True)
    (root / 'sessao.txt').write_text(HAND_NEW_ACCOUNT, encoding='utf-8')
    monkeypatch.setattr(hs, 'LOGS', str(tmp_path))
    # sem config: 0 mãos h2n (pulou)
    rep_default = hs.build_report(hero_ids={'000': 'suprema'})
    assert rep_default['sources']['h2n_hands'] == 0
    # com o id: conta a mão e expõe os ids usados (transparência)
    rep = hs.build_report(hero_ids={'1890001': 'suprema'})
    assert rep['sources']['h2n_hands'] == 1
    assert rep['sources']['hero_ids'] == {'1890001': 'suprema'}
