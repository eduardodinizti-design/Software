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

# Magnitudes CONTÍNUAS de overlay/ICM (Camille homolog. 13/12): NÃO ganham número inventado ->
# placeholder NEUTRO (efeito ZERO), PENDENTE-S0, + LOG do efeito pretendido (OVERLAY_INTENT /
# ICM_INTENT). As REGRAS DETERMINÍSTICAS seguem valendo integralmente (bot no SB zera o iso wide
# e pune só QQ+/AK; amigo/NVT sem exploit; unknown desliga o iso de BLEFE — Lei do Field).
ISO_WIDEN_STATION = 0.0          # [PENDENTE-S0] station alargaria o iso -> hoje neutro
ISO_SHRINK_NIT = 0.0             # [PENDENTE-S0] nit encolheria o iso um degrau -> hoje neutro
TRAP_FROM_FOLD_MANIAC = 0.0      # [PENDENTE-S0] maníaco: SB defenderia mais largo -> hoje neutro
TRAP_TO_AGGRO_MANIAC = 0.0       # [PENDENTE-S0] maníaco: SB armaria (raise/shove) -> hoje neutro

# LOG do efeito pretendido (direção) das magnitudes neutralizadas — registrado no contrato p/
# auditoria/calibração futura. Não altera a distribuição (efeito zero até a Camille dar número).
OVERLAY_INTENT = {
    PROFILE_STATION: 'iso ALARGARIA (§3 vira piso) [PENDENTE-S0: magnitude neutra]',
    PROFILE_NIT: 'iso ENCOLHERIA um degrau [PENDENTE-S0: magnitude neutra]',
    PROFILE_MANIAC: 'SB defenderia mais largo + armaria raise/shove [PENDENTE-S0: magnitude neutra]',
}
ICM_INTENT = ('o VALOR (premium) encolheria num segundo estágio (crossover) '
              '[PENDENTE-S0: só o blefe/limp-shove encolhe por ora]')

# LEDGER PENDENTE-S0 (critério 3 do auditor genérico): toda vez que um caminho de magnitude
# NEUTRA é exercido, registramos aqui a entrada estruturada (kind, const, magnitude=0.0, intent)
# — reconstruível p/ a calibração S0. Efeito ZERO na distribuição; só acumula o log.
OVERLAY_EFFECT_LOG = []


def _log_effect(kind, **data):
    OVERLAY_EFFECT_LOG.append(dict(kind=kind, **data))


# ====================================================================================
# §7 OVERLAY DA DECISÃO DO BB (BB_VS_LIMP) — o iso do BB por perfil do SB.
# ====================================================================================
def apply_bb_iso_overlay(dist, sb_profile, combo, *, suprema=False):
    """Redistribui a distribuição do BB vs limp (check/iso/all_in) pelo PERFIL do SB (§7).
    `combo` decide o que o bot deixa passar (QQ+/AK = premium). Devolve dist normalizada.

    Regras DURAS (DETERMINÍSTICAS — valem integralmente):
      - friend/NVT (🔴): na Suprema SEM exploit -> iso e all_in OFF, tudo em 'check' (honestidade).
      - bot (🟡): iso wide OFF. Combo premium (QQ+/AK = RERAISE_CORE) MANTÉM o iso; qualquer
        outro -> migra iso+all_in p/ 'check' (limp behind). Regra nº1 do playbook.
      - unknown (Lei do Field do Cash portada): eixo do BLEFE = station -> o iso de BLEFE
        (combo NÃO-valor) OFF; eixo do VALOR = base (combo premium/value_mid mantém o iso).

    Magnitudes CONTÍNUAS (station alarga / nit encolhe) = NEUTRAS (efeito zero), PENDENTE-S0;
    a direção é logada em OVERLAY_INTENT (ver decide_blindwar). reg = base."""
    acts = bw.BB_VS_LIMP_ACTIONS
    d = {k: float(dist.get(k, 0.0)) for k in acts}
    cls = bw.continuation_class(combo)
    is_value = cls in ('premium', 'value_mid')
    is_premium = cls == 'premium'

    if sb_profile == PROFILE_FRIEND:
        # anticolisão: sem iso de exploit nem all-in -> tudo check (honestidade). Sobrepõe tudo.
        return bw.migrate_mass(d, acts, ['iso', 'all_in'], 'check')

    if sb_profile == PROFILE_BOT:
        if is_premium:
            return bw._normalize(d, acts)            # QQ+/AK continuam punindo o limp do bot
        return bw.migrate_mass(d, acts, ['iso', 'all_in'], 'check')   # iso wide OFF

    if sb_profile == PROFILE_UNKNOWN:
        # Lei do Field: vs desconhecido o iso de BLEFE sai; o iso de VALOR fica (base).
        if is_value:
            return bw._normalize(d, acts)
        return bw.migrate_mass(d, acts, ['iso', 'all_in'], 'check')   # iso de blefe OFF

    if sb_profile == PROFILE_STATION:
        move = d['check'] * ISO_WIDEN_STATION        # neutro (0.0) — PENDENTE-S0
        _log_effect('iso_widen', profile=PROFILE_STATION, const='ISO_WIDEN_STATION',
                    magnitude=ISO_WIDEN_STATION, moved=move, intent=OVERLAY_INTENT[PROFILE_STATION])
        d['check'] -= move
        d['iso'] += move
        return bw._normalize(d, acts)

    if sb_profile == PROFILE_NIT:
        move = d['iso'] * ISO_SHRINK_NIT             # neutro (0.0) — PENDENTE-S0
        _log_effect('iso_shrink', profile=PROFILE_NIT, const='ISO_SHRINK_NIT',
                    magnitude=ISO_SHRINK_NIT, moved=move, intent=OVERLAY_INTENT[PROFILE_NIT])
        d['iso'] -= move
        d['check'] += move
        return bw._normalize(d, acts)

    return bw._normalize(d, acts)                    # reg / maniac (não é perfil do SB)


