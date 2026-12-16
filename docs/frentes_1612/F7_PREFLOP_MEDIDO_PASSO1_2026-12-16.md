# F7 — PRÉ-FLOP MEDIDO · Passo 1 (MEDIÇÃO READ-ONLY)

**Frente:** F7 (Módulo 4) · **Worktree:** `_wt_f7` · branch `frente/f7-preflop-medido`
**Data:** 2026-12-16 · **Autoria:** Henrique (agente F7) · **Auditoria:** Camille · **Dono:** Eduardo
**Escopo (Regra 9):** medição/relatório do pré-flop a partir dos logs existentes. **Cerca:** NÃO toca
código de decisão (`preflop_advisor`, `decision_contract`, ranges, `suprema_agente`, `operar_mesa`). Só LÊ.

> **Este passo é SÓ medição.** Nenhuma estratégia, range ou código de decisão foi alterado. O entregável
> é este documento + o script de leitura `docs/frentes_1612/f7_medir_preflop.py` (abre JSONL, só lê).

---

## 0. Fontes e método

| Fonte | Linhas | Pré-flop | Período | Mesas | O que é |
|---|---|---|---|---|---|
| `decisoes_repo.jsonl` | 5257 | **3245** | 2026-11-13 → 12-16 | 87 | Histórico do shadow (todas as sessões, DRY+armado) |
| `decisoes_internal.jsonl` | 23 | **23** | 2026-12-15 | 1 | Sessão **ARMADA** 12-15 (mesa `…_51736688_1`) |
| `agente_armed.out` | — | 14 PRE / 20 CLIQUE | 2026-12-15 | 1 | stdout da sessão armada (mesa `…_51737450_15`) |
| `suprema_raw.jsonl` | 769 | — | 2026-12-15 | 1 | Frames crus de rede (game_info/gamestart); **sem** eixo de tag/stat |

Caminho das fontes: `docs/laudo_suprema_1512/evidence_fase5_2026-12-15/`.

**Taxonomia pré-flop.** Todo `spot` nomeado do shadow é pré-flop; `spot=None` é **pós-flop** (confirmado:
nenhuma linha `spot=None` tem `node_id` nem `stack_bb`). Os 83 "raises em `spot=None`" do histórico são
**apostas pós-flop** (c-bet/barrel) com `node_id=None` — achado de LOG pós-flop (outra frente), **fora do
escopo F7**. Aqui só se mede o conjunto pré-flop: `open_raise`, `open_shove`, `vs_open`, `vs_limp`,
`vs_3bet`, `threebet_cold`, `3bet_shove`, `vs_open_shove`, `call_off_vs_open_shove`, `call_off_vs_3bet_shove`.

Reproduzir:
```
python -I docs/frentes_1612/f7_medir_preflop.py docs/laudo_suprema_1512/evidence_fase5_2026-12-15/decisoes_repo.jsonl
python -I docs/frentes_1612/f7_medir_preflop.py docs/laudo_suprema_1512/evidence_fase5_2026-12-15/decisoes_internal.jsonl
```

> **CAVEAT DE AMOSTRA (ler antes de tudo).** O `decisoes_repo.jsonl` é SHADOW: a maioria das linhas é
> observação, não execução armada. Por isso `bot_action=None` no histórico **≠** congelamento ao vivo — na
> maior parte é "shadow não clicou porque não estava armado / não era frame de ação". A amostra **armada
> ao vivo** é pequena (23 + 14 decisões) mas **limpa**. Onde o número for frágil, está dito.

---

## 1. Abertura / limp / cold-call por POSIÇÃO (histórico, n=3245 pré-flop)

### 1a. FIRST-IN (RFI — spots `open_raise`+`open_shove`)
Ação por posição (abstenção = `bot_action=None`, dominante no shadow):

| pos | n | raise | all_in | fold | call/limp | abstém |
|---|---|---|---|---|---|---|
| UTG | 52 | 11 | 2 | 38 | 0 | 0 |
| UTG+1 | 332 | 47 | 8 | 175 | 0 | 102 |
| UTG+2 | 215 | 31 | 8 | 110 | 0 | 66 |
| LJ | 229 | 45 | 15 | 100 | 0 | 69 |
| HJ | 187 | 35 | 16 | 74 | 0 | 62 |
| CO | 214 | 48 | 15 | 71 | 7 | 73 |
| BTN | 255 | 39 | 13 | 43 | 10 | 150 |
| SB | 217 | 39 | 16 | 10 | 30 | 121 |
| BB | 116 | 19 | 1 | 6 | 2 | 71 |

