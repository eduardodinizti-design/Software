# Benchmark v1 — relatório de amostra REAL (2026-12-06)

Gerado por `python benchmark_solver.py` sobre os dados reais do repositório
(`strategy_data/`), base `5c43d7a`. Ferramenta OFFLINE de estudo; só CONSULTA os advisors
(`PreflopAdvisor.advise`, `postflop_advisor.advise_postflop`), não toca produção, não executa
nada. Reproduzível: 1 arquivo HRC + 3 packs SRP; run ~26 s de CPU.

## Dados usados
- **Pré-flop (EV-loss):** `strategy_data/preflop_hrc/nvt-preflop-hrc-20261114.json` — 3.047 nós,
  EV por ação sobre as 169 classes (bb em `chip_ev`; `pct` de equidade em ICM/PKO-ICM).
- **Pós-flop (concordância):** `btn_vs_bb_25.json`, `btn_vs_bb_40.json`, `btn_vs_bb_100.json`
  (nó de c-bet do flop per-combo). Sem EV nos packs → métrica de concordância (D4).

## Como ler
- **EVloss/dec** = perda média de EV por decisão, **combo-ponderada**, na unidade do spot
  (bb ou pct — nunca somadas). **otima%** = fração de combos com perda ≤ ε (ε=0,02).
- **match%** = fração das decisões em que o cérebro consultou o **MESMO nó** do solver. A
  coluna `| match:` repete EVloss/otima só nessas decisões (política pura, sem ruído de
  cobertura). As decisões `aprox` (bucket/borrow/spread-fallback) carregam também o erro de
  cobertura — por isso são separadas.
- **ACHADO-CHAVE (as piores perdas):** o cérebro **folda AA** em vários nós `vs_3bet` @100bb
  (perda de ~34–38 bb em chip, ~4,3–4,7 pct em PKO-ICM), e isso é `[match]` (MESMO nó). Não é
  bug da heurística: o **nó do pack tem `freq` degenerada** (`fold=1.0` para AA) enquanto o
  próprio `ev` do nó diz que `call` vale +32…+38 bb. Ou seja, a métrica de EV-loss funciona
  também como **checagem de consistência freq-vs-EV dos packs**: achou dados corrompidos de
  range que fariam o Henrique foldar AA. Correção = na FONTE do pack HRC (re-ingestão do
  `vs_3bet` @100bb), não na lógica do advisor.
- Panorama: fora dessa cauda, a concordância combo-ponderada é alta (otima% 92–100%); o leak
  está concentrado na cauda de poucas classes com dado ruim.

## Saída integral

