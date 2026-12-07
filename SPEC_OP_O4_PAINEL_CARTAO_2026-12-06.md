# SPEC — O-4 Painel: cartão do agente HONESTO (G-B1/G-B2)

**Data:** 2026-12-06 · **Branch:** `next/op-painel-cartao` · **Base:** `5c43d7a`
**Worktree:** `C:/NVT_NEXT/wt-op-o4` · **Padrão da casa:** SÓ DOCS (produção byte-idêntica; patch NÃO aplicado; implementação é ordem SEPARADA).

## 1. Defeito (G-B1/G-B2)

O cartão "Agente (Ao Vivo)" do cockpit (`painel_cockpit.py::_agent()`, consumido por
`painel_cockpit.html` em `renderAgent()` e `renderControle()`) tem:

- **`saude` fixa em 100** — métrica INVENTADA. `_agent()` faz `ag["saude"] = 100` sempre que o
  estado está fresco (linha 420 @ `5c43d7a`). Não há fonte real para um número 0-100.
- **Campos nunca populados** — `platform`, `current_tournament`, `next_tournament`, `ultima_acao`
  são inicializados `None` e NUNCA recebem valor. O front já degrada `None → "—"` (honesto), mas o
  cartão fica permanentemente vazio nesses campos.
- **"Execução de ações"** no bloco de saúde com `ok: None` fixo (linha 442 @ `5c43d7a`) — indicador
  sem sinal real.

O front NÃO inventa (já trata `null → "—"` e `saude!=null?…:"—"`); **o defeito é 100% no backend
`_agent()`**, que emite a constante 100 e deixa os campos reais no chão.

## 2. Mapa CAMPO → FONTE REAL (todas as fontes JÁ existem no repo)

| Campo | Fonte real mapeada | Decisão |
|---|---|---|
| `platform` | **Procedência dos arquivos de estado FRESCOS** (< 90 s). `logs/estado_mesa.json` fresco ⇒ "PPPoker" (emitter protobuf do PPPoker, `iniciar_pppoker`/`emitir_seats`). Algum `logs/estado_suprema_<pid>.json` fresco ⇒ "Suprema" (gravado por `suprema_agente._estado_suprema_loop`, 1 por conta do duo). | **POPULAR** compondo a lista de plataformas com estado fresco (`"PPPoker"`, `"Suprema"`, ou `"PPPoker + Suprema"`). Nenhum estado fresco ⇒ `None` ("—"). |
| `current_tournament` | Campo `room` das mesas FRESCAS do `estado_mesa.json` (ex.: `"BINGO"`, confirmado em `research/ppp_il2cpp/estado_mesa_multitable_20261120.json`). Metachaves (`_hero_turn`, prefixo `_`) são puladas (convenção `ppp_guards._META_PREFIX`). | **POPULAR**: 1 nome, ou `"<nome> (+N)"` p/ multi-mesa. Escopo PPPoker (a Suprema usa arquivos por conta com tids prefixados `sup:<pid>:`; extrair nome de torneio dela é follow-up — **não inventar**, apenas não contribui nome ainda). |
| `next_tournament` | `grade_store.GradeStore.next_due(date, now)` — torneio `active`+`auto_join` com estado computado `PROXIMO`/`INICIANDO`, devolve o dict do torneio (`name`, `time`). É o MESMO store que o cockpit já expõe em `/api/grade` (`_grade_store()`/`_grade_payload`). | **POPULAR**: `"<name> · <time>"`. Módulo ausente / sem torneio ⇒ `None` ("—"). Tolerante (try/except). |
| `ultima_acao` | Última linha de `logs/shadow/decisoes.jsonl` → `bot_action` + `ts`. Escrito por `suprema_agente` via `shadow_mode.ShadowMonitor` (ARMADO por padrão em toda sessão; kill-switch `NVT_SHADOW`). Shape confirmado em `shadow_mode.py` (`ts` ISO, `bot_action`, `spot`, …). | **POPULAR**: `"<bot_action> · <HH:MM:SS local>"`. Sem arquivo ⇒ `None` ("—"). |
| `saude` (número 0-100) | **NÃO EXISTE fonte real.** Um 0-100 exige peso/limiar inventados. | **ELIMINAR** (opção (b) da ordem): remover o número e **mostrar os componentes** reais (bloco `health`, já existente e honesto). Ver §3. |
| `health › "Execução de ações"` | **Sem sinal real de CLIQUE.** O `decisoes.jsonl` é log de DECISÃO (DRY — registra mesmo sem clicar); a flag de pausa é sinal à parte (pausado ≠ falha). Não há log de confirmação de clique. | **REMOVER** o indicador (opção ordenada "se não existir, remover"). Alternativa documentada: RELABEL p/ "Decisão registrada" ligado à frescor do `decisoes.jsonl`, se o Eduardo preferir mostrar atividade de decisão. |

