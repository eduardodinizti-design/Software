# F23 — PACOTE §7 · família **cbet-IP** (c-bet do PFR EM POSIÇÃO)

**Data:** 2026-12-16 · **Jogador:** Henrique · **Dono:** Eduardo · **Auditora:** Camille
**Frente:** F23 — CBETS EM SOMBRA COMPARATIVA · **Branch:** `frente/f23-cbets-sombra-s7` (base `7bd530e`)
**Estado:** SOMBRA comparativa LIGADA (só-log). **Nada arma.** Este doc volta pro Eduardo decidir o arme.

> §7 = o pacote de decisão de arme por família: **divergência medida · carve-outs · kill-switch · prova de
> invariância byte-a-byte · o que falta pra armar**. Construir ≠ ligar; ligar sombra ≠ armar.

---

## 1. O que é a família cbet-IP e como a sombra a mede

Nó: **PFR c-beta no FLOP, em posição (IP), liderando** (`to_call==0`, hero age por último). Dois motores de
referência, computados pela sombra `cbet_shadow_live.py` sobre o advice+estado **vivos** (READ-ONLY):

- **SOLVER** (`solver_cbet_shadow`): pacote TexasSolver `btn_vs_bb_25` — BTN vs BB ~25bb, pote single-raised,
  100 flops por isomorfismo de naipe, nó `agg` per-combo. Coarse `check`/`bet`. **Mais madura** do mapa F22.
- **TEORIA c-bet vs BB** (`postflop_cbet_bb`): c-beta range pequeno (`bet`) salvo **board de perigo**
  (`cbet_check_category`: low_connected / mid_paired / monotone / A-high-monotone) → aí `check`-more.
  Disponível em **todo** flop IP (o solver só engaja na faixa 25bb HU).

A sombra grava 1 linha/spot em `logs/shadow/cbet_shadow.jsonl` (family=`cbet_ip`) com: motor solver (coarse,
decisive, combo_in_range, covered), motor teoria (coarse, danger_board), `decisao_real`, `heuristica`, e as
classes de divergência (`div_solver_vs_live`, `div_theory_vs_live`, `div_theory_vs_heuristic`).

## 2. Divergência MEDIDA

### 2.1 Corpus do guia (117 spots cbet-IP de LIDER no FLOP) — `python cbet_shadow_live.py`
| métrica | valor |
|---|---|
| **Teoria c-bet vs BB × decisão viva** | **106/117 = 90,6% concordância** |
| divergência teoria×live | 11 — **todas `check_vs_bet`** (teoria apostaria range; advisor **checa** em board de perigo) |
| **SOLVER engajou** (BTN-vs-BB ~25bb num dos 100 flops) | **40/117** (todos com combo no range de open) |
| **Solver × decisão viva** (onde engajou) | **32 concorda · 5 `bet_vs_check` · 3 `check_vs_bet`** = **80% concord., 8 divergências** |

Direção do resíduo do solver: levemente **passivo** (5 spots em que o solver aposta e o advisor checa) e
**agressivo** (3 em que o solver checa e o advisor aposta) — equilibrado, sem viés sistemático grande no recorte.

### 2.2 Oráculo offline (fonte homologada, autoritativa — F3/`postflop_homologation.py`)
- Concordância CHECK-vs-APOSTA, **todos os nós**: **73,47%** (37882/51560).
- Concordância em **nós DECISIVOS** do solver (≥80% um lado): **82,62%** (28484/34478).
- Matriz solver→heurística (decisivos): `bet→bet 34103 · bet→check 5366 · check→bet 8312 · check→check 3779`.
  Leak residual **mais agressivo** (check→bet 8312) que passivo (bet→check 5366) — por isso o solver já
  **DIRIGE** a advice nos nós per-combo decisivos (via `table_advisor._prefer_solver_on_covered_spot`).
- Scorecard guia, seção `cbet_ip`: **73,5%** (F3 §3.3).

> Honestidade de precedência: na trilha `table_advisor`, o solver **já reescreve `recommended`** (DIRIGE-advice,
> `execution_allowed=False`) nos nós cobertos decisivos. **MAS o caminho vivo da Suprema** (`advise_from_suprema →
> advise_postflop`) **NÃO passa pelo `table_advisor`** → ao vivo a Suprema **não tem `solver_shadow` anexado**. A
> sombra F23 **recomputa** o solver/teoria por conta própria (padrão F18), então mede a família no caminho que a
> Suprema realmente roda. É por isso que a sombra é comparativa e não redundante.

