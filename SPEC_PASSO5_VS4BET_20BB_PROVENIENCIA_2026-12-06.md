# SPEC — Passo 5: vs_4bet hand-aware (S-P1-3) + buraco 20bb reescopado + proveniência

**Data:** 2026-12-06 · **Natureza:** especificação (documento) — **nenhum código de produção**.
**Base:** `418106db13a457d604da75ea2fb94842b3d66298` (tip de `next/rp01-passo2`; Passos 1 e 2 fechados e aceitos).
**Fluxo:** spec → revisão Camille → autorização Eduardo → diff → implementação.
**Packs reais verificados (sha256 dos BYTES):**
- `nvt-ranges-validados.json` = `d78ad0b9e1bd98ed8f86995fac71704a449868515edb9ceb30c206e66a0d760e` (9552 nós, todos validated)
- `nvt-ranges-deep.json` = `142090a9f2be773cbe40da8a12a0da66ab38d8880ecbae8c8b4177f33464f947` (1200 nós, 80 validated)
- Merge `from_files(VAL, DEEP)`: total 10752 nós, 9632 validated, index 10352 chaves, **400 colisões** resolvidas.

> **PROPOSTA DE DIVISÃO EM SUB-PASSOS (§0, Camille/Eduardo decidem):** os três itens são
> heterogêneos. Recomendo dividir para isolar as mudanças no `preflop_advisor.py`:
> - **5A — S-P1-3 (vs_4bet hand-aware):** código de produção, branch novo espelhando `threebet_cold`.
> - **5B — Alinhamento do 20bb:** mudança de limiar/borda + teste de regressão; decisão de borda isolada.
> - **5C — Proveniência (R-P0-3/4/5):** quase sem código (R-P0-4 = só errata; R-P0-3 = política + log; R-P0-5 = registro). Pode andar em paralelo com 5A/5B.
> Implementar 5A e 5B em commits separados (regiões distintas do `preflop_advisor.py`) mantém a prova relativa O-6 limpa por item.

> **STOP-CONDITIONS — resultado:** NENHUMA disparada. (a) O traço do 20bb **reproduz** (em pko e
> pko_icm; ver §2). (b) O espelhamento do `threebet_cold` **NÃO** exige estratégia inexistente — a
> lógica hand-aware que ele usa (núcleo {AA,KK,QQ,AKs,AKo}, jam/fold, call-off) já está no código e
> não depende de nó de pack (há ZERO nós vs_4bet, mas threebet_cold também é nodeless). Ver §1.

---

## ITEM 1 — S-P1-3: branch hand-aware mínimo para `vs_4bet_or_more` (D-C12)

### 1.1 Citações reconfirmadas (base 418106d)
- **Hoje o spot só tem o fallback genérico.** `classify_scenario`/`infer_live_spot` mapeia o cenário `vs_4bet_or_more` para uma ABSTENÇÃO, não para um spot próprio:
  - `preflop_advisor.py:312-313` — `if scen == 'vs_4bet_or_more': return dict(spot='abstain', opener=None, reason='MULTIWAY_OR_4BET_NOT_COVERED')`.
  - Compare com o irmão `threebet_cold` (`:306-311`), que retorna um **spot real** (`spot='threebet_cold', opener=opener, allin=_opener_is_shove(...)`) e por isso tem um ramo de decisão próprio.
