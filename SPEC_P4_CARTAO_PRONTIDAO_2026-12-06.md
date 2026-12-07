# SPEC — P-4 Cockpit: cartão de PRONTIDÃO honesto

**Data:** 2026-12-06 · **Branch:** `next/op-p4-prontidao-card` · **Base:** `6abf882` (tip integrado — já tem o O-4 cartão honesto + o N4 grind-gate).
**Worktree:** `C:/NVT_NEXT/wt-p4` · **Padrão da casa:** SÓ DOCS (produção byte-idêntica; patch **NÃO aplicado**; implementação é ordem SEPARADA, pré-autorizada pós-Camille / fluxo F-10).

## 1. Objetivo (OP-1 / P-4)

Adicionar ao cockpit um **cartão de PRONTIDÃO**: um resumo visível de se o sistema está **pronto para operar**, pela MESMA filosofia honesta do O-4 (que eliminou o `saude=100` falso):

- **verde SÓ com prova**; amarelo/vermelho **com o motivo**;
- **sinal sem fonte = "desconhecido" ("—"), NUNCA "ok"** (nenhum verde falso);
- nenhuma fonte inventada: cada sinal mapeia um dado REAL que o cockpit **já** expõe, ou é declarado **pendência de dado**.

## 2. Onde o cartão nasce (backend) e aparece (front)

- **Backend:** nova função pura `_readiness(agent, today)` em `painel_cockpit.py`, incluída no `build_data()` como a chave **`readiness`** (ao lado de `agent`). Reusa `_agent()` (já calculado no mesmo `build_data`, evitando recomputar), `_grade_store()`/`_grade_payload()` e `_read_day_presets()`. Tolerante: qualquer erro de fonte degrada p/ `unknown`, nunca quebra. Servida sem rota nova (sai no `/api/data` existente e no HTML estático injetado).
- **Front:** cartão `#readiness` (`painel_cockpit.html`) no topo da **Visão Geral** (acima dos KPIs), renderizado por `renderReadiness()` a cada `loadData()` (igual ao `renderAgent()`; entra no auto-refresh de 15 s que já existe). O front **não** inventa: só pinta o `state`/`detail`/`source` que o backend emitiu; `unknown`→cinza "—".

## 3. Sinais do cartão — CAMPO → FONTE REAL (nada inventado)

Cada sinal é `{key, label, state, detail, source}`. `state ∈ {ok, warn, bad, unknown}`.
`ok`=prova boa · `warn`=estado conhecido sub-ótimo/intencional · `bad`=prova de falha · `unknown`=sem fonte ("—").

| # | Sinal (`key`) | Fonte REAL | ok (verde) | warn (amarelo) | bad (vermelho) | unknown ("—") |
|---|---|---|---|---|---|---|
| S1 | **Grade do dia** (`grade`) | `_grade_payload(today)` — o MESMO `grade_store` do `/api/grade` | ≥1 torneio na grade de hoje | janela definida, 0 torneios | 0 torneios e sem janela | `grade_store` ausente/erro |
| S2 | **Agentes vivos** (`agents`) | **Frescor dos estados** (`_agent().platform`/`conexao`/`paused`): `estado_mesa.json`<90s=PPPoker, `estado_suprema_*`<90s=Suprema | algum estado fresco (`platform` resolvido) | `agent_pause.flag` presente (pausado ≠ falha) | `conexao is False` (estado existe, obsoleto >90s) | nenhum estado fresco e nenhum arquivo |
| S3 | **Percepção** (`perception`) | **Componentes de `_agent().health`** (Captura de mesa / Leitura de cartas / Conexão), cada um `ok=True/False` só com base real, senão `None` | todos os componentes `True` | alguns `True`, resto `None` (parcial) | algum componente `False` (lista quais) | todos `None` / sem telemetria |
| S4 | **Gate de grind (N4)** (`grind_gate`) | **NÃO HÁ fonte persistente** (ver §4) | — | — | — | **sempre** (pendência de dado) |
| S5 | **Stop-loss** (`stop_loss`) | `day_presets.json` (campo hoje ausente) + FATO do memo N4 (feed de PnL inexistente ⇒ INERTE) | — (nunca: sem proteção armada) | sempre: "não configurado e INERTE" (ou "configurado porém inerte" se um dia houver `stop_loss_bb`) | — | — |
| S6 | **Presets do dia** (`presets`) | `_read_day_presets()` (`/api/day`) | plataformas + orçamento do dia preenchidos | — | em branco = **BLOQUEADO** (lista o que falta) | presets indisponíveis |

Observações de fidelidade:
- **S2** usa `platform` como prova de vida porque ele já resolve procedência de **qualquer** produtor fresco (inclui a Suprema-DUO, cujo `status` o `_agent()` não liga por só olhar `estado_mesa.json` — limitação herdada do O-4, documentada, não contornada com invenção).
- **S3** reusa **exatamente** o bloco `health` que o O-4 tornou honesto (3 componentes reais). Não cria sinal novo de clique (que não existe).
- **S6** reflete a política da casa "campo financeiro em branco = BLOQUEADO (nunca 0)" — é a pré-condição real da operação ARMADA; já tinha fonte (`day_presets.json`), só não estava resumida.

## 4. S4 (gate N4) e S5 (stop-loss): o que é PENDÊNCIA DE DADO (não inventar)