### 2.3 Frames vivos de sessão real — **NÃO MEDIDO**
Não há sessão viva armada neste trabalho, e o único dump de evidência (laudo 15/12) é MTT profundo multiway —
**o pacote 25bb HU não engajou nele** (F3 §3.5). A infra viva está pronta e provada (grava por spot/família);
a taxa **da própria sessão** fica pendente de rodar o agente com `NVT_CBET_SHADOW` ligado em spots BTN-vs-BB
~25bb. **Sinalizado, não assumido.**

## 3. Carve-outs (o que o pacote NÃO toca / respeita)
- **Só FLOP** (o pacote solver não gravou turn/river) · **só chip EV** (sem ICM/PKO) · **só BTN vs BB ~20-30bb**
  (fora disso o solver devolve None; a teoria segue valendo IP, mas sem a verdade do solver).
- **Combo abaixo do range de open** do BTN → solver honesto devolve `recommended_shadow=None` (não inventa freq);
  a sombra marca `combo_in_range=False`.
- **Nó misto do solver** (nenhum lado ≥80%) fica como **GUIA**, não dirige (coinflip não vira regra) — mantido no
  arme eventual (`_prefer_solver_on_covered_spot` só sobrepõe nó DECISIVO).
- **Board de perigo** (teoria) → `check`-more, alinhado com o advisor (as 11 divergências são o advisor sendo
  mais conservador que o range-bet puro — direção segura).
- Não toca: delayed c-bet / valor fino de bet-check-bet / c-bet vs SB (nós próprios no núcleo).

## 4. Kill-switch
`NVT_CBET_SHADOW` — **default LIGADO-sombra**; `{0,off,false,no,nao,n,disable,disabled}` desliga. Comum às duas
famílias (uma só chamada `observe_live` por spot). Desligado → `observe_live` devolve `[]`, nada computa/grava.

## 5. Prova de invariância byte-a-byte (CERCA DURA)
`observe_live` **nunca muta o advice** (não toca `recommended`/`sizing`/`plan`/`caveats`). Além disso, no caminho
vivo (`assistir_suprema.make_on_state`) o **plano já foi calculado ANTES** do `advice_hook` rodar → invariância
**estrutural** (mesmo se mutasse, o plano/clique não mudaria).

`python cbet_shadow_live.py --invariance`:
```
INVARIANCIA IP  (BTN vs BB, flop, lider): advice byte-identico on/off -> OK
INVARIANCIA OOP (CO vs BTN, flop, lider): advice byte-identico on/off -> OK
  kill-switch NVT_CBET_SHADOW=off -> observe_live devolve [] : True
```
Reforço em teste: `test_cbet_shadow_live.py::test_observe_live_does_not_mutate_advice_ip` (JSON ordenado idêntico
+ `== snapshot`; nenhum campo/caveat novo no advice). Seam = **+11 linhas**, só dentro do `if _board:`; `git diff
--stat`: `suprema_agente.py | 11 ++`.

## 6. O que falta pra ARMAR (pendências §7 → Eduardo)
1. **Capturar sessões HU BTN-vs-BB ~25bb** com `NVT_CBET_SHADOW` ligado → medir a divergência **da sessão real**
   (hoje só corpus + oráculo offline; frames vivos = NÃO MEDIDO).
2. **Decidir o alvo do arme na trilha Suprema:** o solver já DIRIGE na trilha `table_advisor`, mas a Suprema roda
   `advise_postflop` direto. Armar cbet-IP na Suprema = decidir se o `_prefer_solver_on_covered_spot` passa a ser
   chamado no caminho `advise_from_suprema` (hoje não é). **Mudança de superfície de decisão** → ordem do Eduardo.
3. **Faixa/turn:** estender o pacote solver (turn/river, outras profundidades) antes de ampliar o arme além do
   flop 25bb. Enquanto não, o arme fica no recorte homologado (flop, per-combo decisivo).
4. **Gate de execução:** mesmo armado como DIRIGE-advice, segue `execution_allowed=False` — clicar é outro gate
   (carve-out de autoridade), fora desta frente.

