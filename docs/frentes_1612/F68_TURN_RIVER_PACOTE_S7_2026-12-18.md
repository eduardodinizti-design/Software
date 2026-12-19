# F68 — PACOTE §7 · família **turn/river** (2º e 3º barris pós-flop)

**Data:** 2026-12-18 · **Jogador:** Henrique · **Dono:** Eduardo · **Auditora:** Camille
**Frente:** F68 — TURN/RIVER (ataque offline às 7 famílias do pós-flop) · **Branch:** `frente/f68-turn-river` (base `7cc2345`)
**Estado:** SOMBRA só-log LIGADA + CENSO offline do corpus/logs. **Nada arma. Nada mergeia. Read-only.**

> §7 = pacote de decisão de arme por família: **divergência medida · carve-outs · kill-switch · prova de
> invariância byte-a-byte · o que falta pra armar**. Construir ≠ ligar; ligar sombra ≠ armar.

---

## 1. O que é a família turn/river e como a sombra a mede

Nó: a decisão do motor pós-flop no **TURN** (2º barril, `barrel_level=2`) e no **RIVER** (3º barril,
`barrel_level=3`) — a rua com board de 4 ou 5 cartas. O sidecar **`turn_river_shadow.py`** (sombra só-log,
Camille 14/12) **OBSERVA** a saída de `advise_postflop` e grava, append-only, 1 registro/decisão em
`logs/shadow/turn_river.jsonl`: `recommended` · `is_barrel` (aposta com iniciativa do hero) · street · textura ·
overlays/caveats · `policy_degenerate=True`. **`recommended`/`sizing` nunca são tocados** (prova em §5).

**DEGENERAÇÃO NOMEADA:** o motor pós-flop é **heurístico** e produz **massa pontual** (um único `recommended`),
não uma distribuição mista (`mix`) como o pré-flop. A "política" da sombra é degenerada (`{recommended:1.0}`) e a
amostra É o próprio `recommended`. A sombra **não inventa** distribuição que o motor não tem.

**Motor do censo:** `turn_river_shadow_audit.py` (estendido nesta frente, dentro da superfície) roda o replay
offline **`replay_suprema_raw.replay`** sobre os logs 17–18/12 (reproduz a decisão viva EXATA por sala, sem
Frida/SSL), reduz a **nós únicos** turn/river (`dedup_tr_nodes`, último frame por `room·hand·street·board`), e
classifica cada nó pela **régua homologada** (`classify_node`). READ-ONLY; `python turn_river_shadow_audit.py
--census <log...>`.

## 2. Censo MEDIDO

### 2.1 Corpus real — logs da sessão 17–18/12 (`suprema_c0_2026-12-17`, `c1_2026-12-17`, `c0_2026-12-18`)
Fonte: 3 logs ok · **eventos=15.260 · salas=17**. Nós turn/river únicos reconstruídos: **26** (TURN **15** · RIVER **11**).

| ação recomendada (= saída do motor, massa pontual) | TURN | RIVER | total |
|---|---|---|---|
| `check` | 10 | 5 | **15** |
| `call` | 1 | 3 | **4** |
| `bet` | 2 | 1 | **3** (todas de VALOR) |
| `fold` | 1 | 1 | **2** |
| abstenção (`recommended=None`) | 1 | 1 | **2** |

- **Barris** (aposta com iniciativa do hero, `is_barrel`): **TURN 1 · RIVER 1**. · **Overlays aplicados: 22/26**.
- As **3 apostas** são todas **mão feita / valor**: `two_pair` (turn), `two_pair` (river), `top_pair` (turn),
  todas com penalidade de equity multiway e/ou scare-card. **ZERO barril-blefe foi apostado:** os 3 nós rotulados
  `TURN_BARREL_BLUFF` (mão `air`/`overcards`) foram **rebaixados a `check`** pelo bloqueio multiway do motor.

### 2.2 Classificação pela RÉGUA HOMOLOGADA (`classify_node`)
Régua: **solver nos marginais · agressão-extra SÓ com portão de vilão · freio vs station/desconhecido.**
Divergência = **barril-blefe sem portão de vilão (spew)**.

| classe | contagem |
|---|---|
| **conforme** | **24** |
| abstenção-por-guarda (motor sem opinião) | **2** |
| **divergente** | **0** |
| DIVERGÊNCIAS por tipo | **{} (nenhuma)** |

**Recorrência das classes nomeadas da família turn/river = ZERO:** nenhum barril de blefe sem leitura, nenhuma
sobre-agressão em station/desconhecido. As 3 apostas são valor; os blefes candidatos são freados a check.

### 2.3 COBERTURA / PENDÊNCIAS ESTRUTURAIS (declaradas pelo PRÓPRIO motor, em caveat)
| flag | contagem |
|---|---|
| `EXPLORATORY_NOT_FOR_EXECUTION` | **26 de 26** |
| `POSTFLOP_HEURISTIC_NO_SOLVER` (sem solver) | **26 de 26** |
| `SINGLE_FRAME_NO_VILLAIN_MODEL` (sem modelo de vilão) | **26 de 26** |
| freio conservador aplicado (equity/MDF/antispew, **no lugar** do vilão) | **23** |
| **portão de vilão REAL** (leitura concreta do oponente) | **0** |

Leitura honesta: a família turn/river roda **sem solver e sem modelo de vilão**. As duas pernas da régua que
exigiriam esses insumos — "solver nos marginais" e "agressão-extra só com portão de vilão" — **não têm como ser
satisfeitas como portão**; o motor as **substitui por proxies estáticos conservadores** (penalidade de equity
multiway 12/24/36%, `POOL_UNDERBLUFF_MDF_DISCOUNTED`, `ANTISPEW_DOWNGRADE`, `CBET_BLUFF_BLOCKED_MULTIWAY`). Por
isso a agressão emitida é **só de valor e já freada** (23/26 nós com freio), e o spew nomeado **não recorre** —
mas o pacote segue **EXPLORATÓRIO/não-armado**.

