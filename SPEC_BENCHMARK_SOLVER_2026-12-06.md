# SPEC — Benchmark de QUALIDADE do cérebro vs solver de referência

**Data:** 2026-12-06
**Branch:** `next/benchmark-solver-spec` (base `5c43d7a`)
**Natureza:** SÓ DOCS. Nenhum arquivo de produção tocado — produção byte-idêntica.
**Status:** spec de ESCOPO. NÃO executa benchmark. Aguarda ordem do Eduardo para implementar.
**Item:** Operação da noite 21:00, Item 9 — "Solver benchmark: spec de escopo".

---

## 0. Objetivo e enquadramento

Medir, de forma reprodutível e offline, **quão bem o cérebro do Henrique joga** comparado
a um solver de referência, nos spots que já temos resolvidos. Não é auditar execução (OCR,
clique) nem backtest de resultado realizado (`hand_db` já faz o `delta_bb` realizado). É um
benchmark de **qualidade de DECISÃO** da política do cérebro contra o ótimo teórico.

A disciplina é a mesma do gate vigente: o solver é **oráculo de medição**, não de execução
(`execution_allowed=False` em todos os packs pós-flop). O benchmark **mede e expõe leaks**;
não altera nenhuma recomendação nem libera nada. É o degrau que já foi começado por
`postflop_homologation.py` e `homologate_srp.py` — esta spec o **generaliza e o estende a
uma métrica de EV**, onde houver EV disponível.

### 0.1 Achado central que condiciona TODO o resto (restrição dura)

Há dois regimes de dado solvido no repositório, e eles **não têm a mesma métrica possível**:

| Regime | Fonte | EV por ação? | Métrica possível HOJE |
|---|---|---|---|
| **Pré-flop** | `strategy_data/preflop_hrc/*.json`, `strategy_data/preflop_trees/*.json` | **SIM** | EV-loss por decisão (bb) + taxa de ação-ótima |
| **Pós-flop** | `strategy_data/postflop_solver/*` (btn_vs_bb_25/40/100, pr12, turn_pack, sb40) | **NÃO** (`grading='freq'`, `ev_available=false`) | Só concordância de ação (check-vs-aposta) |

Consequência: **a métrica de EV-loss pedida no Item 9 é computável HOJE só no pré-flop.**
No pós-flop, ou se aceita a métrica de concordância de ação (já parcialmente implementada),
ou é preciso **re-exportar os dumps do TexasSolver COM EV** (ver §4 e §5).

> **DECIDIDO (Eduardo, 2026-12-06 21:21) — D4.** A **v1 do benchmark** usa:
> **EV-loss onde é computável (PRÉ-FLOP)** e **concordância de ação no PÓS-FLOP**. O
> re-export dos dumps do TexasSolver COM EV (Camada C) fica como **mini-projeto futuro
> SEPARADO, FORA da v1**. Esta decisão fecha o único [DECISÃO] de escopo da métrica; as
> demais ([DECISÃO] D1/D2/D3/D5) seguem em aberto.

---

## 1. Spots a comparar

### 1.1 Inventário do que já existe resolvido (contagem real, auditada em `5c43d7a`)

**Pré-flop — EV disponível:**

- `strategy_data/preflop_hrc/nvt-preflop-hrc-20261114.json` — **3.047 nós**, cada nó é uma
  classe de spot × posição × bucket de stack × modo, com `freq[]` e `ev[]` por ação sobre as
  169 classes de mão (`evUnit` = `bb` em chip, `pct` em ICM). Distribuição:
  - `open_raise` 299, `vs_open` 1.332, `vs_3bet` 1.272, `sb_first_in` 40, `vs_limp` 40,
    `vs_iso` 39, `vs_limp_jam` 25.
  - Modos: `icm` 1.491, `pko_icm` 1.078, `chip_ev` 478. Todos `validated=false` (estudo).
- `strategy_data/preflop_trees/*.json` — **12 árvores CFR** internas (não TexasSolver),
  famílias `CO_vs_SB_3bet`, `SB_vs_CO_4bet`, `open_two_callers_BB`, `two_limps_BTN`, cada uma
  nos stacks 50/80/200bb. Carregam `action_values.hands[]` com **`ev_bb` e `frequency` por
  ação, por uma das 169 classes** (`units` = "original bb relative to folding here"). São a
  referência de EV mais limpa que temos (gap de convergência reportado por nó em `status.gaps`).