- **S4 — Gate de grind (N4):** o grind-gate aplicado em `6abf882` (`grade_runner._grind_should_stop` + `run_tick`/`run_timechip_tick`) só **LOGA** as linhas `[GRADE][GRIND-STOP]` / `[GRADE][GRIND-GATE]` no log do runner. **NÃO publica estado** em arquivo/flag que o cockpit leia. Logo, por honestidade, S4 é **sempre `unknown`** ("o runner não publica o estado do gate N4"). **PENDÊNCIA DE DADO:** para S4 virar sinal real, o runner precisaria gravar algo como `logs/grind_gate.json` `{stopped: bool, reason, ts}` (atômico, como o `agent_cmd.json`), e `_readiness_grind_gate()` leria a frescor + `stopped`. **Não implementado aqui, não inventado.**
- **S5 — Stop-loss:** FATO do `MEMO_OP_N4_GRIND_PLANNER` — o **feed de PnL do dia não existe cabeado** (o runner chama `should_stop(pnl_bb=0.0)`), então o ramo stop-loss **nunca dispara**: o stop-loss está **INERTE**. Além disso o cockpit **não guarda** `stop_loss_bb` nos presets do dia. Por isso S5 é `warn` honesto (há uma rede de segurança prevista, mas **não armada**), **nunca `ok`**. **PENDÊNCIAS:** (a) adicionar `stop_loss_bb` aos presets do dia (`_normalize_presets`/UI) se o Eduardo quiser configurá-lo pelo cockpit; (b) o feed de PnL do dia (trabalho da ordem de implementação do N4).

## 5. Veredito agregado — `_readiness_verdict`

Padrão honesto adotado (regra dura: `unknown` jamais vira `ok`):

1. qualquer sinal `bad` ⇒ **NÃO PRONTO** (vermelho);
2. senão, qualquer `unknown` ⇒ **NÃO CONFIRMADO** (cinza) — não dá para afirmar prontidão;
3. senão, qualquer `warn` ⇒ **PRONTO COM RESSALVAS** (amarelo);
4. tudo `ok` ⇒ **PRONTO** (verde).

**Consequência honesta hoje:** como **S4 é sempre `unknown`** (pendência) e **S5 é sempre `warn`** (inerte), o veredito **nunca** atinge "PRONTO" verde enquanto essas pendências de dado não forem resolvidas. Isso é **correto e intencional** — o cartão não pode afirmar prontidão total sem prova. (Smoke em dev limpo deu `NÃO PRONTO`: grade/presets `bad`, agents/perception/grind_gate `unknown`, stop-loss `warn`.)

## 6. Pontos [DECISÃO DO EDUARDO]

1. **[DECISÃO] Limiar de "grade pronta" (S1):** ≥1 torneio ativo? só `auto_join`? janela obrigatória? (padrão proposto: ≥1 torneio ⇒ verde; só janela ⇒ amarelo).
2. **[DECISÃO] Sinais DUROS vs informativos no veredito:** quais sinais podem derrubar o verde, e **se `unknown` deve bloquear** o "PRONTO" (padrão proposto: sim, bloqueia — honesto). Em particular, se **S4 (gate N4) `unknown`** e **S5 (stop-loss) `warn`** devem ser tratados como "informativos" (não bloqueiam) ou "duros" (bloqueiam, como no padrão).
3. **[DECISÃO] Stop-loss (S5):** a **ausência** de stop-loss deve bloquear a prontidão (proteção de lucro)? E o cockpit deve passar a **configurar** `stop_loss_bb` nos presets do dia?
4. **[DECISÃO] Campos obrigatórios de preset (S6):** o conjunto mínimo p/ "pronto" (proposto: plataformas + orçamento do dia; banca = informativa).

## 7. Pendências de DADO (o cockpit ainda não tem)

- **P-D1:** estado publicado do **gate N4** (`logs/grind_gate.json` ou equivalente) — bloqueia S4 sair de `unknown`.
- **P-D2:** **feed de PnL do dia** cabeado ao runner e/ou um `stop_loss_bb` nos presets — bloqueia S5 virar prova positiva.
- **P-D3 (herdada do O-4):** `_agent().status` não liga ONLINE para sessão **só-Suprema** (só olha `estado_mesa.json`); S2 contorna usando `platform`, mas o `status` global segue com a limitação. Follow-up, não inventado aqui.

## 8. Entregável de implementação (NÃO aplicado)

`DIFF_P4_CARTAO_PRONTIDAO_2026-12-06.patch` (byte-exato vs `6abf882`) implementa §2–§5:
- `painel_cockpit.py`: bloco `_readiness*` (sinais S1–S6 + `_readiness_verdict` + `_sig`) inserido após `_agent()`, e `build_data()` passa a calcular `agent` uma vez e a emitir `readiness=_readiness(agent)`.
- `painel_cockpit.html`: CSS do cartão (`.ready`/`.rgrid`/`.rsig`…), o `<div class="card ready" id="readiness">` no topo da Visão Geral, `const RSTATE` + `renderReadiness()`, e a chamada em `loadData()`.

**Provas** (ver nota de resolução): `git apply --check` **plain** + **`--cached`** vs `6abf882` OK; `py_compile` da cópia pós-patch OK; `py_compile` + `import` + `_readiness()`/`build_data()` com o patch aplicado EM TEMP (apply→testa→`git checkout`) OK; **`git diff` dos arquivos de produção = 0** (patch revertido). Produção no branch permanece **byte-idêntica** a `6abf882` (patch não aplicado).