- **Não há `elif spot['spot'] == 'vs_4bet_or_more':`** no dispatch vivo (`advise_from_reading`/núcleo, bloco `:1641` para threebet_cold, `else: return self._abstain(...)` em `:1688-1689`). Logo o `vs_4bet_or_more` cai no `abstain` → wrapper → `_never_abstain_fallback` (`:1144`), decisão por **tier genérico**.
- O único resíduo hand-aware hoje é o rótulo em `_resolve_fallback_spot`/P4: `:1211` `_spot_lbl = ('vs_4bet_or_more' if reason == 'MULTIWAY_OR_4BET_NOT_COVERED' ...)` — READ-ONLY, só caveat (`PROTECT_FOLD_SPOT_vs_4bet_or_more`), **não decide**.
- **Branch a espelhar — `threebet_cold` (`:1641-1687`):**
  - Curto (`_stk < SHOVE_ZONE_MAX_BB` = `:78` `=20`): `_jam = hand in {'AA','KK','QQ','AKs','AKo'}`; `_jam and spot.get('allin')` → `call` (call-off vs shove); `_jam` → `all_in` (4bet-jam); resto → `fold`. Caveat `COLD_3BET_PUSHFOLD_TIGHT_SAFE` (`:1646-1661`).
  - Deep (P0.3, `:1662-1687`): só o núcleo {AA,KK,QQ,AKs,AKo} continua (`call-off` se `spot.get('allin')` senão `flat`); **todo o resto — inclusive TT/JJ/AQ — FOLDA**. Caveats `COLD_3BET_DEEP_TIGHT_HAND_AWARE`, `GAP_COBERTURA_APROX`, `APONTAR_PARA_SOLVER`.
- **Alias de árvore** já existe: `:393` `_TREE_SCENARIO_ALIASES = {'vs_4bet_or_more': 'vs_4bet'}`; `:1042` `_TREE_LIVE_SCENARIOS = frozenset({'vs_3bet','vs_4bet_or_more','open_with_callers','limped'})`. (Observação: as árvores viraram não-executáveis no Passo 1 — por isso "sem fonte".)
- **Packs:** ZERO nós `vs_4bet`/`four_bet` em `validados` e `deep` (verificado). O espelhamento é a **única** fonte possível, e é consistente com `threebet_cold`, que também não tem nó.

### 1.2 Desenho (espelho mínimo — nada além da D-C12)
A regra só **classifica e roteia** para a MESMA lógica hand-aware já existente; nenhum range/size novo.
1. `classify_scenario` (`:312-313`): retornar um **spot real** `vs_4bet_or_more` com o agressor identificado, em vez de `abstain`:
   `return dict(spot='vs_4bet_or_more', opener=<4bettor>, allin=_opener_is_shove(table_state, <4bettor>, top), reason='MULTIWAY_OR_4BET_NOT_COVERED')`.
   - **[A CONFIRMAR] AC1-1:** quem é o `opener` num pote 4bet (o 4bettor — o ÚLTIMO raiser antes do hero). `_opener_is_shove` precisa recebê-lo. Confirmar que `classify_scenario` tem o assento do 4bettor disponível (hoje devolve `opener=None`).
2. Novo ramo `elif spot['spot'] == 'vs_4bet_or_more':` espelhando `:1641-1687` **byte-a-byte na lógica**, trocando só os rótulos (`spot='vs_4bet_or_more'`, caveats `..._VS_4BET`):
   - Curto (`_stk < SHOVE_ZONE_MAX_BB`): núcleo + `allin` → `call` (call-off vs 4bet all-in); núcleo + não-allin → **[A CONFIRMAR] AC1-2** (ver abaixo); resto → `fold`.
   - Deep: só núcleo (call-off se `allin`, senão flat do 4bet); resto FOLDA.
3. **Call-off quando o 4bet for efetivamente all-in:** usa `spot.get('allin')` (idêntico ao threebet_cold). Núcleo paga; resto folda.

### 1.3 Limites e [A CONFIRMAR]
- **AC1-2 (a perna "jam" do mirror):** no `threebet_cold` curto, núcleo + NÃO-allin = `all_in` (4bet-jam sobre o 3bet). No `vs_4bet`, o equivalente seria um **5bet-jam** sobre o 4bet não-allin. Isso é um size/ação que **não existe** nos packs nem no código como "5bet". **Não inventar.** Opções a decidir: (i) núcleo + 4bet-não-allin → `all_in` (5bet-jam, espelho literal); (ii) → `call` (flat do 4bet, mais conservador); (iii) → `fold` fora de all-in. Recomendo **não** decidir aqui.
- **AC1-3:** mode-aware (apertar o núcleo em ICM/PKO) fica para a Fase 4, como no threebet_cold (`COLD_3BET_DEEP_TIGHT_HAND_AWARE` já aponta isso). Não entra neste passo.
- **AC1-4:** 4bet-por-valor do núcleo deep = lacuna a validar no pack (exige size) — fora de escopo (idem threebet_cold `:1670`).
- **NÃO** mexer em `_never_abstain_fallback`, `_is_premium_cards`/commit_authority, `_PERCEPTION_ABSTAINS`. O mirror só adiciona um spot e um ramo.

