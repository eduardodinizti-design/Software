# F18 — OF-1 EM SOMBRA VIVA (relatório por sessão)

**Data:** 2026-12-16 · **Jogador:** Henrique · **Dono:** Eduardo · **Auditora:** Camille
**Branch:** `frente/f18-of1-sombra-viva` (base no baseline integrado `0a7e858`)
**Superfície (Regra 9):** sidecar over-fold (`postflop_overfold_shadow`) + **log de sombra próprio**
(`logs/shadow/of1_shadow.jsonl`) + um **ponto de cálculo no caminho de decisão PÓS-FLOP** do agente vivo.

---

## 1. O que a F18 entrega

Liga o pacote **OF-1** — variante **p1 (gate de textura OFF, o default confirmado)** — para **COMPUTAR
sobre os frames VIVOS em SHADOW** e **LOGAR a divergência vs a decisão real**. É observação pura: **não
muda decisão/clique**.

Por spot pós-flop grava 1 linha com: `street`/`node` (spot), `decisao_real` × `decisao_of1`
(fold/call/...), `read_present` (chegou profile/range/stats de vilão?), `divergence` (classe), `mdf`,
`pot_odds`, `made`, `n_opp`, `facing`, e `inputs_note` (declaração honesta das entradas).

## 2. Como liga (wiring)

- **Motor (fica):** `postflop_overfold_shadow.would_defend(..., texture_gate=False)` — o nó OF-1
  homologado (2º/3º/low par, FLOP/TURN, HU, enfrentando UMA aposta, single-raised, preço pagável,
  sem read passivo). Carve-outs intactos (underpair/river/3bet/multiway/raise/passivo).
- **Sidecar novo `of1_shadow_live.py`:** `observe_live(advice, state, table=, hand_id=)` — **READ-ONLY**.
  Lê o `advice` pós-flop JÁ PRONTO + o estado, deriva as entradas do nó, chama `would_defend` (p1),
  classifica a divergência e grava 1 linha no **log próprio** `logs/shadow/of1_shadow.jsonl`.
  Dedup por `(table, hand_id, street, decisao_real, made)` → 1 linha por SPOT (não por frame).
  Kill-switch `NVT_OF1_SHADOW` (default LIGADO; `{0,off,false,...}` desliga).
- **Hook vivo (10 linhas):** em `suprema_agente.py`, dentro do seam de sombra pós-flop já existente
  (`_make_advice_hook._hook`, onde `postflop_antispew`/`postflop_rangebet_shadow` já rodam),
  **gated em `if _board:`** (pós-flop only). Uma chamada a `observe_live`, dentro do try/except do seam.

```
if _board:
    import of1_shadow_live
    of1_shadow_live.observe_live(advice, _sd, table=room, hand_id=_sd.get("hand_id"))
```

Entradas não ecoadas pelo advice vivo (`villain_line`/`pot_type`/`villain_passive`) caem no **default
vivo (None)** — o mesmo que o próprio advisor assume quando a sala não os informa — e isso é declarado em
`inputs_note` de cada registro (degradação honesta, nunca inventa).

## 3. Prova de invariância (decisão viva byte-idêntica on/off) — CERCA DURA

`observe_live` **nunca muta o advice** (não toca `recommended`/`sizing`/`plan`/`caveats`), portanto a
decisão viva é idêntica com o sidecar ligado ou desligado.

`python of1_shadow_live.py --invariance`:
```
INVARIANCIA observe_live: advice byte-identico on/off -> OK
  OF-1 disparou no no (so-log): True | decisao_real=fold decisao_of1=call
  recommended intocado: fold (= fold)
  kill-switch NVT_OF1_SHADOW=off -> observe_live devolve None: True
```
Reforço em teste (`test_of1_shadow_live.py::test_observe_live_does_not_mutate_advice`): o dict `advice`
sai byte-idêntico (JSON ordenado) e `== snapshot`; nenhum campo/caveat novo (nem `of1_shadow` nem
`overfold_shadow`). O hook só chama `observe_live` → o `advice`/`plan` que a decisão/clique consomem
não muda.