**Pós-flop — só frequência (sem EV):**

- `btn_vs_bb_25.json` — 100 flops; nó `agg` (c-bet do BTN pós-check do BB) **per-combo**:
  **51.560 combos**; `def` (resposta do BB) agregado: 400 nós. Só flop.
- `btn_vs_bb_40.json` — 100 flops; `agg` **60.583 combos**; `def` 200; **turn 4.783 nós**.
- `btn_vs_bb_100.json` — 55 flops; `agg` **34.843 combos**; `def` 110; turn 2.630.
- `as7d2c_pr12_flop_turn.json.gz` — 1 board (As7d2c + isomorfos), per-combo **flop+turn**:
  `node_counts` FLOP 10 / TURN 2.254. (Fonte: TexasSolver discounted-CFR, gap 0,046bb — o EV
  existia no SQLite de 2,38 GB, mas foi **descartado na destilação**.)
- `turn_pack_24boards.json.gz` — 24 boards, FLOP 48 / TURN 4.704 nós per-combo.
- `sb40_srp_shadow.json.gz` — 102 flops (família SB SRP).

Total de decisões pós-flop per-combo já disponíveis (só nós `agg` de c-bet SRP) ≈ **147 mil**.
Com turn, acima de 150 mil. É **censo**, não amostra, nos spots cobertos.

### 1.2 Spots VIVOS capturados (fonte de dump)

O pedido do Item 9 inclui "spots vivos capturados". Fontes reais no repositório:

- **`hand_recorder.py` → banco de mãos** — grava, por mão, posição/stack, ações de todos, o
  board por rua, e o **rastro de conselho do cérebro** (`recommended`/`source`/`ev`) + resultado
  (`delta_bb`, showdown). Chave `line_key` por `hero_pos`+linha. É a fonte canônica de "o que o
  cérebro de fato recomendou ao vivo". `hand_db.py` já agrega por adversário/linha/spot.
- **Capturas de rede Suprema** (`capturar_suprema_net.py`, `suprema_hand_builder.py`,
  `replay_suprema_raw.py`) e **dumps PPPoker** (`ppp_dump.py`, `pppoker_replay.py`) — reconstroem
  estado por mão a partir do protobuf/wss; servem para gerar spots reais com board e ações.
- `evidencias_fase1/` — hoje só regressão de leitura, não mãos solvidas. Não é fonte de spot vivo.

**Como os spots vivos entram no benchmark:** o cérebro recomenda ao vivo em MUITOS spots que o
solver NÃO cobre. O papel dos spots vivos aqui é de **amostragem de cobertura**: medir qual
fração dos spots realmente jogados cai dentro de um nó solvido (casável por
`solver_*_shadow.lookup`/`match_flop`). Para os que casam, roda-se a mesma métrica. Para os que
não casam, contabiliza-se como **buraco de cobertura** (não como erro). Isto responde "o
benchmark é representativo do que o Henrique joga de verdade?".

### 1.3 Proposta de conjunto de spots do benchmark

Três camadas, em ordem de prontidão. **A v1 do benchmark = Camada A + Camada B (D4)**; a
Camada C fica fora da v1.

- **Camada A (v1) — Pré-flop EV (PRONTA HOJE).** Todos os 3.047 nós HRC + 12 árvores CFR.
  Decisão = (nó × classe de mão com peso de range > 0). Para o relatório, agregar por
  spot/modo/stack.
- **Camada B (v1) — Pós-flop concordância (PRONTA HOJE, estende a homologação existente).**
  C-bet de flop per-combo dos packs SRP (25/40/100, sb40) + nós de turn (pr12, turn_pack).
  Censo dos ~150 mil combos. **É a métrica pós-flop oficial da v1** (D4).
- **Camada C (FORA da v1 — mini-projeto futuro separado) — Pós-flop EV.** Mesmos boards, mas
  com EV por ação re-exportado do TexasSolver, para trocar concordância por EV-loss. Bloqueada
  por re-export (ver §4/§5); só avança sob ordem específica à parte.

**Nº de spots propostos:** **~3.050 nós pré-flop com EV** (Camada A, significância por EV, imediata)
+ **~150 mil decisões pós-flop per-combo** (Camada B, censo de concordância, imediata). Camada C
reusa os mesmos boards pós-flop quando o re-export existir. Para a validação com spots VIVOS,
propõe-se um alvo de **≥ 2.000 mãos reais** de `hand_recorder` por plataforma como amostra de
cobertura ([DECISÃO] do tamanho — ver §3).

