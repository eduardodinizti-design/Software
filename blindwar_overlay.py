"""BLIND WAR (SB×BB) — OVERLAY DE PERFIL (§7 HUD/tags) + ICM-BOLHA (§8) — spec Henrique 13/12.

SOMBRA e STANDALONE — IMPACTO EM DECISÃO = ZERO. Camada de PERFIL por cima das tabelas-mãe
SOLVER de `blindwar_policy`: redistribui a distribuição (com número), nunca vira veredito. Usa
as primitivas próprias de `blindwar_policy` (import DENTRO da mesma branch — permitido; o que é
proibido é importar das branches squeeze/3bet).

§7 — PLAYBOOK (regras DURAS da spec; magnitudes finas marcadas construção/S0 = PENDENTE doc):
  - 🟡 BOT no SB (REGRA Nº1): o limp do bot = TOPO (~99% valor). O iso LARGO do §3 DESLIGA:
    pune SÓ QQ+/AK; o resto jogável vai de CHECK ATRÁS (limp behind). Iso wide vs bot = erro
    que a spec PROÍBE.
  - SB station/recreativo: limpa e desiste -> o iso do BB ALARGA (§3 vira PISO, não teto).
  - ⬜ Nit no SB: limp mais forte que a população -> iso ENCOLHE um degrau (meio caminho pro bot).
  - 🟠 Maníaco no BB: isola/ataca demais -> o SB mistura limp-raise/limp-shove com miolo forte
    (ARMADILHA) e o limp-call defende mais largo (afeta SB_VS_ISO).
  - 🔴 Amigo/NVT: anticolisão governa o blind war inteiro na Suprema — SEM iso de exploit, SEM
    armadilha: check e honestidade. A política NVT SOBREPÕE a spec.

§8 — ICM: as tabelas são chipEV. Perto da bolha/FT o LIMP-SHOVE (SB_VS_ISO) e o ISO DE BLEFE
(BB_VS_LIMP, combo não-premium) ENCOLHEM PRIMEIRO; o valor (premium) só depois. NUNCA cresce.

[[nvt-cash-lei-cores-tag-adaptacao-1112]] [[nvt-regra-master-sem-autonomia]]
"""
from __future__ import annotations

import blindwar_policy as bw

# ====================================================================================
# PERFIS (alinhados às cores/tags da spec e a hud_exploit.classify_villain).
# ====================================================================================
PROFILE_REG = 'reg'              # 🔵 base, sem desvio
PROFILE_BOT = 'bot'              # 🟡 bot no SB: limp = topo -> iso wide OFF (só QQ+/AK)
PROFILE_STATION = 'station'      # SB recreativo: limpa e desiste -> iso ALARGA
PROFILE_NIT = 'nit'              # ⬜ SB nit: limp mais forte -> iso ENCOLHE um degrau
PROFILE_MANIAC = 'maniac'        # 🟠 BB maníaco: SB arma trap + limp-call mais largo
PROFILE_FRIEND = 'friend'        # 🔴 amigo/NVT: anticolisão -> SEM exploit (sobrepõe tudo)
PROFILE_UNKNOWN = 'unknown'      # sem dado -> base (solve)

# Magnitudes BOUNDED (source='construcao'/S0 — PENDENTE calibração da Camille no doc).
ISO_WIDEN_STATION = 0.15         # station: fração de 'check' que migra p/ 'iso'
ISO_SHRINK_NIT = 0.08            # nit: fração de 'iso' que migra p/ 'check' (< bot; "um degrau")
TRAP_FROM_FOLD_MANIAC = 0.12     # maníaco: fração de 'limp_fold' que vira defesa mais larga
TRAP_TO_AGGRO_MANIAC = 0.10      # maníaco: fração de 'limp_call' que vira armadilha (raise/shove)


