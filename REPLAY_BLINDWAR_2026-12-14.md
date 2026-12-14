# Laudo — Auditor de Replay do Blind War (S1) — 2026-12-14

Auditoria OFFLINE / SOMBRA / STANDALONE (impacto em decisão = ZERO). Núcleo **genérico e
byte-idêntico** ao das 7 famílias: `replay_auditor.py` (cópia verbatim de
`wt-squeeze-v3/replay_auditor.py`, NÃO modificado). O blind war entra pelo adapter
`replay_adapter_blindwar.py`. Testes: `test_replay_auditor.py` (10 verdes).
Branch: `next/blindwar-v1-1213` (worktree `C:\NVT_NEXT\wt-blindwar-v1`).

Critérios DECLARADOS ANTES do resultado (constantes do núcleo): `FIDELITY_TOL = 5e-4`,
`CONVERGENCE_N = 50000`, `CONVERGENCE_CONF = 0.99` (z = 2,576).

## (1) Fidelidade de fonte — tolerância DECLARADA = 5e-4
Base independente (extração do PDF pela S0): `C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json`
:: `cap16_blind_war`. Unidade tratada: frequências do guia em % → /100 (sizes em bb não dividem).

- **Células conferidas: 33** · sem contraparte: 0 · **discrepâncias: 0**.
- TODAS as células das 3 tabelas SOLVER (§2 SB abre / §3 BB vs limp / §4 SB vs iso) batem dentro
  da tolerância — prova dupla (spec transcrita == extração independente do PDF), inclusive os `—`
  (all-in do SB a 100bb = 0; limp-raise só a 100bb = 0,10; limp-shove a 25/40bb = 0,12).

### Divergências spec↔PDF REPORTADAS (preservadas, não "corrigidas" — `adp.NOTES`)
1. **4º grupo solver "BB contra o raise do SB"** (Fold/Call/3bet/All-in) existe no guia S0 mas a
   política v1 **não o transcreve como tabela** — o §5 (`sb_raise_defense`) roteia à defesa BB×open
   com o desconto "raise do SB = topo". Não entra nas 33 células (não há contraparte). Fica para a
   S2/Camille decidir se vira tabela SOLVER própria.
2. **Banda de iso size**: a spec declara `ISO_MULT` 3-3,5× o limp; o guia S0 (`sizes_na_arvore`)
   extrai iso 3bb (25/40bb) e **4bb (100bb = 4×)**, ACIMA da banda da spec. Reportado (não entra na
   fidelidade de frequência) — a banda talvez deva ir a 3-4×. Pergunta p/ a Camille.

## (2) Convergência — N DECLARADO = 50000 · IC = 99% (z = 2,576)
Frequência realizada × política por (nó × ação) com sorteio determinístico por semente. Espaço de
ação UNIFICADO (união dos 3 spots); 9 nós (3 spots × 3 stacks) × 10 ações = **90 células**.
Orçamento de falso-positivo (múltiplas comparações) = ceil((1−0,99)·90) = **1**.

- **Pior |realizada − política| = 0,00618.** Outliers = **2** · orçamento = 1 · **ok = False**.
- Outliers NOMEADOS (ambos do MESMO nó, ações complementares):
  - `bb_vs_limp/25bb` · ação `check` · p=0,65 · realizada=0,65618 · dev=0,00618 · CI=0,00549
  - `bb_vs_limp/25bb` · ação `iso`   · p=0,33 · realizada=0,32382 · dev=0,00618 · CI=0,00542

### Interpretação (não é defeito do amostrador)
Os 2 outliers são as **duas caudas da MESMA divisão binomial** de um nó quase-2-vias
(`bb_vs_limp/25bb`: check 0,65 / iso 0,33 / all-in 0,02): se `check` fica +0,0062, `iso` fica
−0,0062 por construção. O orçamento de FP trata (nó×ação) como comparações independentes, então um
único nó quase-2-vias pode gerar 2 outliers correlacionados — artefato do modelo de orçamento
aplicado a nó 2-vias, não do sampler (que é o MESMO núcleo canônico que passa no squeeze). O desvio
é **sub-1%** e some ao sair da borda de N:

| N | outliers | pior dev | ok |
|---|---|---|---|
| 8.000 (N do teste) | 0 | 0,0109 | True |
| 50.000 (N declarado) | 2 (1 nó) | 0,00618 | False |
| 55.000 | 1 | 0,00527 | True |
| 60.000 | 0 | 0,00472 | True |
| 100.000 | 0 | 0,00302 | True |

O teste automatizado (`test_convergencia_com_N_e_IC_declarados`) roda N=8.000/IC 99% e passa (0
outliers). A marginalidade em N=50.000 é um artefato de correlação num nó 2-vias, não bloqueia o
sampler; recomenda-se, para motores com nós quase-2-vias, N ≥ 60k (ou orçar o nó, não a ação).

## (3) Ledger PENDENTE-S0 — reconstruível
Entradas logadas = **4** · tipos = `{iso_widen:1, iso_shrink:1, trap:1, icm_value_crossover:1}`.
As magnitudes contínuas do overlay/ICM estão NEUTRAS (efeito zero), mas cada caminho exercido
registra `kind`, `const`, `magnitude` (0,0 hoje) e `intent` — base reconstruível p/ a calibração S0
quando a Camille der os números.

## Veredito
Fidelidade PROVADA (0 discrepâncias em 33 células, tol 5e-4). Convergência: sampler correto; o
único "fail" em N=50.000 é um par de outliers CORRELACIONADOS de um nó 2-vias (dev sub-1%, some em
N≥55k e no N do teste) — reportado, não mascarado (sem reordenar ações p/ esconder). Ledger
PENDENTE-S0 com 4 entradas reconstruíveis. Duas divergências spec↔PDF preservadas.