---

## 2. Métrica

Duas métricas, uma por regime de dado (D4, decidido): **EV-loss no pré-flop** (onde há EV) e
**concordância de ação no pós-flop** (§2.2). Ambas comparam **a recomendação do cérebro** (via o
MESMO entrypoint usado ao vivo: `PreflopAdvisor.advise(...)` → `recommended/mix/ev/ev_unit`;
`advise_postflop(...)` → `recommended`) contra a estratégia do solver no nó idêntico.

### 2.1 Métrica de EV-loss onde há EV — PRÉ-FLOP na v1 (pós-flop só após re-export, fora da v1)

**Unidade: EV-loss por decisão, em bb** (em ICM, em pontos de equidade `pct` — não misturar
unidades no agregado).

Para cada decisão (nó × mão), com os EVs do solver por ação `ev_solver[a]`:

```
a_cerebro   = ação recomendada pelo cérebro no nó
a_otima     = argmax_a ev_solver[a]
ev_loss     = ev_solver[a_otima] - ev_solver[a_cerebro]   (>= 0 por construção)
```

Agregados a reportar:
- **EV-loss médio por decisão** (bb), ponderado pelo peso de range da mão (combos impossíveis
  e peso 0 não entram). Escalar também para **bb/100 mãos** usando a frequência do spot
  (`spot_frequency.py` dá a massa por spot) — é o número que o Eduardo entende.
- **Taxa de ação-ótima** = fração de decisões com `ev_loss <= ε`. Proposta de `ε`:
  **ε = 0,02 bb** (coerente com o `target_gap=0.02` dos próprios solves CFR das árvores). Mix:
  uma ação dentro de ε da melhor conta como ótima (não penaliza o cérebro por escolher uma
  perna legítima de um nó misto). [DECISÃO] ratificar ε.
- **Cauda de leaks**: top-N decisões por `ev_loss`, agrupadas por categoria (spot, tier de mão,
  bucket de stack) — é o entregável acionável (onde corrigir a REGRA, não a mão).

### 2.2 Métrica do PÓS-FLOP na v1 — concordância de ação (DECIDIDA, D4)

Por decisão do Eduardo (D4, 21:21), **esta é a métrica oficial do pós-flop na v1** — não um
substituto provisório. É a métrica que `postflop_homologation.py`/`homologate_srp.py` já
computam; formalizá-la como a métrica oficial da Camada B:

- **Concordância check-vs-aposta** = fração de combos em que o lado grosso (coarse) do cérebro
  (`bet` se `recommended ∈ {bet,raise,all_in}`, senão `check`) bate com o do solver
  (`argmax(check, Σ apostas)`).
- **Concordância em nós DECISIVOS** = idem, restrito a nós onde o solver põe ≥ **80%** de um
  lado (`DECISIVE=0.80` já é a constante usada). É a métrica honesta: num nó misto 50/50 ambas
  as ações são certas, então divergência ali não é leak.
- **Nós mistos** reportados à parte (não contam como acerto nem erro).
- **Matriz de confusão** solver→cérebro + **leaks por direção** (passivo: cérebro dá check onde
  o solver aposta; agressivo: o inverso), tabulados por categoria de mão feita (`hand_strength`).

**Limite honesto da 2.2:** concordância de ação **não é** EV-loss. Dois erros de concordância
podem custar EV muito diferente. Por isso a 2.2 é um **piso de qualidade** (detecta leak
estrutural de linha). Na v1 isto é aceito como a métrica pós-flop (D4). Migrar o pós-flop para
a 2.1 (EV-loss) via Camada C é **trabalho futuro SEPARADO, fora da v1** (ver §4/§5).

### 2.3 Granularidade e justiça do casamento

- O casamento nó-a-nó usa a infra de isomorfismo já pronta (`_canon`, `match_flop`,
  `_flop_sigmas`) — nunca reinterpreta a mão.
- Cérebro e solver têm que ser consultados no **estado idêntico** (pote, stack efetivo, posição,
  to_call). A homologação já monta esse estado sintético determinístico; reusar.
