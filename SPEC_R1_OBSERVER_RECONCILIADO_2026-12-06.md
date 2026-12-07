# SPEC — R-1: observer_showdowns reconciliado (F-9 ⊕ esquema 11 chaves ⊕ D-CORPUS-1)

**Data:** 2026-12-06 · **Branch:** `next/fase2-observer-reconcile-diff` · **Base:** `d82ed06` (observer F-9 aceito) · **Natureza:** SÓ DOCS (spec + diff NÃO aplicado). Produção byte-idêntica (`git diff -- '*.py'` = 0). Ordem 22:17, F2-1/R-1. Implementação pré-autorizada pós-revisão da Camille.

## 1. Problema (por que a Fase 2 travou)

Dois observers mutuamente exclusivos bloqueavam a consolidação:

| Versão | Tem | Falta |
|---|---|---|
| **`d82ed06`** (F-9, aceito) | `load()` ROBUSTO (F-9: tolera JSON ausente/corrompido/**não-dict**, OSError, `players` não-dict, `hands_observed` inválido) | esquema POBRE de **6 chaves** (`hand_id, cards, line, board, mucked, hero_in_hand`) |
| **`13f5c00`** (blob 2.6) | esquema RICO de **11 chaves** (+`room, position, actions, bb, ts`) + helpers (`_hand_ts`, `actions_of`, `position_of`) + `last_seen` | `load()` **FRÁGIL** (sem o guard F-9: `data.get` quebra em JSON não-dict; não captura OSError) |

O pipeline 2.6 (`pipeline_validator.run_pipeline` + `PipelineValidator.validate`) EXIGE o esquema de 11 chaves: em `pipeline_validator:96` faz `book.profile(player, platform).to_dict()`; `profile()` devolve **None** quando o agregador não tem view para `(player, platform)` — e sem `room` no sample, a plataforma vira `"desconhecida"` e nunca casa a `platform` consultada → `None.to_dict()` → **AttributeError**. Além disso o V1 do validador exige `s.get("ts")` (→`max_ts`) e `prof["last_seen"] == max_ts`.

Nenhum observer satisfazia F-9 **E** pipeline 2.6 ao mesmo tempo.

## 2. Solução (R-1)

**UM** observer = base `d82ed06` (mantém o `load()` F-9 **intacto**) **⊕** as adições de esquema rico, onde:

- `ts`, `actions`, `bb`, `room` seguem o **contrato 2.6** (o que o pipeline validou);
- `position` é derivado pela via **canônica do D-CORPUS-1** — reúso LAZY+guardado de `protobuf_state.assign_positions` (rótulos `_CORE` do RangeLab; CO/BTN/SB inclusos) — **substituindo** o `position_of` ad-hoc do 2.6 pelo deriver oficial e testado;
- `last_seen` por jogador é mantido em `observe()` (recência p/ a VALIDADE no perfil 2.2).

Resultado: 11 chaves no sample — `hand_id, cards, line, board, mucked, hero_in_hand, room, position, actions, bb, ts` — com `load()` F-9.

### 2.1 O que cada campo persiste, e de qual fonte (nada inventado)

Tudo sai do que a captura JÁ expõe no `hand` dict de `hand_accumulator._finalize`:

| Campo | Fonte no `hand` dict | Derivação |
|---|---|---|
| `room` | `hand["room"]` | leitura direta (já estava na observação do d82ed06; agora persistido) |
| `bb` | `hand["bb"]` | leitura direta, guardada por `isinstance(..., (int,float))` (2.6) |
| `actions` | `hand["streets"]` | `actions_of` (contrato 2.6): `{street, action, amount}`; `amount` = `to` no raise (sizing total), senão `amount` — formato que o `by_sizing` consome |
| `ts` | `hand["datetime"]`/`end_datetime` | `_hand_ts` (2.6): `AAAA/MM/DD H:MM:SS` → ISO-UTC; carimba agora se ausente/ilegível. Nunca quebra |
| `position` | `hand["button_seat"]` + `hand["seats"]` + `hand["posts"]` | `_positions_by_player` (D-CORPUS-1): reúso de `protobuf_state.assign_positions(occupied, dealer, sbseat, bbseat)`; `None` quando não deriva (abstém) |

### 2.2 `position` — por que o deriver canônico, e barreira de sombra

`protobuf_state.assign_positions` é o deriver **já existente e testado** (espelha `table_reading.dealer_button.derive_positions`; um teste trava a igualdade dos rótulos `_CORE`). Reaproveitá-lo evita a **reimplementação paralela** do `position_of` do 2.6 (heurística ad-hoc que produz `MP`/`EP`, fora do vocabulário `_CORE`).

- Import **LAZY + guardado** (`try/except` dentro de `_positions_by_player`): o módulo segue testável sozinho; falha de import → `{}` → `position=None` (nunca derruba a observação).
- **Sombra intacta:** o top-level de `protobuf_state` é puro (`from ppp_cards import decode_cards`); os imports de `postflop_advisor`/`villain_stats_shadow` são **function-local** e **não** são disparados ao importar só `assign_positions`. O teste F-9 `test_sombra_pura_sem_caminho_de_decisao` (proíbe `preflop_advisor`/`postflop_advisor`/`commit_authority` em `sys.modules`) permanece VERDE (verificado — §4).
- **Fail-safe:** sem `button_seat`/`seats`, ou contagem inválida, `assign_positions` devolve `{}` → `position=None`. O agregador normaliza `s.get("position") or "NA"`, igual ao comportamento 2.6.

### 2.3 Diferença intencional vs o `position_of` do 2.6 (declarada)

| Aspecto | `position_of` (2.6, descartado) | `_positions_by_player` (R-1, D-CORPUS-1) |
|---|---|---|
| vocabulário | SB/BB/BTN/CO/HJ/**MP/EP** | `_CORE`: UTG/UTG+1/UTG+2/LJ/HJ/CO/BTN/SB/BB |
| indeterminado | `"NA"` | `None` (→ agregador normaliza p/ `"NA"`) |
| origem | reimplementação local | deriver canônico reaproveitado |

**Impacto no F-7 WIDE_STEAL = nenhum:** ele só filtra `position ∈ {CO, BTN, SB}`, presentes nos dois vocabulários. O pipeline `validate()` **não** afere rótulos de posição (só identidade/oportunidades/timestamp/showdowns). As posições de meio (MP/EP vs LJ/HJ) só mudam o bucketing de `by_position`, sem quebra.

## 3. A mudança (resumo — ver `DIFF_R1_OBSERVER_RECONCILIADO_2026-12-06.patch`)

Um arquivo: `observer_showdowns.py`. Byte-exato vs `d82ed06`. Adições (nada removido do F-9):

1. **+ `_hand_ts(hand)`** (2.6) — timestamp ISO-UTC da mão.
2. **+ `actions_of(hand, player)`** (2.6) — ações estruturadas p/ `by_sizing`.
3. **+ `_positions_by_player(hand)`** (D-CORPUS-1) — posição canônica, lazy+guardada.
4. **`extract_observations`** — adiciona `position`, `actions`, `bb`, `ts` (o `room` já existia na observação).
5. **`observe`** — mantém `last_seen` por jogador + persiste as 11 chaves no `sample`.
6. **`load`/`save`/`knowledge`/idempotência/`max_samples`/guard F-9** — **inalterados**.

## 4. Dupla-verificação (executada em scratch nesta sessão)

**(a) Teste F-9 VERDE** — `test_observer_showdowns.py` (de `d82ed06`) contra o observer reconciliado **vivo** no worktree: **6 passed** (inclui `test_sombra_pura_sem_caminho_de_decisao` e o E2E com `HandAccumulator` real). O reúso de `protobuf_state` **não** puxou advisor/commit.

**(b) Pipeline 2.6 ACEITA o schema** — árvore de `ef5cadb` (pipeline 2.6 + toda a linha 2.x) exportada p/ scratch, `observer_showdowns.py` substituído pelo reconciliado. Smoke com 3 mãos de steal p/ `V1`@`PPPoker`:
- `sample` com as **11 chaves**; `position='BTN'` (derivado por `assign_positions`), `room='PPPoker'`, `bb=100`, `ts` ISO, `actions` com `amount=to`;
- `book.profile("V1","PPPoker")` **NÃO** é None (o bug de `:96` desaparece porque `room` casa a `platform`);
- `run_pipeline` + `PipelineValidator.validate` → **VEREDITO: VALIDATED**; `V1_integridade` = `identity/opportunities/timestamps/showdowns` todos **True** (prova que `last_seen == max_ts` flui pela cadeia);
- suíte completa da linha 2.x contra o observer reconciliado: `test_observer_showdowns + test_showdown_aggregator + test_villain_profile + test_villain_stats_engine + test_villain_intel + test_counter_hypotheses` → **66 passed**.

**(c) Provas de forma** — `py_compile` OK (edição viva); `git apply --check` plain + cached vs `d82ed06` OK; patch→cópia TEMP→`py_compile` pós-patch OK (TEMP descartada); `git diff -- '*.py'` = 0 (produção byte-idêntica).

## 5. Plano de testes (na implementação, pós-Camille)

Além da suíte F-9 e 2.x (que já ficam verdes), casos a adicionar:
1. **T-R1-1** — `load()` F-9 preservado: JSON não-dict (`[...]`/`"x"`) não derruba a construção (regressão do F-9).
2. **T-R1-2** — 11 chaves no sample (inclui `ts`, `room`, `position`, `actions`, `bb`).
3. **T-R1-3** — `ts` deriva de `hand["datetime"]` em ISO-UTC; `last_seen(rec)` = max `ts`.
4. **T-R1-4** — `profile("V1","PPPoker")` não-None quando `room="PPPoker"` (anti-regressão do bug `:96`).
5. **T-R1-5** — `position='BTN'/'CO'/'SB'` via `assign_positions`; indeterminado → `None`.
6. **T-R1-6** — isolamento: observar não traz advisor/commit a `sys.modules`.
7. **T-R1-7** — pipeline `validate` → `VALIDATED`/`V1 timestamps True` com o store do observer reconciliado.
8. **T-R1-8** — backward-compat: store misto (samples 6-chaves antigos + 11-chaves) → agregador não levanta (todos os acessos são `.get`).

## 6. Pendências (declaradas, não inventadas)

- **Paridade inter-plataforma de `position`** (idêntica ao D-CORPUS-1): a derivação depende de `button_seat`+`seats`+`posts` no `hand` dict. O `HandAccumulator` (PPPoker) os fornece. **Suprema/X-Poker** precisam expor os mesmos campos (ou adaptador `EVENTOS_V1`/A3); até lá `position=None` (abstém). Fora desta frente.
- **Vocabulário de posição** muda de `position_of` (MP/EP) para `_CORE` (LJ/HJ/…): decisão de design já embutida (reúso canônico); registrada aqui p/ ciência da Camille. Não afeta F-7 nem o `validate()`.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
