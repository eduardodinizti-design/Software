# Laudo do Auditor de Replay — C-bet OOP + Defesa do BB (S1) — 2026-12-14

Auditoria OFFLINE / STANDALONE / SOMBRA (impacto em decisão = ZERO) dos motores
`cbet_oop_policy` (PARTE A) e `bb_defense_policy` (PARTE B), pelo **núcleo canônico genérico**
`replay_auditor.py` (byte-idêntico ao das 7 branches — md5 confere com `wt-squeeze-v3`). O que
muda por família é só o **adapter** `replay_adapter_cbetoop.py` (NAME, ACTIONS, sampler,
`fidelity_cells`, `convergence_nodes`, `ledger_entries`).

Branch `next/cbet-oop-v1-1213` (worktree `C:\NVT_NEXT\wt-cbet-oop-v1`). Base do guia (S0) lida
cross-worktree, SÓ LEITURA: `C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json`.

Critérios de aceite DECLARADOS ANTES do resultado (constantes do núcleo): `FIDELITY_TOL=5e-4`,
`CONVERGENCE_N=50000`, `CONVERGENCE_CONF=0.99` (z=2.576).

## (1) FIDELIDADE DE FONTE — tolerância DECLARADA = 5e-4
`DEFENSE_35` (PARTE B, defesa do BB vs c-bet 35% por textura — transcrita VERBATIM do solver)
× base do guia S0 (`cap6_checkraise_BB_SB / 40bb_BB_contra_cbet_35pct_por_textura`, extração
independente do PDF). Unidade % → fração (/100). Célula fora da tolerância = **CÉLULA NOMEADA**.

- **Células conferidas: 18** (6 texturas × 3 ações call/raise/fold).
- **Sem contraparte (puladas): 7** = as freq de c-bet da PARTE A (derivação ×0,8, `base=None` +
  nota) — FORA da fidelidade direta por construção.
- **Discrepâncias: 0.** → prova dupla: a transcrição VERBATIM e a extração independente dão os
  MESMOS números nas 18 células.

| textura | nosso (call/raise/fold) | guia S0 | soma | dentro da tol |
|---|---|---|---|---|
| A-alto | 0.33 / 0.13 / 0.54 | idem | 1.00 | sim |
| K/Q-alto | 0.38 / 0.17 / 0.44 | idem | **0.99** | sim |
| J/T-alto | 0.42 / 0.19 / 0.39 | idem | 1.00 | sim |
| Baixo (≤9) | 0.44 / 0.21 / 0.35 | idem | 1.00 | sim |
| Pareado | 0.16 / 0.22 / 0.62 | idem | 1.00 | sim |
| Monotone | 0.47 / 0.22 / 0.31 | idem | 1.00 | sim |

Nota: **K/Q-alto soma 0,99** (arredondamento do solver). Ela é **FIEL** à fonte (bate célula a
célula com a extração independente) — **NÃO é discrepância**; o amostrador normaliza.

## (A') DERIVAÇÃO (fora da fidelidade) — freq de c-bet OOP = IP cap.2 × 0,8
`adp.check_derivation()` (fora do `run` do núcleo, por ser derivação e não fidelidade de fonte):
`TEXTURE_CBET.bet_freq` = média da freq IP do cap.2 (`40bb_cbet_BTN_por_textura`, 1−check%,
extraída do guia) × `OOP_CBET_FACTOR=0,80`.
- **Texturas conferidas: 7. Fora da derivação: 0.** Deriva coerente (fator ×0,8 confirmado).

## (2) CONVERGÊNCIA — N DECLARADO = 50000 | IC = 99% (z=2.576)
Frequência realizada × política por (nó × ação), passa se |realizada − p| ≤ meia-largura do IC
binomial (z·√(p(1−p)/N)). Orçamento de falso-positivo (múltiplas comparações) =
⌈(1−conf)·células⌉.

> **Conserto de instrumento (14/12, propagado no núcleo canônico).** A versão anterior semeava
> os sorteios com seeds sequenciais `0..N−1`. O 1º sorteio de sementes inteiras consecutivas do
> Mersenne-Twister NÃO é uma amostra aleatória própria (introduz viés/estrutura) e não reflete a
> produção, onde o seed por decisão é um HASH do estado. O núcleo agora usa um **RNG-mestre**
> (`CONVERGENCE_SEED=20261214`) para gerar seeds bem distribuídos. **O LIMIAR é o mesmo** (N,
> IC, orçamento) — a correção é só do aparelho. Esta família já passava a N=50000 com a
> semeadura antiga (0 outliers); os números abaixo são com o RNG-mestre.

- **Nós: 117** = PARTE B (6 texturas × 2 sizes 35/55 = 12) + PARTE A (7 texturas × 5 classes ×
  3 stacks = 105). **Células (nó×ação): 585** (ACTIONS = união fold/call/raise/check/bet, 5).
- **Pior |realizada − política|: 0,00254.**
- **Outliers (fora do IC 99%): 0** | **orçamento de FP: 6** → **ok = True** (0 ≤ 6).

## (3) LEDGER PENDENTE-S0 (reconstruível p/ a calibração S0)
Efeitos CONTÍNUOS neutros (magnitude `PENDENTE-S0`) logados pelo overlay/ICM das duas pontas,
coletados estruturados (`kind` = nome do efeito):

- **Entradas logadas: 10.** Tipos: `widen_call`(1), `bluff_xraise_down`(2), `shrink_defense`(1),
  `value_xraise_wider`(1), `wide_catcher`(1), `value_xraise_down_bluff_off`(1),
  `icm_fold_catcher_middle_first`(1), `thin_value_up`(1), `icm_shrink_aggression_bluff_first`(1).
- São as magnitudes neutras que a S0 vai calibrar — reconstruíveis a partir deste laudo. Os
  efeitos DETERMINÍSTICOS (amigo sem x/raise; blefe OOP OFF) não entram no ledger (não são
  neutros; mudam a distribuição).

## Veredito
- (1) Fidelidade (PARTE B): **0 discrepâncias / 18 células** (tol 5e-4) — prova dupla.
- (A') Derivação (PARTE A): **coerente** (×0,8 vs cap.2), fora da fidelidade.
- (2) Convergência: **0 outliers / 585 células** (N=50000, IC 99%), orçamento 6 — ok.
- (3) Ledger: **10 efeitos PENDENTE-S0** estruturados para a S0.
- Nada arma ou toca o cérebro vivo.

## Como rodar
```
python replay_adapter_cbetoop.py          # imprime o laudo pelo núcleo canônico + derivação
python -m pytest test_replay_auditor.py   # 8 testes (inclui discrepância injetada + ledger)
```
