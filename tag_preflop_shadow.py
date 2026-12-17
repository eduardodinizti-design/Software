"""SHADOW do consumo de TAG MANUAL no PRÉ-FLOP — F19 (padrão F16 §4).

Este é o PRIMEIRO hook de tag manual no pré-flop (achado do F16: a tag manual tem ZERO
hooks hoje — o único consumidor de `tag_plan` é `tag_live`, em sombra, que nem alcança a
decisão). Aqui a tag manual CHEGA ao caminho pré-flop, mas em SHADOW: computa o que a REGRA
faria, LOGA o delta, e NÃO troca o `recommended`. Arme é §7 (gesto do Eduardo); nada arma.

Regra-âncora (JÁ HOMOLOGADA, ditado do Eduardo): vs limp de 🟡 `bote` (bot) -> iso-punish só
QQ+/AK (teto de range DURO [QQ+/AK]). Contra um bot que limpa muito valor, não se isola largo:
só o valor de topo QQ+/AK isola; todo o resto que a régua tight de hoje (`_is_iso_hand`)
isolaria vira LIMP-BEHIND (flat) — mais apertado, nunca mais largo.

Cercas (F16 §2 / regra 9):
  • SHADOW primeiro; sem tag / tag != bote -> decisão BYTE-A-BYTE de hoje (invariância provada).
  • Magnitude BOUNDED e FUNDAMENTADA: a regra iso-vs-bote é ditado homologado; as demais classes
    são MEDIÇÃO (fundado por skill/guia OU PENDENTE), sem armar nada.
  • Tag manual ACIMA de stats (F16 §2.2): o ditado de tag vence stat contrário.
  • SUPERFÍCIE: sidecar pré-flop + log próprio `logs/shadow/tag_preflop_shadow.jsonl`. NÃO toca
    `shadow_mode.make_record`/`_emit_shadow` (F12), nem o sidecar pós-flop over-fold (F18), nem
    clique/ranges/`decisoes.jsonl`.

PURO: não lê tela, não clica, nunca derruba a decisão viva (tudo além do passthrough é
best-effort/try-except). Uso como hook de sombra (padrão `tag_live.attach_shadow`):

    adv = tag_preflop_shadow.attach_shadow(adv, spot=spot, hand=hand, tag=tag_manual)
    # adv['recommended'] INTOCADO; adv['tag_preflop_shadow'] = verdito da regra (observável)
"""
from __future__ import annotations

import json
import os
import time

from tag_plan import canonical

_MODES = ('off', 'shadow', 'armed')
_DEFAULT_LOG = os.path.join('logs', 'shadow', 'tag_preflop_shadow.jsonl')

# Teto de range DURO do ditado homologado: iso-punish vs bote SÓ com QQ+/AK.
# (É QQ+/AK EXATO — mais apertado que o 3bet-valor QQ+/AK/AQs do `preflop_exploit`;
# o ditado do iso-vs-bote não inclui AQs.)
ISO_VALUE_VS_BOTE = frozenset({'QQ', 'KK', 'AA', 'AKs', 'AKo'})

# Spots pré-flop vivos (de `preflop_advisor.infer_live_spot`) por CLASSE de nó do despacho F16.
CLASS_OF_SPOT = {
    'first_in': 'abertura_ou_iso',       # iso vs limp cai aqui (pote limpado) ou abertura pura
    'vs_open': 'vs_abertura',
    'vs_open_shove': 'call_off',
    'vs_3bet': 'vs_3bet',
    'threebet_cold': 'squeeze',
    'abstain': None,
}

_RANKVAL = {'A': 14, 'K': 13, 'Q': 12, 'J': 11, 'T': 10, '9': 9, '8': 8, '7': 7,
            '6': 6, '5': 5, '4': 4, '3': 3, '2': 2}
_RANKS = 'AKQJT98765432'


def mode():
    """shadow (default) | armed | off, de NVT_TAG_PREFLOP. Valor inválido -> shadow (seguro)."""
    v = (os.environ.get('NVT_TAG_PREFLOP') or 'shadow').strip().lower()
    return v if v in _MODES else 'shadow'


