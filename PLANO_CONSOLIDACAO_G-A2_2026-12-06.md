# PLANO DE CONSOLIDAÇÃO — G-A2 (Mapa de merge das branches aceitas)

**Data:** 2026-12-06
**Repo:** `C:/NVT_NEXT/Henrique-Next`
**Base de integração (tip atual):** `5c43d7a` (`test(hibrido-muse): supersessão da fronteira 20bb pelo 5B`)
**Worktree deste documento:** `C:/NVT_NEXT/wt-consol` — branch `next/consolidacao-plano`
**Natureza:** **SÓ DOCS.** Este documento é um PLANO. **Nenhum merge é executado aqui.** A decisão de executar (e em que ordem) volta para o Eduardo.

> **LEI aplicada:** sem autonomia (só executa sob ordem); Stable intocável; sem push/merge de outras branches a partir deste worktree. Produção byte-idêntica neste commit (apenas este `.md`).

---

## 0. Resumo executivo (o que o Eduardo precisa decidir)

1. **Existem DUAS linhagens git disjuntas.** A linhagem de produção integrada (`5c43d7a`, raiz `58aa386`) e a linhagem **Fase 2 "sombra"** (raiz `11de205`) **não compartilham ancestral** (merge-base = ∅). As duas árvores compartilham **1376 caminhos de arquivo, dos quais 66 DIVERGEM em conteúdo** — incluindo `preflop_advisor.py`, `preflop_tree_book.py`, `protobuf_state.py`, `decision_contract.py`, `human_timing.py`.
2. **Consequência dura:** um `git merge --allow-unrelated-histories` da Fase 2 sobre `5c43d7a` **conflitaria nesses 66 arquivos e arriscaria REVERTER os Passos 1–5** recém-endurecidos. **Proibido.** A Fase 2 entra **somente como subtree ADD-ONLY** (só os arquivos que estão AUSENTES no base).
3. **Duas trilhas de consolidação, ortogonais:**
   - **Trilha A — Operação + N4** (6 branches) → merge linear sobre `5c43d7a`. Único conflito real: `grade_runner.py` (O-3 × N4), regiões de linha **disjuntas**.
   - **Trilha B — Fase 2** (6 branches `*-impl` + F-7) → **consolidação INTERNA primeiro** (fan-out de 6 forks sobre módulos sombra), depois pouso **add-only** no base. Arquivos sombra estão **ausentes no base ⇒ zero conflito com produção**, mas há **conflito interno** (blobs divergentes do mesmo módulo entre branches).
4. **Pendências de decisão** (ver §7): qual blob por módulo Fase 2 é canônico; ratificação da implementação F-7; re-targeting do patch N4 pós-O-3 (N4 ainda **não tem produção aplicada** — só carrega o `.patch`).

---

## 1. Inventário das branches a consolidar

### 1.A — Trilha OPERAÇÃO + N4 (linhagem do base; merge-base = `5c43d7a` para todas)

| # | Branch | Tip | Produção tocada | Natureza |
|---|--------|-----|-----------------|----------|
| O-1 | `next/op-launcher-addon-impl` | `f63eee1` | `iniciar_pppoker.py` (+10) | impl + teste + spec/nota/patch |
| O-2 | `next/op-reentrada-impl` | `b26bb25` | `reentry_policy.py`, `session_config.py` | impl + testes + spec |
| O-3 | `next/op-bust-grade-impl` | `20b0d79` | `grade_runner.py` (+94), `suprema_agente.py` (+27) | impl + testes + spec/nota/patch |
| O-4 | `next/op-painel-cartao-impl` | `7617557` | `painel_cockpit.py` (+94), `painel_cockpit.html`, `test_painel_cockpit_server.py` | impl + testes + spec/nota/patch |
| O-5 | `next/op-grade-unica-impl` | `42a61fd` | `painel.py` (+127) | impl + testes + spec + memo N4 |
| N4 | `next/op-n4-impl` | `beab8dd` | **NENHUMA no tree** — só `DIFF_OP_N4_GRIND_GATE_2026-12-06.patch` (+ SPEC + NOTA). O patch alvo é `grade_runner.py` **e** `grind_planner.py` | **patch a aplicar** (produção ainda não pousada) |

> SHAs de fix citados na ordem (ex.: O-1 `c94fa39`) são commits internos; os **tips reais das branches `*-impl`** são os da tabela (incluem os commits de teste por cima).

