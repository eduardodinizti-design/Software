# SPEC — D-CORPUS-1: esquema do sample do `observer_showdowns`

**Data:** 2026-12-06 · **Branch:** `next/fase2-dcorpus1-diff` · **Base:** `d82ed06` (tip aceito do observer) · **Natureza:** SÓ DOCS (spec + diff NÃO aplicado). Produção byte-idêntica; `git diff -- '*.py'` = 0 no commit. Autorizada por Eduardo (21:21); implementação pré-autorizada após revisão da Camille (fluxo F-10).

**Origem.** `D-CORPUS-1` foi identificada na `SPEC_CORPUS_FASE2_2026-12-06.md`: o `observer_showdowns` persiste no sample apenas `{hand_id, cards, line, board, mucked, hero_in_hand}`, mas o `showdown_aggregator` (`199e473`) lê de cada sample `s.get("room")`, `s.get("position")`, `s.get("actions")`, `s.get("bb")` — **nenhum dos quatro é persistido**. Consequência: `platform` sempre `"desconhecida"`, `by_position` sempre `"NA"`, `by_sizing` sempre vazio; só `by_line` funciona. No F-7 isso trava `WIDE_STEAL` (precisa de `position`) e as visões por posição/sizing do `villain_intel`.

**Objetivo.** Estender o esquema do sample para persistir `room`, `position`, `actions` e `bb`, **exclusivamente a partir do que a captura JÁ expõe** no `hand` dict do `HandAccumulator`, sem novo canal de captura, sem migração destrutiva, e sem tocar o caminho de decisão. Abre `by_position`/`by_sizing` e o `WIDE_STEAL` do F-7.

---

## 1. O que persistir, e de qual fonte (confirmado no código)

O `hand` dict finalizado por `hand_accumulator._finalize` (linhas ~365-380) já carrega todos os insumos. Nenhum campo novo é inventado:

| Campo novo no sample | Fonte no `hand` dict (já existente) | Como é derivado |
|---|---|---|
| **`room`** | `hand["room"]` (`self.meta['room']`) | **Já estava na observação** `o` (`extract_observations` lê `"room": hand.get("room")`), só era **descartado** no `sample`. Passa a ser persistido. |
| **`bb`** | `hand["bb"]` (big blind da mão, em chips) | Leitura direta. É o 2º argumento de `showdown_aggregator.size_bucket(amount, bb)`. |
| **`actions`** | `hand["streets"]` (`{street: [{action, amount, [to], player}]}`) | Nova função `actions_of(hand, player)` — **espelha** `line_of`: filtra `streets[st]` por `player` e emite `{street, action, amount, [to]}`. É o formato exato que o agregador consome em `by_sizing` (`act.get("action")` ∈ {`bets`,`raises`,`all-in`}, `act.get("amount")`, `act.get("street")`). |
| **`position`** | `hand["button_seat"]` + `hand["seats"]` (`seat<->player`) + `hand["posts"]` (`kind` ∈ {`sb`,`bb`}) | Nova função `_positions_by_player(hand)` que **REAPROVEITA** o deriver canônico `protobuf_state.assign_positions(occupied_ids, dealer, sbseat, bbseat)`. |

### 1.1 Derivação de `position` — reúso canônico, não reinvenção

`protobuf_state.assign_positions` é o deriver **já existente e testado** (espelha `table_reading.dealer_button.derive_positions`; rótulos `_CORE = (UTG, UTG+1, UTG+2, LJ, HJ, CO, BTN, SB, BB)` — **inclui CO/BTN/SB**, exatamente os que o `WIDE_STEAL` exige). O mapeamento a partir do `hand` dict:

1. `occupied_ids` = `[s["seat"] for s in hand["seats"]]`;
2. `dealer` = `hand["button_seat"]`;
3. `sbseat`/`bbseat` = assento do jogador que postou `sb`/`bb` (de `hand["posts"]`, rótulo→assento via `hand["seats"]` — os `posts` finalizados só têm rótulo de jogador, não seatid);
4. `pos_by_seat = assign_positions(...)` → `{seatid: posição}`;
5. por vilão: `position = pos_by_seat[seat_do_vilão]`.

**Fail-safe (idêntico ao do `protobuf_state`):** se o botão/contagem não bate (`assign_positions` devolve `{}`) ou a captura não deu `button_seat`/`seats`, `position = None` — **abstém, nunca chuta posição**. Com `position=None` o agregador cai em `by_position["NA"]` (comportamento atual preservado para a cena sem posição derivável).

### 1.2 Barreira de sombra preservada

- `assign_positions` é importado **LAZY e guardado** (`try/except` dentro de `_positions_by_player`): o módulo segue **testável sozinho** e qualquer falha de import vira `position=None`, nunca derruba a observação.
- O **top-level** de `protobuf_state` é puro (`from ppp_cards import decode_cards`); os imports de `postflop_advisor`/`villain_stats_shadow` são **function-local** (dentro de `build_table_state`, linhas ~281/307) e **não são executados** ao importar apenas `assign_positions`. Logo o observer **não** passa a importar o caminho de decisão — a invariante PURO/SOMBRA fica intacta.

---

## 2. Compatibilidade com samples antigos (sem migração)

**Confirmado no agregador (`199e473:showdown_aggregator.py`, `aggregate()`):** todo acesso a campo de sample é `s.get(...)`:

