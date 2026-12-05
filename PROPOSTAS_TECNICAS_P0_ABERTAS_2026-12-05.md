# HENRIQUE AI — Propostas técnicas (pontos estratégicos abertos da Fase 1)
**Data:** 05/12/2026 · **Natureza:** PROPOSTAS — nada implementado · **Decisão:** aguarda ordem do Eduardo

> Estas 4 propostas detalham os pontos que ficaram ABERTOS após o P0 (ver `RELATORIO_P0_FASE1_HENRIQUE_2026-12-05.md`). Conforme ordem do Eduardo: **não implementar** nenhuma; apresentar impacto, cenários afetados, testes necessários e justificativa estratégica. Onde há número de frequência/size, está marcado **[A CALIBRAR → fonte]** (ranges-validados / solver) — a range é a fonte da verdade; não invento valores.

Legenda de prioridade: 🔴 defesa/risco · 🟡 EV/qualidade · 🟢 refinamento.

---

## PROPOSTA 1 — 4bet-por-valor do núcleo premium em `threebet_cold` DEEP
**Prioridade:** 🟡 (EV; não é risco — o risco já foi fechado no P0.3)

### Estado atual
`preflop_advisor.py`, ramo `threebet_cold` DEEP (~:1553, fix do P0.3): o núcleo {AA,KK,QQ,AKs,AKo} **flata** o cold-3bet (call-off vs shove; senão `call`). O resto folda. Curto (<20bb) faz 4bet-jam (`:1546`). **Não existe caminho de 4bet-to-size deep** no ramo (o short usa `all_in`).

### Problema / oportunidade
Flatar AA/KK/QQ/AK **OOP** vs um cold-3bet deep é subótimo: joga pote inflado fora de posição, não nega equity e não extrai o máximo. O GTO 4beta por valor boa parte desse núcleo. Perda de EV, não perda de ficha catastrófica.

### Mudança proposta
No ramo deep, trocar o `call` do núcleo por **4bet-to-size**, com:
- Range de 4bet-valor: **[A CALIBRAR → ranges-validados/solver]** (candidato conservador: {AA,KK,AKs}; QQ/AKo mistos).
- Size do 4bet: **[A CALIBRAR → fonte]**. ⚠️ **Restrição técnica dura:** nosso dimensionamento é por frações do slider (1/3,1/2,2/3,all-in + geométrico); um 4bet-to-2,2x-o-3bet **não é uma fração de slider** — exigiria um caminho de sizing novo no sequenciador pré-flop (hoje inexistente deep). Isto é trabalho de engenharia além do ajuste de regra.
- Execução: enquanto for lacuna de pack (sem nó validado), sairia como `validated=False`/exploratório — **não auto-executa** sem tua ordem.

### Cenários afetados
Só `threebet_cold` DEEP (≥20bb) com núcleo premium. Cold-3bet, cold-4bet-ish e multiway big-raise (todos classificam `threebet_cold`). Não toca curto, nem não-núcleo (seguem como no P0.3), nem pós-flop.

### Impacto
- **Benefício:** +EV com os premiums (pote maior com vantagem, nega equity, evita OOP-bloat passivo).
- **Risco:** precisa de size correto; 4bet errado (muito pequeno/grande) vaza. Requer caminho de sizing pré-flop novo = superfície de bug nova.

### Testes necessários
- `test_preflop_cold3bet_deep`: estender — núcleo deep vs 3bet não-shove → `four_bet`/`raise` com size esperado; vs shove → call-off (intacto).
- Caminho de sizing: teste do sequenciador pré-flop de 4bet (size em bb, cap no stack, commit→jam).
- Regressão `commit_authority`/`decision_contract`: 4bet é RAISE → sai pelo sequenciador, não pelo single-click; garantir que não é barrado indevidamente nem auto-armado.

### Justificativa estratégica
Alinha com "agressividade = objetivo claro" e "premium extrai valor". Mas **depende de ranges/size que são TUA autoridade** + engenharia de sizing. Recomendo fazer só depois da Proposta 4 (defesa) e com a range deste nó definida por você/solver.

---

## PROPOSTA 2 — Aperto do núcleo por modo (ICM/PKO) em `threebet_cold`
**Prioridade:** 🟡

### Estado atual
Após o P0.3, o núcleo {AA,KK,QQ,AKs,AKo} em `threebet_cold` deep é **mode-blind**: mesma decisão em chip_ev, pko, pko_icm, bubble, ft. (O P0.3 já resolveu o dano agudo — TT folda em todos os modos; isto é refinamento do que o NÚCLEO faz.)

