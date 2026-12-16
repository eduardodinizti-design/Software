# F13 — Sourcing de solver OF-2 / OF-3 (OFFLINE, SÓ DADOS)

**Frente:** F13 — sourcing de solver. **Worktree:** `_wt_f13` · branch `frente/f13-sourcing-solver`.
**Escopo (Regra 9):** PRODUZIR a base de dados (packs) para as duas classes de nó que o F10 marcou PENDENTES
por falta de base de solver — **OF-2** (pote de 3bet, SPR~1,2) e **OF-3** (draws/air por equity/implied-odds por
combo). **Zero política escrita no motor.** Nada arma, nada é wired na decisão. Procedência rotulada POR ITEM;
tudo que o solver local não cobre vira **LACUNA/PENDENTE explícita — sem fabricar número.**

> Insumo: `_wt_f10/docs/frentes_1612/F10_PACOTE_OVERFOLD_POSFLOP_2026-12-16.md` (§2 classes fora do pacote v1;
> §5.3 "OF-2 e OF-3 só avançam com base de solver dedicada — não inventar número").

---

## 0. Restrição de sourcing (honestidade)

**Não há binário TexasSolver / estudo CFR de pote 3bet nesta worktree.** Os packs de solver que já existem em
`strategy_data/postflop_solver/` (`btn_vs_bb_*`, `as7d2c_pr12_*`, `sb40_srp_*`) são **todos de pote single-raised
(SRP)**, importados de estudos externos por `import_texas_srp.py` — **nenhum cobre pote de 3bet nem mix por combo
de draw**. Portanto:

- **Não produzi nenhuma frequência GTO nova de CFR.** Isso seria fabricar.
- O que **dá para produzir sem fabricar** eu produzi: (a) a **decisão + limiar do GUIA** para OF-2 (o corpus já
  carimba "SPR ~1,2"); (b) **equity real por enumeração** para OF-3, usando o avaliador próprio do projeto.
- O que o solver local **não cobre** está listado em **§4 (LACUNAS)**.

---

## 1. OF-2 — pote de 3BET, SPR~1,2 (commit-or-fold)

**Pack:** `strategy_data/postflop_solver/of2_3bet_spr_guide.json` — schema `nvt-of2-3bet-spr-guide.v1`,
`grading="guide_decision"` (decisão do guia, **não** frequência GTO).

**Config do nó (registrada no pack):** `pot_type=three_bet`; `street=FLOP`; `spr_target_of2=[1.2,1.5]`;
`pot_bb_flop=18.0` (de `scorecard_guia_posflop.POT_3BET`, com SPR~1,2 declarado pelo guia); família = squeeze
(3bettor vs open).

**Fonte / procedência (por item):** seção `squeeze` do corpus `fixtures/guia_posflop_fixtures.json`. Cada entry
carrega `corpus_index`, `board`, `hero_hand`, `spr_bucket`, `guide_action`, `guide_note` (o limiar textual) e
`provenance = "GUIA corpus ... idx=N secao=squeeze"`. **Zero fabricação** — transcreve a decisão e o limiar que o
guia já enuncia.

**Conteúdo:**
- `entries_of2_spr_low` — **15 nós** SPR~1,2/1,5 (o alvo OF-2). Ações do guia: **all_in 7, call 6, check_fold 2.**
- `entries_all_squeeze_context` — os **43** nós squeeze (inclui a linha do agressor e o degrau SPR~3, p/ contexto).

**Limiares de equity que o próprio guia enuncia** (campo `equity_thresholds_from_guide`):
- par baixo / A-high: **~17–20%** (notas idx 1461/1480/1487);
- draw enfrentando o shove: **odds contra ~25–33% são boas** (notas idx 1466/1483).

Ou seja, o guia trata OF-2 como **commit-or-fold por classe de mão**: top pair+/segundo par com SPR baixo →
all-in; par baixo/A-high/draw → call se a equity cobre ~17–33%; board que esmaga o range do squeeze (baixo/
conectado) com air → check-fold.