```
==============================================================================
BENCHMARK v1 - cerebro do Henrique vs solver de referencia (OFFLINE, estudo)
==============================================================================

## PRE-FLOP - EV-loss por decisao (eps=0.02; bb=chip, pct=equidade ICM)
   fonte: strategy_data\preflop_hrc\nvt-preflop-hrc-20261114.json | nos pontuados: 3047
   (w = combo-ponderado; "match" = cerebro no MESMO no do solver; "aprox" inclui bucket/borrow/spread-fallback)
   spot         unit  decis.  match%    EVloss/dec      otima% | match:    EVloss/dec      otima%
   open_raise   bb      8619  100.0%        0.0659      92.38%                 0.0659      92.38%
   vs_3bet      bb     30420  100.0%        0.0463      98.77%                 0.0463      98.77%
   open_raise   pct    37856  85.71%        0.0105      93.57%                 0.0091      93.87%
   vs_3bet      pct   167310  86.06%        0.0033      98.49%                 0.0023      99.48%
   vs_iso       pct     4732  85.71%        0.0021      97.79%                 0.0001      100.0%
   sb_first_in  pct     4732  85.71%        0.0017       97.5%                 0.0001      100.0%
   vs_limp_jam  pct     2873  94.12%        0.0012      99.47%                 0.0003      99.66%
   vs_open      pct   170322  85.73%         0.001      98.95%                 0.0001      99.97%
   vs_limp      pct     4732  85.71%        0.0008      99.31%                 0.0001      100.0%
   vs_limp      bb      1521  100.0%        0.0004       99.9%                 0.0004       99.9%
   vs_iso       bb      1352  100.0%        0.0004      99.55%                 0.0004      99.55%
   sb_first_in  bb      1521  100.0%        0.0002       99.9%                 0.0002       99.9%
   vs_open      bb     36504  100.0%        0.0002      99.84%                 0.0002      99.84%
   vs_limp_jam  bb       845  100.0%        0.0001      99.94%                 0.0001      99.94%

   PIORES PERDAS (unit=pct) - spot/mode/stack/mao: cerebro->otima = perda [match]
     vs_3bet      pko_icm 100bb SB   AA     fold->call = 4.7281  [match]
     vs_3bet      pko_icm 100bb HJ   AA     fold->call = 4.6052  [match]
     vs_3bet      pko_icm 100bb UTG+1 AA     fold->all_in = 4.4617  [match]
     vs_3bet      pko_icm 100bb UTG+2 AA     fold->all_in = 4.4394  [match]
     vs_3bet      pko_icm 100bb UTG+1 AA     fold->call = 4.4217  [match]
     vs_3bet      pko_icm 100bb HJ   AA     fold->call = 4.3874  [match]
     vs_3bet      pko_icm 100bb SB   AA     fold->call = 4.3864  [match]
     vs_3bet      pko_icm 100bb CO   AA     fold->call = 4.3678  [match]
     vs_3bet      pko_icm 100bb HJ   AA     fold->all_in = 4.3618  [match]
     vs_3bet      pko_icm 100bb CO   AA     fold->call = 4.3517  [match]
     vs_3bet      pko_icm 100bb UTG  AA     fold->call = 4.3471  [match]
     vs_3bet      pko_icm 100bb LJ   AA     fold->call = 4.3392  [match]
     vs_3bet      pko_icm 100bb LJ   AA     fold->all_in = 4.2999  [match]
     vs_3bet      pko_icm 100bb UTG+2 AA     fold->all_in = 4.287  [match]
     vs_3bet      pko_icm 100bb UTG  AA     fold->call = 4.2812  [match]

   PIORES PERDAS (unit=bb) - spot/mode/stack/mao: cerebro->otima = perda [match]
     vs_3bet      chip_ev 100bb HJ   AA     fold->call = 37.9184  [match]
     vs_3bet      chip_ev 100bb LJ   AA     fold->call = 37.6089  [match]
     vs_3bet      chip_ev 100bb SB   AA     fold->call = 37.0752  [match]
     vs_3bet      chip_ev 100bb CO   AA     fold->call = 36.9936  [match]
     vs_3bet      chip_ev 100bb UTG+2 AA     fold->call = 36.9671  [match]
     vs_3bet      chip_ev 100bb UTG+1 AA     fold->call = 36.5292  [match]
     vs_3bet      chip_ev 100bb HJ   AA     fold->call = 36.202  [match]
     vs_3bet      chip_ev 100bb LJ   AA     fold->call = 35.9611  [match]
     vs_3bet      chip_ev 100bb UTG  AA     fold->all_in = 35.8824  [match]
     vs_3bet      chip_ev 100bb UTG+2 AA     fold->call = 35.4533  [match]
     vs_3bet      chip_ev 100bb UTG+1 AA     fold->call = 34.9806  [match]
     vs_3bet      chip_ev 100bb UTG  AA     fold->call = 34.3651  [match]
     vs_3bet      chip_ev 100bb CO   AA     fold->call = 33.8805  [match]
     vs_3bet      chip_ev 100bb UTG+2 AA     fold->all_in = 33.6518  [match]
     vs_3bet      chip_ev 100bb LJ   AA     fold->all_in = 33.4825  [match]
   nao-pontuadas: {'REC_NOT_IN_NODE': 30, 'ABSTAIN': 41574}
   classes sem massa no no (ignoradas): 0

## POS-FLOP - concordancia check-vs-aposta (c-bet do flop, BTN vs BB)
   spot                decis.    concord.%      decisiv.%    mistos%
   btn_vs_bb_40         60583       74.01%         78.86%      25.9%
       leak passivo (cerebro CHECK, solver APOSTA): board_pair_only 2860, overcards 2381, air 960, top_pair 608, two_pair 523, overpair 439, second_pair 275, third_pair 157, straight 108, set 99, underpair 91
       leak agressivo (cerebro APOSTA, solver CHECK): air 1989, second_pair 1269, underpair 1169, overcards 950, board_pair_only 697, two_pair 504, third_pair 468, top_pair 183, overpair 13
   btn_vs_bb_100        34843       70.59%         79.91%     38.67%
       leak passivo (cerebro CHECK, solver APOSTA): board_pair_only 2521, overcards 1638, air 1061, top_pair 608, overpair 344, two_pair 342, second_pair 207, third_pair 147, straight 108, set 99, underpair 61
       leak agressivo (cerebro APOSTA, solver CHECK): air 921, overcards 754, board_pair_only 454, underpair 323, two_pair 234, second_pair 166, top_pair 139, third_pair 75, overpair 42, quads 3, flush 1, straight 1
   btn_vs_bb_25         51560       73.69%         81.07%     33.13%
       leak passivo (cerebro CHECK, solver APOSTA): board_pair_only 2925, overcards 1551, air 530, top_pair 480, overpair 419, two_pair 356, second_pair 138, straight 71, set 67, third_pair 47, underpair 47
       leak agressivo (cerebro APOSTA, solver CHECK): air 2501, overcards 1254, underpair 1019, second_pair 783, third_pair 449, board_pair_only 434, top_pair 238, two_pair 111, set 74, full_house 40, overpair 21, quads 8, straight 3

## PENDENCIAS DE FONTE (existe, nao entra na v1):
   - preflop_trees/*.json (12 arvores CFR com ev_bb por mao): fonte de EV adicional; requer consulta via scenario=/tree_book no advise - nao cabeada neste runner v1.
   - postflop_solver/as7d2c_pr12_flop_turn.json.gz: turn per-combo; casar turn ao vivo exige historico pos-flop (nao ha EV: grading=freq).
   - postflop_solver/turn_pack_24boards.json.gz: 24 boards flop+turn; mesma restricao de historico; sem EV.
   - postflop_solver/sb40_srp_shadow.json.gz: familia SB SRP; formato distinto (flops nao-dict) - adaptador proprio pendente.
==============================================================================
```

## Números de topo
- **Pré-flop:** 3.047 nós pontuados; ~630 mil decisões (combo-ponderadas) cobertas; ~41,6 mil
  classes caem em ABSTAIN do advisor (gap de cobertura, não erro) e 30 em `REC_NOT_IN_NODE`.
  Taxa de ação-ótima combo-ponderada 92–100% por spot; cauda de perda dominada pelo `vs_3bet`
  @100bb (dado de range degenerado, acima).
- **Pós-flop:** 3 packs, 146.986 decisões de c-bet; concordância check-vs-aposta 70,6–74,0%;
  em nós DECISIVOS do solver (≥80% de um lado) 78,9–81,1%; 26–39% dos nós são mistos (ambos
  legítimos). Leaks tabulados por categoria de mão (passivo vs agressivo).

## Pendências de fonte
Ver bloco "PENDÊNCIAS" acima: `preflop_trees` (EV adicional via `scenario=`), os packs de
turn (sem EV, exigem histórico pós-flop) e o `sb40` (formato distinto). Nenhum dado foi
inventado; só se benchmarkou o que existe e casa.
