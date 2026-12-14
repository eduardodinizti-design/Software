# Laudo — Auditor de Replay do Blind War (S1) — 2026-12-14

Auditoria OFFLINE / SOMBRA / STANDALONE do motor `blindwar_policy` (impacto em decisão = ZERO).
Módulo: `replay_auditor.py` · testes: `test_replay_auditor.py` (7 verdes).
Branch: `next/blindwar-v1-1213` (worktree `C:\NVT_NEXT\wt-blindwar-v1`).

## (A) Fidelidade de fonte — tabelas-mãe × base do guia S0 (cap.16)
Fonte independente: `C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json` :: `cap16_blind_war`
(extração do PDF pela S0). Colunas de frequência do guia em % -> convertidas p/ fração (/100).

- **Células conferidas: 33** (3 tabelas × 3 stacks × ações: §2 SB abre 4 + §3 BB vs limp 3 +
  §4 SB vs iso 4 = 11 ações/stack × 3 stacks).
- **Discrepâncias: 0** — TODAS as células batem. Prova dupla (spec transcrita == extração
  independente do PDF): §2 SB abre, §3 BB vs limp, §4 SB vs iso são fiéis célula a célula,
  inclusive os `—`/'\ufffd' (ex.: all-in do SB a 100bb = 0,0; limp-raise só a 100bb = 0,10;
  limp-shove a 25/40bb = 0,12).

### Observação de cobertura (não é discrepância)
O guia S0 contém um **4º grupo solver** — **"BB contra o raise do SB"** (Fold/Call/3bet/All-in,
ex.: 25bb = 3/84/7/6%) — que a política v1 **NÃO transcreve como tabela**: o §5 (`sb_raise_defense`)
rota essa defesa p/ a spec de BB×open com o desconto "raise do SB = topo". Fica REGISTRADO para a
S2/Camille decidir se vira tabela SOLVER própria do blind war (hoje é roteamento, não números).

### Observação sobre os sizes (informativa)
O guia S0 (`sizes_na_arvore`) extrai iso **3bb (25/40bb) e 4bb (100bb)**; a política declara
`ISO_MULT` 3-3,5× o limp (3,0-3,5bb). O 100bb (iso 4bb = 4× o limp) fica ACIMA da banda 3-3,5×
que transcrevi da spec. Não é uma célula de frequência (não entra nas 33), mas é uma divergência
spec↔PDF REPORTADA (não "corrigida"): a banda de iso size pode precisar ir a 3-4× — pergunta p/ a
Camille.

## (B) Convergência do amostrador — realizada × política
Sorteio determinístico por semente (seeds 0..N-1), N=30.000 por nó; 3 spots × 3 stacks = 9 nós.
Tolerância 0,02.

- **Todos os 9 nós OK** (realizada dentro de 0,02 da política).
- **Pior delta de convergência: 0,0080** (nó `bb_vs_limp` @ 25bb — split check/iso/all-in, o de
  maior variância). Seguintes: `bb_vs_limp`@40 = 0,0053; `sb_open`@40 = 0,0047.

## Veredito
Fidelidade de fonte PROVADA (0 discrepâncias em 33 células) e convergência dentro da tolerância
(pior 0,008 « 0,02). Pendências registradas (não bloqueiam o laudo): o 4º grupo solver do guia
("BB contra o raise do SB") não transcrito, e a banda de iso size (spec 3-3,5× vs guia até 4×).
