# SPEC — Passo 4 (E-P0-3): equidade pós-flop sobre defaults

**Data:** 2026-12-06 · **Natureza:** especificação (documento) — **nenhum código de produção**.
**Base:** `418106db13a457d604da75ea2fb94842b3d66298` (Passos 1 e 2 fechados e aceitos).
**Decisão que rege (D-C8, não rediscutir):** manter os branches de equidade sem autoridade decisória
enquanto não houver range confiável — reclassificá-los **lab-only** e **endurecer/documentar os defaults
sem range** como política explícita. Não introduzir range estimado sem validação; não rodar Monte Carlo
ao vivo.
**Fluxo:** spec → revisão Camille → autorização Eduardo → diff → implementação.

> **[ATUALIZAÇÃO 06/12 — RESOLVIDO pelo Eduardo]** O PARAR abaixo foi reportado e o Eduardo decidiu:
> (1) reescopo APROVADO — Passo 4 cobre só Suprema/protobuf; o OCR sai e vira item próprio; (2) packs
> validados CONTAM como range confiável → no OCR os branches de equidade NÃO são lab-only; a D-C8 vale só
> onde `equity` é `None` (Suprema/protobuf); (3) armado/exploratório do OCR fica em aberto (afeta só a
> prioridade do item OCR). O desenho completo no escopo novo está em
> **`SPEC_EP03_PASSO4_PARTE_B_ESCOPO_NOVO_2026-12-06.md`**. Os fatos abaixo (§1–§3) seguem válidos.

> # ⛔ PARAR E REPORTAR — a premissa da auditoria é FALSA num caminho vivo
>
> A ordem manda **parar e reportar se algum gate hoje decidir COM equidade no vivo por um caminho não
> mapeado pela auditoria** (a premissa "equity sempre None" falsa em algum caminho muda o desenho).
> **Essa condição está ACIONADA.** A auditoria mapeou só dois construtores (`suprema_state.py`,
> `protobuf_state.py`) e concluiu "`villain_range` nunca é passado no vivo → `equity` sempre `None`".
> **Faltou o caminho do operador OCR** (`operar_mesa.py`), que DERIVA `villain_range` e faz o advisor
> computar `equity`. Nesse caminho os gates de equidade DECIDEM com equidade. Ver §3 para o traço
> completo. Por isso **NÃO finalizo o desenho de defaults endurecidos** (ele pressupõe `equity=None`
> sempre, falso no OCR); entrego os fatos (§1–§2), o achado (§3), o que fica em aberto e a decisão que
> cabe à Camille/Eduardo (§4–§5).

---

## 1. Citações reconfirmadas na base `418106d` (lidas do código)

### 1.1 Onde `villain_range`/`equity` fluem
- **Núcleo do advisor:** `postflop_advisor.py:404-405` assinatura (`... villain_range=None ... villain_stats=None, villains=None`). `:529` `vr = _normalize_range(villain_range)`; `:531-535` `narrow_to_continuation` quando `vr and narrow_range and to_call>0`; `:538` **`equity = equity_vs_range(hero, vr, ...) if vr else None`** — a ÚNICA origem de `equity`. `:541-543` penalidade multiway (`apply_multiway_penalty`) só se `equity is not None and n_opp>1`.
- **`villain_stats` NÃO vira equity:** `:548` `profile = classify_villain(villain_stats) if villain_stats else None` alimenta só `ex_delta`/exploit (`:549-551`, `:1229`, `:1405`); nunca cria range nem `equity`. (Refuta qualquer leitura de que o HUD produziria equity.)
- **Dispatch 3bet:** `:513-514` `_vr3 = _normalize_range(villain_range)`; `_eq3 = equity_vs_range(...) if _vr3 else None` — mesma dependência de `villain_range`.
- **Construtores VIVOS que NÃO passam `villain_range`** (premissa VERDADEIRA aqui): `suprema_state.py:616-620` e `protobuf_state.py:291-295` chamam `advise_postflop(...)` **sem** o kwarg `villain_range` → default `None` → `equity=None`. Confirmado lendo as duas chamadas (nenhuma menciona `villain_range`).

