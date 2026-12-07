# AUDITORIA P0-DADO — Inconsistência freq × EV nos packs de range (2026-12-06)

Frente **P0-dado** (autorizada pelo Eduardo). Branch `next/p0-dado-freqev`, worktree `C:/NVT_NEXT/wt-p0dado`.

## 0. TL;DR

- **Defeito provado:** nós do pack HRC com **frequência que contradiz o próprio EV do nó** — a `freq`
  recomenda `fold` (argmax de frequência) numa mão cujo EV de uma ação não-fold é fortemente positivo.
  Caso-âncora: `AA` em `vs_3bet` @ 100bb com `fold` como ação de maior frequência enquanto `call`/`all_in`
  valem **+32…+38bb**. O Henrique **foldava AA**.
- **Natureza:** a `freq` é o sinal corrompido; o `EV` é íntegro. Em vários nós a `freq` é um **slab
  degenerado "fold=1.0 para TODAS as 169 mãos"** (ex.: `hrc_chip_12:open_raise:SB` folda AA..72o a 100%),
  e em outros é um **mix com massa de fold catastrófica** (ex.: `AA` com `call 0.37 / fold 0.63`).
- **Conserto = QUARENTENA (não inventar freq):** marcamos a célula (nó, mão) corrompida via o campo
  `outOfRange` que o advisor JÁ consome. `advise()` passa a devolver `OUT_OF_RANGE` naquela célula →
  cai no fluxo fail-safe EXISTENTE (`ZERO_SUM_IN_EXISTING_NODE` / call-off por equity / fallback "nunca
  abstém") → **nunca folda AA**. NÃO trocamos nenhuma frequência (re-solver é Fase 7).
- **Escopo quarentenado:** **339 células** em **125 nós**, **classe INEQUÍVOCA**. Produção byte-idêntica
  fora os campos `outOfRange` adicionados (verificado: remover `outOfRange` reproduz os bytes originais).
- **Deixado para o Eduardo / Fase 7 (AMBÍGUO):** **460 células** (folds de QQ/AKs/JJ/AKo sob ICM e folds
  marginais de abertura em chip-EV logo abaixo do limiar) — NÃO mexemos (viraria julgamento).
- **Aceite (benchmark v1):** `vs_3bet` (bb) perda média combo-ponderada **0,0463 → 0,0010 (−46×)**;
  perda global bb **0,02458 → 0,00416 (−5,9×)**; pior perda bb **37,9bb → 2,0bb**; pior perda pct
  **4,73 → 2,48**. **AA e KK deixam de aparecer foldados em QUALQUER nó** (0 ocorrências).

## 1. Fonte e estrutura

- Pack único com `freq`+`ev`: `strategy_data/preflop_hrc/nvt-preflop-hrc-20261114.json` (3047 nós).
  - `hands`: 169 classes (índice `AA`=0). Cada nó tem `freq{ação:[169]}`, `ev{ação:[169]}`, `actions`,
    `evUnit` (`bb` em `chip_ev`=478 nós; `pct` em `icm`/`pko_icm`=2569 nós), `context{mode,stage,players,stack}`.
  - Convenção verificada: **`ev['fold']` = 0,0 em TODOS os nós** (fold é a baseline; EV das demais ações é
    relativo a foldar). Logo, "mão com ação não-fold de EV>0 mas foldada" = perda = o próprio EV da melhor ação.
  - Todos os nós têm `validated=False` (nós de referência exploratória; o caminho `preflop_study.py` que
    exige `validated=True` nem os usa — quem os consome é `preflop_advisor.advise()`).
- Outros packs com `freq`+`ev` (`postflop_solver/*`, `preflop_trees/*`) **não** têm o defeito freq×EV
  catastrófico aqui tratado (consumidos por outra via, `_tree_consult`/pós-flop sem EV de fold-baseline) e
  ficam **fora do escopo P0-dado**; não foram alterados.

## 2. Mecanismo de QUARENTENA (lido no código, não inventado)

`preflop_advisor.py::advise()` (linhas 850-864):

```python
if i in (node.get('outOfRange') or []):
    return dict(base, status='OUT_OF_RANGE')          # <-- quarentena da célula
...
if not mix:                                            # mesma porta do soma-0/truncado (R-P0-1)
    return dict(base, status='OUT_OF_RANGE')
```

`advise_from_reading()` (R-P0-1 §5) converte `OUT_OF_RANGE` em `vs_3bet`/`vs_open_shove` para
`ABSTAIN('ZERO_SUM_IN_EXISTING_NODE')`, que atravessa o dispatch e aciona **call-off por equity** /
**`_never_abstain_fallback`** (recomenda flat/call para premium pela teoria mais próxima). Nunca foldar AA.

**Portanto a quarentena = acrescentar o índice `i` da mão corrompida à lista `node['outOfRange']`.**
É o MESMO contrato fail-safe do `ZERO_SUM_IN_EXISTING_NODE`/`OUT_OF_RANGE` já existente. Nenhuma `freq`
é alterada; o advisor simplesmente deixa de agir sobre a célula corrompida.

Verificação direta pós-conserto (`advise()`):

| Consulta | Antes | Depois |
|---|---|---|
| AA `vs_3bet` 100bb chip_ev (CO vs BTN) | ADVICE rec=**fold** | **OUT_OF_RANGE** |
| AA `vs_3bet` 100bb pko_icm | ADVICE rec=**fold** | **ABSTAIN** (fail-safe) |
| KK `vs_3bet` 100bb chip_ev | ADVICE rec=**fold** | **OUT_OF_RANGE** |
| AA `open_raise` SB 35bb icm (bucketizado p/ `iguais_icm_30`) | ADVICE rec=**fold** | **OUT_OF_RANGE** |
| 72o `vs_3bet` 100bb (controle: fold LEGÍTIMO) | ADVICE rec=fold | **ADVICE rec=fold** (preservado) |

## 3. Critério EXATO de classificação

Para cada nó e cada mão `i` com massa (`sum(freq)>0`): `rec = argmax(freq)`, `best = argmax(ev)`,
`sev = ev[best] − ev[rec]`. Só interessa a corrupção **que faz o cérebro foldar** uma mão lucrativa, i.e.
`rec == 'fold'` **e** `best != 'fold'` (existe ação não-fold com EV>0). `sev` = EV jogado fora ao foldar.

**Fundamento (teoria de solver, não estratégia inventada):** num equilíbrio, `fold` só carrega frequência
em **indiferença** (EV de fold = EV da melhor ação). Como aqui `ev['fold']=0`, qualquer massa de fold
**que seja a maioria** numa mão cuja melhor ação tem EV ≫ 0 é **contraditória com o próprio nó** — é dado
corrompido, não um mix legítimo. O limiar `sev` separa contradição inequívoca de ruído/indiferença.

### QUARENTENA (CORRUPÇÃO INEQUÍVOCA) — marca `outOfRange`

Uma célula é quarentenada se `rec=='fold'`, `best!='fold'` e UMA das regras:

1. **Mãos que NENHUMA teoria folda (`AA`, `KK`), em QUALQUER modo:** `sev ≥ 0,10` (acima do ruído de
   solver ~0,02). Foldar AA/KK pré-flop como ação de maior frequência nunca é equilíbrio, em chip-EV ou ICM,
   em 8-100bb 9-max. Independe da unidade (o piso 0,10 cobre a compressão de EV do ICM em `pct`).
2. **`chip_ev` (unidade `bb`, SEM ICM), demais mãos:** `sev ≥ 2,0 bb`. Sem prêmio de risco, foldar 100%
   (ou majoritário) uma mão que vale ≥2bb é auto-contraditório. (2bb ≫ gap de solver ~0,02-0,05bb.)

### FLAG (AMBÍGUO → Eduardo / Fase 7) — NÃO mexido

`rec=='fold'`, `best!='fold'`, `sev ≥ 0,5`, e NÃO quarentenado:
- **ICM/PKO-ICM, mãos ≠ AA/KK** (QQ, AKs, JJ, AKo, AQs, TT, …): sob risk premium foldar essas PODE ser
  legítimo → é julgamento, não corrupção clara. **Não tocar.**
- **`chip_ev` demais mãos com 0,5 ≤ sev < 2,0 bb**: folds marginais de abertura / de defesa vs 3bet num
  contínuo; perto do limiar vira julgamento. **Não tocar.**

### LEGÍTIMO (deixado como está)
- Todo `argmax(freq) ≠ fold` (mix/empate de ações de valor — p.ex. `AKo all_in vs call` com sev≤0,002).
- `rec=='fold'` com `sev < 0,5` (chip_ev) ou `< 0,10` (AA/KK) = folds tight / indiferença / ruído.

## 4. Resultado da classificação

Universo de mismatches freq×EV: **20.586**. Destes, **9.062** têm `argmax(freq)=fold` + ação não-fold EV>0
(os únicos que fazem o cérebro foldar lucro). Particionados:

| Classe | Células | O que é |
|---|---:|---|
| **QUARENTENADO (inequívoco)** | **339** (em **125 nós**) | corrupção clara; `outOfRange` aplicado |
| **FLAG (ambíguo → Eduardo/Fase 7)** | **460** | julgamento; NÃO mexido |
| **LEGÍTIMO (folds tight/indiferença, sev<piso)** | 8.263 | deixado |
| (demais 11.524 mismatches = `argmax≠fold`, mixes/empates) | 11.524 | legítimo por definição |

### 4.1 QUARENTENA — detalhe por (modo, spot, stack)

```
chip_ev  vs_3bet    stk100  n= 97  sev[2,11 .. 37,92]  AA33 KK29 AKs14 AKo10 JJ5 QQ5 AQo1
chip_ev  open_raise stk8    n=  9  sev[2,05 ..  5,10]  AA KK QQ JJ TT 99 88 77 55  (slab SB fold=1.0)
chip_ev  open_raise stk10   n= 18  sev[2,07 ..  5,87]  pares+Ax/Kx suited premium
chip_ev  open_raise stk12   n= 27  sev[2,04 ..  6,60]  idem (nó fold=1.0 de AA..72o)
chip_ev  open_raise stk15   n= 10  sev[2,24 ..  5,32]
chip_ev  open_raise stk20   n= 13  sev[2,07 ..  4,00]
chip_ev  open_raise stk25   n= 10  sev[2,05 ..  3,89]
chip_ev  open_raise stk30   n=  7  sev[2,11 ..  3,75]
chip_ev  open_raise stk40   n=  7  sev[2,10 ..  3,47]
chip_ev  open_raise stk100  n=  9  sev[2,14 ..  9,46]
pko_icm  vs_3bet    stk100  n=105  sev[0,70 ..  4,73]  AA54 KK51   (regra 1: só AA/KK)
pko_icm  open_raise stk15/25/100   n=  7  sev[0,79 ..  1,15]  AA/KK
icm      open_raise stk15..40      n= 20  sev[0,45 ..  0,98]  AA/KK  (regra 1)
```
Total: chip_ev 207, pko_icm 112, icm 20. Pure-fold (freq≥0,99) 160 / mix-fold 149.

### 4.2 FLAG (ambíguo, para decisão do Eduardo) — por (modo, spot)

```
pko_icm  vs_3bet     n= 68  sev[0,53 .. 2,48]  AKs31 QQ18 AKo11 JJ7 AQs1      <- top: QQ/AKs vs 3bet 100bb ICM
pko_icm  open_raise  n= 73  sev[0,52 .. 2,01]  JJ11 AQs7 QQ6 AKs6 TT5 ...
icm      open_raise  n= 19  sev[0,50 .. 0,91]  QQ7 AKs4 TT3 AQs3 ...
chip_ev  open_raise  n=285  sev[0,50 .. 2,00]  mãos marginais (J7s,97s,K6s,Q8s,T9o,...) logo abaixo de 2bb
chip_ev  vs_3bet     n= 15  sev[0,51 .. 1,97]  AJs6 ATs3 JJ1 KTs1 AQo1 A4s1 A3s1 K9s1
```
Itens mais "caros" do flag (candidatos nº1 à decisão/re-solve): **QQ `vs_3bet` 100bb pko (sev 2,48)**,
**JJ `vs_3bet` 100bb chip_ev (sev 1,97)**, **QQ/JJ `open_raise` 25bb pko (sev ~2,0-2,2)**,
**AKs `vs_3bet` 100bb pko (sev ~2,0)**.

## 5. Aceite — Benchmark v1 (`benchmark_solver.py` de `next/benchmark-v1-impl` @ `37403d9`)

Rodado OFFLINE em scratch sobre o pack ORIGINAL (`sha aaa1d152…`) e o CONSERTADO (`sha d6fe25a6…`),
`--no-postflop`. Métrica = EV-loss combo-ponderada por (spot, unidade) = `ev_solver[ótima] − ev_solver[rec_cérebro]`
(o benchmark PULA células `outOfRange`, então a quarentena remove a perda catastrófica da métrica, e o
cérebro passa a não comprometer fold nelas).

| spot | unidade | perda média ANTES | perda média DEPOIS | opt-rate ANTES→DEPOIS |
|---|---|---:|---:|---|
| **vs_3bet** | bb | **0,0463** | **0,0010** | 0,9877 → 0,9903 |
| vs_3bet | pct | 0,0033 | 0,0019 | 0,9849 → 0,9854 |
| open_raise | bb | 0,0659 | 0,0347 | 0,9238 → 0,9328 |
| open_raise | pct | 0,0105 | 0,0098 | 0,9357 → 0,9364 |

- **Global combo-ponderado:** bb **0,02458 → 0,00416 (−83%, ×5,9)**; pct **0,00292 → 0,00225**.
- **Pior perda (bb):** `AA vs_3bet fold 37,92bb` → `QJs open_raise fold 2,00bb` (item FLAG).
- **Pior perda (pct):** `AA vs_3bet fold 4,73` → `QQ vs_3bet fold 2,48` (item FLAG, deixado p/ Eduardo).
- **AA foldado em QUALQUER nó: eliminado (0). KK foldado: eliminado (0).**
- As perdas residuais (todas ≤ ~2bb / ~2,5pct) são EXATAMENTE a classe FLAG (§4.2), consciente e
  conservadoramente deixada para decisão/Fase 7.

## 6. O que fica para RE-SOLVE (Fase 7, precisa de solver)

A quarentena **não produz a freq correta** — apenas impede o cérebro de agir sobre a freq corrompida.
Para restaurar a jogabilidade dessas células (em vez de cair no fallback/abstenção) é preciso **re-solver**:

1. **339 células quarentenadas** — re-solver para obter a freq correta (ação de valor para AA/KK/premium).
2. **460 células FLAG** — decisão do Eduardo: (a) ICM QQ/AKs/JJ/AKo vs 3bet / abertura 100bb-25bb —
   confirmar se é fold ICM legítimo ou corrupção; (b) chip_ev marginal de abertura 0,5-2bb.
3. **Causa-raiz do pipeline HRC:** nós inteiros com `freq` = slab degenerado `fold=1.0` (ex.
   `hrc_chip_12:open_raise:SB`) e mix-fold invertido em `vs_3bet@100bb` sugerem bug de ingestão/alinhamento
   de linhas na geração do pack (o `EV` ficou íntegro). Corrigir na origem elimina a necessidade da quarentena.