### 1.B — Trilha FASE 2 (linhagem sombra, raiz `11de205`; merge-base com `5c43d7a` = ∅)

| Módulo | Branch | Tip | Produção sombra tocada |
|--------|--------|-----|------------------------|
| 2.3 stats-engine | `next/fase2-correcao-stats-engine-impl` | `379eb59` | `villain_stats_engine.py` (F-9/F-11) + teste |
| 2.4 villain-intel | `next/fase2-correcao-villain-intel-impl` | `7214901` | `villain_intel.py` (F-6 gate + F-5 doc) + teste |
| 2.1 observer | `next/fase2-correcao-observer-impl` | `e6c35cc` | `observer_showdowns.py` (F-9 load robusto) + teste |
| 2.1.1 aggregation | `next/fase2-correcao-aggregation-impl` | `b470ca8` | `showdown_aggregator.py` (F-9 from_file) + `observer_showdowns.py` + teste |
| 2.6 validation-2x | `next/fase2-correcao-validation-2x-impl` | `c33a25d` | `pipeline_validator.py`, `villain_intel.py`, `counter_hypotheses.py`, `showdown_aggregator.py` + testes + `PROPOSTA_F10_*.md` (**fork mais profunda: contém a cadeia 2.1→2.6**) |
| 2.5 F-7 | `next/fase2-f7-impl` | `3318f0c` | `counter_hypotheses.py` (F-7 divergência observada), `villain_intel.py` + testes + docs F-7 |

> Base comum interna da Fase 2: `b3fb260` (2.3). As branches **forkam em profundidades diferentes** da cadeia sombra 2.1→2.1.1→2.2→2.3→2.4→2.5→2.6, por isso carregam blobs diferentes dos mesmos módulos (ver §4.B).

---

## 2. ACHADO CRÍTICO — duas linhagens disjuntas (base do plano)

```
raiz produção : 58aa386  ──► … ──► 5c43d7a  (Passos 1–5 + isolamento INTEGRADOS)
raiz Fase 2   : 11de205  ──► … ──► tips fase2/*-impl   (merge-base com 5c43d7a = ∅)
```

Medição (base `5c43d7a` × tip `next/fase2-correcao-validation-2x-impl`):
- Arquivos no base: **2027** · na Fase 2: **1421**
- Caminhos compartilhados: **1376**
- **Compartilhados que DIVERGEM em conteúdo: 66** — amostra: `preflop_advisor.py`, `preflop_tree_book.py`, `protobuf_state.py`, `decision_contract.py`, `human_timing.py`, `pppoker_replay.py`, `alarmes.py`, `requirements.txt`, `.gitignore`, `.github/workflows/strict-capture-tests.yml`.

**Regra que sai daqui:** a Fase 2 é um *snapshot* mais antigo do repo **+** módulos sombra novos. A consolidação pega **apenas os módulos sombra novos** (arquivos **ausentes** no base), nunca a história. **Guardrail obrigatório:** nenhum dos 66 arquivos divergentes pode ser tocado pela Trilha B (ver verificação §5, passo 4).

**Conjunto ADD-ONLY da Fase 2** (ausente no base, a pousar): módulos `observer_showdowns.py`, `showdown_aggregator.py`, `villain_profile.py`, `villain_stats_engine.py`, `villain_intel.py`, `counter_hypotheses.py`, `pipeline_validator.py`; seus `test_*.py`; suporte `xpoker_state.py`, `operar_xpoker.py`, `capturar_xpoker_*.{py,js}`, `research/xpoker/xpoker_layout.json`, `next_env.ps1`; e docs `docs/fase2/*`, `README_NEXT.md`, `PLANO_MESTRE_FASE2_*`, etc. (todos confirmados ausentes em `5c43d7a`).

---

## 3. Ordem de merge (minimiza conflito)

### Trilha A — Operação + N4 (linear sobre `5c43d7a`)

As superfícies de produção de O-1, O-2, O-4, O-5 são **mutuamente disjuntas** (arquivos diferentes) ⇒ ordem livre entre elas, zero conflito. A **única** restrição é **O-3 antes de N4** (ambos tocam `grade_runner.py`).

