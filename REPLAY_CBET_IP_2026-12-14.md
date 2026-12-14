# Laudo do Auditor de Replay — C-bet em Posição (BTN×BB) — S1 (2026-12-14)

Auditoria OFFLINE / STANDALONE / SOMBRA do motor de c-bet IP. **Impacto em decisão = ZERO**:
não toca o cérebro vivo nem arma nada. Espelha `replay_auditor.py` do squeeze.

Branch: `next/cbet-ip-v1-1213` (worktree `C:\NVT_NEXT\wt-cbet-ip-v1`).
Arquivos: `replay_auditor.py` + `test_replay_auditor.py` (7 testes verdes).
Execução: `python replay_auditor.py`.

## (A) Fidelidade de fonte — REGRA-MÃE 40bb × tabela-resumo do cap.2 da S0

Compara a REGRA-MÃE 40bb do motor (`CLASS_TABLE_40`, 15 classes; `TEXTURE_TABLE_40`, 6 texturas;
cada uma check / aposta_pequena(35%) / aposta_grande(55%)) contra a TABELA-RESUMO do cap.2
extraída INDEPENDENTEMENTE do PDF pela S0 (`wt-guia-base/guia_base/tabelas_solver.json` ::
`cap2_cbet_em_posicao`, seções `40bb_cbet_BTN_por_classe` e `40bb_cbet_BTN_por_textura`).
Unidade: frequências do guia em % → /100. Tolerância de igualdade: 5e-4.

**Resultado: PROVA DUPLA — 63 células conferidas, 0 discrepâncias, 0 sem contraparte.**
As duas rotas independentes (transcrição manual da spec × extração automática do PDF pela S0)
produzem os MESMOS números em todas as células.

| Eixo | Nós | Campos/nó | Células |
|---|---|---|---|
| Classe | 15 | 3 (check/small/big) | 45 |
| Textura | 6 | 3 | 18 |
| **Total** | **21** | | **63** |

- **Discrepâncias:** nenhuma. (Divergência real seria REPORTADA, nunca "corrigida" no solver.)
- **Sem contraparte na tabela:** nenhuma (todas as 15 classes e 6 texturas da regra-mãe têm linha).
- **Linhas EXTRA na tabela S0 sem classe na regra-mãe** (informativo, não é discrepância): a
  tabela S0 por classe tem 17 linhas; a regra-mãe tem 15. As 2 a mais são **`Par baixo + draw`**
  (22/15/62) e **`Duas pontas`/OESD** (14/17/68) — classes que o motor ainda não modela como nó
  próprio (hoje caem em `low_pair` e `combo_draw` respectivamente). Fica registrado para uma v2
  da regra-mãe decidir se vira classe nova; não afeta a fidelidade das 15 existentes.

## (B) Convergência do amostrador — realizada × política

Por NÓ (classe×stack e textura×stack, stacks 25/40/100), sorteia N=30.000 e confere que a
frequência realizada converge para a distribuição da política dentro de tol 0,02.

**Resultado: 63 nós, TODOS ok. Pior |realizada − política| = 0,0084** (< 0,02).

| Parâmetro | Valor |
|---|---|
| Nós | (15 classes + 6 texturas) × 3 stacks = 63 |
| N por nó | 30.000 |
| Tolerância | 0,02 |
| Pior delta | **0,0084** |
| Todos ok | **sim** |

## Veredito
- Fidelidade de fonte: **aprovada** (prova dupla, 0 discrepâncias em 63 células).
- Convergência: **aprovada** (pior delta 0,0084 < 0,02).
- Observação para v2: avaliar adicionar `Par baixo + draw` e `Duas pontas` (OESD) como nós
  próprios da regra-mãe (hoje dobrados em `low_pair`/`combo_draw`).

Pré-requisito S1 do arme CUMPRIDO para a camada da regra-mãe 40bb. Segue valendo que nada está
armado na decisão viva (lei: "nunca armar até green").
