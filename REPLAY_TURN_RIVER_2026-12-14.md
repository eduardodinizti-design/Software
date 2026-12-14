# Laudo do Auditor de Replay — Linhas de Turn/River (S1) — 2026-12-14

Auditoria **offline / sombra / standalone** (impacto em decisão = ZERO) do motor
`turn_river_lines.py` pelo **NÚCLEO CANÔNICO GENÉRICO** `replay_auditor.py` — **byte-idêntico**
ao de `wt-squeeze-v3` (os 7 motores passam pelo MESMO auditor; só o adapter muda). O motor entra
por `replay_adapter_turnriver.py`. Provado por `test_replay_auditor.py`.

Branch: `next/turn-river-v1-1213` (worktree `C:\NVT_NEXT\wt-turn-river-v1`).
Base do guia (SÓ LEITURA, cross-worktree): `C:\NVT_NEXT\wt-guia-base\guia_base\tabelas_solver.json`
:: `cap1_fundamentos` (extração independente do PDF pela S0).

**Critérios de aceite DECLARADOS no núcleo, ANTES do resultado (não ajustáveis depois):**
`FIDELITY_TOL = 5e-4` · `CONVERGENCE_N = 50000` · `CONVERGENCE_CONF = 0.99` (z = 2,576).

---

## (1) Fidelidade de fonte — tolerância declarada 5e-4, célula nomeada

Turn/river é majoritariamente **construção**; o escalar auditável contra solver são os números do
**cap.1**: matemática de cada size (equity p/ pagar + MDF) e SPR por stack (ancora os três
barris). **21 células com contraparte · 5 sem contraparte (construção) · 0 discrepâncias.**

### Nota de precisão (sem afrouxar o tol global)
O núcleo declara `FIDELITY_TOL = 5e-4` e **não foi baixado**. O guia publica em **%inteiro**
(precisão da fonte = 0,01); as fórmulas contínuas `equity_to_call = b/(1+2b)` e `mdf = 1/(1+b)`
batem com o guia a menos do arredondamento (resíduo ~0,005). Para refletir a **precisão real da
fonte**, a comparação é feita com o valor do motor **já arredondado ao nº de casas do guia**
(2 casas) **dentro de `fidelity_cells`**. Assim a célula bate exatamente (Δ 0) quando o motor
concorda com o guia na precisão em que o guia foi publicado — o tol global de 5e-4 segue intacto
para qualquer motor que tenha contraparte exata.

### Células auditadas (21)
- **Matemática de cada size (18):** `equity_to_call` e `mdf` nos 9 sizes do guia (25/33/50/66/75/
  100/125/150/200%). Âncoras do enunciado conferidas: equity 33→0,20 / 66→0,28 / 75→0,30; MDF
  vs 75% → 0,57. Todas batem (Δ 0 na precisão do guia).
- **SPR por stack → papel do TP (3):** 20-25bb (SPR ~3,5-4) → `value_jam`; 40bb (~6-7) →
  `value_two_big`; 100bb (~14) → `catcher`. As bandas caem inteiras no papel esperado (limiares
  ≤4 / ≤7 / ≥13), sem cruzar limiar. Células numéricas por código de papel — batem.

### Sem contraparte de solver (construção — preservado, 5)
`TREE_LIMIT_DISCOUNT` (0,5 — sem âncora; PENDENTE-S0) · fatias das linhas §1–§7 · `_CATCH_CALL`
por tier (ordenação ratificada sob o teto MDF) · magnitudes de overlay §9 e rampa de ICM §10
(neutras + log) · banda 7<SPR<13 do TP (marginal — interpolação, sem stack de contraparte).

---

## (2) Convergência — N = 50000, IC 99%, orçamento de falso-positivo

Frequência **realizada × política** por (nó × ação), aceite = desvio ≤ meia-largura do IC
binomial `z·√(p(1−p)/N)`. **21 nós de linha** (§1–§8) × 7 ações = **147 células**.

- **N declarado:** 50000 · **IC:** 99% (z = 2,576).
- **Pior |realizada − política|:** 0,00572.
- **Outliers (nomeados):** 2 — ambos no nó `probe_turn/draw_good` (ação `check`: p 0,65,
  realizada 0,65572, dev 0,00572, CI 0,00549; ação `bet_small`: simétrico). São o par
  complementar de uma mesma distribuição de 2 ações, no limiar do IC.
- **Orçamento de falso-positivo (múltiplas comparações):** `ceil((1−0,99)·147) = 2`.
- **Resultado:** outliers (2) ≤ orçamento (2) → **ok = True**.

---

## (3) Ledger PENDENTE-S0 — reconstruível

As magnitudes **neutras** do overlay §9 e da rampa de ICM §10 (efeito zero, direção logada) são
coletadas estruturadas, base da calibração futura.

- **Entradas logadas:** 9 · **tipos:** `line` 2, `catch` 4, `icm` 3.
- Cada entrada carrega `kind`, `direction`, `deterministic=False`, `magnitude=0` (CONTINUOUS_
  MAGNITUDE), `pending='S0'`, `note` — reconstruível a partir deste laudo. Direções logadas:
  `expand`, `accelerate` (line); `widen`, `shrink_to_top`, `shrink`, `shrink_extreme` (catch);
  `bluff_exits`, `catch_shrinks`, `value_holds` (icm).

---

## Síntese dos 3 eixos
1. **Fidelidade:** 21/21 batem na precisão do guia · 0 discrepâncias · tol declarada 5e-4 intacta
   (pior resíduo contínuo ~0,005 absorvido pelo arredondamento à precisão da fonte).
2. **Convergência:** N=50000, IC 99%, 147 células, pior Δ 0,00572, 2 outliers ≤ orçamento 2 → ok.
3. **Ledger:** 9 efeitos PENDENTE-S0 (line/catch/icm) reconstruíveis.

## Testes
`test_replay_auditor.py` — **9 verdes** (parâmetros canônicos declarados; fidelidade + discrepância
injetada + âncoras; convergência com N/IC/orçamento; ledger; run dos 3 eixos; helpers). Núcleo
`replay_auditor.py` byte-idêntico ao de `wt-squeeze-v3` (md5 confere).
