"""NÚCLEO PURO de decisão de RE-ENTRADA de torneio (REBUY + ADD-ON) do Henrique — Eduardo 26/11.

Separa a DECISÃO (quando recomprar / sempre add-on?) da PERCEPÇÃO (imagem/OCR) e da EXECUÇÃO
(clique). Esta camada é PURA e 100% testável: NÃO lê tela, NÃO captura, NÃO clica. Recebe um
`estado` já montado pela camada de percepção (detectores de imagem + mtt_rank + stack do hero) e
decide REBUY / ADDON / nada, DEDUPLICADO (não re-dispara a mesma oferta).

POLÍTICA (configurável — `ReentryConfig`), com DEFAULT SENSATO alinhado à política do Eduardo:
  - ADD-ON: geralmente +EV -> DEFAULT = FAZER sempre que ofertado (play money; config `addon_enabled`).
  - REBUY: "recompra SIMPLES se der tempo" (política Suprema 22/11) + GATE por stack/tempo/formato.
    A recompra só dispara com stack baixo/bust (<= `rebuy_trigger_bb`), oferta DISPONÍVEL (o modal
    apareceu) e DENTRO do período de recompra.

>>> O QUE O EDUARDO DEVE CALIBRAR (sinalizado no código e no log da decisão):
      * `rebuy_trigger_bb` (default 40): gatilho de stack p/ recompra — POLÍTICA §4 (trigger_bb=40).
      * `rebuy_pko_only`  (default True): POLÍTICA §4 — recompra automática SÓ em PKO/bounty.
        Default alinhado ao valor EFETIVO que o agente SEMPRE passa (suprema_agente
        `--rebuy-pko-only`, default True; desligue com `--no-rebuy-pko-only`). Precisa do
        `format` no estado (ainda não exposto pelo stream -> vem None, e com None a guarda NÃO barra).
      * `addon_max_cost` (default None aqui; a Suprema/PPPoker aplicam o teto no CLIQUE via
        suprema_addon/addon_runner): barra variante cara (Duplo/Triplo) na hora de clicar.
      * `min_gap_s` (default 30): janela anti-flicker — não re-decide a MESMA oferta nesse intervalo.

Dedup = EDGE-TRIGGER + cooldown: a oferta dispara UMA vez na borda de SUBIDA (apareceu) e só volta a
disparar depois que ela SOME e REAPARECE (nova oferta) — ou após `min_gap_s`, o que evita que um
flicker do detector (present True/False/True no mesmo modal) re-dispare. Casa com a realidade: o
modal fica na tela vários ticks; agimos 1x.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional

REBUY = "REBUY"
ADDON = "ADDON"

# Fases "tardias" em que recomprar não costuma valer (sem período de recompra / perto do dinheiro).
# Nomes espelham mtt_rank.PHASE_*; a guarda só barra se o estado trouxer uma fase explícita destas.
_LATE_PHASES_DEFAULT = ("bubble", "itm", "final_table", "ft_short", "heads_up", "winner")


@dataclass
class ReentryConfig:
    """Parâmetros da política (todos CONFIGURÁVEIS). Defaults = conservadores e alinhados à
    POLITICA_SELECAO_E_BANKROLL.md §4 + política Suprema 22/11 ("recompra simples se der tempo")."""
    # ADD-ON: +EV -> fazer sempre que ofertado (play money). O teto de custo é aplicado no CLIQUE.
    addon_enabled: bool = True
    addon_max_cost: Optional[float] = None       # informativo aqui; o clique (suprema_addon) aplica o teto
    # REBUY:
    rebuy_enabled: bool = True
    rebuy_trigger_bb: float = 40.0               # CALIBRAR: recompra só com stack <= isto (POLITICA §4)
    rebuy_pko_only: bool = True                  # POLITICA §4: recompra só em PKO (= valor efetivo do agente)
    rebuy_block_phases: tuple = _LATE_PHASES_DEFAULT   # fases tardias -> não recompra ("se der tempo")
    max_rebuys_auto: int = 1                      # LEI Eduardo 26/11: no MÁXIMO 1 rebuy AUTOMÁTICO por
                                                  # torneio. Além disso, recompra adicional SÓ MANUAL (o
                                                  # Eduardo clica). Reseta a cada torneio NOVO (tournament_id).
    min_rebuy_return_bb: float = 50.0             # LEI Eduardo 26/11: só recompra se VOLTAR com >= 50bb.
                                                  # Se o rebuy daria menos (blinds altos) -> NÃO recompra.
    # Dedup/anti-flicker (vale p/ os dois):
    min_gap_s: float = 30.0


@dataclass
class Decision:
    """Resultado de uma decisão (auditável). `do`=executar o clique; `reason`=motivo logável."""
    kind: str                                    # REBUY | ADDON
    do: bool
    reason: str
    stack_bb: Optional[float] = None
    phase: Optional[str] = None
    fmt: Optional[str] = None
    meta: dict = field(default_factory=dict)

    def __str__(self):
        head = "%s -> %s" % (self.kind, "FAZER" if self.do else "PULAR")
        extra = []
        if self.stack_bb is not None:
            extra.append("stack=%.1fbb" % self.stack_bb)
        if self.phase:
            extra.append("fase=%s" % self.phase)
        if self.fmt:
            extra.append("fmt=%s" % self.fmt)
        tail = (" [%s]" % " ".join(extra)) if extra else ""
        return "%s%s: %s" % (head, tail, self.reason)


class ReentryDecider:
    """Núcleo PURO: `update(estado)` -> Decision (REBUY/ADDON) ou None, deduplicado.

    `estado` (tudo opcional; campos ausentes = desconhecido -> tratados de forma conservadora):
        {
          "addon": {"present": bool},                       # o drawer/modal de add-on apareceu
          "rebuy": {"present": bool, "in_period": bool?},   # o modal de rebuy apareceu
          "hero":  {"stack_bb": float?, "busted": bool?},   # stack do hero (bb) / bustou
          "mtt":   {"phase": str?, "format": str?},         # fase (mtt_rank) / formato do torneio
          "in_period": bool?,                               # período de recompra (fallback do rebuy)
          "format": str?,                                   # formato (fallback do mtt)
        }
    Devolve No MÁXIMO uma decisão por tick (ADD-ON tem precedência; não co-ocorrem na prática).
    `self.decisions` guarda a trilha para auditoria."""

    def __init__(self, cfg: Optional[ReentryConfig] = None, *, clock=time.monotonic, log=None):
        self.cfg = cfg or ReentryConfig()
        self._clock = clock
        self._log = log or (lambda *_a: None)
        self._present = {REBUY: False, ADDON: False}     # presença no tick anterior (edge-trigger)
        self._last_fire = {REBUY: -1e18, ADDON: -1e18}   # última borda que disparou (cooldown)
        self.decisions = []                              # trilha de auditoria (todas as decisões)
        self._rebuys_done = 0                            # rebuys AUTOMÁTICOS já feitos no torneio atual
        self._cur_tid = None                             # id do torneio atual (reseta o contador ao mudar)

    def _rising(self, kind: str, present: bool) -> bool:
        """Borda de SUBIDA (apareceu agora) respeitando o cooldown anti-flicker. Atualiza a
        presença memorizada SEMPRE (para resetar o latch quando a oferta some)."""
        was = self._present[kind]
        self._present[kind] = bool(present)
        if not present or was:                 # sumiu, ou já estava presente -> não é borda nova
            return False
        if (self._clock() - self._last_fire[kind]) < self.cfg.min_gap_s:
            return False                        # flicker dentro do cooldown -> não re-dispara
        return True

    def _policy_addon(self, estado, offer):
        if not self.cfg.addon_enabled:
            return False, "add-on DESABILITADO na config (addon_enabled=False)"
        return True, "add-on ofertado -> FAZER (default +EV; play money)"

    def _policy_rebuy(self, estado, offer):
        cfg = self.cfg
        if not cfg.rebuy_enabled:
            return False, "rebuy DESABILITADO na config (rebuy_enabled=False)"
        # LEI Eduardo: no MÁXIMO 1 rebuy AUTOMÁTICO por torneio -> além disso, recompra SÓ MANUAL.
        if self._rebuys_done >= max(0, cfg.max_rebuys_auto):
            return False, ("limite de %d rebuy(s) AUTOMÁTICO(s)/torneio atingido -> recompra adicional "
                           "só MANUAL (Eduardo)" % cfg.max_rebuys_auto)
        mtt = estado.get("mtt") or {}
        fmt = mtt.get("format") or estado.get("format")
        if cfg.rebuy_pko_only and fmt and str(fmt).lower() != "pko":
            return False, "rebuy_pko_only: formato=%s != pko -> NÃO recompra" % fmt
        # LEI Eduardo: só recompra se VOLTAR com >= min_rebuy_return_bb (50bb). Se o rebuy daria menos
        # (blinds já altos), NÃO recompra. return_bb desconhecido -> não barra (não há como provar < 50).
        return_bb = offer.get("return_bb")
        if return_bb is None:
            return_bb = estado.get("rebuy_stack_bb")
        if return_bb is None:
            return_bb = (estado.get("hero") or {}).get("rebuy_stack_bb")
        if return_bb is not None and return_bb < cfg.min_rebuy_return_bb:
            return False, ("voltaria com %.1fbb < mínimo %.1fbb -> NÃO recompra (rebuy fraco)"
                           % (return_bb, cfg.min_rebuy_return_bb))
        hero = estado.get("hero") or {}
        stack = hero.get("stack_bb")
        busted = bool(hero.get("busted"))
        if stack is not None and not busted and stack > cfg.rebuy_trigger_bb:
            return False, ("stack %.1fbb > gatilho %.1fbb -> ainda NÃO recompra"
                           % (stack, cfg.rebuy_trigger_bb))
        in_period = offer.get("in_period")
        if in_period is None:
            in_period = estado.get("in_period")
        if in_period is False:
            return False, "FORA do período de recompra -> NÃO recompra"
        phase = mtt.get("phase")
        if phase and phase in cfg.rebuy_block_phases:
            return False, "fase=%s (tarde / sem recompra) -> NÃO recompra" % phase
        why = "bust" if busted else ("stack %.1fbb" % stack if stack is not None else "stack baixo")
        return True, "recompra simples (%s, disponível, no período) -> FAZER" % why

    def update(self, estado) -> Optional[Decision]:
        estado = estado or {}
        # TORNEIO NOVO -> reseta o contador de rebuys (libera 1 rebuy automático de novo).
        tid = estado.get("tournament_id")
        if tid is None:
            tid = (estado.get("mtt") or {}).get("tournament_id")
        if tid is not None and tid != self._cur_tid:
            self._cur_tid = tid
            self._rebuys_done = 0
        addon_offer = estado.get("addon") or {}
        rebuy_offer = estado.get("rebuy") or {}
        # Calcula a borda dos DOIS antes de decidir (p/ a presença de ambos ser sempre atualizada).
        rising_addon = self._rising(ADDON, bool(addon_offer.get("present")))
        rising_rebuy = self._rising(REBUY, bool(rebuy_offer.get("present")))

        hero = estado.get("hero") or {}
        mtt = estado.get("mtt") or {}
        if rising_addon:                       # ADD-ON tem precedência (não co-ocorre com rebuy)
            do, reason = self._policy_addon(estado, addon_offer)
            return self._emit(ADDON, do, reason, hero, mtt, estado)
        if rising_rebuy:
            do, reason = self._policy_rebuy(estado, rebuy_offer)
            return self._emit(REBUY, do, reason, hero, mtt, estado)
        return None

    def _emit(self, kind, do, reason, hero, mtt, estado) -> Decision:
        self._last_fire[kind] = self._clock()
        dec = Decision(kind=kind, do=do, reason=reason,
                       stack_bb=hero.get("stack_bb"),
                       phase=mtt.get("phase"),
                       fmt=(mtt.get("format") or estado.get("format")))
        self.decisions.append(dec)
        if kind == REBUY and do:
            self._rebuys_done += 1                # consumiu o rebuy AUTOMÁTICO deste torneio
        self._log("[REENTRY] %s" % dec)
        return dec
