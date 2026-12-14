# Laudo de replay — Squeeze (S1, passo 1)

**Data:** 2026-12-14 · **Branch:** `next/squeeze-v3-1213` · **Ferramenta:** `replay_auditor.py` (offline, sombra, standalone)

O auditor de replay é o **pré-requisito de aceite** de qualquer arme (doutrina §8.3: frequência
realizada × frequência da política). Este é o primeiro laudo — squeeze. **Impacto em decisão = zero.**

## (A) Fidelidade de fonte — PASSOU

Comparação célula a célula entre a tabela-mãe `MOTHER_TABLE` (transcrita da spec da Camille) e a
base do guia **extraída independentemente do PDF pela S0** (`guia_base/tabelas_solver.json` ::
`cap15_squeeze`).

- **100 células conferidas** (5 spots × 4 stacks × 5 campos: fold/call/sized/all-in/size-da-árvore).
- **0 discrepâncias.**

Duas rotas independentes — transcrição manual da spec e extração por coordenadas do PDF —
chegaram exatamente aos mesmos números. É prova dupla de que a tabela do motor é fiel ao guia.

## (B) Convergência do amostrador — PASSOU

Para cada (spot × stack), sorteio de N=30.000 e comparação da frequência realizada com a
distribuição da política.

- **Pior |realizada − política| = 0,0074** (tolerância 0,02). Todos os 20 nós dentro da faixa.

O sorteio registrado (distribuição, ação, semente) é determinístico e auditável; a frequência
emerge no volume, como a doutrina exige — não é veredito puro.

## O que este laudo NÃO cobre ainda

- **Replay sobre o banco de mãos real (Fase 0):** o banco só enche com sessão DRY ao vivo no
  PPPoker (máquina do Eduardo). Até lá, o corpus de aceite é a base do guia (S0).
- **Exemplos resolvidos combo-a-combo:** a base tem 122 exemplos do cap. 15 (70 com frequência
  mista); o cruzamento combo-a-combo contra `RESOLVED_EXAMPLES` é o próximo refino.
- As magnitudes contínuas de overlay seguem **neutras + logadas** (PENDENTE-S0) — fora do escopo
  do aceite da tabela-mãe.

## Próximo

Mesmo auditor para as outras 6 famílias (cada tabela de solver × a base do guia correspondente),
e, quando o banco da Fase 0 encher, o replay sobre mãos reais. Nada arma antes do aceite.
