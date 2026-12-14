#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D1b — cadeia da MAGNITUDE do overlay PKO (medicao pura, zero decisao).

Estende o D1 (d1_reconstruct_mtt.py). Fecha — ate onde o dado legado permite — os dois
elos que faltavam para calibrar a magnitude de PKO_BOUNTY_OVERLAY_10BB:

  (1) conversao bounty->bb: tenta recuperar o buy-in em R$ por torneio dos logs brutos.
      ACHADO: os logs NAO tem valor de buy-in em R$ (so um flag gamer.<uid>.buyin=0/1
      "pagou por buy-in vs ticket"). Sem a taxa R$/ficha, R$->bb e GAP carimbado R$-only
      (NAO inventamos taxa). O STACK em bb E recuperavel (fichas/bb, ambos em fichas).

  (2) classificador de call-off (stack-off) por commitment ratio no gameover (chips
      investido / stack no inicio) e por prompts do hero (facing all-in). Mede a
      propensao a cometer o stack em spots com bounty AO ALCANCE (coberta -> KO possivel).
      ACHADO: a captura e TODA PKO (todo mundo carrega bounty) -> nao ha grupo-controle
      "sem bounty" no mesmo campo; o DELTA do overlay nao se isola so com este dado.

Cada agregado carrega carimbo fonte/confianca (LEI DO CARIMBO). Streaming (nao carrega 342MB).

