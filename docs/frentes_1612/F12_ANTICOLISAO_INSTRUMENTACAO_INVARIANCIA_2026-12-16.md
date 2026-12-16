# F12 — Instrumentação Anti-Colisão (SÓ-LOG) + Prova de Invariância

Branch: `frente/f12-anticolisao-log` · Worktree: `_wt_f12` · Data: 2026-12-16

## Objetivo (item estrutural do F7)

O log de decisão (`shadow_mode`) não registrava se havia um 🔴 **amigo/time** (parceiro) na
**mesa** / na **mão** quando o herói agiu, nem a **ação do herói** contra ele. Sem esse campo a
anti-colisão não é mensurável. O F12 cria **só esse campo**. Zero mudança de comportamento.

## O que foi adicionado

### Campo novo: `anticollision` no registro do log de decisão
`shadow_mode.make_record(...)` ganhou o kwarg opcional `anticollision=None`. Quando presente,
é gravado como chave `anticollision` do registro JSONL. Estrutura:

```json
"anticollision": {
  "red_at_table": true,          // há 🔴 amigo/time sentado
  "red_in_hand": true,           // algum deles ATIVO na mão disputada (null = desconhecido)
  "hero_action": "raise",        // ação do herói contra ele (= bot_action)
  "partners": [{"seat":"seat3","uid":"U_FRIEND","source":"tag","tag":"nvt","in_hand":true}],
  "sources": ["tag"]             // "tag" (tag manual de time) e/ou "duo" (2ª conta do operador)
}
```

### Módulo novo PURO: `anticollision_log.py`
`anticollision_field(advice, *, hero_action, seats=None)` monta o campo lendo **apenas** a
sombra JÁ pendurada no `advice` quando o shadow grava a decisão:
- `advice['tag_plan_shadow']['seats']` — tags manuais por assento (fonte `tag_live.attach_shadow`);
- `advice['duo_avoid_shadow']['partners']` — a outra conta do operador (fonte `duo_avoid`).

Classifica como 🔴 amigo/time quem tem **tag canônica de time/parceiro** (`tag_plan.canonical`:
pré-F9 `nvt`, apelidos `time`/`time_nvt`/`parceiro`) **ou** é parceiro-duo. "na mesa" × "na mão"
sai do `seats` do estado (quem está ATIVO). Sem `seats`, `in_hand=None` (não chuta). Retorna
`None` quando NÃO há 🔴 — mantendo as linhas sem parceiro **byte-idênticas** ao formato anterior.
PURO: não muta o advice, não lê tela, não clica, não importa Frida/rede.

## Arquivos tocados (prova de que SÓ o log mudou)

| Arquivo | Mudança | Toca decisão/clique? |
|---|---|---|
| `shadow_mode.py` | `make_record` ganha kwarg `anticollision` opcional; gravado **após** o `verdict`, fora do `classify_decision` | Não (só o registro) |
| `suprema_agente.py` | dentro de `_emit_shadow` (telemetria): calcula `_anticol` do `advice`+`_seats` já presentes e passa a `observe` | Não (lê read-only, depois da decisão/plano) |
| `operar_mesa.py` | idem dentro de `_emit_shadow` (advice=`result['advice']`, seats do `table_state`) | Não |
| `anticollision_log.py` | **novo**, módulo puro | Não |
| `test_anticollision_log.py` | **novo**, testes | Não |

`git diff --stat` dos tocados: `shadow_mode.py +9/-1`, `suprema_agente.py +13/-1`,
`operar_mesa.py +12/-1` (3 arquivos, 31 inserções, 3 remoções). O **caminho de clique/execução**
(executor/validator/worker/plan) está **intocado** — nenhuma dessas superfícies aparece no diff.

## Prova de invariância (padrão F9: antes × depois)

### (a) Corpus de replay — decisões byte-idênticas
Único corpus de replay disponível nesta worktree:
`research/ppp_il2cpp/estado_mesa_multitable_20261120.json` (2 mesas).

Procedimento: snapshot `python pppoker_replay.py` com a árvore F12; `git stash` dos 3 arquivos
tocados; snapshot de novo (base); `git stash pop`; `diff`.

