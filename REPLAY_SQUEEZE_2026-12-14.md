# Laudo de replay — Squeeze (S1, passo 1) · auditor GENÉRICO

**Data:** 2026-12-14 · **Branch:** `next/squeeze-v3-1213` · **Motor:** squeeze
**Ferramenta:** `replay_auditor.py` (núcleo genérico, offline/sombra) + `replay_adapter_squeeze.py`

O auditor nasce **genérico**: os 7 motores passam pelo MESMO núcleo (`replay_auditor.py`, idêntico
entre as branches); só o adapter por motor muda. **Impacto em decisão = zero.** Critérios de
aceite da Camille (14/12), todos DECLARADOS ANTES do resultado:

## (1) Fidelidade de fonte — PASSOU

`MOTHER_TABLE` (transcrita da spec) × base do guia **extraída independentemente do PDF pela S0**
(`guia_base/tabelas_solver.json` :: `cap15_squeeze`), célula a célula.

- **Tolerância DECLARADA: 5e-4** (fixada no código antes de rodar; não ajustada depois).
- **100 células conferidas** (5 spots × 4 stacks × 5 campos) · **0 discrepâncias** · 0 sem contraparte.
- Prova dupla: transcrição manual == extração automática do PDF. Divergência fora da tolerância
  seria uma **célula nomeada** (teste `test_fidelidade_detecta_discrepancia_injetada` prova isso),
  nunca "corrigida" no solver.

## (2) Convergência do amostrador — PASSOU

Frequência realizada × política, por (nó × ação), contra o **intervalo de confiança binomial**.

- **N DECLARADO = 50.000** · **IC DECLARADO = 99%** (z = 2,576) · 80 células (20 nós × 4 ações).
- Pior |realizada − política| = **0,00568**.
- **1 outlier** nomeado: `('UTG','BTN','BB')/100bb / fold` (p=0,690; realizada=0,6957; IC=0,0053).
  **Orçamento de falso-positivo** (múltiplas comparações) = ⌈(1−0,99)·80⌉ = **1** → dentro do
  orçamento, **ok = True**. (Esperado ~1 célula marginal em 80 a 99% — é ruído de amostragem, não
  viés da política; por isso o critério declara o orçamento junto com N e o IC.)

## (3) Ledger PENDENTE-S0 — reconstruível

Os caminhos de magnitude neutra (overlay bot/maníaco + desconto ICM com blefe) foram exercitados e
o log coletado: **11 entradas** — `bot_overfolder_expand`×5, `maniac_bluff_cut`×5,
`icm_bluff_first`×1 — cada uma com o valor **neutro aplicado** e o valor **pendente da hipótese**.
É deste ledger que a calibração da S0 vai nascer (reconstrução, não re-arme).

## O que este laudo NÃO cobre ainda

- **Replay sobre o banco de mãos real (Fase 0):** só enche com sessão DRY ao vivo no PPPoker
  (máquina do Eduardo). Até lá, o corpus de aceite é a base do guia (S0).
- **Exemplos combo-a-combo:** cruzar `RESOLVED_EXAMPLES` contra os exemplos do cap.15 é o refino seguinte.
- As magnitudes contínuas seguem **neutras + logadas** (PENDENTE-S0): o aceite aqui é da tabela-mãe
  e do amostrador, não da calibração — essa vem do ledger.

## Próximo

Os outros 6 motores passam pelo MESMO auditor (núcleo idêntico + adapter) antes de qualquer
proposta de integração em sombra no advisor. Nada arma antes do aceite.