---

## ITEM 2 — Buraco de 20bb REESCOPADO (plano v2 §4.2)

### 2.1 (a) A afirmação global da auditoria é FALSA — e o buraco real (verificado nos packs)
`vs_3bet` em 20bb **EXISTE** no validados: **382 nós** (confirma a contagem do plano v2). Decomposição por modo @stack=20:
| modo | vs_3bet @20bb |
|---|---|
| chip_ev | 36 |
| icm | 346 |
| **pko** | **0** |
| **pko_icm** | **0** |
(Total 382 = 36 + 346.) O pack `deep` cobre só 25/40/100bb (sem 20bb por desenho).
**Conclusão:** o buraco é **exatamente** `pko`@20bb e `pko_icm`@20bb (ambos sem nenhum nó `vs_3bet` a 20bb). Em chip_ev/icm o nó decide (sem abstenção).

### 2.2 (a) Re-verificação do traço NOS ESCOPOS SEM NÓ (reproduzido com o advisor real)
Lookup direto, nó real (hero=UTG, vs=UTG+1, vs_3bet @20bb, TT):
- `chip_ev` → ADVICE (`all_in`); `icm` → ADVICE (`fold`) — **nó existe**.
- `pko` → **ABSTAIN `NO_VALIDATED_NODE_FOR_CONTEXT`**; `pko_icm` → **ABSTAIN `NO_VALIDATED_NODE_FOR_CONTEXT`** — **sem nó**.

Traço fim-a-fim (`advise_from_reading`, mesa facing-3bet, TT/JJ premium por `_hand_tier:136` "TT+") nos modos sem nó, ao redor de 20,0bb:
| stk | TT (pko/pko_icm) | AA | caminho |
|---|---|---|---|
| 19.9 (`< 20`) | **all_in** | all_in | fallback short (`GAP_APROX_CANNOT_COMPUTE_POT_ODDS`) |
| **20.0** (`<= 20`, não `< 20`) | **all_in** | all_in | **fresta**: commit-band (`20 < stk`) NÃO dispara → call-off ABSTÉM → fallback genérico |
| 20.1 (`20 < stk <= 25`) | **fold** | call | commit-band dedicada (`COLD_3BET_COMMIT_BAND_21_25`, núcleo-only) |

**Descontinuidade provada:** TT salta **all_in → fold** num intervalo de 0,1bb (20,0 → 20,1). A cadeia em 20,0 é: nó ABSTÉM → `_vs3b_short` (`_stk <= VS3BET_JAM_MAX_BB`=25, `:1452-1453`) entra no bloco call-off → `advise_call_off` ABSTÉM → commit-band (`SHOVE_ZONE_MAX_BB < _stk <= VS3BET_JAM_MAX_BB`, `:1490` = `20 < 20.0` FALSO) NÃO cobre → `co` ABSTAIN volta (`:1492`) → wrapper → `_never_abstain_fallback` → premium `short` (`stack <= SHOVE_ZONE_MAX_BB`, `:1156` = `<=20` VERDADEIRO) → `all_in` (`:1171-1172`).

### 2.3 (b) As quatro definições de "20bb" e o desenho do alinhamento
| # | Papel | Local | Comparador |
|---|---|---|---|
| 1 | fallback "short" (premium jama) | `:1156` `stack <= SHOVE_ZONE_MAX_BB` | `<= 20` |
| 2 | commit-band cover (núcleo-only) | `:1490` `SHOVE_ZONE_MAX_BB < _stk <= VS3BET_JAM_MAX_BB` | `20 < stk <= 25` |
| 3 | 4bet-jam premium curto | `:1506` `_stk < SHOVE_ZONE_MAX_BB` | `< 20` |
| 4 | threebet_cold zona de shove | `:1646` `_stk < SHOVE_ZONE_MAX_BB` | `< 20` |
(+ `_vs3b_short` roteador do call-off: `:1452` `_stk <= VS3BET_JAM_MAX_BB` = `<= 25`.)
**O desalinhamento está no ponto 20,0:** os pontos 1 (`<=20`) e 2 (`>20`) se **tocam exatamente em 20,0** — 20,0 pertence ao "short" (1) e NÃO ao commit-band (2); os pontos 3/4 (`<20`) **excluem** 20,0 do jam curto. Resultado: 20,0 é terra-de-ninguém coberta pelo fallback genérico, enquanto 20,1 é coberta pela regra tight dedicada — ações OPOSTAS para TT.

