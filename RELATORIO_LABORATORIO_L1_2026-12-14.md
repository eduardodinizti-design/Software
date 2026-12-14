# Relatório — Laboratório L1 (modo consulta de cenário) — 2026-12-14

Branch `lab/l1-consulta-cenario` (a partir da **main**). Consulta o motor REAL da main em modo leitura — **sem clique, sem mesa, zero toque na decisão viva**.

Três colunas por cenário: **(1)** equity range×range (Monte Carlo, reusa `preflop_equity.equity_vs_range`); **(2)** guia_base / referência do nó com proveniência; **(3)** decisão do motor real. A diferença (3)×(2) é **nomeada**.

## Proveniência da coluna (2) — fechamento do L1

- **GAP pós-flop FECHADO**: `guia_base/` (export do Oráculo) foi pousado na **main** (`tabelas_solver.json` + `exemplos_posflop.jsonl` + `regras_multiway.json`). Esta re-execução preenche a coluna (2) dos 3 cenários pós-flop **a partir dos dados**, com proveniência anexada.

- **Cadeia de resolução no schema real** (`laboratorio_l1.GuiaBase.resolve_query`): (a) tabela SOLVER por capítulo/textura (`tabelas_solver.json[cap][tabela]` -> linha pela textura do board) -> **SOLVER**; (b) exemplos por situação (`exemplos_posflop.jsonl`) agregados -> **HEURÍSTICA(exemplo)**; (c) senão GAP. Cada mapeamento carrega sua **APROXIMAÇÃO nomeada** (posição/size/classe), não suavizada.

- **Pré-flop**: a coluna (2) vem do **nó do NVT Range Lab consultado pelo motor** (o pack), com proveniência (validado=SOLVER/Nash × aproximação).

- Pack carregado: `C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json`.


---

## 1) C-BET IP (flop A72 seco, hero=PFR)

- **(1) Equity range×range (MC):** 46.1% (hero range, 17 combos vilão, 1200 iters/combo)
- **(2) guia_base / referência:** bet_grande 71%, bet_pequeno 26%, check 3% · proveniência=**SOLVER** · fonte=tabelas_solver.json: cap2_cbet_em_posicao/40bb_cbet_BTN_por_textura/linha=A-alto
  - nota: pequena = 35% do pote, grande = 55%; BTN vs BB, 100 flops · APROX: tabela BTN 40bb (posição mais próxima; cenário é CO)
- **(3) Motor real (consulta):** rec=check; status=ADVICE; caveats=[EXPLORATORY_NOT_FOR_EXECUTION, POSTFLOP_HEURISTIC_NO_SOLVER, SINGLE_FRAME_NO_VILLAIN_MODEL, HERO_HAS_INITIATIVE]
- **Diferença (3)×(2) — NOMEADA:** `DIVERGE` — motor check ONDE a referência tem topo bet_grande (dist {'check': 0.03, 'bet_pequeno': 0.26, 'bet_grande': 0.71}) — divergência de ação

## 2) CHECK-RAISE (flop 9h6s2c, hero OOP com OESD+)

- **(1) Equity range×range (MC):** 34.9% (hero range, 25 combos vilão, 1200 iters/combo)
- **(2) guia_base / referência:** call 44%, fold 35%, raise 21% · proveniência=**SOLVER** · fonte=tabelas_solver.json: cap6_checkraise_BB_SB/40bb_BB_contra_cbet_35pct_por_textura/linha=Baixo (9 ou menos)
  - nota: APROX: size ~2bb em pote 6 = 33% (~tabela c-bet 35%); BB vs CO
- **(3) Motor real (consulta):** rec=call; status=ADVICE; caveats=[EXPLORATORY_NOT_FOR_EXECUTION, POSTFLOP_HEURISTIC_NO_SOLVER, SINGLE_FRAME_NO_VILLAIN_MODEL, VILLAIN_HAS_INITIATIVE]
- **Diferença (3)×(2) — NOMEADA:** `SEGUE_TOPO_COLAPSANDO` — motor segue o TOPO (call) mas COLAPSA a mistura da referência {'call': 0.44, 'raise': 0.21, 'fold': 0.35} para ação pura

## 3) PROBE turn (flop checado, hero OOP top pair)

- **(1) Equity range×range (MC):** 86.8% (hero range, 24 combos vilão, 1200 iters/combo)
- **(2) guia_base / referência:** bet 89%, check 11% · proveniência=**HEURÍSTICA** · fonte=exemplos_posflop.jsonl: situação~'fala no turn', 44 exemplos (prov subjacente: SOLVER)
  - nota: distribuição agregada de exemplos (peso=frequencia ou contagem) · APROX: probe = flop check-check, hero BB fala no turn (exemplos agregados por situação; freq ausente -> contagem; não filtrado por classe exata do hero)
- **(3) Motor real (consulta):** rec=bet; status=ADVICE; caveats=[EXPLORATORY_NOT_FOR_EXECUTION, POSTFLOP_HEURISTIC_NO_SOLVER, SINGLE_FRAME_NO_VILLAIN_MODEL, AGGRESSOR_UNKNOWN]
- **Diferença (3)×(2) — NOMEADA:** `COINCIDE` — motor (bet) coincide com o topo da referência (bet)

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

- **Dependência #1 RESOLVIDA:** `guia_base/` está na main; os 3 nós pós-flop têm a coluna (2) preenchida a partir dos dados (2 SOLVER + 1 HEURÍSTICA/exemplo).

- **Divergência pós-flop a destacar (nomeada, não suavizada):** no cenário 1 (c-bet IP, A72 seco), o motor **CHECA** onde a referência SOLVER aposta ~97% (bet_grande 71% + bet_pequeno 26%). É a passividade pós-flop conhecida, agora medida contra o solver.

- **Pré-flop** já entrega as 3 colunas: equity MC + nó do Range Lab (proveniência) + motor real. O call-off PKO mostra a diferença chipEV×motor com bounty.

- Equity do call-off PKO (cenário 5): hero 0.442 vs limiar pot-odds 0.449.
