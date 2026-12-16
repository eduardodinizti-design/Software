"""F13 — SOURCING de base de solver para OF-2 (pote 3bet, SPR~1,2) e OF-3 (draws/air
por equity/implied-odds por combo). OFFLINE, SÓ DADOS.

Contexto: a frente F10 marcou OF-2 e OF-3 como PENDENTES por falta de base de solver
(ver docs/frentes_1612/F10_PACOTE_OVERFOLD_POSFLOP_2026-12-16.md, §2/§5). Este script
NÃO escreve política no motor. Ele apenas PRODUZ os packs de dados que uma política
futura consumiria, com config e procedência rotuladas POR ITEM.

Fonte de cada número (doutrina do projeto — nada sem rótulo):
  OF-2: GUIA (corpus pós-flop, fixtures/guia_posflop_fixtures.json, seção `squeeze`,
        que o próprio corpus rotula "SPR ~1,2"/"~1,5"). Decisão + limiar de equity que
        o guia já enuncia na nota. A camada de FREQUÊNCIA-por-combo (mix GTO) de um
        solver CFR de pote 3bet NÃO existe localmente -> marcada LACUNA/PENDENTE.
  OF-3: EQUITY por ENUMERAÇÃO (Monte Carlo com semente fixa) usando o avaliador próprio
        do projeto `preflop_equity.eval7`/`equity_vs_range` (REUSO, Regra 2) contra um
        range de VALOR do vilão DECLARADO por nós (premissa auditável, NÃO range GTO de
        solver). required_equity = pot-odds (fórmula). rule-of-2-and-4 = cross-check do
        guia. A camada de MIX GTO (frequência de call/fold perto do limiar) = LACUNA.

NÃO importa nada do caminho vivo (suprema_agente/table_advisor/postflop_advisor/executor).
Só lê o corpus (dado) e usa preflop_equity (matemática pura). Escreve 2 JSON.

Uso:
  python f13_sourcing_of2_of3.py            # gera os 2 packs
  python f13_sourcing_of2_of3.py --check    # valida round-trip/schema dos packs no disco
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import preflop_equity as pe  # noqa: E402  (matemática pura: collections + random)

CORPUS = os.path.join(HERE, 'fixtures', 'guia_posflop_fixtures.json')
OUT_DIR = os.path.join(HERE, 'strategy_data', 'postflop_solver')
OF2_PATH = os.path.join(OUT_DIR, 'of2_3bet_spr_guide.json')
OF3_PATH = os.path.join(OUT_DIR, 'of3_draw_equity.json')

OF2_SCHEMA = 'nvt-of2-3bet-spr-guide.v1'
OF3_SCHEMA = 'nvt-of3-draw-equity.v1'

ITERS = 40000          # Monte Carlo por combo; CI ~ ±0.3pp neste N
SEED = 0


# ----------------------------------------------------------------------------- OF-2
def _spr_from_note(note):
    """Extrai o bucket de SPR que o PRÓPRIO corpus carimba na nota ('SPR ~1,2')."""
    n = (note or '').replace(',', '.')
    for tag, val in (('SPR ~1.2', 1.2), ('SPR ~1.5', 1.5), ('SPR ~3', 3.0)):
        if tag in n:
            return val
    return None


def _node_role(action):
    """Papel do herói no nó: AGRESSOR (aposta/comita a linha dele) x DEFENSOR (responde
    a uma aposta) x BLUFF-CATCH (call/check-call). Classificação só p/ organizar o dado."""
    a = (action or '').lower()
    if a in ('bet', 'all_in', 'raise'):
        return 'hero_aggressor'
    if a in ('check', 'check_fold'):
        return 'hero_checks_or_folds'
    if a in ('call', 'check_call'):
        return 'hero_defends'
    return 'other'


def build_of2(corpus):
    """Pack OF-2 a partir da seção `squeeze` do corpus (3bet pot, SPR baixo).

    Cada entry é o que o GUIA ensina no nó, com procedência = índice+nota exatos do
    corpus. Zero fabricação: só transcreve a decisão e o limiar que o guia já enuncia.
    """
    entries = []
    for i, fx in enumerate(corpus):
        if fx.get('section') != 'squeeze':
            continue
        note = fx.get('note') or ''
        spr = _spr_from_note(note)
        entries.append({
            'corpus_index': i,
            'street': fx.get('street'),
            'board': fx.get('board'),
            'hero_hand': fx.get('hand'),
            'spr_bucket': spr,                 # None = linha do agressor sem SPR na nota
            'guide_action': fx.get('action'),
            'guide_size_pct': fx.get('size_pct'),
            'hero_node_role': _node_role(fx.get('action')),
            'guide_note': note,                # limiar de equity vem aqui textual
            'provenance': 'GUIA corpus pos-flop fixtures/guia_posflop_fixtures.json'
                          ' idx=%d secao=squeeze' % i,
        })
    of2 = [e for e in entries if e['spr_bucket'] in (1.2, 1.5)]
    pack = {
        'schema': OF2_SCHEMA,
        'node_class': 'OF-2',
        'title': 'OF-2 — pote de 3BET / squeeze, SPR ~1,2 (commit-or-fold)',
        'grading': 'guide_decision',       # decisão do guia; NÃO frequência GTO
        'context': {
            'pot_type': 'three_bet',
            'spr_buckets_present': sorted({e['spr_bucket'] for e in entries
                                           if e['spr_bucket']}),
            'spr_target_of2': [1.2, 1.5],
            'street': 'FLOP',
            'positions_note': 'squeeze: 3bettor (OOP/IP) vs open; pote de 3bet',
            # SPR~1,2 no FLOP: pote ~18bb, stack efetivo restante ~22bb (POT_3BET do
            # scorecard_guia_posflop.py; SPR ~1,2 declarado pelo guia).
            'pot_bb_flop': 18.0,
            'source_scorecard_const': 'scorecard_guia_posflop.POT_3BET',
        },
        'equity_thresholds_from_guide': {
            'par_baixo_e_Ahigh': '~17-20% (nota do guia, idx 1461/1480/1487)',
            'draw_vs_shove': 'odds contra 25-33% sao boas (nota idx 1466/1483)',
        },
        'entries_of2_spr_low': of2,
        'entries_all_squeeze_context': entries,   # inclui SPR~3 e linha do agressor
        'LACUNA': {
            'cfr_frequency_per_combo': 'PENDENTE — nao ha binario TexasSolver/estudo de '
                                       'pote 3bet nesta worktree; a camada de MIX '
                                       '(frequencia GTO call/fold por combo) NAO foi '
                                       'produzida. O guia cobre a DECISAO e o limiar de '
                                       'equity, nao o mix per-combo. NAO fabricar.',
            'range_do_vilao_per_combo': 'PENDENTE — o corpus da a classe de mao e a '
                                        'acao, nao o range ponderado do 3bettor por combo.',
        },
        'consumption_note': 'Uma politica futura leria guide_action por (classe de mao, '
                            'spr_bucket) como commit-or-fold e cruzaria equity do combo '
                            '(OF-3 / enumerador) contra o limiar ~17-33%. NADA aqui esta '
                            'ligado ao motor.',
    }
    return pack


# ----------------------------------------------------------------------------- OF-3
# Boards representativos ANCORADOS em fixtures reais do corpus (squeeze/draw) + no no
# OF-3 do F10 (draws/air enfrentando uma aposta). Range do vilao = premissa de VALOR
# DECLARADA (auditavel), NAO range GTO. Combos do heroi = classes de draw/air concretas.
OF3_BOARDS = [
    {
        'board': ['Kd', 'Td', '6c'], 'texture': 'two-tone, 1 overcard-gap',
        'anchor': 'corpus idx 1466 (KdTd6c, draw) / F10 OF-3 draw node',
        'villain_value_range': ['AA', 'KK', 'QQ', 'TT', '66', 'AK', 'KQ', 'KT', 'AT', 'KJ'],
        'combos': [
            ('Ad5d', 'nut_flush_draw'),
            ('8d3d', 'flush_draw_low'),
            ('QdJd', 'combo_draw_fd_oesd'),     # FD(diamonds)+OESD(A/9 em KQJT)
            ('QhJc', 'oesd'),                   # KQJT -> A ou 9 (aberta dos dois lados)
            ('AcQh', 'two_overcards_gutshot'),  # A,Q overcards + AKQT gutshot(J)
            ('8c3h', 'air'),
        ],
    },
    {
        'board': ['9h', '8s', '2s'], 'texture': 'connected, two-tone spades',
        'anchor': 'corpus idx 1483 (9h8s2s, draw, SPR~1,5)',
        'villain_value_range': ['AA', 'KK', 'QQ', 'TT', '99', '22', '98s', 'T9s', 'A9s'],
        'combos': [
            ('As3s', 'nut_flush_draw'),
            ('Ks4s', 'flush_draw_high'),
            ('7c6c', 'oesd'),
            ('JsTs', 'combo_draw_fd_oesd'),
            ('AhKc', 'two_overcards'),
            ('Kd4c', 'air'),
        ],
    },
    {
        'board': ['8d', '7h', '5h'], 'texture': 'wet low, two-tone hearts',
        'anchor': 'corpus idx 1471 (8d7h5h) / F10 board-conectado',
        'villain_value_range': ['AA', 'KK', 'QQ', '88', '77', '55', 'T9s', '98s', '87s', '76s', '65s'],
        'combos': [
            ('Ah2h', 'nut_flush_draw'),
            ('Kh3h', 'flush_draw_high'),
            ('Tc9d', 'oesd'),                   # 789T -> 6 ou J (96/T9 ja seria made: 56789)
            ('Th9h', 'combo_draw_fd_oesd'),     # FD(hearts)+OESD(789T)
            ('AcKd', 'two_overcards'),
            ('Kc2c', 'air'),
        ],
    },
    {
        'board': ['As', '7c', '4d'], 'texture': 'dry, A-high (air-dominant)',
        'anchor': 'corpus idx 1458/1479 (As7c.. seco) / F10 classe air',
        'villain_value_range': ['AK', 'AQ', 'AJ', 'AT', 'A7s', '77', '44', 'A4s', '55', '66'],
        'combos': [
            ('6h5h', 'oesd'),
            ('KhQh', 'two_overcards_bdfd'),
            ('JcTh', 'air'),
        ],
    },
]

# Precos do no (fracao da aposta -> pot-odds). pot_odds = to_call/(pote_na_mesa+to_call),
# pote_na_mesa ja inclui a aposta do vilao -> f/(1+2f) (confere com F10: 0.206-0.284).
# Calculado pela formula do PROJETO: preflop_equity.required_equity(to_call=f, pot=1+f).
def _po(frac):
    return round(pe.required_equity(frac, 1.0 + frac), 4)


OF3_PRICES = [
    {'label': 'srp_small_f0.33', 'frac': round(1 / 3, 4), 'pot_odds': _po(1 / 3),
     'source': 'F10 no bluff-catch SRP (f~1/3, pot_odds~0.20)'},
    {'label': 'srp_half_f0.50', 'frac': 0.5, 'pot_odds': _po(0.5),
     'source': 'F10 no bluff-catch SRP (f~0.5, pot_odds~0.25)'},
    {'label': 'srp_big_f0.60', 'frac': 0.6, 'pot_odds': _po(0.6),
     'source': 'F10 no bluff-catch SRP (f~0.6, pot_odds~0.273)'},
    {'label': '3bet_shove_spr1.2', 'frac': None, 'pot_odds': 0.30,
     'source': 'guia squeeze SPR~1,2: odds contra ~25-33% (nota idx 1466/1483)'},
]


def _expand_label(lab):
    """'TT'->pares; 'AKs'/'AKo'->suited/offsuit; 'AK' (bare) -> suited + offsuit."""
    lab = lab.strip()
    if len(lab) == 2 and lab[0].upper() == lab[1].upper():
        return pe.hand_to_combos(lab)                      # par
    if len(lab) == 2:                                      # non-pair sem s/o -> ambos
        return pe.hand_to_combos(lab + 's') + pe.hand_to_combos(lab + 'o')
    return pe.hand_to_combos(lab)                          # ja tem s/o


def _build_villain_combos(labels, board):
    out = []
    bset = {pe.parse_card(c) for c in board}
    for lab in labels:
        for combo in _expand_label(lab):
            if not (set(combo) & bset):
                out.append((combo, 1.0))
    return out


def build_of3():
    boards_out = []
    for spec in OF3_BOARDS:
        board = spec['board']
        vr = _build_villain_combos(spec['villain_value_range'], board)
        combos_out = []
        for hand_str, klass in spec['combos']:
            hero = [hand_str[0:2], hand_str[2:4]]
            # Auto-auditoria: categoria da mao feita no FLOP (hero+3 cartas). Draw/air
            # esperado 0 (carta alta) ou 1 (par); >=2 seria mao FEITA mal rotulada.
            flop_cat = pe.eval7([pe.parse_card(c) for c in hero]
                                + [pe.parse_card(c) for c in board])[0]
            eq = pe.equity_vs_range(hero, vr, iters=ITERS, seed=SEED, board=board)
            eq2 = pe.equity_vs_range(hero, vr, iters=ITERS, seed=SEED + 1, board=board)
            eq = None if eq is None else round(eq, 4)
            spread = None if (eq is None or eq2 is None) else round(abs(eq - eq2), 4)
            prices = []
            for p in OF3_PRICES:
                po = p['pot_odds']
                prices.append({
                    'price_label': p['label'],
                    'pot_odds_required': po,
                    'equity_covers_potodds': (None if eq is None else bool(eq >= po)),
                    'margin_pp': (None if eq is None else round((eq - po) * 100, 1)),
                })
            combos_out.append({
                'hero_hand': hand_str,
                'draw_class': klass,
                'hero_flop_category': flop_cat,   # 0=carta alta,1=par (draw/air); >=2=made
                'equity_vs_declared_value_range': eq,
                'equity_mc_spread_pp': (None if spread is None else round(spread * 100, 2)),
                'prices': prices,
                'implied_odds_note': ('SPR~1,2: implied-odds ~0 (stacks ja comprometidos, '
                                      'commit-or-fold). SRP flop: ha 2 ruas de stack atras '
                                      '-> implied-odds positivas p/ draws nut.'),
                'provenance': {
                    'equity': 'ENUMERACAO Monte Carlo preflop_equity.equity_vs_range '
                              '(eval7 7-card exato), iters=%d, seed=%d' % (ITERS, SEED),
                    'villain_range': 'PREMISSA DECLARADA (range de valor/commit do vilao '
                                     'neste board) — NAO e range GTO de solver (LACUNA CFR)',
                    'rule_of_2_and_4': 'cross-check do guia (heuristica de outs); nao usado '
                                       'como numero do pack',
                },
            })
        boards_out.append({
            'board': board,
            'texture': spec['texture'],
            'anchor_corpus': spec['anchor'],
            'villain_value_range_declared': spec['villain_value_range'],
            'villain_combos_count': len(vr),
            'combos': combos_out,
        })
    pack = {
        'schema': OF3_SCHEMA,
        'node_class': 'OF-3',
        'title': 'OF-3 — draws/air por equity/implied-odds por combo',
        'grading': 'equity',
        'method': {
            'equity': 'enumeracao Monte Carlo (preflop_equity.eval7 avaliador exato de '
                      '7 cartas), semente fixa -> deterministico',
            'iters': ITERS, 'seed': SEED,
            'required_equity': 'pot-odds = to_call/(pot+to_call) (preflop_equity.required_equity)',
        },
        'prices': OF3_PRICES,
        'boards': boards_out,
        'LACUNA': {
            'villain_range_gto': 'PENDENTE — range do vilao e PREMISSA declarada por nos, '
                                 'nao saida de solver CFR. Equity e real dado o input; a '
                                 'escolha do range nao e GTO. NAO fabricar range de solver.',
            'mix_frequency': 'PENDENTE — frequencia GTO de call/fold perto do limiar '
                             '(quando equity ~ pot-odds) exige CFR per-no; aqui so ha o '
                             'dado de equity x limiar, nao o mix.',
            'turn_river_runout': 'PENDENTE — equity e all-in ate o showdown; linha de '
                                 'turn/river por carta nao foi destilada (como no pacote SRP).',
        },
        'consumption_note': 'Uma politica futura leria equity_vs_declared_value_range por '
                            'combo e compararia com pot_odds_required do preco do no '
                            '(equity_covers_potodds / margin_pp) para a decisao de pagar '
                            'draw/air por implied-odds. NADA aqui esta ligado ao motor.',
    }
    return pack


# ----------------------------------------------------------------------------- IO
def _write(path, pack):
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(pack, fh, ensure_ascii=False, indent=1)
    return path


def check():
    ok = True
    for path, schema in ((OF2_PATH, OF2_SCHEMA), (OF3_PATH, OF3_SCHEMA)):
        if not os.path.exists(path):
            print('FALTA', path); ok = False; continue
        with open(path, encoding='utf-8') as fh:
            d = json.load(fh)
        assert d['schema'] == schema, (path, d.get('schema'))
        assert 'LACUNA' in d and 'consumption_note' in d, path
        print('OK', os.path.basename(path), 'schema', d['schema'],
              '| entries/boards',
              len(d.get('entries_of2_spr_low', d.get('boards', []))))
    return ok


def main():
    if '--check' in sys.argv:
        sys.exit(0 if check() else 1)
    corpus = json.load(open(CORPUS, encoding='utf-8'))
    of2 = build_of2(corpus)
    of3 = build_of3()
    os.makedirs(OUT_DIR, exist_ok=True)
    _write(OF2_PATH, of2)
    _write(OF3_PATH, of3)
    print('OF-2 ->', OF2_PATH, '| entries SPR-baixo', len(of2['entries_of2_spr_low']),
          '| contexto total', len(of2['entries_all_squeeze_context']))
    print('OF-3 ->', OF3_PATH, '| boards', len(of3['boards']),
          '| combos', sum(len(b['combos']) for b in of3['boards']))


if __name__ == '__main__':
    main()