**Ordem recomendada:**
```
5c43d7a
  └─1) O-1  op-launcher-addon-impl     (iniciar_pppoker.py)        [isolado]
     └─2) O-2  op-reentrada-impl         (reentry_policy, session_config) [isolado]
        └─3) O-4  op-painel-cartao-impl   (painel_cockpit.*, test server)  [isolado]
           └─4) O-5  op-grade-unica-impl   (painel.py)              [isolado]
              └─5) O-3  op-bust-grade-impl  (grade_runner.py @353+, suprema_agente.py) 
                 └─6) N4  patch grind-gate  (grade_runner.py @72–335 + grind_planner.py)
```
Justificativa: itens 1–4 não colidem com nada (arquivos próprios). O-3 e N4 são deixados por último, adjacentes, porque compartilham `grade_runner.py`; aplicar N4 **depois** de O-3 garante que o patch N4 encontre o `grade_runner.py` com as adições de O-3 já presentes (as regiões são disjuntas — ver §4.A).

### Trilha B — Fase 2 (consolidação interna → pouso add-only)

**Etapa B1 — consolidar INTERNAMENTE (branch de integração `next/fase2-consolidado`, fora do base):**
Base da consolidação = **`validation-2x-impl`** (fork mais profunda; já contém a cadeia 2.1→2.6, `pipeline_validator.py` e baselines de `villain_intel`/`counter_hypotheses`). Sobre ela, reconciliar por módulo as correções que ela **não** contém (blobs divergentes — §4.B):
```
validation-2x-impl  (2.1–2.6 + pipeline_validator)
  + observer    F-9 load-robusto      (de observer-impl / d82ed06)
  + aggregation F-9 from_file         (de aggregation-impl / 199e473)   ← UNIR com tweak F-10 de validation-2x
  + stats-engine F-9/F-11             (de stats-engine-impl / aaa84e5)
  + villain-intel F-6/F-5             (de villain-intel-impl / 7697eb2) ← reconciliar com 79402565f
  + counter_hypotheses F-7            (de f7-impl / 4e65ef2+d6c90da)    ← SUPERSEDE baseline F-5
```
Reconciliação é **por arquivo** (módulos sombra são autocontidos). Preferir **cherry-pick dos commits de fix** (diffs pequenos, preservam intenção) a troca bruta de blob. Onde dois fixes tocam o mesmo módulo (`showdown_aggregator.py`: F-9 × F-10; `villain_intel.py`: F-6 × baseline), resolver unindo as duas mudanças.

**Etapa B2 — pouso ADD-ONLY no base:** depois de A (ou em paralelo — B é ortogonal a A), copiar **somente o conjunto add-only** (§2) do tip consolidado para a árvore `5c43d7a` e commitar. Técnica: `git checkout <fase2-consolidado> -- <lista add-only>` (nunca `git merge` da linhagem). Verificação §5 passo 4 bloqueia qualquer toque nos 66 arquivos divergentes.

> **Sequência global recomendada:** Trilha A primeiro (produção crítica, linear), depois Trilha B (add-only, toca zero arquivo de produção integrada). Podem, se o Eduardo preferir, correr em paralelo — não interagem.

---

## 4. Mapa de conflitos esperados por arquivo

### 4.A — Trilha Operação + N4

| Arquivo | Branches | Risco | Observação |
|---------|----------|-------|------------|
| `grade_runner.py` | **O-3 + N4** | **MÉDIO** | Mesmo arquivo, **regiões de linha disjuntas**: O-3 **anexa** `_gnorm`/`match_grade_row`/`make_grade_resolver` em **@353+**; N4 altera **@72–335** (`run_tick`, `_default_count_tables`, `run_timechip_tick`, `_gate_open`, novo `_grind_should_stop`, `tick_from_path`, `watch_grade`). Conflito **nominal** — resolve por 3-way/`git apply -3`. Aplicar N4 **após** O-3. |
| `grind_planner.py` | N4 | BAIXO | Só N4; 2 hunks dentro de `class GrindPlanner`. Arquivo existe no base. |
| `suprema_agente.py` | O-3 | ~ZERO | Só O-3 (+27). |
| `iniciar_pppoker.py` | O-1 | ZERO | Só O-1 (+10). |
| `reentry_policy.py`, `session_config.py` | O-2 | ZERO | Só O-2. |
| `painel_cockpit.py` / `.html` / `test_painel_cockpit_server.py` | O-4 | ZERO | Só O-4. |
| `painel.py` | O-5 | ZERO | Só O-5 (+127). `painel.py` ≠ `painel_cockpit.py` (arquivos distintos). |
| SPEC/NOTA/DIFF `.md`/`.patch` de cada O | cada branch | ZERO | Nomes únicos datados; sem colisão. |