- Vocabulário de size: o solver usa %, o cérebro usa o slider (1/3,1/2,2/3,allin). Para a 2.2
  basta o coarse check-vs-aposta (imune à tradução). Para uma eventual métrica de **size** (2.4
  abaixo), usar o bucket traduzido que `import_texas_srp._bucket` já define. [DECISÃO] se size
  entra no benchmark v1.

### 2.4 (Opcional v2) Divergência de frequência / exploitabilidade

Como métrica secundária teórica: distância L1 entre o vetor de frequência do cérebro e o do
solver por nó (quando o cérebro expõe `mix`), e/ou um proxy de exploitabilidade por MDF. Fora do
v1 — marcado como extensão.

---

## 3. Tamanho de amostra

**[DECISÃO] — não há base empírica no repositório para fixar um N de significância estatística**
(não existe estudo de variância de EV-loss por spot). O que se pode afirmar com rigor:

- **Camadas A e B são CENSO, não amostra.** Rodamos TODAS as decisões cobertas (3.047 nós ×
  classes no pré-flop; ~150 mil combos no pós-flop). Não há erro amostral sobre o conjunto
  coberto — a "significância" aqui é **cobertura**, não `n`. O relatório deve declarar a fração
  do espaço de jogo que os nós cobrem (via `spot_frequency`/`preflop_coverage.py`), não um
  intervalo de confiança.
- **A amostragem só aparece em dois lugares:**
  1. **Spots vivos** (cobertura real): é amostra do que o Henrique joga. Proposta de alvo
     **≥ 2.000 mãos/plataforma** para estabilizar a distribuição de spots por posição/stack
     — valor **[DECISÃO]**, por ser regra de bolso, não derivado de variância medida.
  2. **Turn pós-flop**, onde o nº de nós é grande: a homologação já amostra de forma
     determinística (`max_combos_per_node`, `seed`). Fixar a semente e reportar o `n` efetivo.
- **Recomendação de método para fixar N quando precisar** (fora v1): rodar a Camada A completa
  uma vez, medir o desvio-padrão do EV-loss por estrato (spot×stack), e dimensionar N por estrato
  para erro-padrão alvo (ex.: ± 0,01 bb). Até lá, censo + cobertura declarada é o caminho honesto.

---

## 4. Ferramenta candidata

**Candidata primária: TexasSolver (build de console local)** — já é a fonte dos packs pós-flop
(`import_texas_srp.py` lê os dumps JSON `set_pot/set_effective_stack/set_range_*`; o pacote
`turn_pack_24boards` declara `source="TexasSolver console build (local)"`; o pr12 é
TexasSolver discounted-CFR). Logo **não há novo fornecedor a integrar** — a toolchain existe.

**Para o pré-flop (Camadas A):** a referência é **interna** — o pack HRC
(`hrc_ingest.py`/`hrc_tree_ingest.py`) e o **solver CFR próprio** que gerou
`strategy_data/preflop_trees/*` (com `action_values.ev_bb`). Nenhuma ferramenta externa é
necessária para o pré-flop; o EV já está nos arquivos.

**O que PRECISA para habilitar a Camada C (pós-flop com EV) — FORA da v1 (D4), listado só
para quando o mini-projeto separado for autorizado:**
1. **Re-exportar os estudos TexasSolver preservando EV por ação.** Hoje o conversor
   (`import_texas_srp.py`) e as destilações jogam o EV fora (`ev_available=false`). É preciso um
   ramo de export que grave `ev[]` por ação ao lado de `freq[]`, no mesmo schema — **mudança de
   CÓDIGO, item à parte, fora desta spec**.
2. Opção mais barata: o SQLite original do PR#12 (2,38 GB, As7d2c) **ainda tem o EV**. Um
   extrator sob demanda desse SQLite dá a Camada C para 1 board **sem re-rodar o solver**.
3. Harness do benchmark propriamente dito: módulo novo tipo `benchmark_solver.py` reusando
   `postflop_homologation`/`homologate_srp` (concordância) e adicionando o laço de EV-loss para
   os packs que tiverem `ev_available=true`. **Mudança de código — não nesta spec.**

**Alternativas a TexasSolver:** não recomendadas para v1. Trocar de solver reintroduz o custo de
convergência/validação e perde a reprodutibilidade dos packs já aceitos. O CFR interno das
árvores cobre o pré-flop; TexasSolver cobre o pós-flop. Manter os dois.

---

## 5. Custo estimado (compute/tempo)