**Leitura:** o formato RFI é coerente — UTG é o mais apertado (raise só 11/52, nenhum limp/abstenção), e a
abertura/agressão **cresce rumo ao botão** (CO/BTN com mais raises). SB concentra o `call/limp` (30 =
complete do SB). O ruído grande é a **abstenção** (coluna None), discutida no item 2.

### 1b. COLD-CALL / FLAT vs open (spot `vs_open`, n=922)

| pos | n | fold | call (flat) | raise (3bet) | all_in | abstém |
|---|---|---|---|---|---|---|
| UTG+1 | 33 | 6 | 5 | 0 | 0 | 22 |
| UTG+2 | 32 | 31 | 0 | 1 | 0 | 0 |
| LJ | 48 | 35 | 3 | 1 | 0 | 9 |
| HJ | 75 | 50 | 5 | 11 | 0 | 9 |
| CO | 132 | 68 | 7 | 12 | 1 | 44 |
| BTN | 184 | 74 | 12 | 15 | 1 | 82 |
| SB | 211 | 87 | 17 | 7 | 3 | 94 |
| BB | 200 | 42 | **69** | 20 | 1 | 63 |

**Leitura:** o **flat/cold-call vive no BB** (69 flats — ação de fechamento, preço do big blind), como manda
a teoria. Fora do BB o padrão é **"3bet ou fold"** (flats esparsos), consistente com o corpus MTT. O 3bet
(coluna raise) aparece concentrado em BB/BTN/CO/HJ.

### 1c. Limp
- Hero limpou (call-família em `open_*`): **49** vezes · GTO recomendou limp/call em `open_*`: **50** →
  o limp do hero é **raro e praticamente todo sancionado pelo GTO** (não há limp rebelde; respeita a
  LEI "sem limp solto", com complete de SB/BB).
- Spot `vs_limp`: **32** decisões (maioria check/abstém; 5 raise, 3 all_in).

### 1d. Distribuição por spot (histórico) — ação GTO vs executada
| spot | n | ações executadas |
|---|---|---|
| open_raise | 1494 | abstém 606 · raise 317 · fold 501 · all_in 7 · call 45 · check 18 |
| vs_open | 922 | fold 393 · abstém 330 · call 118 · raise 67 · all_in 6 · check 8 |
| open_shove | 344 | abstém 122 · fold 127 · all_in 89 · call 4 · raise 1 · check 1 |
| 3bet_shove | 223 | fold 122 · abstém 58 · all_in 41 · check 2 |
| vs_open_shove | 87 | fold 61 · abstém 15 · call 11 |
| vs_3bet | 59 | abstém 36 · call 11 · fold 9 · raise 2 · all_in 1 |
| call_off_vs_open_shove | 36 | abstém 21 · fold 9 · call 6 |
| threebet_cold | 34 | fold 19 · abstém 15 |
| vs_limp | 32 | abstém 13 · check 11 · all_in 3 · raise 5 |
| call_off_vs_3bet_shove | 14 | fold 6 · abstém 5 · call 3 |

---

## 2. Deep × Shallow — onde o pré-flop joga pior (histórico)

Verdito por faixa de stack (`fora%` = `fora_dos_trilhos`/n):

| faixa | n | fora | desvio_seg | segue_gto | segue_ref | sem_no | **fora%** |
|---|---|---|---|---|---|---|---|
| ≤10bb (shallow/jam) | 153 | 0 | 3 | 62 | 30 | 58 | **0.0%** |
| 10–20bb | 455 | 2 | 21 | 177 | 85 | 170 | **0.4%** |
| 20–30bb | 622 | 10 | 11 | 308 | 61 | 232 | **1.6%** |
| 30–40bb | 537 | 6 | 5 | 220 | 49 | 257 | **1.1%** |
| >40bb (deep) | 1477 | 19 | 75 | 182 | **655** | 546 | **1.3%** |

**Abstenção (`bot_action=None`) por faixa:**
≤10bb 37.9% · 10–20bb 33.8% · 20–30bb 37.3% · **30–40bb 47.9%** · >40bb 35.2%.

**Leitura (honesta sobre o SHADOW):**
- **Quando age, o pré-flop quase não erra**: `fora_dos_trilhos` é ≤1.6% em qualquer faixa (37 eventos em
  3245). O erro de **cometer ficha contra o range** é raro. O problema do pré-flop **não** é agressão errada.
- **Shallow (≤10bb) é o mais disciplinado ao agir**: 0% off-rails (zona de shove por Nash, nós duros).
- **Deep (>40bb) "joga pior" em dois sentidos**: (i) o **maior nº absoluto** de off-rails (19) e de
  desvios (75); (ii) **655 `segue_referencia`** — deep depende muito mais de **nó de referência/aproximação**
  (não-validado) do que de nó duro. É a faixa mais "mole" (menos LOCK), que casa com a nota de memória
  "RAISE frágil" e "cobertura pré-flop ~96%: resta squeeze deep".
