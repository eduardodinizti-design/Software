# F3 — Pacotes de integração + mapas de consumo + medição por pacote (trilho SOMBRA)

**Frente:** F3 — Cérebro pós-flop OFFLINE. **Worktree:** `_wt_f3_posflop` · branch `frente/f3-cerebro-posflop-offline`.
**Escopo (Regra 9):** trilho SOMBRA pós-flop (sidecars `*_shadow`/spec + auditor de replay). **ZERO** alteração no
caminho vivo. Este documento **LÊ** o vivo e **MEDE** offline; não arma nada, não muda `recommended` de módulo nenhum.
Armar família = §7 + palavra do Eduardo, FORA desta frente.

> Honestidade de precedência: parte das famílias **já foi armada** pelo Eduardo em passos anteriores (03/12 e
> homologações de 15/12). Este doc **documenta o estado real** (o que já dirige a advice e o que segue sombra pura) e
> **mede** cada pacote. Não propõe armar nada; onde aponta próximo passo, é PENDÊNCIA (§7 + Eduardo).

---

## 0. Como a advice pós-flop é montada hoje (ground truth do código)

Dois pontos de montagem, lidos do vivo (sem tocar):

1. **`postflop_advisor.advise_postflop(...)`** — núcleo heurístico EXPLORATÓRIO. Calcula `_advise_postflop_impl` e, em
   seguida, aplica `_apply_postflop_overrides(...)` (kill-switch `NVT_POSFLOP_ARM`, default `1`). Toda saída carrega
   `execution_allowed=False`; o pós-flop só executa no vivo pelo carve-out de autoridade (`commit_authority.py`), fora
   desta frente.
2. **`table_advisor._attach_solver_shadow(...)`** — overlay dos pacotes de SOLVER sobre a advice já pronta.

A ordem/precedência efetiva (quem reescreve `recommended`, quem só anexa) está na tabela da §1.

---

## 1. Pacotes de integração das famílias (ordem · precedência · invariância)

Legenda de **estado**: `ARMADA` = reescreve `recommended` (pode alimentar o plano/clique vivo via carve-out);
`DIRIGE-advice` = reescreve `recommended` **mas** mantém `execution_allowed=False` (homologada, não clica);
`SOMBRA-pura` = só anexa campo `*_shadow` + caveats, nunca toca `recommended`.

| # | Família | Módulo | Ponto de entrada | Estado | Precedência / gate |
|---|---------|--------|------------------|--------|--------------------|
| 1 | Anti-spew 2-pares contrafeitos | `postflop_antispew` | `advise_postflop` → `_apply_postflop_overrides` | **ARMADA** (downgrade só: raise/all-in→fold/call/check) | Roda **1º**; vence o range-bet (downgrade tem prioridade). Direção segura (reduz agressão). |
| 2 | Range-bet do PFR (c-bet pequeno) | `postflop_rangebet_shadow` | idem, logo após anti-spew | **ARMADA** (check→bet ~33%) | Só se anti-spew não disparou, `recommended=='check'` e `hero_in_position is not False` (trava pós-cbet_oop 15/12). |
| 3 | Solver c-bet BTN vs BB 25bb | `solver_cbet_shadow` | `table_advisor._prefer_solver_on_covered_spot` | **DIRIGE-advice** (nó `agg` per-combo DECISIVO) | Autoridade na faixa 20-30bb. Nó misto e lado `def` (agregado) ficam como GUIA. `execution_allowed=False`. |
| 4 | Solver IP vs BB SRP deep 40/100bb | `solver_srp_shadow` | `table_advisor._prefer_solver_srp` | **DIRIGE-advice** fora da faixa do #3 | Cede ao #3 quando `solver_shadow` presente (sem conflito). Só flop, lado `agg`, per-combo decisivo. Turn = só guia. |
| 5 | Cross-check PR#12 As7d2c | `solver_pr12_shadow` | `table_advisor` (flop BTN) | **SOMBRA-pura** | Só anexa `solver_shadow_pr12` + caveat; 2ª referência, não dirige. |
| 6 | Cross-check SB×BB 40bb | `solver_sb40_shadow` | `table_advisor` (flop SB OOP) | **SOMBRA-pura** | Amostragem incremental/parcial; só anexa `solver_shadow_sb40`. |
| 7 | Defesa barata (anti-over-fold) | `postflop_cheap_defense` | `attach_cheap_defense_shadow` (sombra) | **SOMBRA-pura** | A INTENÇÃO já vive no núcleo (`CHEAP_POT_ODDS_FLOOR_CALL`, piso `pot_odds≤0.15`); o módulo é a versão medível standalone. |