```
platform = s.get("room") or "desconhecida"
... "position": s.get("position"), "actions": s.get("actions") ...
a["_by_position"].setdefault(s.get("position") or "NA", []).append(s)
for act in s.get("actions") or []:
    ... size_bucket(act.get("amount"), s.get("bb")) ...
```

Um sample ANTIGO (sem os quatro campos) devolve `None` em cada `.get` e cai nos defaults já existentes (`"desconhecida"`, `"NA"`, lista vazia). **Nenhum `KeyError`, nenhuma reconstrução, nenhuma perda.** Samples novos e antigos coexistem no mesmo `showdown_knowledge.json`. A mudança é **puramente aditiva** no esquema do sample. Verificado funcionalmente (§4, caso "old sample").

---

## 3. A mudança (resumo do diff — ver `DIFF_D-CORPUS-1_OBSERVER_SCHEMA_2026-12-06.patch`)

Um único arquivo: `observer_showdowns.py`. Três pontos:

1. **+ `actions_of(hand, player)`** — nova função pública (espelha `line_of`), emite a lista de ações por rua no formato do agregador.
2. **+ `_positions_by_player(hand)`** — nova função privada; reúso lazy/guardado de `assign_positions`; abstém em `None`.
3. **`extract_observations`** — computa `pos_by_player` e `bb` uma vez por mão; adiciona `position`, `actions`, `bb` ao dict de observação (o `room` já existia ali).
4. **`observe` → `sample`** — persiste os quatro campos novos (`room`, `position`, `actions`, `bb`) além dos seis atuais.

Nada mais é tocado: `load`/`save`/`knowledge`/`line_of`/idempotência/`max_samples`/robustez F-9 ficam idênticos.

---

## 4. Plano de testes (a executar na implementação, após revisão)

Os testes existentes de `test_observer_showdowns.py` devem seguir **verdes** (a mudança é aditiva). Casos novos a adicionar:

1. **T-DC1-1 — `room` persistido:** mão com `room="PPPoker"` → `sample["room"] == "PPPoker"` (hoje ausente).
2. **T-DC1-2 — `bb` persistido:** `hand["bb"]=100` → `sample["bb"] == 100`.
3. **T-DC1-3 — `actions` no formato do agregador:** vilão com `preflop:raises->220` + `flop:bets 150` → `sample["actions"] == [{street:"preflop",action:"raises",amount:220,to:220},{street:"flop",action:"bets",amount:150}]`; alimenta `by_sizing` sem erro.
4. **T-DC1-4 — `position` BTN/CO/SB via `assign_positions`:** mão 3-way, botão no assento do vilão → `position == "BTN"`; vilão no assento antes do botão (n≥? ) → `"CO"`; SB → `"SB"`. (Validado manualmente em §4 do commit: BTN deriva.)
5. **T-DC1-5 — abstenção sem chute:** `hand` sem `button_seat` (ou contagem inválida) → `position is None`; a observação ainda é gravada (demais campos intactos).
6. **T-DC1-6 — import lazy falha → não derruba:** simular `ImportError` de `protobuf_state` → `_positions_by_player` devolve `{}`, `position=None`, observação gravada.
7. **T-DC1-7 — backward-compat do agregador:** `showdown_knowledge.json` misto (samples antigos sem os campos + novos) → `ShowdownAggregator.from_file(...).aggregate()` não levanta; antigos caem em `"desconhecida"`/`"NA"`; novos populam `by_position`/`by_sizing`.
8. **T-DC1-8 — F-7 `WIDE_STEAL` destrava:** com `position ∈ {CO,BTN,SB}` nas observações, `counter_hypotheses.shadow_compare` passa a ter `applicable > 0` (deixa de ser `UNCONFIRMED_NO_SHADOW_SCENES` por `applicable=0`).
9. **T-DC1-9 — isolamento:** nenhum import de advisor/commit_authority é disparado ao observar (o observer continua sombra; `assign_positions` não traz o caminho de decisão).

**Cobertura inter-plataforma (pendência declarada, NÃO inventada):** a derivação de `position` depende de `button_seat`+`seats`+`posts` no `hand` dict. O `HandAccumulator` (PPPoker) os fornece. Para **Suprema**/**X-Poker**, o `hand` dict precisa expor os mesmos campos (ou um adaptador `EVENTOS_V1`, trilha A3 do inventário). Onde não expuser, `position=None` (abstém) — correto, sem invenção. Normalização inter-plataforma = fora desta frente.

---

## 5. Campos cobertos vs pendentes

| Campo | Status | Fonte |
|---|---|---|
| `room` | **COBERTO** | `hand["room"]` (já estava na observação; só não era persistido) |
| `bb` | **COBERTO** | `hand["bb"]` |
| `actions` | **COBERTO** | `hand["streets"]` via `actions_of` |
| `position` | **COBERTO (PPPoker)** · **PENDENTE inter-plataforma** | `button_seat`+`seats`+`posts` via `assign_positions`; Suprema/X-Poker dependem de expor os mesmos campos no `hand` dict |

Nenhum dos quatro foi declarado não-derivável: todos saem do que a captura já expõe no caminho PPPoker. A única pendência é a **paridade do `hand` dict** nas outras plataformas (abstém com `None` até lá — fail-safe, não invenção).

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
