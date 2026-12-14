"""Prova da Fase 0 (banco de mãos completo): alimenta o HandAccumulator com eventos
sintéticos (espelho do stream IL2CPP) através do RichMaosSink e confere que CADA mão —
inclusive a só-fold do herói — cai em logs/maos/*.jsonl com assentos, board e as AÇÕES
DOS VILÕES POR RUA. Puro/offline: não toca PPPoker, não clica, não decide poker.

As 3 mãos conferidas à mão:
  A) só-fold do herói no pré-flop (o caso que precisa aparecer no banco);
  B) multiway até o river com o vilão agindo em TODAS as ruas;
  C) all-in pré-flop (call-off).
"""
import glob
import json
import os

from hand_accumulator import HandAccumulator
from maos_rich_jsonl import RichMaosSink, to_rich_record


def _drive_three_hands(on_hand):
    """Dirige 3 mãos numa mesma mesa (mesmo torneio -> mesmo arquivo jsonl)."""
    a = HandAccumulator(tournament_id='T1', table_tag='PPP_T1 0', max_seats=9, on_hand=on_hand)
    for s in (0, 7, 8):
        a.set_seat(s, player='p%d' % s, stack=2_000_000)

    # A) HERÓI (p0) SÓ FOLDA no pré-flop; vilão p7 sobe, p8 folda.
    a.on_round_start(1, cur_blind=500_000, hero_cards=['Ah', '3h'], hero_seat=0, button_seat=7)
    a.on_action(7, 8, 500_000)        # post SB
    a.on_action(8, 9, 1_000_000)      # post BB
    a.on_action(0, 1, 0)              # p0 (herói) FOLD
    a.on_action(7, 7, 3_000_000)      # p7 raise (agressão do vilão)
    a.on_action(8, 1, 0)              # p8 fold
    a.on_hand_over()

    # B) multiway: herói abre, p8 paga, e o vilão p8 AGE em flop/turn/river.
    a.on_round_start(1, cur_blind=500_000, hero_cards=['Ks', 'Kd'], hero_seat=0, button_seat=7)
    a.on_action(7, 8, 500_000)        # SB
    a.on_action(8, 9, 1_000_000)      # BB
    a.on_action(0, 7, 3_000_000)      # herói raise pré
    a.on_action(7, 1, 0)              # SB fold
    a.on_action(8, 3, 2_000_000)      # BB (vilão) call
    a.on_round_start(2, board=['2c', '7d', 'Jh'])
    a.on_action(8, 2, 0)              # vilão check (flop)
    a.on_action(0, 7, 2_000_000)      # herói bet
    a.on_action(8, 3, 2_000_000)      # vilão call
    a.on_round_start(3, board=['2c', '7d', 'Jh', 'Qs'])
    a.on_action(8, 2, 0)              # vilão check (turn)
    a.on_action(0, 7, 4_000_000)      # herói bet
    a.on_action(8, 3, 4_000_000)      # vilão call
    a.on_round_start(4, board=['2c', '7d', 'Jh', 'Qs', '2h'])
    a.on_action(8, 2, 0)              # vilão check (river)
    a.on_action(0, 2, 0)              # herói check
    a.on_hand_over()

    # C) all-in pré-flop (call-off do herói).
    a.on_round_start(1, cur_blind=500_000, hero_cards=['Ad', 'Kd'], hero_seat=0, button_seat=7)
    a.on_action(7, 8, 500_000)        # SB
    a.on_action(8, 9, 1_000_000)      # BB
    a.on_action(0, 7, 3_000_000)      # herói raise
    a.on_action(7, 7, 20_000_000, is_all_in=True)   # p7 SHOVE
    a.on_action(8, 1, 0)              # p8 fold
    a.on_action(0, 3, 20_000_000, is_all_in=True)   # herói call-off (all-in)
    a.on_hand_over()


def _read_all(base):
    files = glob.glob(os.path.join(base, '**', '*.jsonl'), recursive=True)
    recs = []
    for f in files:
        with open(f, encoding='utf-8') as fh:
            recs += [json.loads(ln) for ln in fh if ln.strip()]
    return files, recs


def test_tres_maos_incluindo_so_fold(tmp_path):
    rich = RichMaosSink(base=str(tmp_path / 'maos'))
    _drive_three_hands(lambda text, hand: rich.write(hand))

    files, recs = _read_all(str(tmp_path / 'maos'))
    assert len(files) == 1, 'mesma mesa/torneio -> um arquivo'
    assert len(recs) == 3, 'TODA mão gravada (inclusive a só-fold)'
    assert rich.count == 3

    # todo registro é rico e roteável
    for r in recs:
        assert r['schema'] == 'ppp_hand_rich/v1'
        assert r['ts'] and r['tournament']['name'] == 'PPP_T1 0'
        assert r['seats'] and r['streets']            # assentos + ações por rua

    # --- Mão A: SÓ-FOLD do herói no pré-flop ---
    fold_only = [r for r in recs
                 if any(a['player'] == 'p0' and a['action'] == 'folds'
                        for a in r['streets'].get('preflop', []))
                 and 'flop' not in r['streets']]
    assert len(fold_only) == 1, 'a mão só-fold do herói tem que estar no banco'
    a = fold_only[0]
    assert a['hero_cards'] == ['Ah', '3h']
    # a AÇÃO DO VILÃO por rua está gravada mesmo quando o herói só foldou:
    assert any(x['player'] == 'p7' and x['action'] == 'raises' for x in a['streets']['preflop'])

    # --- Mão B: vilão (p8) agindo em TODAS as ruas + board completo ---
    multi = [r for r in recs if r['board'].get('river')]
    assert len(multi) == 1
    b = multi[0]
    assert b['board']['flop'] == ['2c', '7d', 'Jh']
    assert b['board']['turn'] == ['Qs'] and b['board']['river'] == ['2h']
    for street in ('preflop', 'flop', 'turn', 'river'):
        assert any(x['player'] == 'p8' for x in b['streets'].get(street, [])), \
            'ação do vilão p8 ausente em %s' % street

    # --- Mão C: all-in pré-flop ---
    allin = [r for r in recs
             if any(x['action'] == 'all-in' for x in r['streets'].get('preflop', []))]
    assert len(allin) == 1


def test_to_rich_record_preserva_e_acrescenta():
    hand = dict(datetime='2026/12/13 10:30:00', tournament_id='999', table_tag='PPP_999 1',
                seats=[{'seat': 0, 'player': 'p0', 'chips': 100}], streets={'preflop': []},
                board={}, hero='p0', hero_cards=['Ah', 'Kh'])
    rec = to_rich_record(hand)
    assert rec['schema'] == 'ppp_hand_rich/v1'
    assert rec['ts'] == '2026-12-13T10:30:00+00:00'
    assert rec['tournament'] == {'id': '999', 'name': 'PPP_999 1'}
    # PRESERVA os campos da mão e NÃO muta o original
    assert rec['seats'] == hand['seats'] and rec['hero_cards'] == ['Ah', 'Kh']
    assert 'schema' not in hand and 'ts' not in hand