**Invariância fail-closed verificada (lida, não alterada):**
- Todo família de SOMBRA-pura (5,6,7) nunca toca `recommended`/`sizing`/plano — só campo `*_shadow` + caveats.
- As que DIRIGE-advice (3,4) reescrevem `recommended` **e reafirmam `execution_allowed=False`** no mesmo ponto —
  homologadas como GUIA, nunca como clique. Preservam a leitura da heurística em `heuristic_recommended`.
- As ARMADAS (1,2) são as únicas que podem alimentar clique vivo (pelo carve-out de autoridade, fora do F3). O
  anti-spew só reduz agressão; o range-bet é gated a IP.

**Pendências de integração (§7 + Eduardo — NÃO feitas aqui):**
- Promover `postflop_cheap_defense` de sombra para DIRIGE-advice exigiria homologação dedicada (o núcleo já cobre o
  caso barato; medir se o módulo diverge do núcleo antes de qualquer arme).
- Ampliar `solver_srp_shadow`/`sb40` quando os packs crescerem (amostragem incremental) — sem tocar o módulo nem o
  cérebro, por construção.

---

## 2. Motores-guia como mapas de consumo da base (por spot pós-flop)

Como o cérebro consome cada fonte, por nó. Tudo READ-ONLY sobre a base; a decisão final é do núcleo + camadas da §1.

- **Ranges (pré-flop → pós-flop):** o núcleo recebe `villain_range` opcional e, com `narrow_range`, estreita o range
  pré para o range de continuação no board (`postflop_eval.narrow_to_continuation`) antes do Monte Carlo
  (`preflop_equity.equity_vs_range`, semente fixa → determinístico). Sem range → cai na regra do 2-e-4 / tiers +
  `_CALL_HAIRCUT` (deságio por usar range pré não estreitado).
- **Solver (por spot/stack/sizes):** consumo por PACK, casado por contexto exato:
  - `btn_vs_bb_25` → `solver_cbet_shadow.lookup` (flop, single-raised, BTN vs BB ~25bb, 100 flops por isomorfismo).
  - `btn_vs_bb_40/100` → `solver_srp_shadow.lookup` (flop+turn, família POS_FAMILY IP vs BB, empresta bucket vizinho).
  - `As7d2c` (PR#12) e `sb40_srp` → cross-checks per-combo (flop/turn), sombra pura.
  - Sizes dos packs já no vocabulário do slider (1/3, 1/2, 2/3, all-in); turn carrega nota de Plano Geométrico por SPR.
- **Corpus-guia (teoria codificável):** o guia pós-flop (1826 ex) e multiway (135 ex) entram como **régua de
  homologação** (scorecard), não como tabela consultada em tempo de decisão — a decisão é heurística; o corpus mede a
  concordância por família/rua/ação e expõe passividade/over-fold.

---

## 3. Medição por pacote (auditores de replay, offline, números reais)

Ferramentas: `auditar_postflop_total.py`, `postflop_homologation.py`, `scorecard_guia_posflop.py`,
`auditar_roteamento.py`, `replay_suprema_raw.py`. Rodadas em 2026-12-16 nesta worktree.

### 3.1 Cobertura absoluta (nunca ABSTÉM) — `auditar_postflop_total.py`
**17.472 situações enumeradas · ABSTÉM = 0 (0,0%).** Toda situação pós-flop devolve ação (Lei "não pode haver abstém").

### 3.2 Pacote c-bet BTN vs BB 25bb — `postflop_homologation.py` (solver como oráculo)
- Concordância CHECK-vs-APOSTA (todos os nós): **73,47%** (37882/51560).
- Concordância em nós **DECISIVOS** do solver (≥80% um lado): **82,62%** (28484/34478).
- Nós mistos do solver (ambos plausíveis): 17082 (33,13%).
- Matriz solver→heurística: `bet→bet 34103 · bet→check 5366 · check→bet 8312 · check→check 3779`.
- Leitura: o leak residual é mais **agressivo** (check→bet 8312) que passivo (bet→check 5366) nos nós decisivos — por
  isso o pacote #3 (§1) foi homologado para **dirigir** a advice nesses nós (a heurística crua acerta ~42% no recorte
  per-combo decisivo que o `_prefer_solver_on_covered_spot` substitui).

### 3.3 Corpus do guia (1826 ex) — `scorecard_guia_posflop.py`
Concordância geral: **64,1%** (1171/1826) · ABSTAIN = 0.
- Passividade total (guia AGGRO → advisor check/fold): **24,7%** (215/871).
- Over-fold (guia CALL → advisor FOLD): **47,0%** (86/183) — o ponto fraco sistêmico.