**Candidatos de alinhamento (DECISÃO, não invento — [A CONFIRMAR] AC2-1):**
- **(A) Commit-band inclusiva no piso:** `:1490` vira `SHOVE_ZONE_MAX_BB <= _stk <= VS3BET_JAM_MAX_BB` (ou `_stk < 20` vira `<= 20` nos pontos 3/4 e a commit-band passa a `> 20`). Efeito: 20,0 passa a seguir a regra tight (TT → **fold**, núcleo → flat/call), contínuo com 20,1. É a regra mais recente/deliberada (P0.3/commit-band).
- **(B) Jam curto inclusivo no teto:** pontos 3/4 viram `<= 20` e a commit-band fica `> 20`. Efeito: 20,0 segue o push/fold (TT premium → **all_in**), contínuo com 19,9. É a regra de zona de shove (premium = TT+).
Ambas eliminam o cliff; **mudam a ação de TT/JJ em 20,0 (fold vs jam)** — por isso é decisão de estratégia, não minha. Recomendo apresentar ao Eduardo as duas com o trade-off; não há limiar novo em nenhuma (só `<`↔`<=` nas constantes já existentes `SHOVE_ZONE_MAX_BB`/`VS3BET_JAM_MAX_BB`).

### 2.4 (c) Teste de regressão previsto
- **T-20bb-1:** TT e JJ em **exatamente 20,0bb**, `vs_3bet`, modos **sem nó** (`pko`, `pko_icm`), com `advise_call_off` abstendo → asserir a ação ALINHADA escolhida (fold se (A); all_in se (B)) e o caveat de origem correto (dedicado, não `GAP_APROX`), provando que a fresta fechou.
- **T-20bb-2 (não-regressão):** chip_ev/icm @20bb inalterados (nó decide: TT chip_ev→all_in, icm→fold — baseline atual).
- **T-20bb-3 (continuidade):** varrer 19,9 / 20,0 / 20,1 e asserir **mesma ação** nos três (sem cliff) para TT/JJ e para o núcleo.

---

## ITEM 3 — Proveniência dos ranges (fase 5 do plano)

### 3.1 Citações reconfirmadas
- Manifesto de proveniência **B01** já existe: `preflop_advisor.py:441-461` (`_source_entry` por `sha256` dos bytes + nós/validated/engine_commit/generated_at; `manifest()` agrega sources, `index_keys`, `collisions`, `strict`).
- Resolução de colisões de chave **B02**: `from_files` (`:469-494`) registra cada colisão em `self.collisions` (determinística pela ordem; validado PRIMEIRO = autoritário). **Empírico:** 400 colisões no merge atual.
- Log de gaps de cobertura: `_log_gap` (`:161-180`) → `logs/gaps_cobertura.jsonl`, dedup por `(reason,spot,heroPos,bucket,tier,facing)`.

### 3.2 R-P0-3 — log das chaves (política com implementação)
- **Divergência registrada:** a auditoria citou **437 chaves**; o estado atual do merge mostra **400 colisões** (`index_keys` 10352 vs `total_nodes` 10752). A spec **não** reconcilia o número (pode depender de versão de pack); registra a divergência e propõe o que LOGAR.
- **Política proposta (enunciada, não inventando dados):** para cada chave onde ≥2 fontes concorrem (colisão B02) OU onde o lookup vivo cai em nó não-autoritário, registrar: `key`, `sha256` da fonte vencedora e da(s) perdedora(s), `spot/mode/stack/hero/vs`, e o motivo da resolução. Reusar `manifest().collisions` + estender `_log_gap` como já existe. **[A CONFIRMAR] AC3-1:** formato/campos exatos e destino (reusar `logs/` vs manifesto dedicado).

