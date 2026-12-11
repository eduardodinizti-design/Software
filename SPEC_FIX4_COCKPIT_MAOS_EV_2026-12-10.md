# SPEC — FIX-4: cockpit com mãos (EV), favoritos e estudo leve · SÓ DOCS

**Bloco 2 / Entrega 2** · 2026-12-10 · branch `next/fix-henrique2.0-1012` · **SÓ DOCS, nada implementado.** Rito Blocos 0/1: gate da Camille → implementação só após aprovação. **Lei do Eduardo: LEVE por desenho.**

## Resumo de design (o que a spec decide)
O dado para reconstruir mãos **já existe**; **não há EV teórico por decisão** calculado hoje; o cockpit **não tem aba de mãos nem favoritos**. ⇒ O FIX-4 é **≈100% EXPOSIÇÃO** (rotas + aba + render reaproveitando readers prontos) **+ 1 store novo de favoritos**. **Nenhum cálculo de EV novo é obrigatório** se "EV" = `delta_bb` realizado (já gravado). Qualquer EV teórico é **refinamento opt-in**, com fórmula declarada, nunca métrica inventada.

---

## 1. Fonte das mãos (o que já é salvo · o que falta)
**Fonte estruturada = `logs/maos/maos.jsonl`** (HandRecorder). Writer `hand_recorder.py:25/135-150`; **reader pronto `hand_recorder.py:153` `load_hands()`**. Schema (`hand_recorder.py:41-49`):
`hand_id, ts, table_key, tournament{…}, hero{position,cards,stack_bb}, opponents[{id,seat,position,stack_bb,hud,nameplate_raw,category}], streets{preflop/flop/turn/river:{board:[],actions:[{actor,action,amount_bb,player_id}]}}, advice_trail[], result{outcome,delta_bb,showdown}`. Derivados no fechamento (`:82-103`): `hero_line`, `line_key`, `reached_street`, `opponent_ids`. Preenchido ao vivo por `hand_logger.py` (hero/cartas/pos/stack `:70-77`; adversários/HUD `:79-89`; board por street `:90-92`; rastro de conselho `:93-97`; resultado por delta de stack `:125-132`).

**Presentes para reconstruir a mão:** cartas do herói, board por street, ações por street de todos, posições, stacks, conselho do cérebro.
**Faltam/limitações (registrar na spec, não "consertar" à toa):**
- **Pote por street não é gravado** explícito (só derivável dos `amount_bb`). Para replay simples **basta cartas+ações** (existem); pote por street fica como *nice-to-have* (gravar em `streets[s].pot_bb` se um dia o replay exigir).
- `result.delta_bb` só é confiável com **mão seguinte consecutiva** (dois stacks, `hand_logger.py:127-132`); mão não-consecutiva → `outcome='unknown'/delta=None`. A UI deve tolerar `None` (não ordenar/colorir como 0).

**Outras persistências (NÃO são a fonte do FIX-4, mapeadas p/ não confundir):**
- `logs/shadow/decisoes.jsonl` (`shadow_mode.py:37/127-137`) = **por DECISÃO**, trilho/auditoria (sem board/sequência/delta/EV) — não serve de replay.
- **H2N texto** `logs/maos_h2n/<ano>/<mês>/<dia>/<torneio>.txt` (`hand_text_sink.py:28-53`, emissor `hand_history_emit.py:132`) = reconstrução textual completa; reutilizável como replay barato (exige parse p/ virar dado).
- `logs/pppoker_hands/pppoker_hands.jsonl` — hoje o cockpit só **conta** linhas (`painel_cockpit.py:46/433-436`).
- `logs/metrics/torneios_suprema.jsonl` — 1 linha por **torneio** (`suprema_results.py:159-177`), já exibido em Histórico/Carreira.

---