| Section | % | | Section | % |
|---------|-----|---|---------|-----|
| cbet_oop | 83,7 | | cbet_vs_sb | 68,3 |
| delayed_cbet | 78,4 | | squeeze | 67,4 |
| multiway | 76,3 | | triple_barrel | 62,2 |
| cbet_ip | 73,5 | | float | 58,4 |
| bet_check_bet | 73,1 | | **bluff_catch** | **43,7** |
| blind_war | 73,0 | | | |
| probe | 70,1 | | | |

Por ação do guia: all_in 93,1 · fold 73,7 · bet 73,3 · raise 71,4 · check_fold 65,2 · check 64,4 · check_raise 63,4 ·
check_call 46,3 · **call 28,4**. Por rua: FLOP 64,0 · TURN 64,4 · RIVER 64,2 (estável).

**Leak dominante:** `bluff_catch` (43,7%) + ação `call` (28,4%) = over-fold de bluff-catchers. É exatamente o alvo da
família #7 (`postflop_cheap_defense`) e do piso `CHEAP_POT_ODDS_FLOOR_CALL` do núcleo. Os desvios `AGGRO→FOLD` do
corpus são majoritariamente check-raise/raise semi-blefe de underpair+draw em `float`/`bluff_catch` — nós onde o
núcleo exige read de vilão foldável (gate homologado 15/12) que o corpus assume presente.

### 3.4 Roteamento pré→pós — `auditar_roteamento.py`
Buckets de stack cobertos por nó/modo estão íntegros (open_raise/shove, vs_open/shove, 3bet_shove, vs_3bet em
chip_ev/pko/icm/pko_icm). Sem furo de bucket no recorte auditado.

### 3.5 Replay de frames REAIS — `replay_suprema_raw.py`
Fonte: `docs/laudo_suprema_1512/evidence_fase5_2026-12-15/suprema_raw.jsonl` (769 eventos; sessão 15/12).
- **25 decisões** capturadas (14 pré-flop, 11 pós-flop), **0 erro** de feed/decide, 1 room efetivo.
- Pós-flop: **check 8 (73%) · fold 2 (18%) · raise 1 (9%)** → agressão 9%. Oponentes 2-3 (realista, não 7).
- Único spot agressivo = **T9s straight em AcQsJhKd (turn, CO, 2 opp) → raise** (VALUE, `TURN_CARD_COMPLETES_STRAIGHT`).
  Confere como melhora, não spew.
- **Engajamento dos pacotes de solver neste dump = ZERO:** nenhum frame casou `solver_cbet_shadow`/`srp` (spots
  multiway e/ou fora de BTN-vs-BB e stacks MTT profundos, fora dos packs 25/40/100bb HU). `cheap_call_shadow` também
  não disparou (não houve par feito a preço barato na amostra). As famílias que tagearam foram `cbet_vs_bb`,
  `cbet_oop`, `turn_barrel`, `river` (núcleo heurístico).

---

## 4. Lacunas de dados (honestidade)

- **1 só dump de frames reais** com conteúdo pós-flop (769 eventos → 11 decisões pós-flop). Não existe
  `logs/suprema_raw/*.jsonl` nesta worktree; a única fonte viva é a de evidência do laudo 15/12. Medição de pacote
  sobre frames reais é, portanto, **anedótica** (amostra pequena, HU/solver não engajou).
- `decisoes_repo.jsonl` (5257 linhas) e `decisoes_internal.jsonl` (23) existem mas são **saídas** de decisão, não
  frames crus roteáveis — servem para auditoria de divergência de execução, não para re-rodar o cérebro.
- **PPPoker:** `pppoker_replay.py` + `test_pppoker_replay.py` verdes, mas sem dump cru de PPPoker nesta worktree.
- Para medir os pacotes de solver sobre frames reais é preciso **capturar sessões HU em faixa 25/40/100bb** (ou
  spots BTN-vs-BB) — hoje o laudo é multiway MTT profundo. PENDÊNCIA de captura (não é arme).

---

## 5. Resumo

- Mapa de integração das 7 famílias documentado com ordem/precedência/invariância **reais** (lidas do código).
- Invariância fail-closed confirmada: sombra-pura não toca `recommended`; as que dirigem a advice reafirmam
  `execution_allowed=False`; só anti-spew (downgrade) e range-bet (IP-gated) são ARMADAS.
- Medição por pacote com números reais: cobertura 100% sem abstém; solver-oráculo 73-83%; corpus 64,1% com o leak
  concentrado em bluff_catch/call (over-fold 47%); replay real verde (0 erro) mas sem engajar os packs de solver.
- Nenhum arquivo do caminho vivo foi alterado. Nenhuma família foi armada. Próximos passos são PENDÊNCIA (§7 + Eduardo).