### 4.B — Trilha Fase 2 (conflito INTERNO — fan-out; blob hash por branch)

| Módulo | validation-2x | f7 | villain-intel | stats-engine | observer | aggregation | Canônico (proposto) |
|--------|---------------|-----|---------------|--------------|----------|-------------|---------------------|
| `observer_showdowns.py` | `13f5c00` | `13f5c00` | `13f5c00` | `13f5c00` | **`f593514` (F-9)** | `0cbdfcd` | **F-9 observer** (reconciliar) |
| `showdown_aggregator.py` | **`ef6c96a` (F-10)** | `623e511` | `623e511` | `623e511` | ausente | **`d974c0f` (F-9)** | **UNIR F-9 + F-10** |
| `villain_profile.py` | `3c43b91` | `3c43b91` | `3c43b91` | `3c43b91` | ausente | ausente | `3c43b91` (sem conflito) |
| `villain_stats_engine.py` | `fbb8501` | `fbb8501` | `fbb8501` | **`c62fc27` (F-9/F-11)** | ausente | ausente | **F-9/F-11 stats** |
| `villain_intel.py` | `7940256` | `7940256` | **`b3c09b9` (F-6/F-5)** | ausente | ausente | ausente | **reconciliar** (confirmar se `7940256` já cobre F-6) |
| `counter_hypotheses.py` | `c3e091d` (F-5) | **`b4ec8a5` (F-7)** | ausente | ausente | ausente | ausente | **F-7 `b4ec8a5`** (supersede F-5) |
| `pipeline_validator.py` | **`39e887f`** | ausente | ausente | ausente | ausente | ausente | `39e887f` (único) |

**Arquivos de MAIOR risco de conflito (ranking):**
1. **Os 66 arquivos compartilhados divergentes** (se alguém tentar merge de história) — `preflop_advisor.py`, `preflop_tree_book.py`, `protobuf_state.py`, `decision_contract.py`, `human_timing.py`, … — risco de **reversão dos Passos 1–5**. Mitigado por add-only.
2. **`showdown_aggregator.py`** — dois fixes concorrentes (F-9 em aggregation × F-10 em validation-2x) **no mesmo arquivo**, exige união manual.
3. **`observer_showdowns.py`** — 4 blobs distintos entre branches; F-9 (observer) precisa ser reafirmado sobre o consolidado.
4. **`grade_runner.py`** — O-3 × N4 (nominal, regiões disjuntas).
5. **`villain_intel.py`** — baseline (validation-2x/f7) × fix F-6/F-5 (villain-intel).
6. **`counter_hypotheses.py`** — F-5 × F-7 (resolução determinística: F-7 vence).

---

## 5. Protocolo de verificação por passo (O-6 relativo + byte-checks)

Aplicar **após CADA merge/patch** (Trilha A) e após B1 e B2 (Trilha B):

1. **Compilação:** `py_compile` de todos os arquivos `.py` tocados no passo. Falha ⇒ parar.
2. **O-6 relativo (suíte-alvo, não suíte inteira):** rodar **apenas** os `test_*` do(s) módulo(s) tocado(s) naquele passo (ex.: O-3 → `test_op_o3_bust_grade.py`; N4 → testes de `grade_runner`/`grind_planner`; Fase 2 2.6 → `test_pipeline_2x_validation.py` + `test_pipeline_validator_correcao_f9_f10.py`). `pytest-randomly` já ativo no base — **registrar a seed** da corrida.
3. **Byte-check de superfície:** `git diff --stat <base-do-passo>..HEAD` deve listar **exatamente** os arquivos previstos na §1/§4 — nenhum a mais. Arquivos que devem ficar **byte-idênticos** (produção não visada) confirmados por `git diff` vazio / comparação de hash de blob.
4. **Guardrail anti-reversão (Trilha B, obrigatório):** `git diff --name-only 5c43d7a..HEAD` **∩** {66 arquivos divergentes} **deve ser ∅**. Qualquer interseção = pouso contaminou produção ⇒ **reverter o passo**.
5. **Guarda de procedência (isolamento R3, já no base):** importadores pré-flop devem continuar fail-loud; a suíte de isolamento deve passar após a Trilha B (os módulos sombra adicionam `test_*` novos; confirmar que não reintroduzem sombra-Stable via `sys.path.insert`).
6. **Fechamento de trilha:** ao fim de A e de B, rodar a suíte relevante completa uma vez (regressão) e registrar contagem verde + seed.