# ====================================================================================
# §7 OVERLAY DA DECISÃO DO BB (BB_VS_LIMP) — o iso do BB por perfil do SB.
# ====================================================================================
def apply_bb_iso_overlay(dist, sb_profile, combo, *, suprema=False):
    """Redistribui a distribuição do BB vs limp (check/iso/all_in) pelo PERFIL do SB (§7).
    `combo` decide o que o bot deixa passar (QQ+/AK = premium). Devolve dist normalizada.

    Regras DURAS:
      - friend/NVT (🔴): na Suprema SEM exploit -> iso e all_in OFF, tudo em 'check' (honestidade).
      - bot (🟡): iso wide OFF. Combo premium (QQ+/AK) MANTÉM o iso; qualquer outro -> migra
        iso+all_in p/ 'check' (limp behind). É a regra nº1 do playbook.
      - station: iso ALARGA (migra 'check' -> 'iso', bounded).
      - nit: iso ENCOLHE um degrau (migra 'iso' -> 'check', bounded, menor que o bot zera).
      - reg/unknown: base (no-op)."""
    acts = bw.BB_VS_LIMP_ACTIONS
    d = {k: float(dist.get(k, 0.0)) for k in acts}
    is_premium = bw.continuation_class(combo) == 'premium'

    if sb_profile == PROFILE_FRIEND:
        # anticolisão: sem iso de exploit nem all-in -> tudo check (honestidade). Sobrepõe tudo.
        return bw.migrate_mass(d, acts, ['iso', 'all_in'], 'check')

    if sb_profile == PROFILE_BOT:
        if is_premium:
            return bw._normalize(d, acts)            # QQ+/AK continuam punindo o limp do bot
        return bw.migrate_mass(d, acts, ['iso', 'all_in'], 'check')   # iso wide OFF

    if sb_profile == PROFILE_STATION:
        move = d['check'] * ISO_WIDEN_STATION
        d['check'] -= move
        d['iso'] += move
        return bw._normalize(d, acts)

    if sb_profile == PROFILE_NIT:
        move = d['iso'] * ISO_SHRINK_NIT
        d['iso'] -= move
        d['check'] += move
        return bw._normalize(d, acts)

    return bw._normalize(d, acts)                    # reg / unknown / maniac (não é do SB)


# ====================================================================================
# §7 OVERLAY DA RESPOSTA DO SB (SB_VS_ISO) — armadilha vs maníaco no BB.
# ====================================================================================
def apply_sb_response_overlay(dist, bb_profile, *, suprema=False):
    """Redistribui a resposta do SB ao iso (limp_fold/limp_call/limp_raise/limp_shove) pelo
    PERFIL do BB (§7). Devolve dist normalizada.

      - maníaco (🟠): o SB defende MAIS LARGO (migra limp_fold -> limp_call) e ARMA (migra
        parte do limp_call p/ limp_raise se existir, senão limp_shove = miolo forte).
      - friend/NVT (🔴): sem armadilha -> base honesta (no-op; a anticolisão já foldou o exploit
        do lado do BB).
      - reg/unknown: base (no-op)."""
    acts = bw.SB_VS_ISO_ACTIONS
    d = {k: float(dist.get(k, 0.0)) for k in acts}

    if bb_profile == PROFILE_MANIAC:
        # defende mais largo
        widen = d['limp_fold'] * TRAP_FROM_FOLD_MANIAC
        d['limp_fold'] -= widen
        d['limp_call'] += widen
        # arma: parte do call vira agressão (raise se há ramo, senão shove)
        trap = d['limp_call'] * TRAP_TO_AGGRO_MANIAC
        d['limp_call'] -= trap
        if d['limp_raise'] > 0:
            d['limp_raise'] += trap
        else:
            d['limp_shove'] += trap
        return bw._normalize(d, acts)

    return bw._normalize(d, acts)