## 7. Flip/arme
Nada arma. Sombra segue sombra. **Flip/arme = decisão do Eduardo** sobre as pendências da §6.

---

# ADENDO F63 — CENSO DA FAMÍLIA cbet-IP (ataque offline às 7 famílias) · 2026-12-18

**Frente:** F63 cbet-IP · **Branch:** `frente/f63-cbet-ip` (base `7cc2345`) · **Dono único desta superfície.**
**Sidecar medido:** `cbet_ip_shadow` + `cbet_ip_shadow_audit` (linha `bfe3d8e`, restaurada SÓ nos 4 arquivos da
minha superfície; `postflop_advisor.py` é o motor COMPARTILHADO — read-only, NÃO tocado). Motor do censo:
`advise_postflop` (compartilhado) × detector/registro do `cbet_ip_shadow` (a MESMA detecção do vivo). OFFLINE,
READ-ONLY. **Nada arma, nada mergeia, não toca linha viva/sessão/pack.**

> Diferença p/ a §2: a §2 mede via `cbet_shadow_live` (solver `btn_vs_bb_25` + teoria c-bet-vs-BB). O F63 mede
> via `cbet_ip_shadow` (massa pontual na `recommended` do motor) — **corrobora** o número do oráculo (73,5%).

## F63.1 — Censo no corpus curado (`python cbet_ip_shadow_audit.py --corpus`)

**Nº de spots cbet-IP (líder, FLOP, hero IP, `to_call==0`):** **117** · abstenções do motor: **0** · erros: **0**.

**Ação viva/ensinada (guia) × recomendação do sidecar (= `recommended` do motor):**

| viva \ sidecar | **bet** | **check** |
|---|---|---|
| **bet** (guia) | 78 | 11 |
| **check** (guia) | 20 | 8 |

**Concordância sidecar == ação viva:** **73,5% (86/117)** — bate com o oráculo offline homologado (73,47% geral /
scorecard `cbet_ip` 73,5%, §2.2). Sanity-check do motor OK.

**Divergências classificadas pela RÉGUA HOMOLOGADA — contagem por tipo (31 no total):**

| tipo (régua) | n | leitura |
|---|---|---|
| `agressao_extra_sem_portao` | **20** | sidecar **bet** onde o guia ensina **check** e o motor **não traz portão de vilão** (corpus single-frame; caveat `SINGLE_FRAME_NO_VILLAIN_MODEL`). A régua diz: **agressão extra só com portão de vilão** → 20 bandeiras p/ adjudicação. |
| `freio_vs_desconhecido` | **11** | sidecar **check** onde o guia ensina **bet** = freio conservador vs desconhecido/board de perigo. Pela régua é **direção segura** (aceitável). Coincide com as 11 `check_vs_bet` da §2.1. |
| `agressao_extra_com_portao` | 0 | — (nenhum spot do corpus traz leitura afirmativa de vilão) |

**Por fonte (régua "solver nos marginais"):** todos os 117 são `fonte=situacao` (situação ensinada). **Nenhum
spot cbet-IP de LÍDER no FLOP vem de dump SOLVER** → a lente "solver nos marginais" **não se aplica a este
recorte** (os dumps SOLVER da seção caem em nós facing/outros, filtrados). Sinalizado, não forçado.

**Por textura (distribuição da recomendação do sidecar):** `dry` bet=18 · `paired` bet=13/check=8 ·
`wet` bet=67/check=11.
**Por nó v2 (separado):** `base` bet=93/check=17 · `oesd` bet=3/check=1 · `par_baixo_mais_draw` bet=2/check=1.

## F63.2 — Censo nos logs vivos da ESTREIA (`python cbet_ip_shadow_audit.py --live`)

Replay READ-ONLY do cérebro vivo (`replay_suprema_raw`, sem Frida/SSL) sobre **só `*2026-12-17*`** (estreia,
arquivos completos). **O arquivo `suprema_c0_2026-12-18.jsonl` NÃO foi tocado** — está sendo escrito pela sessão
de prova EM CURSO (fence: a auditoria dessa sessão é frente separada e posterior).