# ====================================================================================
# §7 OVERLAY DA RESPOSTA DO SB (SB_VS_ISO) — armadilha vs maníaco no BB.
# ====================================================================================
def apply_sb_response_overlay(dist, bb_profile, *, suprema=False):
    """Redistribui a resposta do SB ao iso (limp_fold/limp_call/limp_raise/limp_shove) pelo
    PERFIL do BB (§7). Devolve dist normalizada.

      - maníaco (🟠): o SB defenderia MAIS LARGO e ARMARIA (raise/shove com miolo forte). Essa
        é uma magnitude CONTÍNUA -> NEUTRA (efeito zero), PENDENTE-S0; a direção é logada em
        OVERLAY_INTENT (ver decide_blindwar).
      - friend/NVT (🔴): sem armadilha -> base honesta (no-op).
      - reg/unknown: base (no-op)."""
    acts = bw.SB_VS_ISO_ACTIONS
    d = {k: float(dist.get(k, 0.0)) for k in acts}

    if bb_profile == PROFILE_MANIAC:
        # defende mais largo (magnitude neutra 0.0 — PENDENTE-S0)
        widen = d['limp_fold'] * TRAP_FROM_FOLD_MANIAC
        _log_effect('trap', profile=PROFILE_MANIAC,
                    const='TRAP_FROM_FOLD_MANIAC/TRAP_TO_AGGRO_MANIAC',
                    magnitude=(TRAP_FROM_FOLD_MANIAC, TRAP_TO_AGGRO_MANIAC),
                    moved=widen, intent=OVERLAY_INTENT[PROFILE_MANIAC])
        d['limp_fold'] -= widen
        d['limp_call'] += widen
        # arma: parte do call vira agressão (raise se há ramo, senão shove) — neutra 0.0
        trap = d['limp_call'] * TRAP_TO_AGGRO_MANIAC
        d['limp_call'] -= trap
        if d['limp_raise'] > 0:
            d['limp_raise'] += trap
        else:
            d['limp_shove'] += trap
        return bw._normalize(d, acts)

    return bw._normalize(d, acts)