- **30–40bb tem a maior abstenção (47.9%)** — a faixa onde mais frames ficaram sem ação logada.

### 2c. FOCO RAISE — o padrão de ABSTENÇÃO na agressão (histórico)
| GTO recomendou | n | executou a agressão | **abstém (None)** |
|---|---|---|---|
| RAISE (3bet/open) | 614 | raise 392 | **222 (36.2%)** |
| ALL_IN (shove) | 285 | all_in 147 | **138 (48.4%)** |

Este é o achado central do histórico: **em ~36% dos nós de raise e ~48% dos nós de shove recomendados, não
há ação executada registrada** — a assinatura da trava conhecida "raise abstém / coluna mNone" (memória
`nvt-suprema-raise-abstem-coluna-mnone-1211`, `nvt-suprema-duo-raise-visao-0412`) e da LEI "Henrique nunca
abstém". **Caveat forte:** no SHADOW, parte dessa abstenção é só "não estava armado". **A amostra armada
contradiz a abstenção** (item 2 abaixo) — por isso o teste decisivo é medir isto **armado**, não no shadow.

### Sessão ARMADA 12-15 (internal, n=23 + stdout 14/20) — contraste
- **Abstenção = 0%** em todas as faixas. `fora_dos_trilhos = 0`. Verdito: 12 `segue_gto` + 11 `segue_referencia`.
- `bot_action == gto_recommended` em 23/23 (fold 14, all_in 5, call 2, raise 2).
- stdout: 14 decisões PRE, **20 cliques, todos `clicked:True`** (CÉREBRO==PLANO sempre); raise e all_in
  **executados com clique** (ex.: `PLANO=raise 6000.0 [2X]` → `CLIQUE … 'action':'raise','clicked':True`).
- **Conclusão:** ao vivo e armado, nesta amostra o pré-flop **executa raise/shove sem congelar**. A amostra
  é pequena (n=23/14) — não prova ausência da trava, mas mostra que ela **não** apareceu aqui.

---

## 3. Exploração de tags/stats — o pré-flop usa a base de vilão?

**NÃO, não no dado medido.** Evidência:
- Campos do registro de decisão: `authority, bot_action, frame, gto_recommended, gto_status, hero_cards,
  node_id, position, result_state, spot, stack_bb, table, to_call_bb, ts, validated, verdict`.
  **Nenhum** campo de tag / stat / VPIP / PFR / perfil / read de vilão.
- `node_id` codifica `engine|fase|stack|spot|pos_hero|pos_vilão|extra` (formato pipe, 2941 linhas) ou
  `pack:spot:pos:…` (formato colon dos ranges transcritos reg_life/icm, 220 linhas). **Nenhum eixo de
  tag/stat** entra no roteamento do nó. Engines vistos: `chip_ev`, `pko`, `icm`, `pko_icm`,
  `reg_life_transcrito`, `reg_life_bounty` — todos GTO/ICM, nenhum exploratório por vilão.
- `suprema_raw.jsonl` **tem** uids/chips dos vilões nos frames (`seats`, `coins`, `chips`), ou seja a
  matéria-prima para stats existe no raw — mas **não é consumida** pela decisão pré-flop (não chega ao
  registro). Casa com a memória: tags/field_stats são **SHADOW/manual**, não ligados ao cérebro pré-flop.

**Resumo:** o pré-flop hoje é **GTO/ICM puro por posição×stack×spot**. Zero exploração de tag/stat no dado.

---

## 4. Eventos de anti-colisão (duo_avoid / anti-conflito)

**Zero no dado medido.**
- Nenhuma linha de decisão pré-flop com marca de anti-colisão (o registro não tem campo para isso).
- `grep` por `duo_avoid|duo_partner|anti.?colis|anti.?conflit|collision` em toda a pasta de evidência
  (`.out`/`.err`/`.jsonl`/`.md`): **0 ocorrências**.
- Coerente com a sessão medida ser **mono-mesa** (duo/anti-conflito é máquina multi-conta, SHADOW — ver
  memória `nvt-anticonflito-duo-sem-colusao-0312`). Não há evidência de anti-colisão para medir nesta amostra.

---

## 5. Estado do pré-flop (consolidado, com números reais)

1. **Forma correta.** RFI aperta em UTG e abre rumo ao BTN; flat/cold-call concentrado no BB (69); limp
   raro e sancionado pelo GTO (49 vs 50 recomendados). Nada de limp/flat rebelde. ✅
2. **Agressão quase nunca sai dos trilhos.** `fora_dos_trilhos` ≤1.6% em qualquer faixa (37/3245). Cometer
   ficha errado **não** é o leak. ✅