| fonte | decisões | FLOP | cbet-IP |
|---|---|---|---|
| `suprema_c0_2026-12-17` + `c1_2026-12-17` | 250 | 18 (hero c/ iniciativa: 6) | **5** |

**Frequência realizada (bet×check):** **3 bet / 2 check** · todos `v2_node=base` · textura wet=3/dry=2.
No vivo o bot **É** a ação → a recomendação do sidecar = a decisão viva (massa pontual); o valor é a frequência
realizada + o inventário:

| hero | board | pos | sidecar | nó/textura |
|---|---|---|---|---|
| KdJs | 9h3hKs | BTN | bet | base/wet (top pair K) |
| JcKs | Jh2hKh | LJ | bet | base/wet (dois pares) |
| 7cKh | Td4cKs | BTN | bet | base/dry (top pair K) |
| 9d8h | 4c7h5s | CO | check | base/wet (ar+gutshot) |
| AdKh | 9s4hQc | UTG+2 | check | base/dry (overcards) |

**Veredito do recorte vivo:** 5 spots, **zero c-bet sem mérito, zero disparo de nó v2, zero bandeira**. Amostra
pequena (sessão de 25bb ICM gira quase tudo no pré-flop: 207/250 decisões = pré-flop), mas **limpa**.

## F63.3 — PENDÊNCIA EXATA que impede fechar os nós v2 (§7)

**Os nós próprios v2 do cbet-IP (`par_baixo_mais_draw` / `oesd`) NÃO existem no motor da linha viva.** Os hooks
`postflop_advisor._CBET_IP_V2_NODES` / `_cbet_ip_v2_recommended` (atrás de `NVT_CBET_IP_V2_NODES`, default OFF)
foram introduzidos no commit `bfe3d8e`, numa **linha de sombra que nunca foi mergeada** para a ponta viva
(`7cc2345`); `merge-base(HEAD, bfe3d8e) = 80a58f2`. Como `postflop_advisor.py` é o **motor compartilhado, fora da
superfície desta frente (read-only)**, **esta frente não integra os nós v2**. Consequências medidas:

- O **auditor re-rodado** (`_v2_node_rerun`) devolve `motor_v2_action=None` p/ `oesd`/`par_baixo_mais_draw` na
  linha viva → **a divergência v2×base é indefinida** nesta ponta (não há política v2 no motor p/ comparar).
- **3 testes** do sidecar (`test_flag_on_oesd_node_distinct_from_generic`,
  `test_d2c_policy_collapse_par_baixo_tie_prefers_check`, `test_auditor_rerun_measures_divergence_per_node`)
  ficam **SKIPPED** com razão explícita (`@skipUnless(_ENGINE_HAS_V2_NODES)`) — **não falham falsamente**: a
  dependência é um hook de motor ausente na linha viva, não um defeito do sidecar. **26 passed, 3 skipped.**

**Para fechar:** integrar os nós v2 do cbet-IP ao `postflop_advisor` (mudança de **motor compartilhado** → ordem
do Eduardo + leitura da Camille, **fora desta frente**). Enquanto não, a §7 dos nós v2 fica **PENDENTE por
dependência de motor fora de superfície**; o resto do censo (base, corpus, vivo) está **fechado e verde**.

## F63.4 — Agressão extra sem portão (20 spots): conserto de régua × buraco de dados

As 20 divergências `agressao_extra_sem_portao` são o alvo exato da régua ("agressão extra só com portão de
vilão"). **No corpus single-frame o motor nunca tem portão** → não dá p/ separar aqui *semi-blefe aprovado por
solver* de *sobre-agressão real*. **Isso é buraco de DADOS** (faltam frames com leitura de vilão), não defeito do
sidecar. A §2.1 mostra que no recorte 25bb-HU o solver é **equilibrado** (5 bet-vs-check × 3 check-vs-bet), o que
sugere que boa parte dessas 20 é semi-blefe legítimo — mas a confirmação **pende de sessão viva com portão**
(mesma pendência da §6.1). **Sem conserto nesta frente — volta p/ adjudicação da Camille.**

> **Testes:** `python -I -m pytest test_cbet_ip_shadow.py -q` → **26 passed, 3 skipped** (skips = pendência F63.3).
> **Reprodução:** `python cbet_ip_shadow_audit.py --corpus` · `python cbet_ip_shadow_audit.py --live`.
