# Relatório — Laboratório L1 (modo consulta de cenário) — 2026-12-14

Branch `lab/l1-consulta-cenario` (a partir da **main**). Consulta o motor REAL da main em modo leitura — **sem clique, sem mesa, zero toque na decisão viva**.

Três colunas por cenário: **(1)** equity range×range (Monte Carlo, reusa `preflop_equity.equity_vs_range`); **(2)** guia_base / referência do nó com proveniência; **(3)** decisão do motor real. A diferença (3)×(2) é **nomeada**.

## Achado de proveniência (importante p/ a Camille)

- `exemplos_posflop.jsonl` e `tabelas_solver.json` **não existem em git algum** (nem na main nem noutras branches). Na **main**, os módulos de referência pós-flop (`postflop_cbet_bb` etc.) **também não existem** — vivem em arquivos untracked da branch de trabalho. Logo, **a coluna (2) pós-flop é GAP** nesta consulta sobre a main. É dependência declarada: sem o guia_base exportado, a referência pós-flop é papel.

- O **loader do guia_base** e a cadeia de proveniência (SOLVER→HEURÍSTICA→GAP) estão implementados e provados em teste (`test_laboratorio_l1.py`, fixture sintético) — prontos p/ quando os arquivos reais forem exportados.

- **Pré-flop**: a coluna (2) vem do **nó do NVT Range Lab consultado pelo motor** (o pack), com proveniência (validado=SOLVER/Nash × aproximação).

- Pack carregado: `C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json`.


---

## 1) C-BET IP (flop A72 seco, hero=PFR)

- **(1) Equity range×range (MC):** 46.1% (hero range, 17 combos vilão, 1200 iters/combo)
- **(2) guia_base / referência:** — · proveniência=**GAP** · fonte=—
  - nota: guia_base ausente para este nó (tabelas_solver.json/exemplos_posflop.jsonl não encontrados; sem módulo heurístico)
- **(3) Motor real (consulta):** rec=check; status=ADVICE; caveats=[EXPLORATORY_NOT_FOR_EXECUTION, POSTFLOP_HEURISTIC_NO_SOLVER, SINGLE_FRAME_NO_VILLAIN_MODEL, HERO_HAS_INITIATIVE]
- **Diferença (3)×(2) — NOMEADA:** `REFERÊNCIA_INDISPONÍVEL` — (2) indisponível (guia_base ausente para este nó (tabelas_solver.json/exemplos_posflop.jsonl não encontrados; sem módulo heurístico)) — diferença não computável

## 2) CHECK-RAISE (flop 9h6s2c, hero OOP com OESD+)

- **(1) Equity range×range (MC):** 34.9% (hero range, 25 combos vilão, 1200 iters/combo)
- **(2) guia_base / referência:** — · proveniência=**GAP** · fonte=—
  - nota: guia_base ausente para este nó (tabelas_solver.json/exemplos_posflop.jsonl não encontrados; sem módulo heurístico)
- **(3) Motor real (consulta):** rec=call; status=ADVICE; caveats=[EXPLORATORY_NOT_FOR_EXECUTION, POSTFLOP_HEURISTIC_NO_SOLVER, SINGLE_FRAME_NO_VILLAIN_MODEL, VILLAIN_HAS_INITIATIVE]
- **Diferença (3)×(2) — NOMEADA:** `REFERÊNCIA_INDISPONÍVEL` — (2) indisponível (guia_base ausente para este nó (tabelas_solver.json/exemplos_posflop.jsonl não encontrados; sem módulo heurístico)) — diferença não computável

## 3) PROBE turn (flop checado, hero OOP top pair)

- **(1) Equity range×range (MC):** 86.8% (hero range, 24 combos vilão, 1200 iters/combo)
- **(2) guia_base / referência:** — · proveniência=**GAP** · fonte=—
  - nota: guia_base ausente para este nó (tabelas_solver.json/exemplos_posflop.jsonl não encontrados; sem módulo heurístico)
- **(3) Motor real (consulta):** rec=bet; status=ADVICE; caveats=[EXPLORATORY_NOT_FOR_EXECUTION, POSTFLOP_HEURISTIC_NO_SOLVER, SINGLE_FRAME_NO_VILLAIN_MODEL, AGGRESSOR_UNKNOWN]
- **Diferença (3)×(2) — NOMEADA:** `REFERÊNCIA_INDISPONÍVEL` — (2) indisponível (guia_base ausente para este nó (tabelas_solver.json/exemplos_posflop.jsonl não encontrados; sem módulo heurístico)) — diferença não computável

## 4) SQUEEZE pré-flop (CO open + BTN call, hero BB)

- **(1) Equity range×range (MC):** 52.6% (hero range, 36 combos vilão, 1200 iters/combo)
- **(2) guia_base / referência:** three_bet 100% · proveniência=**SOLVER** · fonte=NVT Range Lab (pack) — nó consultado pelo motor
  - nota: proveniência do nó: SOLVER/Nash (authority=None)
- **(3) Motor real (consulta):** rec=three_bet; status=ADVICE; validated=True; caveats=[EXPLORATORY_NOT_FOR_EXECUTION, NVT_REFERENCE_SHORT_STACK_ONLY, AGGRESSOR_INFERRED_CO, MULTIWAY_1_CALLERS_APPROX_VS_OPEN]
- **Diferença (3)×(2) — NOMEADA:** `COINCIDE` — motor (three_bet) coincide com o topo da referência (three_bet)

## 5) CALL-OFF PKO (vilão coberto open-shove 12bb, hero A9o, bounty)

- **(1) Equity range×range (MC):** 43.3% (hero range, 194 combos vilão, 1200 iters/combo)
- **(2) guia_base / referência:** fold 100%, call 0% · proveniência=**HEURÍSTICA** · fonte=pot-odds chipEV (eq 0.442 vs req 0.449) × range Nash de shove
  - nota: referência chipEV pura (sem bounty): paga só se equity >= pot odds
- **(3) Motor real (consulta):** rec=call; status=ADVICE; validated=False; caveats=[EXPLORATORY_NOT_FOR_EXECUTION, CALLOFF_SYNTH_VS_OPEN_SHOVE, VILLAIN_RANGE_NASH_OPEN_SHOVE_12BB, PKO_BOUNTY_OVERLAY_10BB]
- **Diferença (3)×(2) — NOMEADA:** `DIVERGE` — motor call ONDE a referência tem topo fold (dist {'call': 0.0, 'fold': 1.0}) — divergência de ação

---

### Síntese p/ a Camille

- Lab consulta o motor real da main sem tocá-lo; as 3 colunas são montadas por cenário e a diferença (3)×(2) é rotulada (COINCIDE / SEGUE_TOPO_COLAPSANDO / DIVERGE / REFERÊNCIA_INDISPONÍVEL).

- **Dependência #1:** exportar o guia_base pós-flop (`exemplos_posflop.jsonl` + `tabelas_solver.json`) e trazer os módulos de referência pós-flop p/ a main — sem isso a coluna (2) pós-flop é GAP (3 dos 5 nós aqui).

- **Pré-flop** já entrega as 3 colunas: equity MC + nó do Range Lab (proveniência) + motor real. O call-off PKO mostra a diferença chipEV×motor com bounty.

- Equity do call-off PKO (cenário 5): hero 0.442 vs limiar pot-odds 0.449.