### Problema / oportunidade
Sob ICM/PKO (risk premium), continuar com QQ/AKo contra um cold-3bet pode ser dominado: o prêmio de risco encarece o call-off / a disputa de pote grande perto da bolha/FT. O correto costuma ser apertar (ex.: só {AA,KK} continua na bolha; QQ/AKo foldam), enquanto o bounty (PKO) pode AFROUXAR vs shoves cobertos.

### Mudança proposta
Tornar o núcleo **sensível ao modo**, reusando a infra que já existe:
- `icm_rp.py` (risk premium) e `mtt_rank.py` (fase) já computam o contexto; `suprema_icm_stage.py`/`suprema_bounty.py` já roteiam ICM/PKO em outros ramos.
- Núcleo por modo: **[A CALIBRAR → ranges-icm-deep/pko-deep + solver]**. Candidato conservador: chip_ev = atual; icm bubble/ft = só {AA,KK} continua; pko = núcleo + afrouxa call-off vs shove coberto.

### Cenários afetados
`threebet_cold` deep, núcleo premium, em icm/pko/pko_icm/bubble/ft. Não toca chip_ev nem o fold do não-nut.

### Impacto
- **Benefício:** menos bust perto da bolha; captura de bounty onde faz sentido. Coerente com "chip-EV ≠ ICM ≠ PKO".
- **Risco:** apertar demais = foldar valor; afrouxar demais = bust. Precisa dos packs ICM/PKO deste nó.

### Testes necessários
- Parametrizar `test_preflop_cold3bet_deep` por `(mode,stage)`: asserir núcleo reduzido em icm bubble/ft e afrouxamento controlado em pko.
- Regressão `test_icm_rp*`, `test_bounty*` (garantir que não conflita com o já existente).

### Justificativa estratégica
É literalmente a LEI "chip-EV ≠ ICM ≠ PKO" aplicada a este nó. **Depende das ranges ICM/PKO (tua autoridade).** Fazer junto com a Proposta 1 (mesmo ramo).

---

## PROPOSTA 3 — Largura de defesa contra overbet pós-flop (`_BIG_BET_POT_ODDS`)
**Prioridade:** 🟢 (refinamento; o dano agudo — 10x pote — já foi fechado no P0.2)

### Estado atual
`postflop_advisor.py:82` — `_BIG_BET_POT_ODDS = 0.40`, que equivale a **~2x pote**. Ou seja, o caminho rotulado "defende barril" (`TOP_PAIR_DEFENDE_BARRIL_GUIA_CAP14`, :736→:775) só é acionado para apostas **≥2x pote** — e defende top pair sem leitura em overbets de 2x a ~3,7x pote. Apostas ≤pote (pot_odds ≤0,333) vão por outro caminho (`BLUFFCATCH_DEFEND_TO_MDF`).

### Problema / oportunidade
Defender top pair sem read contra overbet de 2-3,7x pote é largo demais em muitos campos (especialmente campo duro). A "largura" certa de defesa deveria ser calibrada por sizing (defender ≤pote; estreitar acima disso). Hoje `_BIG_BET=0.40` mistura "aposta grande" com "overbet".

### Mudança proposta
Recalibrar `_BIG_BET_POT_ODDS` (candidato: ~0,34 ≈ pote) e **separar** "aposta ≤pote" de "overbet" com caveats distintos. **[A CALIBRAR → solver_srp / GTOWizard por textura]**.
⚠️ **Raio de impacto grande:** `_BIG_BET_POT_ODDS` é load-bearing em **~13 ramos** (`:602,642,699,725,736,802,825,840,848,862,884,906,949`) — overbet flag, draw-shove bonus, underpair, hero-runout, value-raise, etc. Mexer nele **move vários comportamentos de uma vez** → exige revalidação ampla, não é um ajuste local.

### Cenários afetados
Praticamente toda a defesa pós-flop vs aposta (bluffcatch, underpair, draws, hero-call). Por isso o cuidado.

### Impacto
- **Benefício:** defesa de overbet alinhada ao sizing e ao campo; menos over-defesa em campo duro.
- **Risco:** ALTO de regressão por ser load-bearing; pode reabrir over-fold se mal calibrado.

### Testes necessários
- Suíte de defesa por sizing: matriz (made × pot_odds × soft/hard × street) com os limiares novos.
- Revalidar TODAS as suítes pós-flop (386+) + `test_postflop_hero_call`, `test_postflop_barrel`, `test_postflop_cbet_bb`, `test_postflop_cheap_defense`.
- Idealmente: homologar contra dumps reais antes de armar.