> **O-6 relativo** = o alvo de teste é o delta do passo, não a bateria global; isso mantém o sinal atribuível ao merge específico e evita mascarar regressão sob ruído de outros módulos.

---

## 6. O que fica FORA do código desta consolidação

**6.A — Já integrado no base `5c43d7a` (NÃO re-mergear):** `next/passo5a-impl`, `next/passo5b-impl`, `next/passo5c-impl`, `next/rp01-passo2`, `next/isolamento-impl`, `next/op-n4-armacao` — todos confirmados **ancestrais** de `5c43d7a`. A linhagem pré-flop Passos 1–5 + endurecimento de isolamento (`62221e8`/`49498dc`/`2b41191`/`11258ec`) já está no base.

**6.B — Docs-only / spec-diff (produção byte-idêntica — NÃO entram como código):**
- `next/ep02-passo3-impl` (`a1d5c53`, Passo 3 — SÓ docs, produção byte-idêntica) e `next/ep03-passo4-impl` (`c29f335`, Passo 4 — docstring+caveat, produção byte-idêntica). **Não são ancestrais do base**, mas são docs — podem ser pousados **à parte como documentação**, fora da consolidação de código.
- Branches de especificação/parentes de spec: `next/passo5-spec`, `next/ep02-passo3`, `next/ep03-passo4`, `next/isolamento-testes-spec`, `next/spec1-arvores`, `next/benchmark-solver-spec`, `next/fase2-corpus-spec`, os parentes `next/op-*` (sem `-impl`), os parentes `next/fase2-correcao-*` (sem `-impl`), `next/fase2-f7-diff`, `next/op-n3-diff`, `next/op-n4-diff`.

**6.C — Investigação / proposta / análise (sem produção a pousar):** `next/fase2-f4-proveniencia`, `next/fase2-f8-proposta`, `next/op-g-a4-analise`, `fase2/invest-soma-zero-vs3bet`, demais `fase2/*` legadas (`counter-hypotheses`, `correcoes-sombra`, `opponent-intelligence`, `showdown-aggregation`, `stats-engine`, `villain-*`, `trilha*`, `stable-v2-reconstrucao`, `f3-isolamento`) — superadas pelas `*-impl`.

**6.D — Esta própria branch** `next/consolidacao-plano` (só este documento).

---

## 7. Riscos de maior gravidade e recomendações (decisão do Eduardo)

1. **[CRÍTICO] Nunca `git merge --allow-unrelated-histories` da Fase 2.** Reverteria Passos 1–5 em até 66 arquivos. Fase 2 **só** add-only (§2). — *decisão: ratificar a técnica add-only.*
2. **[ALTO] Fan-out interno da Fase 2 (§4.B):** validar **qual blob por módulo é canônico** antes de B1, em especial `showdown_aggregator.py` (unir F-9+F-10) e `villain_intel.py` (F-6 × baseline). — *decisão: Camille define o canônico por módulo.*
3. **[ALTO] F-7 — ratificação:** a memória registrava F-7 **parado** por decisão de design (critério differ em `counter_hypotheses:185`). O tip `next/fase2-f7-impl` (`3318f0c`) **já traz** `counter_hypotheses.py` = `b4ec8a5` implementado (decisões Camille: `criterion_text` + `HypothesisBook`). — *decisão: confirmar que F-7 está ratificado antes de pousar.*
4. **[MÉDIO] N4 sem produção aplicada:** `next/op-n4-impl` carrega **só** o `.patch` (grade_runner + grind_planner); a produção precisa ser aplicada no passo 6 da Trilha A, **re-targetada pós-O-3** (`git apply -3`). Regiões O-3/N4 são disjuntas, então deve aplicar com fuzz/3-way; **verificar `git apply --check` na worktree de integração** antes de commitar. — *decisão: autorizar aplicação do patch N4 no pouso.*
5. **[BAIXO] Docs dos Passos 3/4 (6.B):** decidir se os spec-diffs `ep02-passo3-impl`/`ep03-passo4-impl` entram como documentação nesta onda ou ficam para depois.

---

*Fim do plano. Execução pende de ordem explícita do Eduardo.*
