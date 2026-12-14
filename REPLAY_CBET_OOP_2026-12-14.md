# Laudo do Auditor de Replay — C-bet OOP + Defesa do BB (S1) — 2026-12-14

Auditoria OFFLINE / STANDALONE / SOMBRA (impacto em decisão = ZERO) dos motores
`cbet_oop_policy` (PARTE A) e `bb_defense_policy` (PARTE B). Espelha
`wt-squeeze-v3/replay_auditor.py`. Arquivos: `replay_auditor.py` + `test_replay_auditor.py`.

Branch `next/cbet-oop-v1-1213` (worktree `C:\NVT_NEXT\wt-cbet-oop-v1`). Base do guia (S0) lida
cross-worktree, SÓ LEITURA: `C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json`.

## (A) FIDELIDADE DE FONTE — PARTE B (DEFENSE_35 × base do guia, cap.6)
Compara a tabela `DEFENSE_35` (defesa do BB vs c-bet 35% por textura, transcrita VERBATIM do
solver) célula a célula contra `cap6_checkraise_BB_SB / 40bb_BB_contra_cbet_35pct_por_textura`,
extraída INDEPENDENTEMENTE do PDF pela S0. Unidade: % → fração (/100). Tolerância 5e-4.

- **Células conferidas: 18** (6 texturas × 3 ações call/raise/fold).
- **Discrepâncias: 0.** Pior delta: **0.0**.
- Resultado: **prova dupla** — a transcrição VERBATIM e a extração independente do PDF dão os
  MESMOS números em todas as 18 células.

| textura | nosso (call/raise/fold) | guia S0 | soma | delta |
|---|---|---|---|---|
| A-alto | 0.33 / 0.13 / 0.54 | idem | 1.00 | 0 |
| K/Q-alto | 0.38 / 0.17 / 0.44 | idem | **0.99** | 0 |
| J/T-alto | 0.42 / 0.19 / 0.39 | idem | 1.00 | 0 |
| Baixo (≤9) | 0.44 / 0.21 / 0.35 | idem | 1.00 | 0 |
| Pareado | 0.16 / 0.22 / 0.62 | idem | 1.00 | 0 |
| Monotone | 0.47 / 0.22 / 0.31 | idem | 1.00 | 0 |

Nota: a linha **K/Q-alto soma 0,99** (arredondamento do solver). Ela é **FIEL** à fonte (bate
célula a célula com a extração independente) — **NÃO é discrepância**; o amostrador normaliza.

## (A') DERIVAÇÃO — PARTE A (freq de c-bet OOP = IP cap.2 × 0,8)
A freq de c-bet da PARTE A é DERIVADA (não auditável como fidelidade direta). Aqui conferimos
só que `TEXTURE_CBET.bet_freq` = média da freq IP do solver (cap.2,
`40bb_cbet_BTN_por_textura`, c-bet% = 1 − check%, extraída do guia) × `OOP_CBET_FACTOR=0,80`.

- **Texturas conferidas: 7.** Fora da derivação: **0.** Pior delta: **0.0**.
- Resultado: a derivação está coerente — o fator ×0,8 e a média das texturas-fonte do cap.2
  reproduzem exatamente a `bet_freq` do módulo. Marca a natureza de **derivação/construção**,
  não de fidelidade de fonte da freq OOP.

Freqs IP (cap.2) → OOP (×0,8): A-alto 0,97; K/Q-alto 0,80; J/T 0,76; Baixo 0,73; Pareado 0,72;
Monotone 0,81. Ex.: A/K/Q seco = média(0,97; 0,80) × 0,8 = 0,708.

## (B) CONVERGÊNCIA DO AMOSTRADOR — realizada × política, por nó (tol 0,02)
Sorteia N=30000 por nó e compara a frequência realizada com a distribuição da política.

- **Nós: 117** = PARTE B (6 texturas × 2 sizes 35/55 = 12) + PARTE A (7 texturas × 5 classes ×
  3 stacks = 105).
- **Pior |realizada − política|: 0,006** (≤ 0,02). **Todos os nós OK.**

## Veredito
- Fidelidade de fonte (PARTE B): **0 discrepâncias / 18 células** — prova dupla.
- Derivação (PARTE A): **coerente** (fator ×0,8 confirmado contra o cap.2).
- Convergência: **117/117 nós dentro da tolerância** (pior 0,006).
- Nada aqui arma ou toca o cérebro vivo. Próximo passo (sob homologação): auditor de replay
  sobre mãos reais + integração em sombra (sidecar de log).

## Como rodar
```
python replay_auditor.py                 # imprime o laudo
python -m pytest test_replay_auditor.py  # 9 testes
```
