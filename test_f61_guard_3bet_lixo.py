"""F61 — WIRING e A/B da guarda NO_3BET_BLUFF_WITHOUT_FOLDHAPPY_READ através do advisor REAL.

A guarda é o ESPELHO da NO_3BET_BLUFF_VS_STATION na ponta "sem leitura fold-happy": cobre o caso
SEM leitura confiável (torneio cedo / vilão desconhecido — comum), que NÃO passa pela camada
exploit (ela só dispara com HUD confiável). Ponto de inserção: logo DEPOIS do exploit, no mesmo
ramo vs_open de `_advise_from_reading_core`, chamada INCONDICIONAL (com `_vstats` = None no caso
sem leitura).

Prova de 3 fixtures de perfil:
  (1) sem leitura   -> lixo marcado rebaixa (cold->fold, BB->call); K-rag BB freq reduzida;
  (2) station (f3b<30)   -> BYTE-IDÊNTICO (quem trata é a guarda de station, já validada);
  (3) fold-happy (f3b>=55) -> BYTE-IDÊNTICO (a leitura sustenta o blefe).
Pula se o pack real não existe (lab sem ranges)."""
import os
import sys

import pytest

# IMPORTA O CÓDIGO DESTA WORKTREE (não a raiz _repo_software) — é aqui que vive a guarda F61.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import auditar_cobertura_preflop as aud
from preflop_advisor import PreflopAdvisor

VAL = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
pytestmark = pytest.mark.skipif(not os.path.exists(VAL), reason="pack de range real ausente (lab)")

_STATION = {'vpip': 42, 'pfr': 9, 'steal': 10, 'cr': 5, 'threebet': 2,
            'fold3bet': 18, 'cbet': 30, 'foldcbet': 25}      # f3b<30 -> station
_FOLDHAPPY = {'vpip': 25, 'pfr': 20, 'steal': 35, 'cr': 4, 'threebet': 6,
              'fold3bet': 60, 'cbet': 60, 'foldcbet': 50}     # f3b>=55 -> fold-happy


def _adv():
    return PreflopAdvisor.from_files(VAL)


def _vs_open(hero, stk, opener, hud=None, bet=2.0):
    st = aud._table(hero, stk, 'iguais', [(opener, bet)])
    st['pot'] = {'pot_bb': 1.5 + bet}
    st['to_call'] = {'to_call_bb': bet - 1.0}
    if hud:
        st['hud'] = {opener: {'confidence': 'high', 'stats': hud}}
    return st


# ---------------- FIXTURE 1: SEM LEITURA (o caso novo que a guarda cobre) ----------------

def test_wiring_bb_lixo_sem_leitura_vira_call():
    # BB 92o (T4) vs SB open, 40bb, SEM HUD -> base GTO 3beta; guarda rebaixa p/ CALL.
    r = _adv().advise_from_reading(_vs_open('BB', 40.0, 'SB'), ['9s', '2d'],
                                   mode='chip_ev', stage='mid')
    assert r['recommended'] == 'call'
    assert r.get('exploit', {}).get('reason') == 'NO_3BET_BLUFF_BB_TRASH_WITHOUT_READ'
    assert r.get('exploit', {}).get('base') == 'three_bet'


def test_wiring_cold_trash_sem_leitura_nunca_3beta():
    # Invariante de segurança: cold-3bet (não-BB) de lixo marcado SEM leitura NUNCA sai como
    # three_bet. Nos únicos nós do pack onde a base GTO 3beta lixo cold (icm curto 25bb), a
    # segurança de stack curto já folda antes da guarda — o end-state fold vale igual. A guarda
    # F61 (ramo cold -> fold, razão NO_3BET_BLUFF_COLD_WITHOUT_READ) é provada no unit e no A/B;
    # aqui provamos que a LINHA não 3beta lixo cold sem leitura.
    for hero, opener, cards in (('HJ', 'LJ', ['Ks', '3d']), ('BTN', 'UTG+1', ['Qs', '3d'])):
        r = _adv().advise_from_reading(_vs_open(hero, 25.0, opener), cards,
                                       mode='icm', stage='pre_itm')
        assert r['recommended'] != 'three_bet', (hero, cards, r.get('recommended'))


# ---------------- FIXTURE 2: STATION -> byte-idêntico ----------------

def test_wiring_station_mantem_guarda_de_station():
    # Com leitura station, QUEM trata é a guarda de station (vira call por OUTRA razão).
    r = _adv().advise_from_reading(_vs_open('BB', 40.0, 'SB', hud=_STATION), ['9s', '2d'],
                                   mode='chip_ev', stage='mid')
    assert r['recommended'] == 'call'
    assert r.get('exploit', {}).get('reason') == 'NO_3BET_BLUFF_VS_STATION'   # NÃO a da F61


# ---------------- FIXTURE 3: FOLD-HAPPY -> byte-idêntico ----------------

def test_wiring_foldhappy_sustenta_o_3bet():
    # Com leitura fold-happy (f3b>=55) a guarda F61 NÃO dispara: o 3bet-blefe FICA.
    r = _adv().advise_from_reading(_vs_open('BB', 40.0, 'SB', hud=_FOLDHAPPY), ['9s', '2d'],
                                   mode='chip_ev', stage='mid')
    assert r['recommended'] == 'three_bet'
    assert 'EXPLOIT_PREFLOP_NO_3BET_BLUFF' not in ' '.join(r.get('caveats') or [])


# ---------------- A/B de classe: station & fold-happy byte-idênticos vs exploit-only ----------

def _class_ab():
    """Varre a classe de lixo-3bet do pack e, para station/fold-happy, prova que rodar a guarda
    F61 DEPOIS do exploit é byte-idêntico a rodar só o exploit (0 diffs)."""
    import json
    import preflop_exploit as px
    d = json.load(open(VAL, encoding='utf-8'))
    hands = d['hands']
    vs = [n for n in d['nodes'] if n['spot'] == 'vs_open']

    def advice_for(n, i):
        acts, freq = n['actions'], n['freq']
        mix = [dict(action=a, frequency=freq[a][i]) for a in acts if freq[a][i] > 0]
        if not mix:
            return None
        rec = max(mix, key=lambda m: m['frequency'])['action']
        return dict(status='ADVICE', hand=hands[i], recommended=rec, mix=mix, caveats=[])

    def key(a):
        return (a.get('recommended'),
                tuple(sorted((m['action'], round(m['frequency'], 9)) for m in (a.get('mix') or []))))

    diffs = {'station': 0, 'foldhappy': 0}
    touched_noread = 0
    for n in vs:
        hero = n['hero']
        for i in range(len(hands)):
            a = advice_for(n, i)
            if a is None:
                continue
            # fixture 1: sem leitura
            out1 = px.guard_3bet_bluff_needs_read(dict(a), None, hero_position=hero)
            if key(out1) != key(a):
                touched_noread += 1
            # fixtures 2/3: exploit-only vs exploit+guard
            for name, stats in (('station', _STATION), ('foldhappy', _FOLDHAPPY)):
                base = px.exploit_preflop(dict(a), stats, spot='vs_open')
                wg = px.guard_3bet_bluff_needs_read(dict(base), stats, hero_position=hero)
                if key(base) != key(wg):
                    diffs[name] += 1
    return diffs, touched_noread


def test_ab_station_e_foldhappy_byte_identicos():
    diffs, touched = _class_ab()
    assert diffs['station'] == 0, diffs
    assert diffs['foldhappy'] == 0, diffs
    # a guarda MUDA coisa no caso sem leitura (senão não estaria fazendo nada)
    assert touched > 1000, touched