# ------------------------------------------------------------- mãos / parsing
def all_hands():
    """As 169 chaves canônicas ('AA','AKs','AKo',...), ordem de grade padrão (A->2)."""
    out = []
    for i, hi in enumerate(_RANKS):
        for j, lo in enumerate(_RANKS):
            if i == j:
                out.append(hi + lo)          # par
            elif i < j:
                out.append(hi + lo + 's')    # suited (hi acima de lo na grade)
            else:
                out.append(lo + hi + 'o')    # offsuit
    # dedup preservando ordem (o laço gera cada não-par 2x: s em cima, o embaixo)
    seen, uniq = set(), []
    for h in out:
        if h not in seen:
            seen.add(h)
            uniq.append(h)
    return uniq


def hand_to_cards(hand):
    """Chave de mão ('AKs'/'T9o'/'55') -> par de cartas representativo (['Ah','Kh']).
    Suited = mesmo naipe; offsuit/par = naipes distintos. Para alimentar `_is_iso_hand`."""
    if not isinstance(hand, str) or len(hand) < 2:
        return None
    r1, r2 = hand[0].upper(), hand[1].upper()
    if r1 not in _RANKVAL or r2 not in _RANKVAL:
        return None
    suited = hand.endswith('s')
    s1, s2 = ('h', 'h') if suited else ('h', 'd')
    return [r1 + s1, r2 + s2]


def _is_iso_hand_today(hand):
    """A mão entra na régua TIGHT de iso de HOJE (`preflop_advisor._is_iso_hand`)?
    Import preguiçoso (preflop_advisor puxa o pack); fallback re-derivado se indisponível.
    É o conjunto que HOJE isolaria sobre um limper — a base do fallback byte-a-byte."""
    cards = hand_to_cards(hand)
    if cards is None:
        return False
    try:
        from preflop_advisor import _is_iso_hand
        return bool(_is_iso_hand(cards))
    except Exception:                                        # noqa: BLE001 — sombra nunca quebra
        return _iso_fallback(hand)


def _iso_fallback(hand):
    """Reimplementação da régua _is_iso_hand (pares 66+; Ax suited wheel+A9s+; suited
    broadways KQs/KJs/QJs/JTs; offsuit AKo/AQo/AJo/ATo/KQo). Só p/ quando o advisor não
    importa (ambiente mínimo) — mesmo conjunto, para a sombra ter sempre uma régua."""
    c = hand_to_cards(hand)
    if not c:
        return False
    v1, v2 = _RANKVAL[c[0][0]], _RANKVAL[c[1][0]]
    hi, lo = max(v1, v2), min(v1, v2)
    suited = hand.endswith('s')
    pair = (v1 == v2)
    if pair:
        return hi >= 6                                       # 66+
    if suited and hi == 14:
        return lo in (2, 3, 4, 5) or lo >= 9                 # A2s-A5s + A9s+
    if suited and ((hi == 13 and lo in (12, 11)) or (hi == 12 and lo == 11)
                   or (hi == 11 and lo == 10)):
        return True                                          # KQs/KJs/QJs/JTs
    if not suited and ((hi == 14 and lo in (10, 11, 12, 13))  # AKo/AQo/AJo/ATo
                       or (hi == 13 and lo == 12)):           # KQo
        return True
    return False


def is_iso_value_vs_bote(hand):
    """A mão é o teto de VALOR QQ+/AK do ditado (única que isola vs bote)?"""
    return canonical_hand(hand) in ISO_VALUE_VS_BOTE


def canonical_hand(hand):
    """Normaliza a chave de mão à forma da grade ('kas'->'AKs', 'aa'->'AA')."""
    if not isinstance(hand, str) or len(hand) < 2:
        return None
    r1, r2 = hand[0].upper(), hand[1].upper()
    if r1 not in _RANKVAL or r2 not in _RANKVAL:
        return None
    suffix = hand[2:].lower()
    if r1 == r2:
        return r1 + r2
    hi, lo = (r1, r2) if _RANKVAL[r1] >= _RANKVAL[r2] else (r2, r1)
    suited = 's' if suffix.startswith('s') else 'o'
    return hi + lo + suited


