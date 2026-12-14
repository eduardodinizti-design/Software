# Laudo do Auditor de Replay — Potes Multiway (S1, 2026-12-14)

Auditoria OFFLINE / STANDALONE / SOMBRA do motor `multiway_policy.py`. **Impacto em decisão =
ZERO**: o auditor não toca o cérebro vivo nem arma nada; é pré-requisito de qualquer arme (lei
"nunca armar até green"). Arquivos: `replay_auditor.py` + `test_replay_auditor.py`
(8 testes verdes). Branch `next/multiway-v1-1213`.

## Fidelidade: SEM SOLVER → fidelidade = INVARIANTES ESTRUTURAIS
**O multiway NÃO tem solver.** O Guia Multiway NVT é HEURÍSTICO — construído dos solves HU +
ranges HRC + cap.18; **não existe solver 3-way**. Logo **NÃO há tabela de solver para comparar
célula a célula, e a fidelidade de solver NÃO SE APLICA** (`replay_auditor.SOLVER_FIDELITY_APPLICABLE
= False`). Isso difere por desenho do auditor de squeeze (que faz prova dupla spec × extração do
PDF): lá existe solver pré-flop; aqui a proveniência é heurística/construção.

Em lugar da fidelidade de solver, a via (A) verifica os **INVARIANTES ESTRUTURAIS** do motor
sobre o corpus heurístico — o que o motor TEM de respeitar independentemente de qualquer número
publicado.

## (A) Invariantes estruturais — resultado
| Invariante | Cobertura | Violações |
|---|---|---|
| **(A1) Monotonicidade dos splits de defesa** | **18** combinações classe×posição (6 classes × 3 posições), **126** pares cruzados exaustivos (fraca/pior ≤ forte/melhor) + confirmação via `_defense_split` por posição | **0** |
| **(A2) Faixas confirmadas do opener** | 3 texturas: alto/seco ∈ [40%,55%], médio ∈ [15%,30%], baixo ∈ [10%,25%] (homolog. Camille 13/12) | **0** |
| **(A3) Lei do blefe (§0)** | **245** pontos (folds×folds×size); `pure_bluff_viable == (produto_folds ≥ breakeven)`, `breakeven = s/(s+1)`, `joint_fold = produto`; + overlay de station mata o blefe puro | **0** |

- **(A1)** `continuation_freq(classe, posição)` é produto de dois fatores estritamente ordenados
  (`_CONT_CEIL` crescente em força; `_POS_CONT` crescente meio<oop<ip) → monotônico por
  construção. O auditor confirma exaustivamente: nenhuma classe mais fraca / posição pior
  continua (não folda) mais que uma mais forte / melhor, nas 18 combinações e nos 126 pares.
- **(A2)** As faixas confirmadas estão dentro do intervalo (ponto médio de cada faixa).
- **(A3)** A lei do fold conjunto é consistente em 245 pontos e o overlay determinístico de
  station zera a agressão de blefe puro (`station_kills_pure_bluff = True`).

**Invariantes OK: SIM.**

## (B) Convergência do amostrador — por nó/papel
Frequência REALIZADA × frequência da POLÍTICA, por NÓ (role × rua × classe × textura ×
everyone_checked), deduplicado por distribuição resultante.

| Parâmetro | Valor |
|---|---|
| N por nó (laudo) | 30.000 |
| Tolerância | 0,02 |
| Nós únicos auditados | **26** (após dedup) |
| **Pior \|realizada − política\|** | **0,0082** |
| Todos dentro da tolerância | **SIM** |

A pior diferença (0,0082) fica bem abaixo da tolerância de 0,02 — o amostrador determinístico por
semente converge para a política em todos os nós.

## Conclusão
- Fidelidade de **solver NÃO SE APLICA** (proveniência heurística; sem solver 3-way) → fidelidade
  = **invariantes estruturais**, todos **OK** (A1 18 combinações / 126 pares, A2 3 faixas, A3 245
  pontos; 0 violações no total).
- Convergência do amostrador: **26 nós**, pior delta **0,0082** < 0,02.
- Nada armado. Próximos passos (fora deste laudo): S0 homologa os números das 3 magnitudes
  contínuas hoje NEUTRAS+logadas; integração no advisor em sombra (sidecar de log) sem tocar a
  decisão viva.

## Como reproduzir
```
cd C:\NVT_NEXT\wt-multiway-v1
python replay_auditor.py            # imprime o laudo
python -m pytest test_replay_auditor.py -q
```