**LACUNA OF-2 (no pack, campo `LACUNA`):**
- `cfr_frequency_per_combo` — **PENDENTE**: o **mix GTO** (frequência call/fold por combo perto do limiar) exige
  um estudo CFR de pote 3bet que **não existe localmente**. O guia dá a decisão e o limiar, não o mix per-combo.
- `range_do_vilao_per_combo` — **PENDENTE**: o corpus dá a classe de mão + ação, não o range ponderado do 3bettor.

---

## 2. OF-3 — draws / air por equity / implied-odds por combo

**Pack:** `strategy_data/postflop_solver/of3_draw_equity.json` — schema `nvt-of3-draw-equity.v1`,
`grading="equity"`.

**Método (registrado no pack, campo `method`):**
- **equity:** enumeração Monte Carlo com o **avaliador próprio do projeto** `preflop_equity.eval7` (avaliador exato
  de 7 cartas) via `preflop_equity.equity_vs_range`, **semente fixa** (`iters=40000, seed=0`) → determinístico.
  **REUSO** do motor de equity existente (Regra 2), não duplico pipeline.
- **required_equity (pot-odds):** `preflop_equity.required_equity(to_call, pot)` = `to_call/(pot_na_mesa+to_call)`.
- cada combo traz `equity_mc_spread_pp` (|seed0 − seed1|, ~±0,3pp) como prova de estabilidade do Monte Carlo.

**Preços do nó (campo `prices`)** — batem com o F10 (`f/(1+2f)`):

| Preço | fração aposta | pot_odds | fonte |
|---|---|---|---|
| srp_small | 1/3 | **0,20** | F10 nó bluff-catch SRP |
| srp_half | 0,5 | **0,25** | F10 nó bluff-catch SRP |
| srp_big | 0,6 | **0,273** | F10 (pot_odds~0,284) |
| 3bet_shove_spr1.2 | shove | **0,30** | guia squeeze SPR~1,2 (odds ~25–33%) |

**Config por board (registrada):** 4 boards **ancorados em fixtures reais** do corpus (`anchor_corpus`) + no nó
OF-3 do F10; `villain_value_range_declared` (rótulos de mão) + `villain_combos_count`. **21 combos** de draw/air.

**Procedência por combo (campo `provenance`):**
- `equity` = **ENUMERAÇÃO** (preflop_equity, iters/seed registrados) — número **real** dado o input.
- `villain_range` = **PREMISSA DECLARADA** por nós (range de valor/commit do vilão no board) — **NÃO é range GTO
  de solver**. Rótulo honesto: a equity é real; a escolha do range não é GTO.
- `rule_of_2_and_4` = cross-check do guia (heurística de outs), não usado como número do pack.

**Auto-auditoria:** cada combo traz `hero_flop_category` (0=carta alta, 1=par). Todos os 21 combos draw/air são
**categoria 0** — nenhum "draw" é mão feita mal rotulada (o teste trava isso).

**Leitura do dado (equity vs limiar, descritiva — NÃO é política):** no shove SPR~1,2 (pot_odds 0,30) a equity
separa limpo: nut/flush draw (~34–42%), OESD (~29–33%) e combo draw (~52–54%) **cobrem** → pagar; two-overcards
(~12–21%) e air (~3–10%) **não cobrem** → foldar. Isso **confere** com o guia (draw paga SPR~1,2; air folda) — mas
é só o dado de equity×limiar, **não** o mix nem uma decisão wired.

**LACUNA OF-3 (no pack, campo `LACUNA`):**
- `villain_range_gto` — **PENDENTE**: range do vilão é premissa declarada, não saída de CFR.
- `mix_frequency` — **PENDENTE**: frequência GTO call/fold quando `equity ≈ pot-odds` exige CFR per-nó.
- `turn_river_runout` — **PENDENTE**: equity é all-in até o showdown; linha por carta de turn/river não destilada.

---

## 3. Como uma política futura consumiria (nota de consumo)

> **Nenhuma destas conexões existe hoje.** São o contrato de consumo para quando o Eduardo autorizar (§7).