# ------------------------------------------------------- REGRA iso vs limp (bote)
def iso_vs_limp_verdict(hand, tag, *, live_is_iso=None):
    """O que a REGRA iso-vs-limp faria com esta mão, dada a tag do limper. SHADOW — só
    descreve; não altera nada. `live_is_iso`: se o fluxo de hoje isolaria a mão (default =
    régua `_is_iso_hand`). Devolve dict verdito (would_modulate, base, shadow, reason, ...)."""
    t = canonical(tag) if tag else None
    today_iso = _is_iso_hand_today(hand) if live_is_iso is None else bool(live_is_iso)
    base = 'iso_raise' if today_iso else 'limp_behind_or_fold'
    verdict = dict(klass='iso_vs_limp', tag=t, hand=canonical_hand(hand),
                   magnitude='[QQ+/AK]', fundamento='ditado_homologado',
                   base=base, shadow=base, would_modulate=False, reason=None)
    # FALLBACK byte-a-byte: só o ditado de `bote` modula. Sem tag / outra tag -> idêntico.
    if t != 'bote':
        verdict['reason'] = 'NO_BOTE_TAG_FALLBACK_LEGADO' if t else 'NO_TAG_FALLBACK_LEGADO'
        return verdict
    # bote: teto de range QQ+/AK. Mão fora do teto que HOJE isolaria -> LIMP-BEHIND (demote).
    if today_iso and not is_iso_value_vs_bote(hand):
        verdict.update(shadow='limp_behind', would_modulate=True,
                       reason='ISO_PUNISH_VS_BOTE_CAP_QQ_AK')
    elif today_iso:
        verdict['reason'] = 'ISO_VALUE_QQ_AK_KEPT'           # QQ+/AK: isola (é valor) — sem mudança
    else:
        verdict['reason'] = 'NOT_ISO_HAND_TODAY'             # já não isolaria -> nada a apertar
    return verdict


def enumerate_iso_vs_limp_diff(hands=None):
    """DIFF ENUMERADO (padrão F9) da regra iso-vs-bote sobre a grade de 169 mãos:
    para cada mão, (iso de HOJE × iso sob a regra QQ+/AK). Devolve dict com o conjunto
    que isola hoje, o que a regra mantém, e a LISTA de demotions (iso_raise->limp_behind)."""
    hands = hands or all_hands()
    today_iso, rule_iso, demoted = [], [], []
    for h in hands:
        v = iso_vs_limp_verdict(h, 'bote')
        if v['base'] == 'iso_raise':
            today_iso.append(v['hand'])
            if v['would_modulate']:
                demoted.append(v['hand'])
            else:
                rule_iso.append(v['hand'])
    return dict(total_hands=len(hands), today_iso=today_iso, rule_iso=rule_iso,
                demoted=demoted, n_today=len(today_iso), n_rule=len(rule_iso),
                n_demoted=len(demoted))


