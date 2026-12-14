# Laudo do Auditor de Replay — Linhas de Turn/River (S1) — 2026-12-14

Auditoria **offline / sombra / standalone** (impacto em decisão = ZERO) do motor
`turn_river_lines.py`, espelhando `wt-squeeze-v3/replay_auditor.py`. Rodada por
`replay_auditor.py` (`audit_all()`); provada por `test_replay_auditor.py`.

Branch: `next/turn-river-v1-1213` (worktree `C:\NVT_NEXT\wt-turn-river-v1`).
Base do guia (SÓ LEITURA, cross-worktree): `C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json`
:: `cap1_fundamentos` (extração independente do PDF pela S0).

---

## (A) Fidelidade de fonte — o que deu p/ auditar

Turn/river é majoritariamente **construção / guia-heurístico**; o que é escalar e auditável
contra solver são os números do **cap.1**: a matemática de cada size (equity p/ pagar + MDF) e
o SPR por stack (que ancora os três barris). **21 escalares conferidos, 0 discrepâncias.**

**Unidade:** os números do guia vêm em % (string) → fração (`/100`). Minhas funções já
devolvem fração. O guia arredonda a %inteiro, então a tolerância absorve o arredondamento:
`FIDELITY_TOL = 0.006` (pior resíduo teórico das fórmulas ≈ 0,005). **Pior delta observado: 0,005.**

### A.1 — Matemática de cada size (`equity_to_call` = b/(1+2b); `mdf` = 1/(1+b))
| size | equity nosso | equity guia | Δ | mdf nosso | mdf guia | Δ |
|---|---|---|---|---|---|---|
| 25%  | 0,1667 | 0,17 | −0,0033 | 0,80   | 0,80 | 0,0 |
| 33%  | 0,1988 | 0,20 | −0,0012 | 0,7519 | 0,75 | +0,0019 |
| 50%  | 0,25   | 0,25 | 0,0     | 0,6667 | 0,67 | −0,0033 |
| 66%  | 0,2845 | 0,28 | +0,0045 | 0,6024 | 0,60 | +0,0024 |
| 75%  | 0,30   | 0,30 | 0,0     | 0,5714 | 0,57 | +0,0014 |
| 100% | 0,3333 | 0,33 | +0,0033 | 0,50   | 0,50 | 0,0 |
| 125% | 0,3571 | 0,36 | −0,0029 | 0,4444 | 0,44 | +0,0044 |
| 150% | 0,375  | 0,38 | −0,0050 | 0,40   | 0,40 | 0,0 |
| 200% | 0,40   | 0,40 | 0,0     | 0,3333 | 0,33 | +0,0033 |

As **âncoras exatas do enunciado batem**: equity 33→0,20 / 66→0,28 / 75→0,30; MDF vs 75% → 0,571
(= 57% do guia). Todos os Δ são **resíduo de arredondamento** do guia (≤0,005), não divergência real.

### A.2 — SPR por stack → papel do TP nos três barris (`tp_barrel_role`)
| stack (guia) | SPR (guia) | papel do TP (nosso) | coerência |
|---|---|---|---|
| 20-25bb | ~3,5–4 | value_jam / value_jam | ok |
| 40bb    | ~6–7   | value_two_big / value_two_big | ok |
| 100bb   | ~14    | catcher / catcher | ok |

As bandas de SPR do guia caem **inteiras** no papel esperado (limiares ≤4 jam / ≤7 dois grandes /
≥13 catcher), sem cruzar um limiar — ancoragem consistente.

### "Construção — sem contraparte de solver" (listado por honestidade)
- `TREE_LIMIT_DISCOUNT` (0,5 — sem âncora; PENDENTE-S0).
- Fatias das linhas §1–§7 (float / bet-vs-missed / probe / delayed / bet-check-bet / barril / river).
- `_CATCH_CALL` por tier (ordenação ratificada; valores construção sob o teto MDF).
- Magnitudes de overlay §9 (widen/shrink/accelerate/expand) e rampa de ICM §10 (neutras + log).
- Banda 7<SPR<13 do TP ('marginal' — interpolação; sem stack de contraparte no guia).

---

## (B) Convergência do amostrador — por nó de linha

Frequência **realizada × política** em cada distribuição amostrável das linhas §1–§8 (21 nós),
`n=30000`, `tol=0,02`. **Todos passam.**

- Nós auditados: 21 (cobrem float, bet-vs-missed, probe, delayed, bet-check-bet, três barris,
  river valor/blefe, bluff-catch).
- **Pior |realizada − política|: 0,008** no nó `probe_turn/draw_good` (dentro da tolerância).
- `all_ok = True`.

---

## Discrepâncias

**Nenhuma.** Os 21 escalares auditáveis batem com a base do guia dentro do arredondamento
(pior Δ 0,005 < tol 0,006); a convergência do amostrador passa em todos os 21 nós (pior Δ 0,008
< tol 0,02).

## Pior delta
- Fidelidade de fonte: **0,005** (equity de 150% = 0,375 nosso vs 0,38 guia — arredondamento).
- Convergência: **0,008** (`probe_turn/draw_good`).

## Testes
`test_replay_auditor.py` — **7 verdes** (fidelidade pula com skip se a base da S0 não estiver
acessível; convergência roda sempre com `n=8000`). Suíte total do módulo: **68 verdes**
(61 de `test_turn_river_lines.py` + 7 do auditor).