# ====================================================================================
# §8 ICM-BOLHA: o blefe/limp-shove encolhe PRIMEIRO. Rampa dupla (como no 3bet): a ação de
# risco "de blefe" some em discount<=0,5; o valor (premium) só começa a cair acima disso.
# ====================================================================================
def apply_bubble_icm(dist, spot, discount, combo=None):
    """Aplica o ICM de bolha (§8) à distribuição de `spot` (de SPOTS). `discount` em [0,1].

      - sb_vs_iso: o LIMP-SHOVE (e o limp-raise) encolhem; a massa vai p/ limp_fold. O shove
        (risco de stack inteiro) encolhe com rampa ACELERADA (sai primeiro).
      - bb_vs_limp: o ISO DE BLEFE (combo NÃO-premium) encolhe -> migra iso+all_in p/ check.
        Combo premium = valor: só encolhe em discount alto (rampa lenta).
      - sb_open: all-in direto encolhe (risco), migra p/ limp.
    source='construcao' (a rampa é construção)."""
    f = min(1.0, max(0.0, float(discount)))
    if spot == 'sb_vs_iso':
        acts = bw.SB_VS_ISO_ACTIONS
        d = {k: float(dist.get(k, 0.0)) for k in acts}
        # shove sai primeiro (rampa 2x); raise depois (rampa 1x)
        cut_shove = d['limp_shove'] * min(1.0, 2.0 * f)
        cut_raise = d['limp_raise'] * f
        d['limp_shove'] -= cut_shove
        d['limp_raise'] -= cut_raise
        d['limp_fold'] += cut_shove + cut_raise
        return bw._normalize(d, acts)
    if spot == 'bb_vs_limp':
        acts = bw.BB_VS_LIMP_ACTIONS
        is_premium = combo is not None and bw.continuation_class(combo) == 'premium'
        # blefe (não-premium): rampa 2x; valor (premium): rampa max(0, 2f-1)
        frac = max(0.0, 2.0 * f - 1.0) if is_premium else min(1.0, 2.0 * f)
        d = {k: float(dist.get(k, 0.0)) for k in acts}
        cut = (d['iso'] + d['all_in']) * frac
        mv_iso = d['iso'] * frac
        mv_all = d['all_in'] * frac
        d['iso'] -= mv_iso
        d['all_in'] -= mv_all
        d['check'] += mv_iso + mv_all
        return bw._normalize(d, acts)
    if spot == 'sb_open':
        acts = bw.SB_OPEN_ACTIONS
        d = {k: float(dist.get(k, 0.0)) for k in acts}
        cut = d['all_in'] * min(1.0, 2.0 * f)
        d['all_in'] -= cut
        d['limp'] += cut
        return bw._normalize(d, acts)
    raise KeyError('spot sem rampa de ICM: %r' % (spot,))


# ====================================================================================
# §8 CONTRATO: solve -> overlay(§7) -> ICM(§8) -> lei do comprometimento -> sorteio -> log.
# ====================================================================================
def decide_blindwar(spot, stack_bb, *, sb_profile=PROFILE_REG, bb_profile=PROFILE_REG,
                    combo=None, suprema=False, seed=0, icm_discount=0.0, eff_stack_bb=None):
    """Decisão de blind war (SOMBRA) p/ um spot/stack. Fluxo (§8):
      1) distribuição SOLVE do spot (blindwar_policy.interpolate_distribution).
      2) overlay de perfil (§7): bb_vs_limp -> apply_bb_iso_overlay(sb_profile, combo);
         sb_vs_iso -> apply_sb_response_overlay(bb_profile). sb_open não tem overlay de perfil.
      3) ICM de bolha (§8): o blefe/limp-shove encolhe primeiro.
      4) lei do comprometimento (§1): registra se é decisão de stack inteiro (limp-shove vivo
         / iso que compromete).
      5) sorteia (semente) e registra.
    Devolve dict {distribution, action, seed, source, spot, stack_bb, combo, sb_profile,
    bb_profile, suprema, icm_discount, commitment}."""
    table, acts = bw.SPOTS[spot]
    dist = bw.interpolate_distribution(spot, stack_bb)

    if spot == 'bb_vs_limp':
        dist = apply_bb_iso_overlay(dist, sb_profile, combo or '72o', suprema=suprema)
    elif spot == 'sb_vs_iso':
        dist = apply_sb_response_overlay(dist, bb_profile, suprema=suprema)

    if icm_discount and icm_discount > 0:
        dist = apply_bubble_icm(dist, spot, icm_discount, combo=combo)

    # §1 lei do comprometimento: limp-shove vivo (SB_VS_ISO) ou iso que compromete o efetivo.
    commitment = dict(
        limp_shove_live=bool(bw.interpolate_distribution('sb_vs_iso', stack_bb)['limp_shove'] > 0.0),
        iso_commits=bw.is_whole_stack_decision(eff_stack_bb) if eff_stack_bb is not None else False,
    )
    commitment['whole_stack'] = commitment['limp_shove_live'] or commitment['iso_commits']

    action, rec = bw.sample_action(dist, acts, seed=seed)
    rec.update(source='solver+overlay', spot=spot, stack_bb=stack_bb, combo=combo,
               sb_profile=sb_profile, bb_profile=bb_profile, suprema=suprema,
               icm_discount=icm_discount, commitment=commitment)
    return rec