```
=== BEFORE (sem F12) e AFTER (com F12) ===
  [PPP 14603957] pos=None hero=['5c', '8d'] board=['Kc'] pot=3.0bb to_call=1.0bb -> ABSTAIN (BOARD_PARCIAL_len1)
  [PPP 14603993] pos=None hero=['9s', '7d'] board=['Qs'] pot=7.0bb to_call=0.0bb -> ABSTAIN (BOARD_PARCIAL_len1)
RESULTADO: diff vazio -> REPLAY IDENTICAL
```
Snapshots: `replay_before.txt` / `replay_after.txt` (scratchpad da sessão). **Nenhuma decisão
muda** (recommended/size/status idênticos). Esperado por construção: o caminho de decisão
(`pppoker_replay` → `protobuf_state` → advisor/ranges) **não importa** nenhum dos arquivos
tocados; o campo vive só no `shadow_mode`, que o replay nem exercita.

### (b) Invariância estrutural do `make_record`
`test_anticollision_log.test_make_record_verdict_identico_com_e_sem_campo`:
- `verdict` IDÊNTICO com e sem o campo (ele não entra em `classify_decision`);
- sem parceiro → a chave `anticollision` é **omitida** (registro byte-idêntico ao anterior);
- com parceiro → removendo a chave nova, o registro é **igual** ao antigo (aditivo puro):
  `rec_com - {anticollision} == rec_sem` → `True`.

### (c) Caso sintético (o corpus real é tagless, como o F7 mediu)
Esta worktree **não tem** `logs/player_tags.json`, `logs/suprema_raw/*.jsonl` nem `exploit_db`
— tags zeradas. Logo o corpus real só exercita o caminho `anticollision=None` (nenhum 🔴). Para
provar que o campo **funciona quando o dado existe**, caso sintético de um 🔴 amigo/time (tag
`nvt`) ativo na mão, com o herói dando raise:

```
CAMPO: {"red_at_table": true, "red_in_hand": true, "hero_action": "raise",
        "partners":[{"seat":"seat3","uid":"U_FRIEND","source":"tag","tag":"nvt","in_hand":true}],
        "sources":["tag"]}
verdict SEM campo: segue_gto
verdict COM campo: segue_gto          <- IDÊNTICO
DECISAO IDENTICA (rec - {anticollision} == rec antigo): True
```

## Testes

- `test_anticollision_log.py` (novo): 8 casos — helper puro (tag nvt mesa/mão; apelidos sem F9;
  sem seats→in_hand None; na mesa mas não na mão; fonte duo; dedup duo>tag) + invariância do
  `make_record`. **8 passed.**
- Suítes relevantes re-rodadas, **sem regressão**:
  `test_anticolisao_wiring test_duo_avoid test_duo_partner test_villain_stats_shadow
  test_suprema_shadow_executed` → 56 passed;
  `test_shadow_mode test_operar_mesa test_suprema_agente` → 66 passed.
- `python -c ast.parse` em todos os arquivos tocados: OK.

## Nota de acoplamento ao F9 (honesta)

O detector NÃO importa nenhum módulo do F9 (branch não mergeada). Usa `tag_plan.canonical`
(pré-F9) + o set `FRIEND_TEAM_TAGS = {nvt, amigo, time}`. Pré-F9 casa por `nvt` (e apelidos
`time`/`time_nvt`/`parceiro`, que `canonical` já resolve para `nvt`). Se/quando o F9 renomear o
canônico de time para `amigo`, `canonical('nvt')` passará a devolver `amigo`, que o set já inclui
— o detector **continua correto sem alteração** e sem acoplamento. Não foi preciso o canônico do
F9 para registrar isto honestamente.

## Cerca respeitada

Só o CAMPO de log foi adicionado. Nenhuma lógica de decisão foi tocada (nada arma, sombra segue
sombra, clique intocado). A instrumentação segue o mesmo padrão já aprovado no `_emit_shadow`
(A1 `click_result` 15/12; Passo B `size_bb` 16/12): telemetria read-only depois da decisão.