### 3.3 R-P0-5 — registro + re-solve eventual
- Registrar, por chave sem fonte autoritária (ex.: `pko`/`pko_icm` @20bb do Item 2), a **lacuna de proveniência** no mesmo log, marcada como "pendente de re-solve". O re-solve em si é Fase 7 (depende de D-F7-1/2/9 — solver/parâmetros/quem roda); aqui só o **registro**. **[A CONFIRMAR] AC3-2:** se o registro é por chave ausente (derivado da matriz de cobertura) ou só sob demanda (quando o lookup abstém ao vivo).

### 3.4 R-P0-4 — errata (SÓ registro, sem código)
Texto de errata proposto (entregável desta spec; vai para o doc de proveniência, nenhum código):

> **ERRATA R-P0-4 (2026-12-06).** A auditoria afirmou que `vs_3bet` a 20bb inexistia nos ranges
> validados. **É FALSO:** existem 382 nós `vs_3bet` @20bb no `nvt-ranges-validados.json`
> (sha256 `d78ad0b9…`): 36 em `chip_ev` e 346 em `icm`. A lacuna real é restrita a `pko` e
> `pko_icm` @20bb (0 nós cada) e ao pack `deep` (que não cobre 20bb por desenho). Toda referência
> à "ausência global de vs_3bet@20bb" deve ser lida como "ausência em pko/pko_icm@20bb".

---

## PLANO DE TESTES E REGRESSÃO (critério (ii) O-6)

- **Item 1:** teste de caminho vivo — mesa facing-4bet (hero abriu, vilão 3bet, hero 4bet? ou hero 3bet, vilão 4bet → confirmar a construção em AC1-1) → `spot=='vs_4bet_or_more'` → ramo executa (núcleo call-off vs 4bet all-in = `call`; TT/JJ deep = `fold`); negativos: sem 4bet não vira o spot.
- **Item 2:** T-20bb-1/2/3 acima.
- **Item 3:** asserir que `manifest()` expõe as colisões e que o log registra as chaves/lacunas (sem mudar a matemática do merge).
- **Regressão (ii) O-6:** evidência ISOLADA dos arquivos tocados + **prova relativa** base `418106d` vs branch (suíte completa, mesmo ambiente) — falhas pré-existentes/ambientais inalteradas, **zero falha nova**. Por sub-passo (5A/5B/5C) para manter a prova limpa.
- **Preservação:** P1 `test_commit_authority_fase0.py`; P2/P4 `test_preflop_fallback_hand_aware.py`; P3/P0.3 `test_preflop_cold3bet_deep.py`; os Passos 1–2 (`test_decision_contract.py` is_reference_tree; `test_rp01_soma_zero.py` R1–R8/R1b/R5); suíte de cobertura pré-flop. Skip registrado se faltar pack, nunca silenciado.

---

## PONTOS ABERTOS `[A CONFIRMAR]` (nada inventado)
- **AC1-1:** identificação do 4bettor como `opener` em `classify_scenario` (hoje `opener=None`); `_opener_is_shove` precisa do assento.
- **AC1-2:** a perna núcleo + 4bet-NÃO-allin (5bet-jam literal / flat / fold) — size de 5bet não existe; decisão de estratégia.
- **AC1-3 / AC1-4:** mode-aware (Fase 4) e 4bet-valor do núcleo deep (exige size) fora de escopo.
- **AC2-1:** alinhamento (A) commit-band inclusiva vs (B) jam curto inclusivo — muda a ação de TT/JJ em 20,0 (fold vs jam).
- **AC3-1:** formato/campos/destino do log de proveniência (R-P0-3).
- **AC3-2:** granularidade do registro de lacuna (R-P0-5): por chave ausente vs sob demanda.
- **Divisão em sub-passos (§0):** 5A/5B/5C — Camille/Eduardo decidem.

## Limites desta entrega
Documento apenas; nenhum código de produção. Branch `next/passo5-spec` (de `418106d`), push só nela,
sem merge/deploy, Stable intocado. Stop-conditions não disparadas (traço reproduz; mirror sem
estratégia inexistente). Próximo: revisão da Camille → autorização pelo Eduardo → ordem(ns) de diff.