- **OF-2:** ler `guide_action` por `(classe de mão, spr_bucket)` como commit-or-fold, e cruzar a equity do combo
  (pack OF-3 / enumerador) contra o limiar `~17–33%` de `equity_thresholds_from_guide`. O mix per-combo fica
  **em aberto** até o CFR de 3bet (LACUNA §4).
- **OF-3:** ler `equity_vs_declared_value_range` por combo e comparar com `pot_odds_required` do preço do nó
  (`equity_covers_potodds` / `margin_pp`) para a decisão de pagar draw/air por implied-odds; aplicar
  `implied_odds_note` (SPR~1,2 → implied-odds ~0, commit-or-fold; SRP flop → implied-odds positivas p/ draws nut).
- Ambos os packs seguem o padrão dos packs SRP existentes (JSON em `strategy_data/postflop_solver/`,
  `schema`/`grading`/`context`, `execution` nunca ligada) — consumo por um sidecar de **sombra**, como o F10.

---

## 4. LACUNAS consolidadas (o que o solver/guia NÃO cobriu)

| Item | Classe | Status | O que o guia cobre |
|---|---|---|---|
| Mix GTO call/fold por combo (3bet) | OF-2 | **PENDENTE (CFR)** | decisão commit-or-fold + limiar ~17–33% |
| Range ponderado do 3bettor por combo | OF-2 | **PENDENTE (CFR)** | classe de mão + ação (sem pesos) |
| Range GTO do vilão (draws) | OF-3 | **PENDENTE (CFR)** | — (usamos premissa declarada; equity é real) |
| Frequência de mix perto do limiar | OF-3 | **PENDENTE (CFR)** | equity×pot-odds (limiar), não o mix |
| Runout turn/river por carta | OF-3 | **PENDENTE** | equity all-in até showdown (agregado) |

**Para fechar as LACUNAS** é preciso rodar um estudo CFR (TexasSolver) de **pote de 3bet SPR~1,2** (ranges do
squeeze declarados, 22bb efetivos, menu do nosso slider) e destilar com um irmão do `import_texas_srp.py`. Sem o
binário/estudo, **não há número a fabricar** — fica PENDENTE.

---

## 5. Arquivos (prova de motor intocado)

**Criados (offline; nenhum importado pelo caminho vivo):**
- `f13_sourcing_of2_of3.py` — gerador (lê o corpus = dado; usa `preflop_equity` = matemática pura; escreve os 2
  JSON). `python f13_sourcing_of2_of3.py` gera; `--check` valida schema/round-trip.
- `strategy_data/postflop_solver/of2_3bet_spr_guide.json` — pack OF-2 (guia).
- `strategy_data/postflop_solver/of3_draw_equity.json` — pack OF-3 (equity enumerada).
- `test_f13_sourcing.py` — 11 testes (schema, round-trip, LACUNA declarada, equity∈[0,1], nenhum draw=mão feita,
  ordenação de equity, pot-odds, e **pureza**: o gerador não importa motor/estado/executor).
- `docs/frentes_1612/F13_SOURCING_SOLVER_OF2_OF3_2026-12-16.md` (este).

**NÃO tocados (caminho vivo):** `suprema_agente.py`, `suprema_state.py`, `table_advisor.py`,
`postflop_advisor.py`, `commit_authority.py`, executor/clique — e nenhum flag/kill-switch. `preflop_equity.py` foi
só **importado** (não alterado). Nada está wired em decisão nenhuma.

---

## 6. O que precisa de decisão do Eduardo (§7)

1. **Rodar o CFR de 3bet SPR~1,2?** É o único caminho para fechar o mix per-combo de OF-2/OF-3 sem fabricar.
   Precisa do binário TexasSolver + configs (ranges do squeeze, 22bb, menu do slider) — fora desta worktree.
2. **A premissa de range de OF-3** (range de valor do vilão por board) é nossa, declarada — homologar ou
   substituir pela saída do CFR quando houver.
3. **Armar qualquer consumo** destes packs (sidecar de sombra) segue §7 + palavra do Eduardo — **fora desta
   frente**. Aqui é só a base de dados.
