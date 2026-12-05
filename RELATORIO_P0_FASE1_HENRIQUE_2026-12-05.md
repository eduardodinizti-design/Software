# HENRIQUE AI — Relatório CONSOLIDADO Fase 1 / P0 (pré/pós-flop)
**Data:** 05/12/2026 · **Status:** Fase 1 concluída (P0.1–P0.6) · **Deploy:** ❌ NÃO realizado (aguarda ordem expressa do Eduardo)

> Disciplina seguida em TODOS os fixes: reproduzir no dump/teste **ANTES** de mudar; corrigir a **regra** (range+linha, nunca mão a mão); **não inventar** frequência/size; **não armar nem deployar**. Core de decisão: `advise_postflop` (pós-flop) · `advise_from_reading`+`infer_live_spot` (pré-flop). Gates de execução: `decision_contract.evaluate` (PPPoker) e `commit_authority.commit_authorized` (Suprema).

---

## 1. Bugs corrigidos

### ✅ P0.1 — "Dois pares fantasma" (pós-flop)
Par de bolso abaixo do par do board (55 em 8-8-4; JJ em K-K-T) era avaliado como dois-pares forte → raise/check-raise "por valor" (spew).
**Fix** `postflop_eval.py::counterfeit_two_pair`: `return own_pair < top_unpaired or (pocket and own_pair < bp)`. Cai na trilha anti-spew já armada → downgrade raise→call(barato)/fold(caro). Guards preservados: overpair ao par do board, dois-pares não-pocket, board com dois pares.

### ✅ P0.2 — Threshold anti-overbet morto (pós-flop)
`required_equity = to_call/(pote+to_call)` com pote **incluindo a aposta** satura em 0,50. `_OVERBET_POT_ODDS=0.55` deixava top pair **pagar overbet gigante** (10x pote = pot_odds 0,476 ≤ 0,55).
**Fix** `postflop_advisor.py`: `_OVERBET_POT_ODDS` 0.55 → **0.44** (top pair folda overbet >~3,7x pote). `_BIG_BET_POT_ODDS=0.40` mantido (load-bearing).
**⚠️ Correção do próprio P0.2 no P0.6:** eu havia baixado também `_HERO_CALL_MAX_POT_ODDS` 0.63→0.47 — **ERRO**. Esse limiar **não era morto**: é o teto do *hero-call em runout de blefe* (campo mole + draw morto), decisão do Eduardo 24/11 com teste próprio (`test_postflop_hero_call`). O P0.6 pegou a regressão → **revertido para 0.63**. Só o `_OVERBET` foi recalibrado.

### ✅ P0.3 / P0.4 — Desastre do TT (cold-3bet) + "PKO = vanilla" (pré-flop)
**Mecanismo REAL (caminho completo reproduzido):** cérebro recomendava flat para TT em cold-3bet OOP deep (idêntico em todos os modos). O `decision_contract` barraria (`authority=NONE`), **mas** a Suprema usa `commit_authority.commit_authorized` (`suprema_state.py:802`), cujo carve-out `_is_premium_cards` retorna True para TT (LEI "premium sempre commita") → **o flat EXECUTAVA** (bypassa o contrato). Origem dos ~100bb.
**Fix** `preflop_advisor.py` (ramo `threebet_cold` DEEP, ~:1553): deixou de abster (abster caía no fallback por *tier*, que não distingue AA de TT). Agora tight **HAND-AWARE**: núcleo {AA,KK,QQ,AKs,AKo} continua (call-off vs shove; senão flat); **todo o resto — inclusive TT/JJ/AQ — FOLDA** (piso seguro, sem inventar size). Cobre cold-3bet, cold-4bet e multiway big-raise (todos classificam `threebet_cold`). TT folda **idêntico em chip_ev/pko/pko_icm** → fim do PKO=vanilla. Ramo curto (<20bb) inalterado.