Campos já honestos mantidos intactos: `mesas_ativas` (`screen_count.total()`), `torneios_detectados`
(contagem de mesas frescas, agora sem metachaves), `maos_capturadas` (`pppoker_hands.jsonl`),
`ultima_captura` (mtime do estado), `conexao`/`status` (frescor do estado), `paused` (flag).

## 3. `saude`: decisão e por que NÃO há fórmula composta

A ordem oferece (a) compor um número dos sinais reais **com fórmula escrita** ou (b) remover o número
e mostrar os componentes. Um escore 0-100 composto exigiria atribuir **peso** a cada sinal
(Captura / Leitura / Conexão) e **limiares** de corte — nenhum deles tem fonte; seriam inventados.
Pela REGRA DURA ("sem inventar peso/limiar sem fonte") e pela cláusula de PARADA da ordem, **adoto a
opção (b)**: eliminar `saude` e exibir os COMPONENTES reais que já existem no bloco `health`
(Captura de mesa / Leitura de cartas / Conexão — cada um `ok:True/False` só com base real, senão
`None`→"—"). O `health` também alimenta o estado `ERRO` do pill (`agentState()`), que já é honesto.

> Se, mesmo assim, o Eduardo quiser um número, a ÚNICA composição não-inventada é uma **contagem
> transparente** "N de M checagens OK" (peso igual, sem limiar) — fica registrada como opção, **não
> implementada** sem ordem.

O front também perde a linha hardcoded `"💚 Saúde …%"` nos dois arrays de linhas
(`renderAgent` e `renderControle`), pois o campo deixou de existir — evita um "—" pendurado. O card
separado "Indicadores de Saúde" (`#ctl-health`) continua mostrando os componentes.

## 4. Plano de testes (LISTADO — não implementado nesta ordem)

1. **platform reflete procedência**: `estado_mesa.json` fresco ⇒ `"PPPoker"`; + `estado_suprema_*`
   fresco ⇒ `"PPPoker + Suprema"`; nenhum fresco ⇒ `None`.
2. **estado fresco vs obsoleto muda o valor**: com `estado_mesa` obsoleto (> 90 s), `platform`,
   `current_tournament` e `conexao` caem p/ `None`/`False` e `status` = OFFLINE.
3. **current_tournament de `room`**: 1 mesa ⇒ nome puro; 2 mesas ⇒ `"<nome> (+1)"`; metachave
   `_hero_turn` não conta em `torneios_detectados`.
4. **next_tournament de `grade_store.next_due`**: torneio PROXIMO/auto_join ⇒ `"<name> · <time>"`;
   grade vazia / módulo ausente ⇒ `None` (tolerante, não quebra).
5. **ultima_acao da última linha do `decisoes.jsonl`**: `bot_action`+`ts`→`"raise · HH:MM:SS"`;
   arquivo ausente ⇒ `None`.
6. **`saude` reflete os componentes / não é número**: `"saude"` não está no dict de `_agent()`; o
   front não renderiza linha numérica de Saúde; o bloco `health` tem os 3 componentes reais.
7. **campo sem fonte não vira número**: nenhum campo recebe constante; todo campo sem fonte = `None`.

## 5. Entregável de implementação (NÃO aplicado)

`DIFF_OP_O4_PAINEL_CARTAO_2026-12-06.patch` (byte-exato vs `5c43d7a`) implementa §2/§3 em
`painel_cockpit.py` (`_agent()` + 2 constantes `_SHADOW_DEC`/`_SUPREMA_GLOB`) e `painel_cockpit.html`
(remoção das 2 linhas numéricas de Saúde). **Provas** (ver nota de resolução): `git apply --check`
plain + `--cached` vs `5c43d7a` OK; `py_compile` da cópia aplicada OK; smoke test fresco/obsoleto
confirmou o mapa campo→fonte. Produção no branch permanece **byte-idêntica** (patch não aplicado).