# ------------------------------------------- MEDIÇÃO das demais classes (F16 §1)
# Cada entrada: (classe, tag) -> o que a tag MODULARIA, a magnitude bounded e o fundamento.
# status: 'ditado_homologado' (arma 1º, iso-vs-bote) | 'fundado' (guia/skill, PENDENTE wiring)
#         | 'pendente' (apply=None no tag_plan, Eduardo define). NADA arma: é só a medição.
CLASS_MEASUREMENT = {
    'abertura': [
        dict(tag='nit', modula='fold->raise mais mãos jogáveis (over-folda a blind)',
             magnitude='[Tier+]', status='fundado'),
        dict(tag='fish', modula='aperta o steal de ar puro offsuit (pagam)',
             magnitude='[R>=10%]', status='fundado'),
        dict(tag='bote', modula='aperta o steal de ar (range face-up paga)',
             magnitude='[R>=10%]', status='fundado'),
        dict(tag='amigo', modula='não abrir por puro roubo contra o amigo',
             magnitude='avoid', status='ditado'),
        dict(tag='maníaco', modula='indefinido (apply=None)', magnitude='-', status='pendente'),
    ],
    'vs_abertura': [
        dict(tag='amigo', modula='opener amigo -> FOLD 100% (precede exploit)',
             magnitude='fold_total', status='ditado'),
        dict(tag='fish', modula='fold->call (isola o peixe); 3bet só valor QQ+/AK/AQs',
             magnitude='[R>=10%]+QQ+/AK/AQs', status='fundado'),
        dict(tag='nit', modula='aperta flat marginal; sem 3bet-blefe (call misto->fold)',
             magnitude='[R>=10%]', status='fundado'),
        dict(tag='bote', modula='overfold marginais à linha face-up; JAM só valor QQ+/AK',
             magnitude='[R>=10%]+QQ+/AK', status='fundado_homologar'),
        dict(tag='maníaco', modula='indefinido (apply=None)', magnitude='-', status='pendente'),
    ],
    'vs_3bet': [
        dict(tag='amigo', modula='3bettor amigo -> FOLD (precede exploit)',
             magnitude='fold_total', status='ditado'),
        dict(tag='nit', modula='overfold nosso 4bet-blefe; call marginal (3bet=AA/KK)',
             magnitude='[R>=10%]', status='fundado'),
        dict(tag='maníaco', modula='defender mais largo (call/4bet-blefe)',
             magnitude='[R>=10%]', status='pendente'),
    ],
    'squeeze': [
        dict(tag='amigo', modula='não squeezar por confronto; honesto/fold',
             magnitude='avoid', status='ditado'),
        dict(tag='fish', modula='squeeze só de VALOR QQ+/AK (sem fold-equity)',
             magnitude='[R>=10%]+QQ+/AK', status='fundado'),
        dict(tag='nit', modula='squeeze-blefe largo OU fold marginal (dois efeitos)',
             magnitude='[R>=10%]', status='pendente'),
    ],
    'iso_vs_limp': [
        dict(tag='bote', modula='iso-punish só QQ+/AK (teto de range duro)',
             magnitude='[QQ+/AK]', status='ditado_homologado'),
        dict(tag='fish', modula='iso mais largo p/ VALOR (isola o peixe IP)',
             magnitude='[R>=10%]', status='fundado'),
        dict(tag='amigo', modula='limp-behind / não isolar (evitar confronto)',
             magnitude='avoid', status='ditado'),
        dict(tag='nit', modula='indefinido (limp de nit ambíguo)', magnitude='-', status='pendente'),
        dict(tag='maníaco', modula='indefinido (apply=None)', magnitude='-', status='pendente'),
    ],
    'defesa_blind': [
        dict(tag='amigo', modula='não defender; fold (check se de graça)',
             magnitude='fold/check_gratis', status='ditado'),
        dict(tag='fish', modula='defender mais largo (open fraco/largo)',
             magnitude='[R>=10%]', status='fundado'),
        dict(tag='maníaco', modula='defender mais largo', magnitude='[R>=10%]', status='fundado'),
        dict(tag='nit', modula='defender menos (open forte)', magnitude='[R>=10%]', status='fundado'),
    ],
    'call_off': [
        dict(tag='amigo', modula='shover amigo -> fold (evitar confronto)',
             magnitude='fold', status='ditado'),
        dict(tag='nit', modula='exigir mais equity (foldar mais)',
             magnitude='[Deq<=+0.06]', status='fundado_pendente_mapear'),
        dict(tag='bote', modula='exigir mais equity (shove=valor capado)',
             magnitude='[Deq<=+0.06]', status='fundado_pendente_mapear'),
        dict(tag='maníaco', modula='pagar mais largo (shova leve)',
             magnitude='[Deq<=-0.06]', status='pendente'),
    ],
}