3. **O risco é ABSTENÇÃO na agressão** (histórico shadow): 36% dos raises e 48% dos shoves recomendados sem
   ação logada — assinatura da trava "raise/mNone". ⚠️ **Mas a amostra ARMADA (n=23/14) mostra 0%
   abstenção e 100% de clique** → grande parte da abstenção histórica é artefato de shadow/DRY, não freeze
   vivo. **Não dá para concluir a magnitude ao vivo com este dado.**
4. **Deep (>40bb) é a faixa mais frágil**: mais off-rails em absoluto (19), muito mais `segue_referencia`
   (655 = depende de nó de referência, não validado). Shallow (≤10bb) é o mais sólido (0% off-rails). ⚠️
5. **Sem exploração de vilão.** Pré-flop é GTO/ICM puro; tags/stats não chegam à decisão (raw tem a matéria-
   prima, a decisão não consome). ℹ️
6. **Sem anti-colisão** no dado (sessão mono-mesa). ℹ️

**Lacunas de dados (honestidade):**
- A instrumentação **não grava o size do raise em bb** no `decisoes.jsonl` (só no stdout: `PLANO=raise
  6000.0 [2X]`). Sem isso não dá para medir "size decidido × aplicado" a partir do JSONL. (É exatamente o
  que o Passo B de outra frente adiciona — F7 só registra a lacuna.)
- Amostra **armada** minúscula (23 + 14 decisões, 2 mesas, 1 dia). Conclusão sobre abstenção ao vivo exige
  uma sessão armada maior.
- `bot_action=None` no shadow é ambíguo (não-armado vs. freeze) — o número de abstenção histórico é teto,
  não piso de freeze vivo.
- Anti-colisão e tags não têm **nenhum** campo no log → não mensuráveis sem instrumentação nova (fora deste passo).

---

## 6. Modelo de EVOLUÇÃO POR SESSÃO (spec — NÃO implementação)

O que o painel deveria mostrar **a cada sessão** do pré-flop, derivável do que já existe hoje (shadow +
stdout) mais o size (quando a instrumentação gravar). Tudo read-only, sem tocar decisão.

### 6.1. Cabeçalho da sessão
- Data/hora, nº de mesas, nº de mãos pré-flop, engines usados (chip_ev/pko/icm/…), fase (mid/bubble/ft).
- **Modo**: DRY/shadow vs ARMADO (crucial — separa abstenção-artefato de freeze real; nunca misturar as duas).

### 6.2. Métricas por sessão (e agregadas dia/semana/mês)
| Métrica | Fonte | Para quê |
|---|---|---|
| RFI% por posição | spots `open_*` | drift de abertura (apertou/afrouxou) |
| 3bet% / flat% / fold-to-open por posição | `vs_open` | agressividade de defesa |
| **Taxa de abstenção em nó de agressão** (armado) | 2c | **sinal nº 1** da trava raise/shove |
| `fora_dos_trilhos`% por faixa de stack | verdict×stack | onde comete ficha errado |
| `segue_referencia`% deep | verdict×stack>40 | dependência de nó não-validado (fragilidade deep) |
| **Size do raise: decidido × aplicado (bb)** | *(requer Passo B)* | fidelidade de execução |
| Cliques: clicked%/razão | stdout CLIQUE | saúde da execução viva |

### 6.3. "Lições aprendidas" (texto por sessão)
- Top-3 spots com maior divergência GTO×executado.
- Mãos marcadas `fora_dos_trilhos` (link para a rota da mão — integra com o tracker F2).
- Abstenções em nó armado (se houver) com frame/mesa — candidatas a investigação.
- Comparativo vs. sessão anterior (RFI%, 3bet%, abstenção%) — seta ↑/↓.

### 6.4. Regras do modelo
- **Só agrega sessões do MESMO modo** (nunca somar shadow com armado na taxa de abstenção).
- Amostra pequena é rotulada "n baixo — indicativo" (abaixo de ~50 decisões no spot).
- Painel é **display/medição**; evoluir range/estratégia é passo separado, §6 + palavra do Eduardo.

---

## 7. Cerca e conformidade
- **Read-only cumprido**: nenhum arquivo de decisão tocado. Único artefato novo executável:
  `docs/frentes_1612/f7_medir_preflop.py` — abre JSONL e imprime; não importa `preflop_advisor` nem nada do
  cérebro; roda com `python -I`.
- **Regra 9**: superfície = medição/relatório do pré-flop; dono único F7; worktree própria `_wt_f7`.
- Próximo passo (fora deste): sessão armada maior para medir abstenção ao vivo + size numérico do raise
  (depende do Passo B de instrumentação de outra frente).