### ✅ P0.5 — Piso de preço-barato (pós-flop) — CONFIRMADO em laboratório
`postflop_advisor.py:593` — `CHEAP_POT_ODDS_FLOOR_CALL`: a preço muito barato (`0 < pot_odds ≤ 0.15`), mão com equidade tangível (par/ás-alto/overcards, **não** draw, **não** air) PAGA; respeita read (`equity is None or equity ≥ pot_odds`); **nunca** toca aposta grande/all-in (o leak de underpair-all-in −50k fica intacto por construção).
**Está no cérebro e armado** (é um `return` dentro de `advise_postflop`, não é shadow). Validado por `test_postflop_cheap_defense.py` (self-test) + suíte.
**Como validar SEM deploy (ver §7 "Limitação P0.5").**

### ✅ P0.6 — Regressão total
Suíte completa executada (`pytest`, 8m02s): **3550 passaram**, 6 falharam. Das 6: **1 era regressão minha** (hero_call, do P0.2) → **corrigida**; **5 são PRÉ-EXISTENTES** (provado por *stash* dos meus fixes: falham igual no baseline 03/12). Ver §6.

---

## 2. Arquivos modificados
| Arquivo | Bug | Tipo |
|---|---|---|
| `postflop_eval.py` | P0.1 | fonte |
| `postflop_advisor.py` | P0.2 (+ reversão) | fonte |
| `preflop_advisor.py` | P0.3/P0.4 | fonte |
| `test_postflop_antispew.py` | P0.1 | teste (+9) |
| `test_postflop_advisor.py` | P0.2 | teste (+1, fixtures) |
| `test_postflop_adjustments.py` | P0.2 | teste (fixture) |
| `test_postflop_cheap_defense.py` | P0.5 | teste |
| `test_preflop_cold3bet_deep.py` | P0.3/P0.4 | teste NOVO (+42) |
| `RELATORIO_P0_FASE1_HENRIQUE_2026-12-05.md` | — | doc |