### Justificativa estratégica
"Vantagem de nuts decide o TAMANHO; defesa deve responder ao sizing." Correto em teoria, mas é **cirurgia de alto risco**. Recomendo tratar isoladamente, depois das defesas de maior prioridade, e **só com referência de solver/dumps** — não no olho.

---

## PROPOSTA 4 — Defesa em profundidade do `_never_abstain_fallback` (resíduo premium×carve-out)
**Prioridade:** 🔴 (é RISCO de ficha, mesma classe do desastre do TT)
**STATUS:** ✅ **AUTORIZADA e IMPLEMENTADA (Opção A)** — 05/12, commit `88af749`. Fallback hand-aware (núcleo do P0.3); TT/JJ não flatam mais reraise grande deep sem nó. Testes: `test_preflop_fallback_hand_aware.py` (+19). Sem tocar `_is_premium_cards`/`commit_authority`. Ver `RELATORIO_P0_FASE1_HENRIQUE_2026-12-05.md`.

### Estado atual (CONFIRMADO, read-only)
`preflop_advisor.py:1110` — `_never_abstain_fallback`, enfrentando aposta: `tier=='premium'` deep não-allin → **`call` (flat)**. Spots que ainda chegam: `vs_3bet` (hero abriu e enfrenta 3bet/4bet) **sem nó validado para o contexto exato**, e sequências ambíguas. **Provado no dump sintético:** TT/JJ/QQ/AQ em `vs_3bet` sem nó, deep → `call` e `commit_authority.commit_authorized` retorna **True** (carve-out `_is_premium_cards`, `commit_authority.py`) → **o flat EXECUTA na Suprema**. É a MESMA doença do TT, no caminho `vs_3bet` (frequência depende da cobertura do pack).

### Mudança proposta (3 opções — NÃO mexer no carve-out sem tua ordem)
- **Opção A (recomendada):** tornar o `_never_abstain_fallback` **hand-aware** quando enfrenta reraise grande deep — mesmo padrão já validado no P0.3: núcleo {AA,KK,QQ,AKs,AKo} continua, **não-nut (TT/JJ/AQ) FOLDA**. Fecha o buraco na RAIZ (o cérebro deixa de emitir o `call` ruim) **sem tocar `commit_authority`**. Baixo risco, alto valor.
- **Opção B:** limitar o `call` do fallback a apostas pequenas (to_call ≤ limiar); reraise grande → fold de TODA a classe premium. Fecha o buraco, mas folda AA/KK também nesses spots raros (pior em EV).
- **Opção C (fora do escopo autorizado):** estreitar o carve-out `_is_premium_cards` para exigir alguma autoridade (não só o rótulo premium). **Requer tua autorização expressa** — o carve-out é LEI tua ("premium sempre commita").

### Cenários afetados
Opção A: só o fallback enfrentando reraise grande deep (`vs_3bet`/ambíguo sem nó). Não toca spots cobertos (que têm nó), nem short, nem agressão first-in, nem pós-flop.

### Impacto
- **Benefício:** elimina o último vetor conhecido de "premium não-nut flata reraise deep e executa" — fecha a classe inteira do desastre do TT.
- **Risco (Opção A):** baixo — folda não-nut em spots sem cobertura (piso seguro), preserva AA/KK; é o mesmo padrão já verde no P0.3.

### Testes necessários
- Novo `test_preflop_fallback_hand_aware`: TT/JJ/AQ em `vs_3bet`/ambíguo sem nó, deep → fold + `commit_authorized=False` (não executa); AA/KK → mantém; aposta pequena → flat premium OK; short/first-in inalterados.
- Regressão pré-flop (190) + `test_roteamento` + os spots cobertos (garantir que o fallback só muda o não-coberto).

### Justificativa estratégica
É a continuação direta do P0.3 e o único risco de ficha remanescente desta classe. **Recomendo esta como a PRÓXIMA a implementar** (após tua ordem), por ser risco 🔴 e de baixo risco de regressão (padrão já provado). Dependência: nenhuma range nova (usa o mesmo núcleo do P0.3).

---

## Ordem recomendada de execução (após tua decisão)
1. **Proposta 4** (🔴 risco; baixo risco de regressão; sem range nova) — fecha a classe do TT por completo.
2. **Propostas 1 + 2** juntas (🟡 mesmo ramo `threebet_cold`; **dependem das tuas ranges/size** + engenharia de sizing pré-flop).
3. **Proposta 3** (🟢 alto risco de regressão; isolada; **só com solver/dumps**).

**Nada acima será implementado sem tua ordem. Nada será deployado.**