### 1.2 Cada gate de equidade e o que faz HOJE com `equity=None` (comportamento real)
- **`:594-597` piso cheap pot-odds:** `if 0.0 < pot_odds <= _CHEAP_POT_ODDS and _cheap_floor_defensible(...) and (equity is None or equity >= pot_odds): call`. Com `equity=None` → paga barato (piso defensivo).
- **`:654-660` strong dominado:** `if strong:` → `if equity is not None and equity < pot_odds+haircut+ex_delta: fold STRONG_CATEGORY_BUT_DOMINATED_BY_RANGE`. Com `equity=None` esse fold **nunca dispara**; `can_value_raise = not board_beats_us and (equity is None or equity >= _VALUE_RAISE_MIN_EQUITY)` → com `None`, só `board_beats_us` barra o value-raise. (Order citou `:656-660`; real `:654-660`.)
- **`:724-728` value-raise TPTK vs c-bet:** gate inclui `(equity is None or equity >= _VALUE_RAISE_MIN_EQUITY)` → com `None` o piso de equity não restringe.
- **`:778-782` bluffcatch top pair:** `if equity is not None: call/fold por equity`. Com `None` cai no default: `villain_line=='passive_turned_aggressive'` → fold `POOL_UNDERBLUFF_FOLD_TOP_PAIR` (`:784-786`); senão `call BLUFFCATCH_DEFEND_TO_MDF` (`:788-790`). (Order `:778-781`.)
- **`:806-810` bluffcatch marginal:** underpair multiway/big-bet → fold (`:800-804`, independe de equity); senão `if equity is not None: call/fold`; com `None` default soft/duro abaixo. (Order `:806-810` — confere.)
- **`:910-914` draw:** `if equity is not None: call/fold por equity+bônus vs po_imp`; com `None` usa `_draw_equity` (regra 2-e-4, SEM range) em `:915-924` → decide por odds diretas/implied heurísticas. (Order `:908-913`; real `:910-914`.)
- **`:932-934` chop travado:** `if street=='RIVER' and made=='plays_board' and pot>to_call and ((equity is not None and equity>=0.5) or _board_is_nuts_chop(board)): call`. Com `equity=None` só o chop **royal** (`_board_is_nuts_chop`) paga; chop travado **não-royal** NÃO é reconhecido → cai no fold de ar abaixo. (Order `:926-934` — confere o efeito.)
- **`:937-938` ar com equity:** `if equity is not None and equity >= pot_odds+haircut+ex_delta: call WEAK_BUT_EQUITY_OK`. Com `None` nunca paga por aqui.

> Divergências de linha vs a ordem registradas acima (strong `:654` não `:656`; draw `:910` não `:908`). São deslocamentos de 1–2 linhas, mesmo comportamento.

---

## 2. Inventário dos branches de equidade (fatos, independem da premissa)
Pontos onde `equity` (de `villain_range`) tem autoridade decisória: `:541-543` (penalidade multiway),
`:594-597` (piso cheap), `:654-656` (fold strong dominado), `:659-660` e `:724-728` (piso de value-raise),
`:778-782` (bluffcatch top pair), `:806-810` (bluffcatch marginal), `:910-914` (call/fold de draw),
`:932-934` (chop por equity≥0.5), `:937-938` (ar por equity). A matemática é `equity_vs_range`
(`preflop_equity.py`) + `narrow_to_continuation` + `apply_multiway_penalty`. **A spec NÃO propõe mudar
essa matemática** (D-C8). O mecanismo de marcação lab-only (como código+docs registram que, sem range,
esses branches não decidem) fica **pendente** do desfecho do §3 — ver §4.

---

## 3. ⛔ O achado que aciona o PARAR: a equidade DECIDE no caminho OCR vivo

**Traço completo (lido do código na base):**
1. `operar_mesa.py:963` (operador OCR; laço de mesas ao vivo) chama
   `advise_table(crop, advisor, stabilizer=..., tracker=aggr_tracker, mode=args.mode, stage=args.stage, ...)`.
   **Passa `tracker=aggr_tracker`.**
2. `table_advisor.py:458-464`: `if tracker is not None:` → `tracker.update(...)`; e se `has_board and hero is not None and advice.phase=='postflop'` → **`advice = _postflop_in_context(advisor, tracker, state, hero, board, ...)`**.
3. `table_advisor.py:77-111` `_postflop_in_context`: `combos, meta = villain_postflop_range(advisor, ctx, ...)` e chama `advise_postflop(..., villain_range=(combos or None), pot_type=ptype, narrow_range=True, villain_stats=vstats, ...)`.
4. `preflop_context.py:151-188` `villain_postflop_range`: devolve **combos reais** (do pack via `villain_open_range` / `advisor.call_range_combos`) quando o contexto é **HU + single_raised + stack do vilão conhecido + posições conhecidas + nó existe**; senão `(None, motivo)` ("fica na Fase 1").
5. Logo, nesse contexto, `villain_range` é **não-None** → `postflop_advisor.py:538` computa `equity` (float) → **os gates de §1.2 decidem COM equidade** (fold de strong dominado, bluffcatch por equity, chop por equity≥0.5, etc.).

**Conclusão:** a premissa "equity sempre None no vivo" é **verdadeira nos construtores Suprema/protobuf**
(§1.1) e **FALSA no operador OCR** (`operar_mesa.py` → `advise_table(tracker)` → `_postflop_in_context`).
Existe um caminho vivo em que a camada quantitativa **não é decorativa** — ela decide.