## 2. EV por mão (definição EXATA — sem inventar)
**Não existe** "EV da decisão" (chip-EV do spot) calculado/logado por mão hoje. Matéria-prima real:
1. **EV-por-ação de REFERÊNCIA** (do pack/solver): `preflop_advisor.py:778-784` `ev[act]=node['ev'][act][i]`, retornado com `ev_unit=node['evUnit']` (`:811`); árvore de referência `:888-889` (`ev_unit='reference_bb_relative_to_fold'`). **Propagado ao registro:** `hand_logger.py:93-97/122-124` → `advice_trail[].ev_bb` (`hand_recorder.py:64-70`). No `maos.jsonl`, `advice_trail[].ev_bb` pode ser um **dict {ação:valor}**, não escalar; só existe quando o pack tinha EV.
2. **Pós-flop (pot odds/equity)**: `required_equity = to_call/(pot+to_call)` (`preflop_equity.py:132-140`, usado `postflop_advisor.py:136/226-229`); `equity_vs_range` Monte Carlo (`preflop_equity.py:143`); `draw_equity` (`postflop_advisor.py:147-151`). **Vivem só em memória no advice** — não são persistidos por mão.
3. **EV REALIZADO = `delta_bb`**: `hand_logger.py:125-132`. `hand_db.py` já trata isso explicitamente (comentário `:9-10` "EV = delta_bb REALIZADO, não teórico"; `by_line` `:62-80`; `leaks()` `:83-87`; `profitable()` `:90-94`).

### Definições que a spec ADOTA (com fórmula, ancoradas)
- **EV da mão (padrão, LEVE) = `result.delta_bb`** (`hand_recorder.py:130-132`). Já pronto; é o default do cockpit. `None` quando desconhecido.
- **"EV perdido" por decisão (refinamento opt-in, só quando há nó com EV)** = `ev_bb[recommended] − ev_bb[bot_action]` do `advice_trail[]` (dict de `preflop_advisor.py:811`), carregando `ev_unit` junto. `None` quando não há nó. **Não é derivado ao vivo — é o EV que o pack gravou.**
- **(Fora de escopo do FIX-4, anotado)** "EV do call" pós-flop `= equity*(pot+to_call) − to_call` exigiria **gravar** equity/pot/to_call no `advice_trail` (hoje só em memória). **Não** implementar sem decisão de design — é mudança no registro, não exposição.

---

## 3. Funcionalidades (cada uma com âncora + nota "leve")
Cockpit = servidor **stdlib `http.server`** (SEM Flask), SPA único `painel_cockpit.html` (CSS+JS inline, SVG à mão, **sem libs/bundler**). Bundle `build_data()` `painel_cockpit.py:559-572`; rotas `do_GET :932-959`, `do_POST :963-995`. Abas atuais (`painel_cockpit.html:174-182` nav + `:709-728` `show()`): Visão Geral, Grade do Dia, Resultados, Galeria, Histórico, Carreira, Controle do Agente — **sem "Mãos"**. Persistência = JSON/JSONL em `logs/` (sem banco), escrita atômica `tmp+os.replace`.