def measure_classes():
    """Medição estruturada de TODAS as classes (F16 §1): por classe, o que cada tag
    MODULARIA, a magnitude bounded e o fundamento (ditado/fundado × PENDENTE). É a tabela
    da medição — NADA arma. Só o iso-vs-bote (status 'ditado_homologado') tem regra viva
    em sombra; o resto é desenho medido (sombra->diff->flip é §7)."""
    summary = {}
    for klass, rows in CLASS_MEASUREMENT.items():
        armable = [r for r in rows if r['status'] == 'ditado_homologado']
        pending = [r for r in rows if r['status'].startswith('pendente')
                   or r['status'] == 'pendente']
        summary[klass] = dict(reads=rows, n_reads=len(rows),
                              n_armable_now=len(armable),
                              n_pending=sum(1 for r in rows if 'pendente' in r['status']
                                            or r['status'] == 'pendente'))
    return summary


# ------------------------------------------------------------------- logging
def _log_path():
    return os.environ.get('NVT_TAG_PREFLOP_LOG') or _DEFAULT_LOG


def _now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def _write(rec):
    """Append best-effort no JSONL + 1 linha no stdout. NUNCA levanta."""
    try:
        print('[tag_preflop:%s] %s' % (rec.get('kind'), json.dumps(rec, ensure_ascii=False)),
              flush=True)
    except Exception:                                        # noqa: BLE001
        pass
    path = _log_path()
    try:
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(path, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception:                                        # noqa: BLE001
        pass


# --------------------------------------------------------- dedupe por spot
_SEEN = {}
_SEEN_MAX = 1024


def reset():
    _SEEN.clear()


def _first_time(sig):
    if sig in _SEEN:
        return False
    if len(_SEEN) >= _SEEN_MAX:
        _SEEN.clear()
    _SEEN[sig] = time.time()
    return True


# ------------------------------------------------------------- HOOK de sombra
def attach_shadow(advice, *, spot, hand, tag, villain_pos=None, hero_pos=None):
    """HOOK pré-flop em SOMBRA (padrão `tag_live.attach_shadow`): pendura em
    `advice['tag_preflop_shadow']` o verdito da regra iso-vs-limp (quando o spot é pote
    limpado e há limper taggeado) + a classe medida do spot. NÃO altera `recommended`
    (SHADOW). Loga cobertura + delta 1x por spot. No-op em OFF. Devolve o próprio advice.

    INVARIANTE: em shadow/off o `advice['recommended']` sai IDÊNTICO ao de entrada (a
    sombra só ANEXA campos observáveis). Arme (trocar recommended) é §7 = Eduardo."""
    if not isinstance(advice, dict):
        return advice
    m = mode()
    if m == 'off':
        return advice
    t = canonical(tag) if tag else None
    klass = CLASS_OF_SPOT.get(spot)
    shadow = dict(klass=klass, tag=t, spot=spot, mode=m, validated=False)
    verdict = None
    # A regra viva do F19 é iso-vs-limp: só em pote limpado (first_in) com limper taggeado.
    if spot == 'first_in' and hand is not None:
        verdict = iso_vs_limp_verdict(hand, tag)
        shadow['iso_vs_limp'] = verdict
    advice['tag_preflop_shadow'] = shadow
    # log (cobertura/delta) 1x por spot — best-effort, nunca derruba a decisão
    try:
        sig = (spot, canonical_hand(hand), t, hero_pos, villain_pos)
        if _first_time(sig):
            base_rec = advice.get('recommended')
            would = bool(verdict and verdict.get('would_modulate'))
            _write(dict(ts=_now(), kind=('delta' if would else 'coverage'), mode=m,
                        spot=spot, klass=klass, hand=canonical_hand(hand), tag=t,
                        hero_pos=hero_pos, villain_pos=villain_pos,
                        live_recommended=base_rec,
                        tag_present=bool(t), would_modulate=would,
                        shadow_rule=(verdict or {}).get('reason'),
                        shadow_to=(verdict or {}).get('shadow')))
    except Exception:                                        # noqa: BLE001
        pass
    return advice


# -------------------------------------------------- FIAÇÃO VIVA EM SOMBRA (Passo 2)
# Resolve o spot / a mão / a tag MANUAL do vilão-sujeito a partir do estado vivo e chama
# `attach_shadow`. É o ÚNICO ponto que o seam do emit pré-flop (`suprema_state`) toca: 1 linha,
# best-effort. NUNCA muta `recommended`/mix/sizing. Default shadow; off = no-op (kill-switch).
_STORE_CACHE = {'store': None, 'loaded': False}


def _default_store():
    """TagStore vivo (logs/player_tags.json) cacheado. Ausente/ilegível -> None (read vazio).
    NÃO cria arquivo; só lê o que o grind marcou. Read de tag provável vazio hoje — sinaliza."""
    if _STORE_CACHE['loaded']:
        return _STORE_CACHE['store']
    st = None
    try:
        from player_tags import TagStore
        st = TagStore.load()
    except Exception:                                        # noqa: BLE001
        st = None
    _STORE_CACHE['store'] = st
    _STORE_CACHE['loaded'] = True
    return st


def reset_store():
    _STORE_CACHE['store'] = None
    _STORE_CACHE['loaded'] = False


def cards_to_hand(cards):
    """Par de cartas vivo (['Ah','Kd']) -> chave de mão canônica ('AKo'). None se ilegível."""
    try:
        r1, s1 = cards[0][0].upper(), cards[0][1]
        r2, s2 = cards[1][0].upper(), cards[1][1]
    except Exception:                                        # noqa: BLE001
        return None
    if r1 not in _RANKVAL or r2 not in _RANKVAL:
        return None
    if r1 == r2:
        return r1 + r2
    hi, lo = (r1, r2) if _RANKVAL[r1] >= _RANKVAL[r2] else (r2, r1)
    return hi + lo + ('s' if s1 == s2 else 'o')


def _live_spot(state):
    """Spot pré-flop do estado vivo, pelo MESMO classificador do advisor (SÓ LEITURA)."""
    try:
        from preflop_advisor import infer_live_spot
        return (infer_live_spot(state) or {}).get('spot')
    except Exception:                                        # noqa: BLE001
        return None


def _resolve_subject_tag(state, seat_to_id, store):
    """Tag MANUAL do vilão-sujeito da regra (+ a posição dele), ou (None, None). Para o
    iso-vs-limp o sujeito é o limper 🟡 bote; preferimos `bote` entre os vilões taggeados
    (o ditado), senão a 1ª tag vista. Puro: lê positions + seat_to_id + TagStore. Vazio -> None."""
    if store is None:
        return None, None
    positions = state.get('positions') or {}
    seat_to_id = seat_to_id or {}
    tagged = []
    for seat, pos in positions.items():
        if seat == 'hero':
            continue
        uid = seat_to_id.get(seat)
        if uid is None:
            continue
        t = store.tag_of(str(uid))
        if t:
            tagged.append((canonical(t), pos))
    if not tagged:
        return None, None
    for t, p in tagged:                                      # o ditado é vs `bote`: prefere bote
        if t == 'bote':
            return t, p
    return tagged[0]


def attach_live_shadow(advice, *, state, hero_cards, seat_to_id=None, store=None):
    """HOOK VIVO em SOMBRA para o emit PRÉ-FLOP (seam do `suprema_state`). Resolve spot/mão/tag
    do estado vivo e chama `attach_shadow`. NUNCA muta a decisão (`recommended`/mix/sizing/
    roteamento) — só anexa `advice['tag_preflop_shadow']` + loga no log próprio. off = no-op
    (kill-switch). Best-effort: qualquer falha -> advice intocado (nunca derruba o vivo)."""
    if not isinstance(advice, dict):
        return advice
    if mode() == 'off':
        return advice
    try:
        spot = _live_spot(state)
        hand = cards_to_hand(hero_cards) if isinstance(hero_cards, (list, tuple)) else None
        store = store if store is not None else _default_store()
        tag, vpos = _resolve_subject_tag(state, seat_to_id, store)
        hero_pos = (state.get('positions') or {}).get('hero')
        attach_shadow(advice, spot=spot, hand=hand, tag=tag, villain_pos=vpos, hero_pos=hero_pos)
    except Exception:                                        # noqa: BLE001 — sombra nunca derruba o vivo
        pass
    return advice