**Por que isso muda o desenho (D-C8):** reclassificar os branches de equidade como *lab-only* não seria
"colocar código morto em quarentena" — no caminho OCR **removeria uma capacidade de decisão viva** (o
HU single-raised com nó no pack hoje decide por equidade derivada do PRÓPRIO pack de ranges, não de range
estimado/inventado). A D-C8 foi escrita sob a premissa de que não há range confiável no vivo; no OCR há um
range **derivado dos packs validados** (open/call ranges), não um chute. Isso é materialmente diferente do
que a decisão pressupõe.

**[A CONFIRMAR] que decidem o desfecho (não invento a resposta):**
- **AC-STOP-1:** o operador OCR (`operar_mesa.py`) está **armado/executando** em produção hoje, ou é
  observador/exploratório? (advise_table marca vários ramos `exploratory=True`; o `execution_allowed` do
  pós-flop e o gate de clique precisam ser lidos para dizer se a decisão por equidade CHEGA a clicar.)
  Independentemente disso, a **decisão** já é computada com equidade — a D-C8 fala de "autoridade
  decisória", que este caminho tem.
- **AC-STOP-2:** o range do OCR vem dos **packs validados** (open/call), não de estimativa. Isso o
  qualifica como "range confiável" para a D-C8? Se sim, a premissa que motiva a D-C8 não se aplica ao OCR
  e a reclassificação lab-only pode ser **errada** para esse caminho.
- **AC-STOP-3:** se a decisão for ainda assim marcar lab-only, é preciso decidir **explicitamente** o que
  acontece com o OCR: perde a equidade (passa aos defaults endurecidos como Suprema/protobuf) ou mantém?
  Isso é mudança de comportamento vivo — fora do que eu posso inferir.

---

## 4. O que NÃO está desenhado nesta spec (e por quê)
Como a premissa é falsa no OCR, **não finalizo**: (a) o mecanismo definitivo de marcação lab-only; (b) a
tabela de defaults endurecidos por decisão; (c) os itens de "default que muda de valor". Finalizá-los agora
seria desenhar sobre uma premissa derrubada — contra a própria ordem ("isso mudaria o desenho"). O que É
sólido e aproveitável:
- **Para os caminhos Suprema (`suprema_state.py`) e PPPoker protobuf (`protobuf_state.py`)** a premissa
  VALE: `equity` é sempre `None` e os branches de §1.2 já caem nos defaults sem range. Para ESSES caminhos
  a moldura da D-C8 (documentar os defaults como política; marcar os ramos de equity como não-decisórios)
  é coerente e poderia ser especificada — **restrita a eles**, com o OCR explicitamente de fora até a
  decisão do §3. (Proposta de reescopo, a Camille decide: Passo 4 só cobre Suprema/protobuf; o OCR vira
  item próprio.)
- A matemática de equidade (`equity_vs_range`, narrow, penalidade multiway) permanece **intocada** em
  qualquer desfecho (D-C8).

---

## 5. Pontos abertos `[A CONFIRMAR]` (nada inventado)
- **AC-1:** desfecho do §3 (AC-STOP-1/2/3) — é a decisão que destrava o resto do Passo 4.
- **AC-2:** reescopo proposto — Passo 4 cobre só Suprema/protobuf e o OCR vira item separado? (§4)
- **AC-3:** para os defaults sem range (caminhos onde a premissa vale), quais hoje o Eduardo considera
  "endurecidos o suficiente" e quais quer revisitar — item a item, sem mudança por inferência. (Só faz
  sentido depois de AC-1/AC-2.)
- **AC-4:** `villain_line` como entrada não-equity (ex.: `POOL_UNDERBLUFF_FOLD_TOP_PAIR` em `:784-786`) —
  é default aceito ou candidato a revisão? (Lido do código, não da auditoria.)
- **AC-5:** critério de "range confiável" da D-C8 — packs validados contam? (liga a AC-STOP-2.)

---

## 6. Plano de testes (condicional ao desfecho do §3)
Fica **bloqueado** até AC-1, porque o alvo (quais branches viram lab-only e em quais caminhos) depende dele.
Esqueleto já fixável: (a) marcação lab-only verificada por teste no código + docs **apenas nos caminhos
onde a premissa vale**; (b) regressão pós-flop sem mudança fora do escopo decidido (a suíte
`test_postflop_*` existente verde — ela EXERCITA os branches de equidade com `villain_range` explícito, logo
não pode ser quebrada por marcação lab-only); (c) critério (ii) O-6: evidência isolada + prova relativa base
vs branch, mesmo ambiente; preservação P1/P2(P4)/P3(P0.3)/commit_authority. **Não** se cria teste que
remova a equidade do OCR sem a decisão do §3.

---

## 7. Limites desta entrega
Documento apenas; nenhum código de produção. Branch `next/ep03-passo4` (de `418106d`), push só nela, sem
merge/deploy, Stable intocado. **PARAR E REPORTAR acionado** (§3): a premissa "equity sempre None no vivo" é
falsa no operador OCR — reportado com traço completo, sem inventar desfecho. Próximo: decisão da
Camille/Eduardo sobre §3 → revisão da spec → autorização → diff.
