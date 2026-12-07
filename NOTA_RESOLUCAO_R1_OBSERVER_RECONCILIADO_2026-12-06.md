# Nota de resolução — R-1 (observer reconciliado)

**Data:** 2026-12-06 · **Branch:** `next/fase2-observer-reconcile-diff` · **Base:** `d82ed06` · SÓ DOCS.

## Decisão
UM observer = `d82ed06` (load F-9 robusto, intacto) ⊕ esquema de 11 chaves. A 11ª chave que faltava ao D-CORPUS-1 é **`ts`** (recência), confirmada por inspeção do blob 2.6 `13f5c00` (11 chaves = 6 do F-9 + room/position/actions/bb/ts).

- `ts`, `actions`, `bb`, `room`: contrato 2.6 (`_hand_ts`, `actions_of` com `amount=to` no raise) — o que o pipeline validou.
- `position`: via D-CORPUS-1 (reúso LAZY+guardado de `protobuf_state.assign_positions`), **substituindo** o `position_of` ad-hoc do 2.6 pelo deriver canônico/testado.
- `last_seen` por jogador mantido em `observe()` (alimenta a VALIDADE no perfil 2.2 e o `V1 timestamps` do validador).

## Por que destrava a Fase 2
`pipeline_validator:96` fazia `book.profile(player, platform).to_dict()`. Com o observer 6-chaves, `room` ausente → plataforma `"desconhecida"` → `profile("V1","PPPoker")` None → `None.to_dict()` AttributeError. Com `room` persistido, a plataforma casa, `profile()` não é None e o `ts`/`last_seen` fazem o `V1 timestamps` passar.

## Invariantes
- **Produção byte-idêntica:** `.py` NÃO alterado no commit (`git diff -- '*.py'` = 0); mudança vai só como `.patch` não aplicado.
- **Sombra/pura:** `load` F-9 preservado; import de posições lazy+guardado; top-level de `protobuf_state` é puro (advisor/commit são function-local, não disparados). Teste de pureza F-9 verde.
- **Sem migração destrutiva:** agregador 2.6 lê tudo com `.get`; samples 6-chaves antigos coexistem com 11-chaves.

## Dupla-verificação (scratch)
- **F-9 VERDE:** `test_observer_showdowns.py` (d82ed06) contra o reconciliado → **6 passed** (inclui pureza de sombra + E2E HandAccumulator real).
- **Pipeline 2.6 ACEITA:** árvore `ef5cadb` + observer reconciliado → `profile()` não-None; `run_pipeline`+`validate` → **VALIDATED**, `V1_integridade` identity/opportunities/timestamps/showdowns = True; suíte 2.x completa (observer+aggregator+profile+stats_engine+intel+counter_hypotheses) → **66 passed**.
- **Forma:** `py_compile` OK; `git apply --check` plain+cached OK; patch→TEMP→`py_compile` OK (descartado); `git diff -- '*.py'`=0.

## Pendências
- Paridade inter-plataforma de `position` (Suprema/X-Poker precisam expor button_seat/seats/posts; até lá `position=None`) — herdada do D-CORPUS-1.
- Vocabulário de posição passa de MP/EP (position_of) para `_CORE` (LJ/HJ/…). Não afeta F-7 (CO/BTN/SB presentes) nem o `validate()`. Registrado p/ ciência da Camille.

## Próximo passo
Revisão da Camille → implementação (aplicar o patch + testes T-R1-1..8). Consolida a Fase 2: um único observer que passa F-9 e alimenta o pipeline 2.6.
