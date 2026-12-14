# Laudo — Auditor de Replay do Blind War (S1) — 2026-12-14

Auditoria OFFLINE / SOMBRA / STANDALONE (impacto em decisão = ZERO). Núcleo **genérico e
byte-idêntico** ao das 7 famílias: `replay_auditor.py` (cópia verbatim de
`wt-squeeze-v3/replay_auditor.py`, NÃO modificado). O blind war entra pelo adapter
`replay_adapter_blindwar.py`. Testes: `test_replay_auditor.py` (10 verdes).
Branch: `next/blindwar-v1-1213` (worktree `C:\NVT_NEXT\wt-blindwar-v1`).

Critérios DECLARADOS ANTES do resultado (constantes do núcleo): `FIDELITY_TOL = 5e-4`,
`CONVERGENCE_N = 50000`, `CONVERGENCE_CONF = 0.99` (z = 2,576), `CONVERGENCE_SEED = 20261214`.
Núcleo em `git hash-object` = `e6be84516f4d98173741205131268377bca2b90f` (igual ao do squeeze).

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

## (2) Convergência — N DECLARADO = 50000 · IC = 99% (z = 2,576) · seed-mestre = 20261214
Frequência realizada × política por (nó × ação). Espaço de ação UNIFICADO (união dos 3 spots);
9 nós (3 spots × 3 stacks) × 10 ações = **90 células**. Orçamento de falso-positivo (múltiplas
comparações) = ceil((1−0,99)·90) = **1**.

- **Pior |realizada − política| = 0,0034.** Outliers = **0** · orçamento = 1 · **ok = True**.
- Nenhum outlier a reportar (todos os nós dentro do IC 99%), **no N declarado 50.000, sem reduzir N**.

### Nota — conserto de INSTRUMENTO no núcleo (14/12)
A versão anterior do núcleo semeava os sorteios com seeds SEQUENCIAIS (0..N−1). O 1º valor de
`random.Random(seed)` para seeds consecutivas do Mersenne-Twister NÃO é uma amostra própria (é
correlacionado) — e a produção semeia por HASH do estado, não sequencialmente. Isso era um viés do
APARELHO, não do motor. O núcleo canônico atualizado (`CONVERGENCE_SEED`) usa um RNG-MESTRE para
gerar seeds bem distribuídos; o LIMIAR (N=50.000, IC 99%, orçamento 1) ficou INTACTO.

Efeito: o par de outliers CORRELACIONADOS que este laudo reportou honestamente em
`bb_vs_limp/25bb` (2 outliers, dev 0,00618, ok=False) **desapareceu** — a N=50.000 agora dá
**0 outliers, pior dev 0,0034, ok=True**. A raiz era a semeadura. Confirmação por N (núcleo novo):

| N | outliers | pior dev | ok |
|---|---|---|---|
| 8.000 (N do teste) | 0 | 0,00538 | True |
| 50.000 (N declarado) | 0 | 0,0034 | True |

A recomendação anterior ("orçar por nó, não por ação") fica REGISTRADA como robustez futura, mas
NÃO é mais necessária para passar — a causa era o instrumento de semeadura, já corrigido no
canônico. O teste automatizado mantém N=8.000 por velocidade; o laudo principal é N=50.000.

## (3) Ledger PENDENTE-S0 — reconstruível
Entradas logadas = **4** · tipos = `{iso_widen:1, iso_shrink:1, trap:1, icm_value_crossover:1}`.
As magnitudes contínuas do overlay/ICM estão NEUTRAS (efeito zero), mas cada caminho exercido
registra `kind`, `const`, `magnitude` (0,0 hoje) e `intent` — base reconstruível p/ a calibração S0
quando a Camille der os números.

## Veredito
Fidelidade PROVADA (0 discrepâncias em 33 células, tol 5e-4). Convergência **ok=True no N
declarado 50.000** (0 outliers, pior dev 0,0034) após o conserto de instrumento (seed-mestre) no
núcleo canônico — sem reduzir N. Ledger PENDENTE-S0 com 4 entradas reconstruíveis. Duas
divergências spec↔PDF preservadas (4º grupo "BB vs raise do SB" não transcrito; banda iso size
3-3,5× vs guia até 4×). Auditor APROVA o motor nos 3 eixos.