1. **Listar últimas mãos** — helper `_maos(n)` ao lado de `_results` (`painel_cockpit.py:161`) + rota **`/api/maos?limit=N`** perto de `:943`, lendo `hand_recorder.load_hands()` (`:153`). Aba nova (`<a data-k="maos">` em `html:174-182`; `<section id="s-maos">`; ramo em `show()` `:709-728`; `renderMaos()` análogo a `renderResultados`). **Leve:** reader pronto; **paginar por `limit`, NÃO embutir no bundle `/api/data`** (evita peso). Zero cálculo novo.
2. **Favoritar (persistência)** — **não existe store hoje**; o padrão a copiar é `result_edits.py` (save/delete atômico, `:58-104`, grava `logs/metrics/result_edits.json`). **Spec:** módulo mínimo espelhando-o → **`logs/metrics/hand_favorites.json` = `{hand_id: true}`**; rotas **POST/DELETE `/api/maos/fav`** perto de `painel_cockpit.py:989` (onde já vivem `results/edit`). **Leve:** chave = `hand_id` (`hand_recorder.py:41`, estável/único); IO tolerante do `result_edits`; 1 JSON pequeno, zero dependência.
3. **Ordenar por maior EV perdido** — ordenação dentro de `_maos()`. **Padrão LEVE:** por `result.delta_bb` ascendente (maiores perdas); `hand_db.leaks()/by_line()` (`hand_db.py:83-94`) já rankeiam em nível de **linha** — reaproveitar. **Refinamento opt-in:** `ev_bb[recommended]−ev_bb[bot_action]` do `advice_trail` (só mãos com EV de nó). Tolerar `None`.
4. **Estudo leve (replay simples)** — rota **`/api/maos/<hand_id>`** devolvendo o registro cru do HandRecorder; front percorre `streets[preflop/flop/turn/river]`. **Leve:** **NÃO** montar engine animado — render estático do registro estruturado (`hand_recorder.py:41-49`) **ou** exibir o texto H2N já emitido (`hand_text_sink.py`/`hand_history_emit.py:132`). Pote por street ausente (§1) — replay usa cartas+ações.

**Bônus quase de graça:** `maos.jsonl` já traz `line_key/hero_line/reached_street` e `hand_db.py` já tem `leaks/profitable/by_opponent` → "estudo leve" (linhas menos-EV, adversários) é só expor `hand_db` por uma rota.

---

## 4. Onde mora no cockpit + custo no bundle
- **Back-end:** `_maos()/_hand_detail()` ao lado de `_results` (`painel_cockpit.py:161-182`) + rotas em `do_GET ~:943` e `do_POST ~:989`; leitura via `hand_recorder.load_hands` + agregação `hand_db.py`.
- **Front:** aba + `<section>` + ramo em `show()` + `renderMaos()` — tudo HTML/JS **inline** no `painel_cockpit.html` (775 linhas hoje). Sem bundle novo, sem npm, sem minificação.
- **Custo:** **desprezível** se seguir o padrão (texto inline). Único risco de peso = carregar muitas mãos de uma vez → **mitigado** servindo sob demanda (`/api/maos?limit=N`, detalhe por `hand_id`), nunca no bundle `/api/data`.

---

## 5. Critérios de aceite propostos (para a implementação futura)
- **AC-1:** `/api/maos?limit=N` devolve as N últimas de `maos.jsonl` via `load_hands()`, **sem** inflar `/api/data`; `limit` respeitado.
- **AC-2:** `delta_bb=None` (mão não-consecutiva) é exibido como "—"/desconhecido, **nunca** como 0, e não entra no topo do "EV perdido".
- **AC-3:** favoritar cria/remove `hand_id` em `hand_favorites.json` **idempotente** (favoritar 2× = 1 entrada; desfavoritar ausente = no-op), escrita atômica, sobrevive a reinício do cockpit.
- **AC-4:** ordenação por EV perdido usa `delta_bb` por padrão; o modo "EV teórico" só ordena mãos com `advice_trail[].ev_bb` e carrega `ev_unit` (sem fabricar valor onde não há nó).
- **AC-5:** replay reconstrói board+ações por street a partir do registro, **sem** engine de animação; funciona com o dado atual (sem pote por street).
- **AC-6 (peso):** `painel_cockpit.html` continua sem libs externas/bundler; nenhuma dependência nova além de 1 JSON de favoritos.

*Relaciona: [[nvt-painel-cockpit-metricas-0312]] · [[nvt-cash-winrate-linhas]] · [[nvt-leak-auditor-nativo]] · [[nvt-instrumentacao-medicao-2811]]. Arquivos: `hand_recorder.py` · `hand_db.py` · `shadow_mode.py` · `hand_logger.py` · `painel_cockpit.py/.html` · `result_edits.py` · `hand_text_sink.py`.*