## 4. Taxa de divergência medida (OF-1 × real)

`python of1_shadow_live.py` roda a decisão VIVA (`evaluate`) sobre o **corpus real do guia pós-flop**
(1826 fixtures, mesma reconstrução de spot do `scorecard_guia_posflop`):
```
spots pos-flop com decisao: 1826
  folds reais pos-flop     : 183
  OF-1 DISPAROU (fold->call): 48
  divergencia (OF-1 x real): 26.2% dos folds  |  2.6% dos spots
  spots com READ presente  : 0  (corpus do guia nao traz read de vilao)

CRUZAMENTO com ab_overfold (fonte homologada p1): fired ab=48  vivo=48  -> IGUAL
```
O caminho VIVO reproduz **exatamente** a variante p1 homologada offline (`ab_overfold.py`): 48 = 48.
Todas as 48 divergências são `fold -> call` no nó OF-1 (nunca o contrário).

## 5. Lacunas declaradas (honestas)

- **READ de vilão provável vazio ao vivo:** `read_present` depende de armed (profile/range/stats
  chegarem ao advice). No corpus do guia é 0 por construção; ao vivo, só com HUD/field alimentando o
  advice. A sombra sinaliza `read_present`/`read_source` por spot — não assume read que não chegou.
- **Divergência em SESSÃO REAL (decisões + raw pareados):** não há sessão viva armada neste trabalho,
  então a taxa de divergência **da própria sessão** é **LACUNA pendente de rodar o agente vivo** com
  `NVT_OF1_SHADOW` ligado. A medição acima é sobre o corpus de evidência (guia); a infra viva está
  pronta e provada (grava em `of1_shadow.jsonl` por spot).
- **Entradas não ecoadas (villain_line/pot_type/villain_passive):** default vivo None, declarado em
  `inputs_note`. No caminho com tracker o `pot_type`/linha poderiam ser injetados; aqui ficam no
  default p/ **não** tocar outra superfície.

## 6. Arquivos tocados (prova de que decisão/clique ficaram intocados)

- **NOVO** `of1_shadow_live.py` — sidecar read-only + log próprio + CLI (`--invariance` / corpus).
- **NOVO** `test_of1_shadow_live.py` — 13 testes (derivação, decisão p1, pureza/invariância,
  kill-switch, dedup do log).
- **`suprema_agente.py`** — **+10 linhas**, só dentro do seam de sombra pós-flop (`if _board:`),
  uma chamada a `observe_live`. **Nada** no caminho de decisão/plano/clique/executor, nem no
  `decisoes.jsonl`/`shadow_mode.make_record`. `git diff --stat`: `1 file changed, 10 insertions(+)`.

## 7. Escopo F19 (pré-flop) — sem colisão

O hook é **pós-flop only** (`if _board:`), no seam que já hospeda as sombras pós-flop
(antispew/rangebet). A F19 atua na sombra **PRÉ-FLOP** (consumo de tag pré-flop), em caminho distinto.
Não toquei o ponto de emit pré-flop nem a função de advice pré-flop. **Não houve conflito de escopo.**

## 8. Testes / compile

- `py_compile`: `suprema_agente.py`, `of1_shadow_live.py`, `postflop_overfold_shadow.py` OK.
- `test_of1_shadow_live.py` 13/13 · `test_postflop_overfold_shadow.py` 11/11 · `test_shadow_mode.py` OK.
- Regressão suprema: `test_suprema_agente/postflop_bridge/e2e_wiring/operar` (42), anticollision/commit/
  shadow_executed (32) — todos verdes.

## 9. Flip/arme

Nada arma. Shadow segue shadow. Flip/arme é §7 + Eduardo.
