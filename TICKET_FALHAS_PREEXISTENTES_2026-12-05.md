# TICKET — 5 falhas de teste PRÉ-EXISTENTES (anticolisão + bounty autoarm)
**Aberto:** 05/12/2026 · **Escopo:** backlog · **NÃO relacionado à Fase 1 / P0** · **Prioridade sugerida:** média

> Separado da Fase 1 por ordem do Eduardo ("não misturar a aprovação dos fixes P0 com o backlog"). Estas falhas **não foram introduzidas pelo P0/P4** — ver prova de baseline abaixo.

## Resumo
A regressão total do fechamento da Fase 1 (`pytest`, 05/12) retornou **3570 passed / 5 failed / 0 skipped**. As 5 falhas são de duas features em desenvolvimento no backlog (wiring do shadow anti-colisão do duo; alargamento de call por bounty/PKO) e **já falhavam antes de qualquer trabalho do P0**.

## Prova de que são PRÉ-EXISTENTES
Revertendo os 3 fontes do P0 (`postflop_eval.py`, `postflop_advisor.py`, `preflop_advisor.py`) ao commit baseline **`69cecef` (03/12)** — ou seja, SEM nenhum fix P0/P4 — **as mesmas 5 falham igual**. Logo não são regressão do P0.

## Falhas

### A) `test_anticolisao_wiring.py` — 3 falhas (AttributeError)
- `test_hook_none_is_backward_compatible`
- `test_partner_detected_attaches_shadow_without_changing_recommended`
- `test_no_partner_no_shadow`

**Erro exato:** `AttributeError: 'NoneType' object has no attribute 'advise_from_reading'` em **`suprema_state.py:757`**.
**Causa provável:** no caminho do shadow anti-colisão do duo, um advisor esperado chega como `None` e é chamado sem guarda. O wiring (hook de parceiro / detecção de colisão) não injeta/valida o advisor antes de usá-lo.
**Investigar:** o ponto de injeção do advisor em `suprema_state.py:~757` e o hook do shadow anti-colisão; provavelmente falta um guard `if advisor is not None` ou o fixture do teste não provê o advisor.

### B) `test_bounty_autoarm.py` — 2 falhas (AssertionError)
- `test_bounty_alarga_call_do_shove` — esperava caveat `BOUNTY_ALARGA_CALL_SHOVE`; a decisão roteou por um caminho de short-stack reference (caveats `['EXPLORATORY_NOT_FOR_EXECUTION','NVT_REFERENCE_SHORT_STACK_ONLY','ICM_PKO_NEEDS_TOURNAMENT_INPUTS','AGGRESSOR_INFERRED_SB','TABLE_2HANDED_USING_9MAX_REF']`) em vez do caminho de bounty.
- `test_sem_pko_nao_alarga` — `AssertionError: assert 'call' == 'fold'` (`test_bounty_autoarm.py:56`).

**Causa provável:** o alargamento de call por bounty/PKO não está sendo acionado no contexto do teste — falta a entrada de torneio (`ICM_PKO_NEEDS_TOURNAMENT_INPUTS`) ou o auto-arm do bounty não está ligado no caminho exercitado. Feature de bounty autoarm incompleta/desconectada.
**Investigar:** `bounty_open.py` / `bounty_model.py` / `suprema_bounty.py` e como `advise_from_reading` recebe (ou não) os inputs de torneio nesse spot.

## Impacto
- **Produção:** baixo/indefinido — são features de SHADOW/autoarm ainda não homologadas; não afetam os fixes P0 nem o caminho de decisão principal já testado. O guard None do anticolisão, porém, vale revisar (um `None.advise_from_reading` ao vivo seria um crash).
- **Suíte:** mantêm o branch "não 100% verde" (ruído na regressão).

## Critérios de aceite
- [ ] `test_anticolisao_wiring.py` (3) verdes — advisor nunca é `None` no caminho do shadow (guard + fixture).
- [ ] `test_bounty_autoarm.py` (2) verdes — alargamento de call por bounty dispara com os inputs corretos; sem PKO não alarga.
- [ ] Regressão total volta a **0 failed** (mantendo 0 skipped).
- [ ] Nada deployado sem autorização.

## Referências
- Fechamento Fase 1: `RELATORIO_P0_FASE1_HENRIQUE_2026-12-05.md` (§5).
- Baseline: commit `69cecef`. Branch atual: `review/p0-fase1`.
