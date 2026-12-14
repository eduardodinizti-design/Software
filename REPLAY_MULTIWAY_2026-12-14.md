# Laudo do Auditor de Replay — Potes Multiway (S1, 2026-12-14)

Auditoria OFFLINE / STANDALONE / SOMBRA do motor `multiway_policy.py`. **Impacto em decisão =
ZERO**: o auditor não toca o cérebro vivo nem arma nada; é pré-requisito de qualquer arme (lei
"nunca armar até green"). Branch `next/multiway-v1-1213`.

## Arquitetura: núcleo GENÉRICO + adapter (idêntico entre os 7)
O auditor nasce genérico: o **núcleo `replay_auditor.py` é CANÔNICO e byte-idêntico** entre as 7
famílias (copiado VERBATIM de `wt-squeeze-v3/replay_auditor.py` — `git hash-object` =
`e6be84516f4d98173741205131268377bca2b90f` nas duas branches; não modificado). Só o
**`replay_adapter_multiway.py`** é específico do multiway, expondo o contrato que o núcleo
consome: `NAME`, `ACTIONS`, `sampler`, `fidelity_cells()`, `convergence_nodes()`,
`ledger_entries()` (+ `structural_invariants()`). Testes: `test_replay_auditor.py` — **10 verdes**.

## (1) Fidelidade: SEM SOLVER → fidelidade = INVARIANTES ESTRUTURAIS
**O multiway NÃO tem solver.** O Guia Multiway é HEURÍSTICO (solves HU + ranges HRC + cap.18;
**não existe solver 3-way**). Logo **não há tabela de solver para comparar célula a célula**:
`fidelity_cells()` devolve **VAZIO** (`SOLVER_FIDELITY_APPLICABLE = False`) e o núcleo registra
`células conferidas = 0`. O **SUBSTITUTO declarado** da fidelidade são os **INVARIANTES
ESTRUTURAIS** (`structural_invariants()`), verificados por teste e que precisam ficar verdes:

| Invariante | Cobertura | Violações |
|---|---|---|
| **(A1) Monotonicidade dos splits de defesa** | **18** combinações classe×posição (6 classes × 3 posições) + **126** pares cruzados exaustivos (fraca/pior ≤ forte/melhor) + confirmação via `_defense_split` | **0** |
| **(A2) Faixas confirmadas do opener** | 3 texturas: alto/seco ∈ [40%,55%], médio ∈ [15%,30%], baixo ∈ [10%,25%] (homolog. Camille 13/12) | **0** |
| **(A3) Lei do blefe (§0)** | **245** pontos (folds×folds×size): `pure_bluff_viable == (produto_folds ≥ breakeven)`, `breakeven = s/(s+1)`, `joint_fold = produto`; + overlay de station mata o blefe puro (`station_kills_pure_bluff = True`) | **0** |

**Invariantes OK: SIM** (0 violações no total).

## (2) Convergência do amostrador — N + IC declarados
Frequência REALIZADA × política por NÓ (role × rua × classe × textura × everyone_checked),
deduplicado por distribuição. Critério binomial do núcleo: cada (nó × ação) passa se
`|realizada − p| ≤ z·√(p(1−p)/N)`; orçamento de falso-positivo por múltiplas comparações =
`ceil((1−IC)·células)`; ok se nº de outliers ≤ orçamento.

| Parâmetro (DECLARADO antes do resultado) | Valor |
|---|---|
| N por nó | 8.000 |
| Intervalo de confiança | **99%** (z = 2,576) |
| Semeadura | **RNG-mestre** (`CONVERGENCE_SEED = 20261214`) — ver nota de instrumento |
| Nós únicos (dedup) | 26 |
| Células (nós × ações) | 130 |
| **Pior \|realizada − política\|** | **0,00338** |
| Outliers (nomeados) | **0** |
| Orçamento de falso-positivo | **2** |
| OK (outliers ≤ orçamento) | **SIM** |

Nenhum outlier; a pior diferença (0,00338) fica bem dentro da meia-largura do IC 99% dos nós de
maior variância. A convergência agora é estável em volume (a N=50.000 o pior delta é 0,0034, 0
outliers) — não há mais o oscilar por N do aparelho antigo.

### Nota de conserto de instrumento (núcleo canônico, 14/12)
Encontrou-se um **bug de INSTRUMENTO** no auditor (não no motor): a convergência semeava os
sorteios com seeds SEQUENCIAIS `0..N-1`. O 1º sorteio de sementes consecutivas do Mersenne
Twister **não é uma amostra própria** (e não reflete a produção, que semeia por HASH do estado),
o que produzia outliers espúrios e oscilação por N. O núcleo canônico foi corrigido para usar um
**RNG-mestre** (`CONVERGENCE_SEED`) que gera seeds bem distribuídos. O **LIMIAR é o mesmo**
(N, IC 99%, orçamento de falso-positivo) — o conserto é só do aparelho de medição. Os números
acima já são com a nova semeadura. (Núcleo byte-idêntico recopiado: `hash-object` =
`e6be84516f4d98173741205131268377bca2b90f`.)

## (3) Ledger PENDENTE-S0 — reconstruível
Os efeitos de magnitude contínua estão NEUTRALIZADOS (efeito aplicado = 0, PENDENTE-S0); o
auditor coleta o que foi logado, estruturado para a S0 reconstruir as magnitudes:

| Entrada (kind) | applied | status |
|---|---|---|
| `maniac_value_defends_wider` | 0,0 | PENDENTE-S0 |
| `nit_sandwich_boost` | 0,0 | PENDENTE-S0 |
| `icm_ramp` | 0,0 | PENDENTE-S0 |

Total: **3 entradas**, todas com efeito **neutro (applied = 0)** e o número PRETENDIDO guardado
para a calibração. (Se não houvesse efeito neutro, o ledger seria `[]` declarado.)

## Conclusão
- **Fidelidade = invariantes estruturais** (sem solver 3-way): A1 (18 combinações / 126 pares),
  A2 (3 faixas), A3 (245 pontos) — **0 violações**.
- **Convergência** (semeadura por RNG-mestre, pós-conserto de instrumento): N=8.000, IC **99%**,
  26 nós / 130 células, pior delta **0,00338**, **0 outliers**, orçamento 2 → **OK**.
- **Ledger**: 3 efeitos NEUTROS (PENDENTE-S0) reconstruíveis.
- Núcleo byte-idêntico ao canônico; nada armado.

## Como reproduzir
```
cd C:\NVT_NEXT\wt-multiway-v1
python replay_adapter_multiway.py       # imprime invariantes + laudo do núcleo genérico
python -m pytest test_replay_auditor.py -q
```