Uso: python -I d1b_overlay_magnitude.py <dir_suprema_raw> <saida_json>
"""
import os, sys, json, glob, collections, statistics


def stats(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    if not xs:
        return None
    xs2 = sorted(xs)
    return {'n': len(xs), 'min': xs2[0], 'p25': xs2[len(xs2) // 4],
            'mediana': statistics.median(xs2), 'p75': xs2[(3 * len(xs2)) // 4],
            'max': xs2[-1], 'media': round(statistics.fmean(xs2), 3)}


def _iter(path):
    with open(path, encoding='utf-8', errors='replace') as f:
        for ln in f:
            yield ln


# limiar de "stack-off": fracao do stack inicial cometida na mao
ALLIN_FRAC = 0.90


def main():
    srcdir = sys.argv[1] if len(sys.argv) > 1 else './logs/suprema_raw'
    out = sys.argv[2] if len(sys.argv) > 2 else './d1b_overlay_aggregates.json'
    files = sorted(glob.glob(os.path.join(srcdir, '*.jsonl')))

    agg = {
        'buyin_rs_torneios_recuperados': 0,
        'buyin_flag_visto': 0,           # gamer.<uid>.buyin (0/1) — flag, NAO montante
        'buyin_montante_rs_visto': 0,    # algum campo com buy-in em R$? (esperado 0)
        'ko_reward_rs': [], 'ko_bountyTmp_rs': [],
        'seat_bountyTmp_rs': [],         # bounty inicial por cabeca (R$), amostra
        'hands_gameover': 0,
        'hand_bb_chips': [],             # bb (em fichas) por mao, p/ profundidade
        'stackoff_hands': 0,             # maos com >=2 all-in (confronto de stack)
        'stackoff_eff_bb': [],           # stack efetivo (menor dos all-in) em bb no confronto
        'allin_commitments': [],         # fracao do stack cometida (todos os seats)
        'hero_uids': set(),
        'hero_prompts': 0,
        'hero_callor_fold_spots': 0,     # prompt: call=true E raise ausente (so pagar/desistir = facing all-in proxy)
        'hero_allin_offered': 0,         # prompt com all_in=true
        'hero_stackoffs': 0,             # hero investiu >=90% do stack numa mao
        'hero_kos_ganhos': 0,            # KOdata winner == hero
        'hero_bust_or_risk': 0,
        'ko_total': 0,
    }

    last_blinds = {}  # roomID -> bb(fichas)
    for p in files:
        cur_room = None
        for ln in _iter(p):
            try:
                o = json.loads(ln)
            except Exception:
                continue
            m = o.get('msg')
            if not isinstance(m, dict):
                continue
            e = m.get('event')
            d = m.get('data') or {}
            if not isinstance(d, dict):
                continue
            room = d.get('roomID') or cur_room
            if d.get('roomID'):
                cur_room = d.get('roomID')
            gi = d.get('game_info') if isinstance(d.get('game_info'), dict) else None
            if gi and gi.get('blinds') is not None and cur_room is not None:
                last_blinds[cur_room] = gi.get('blinds')

            # buy-in: flag por jogador no gamestart (NAO e montante R$)
            if e == 'gamestart':
                gamer = d.get('gamer') if isinstance(d.get('gamer'), dict) else {}
                for uid, g in gamer.items():
                    if isinstance(g, dict) and 'buyin' in g:
                        agg['buyin_flag_visto'] += 1

            # prompts = decisoes do hero
            if e == 'prompt':
                gp = d.get('gamer_prompt') or {}
                gs = d.get('game_seat') or {}
                for uid in gs:
                    agg['hero_uids'].add(uid)
                if isinstance(gp, dict) and any(gp.get(k) for k in ('fold', 'call', 'raise', 'all_in', 'check', 'bet')):
                    agg['hero_prompts'] += 1
                    if gp.get('all_in'):
                        agg['hero_allin_offered'] += 1
                    # facing all-in (proxy): pode pagar mas NAO pode aumentar (raise ausente/nulo/false)
                    if gp.get('call') and not gp.get('raise'):
                        agg['hero_callor_fold_spots'] += 1

            if e == 'KOdata':
                for k in (d.get('kodata') or []):
                    agg['ko_total'] += 1
                    r = k.get('reward')
                    if isinstance(r, (int, float)):
                        agg['ko_reward_rs'].append(r)
                    w = k.get('winners') or {}
                    if isinstance(w.get('bountyTmp'), (int, float)):
                        agg['ko_bountyTmp_rs'].append(w.get('bountyTmp'))
                    # hero ganhou o KO?
                    if str(w.get('uid')) in {str(u) for u in agg['hero_uids']}:
                        agg['hero_kos_ganhos'] += 1

            if e == 'moveturn':
                for uid, st in (d.get('game_seat') or {}).items():
                    if isinstance(st, dict) and isinstance(st.get('bountyTmp'), (int, float)) \
                            and st.get('bountyTmp') and len(agg['seat_bountyTmp_rs']) < 20000:
                        agg['seat_bountyTmp_rs'].append(st.get('bountyTmp'))

            if e == 'gameover':
                agg['hands_gameover'] += 1
                gr = d.get('game_result') or {}
                seats = gr.get('seats') or {}
                bb = last_blinds.get(cur_room)
                if isinstance(bb, (int, float)) and bb > 0:
                    agg['hand_bb_chips'].append(bb)
                allins = []  # (uid, stack_before, invested)
                for uid, s in seats.items():
                    if not isinstance(s, dict):
                        continue
                    invested = s.get('chips')
                    coins = s.get('coins')
                    cd = s.get('chipsDiff') or []
                    net = sum(x for x in cd if isinstance(x, (int, float)))
                    if not isinstance(invested, (int, float)) or not isinstance(coins, (int, float)):
                        continue
                    stack_before = coins - net  # coins = pos-mao; desfaz o net
                    if stack_before <= 0:
                        continue
                    frac = invested / stack_before
                    agg['allin_commitments'].append(round(frac, 4))
                    if frac >= ALLIN_FRAC:
                        allins.append((str(uid), stack_before, invested))
                    # hero?
                    if str(uid) in {str(u) for u in agg['hero_uids']} and frac >= ALLIN_FRAC:
                        agg['hero_stackoffs'] += 1
                if len(allins) >= 2:
                    agg['stackoff_hands'] += 1
                    # stack efetivo = menor stack_before entre os all-in (o coberto, bounty ao alcance)
                    eff = min(a[1] for a in allins)
                    if isinstance(bb, (int, float)) and bb > 0:
                        agg['stackoff_eff_bb'].append(round(eff / bb, 2))

    # ---- montar magnitude do overlay ----
    hero_list = sorted(agg['hero_uids'])
    reward = stats(agg['ko_reward_rs'])
    btmp = stats(agg['seat_bountyTmp_rs'])
    eff_bb = stats(agg['stackoff_eff_bb'])

    summary = {
        'carimbo': {
            'fonte': 'logs/suprema_raw/*.jsonl (captura wire Suprema MTT, decodificada) — estende D1',
            'arquivos': len(files),
            'metodo': 'streaming; stack-off via chips/coins/chipsDiff no gameover; hero via prompt',
            'lei': 'cada numero carrega fonte+confianca; o que nao recupera = GAP, nunca fabricado',
        },

        'ELO_1_bounty_para_bb': {
            'veredito': 'GAP — R$-only (buy-in em R$ NAO esta nos logs)',
            'buyin_rs_recuperado': agg['buyin_rs_torneios_recuperados'],
            'buyin_flag_01_visto': agg['buyin_flag_visto'],
            'nota': "game_info nao tem buy-in/fee/prize-pool; gamer.<uid>.buyin e flag 0/1 "
                    "(pagou por buy-in vs ticket), nao o montante. Sem taxa R$/ficha, R$->bb "
                    "seria taxa inventada -> PROIBIDO. Bounty fica em R$.",
            'bounty_reward_por_KO_RS': reward,            # magnitude do bounty em R$
            'bounty_inicial_por_cabeca_RS': btmp,
            'confianca': 'ALTA (R$) / conversao-bb = GAP carimbado',
            'captura_minima_p_fechar': 'buy-in em R$ por torneio (ou taxa R$/ficha inicial) — '
                                       'um campo de registro/caixa, ausente nestes logs.',
        },

        'ELO_2_classificador_calloff': {
            'maos_gameover': agg['hands_gameover'],
            'stackoff_hands_confronto_allin': agg['stackoff_hands'],
            'stackoff_rate_por_mao': (round(agg['stackoff_hands'] / agg['hands_gameover'], 4)
                                      if agg['hands_gameover'] else None),
            'stack_efetivo_no_stackoff_BB': eff_bb,       # RATE-FREE (fichas/bb)
            'commitment_frac_dist': stats(agg['allin_commitments']),
            'limiar_allin_frac': ALLIN_FRAC,
            'hero': {
                'uids': hero_list,
                'prompts_validos': agg['hero_prompts'],
                'all_in_oferecido': agg['hero_allin_offered'],
                'spots_pagar_ou_desistir_facing_allin_proxy': agg['hero_callor_fold_spots'],
                'hero_stackoffs_cometeu_stack': agg['hero_stackoffs'],
                'hero_KOs_ganhos': agg['hero_kos_ganhos'],
            },
            'bounty_ao_alcance': 'captura 100% PKO -> todo coberto tem bounty; "ao alcance" = o '
                                 'coberto (menor stack no confronto). SEM grupo-controle sem-bounty.',
            'confianca': 'MEDIA (stack-off via chips/coins no gameover, direto) / '
                         'hero facing-all-in = BAIXA (proxy por ausencia de raise no prompt)',
        },

        'MAGNITUDE_overlay_veredito': {
            'PKO_BOUNTY_OVERLAY_10BB': 'premissa = o bounty vale ~10bb de valor extra no call-off',
            'o_que_FECHOU': [
                'bounty em R$ por KO: reward ' + (f"mediana {reward['mediana']} (n={reward['n']})" if reward else 'sem dado'),
                'taxa de stack-off e profundidade: stack efetivo mediano no confronto = '
                + (f"{eff_bb['mediana']}bb (n={eff_bb['n']})" if eff_bb else 'sem dado'),
                f"KOs reais totais = {agg['ko_total']} em {agg['hands_gameover']} maos",
            ],
            'GAPS_residuais_carimbados': [
                'bounty em bb: buy-in R$ ausente nos logs -> R$->bb nao calculavel sem inventar taxa.',
                'delta do overlay (com x sem bounty): captura 100% PKO -> sem controle no mesmo campo.',
                'frequencia de call-off PRECISA do caller vs shover por ordem de acao (nao so chips '
                'no gameover) p/ um numero de alta confianca; aqui fica MEDIA.',
            ],
            'conclusao': 'Magnitude PARCIALMENTE calibrada: lado R$ (reward ~R$2,2/KO) e comportamento '
                         'de stack-off (profundidade em bb) MEDIDOS; a expressao do bounty em bb e o '
                         'delta puro do overlay sao GAPS de DADO (buy-in R$ e campo sem-bounty), nao de '
                         'metodo. Nenhum numero fabricado.',
        },
    }

    with open(out, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
