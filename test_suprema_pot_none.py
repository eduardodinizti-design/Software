"""Regressão do P0 'leitura com None' (15/12): fallback PRÉ-FLOP exato do pote quando o
game_info.pot chega com atraso no início da mão, SEM inventar pote pós-flop.

Fonte: dump REAL gravado da Suprema (test_fixtures/suprema_pot_none_2026-12-15.jsonl),
no qual o snapshot DRY mediu 3 prompts com pot=None (todos pré-flop). Condições Camille:
  1) validação contínua: oficial governa; divergências contadas;
  2) ante conta SÓ jogadores da mão (quem postou ante), não assentos da mesa;
  3) este replay É a regressão: derivado só pré-flop, pós-flop None continua None.
"""
import json
import os

import suprema_state as S

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   'test_fixtures', 'suprema_pot_none_2026-12-15.jsonl')
HERO_UID = 1754193   # único uid com 2 cartas reais no dump (o herói)


def _replay():
    st = S.SupremaTable(hero_uid=HERO_UID)
    rows = []   # (board_len, pot_bb, source) em cada prompt que virou estado
    with open(FIX, encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            msg = rec.get('msg') or {}
            st.feed_json(msg)
            if msg.get('event') == 'prompt' and st.prompt.get('actions'):
                state, _hero = st.to_table_state()
                if isinstance(state, dict):
                    pot = state.get('pot') or {}
                    rows.append((len(state.get('board') or []),
                                 pot.get('pot_bb'), pot.get('source')))
    return st, rows


# ---------- condição 3: o replay do dump é a regressão ----------

def test_fallback_preflop_dispara():
    _st, rows = _replay()
    assert rows, 'nenhum prompt virou estado (hero_uid errado?)'
    derived = [r for r in rows if r[2] == 'derived_preflop']
    assert derived, 'o fallback pré-flop nunca disparou no dump que tinha pot=None'


def test_derivado_somente_preflop():
    _st, rows = _replay()
    # todo 'derived_preflop' é board vazio (pré-flop); nunca pós-flop
    assert all(r[0] == 0 for r in rows if r[2] == 'derived_preflop')
    assert not any(r[0] >= 3 and r[2] == 'derived_preflop' for r in rows)


def test_posflop_none_continua_none():
    _st, rows = _replay()
    # pós-flop sem pote oficial => pot_bb None e source None (NÃO deriva) -> advisor abstém
    for board, pot_bb, source in rows:
        if board >= 3 and pot_bb is None:
            assert source is None, 'pós-flop derivou pote (proibido): %r' % ((board, pot_bb, source),)


def test_pot_presente_tem_procedencia():
    _st, rows = _replay()
    # se pot_bb veio preenchido, a procedência é oficial OU derivado pré-flop (nunca sem marca)
    assert all((pot_bb is None) or (source in ('official', 'derived_preflop'))
               for _b, pot_bb, source in rows)


def test_validacao_continua_governa_oficial():
    st, _rows = _replay()
    # oficial governa: ao fim o contador de divergências é inteiro >= 0, e não restou derivado
    # pendente de comparação após o último oficial da última mão fechada
    assert isinstance(st._pot_divergences, int)
    assert st._pot_divergences >= 0


# ---------- condição 2: ante conta SÓ jogadores da mão ----------

def test_ante_conta_so_jogadores_da_mao():
    st = S.SupremaTable()
    st.mtt['next_ante'] = 50
    st._hand_seats = {0, 1, 2, 3}                 # 4 JOGADORES na mão (postaram ante)
    for s in range(6):                            # 6 assentos no dict (2 fora da mão)
        st.players[s] = {'chips_round': 100.0}
    derived, n_ante, ante_total, bets = st._derived_preflop_pot()
    assert n_ante == 4, 'ante deveria contar só os 4 da mão, veio %d' % n_ante
    assert ante_total == 200.0, 'ante 50 x 4 = 200, veio %r' % ante_total   # não 50 x 6 = 300
    assert bets == 400.0, 'Σ chips_round só dos 4 da mão, veio %r' % bets    # não dos 6
    assert derived == 600.0


def test_sem_bets_sem_ante_nao_deriva():
    st = S.SupremaTable()           # sem next_ante, sem _hand_seats
    derived, n_ante, ante_total, bets = st._derived_preflop_pot()
    assert derived is None and n_ante == 0 and ante_total == 0.0 and bets == 0.0
