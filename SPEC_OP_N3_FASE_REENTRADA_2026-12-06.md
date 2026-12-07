# SPEC/NOTA — O-2 N3: fiação completa da FASE na reentrada (SÓ DOCS)

- **Data:** 2026-12-06 (onda da noite, Item 4)
- **Worktree:** `C:/NVT_NEXT/wt-n3` · **Branch:** `next/op-n3-diff`
- **Base:** `b26bb25` (tip do O-2 impl: já tem N1/N2 + a SPEC §N3 herdada)
- **Padrão:** **SÓ DOCS**. O `.patch` NÃO foi aplicado à produção — `git diff` dos `*.py` vs
  `b26bb25` é **vazio** (produção byte-idêntica). Implementação é ordem SEPARADA, condicionada à
  captura ao vivo do Eduardo (ver "Por que espera").
- **Entregável de código:** `DIFF_OP_N3_FASE_REENTRADA_2026-12-06.patch` (byte-exato vs `b26bb25`,
  um único arquivo tocado: `suprema_agente.py`, closure `_reentry_state_fn`).

---

## O que o diff faz (3 trechos, todos em `_reentry_state_fn`)

Hoje o gate de fase está **dormente por omissão**: `reentry_policy._policy_rebuy` lê
`estado["mtt"]["phase"]` e `reentry_watcher.build_suprema_estado:47` já o repassa de
`state_fn()["phase"]`, mas `_reentry_state_fn` **nunca** define `"phase"` → sempre None → o gate
`rebuy_block_phases` nunca dispara. O diff liga a FONTE que faltava, sem tocar watcher nem núcleo.

1. **Rastreia a mesa candidata.** Declara `cand_mtt = None` e, no laço de `order.live_rooms()`,
   troca `best = min(...)` por um `if best is None or sbb < best:` explícito que, ao encontrar um
   novo mínimo de `stack_bb`, guarda `cand_mtt = getattr(t, "mtt", {}) or {}` — ou seja, a `t.mtt`
   da **MESMA mesa que produziu o menor stack** (condição da Camille: a mesa do spot que dispara a
   reentrada, não uma mesa qualquer).

2. **Deriva a fase via `mtt_rank` (fail-open total).** Após montar `out`, se `cand_mtt` tem
   `players_left` **e** `places_paid` (ambos não-None), define
   `out["phase"] = mtt_rank.MttRankInfo.from_fields(alive_player_num=players_left, itm_player_num=places_paid).phase`.
   - **Vocabulário IDÊNTICO** ao esperado: `mtt_rank.MttRankInfo.phase` produz exatamente
     `early/near_money/bubble/itm/final_table/ft_short/heads_up/winner/unknown`, que é o conjunto de
     `reentry_policy._LATE_PHASES_DEFAULT = (bubble, itm, final_table, ft_short, heads_up, winner)`.
     Nada traduzido, nada inventado.
   - **NUNCA** usa `suprema_icm_stage` (vocabulário `mid/pre_itm/bubble/ft` diverge → seria proxy).
   - **Fail-open:** sem `players_left`/`places_paid` → não define `phase` → fica None → o gate de
     fase **não barra**. O `import mtt_rank` e o cálculo ficam sob `try/except` que, em qualquer
     falha, não define `phase` (nunca derruba a decisão nem bloqueia por ausência de dado).

3. **`rebuy_stack_bb` intocado.** O bloco `start_ss/cur_bb → out["rebuy_stack_bb"]` permanece
   **byte-idêntico** (fora do escopo desta fiação). Ver pendência P-N3-2.

### Fonte real dos campos (confirmado por leitura de código)
`suprema_state.py:263-273` mapeia o `game_info` cru → `table.mtt`:
`playerCount→players_left`, `mttprizecount→places_paid` (além de `avgStack→avg_stack`,
`totalPlayerCount→players_total`). É a MESMA fonte já consumida em produção por
`suprema_icm_stage.decide_for_table`. `_reentry_state_fn` já lê `t.mtt` no mesmo laço, então a
fiação não acrescenta plumbing — só consome o que já chega.

---

## Por que a IMPLEMENTAÇÃO espera a captura ao vivo

A afirmação "os campos chegam" é **inferência estática**: `suprema_state.py:263-273` só preenche
`mtt['players_left']/['places_paid']` **se** o `game_info` daquele tick trouxer
`playerCount`/`mttprizecount`. Que um `game_info` real de MTT na Suprema de fato carregue essas
chaves (e com que cadência/latência) precisa ser **confirmado por captura ao vivo** (dump do
`game_info` num torneio real) ANTES de aplicar e armar. Se a captura mostrar que não chegam, a fase
fica None e o gate segue dormente — fail-open — sem efeito nocivo, mas sem o bloqueio pretendido.

---

## Pendências declaradas (NÃO inventar — ratificar na implementação)

- **P-N3-1 (bloqueante da implementação):** confirmar por captura ao vivo que
  `game_info.playerCount` e `game_info.mttprizecount` chegam em MTT na Suprema. Sem isso, a fiação
  é inócua (fail-open → fase None).
- **P-N3-2 (`rebuy_stack_bb`):** o bloco `start_ss/cur_bb` continua lendo a ÚLTIMA sala iterada, não
  necessariamente a do menor stack. Em torneio ÚNICO multi-mesa é indiferente (mesmo torneio = mesmo
  blind level = mesmo starting_stack); em MULTI-torneio simultâneo pode divergir da mesa candidata.
  Mantive intocado para não misturar escopo com a fase. Se a Camille quiser coerência total
  (`rebuy_stack_bb` também da `cand_mtt`), vira ajuste próprio — **não** incluído aqui.
- **P-N3-3 (`ft_size`):** a derivação usa o default do `mtt_rank` (`DEFAULT_FT_SIZE=9`), pois esta
  closure não expõe o tamanho real da mesa final do torneio. É o default documentado do próprio
  `mtt_rank`, não um valor inventado; se a Suprema vier a expor o tamanho real, passar via
  `ft_size=`. Afeta só a fronteira `final_table`/`ft_short` (ambos já bloqueantes), então o risco é
  baixo.
- **P-N3-4 (`busted`):** `_reentry_state_fn` não popula `hero.busted` (independente da fase); fora
  do escopo deste diff.

---

## Provas

- **Produção byte-idêntica:** `git diff --stat b26bb25 -- '*.py'` = **vazio** (patch não aplicado).
- **`git apply --check` plain:** OK vs `b26bb25`.
- **`git apply --check --cached`:** OK vs `b26bb25`.
- **`py_compile`** da cópia TEMP pós-patch de `suprema_agente.py`: **OK** (cópia descartada).

> **Nota de ambiente (autocrlf):** `core.autocrlf=true` neste repo. O `.patch` canônico está em LF
> (como `git diff` o emite) e é com ele que os `--check` plain+cached passam. Num checkout fresco o
> arquivo `.patch` versionado pode vir com CRLF; nesse caso normalizar com `tr -d '\r'` antes de
> `git apply` (o conteúdo é byte-idêntico módulo CR). Mesmo artefato já visto no O-2 impl.