### 2.4 Concordância **ação-viva × recomendação** — **NÃO MENSURÁVEL (pendência)**
Reportada como pendência, **não forçada**. Motivos:
1. As recomendações turn/river carregam `EXPLORATORY_NOT_FOR_EXECUTION` nos **26/26** nós — **o agente não as
   executa**; o pós-flop nunca foi armado.
2. Logo a "ação viva" turn/river da sessão é **manual** (gesto do Eduardo), **fora da remit do sidecar** —
   concordá-la mediria o humano, não a sombra.
3. O feed cru da Suprema **não tem campo de ação explícito**: a ação executada só é reconstruível por **heurística
   de delta de fichas** (`chips_round` por assento entre frames), frágil para 26 nós e sem alterar o veredito.

## 3. Carve-outs (o que o censo NÃO toca / respeita)
- **Só turn/river** (board 4/5 cartas); flop é das famílias F63/F64. · **Observa, não decide** — a sombra espelha
  o motor (massa pontual), não re-opina.
- **Abstenção ≠ divergência:** quando o motor não opina (`recommended=None` / `status!=ADVICE`) a sombra grava
  `event='abstention'` com motivo (mapa de cobertura), **separado** da política — não polui o censo (2 nós).
- **Overlay ≠ regra:** os caveats são lidos como marcadores (valor/blefe/freio), não reescrevem a decisão.
- Não reconstrói a ação manual do humano (carve-out §2.4). Não toca ICM/PKO pós-flop (`ICM_PKO_NOT_APPLIED_POSTFLOP`).

## 4. Kill-switch
`NVT_TURNRIVER_SHADOW` — **default LIGADO-sombra**; `{0,off,false,no,nao,n,disable,disabled}` desliga. Desligado →
`log_decision` devolve `None`, nada computa/grava. Seed opcional `NVT_TURNRIVER_SEED` (massa pontual: amostra ==
`recommended`, seed é só rótulo). **FAIL-CLOSED:** `log_decision` engole QUALQUER exceção, **conta**
(`exception_count`, exposto no auditor) e devolve `None` — jamais propaga para a decisão viva.

## 5. Prova de invariância byte-a-byte (CERCA DURA)
`turn_river_shadow.log_decision`/`build_record` são **PUROS**: não mutam `result` nem seus campos, só leem. Teste
`test_turn_river_shadow.py`:
- `test_log_does_not_mutate_result` — `result` idêntico ao snapshot após `log_decision`.
- `test_engine_identical_with_and_without_sidecar` — **dois regimes**: (A) com o hook presente em
  `postflop_advisor`, troca `log_decision` (neutro/real/explodindo) e assevera `advise_postflop` byte-idêntico;
  (B) **nesta base `7cc2345` o hook está AUSENTE** (vive numa linha divergente; `postflop_advisor.py` é READ-ONLY
  para a F68) → prova invariância por determinismo do motor + pureza do sidecar downstream (rodar `log_decision`
  real **e explodindo** sobre a saída do motor não altera a saída recomputada; fail-closed contado).
- `test_kill_switch`, `test_never_raises_and_counts`, `test_garbage_input_no_raise` — kill-switch e fail-closed.

**Testes: 27 passed** (`python -I -m pytest test_turn_river_shadow.py`).

> Nota de superfície: o **hook** no `advise_postflop` (que dispara a sombra na linha VIVA) **não está** nesta base —
> ele é da linha `f571102/9d2a477`, e `postflop_advisor.py` é motor compartilhado (read-only para a F68). O censo
> **não precisa** do hook: reproduz as decisões pelo replay e tece o registro de sombra por conta própria.

## 6. O que falta pra ARMAR (pendências §7 → Eduardo)
1. **SOLVER de turn/river (raiz).** O motor declara `POSTFLOP_HEURISTIC_NO_SOLVER` em 26/26. Sem baseline de solver
   não há "solver nos marginais" — a perna 1 da régua é **estrutural**, não um ajuste. Pré-requisito de qualquer
   arme pós-flop de turn/river além do heurístico conservador atual.
2. **MODELO DE VILÃO.** `SINGLE_FRAME_NO_VILLAIN_MODEL` em 26/26; `villain_stats` da sessão vieram **vazios**
   (`matched=0, db_size=0, profile_nonempty=False`). Sem isso, a perna 2 ("agressão-extra só com portão de vilão")
   **não tem portão** — hoje o motor só freia por proxies estáticos. Armar agressão turn/river = antes ter leitura
   de oponente (famílias de tags / `villain_stats` populado).
3. **Reintegrar o hook na linha viva.** Para medir a **própria sessão** (e não só o replay), o
   `advise_postflop` da linha ativa precisa chamar `turn_river_shadow.log_decision` (hoje ausente nesta base). É
   mudança em `postflop_advisor.py` → superfície de outra frente / ordem do Eduardo.
4. **Concordância da sessão real** (§2.4) só fecha depois de (3) OU de um reconstrutor de ação executada homologado
   — hoje **NÃO MEDIDO**, sinalizado, não assumido.
5. **Gate de execução.** Mesmo armado, `execution_allowed=False` nos 26/26 — clicar é outro gate (autoridade),
   fora desta frente.

## 7. Flip/arme
Nada arma. Sombra segue sombra; o censo é read-only. **Flip/arme = decisão do Eduardo** sobre as pendências da §6 —
em especial as duas raízes estruturais (solver + modelo de vilão) sem as quais a régua turn/river não tem portão.