**Fora do repo (atenção):** os packs de range `nvt-ranges-*.json` ficam em `C:\Meus Projetos\Aplicativos\` (pasta pai), **não versionados** — não aparecem no GitHub.

---

## 3. Testes executados / resultado da regressão
| Suíte | Resultado |
|---|---|
| Pós-flop (`test_postflop_*`) | **386** OK |
| Pré-flop (`test_preflop_*`) | **190** OK |
| cold-3bet deep (novo) + hero_call | **52** OK |
| **Suíte TOTAL (`pytest`)** | **3550 passaram** · 5 falhas **pré-existentes** (§6) |

---

## 4. Comportamento esperado em cada cenário crítico
| Cenário | Antes | Agora |
|---|---|---|
| 55 em 8-8-4 (par de bolso < par do board) | raise/check-raise "valor" | call(barato)/fold(caro) |
| Top pair vs overbet gigante (sem draw morto) | pagava até 10x pote | **folda** (>~3,7x) |
| Top pair, campo mole, **draw morreu**, overbet moderado | herói paga | **herói paga** (preservado) |
| Top pair vs jam gigante | folda | folda |
| **TT em cold-3bet OOP deep (PKO/ICM/chip-EV)** | **flat EXECUTAVA (~100bb)** | **FOLDA** (idêntico nos 3 modos) |
| Núcleo {AA,KK,QQ,AKs,AKo} cold-3bet deep | flat cego | flat / call-off vs shove |
| Preço muito barato (par, ≤0,15) | over-foldava | paga (pot-odds manda) |
| Underpair vs all-in (preço alto) | fold | fold (leak −50k intacto) |

---

## 5. Risco remanescente — `_never_abstain_fallback` (investigação do item 4)
**Quais situações ainda chegam ao fallback:** spots que ABSTÊM por falta de nó validado para o contexto exato. Com o fix do `threebet_cold`, o cold-3bet/4bet/multiway já NÃO abstém. Mas **`vs_3bet`** (hero abriu e enfrenta 3bet/4bet) **sem nó para o contexto** ainda abstém → fallback. (Também `pending`/sequência ambígua.)
**Quais ações o fallback recomenda:** enfrentando aposta → `premium`: `all_in` (short/allin) senão **`call` (flat)**; `strong` (to_call≤3): `call`; resto: `fold`. Sem aposta → premium/strong raise/all_in; playable raise; BB check; resto fold.
**Executa ação inadequada pela Suprema?** **SIM** — confirmado: TT/JJ/QQ/AQ em `vs_3bet` sem nó, deep, recebem `call` e `commit_authorized` retorna **True** (carve-out `_is_premium_cards`) → **o flat executa**. É a MESMA doença do TT, no caminho `vs_3bet` (frequência depende da cobertura do pack).
**Solução de defesa em profundidade proposta (NÃO implementada — aguarda ordem; NÃO mexe no carve-out):**
- **Opção A (recomendada):** tornar o `_never_abstain_fallback` **hand-aware** quando enfrenta reraise grande deep (mesmo padrão do fix do `threebet_cold`): núcleo {AA,KK} continua, não-nut (TT/JJ/AQ) FOLDA. Não toca `commit_authority`. Cobre o resíduo na raiz (o cérebro deixa de emitir o `call` ruim).
- **Opção B:** limitar o `call` do fallback a apostas pequenas (to_call ≤ limiar); reraise grande → fold de toda a classe premium (fecha o buraco, mas folda AA também — pior).
- **Opção C (fora do escopo autorizado):** estreitar o carve-out `_is_premium_cards` para exigir alguma autoridade — **requer tua autorização expressa**, não feito.

---

## 6. Falhas PRÉ-EXISTENTES (não causadas pelo P0 — provado por *stash*)
Falham igual no baseline 03/12 (sem meus fixes). **NÃO corrigidas** (fora do escopo P0; aparentam ser features em desenvolvimento no backlog):
- `test_anticolisao_wiring.py` — `test_hook_none_is_backward_compatible`, `test_partner_detected_attaches_shadow_without_changing_recommended`, `test_no_partner_no_shadow` (**AttributeError** no wiring do shadow de colisão do duo).
- `test_bounty_autoarm.py` — `test_bounty_alarga_call_do_shove`, `test_sem_pko_nao_alarga` (**AssertionError**: o alargamento de call por bounty/PKO não dispara no caminho atual).

---

## 7. Limitação do P0.5 (validação sem deploy)
- **Confirmado SEM deploy (laboratório):** a regra está na fonte, armada no cérebro, e passa nos testes. ✅
- **Produto da FONTE (Suprema/PPPoker/X-Poker):** os launchers `iniciar_*.py` importam `advise_postflop` **da fonte em runtime** (`suprema_state.py:685`) → o piso fica vivo **no próximo restart, sem build**. Porém **confirmar o comportamento numa mesa real = execução real** → apresento como limitação e **aguardo autorização** para uma sessão viva.
- **Artefato CONGELADO `dist/Henrique`** (PyInstaller, **28/nov**): anterior aos fixes → só os incorpora com **rebuild = deploy** → **aguarda autorização**.
- **Validação adicional possível sem execução real:** replay de uma mão gravada pelo mesmo caminho `suprema_state → advise_postflop` com `arm=False` (observador, zero cliques) — confirma o caveat `CHEAP_POT_ODDS_FLOOR_CALL` no código vivo sem arriscar ficha. Disponível sob demanda.

---

## 8. Pontos estratégicos ABERTOS (NÃO implementados — viram propostas técnicas separadas)
1. 4bet-por-valor do núcleo premium deep (exige size validado — Fase 5).
2. Aperto do núcleo por modo ICM/PKO nesse ramo (Fase 4).
3. Largura de defesa de overbet pós-flop (`_BIG_BET=0.40`=2x pote; load-bearing).
4. Defesa em profundidade do fallback / carve-out `_is_premium_cards` (§5) — sem alterar o carve-out sem autorização.

---

## 9. Confirmação explícita
**NADA foi deployado.** Nenhuma flag de produção foi armada. Todos os mecanismos de proteção (gates de autoridade, `validated=False`, `execution_allowed`) permanecem intactos. As alterações estão apenas versionadas no código-fonte, para avaliação. O deploy depende de ordem expressa do Eduardo.
