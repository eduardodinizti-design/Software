# Nota de resolução — D-CORPUS-1 (esquema do sample do observer)

**Data:** 2026-12-06 · **Branch:** `next/fase2-dcorpus1-diff` · **Base:** `d82ed06` · SÓ DOCS.

## Decisão
Os quatro campos (`room`, `position`, `actions`, `bb`) **são todos deriváveis** do que a captura JÁ expõe no `hand` dict do `HandAccumulator`. Nenhum campo novo de captura foi inventado; nenhum dos quatro virou pendência de fonte.

- `room`, `bb`: leitura direta do `hand` dict (`room` já estava na observação, só não era persistido).
- `actions`: espelho de `line_of` sobre `hand["streets"]` (nova `actions_of`), no formato exato do `by_sizing`.
- `position`: **reúso** do deriver canônico e testado `protobuf_state.assign_positions` (rótulos `_CORE`, com CO/BTN/SB), a partir de `button_seat`+`seats`+`posts`. Import LAZY+guardado → o observer segue testável sozinho e nunca importa o caminho de decisão (top-level de `protobuf_state` é puro; advisor é function-local).

## Invariantes mantidas
- **Produção byte-idêntica:** o `.py` NÃO está alterado no commit (`git diff -- '*.py'` = 0). A mudança vai só como `.patch` não aplicado.
- **Sombra/pura:** sem advisor/commit_authority; fail-safe `position=None` (abstém, nunca chuta).
- **Sem migração destrutiva:** o agregador (`199e473`) lê todo campo com `.get(...)`; samples antigos seguem legíveis e caem nos defaults (`"desconhecida"`/`"NA"`/vazio). Mudança puramente aditiva.

## Pendência declarada (não inventada)
Paridade inter-plataforma do `hand` dict: `position` deriva no caminho **PPPoker** (HandAccumulator fornece `button_seat`/`seats`/`posts`). **Suprema/X-Poker** precisam expor os mesmos campos (ou adaptador `EVENTOS_V1`/A3). Até lá, `position=None` (abstém). Fora desta frente.

## Provas (nesta sessão)
- `python -m py_compile observer_showdowns.py` (edição viva): **PY_COMPILE_OK**.
- `git apply --check DIFF_D-CORPUS-1_OBSERVER_SCHEMA_2026-12-06.patch`: **APPLY_PLAIN_OK**.
- `git apply --check --cached ...`: **APPLY_CACHED_OK**.
- Patch aplicado a cópia TEMP + `py_compile` do pós-patch: **POSTPATCH_PY_COMPILE_OK**; TEMP descartada.
- `git diff --stat -- '*.py'`: vazio (tree limpo) antes do commit.
- Validação funcional (cópia TEMP, módulo pós-patch): `position="BTN"` derivado; `actions=[{preflop/raises/220/to220},{flop/bets/150}]`; `bb=100`, `room="PPPoker"`; sample ANTIGO → `.get` devolve `None` em todos (backward-compat).

## Próximo passo
Revisão da Camille → implementação (aplicar o patch + adicionar os testes T-DC1-1..9 da spec §4). Fecha `by_position`/`by_sizing` e destrava `WIDE_STEAL` no F-7.