**Rodar o benchmark sobre o que já está solvido (Camadas A e B): BARATO.**
São lookups + chamadas ao advisor em memória, offline, estilo `python homologate_srp.py`. Ordem
de grandeza: **segundos a poucos minutos de CPU** para o censo pré-flop (3.047 nós) e para cada
pack pós-flop (dezenas de milhares de combos). Sem GPU, sem rede. Reprodutível por semente.
Zero custo de solver (nada é re-resolvido).

**Produzir a Camada C (re-export com EV): CARO e pontual.**
- Extrair EV do SQLite As7d2c existente (opção 2 do §4): **minutos**, 1 board, sem re-solve.
- Re-rodar TexasSolver com dump de EV para os ~24+ boards SRP: cada board é **minutos a horas**
  de CFR em CPU; o PR#12 de 1 board gerou **2,38 GB** de SQLite (do qual ~8,7 MB destilados). Para
  N boards, o custo de disco e tempo escala linear — é um **mini-projeto de compute**, não um
  passo do benchmark. Estimativa grosseira: **ordem de 1 dia-máquina** para um lote de ~24 boards
  de flop+turn, mais a destilação. River fica fora (343k nós / ~1,9 GB por board).

**Resumo de custo:**

| Entrega | Compute | Tempo | Pré-requisito |
|---|---|---|---|
| Camada A (pré-flop EV-loss) | CPU, trivial | segundos | nenhum (dado pronto) |
| Camada B (pós-flop concordância) | CPU, leve | seg–min | nenhum (estende homologação) |
| Camada C, 1 board (extrair SQLite) | CPU | minutos | achar o SQLite PR#12 |
| Camada C, lote ~24 boards (re-solve+EV) | CPU pesado | ~1 dia-máquina | ramo de export com EV |

---

## 6. Sequência recomendada (não executar — para a ordem do Eduardo)

**Escopo da v1 (D4): passos 1–3. O passo 4 fica FORA da v1.**

1. **Camada A (v1)** — benchmark de EV-loss pré-flop sobre HRC + árvores CFR (dado pronto; é o
   que dá o número de EV-loss pedido, hoje).
2. **Camada B (v1)** — formalizar a concordância pós-flop existente como métrica oficial,
   estendendo a todos os packs SRP (hoje a homologação cobre btn_vs_bb_25/40 e turn).
3. **Validação de cobertura (v1)** com spots vivos de `hand_recorder` (qual fração casa num nó
   solvido).
4. **Camada C (FORA da v1 — mini-projeto futuro separado)** — re-export com EV; só avança sob
   ordem específica à parte (mudança de código + compute ~1 dia-máquina).

---

## 7. Fontes auditadas (arquivos lidos para esta spec)

`import_texas_srp.py`, `solver_srp_shadow.py`, `solver_cbet_shadow.py`, `solver_pr12_shadow.py`,
`hrc_tree_ingest.py`, `postflop_homologation.py`, `homologate_srp.py`, `preflop_advisor.py`
(`advise`, l. 716), `hand_recorder.py`, `hand_db.py`; packs em `strategy_data/postflop_solver/`,
`strategy_data/preflop_hrc/`, `strategy_data/preflop_trees/` (contagens de nós/combos conferidas
em `5c43d7a`).

## 8. Decisões

**Decidida:**

- **D4 — DECIDIDO (Eduardo, 2026-12-06 21:21).** A v1 usa **EV-loss onde computável (pré-flop)
  + concordância de ação no pós-flop**. A Camada C (re-export pós-flop COM EV, ~1 dia-máquina +
  mudança de código) é **mini-projeto futuro SEPARADO, FORA da v1** (§0.1, §1.3, §2.2, §4, §5, §6).

**Ainda em aberto (marcadas [DECISÃO]):**

- **D1** — Tamanho de amostra para significância: sem base empírica; Camadas A/B são censo,
  spots vivos ≥ 2.000 mãos/plataforma é regra de bolso (§3).
- **D2** — Valor de `ε` da taxa de ação-ótima (proposto 0,02 bb, coerente com `target_gap`) (§2.1).
- **D3** — Se o benchmark v1 inclui métrica de **size** (não só check-vs-aposta) no pós-flop (§2.3).
- **D5** — Em ICM, EV-loss em `pct` de equidade é reportado separado do chip-EV em bb (não somar) (§2.1).