# ====================================================================================
# §8 ICM-BOLHA (Camille homolog. 13/12): a REGRA DETERMINÍSTICA é "o blefe/limp-shove encolhe
# PRIMEIRO" — só as ações de RISCO/BLEFE encolhem, pelo `discount` fornecido (input), LINEAR.
# A rampa (velocidade/crossover em que o VALOR começaria a cair) é magnitude CONTÍNUA -> NEUTRA
# (não inventada): o valor NÃO encolhe nesta v1 (PENDENTE-S0, logado em ICM_INTENT). Não há
# multiplicador 2x inventado — usa-se só o discount do chamador.
# ====================================================================================
def apply_bubble_icm(dist, spot, discount, combo=None):
    """Aplica o ICM de bolha (§8) à distribuição de `spot`. `discount` em [0,1] (input do
    chamador). Encolhe LINEARMENTE só as ações de RISCO/BLEFE (ordem determinística); o VALOR
    fica intacto (crossover PENDENTE-S0). source='construcao'.

      - sb_vs_iso: o LIMP-SHOVE (risco de stack inteiro) encolhe por `discount` -> limp_fold.
        O limp_raise (valor/100bb) NÃO encolhe (PENDENTE-S0).
      - bb_vs_limp: o ISO DE BLEFE (combo NÃO-valor) encolhe -> migra iso+all_in p/ check. O
        iso de VALOR (premium/value_mid) fica intacto (PENDENTE-S0).
      - sb_open: all-in direto (risco) encolhe -> limp."""
    f = min(1.0, max(0.0, float(discount)))
    if spot == 'sb_vs_iso':
        acts = bw.SB_VS_ISO_ACTIONS
        d = {k: float(dist.get(k, 0.0)) for k in acts}
        cut_shove = d['limp_shove'] * f              # só o shove (blefe/risco) — linear
        d['limp_shove'] -= cut_shove
        d['limp_fold'] += cut_shove
        return bw._normalize(d, acts)
    if spot == 'bb_vs_limp':
        acts = bw.BB_VS_LIMP_ACTIONS
        is_value = combo is not None and bw.continuation_class(combo) in ('premium', 'value_mid')
        d = {k: float(dist.get(k, 0.0)) for k in acts}
        if is_value:
            _log_effect('icm_value_crossover', profile='icm_bubble', const='<crossover>',
                        magnitude=0.0, discount=f, intent=ICM_INTENT)
            return bw._normalize(d, acts)            # iso de VALOR intacto (PENDENTE-S0)
        mv_iso = d['iso'] * f                         # iso de BLEFE encolhe — linear
        mv_all = d['all_in'] * f
        d['iso'] -= mv_iso
        d['all_in'] -= mv_all
        d['check'] += mv_iso + mv_all
        return bw._normalize(d, acts)
    if spot == 'sb_open':
        acts = bw.SB_OPEN_ACTIONS
        d = {k: float(dist.get(k, 0.0)) for k in acts}
        cut = d['all_in'] * f                         # all-in direto (risco) — linear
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

    overlay_intent = None
    if spot == 'bb_vs_limp':
        dist = apply_bb_iso_overlay(dist, sb_profile, combo or '72o', suprema=suprema)
        overlay_intent = OVERLAY_INTENT.get(sb_profile)
    elif spot == 'sb_vs_iso':
        dist = apply_sb_response_overlay(dist, bb_profile, suprema=suprema)
        overlay_intent = OVERLAY_INTENT.get(bb_profile)

    icm_intent = None
    if icm_discount and icm_discount > 0:
        dist = apply_bubble_icm(dist, spot, icm_discount, combo=combo)
        icm_intent = ICM_INTENT

    # §1 lei do comprometimento (Camille): regime por stack (~28bb governa as fatias all-in do
    # solve de 25bb), limp-shove vivo (SB_VS_ISO) ou iso que compromete o efetivo (lei dos 40%).
    commitment = dict(
        regime_25bb=bw.commitment_regime(stack_bb),
        limp_shove_live=bool(bw.interpolate_distribution('sb_vs_iso', stack_bb)['limp_shove'] > 0.0),
        iso_commits=bw.is_whole_stack_decision(eff_stack_bb) if eff_stack_bb is not None else False,
    )
    commitment['whole_stack'] = (commitment['regime_25bb'] or commitment['limp_shove_live']
                                 or commitment['iso_commits'])

    action, rec = bw.sample_action(dist, acts, seed=seed)
    rec.update(source='solver+overlay', spot=spot, stack_bb=stack_bb, combo=combo,
               sb_profile=sb_profile, bb_profile=bb_profile, suprema=suprema,
               icm_discount=icm_discount, commitment=commitment,
               overlay_intent=overlay_intent, icm_intent=icm_intent)
    return rec
