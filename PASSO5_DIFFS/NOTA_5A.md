# NOTA DE RESOLUÇÃO — 5A (vs_4bet hand-aware, S-P1-3 / D-C12)

**Patch:** `5A.patch` · **Base:** `418106d` · `git apply --check` OK (cached + worktree) · `py_compile` OK.
**Natureza:** diff apenas, NÃO aplicado. Produção byte-idêntica à base.

## Decisão aplicada
AC1-2 = **(i) espelho literal** do `threebet_cold`. Núcleo = {AA,KK,QQ,AKs,AKo}.
- Curto (`_stk < SHOVE_ZONE_MAX_BB` = 20): núcleo + 4bet all-in → `call` (call-off); núcleo + não-allin → `all_in` (5bet-jam); resto → `fold`. Caveat `FOURBET_PUSHFOLD_TIGHT_SAFE`.
- Deep (`>= 20`): só núcleo continua — `call` (call-off se `allin`, tag `FOURBET_DEEP_CALLOFF_PREMIUM`; senão flat, `FOURBET_DEEP_FLAT_NUCLEO_PREMIUM`); resto → `fold` (`FOURBET_DEEP_FOLD_NAO_NUT`). Caveats `FOURBET_DEEP_TIGHT_HAND_AWARE`, `GAP_COBERTURA_APROX`, `APONTAR_PARA_SOLVER`.

## AC1-1 RESOLVIDA (não parou)
O assento do 4bettor ESTÁ disponível. `strategy/scenarios.py:117-124`: o ramo `vs_4bet_or_more`
devolve `aggressor=agg`, com `agg = earliest([p ... a > levels[-1] - max(0.5, 0.15*levels[-1])])`
= o raiser do TOPO (o 4bettor). Em `infer_live_spot:291` isso já vira `opener = c.get('aggressor')`.
Logo basta reusar `opener` e `top` (já calculados) — idêntico ao `threebet_cold`.

## Pontos de inserção exatos (contra 418106d)
1. **`infer_live_spot` — `preflop_advisor.py:312-313`:** o `return dict(spot='abstain', opener=None, ...)` vira `return dict(spot='vs_4bet_or_more', opener=opener, allin=_opener_is_shove(table_state, opener, top), reason='MULTIWAY_OR_4BET_NOT_COVERED')`.
2. **Núcleo de `advise_from_reading` — novo `elif spot['spot'] == 'vs_4bet_or_more':`** inserido entre o fim do bloco `threebet_cold` (`:1687`) e o `else: return self._abstain(...)` (`:1688`). Espelho byte-a-byte da LÓGICA de `:1646-1687`.

## Desvios sinalizados (não absorvidos em silêncio)
- **D-5A-1 (relabel de caveats):** os caveats/`spot` mudam de `COLD_3BET_*`/`threebet_cold` para `FOURBET_*`/`vs_4bet_or_more`. É relabel (o spot é outro), NÃO mudança de lógica — único desvio do "byte-a-byte".
- **D-5A-2 (perna 5bet-jam efetivamente inalcançável no short — FINDING, provado):** dentro de `advise_from_reading` o `to_call` é derivado e `_opener_is_shove` passa a ver o hero POT-COMMITTED no short → `spot['allin']` vira **True** mesmo quando o 4bet não é all-in explícito (reproduzido: 18bb, 4bet=14 → `allin=True`, núcleo cai no `call`/call-off). Logo a perna `elif _jam: all_in` (5bet-jam) quase nunca dispara no short. **Isto é FIEL ao `threebet_cold`** (a perna "4bet-jam" dele tem a MESMA propriedade). Registro como finding de alcançabilidade, não defeito; a decisão AC1-2(i) foi aplicada literalmente.
- **D-5A-3 (sequenciamento 5A/5B):** 5A e 5B tocam regiões DISTINTAS do `preflop_advisor.py` (`:312`/`:1688` vs `:1490`) e aplicam juntos sem conflito (verificado `apply --check 5A 5B`). A implementação sequenciará (5A, depois 5B re-verifica o diff contra a base pós-5A). **Só registro; não resolvo aqui.**

## Prova viva (com o patch aplicado em temporário, depois revertido)
- DEEP 60bb, 4bet não-allin: AA/AKo → `call` (FLAT_NUCLEO); TT → `fold` (FOLD_NAO_NUT). `spot='vs_4bet_or_more'`.
- SHORT 18bb (4bet committa → allin=True): AA → `call` (call-off); TT → `fold`.
- Nunca ABSTÉM (LEI cobertura); o `else` genérico deixa de capturar o 4bet.

## Fora de escopo (Fase 4 / futuro) — [A CONFIRMAR] herdados
AC1-3 (mode-aware ICM/PKO apertar núcleo), AC1-4 (4bet/5bet-por-valor do núcleo deep — exige size que não existe nos packs). Idêntico ao que o `threebet_cold` já aponta (`APONTAR_PARA_SOLVER`).
