# R-P0-1 Parte B — diff byte-exato + nota de resolução dos pontos de desenho (§5)

**Data:** 2026-12-06 · **Tarefa:** Passo 2 — produzir SOMENTE o diff (não aplicar/implementar).
**Base final (D-2):** `8dc65d8` (`next/spec1-arvores`). **Spec:** `SPEC_RP01_TRUNCAMENTO_OUT_OF_RANGE_v1`
+ `REVISAO_SPEC_RP01_v1` (correção R-1 vinculante: reason = **`ZERO_SUM_IN_EXISTING_NODE`**).
**Diff:** `DIFF_RP01_PARTE_B_2026-12-06.patch` (unified, LF/blob canônico; 4 hunks; 37 inserções / 1 remoção; 1 arquivo).

> **Natureza:** este é o DESENHO proposto para revisão da Camille. Nada foi aplicado/commitado em
> `preflop_advisor.py`. O patch NÃO está aplicado na branch — vive só como artefato de revisão.

## Prova de que aplica limpo (item 3)

```
git apply --check --cached DIFF_RP01_PARTE_B_2026-12-06.patch        -> OK   (contra o blob do index = 8dc65d8)
git -c core.autocrlf=false worktree add --detach <wt> 8dc65d8
git -C <wt> apply --check DIFF_RP01_PARTE_B_2026-12-06.patch         -> OK   (checkout real de 8dc65d8, LF)
git -C <wt> apply ...; python -m py_compile <wt>/preflop_advisor.py  -> OK   (resultado compila)
git -C <wt> diff --stat  -> preflop_advisor.py | 38 +-  (37 inserções, 1 remoção)
```

O patch é LF (espaço do blob). Em checkout com `autocrlf=true` (working tree CRLF), aplicar com
`git apply` normaliza; a verificação canônica é `--cached` (index LF) + o worktree LF acima.

## O que o diff faz (§5, itens i–vi) — ancorado na base 8dc65d8

| Item | Onde (linha base 8dc65d8) | O quê |
|---|---|---|
| (v) guarda fail-closed | `advise()`, após o loop do mix (`:784`), antes de `recommended` (`:785`) | `if not mix: return dict(base, status='OUT_OF_RANGE')` — mão FORA de `outOfRange` mas freqs todas 0 ⇒ nunca `ADVICE` com `mix=[]`; mesmo contrato do soma-0. |
| (ii) Ponto 1 | núcleo `_advise_from_reading_core`, antes de `_vs3b_short` (`:1429`), **a montante** do portão | se `result` é `OUT_OF_RANGE` e `spot ∈ {vs_3bet, vs_open_shove}` ⇒ `result = self._out_of_range_to_abstain(result, spot['spot'])`. |
| (iv) extensão do portão | gate do call-off (`:1431-1432`) | `reason` passa a aceitar `('NO_VALIDATED_NODE_FOR_CONTEXT', 'ZERO_SUM_IN_EXISTING_NODE')`; **demais condições do spot intactas** (vs_open_shove / vs_3bet allin-ou-short). |
| (iii) Ponto 2 | wrapper `advise_from_reading`, no `return r` (`:1087`), **após** o dispatch do fallback | se `r` é `OUT_OF_RANGE` ⇒ `return self._out_of_range_to_abstain(r, r.get('spot'))`. |
| (i)+(vi) reason novo + traceability | novo `@staticmethod _out_of_range_to_abstain` após `_abstain` (`:1963`) | monta `status='ABSTAIN'`, `reason='ZERO_SUM_IN_EXISTING_NODE'`, `converted_from='OUT_OF_RANGE'`, e `context={spot, node_id, zero_sum_converted:True}` **preservando node_id**. |

**Fallback INALTERADO:** `_never_abstain_fallback` (`:1129`), seu dict de saída (`:1180-1190`),
`_commit_band_vs3bet_cover` (def `:1207`, chamada `:1467`) e o dispatch do wrapper (`:1079-1087`,
`_PERCEPTION_ABSTAINS`) **não mudam**. **`advise()` INALTERADO no contrato:** segue devolvendo
`OUT_OF_RANGE` como status (a conversão vive só na camada `advise_from_reading`).

## Resolução dos pontos de desenho (item 2)

### (a) Pontos exatos de inserção — ver tabela acima (todos em `preflop_advisor.py`, base 8dc65d8).
Hunks do patch: `@@ -782` (guarda), `@@ -1084` (Ponto 2), `@@ -1426` (Ponto 1 + gate), `@@ -1962` (helper).

### (b) Forma do registro de origem (vi)
Um único helper `_out_of_range_to_abstain(result, spot)` faz `dict(result, …)` — **preserva node_id**
(e todos os campos do `base` do OUT_OF_RANGE: spot, source, caveats, stack_bucket…), adiciona:
- `status='ABSTAIN'`, `reason='ZERO_SUM_IN_EXISTING_NODE'`;
- `converted_from='OUT_OF_RANGE'` (marca a conversão);
- `context={spot, node_id, zero_sum_converted:True}` (traceability + paridade com o abstain
  `NO_VALIDATED` que também carrega `context`, p/ `_resolve_fallback_spot`).
**R-A/R-B:** o helper só ROTEIA/rotula — não inventa `recommended` nem `sizing`. Consequência: no
retorno do núcleo (`:1808`) `result.get('recommended')` é None ⇒ o bloco de `sizing` NÃO dispara
(nenhum size fabricado a partir de nó corrompido).

### (c) Independência do bloco de caveats (`:1695`)
`if … result.get('status') in ('ADVICE', 'OUT_OF_RANGE')`. O Ponto 1 converte para `ABSTAIN`
**antes** desse bloco (o Ponto 1 está em ~`:1429`, o bloco em `:1695`); um `result` convertido tem
`status='ABSTAIN'` ⇒ o bloco é **pulado** (não toca o abstain, não erra). Portanto é **independente**:
não depende do valor novo nem o corrompe. (O mesmo vale p/ `:1581`.)

### (d) Caminho do consumidor borrow (`:1581`) até o Ponto 2
`:1581` está no ramo `first_in`/`vs_limp`: um borrow `r25` com `status in ('ADVICE','OUT_OF_RANGE')`
recebe o caveat `VS_LIMP_RANGE25BB_APROX` e vira `result`. Como `vs_limp`/`first_in` **não** estão em
`{vs_3bet, vs_open_shove}`, o **Ponto 1 não o toca**; o `OUT_OF_RANGE` sobe intacto pelo `return result`
(`:1812`), status ≠ ABSTAIN ⇒ **não entra no dispatch do fallback** (`:1079`), e o **Ponto 2** (`:1087`)
o converte em `ABSTAIN(ZERO_SUM_IN_EXISTING_NODE)`. Rastreado fim-a-fim.

### (e) Grep de consumidores de `reason` na base (ninguém quebra com o valor novo)
Únicos consumidores por **igualdade** de `reason` em runtime:
- `preflop_advisor.py:943` e `:955` — `== 'NO_VALIDATED_NODE_FOR_CONTEXT'` em `advise_first_in`
  (lógica de iso SB/BB). `ZERO_SUM…` ≠ `NO_VALIDATED…` ⇒ esses ramos **não** disparam p/ o valor novo
  (comportamento correto; `advise_first_in` devolve o `OUT_OF_RANGE` como está — status≠ABSTAIN — e o
  Ponto 2 o converte).
- `preflop_advisor.py:1432` — o **próprio portão** estendido por (iv).
Demais ocorrências de `.get('reason')` são **logging/auditoria** (`action_coordinator`, `auditar_*`,
`assistir_suprema`, etc.) — apenas imprimem o valor; nenhuma compara com `OUT_OF_RANGE`/`ZERO_SUM…`.
`_PERCEPTION_ABSTAINS = {HERO_POSITION_UNKNOWN, HERO_CARDS_UNKNOWN, STACK_UNKNOWN}` — `ZERO_SUM…` NÃO
está nele (consistente: NÃO é falha de percepção). Nenhum `reason == 'ZERO_SUM…'` pré-existe (valor novo).

**Consumidor do STATUS a jusante (`suprema_act.py:121/124`):** `plan_action` lê `advice.get('status')`
(não o `reason`): `status != 'ADVICE'` ⇒ `ABSTAIN/SEM_ADVICE`. Um `ABSTAIN(ZERO_SUM…)` dá o MESMO plano
que o `OUT_OF_RANGE` dava (bot não age) — **exceto** onde o Ponto 1 roteia pro call-off (aí vira
decisão de equity). Logo suprema_act NÃO muda.

### (f) Reconfirmação das citações na base 8dc65d8
`preflop_advisor.py`: **776-777** `if i in (node.get('outOfRange') …): return dict(base, status='OUT_OF_RANGE')` ✓ ·
**779-785** loop do mix + `recommended` ✓ · **1079-1087** wrapper `advise_from_reading` ✓ ·
**1129** `def _never_abstain_fallback` ✓ · **1180-1190** dict de saída do fallback ✓ ·
**1431-1432** portão do call-off (`status=='ABSTAIN'` + `reason==NO_VALIDATED…`) ✓ ·
**1467** chamada `self._commit_band_vs3bet_cover(...)` ✓ · **1207** `def _commit_band_vs3bet_cover` ✓ ·
**1581** consumidor borrow `status in ('ADVICE','OUT_OF_RANGE')` ✓ · **1695** bloco de caveats
`status in ('ADVICE','OUT_OF_RANGE')` ✓. `suprema_act.py`: **121** `status != 'ADVICE' -> ABSTAIN/SEM_ADVICE` ✓ ·
**124** `REC_DESCONHECIDO` ✓.

## Consequências de fluxo que a Camille deve confirmar contra a spec

1. **vs_3bet/vs_open_shove facing-shove soma-0** → Ponto 1 → gate (estendido) → **call-off por equity** (o alvo do fix; a maioria dos combos perdidos devia dar CALL).
2. **vs_3bet DEEP não-allin (>25bb) soma-0** → Ponto 1 converte p/ `ABSTAIN(ZERO_SUM…)`, o gate NÃO dispara (nem allin nem short), o abstain sobe ao wrapper e — como `ZERO_SUM…` ∉ `_PERCEPTION_ABSTAINS` — o **fallback (nearest-theory) age**, idêntico a como um `NO_VALIDATED…` deep já se comporta hoje. (Fallback inalterado; só passa a receber o reason novo.)
3. **Demais spots (open_raise/first_in/vs_open/limped) soma-0** → chegam ao wrapper como `OUT_OF_RANGE`, **não** passam pelo dispatch do fallback, e o Ponto 2 os converte em `ABSTAIN(ZERO_SUM…)` explícito (omissão deixa de ser silenciosa; bot não age, mas agora é rastreável/logável).

A assimetria (2) vs (3) decorre do desenho de 2 pontos da §5 (Ponto 1 no núcleo p/ facing-shove; Ponto 2 na saída p/ o resto). Se a spec pretende que o Ponto 2 TAMBÉM alimente o fallback (nearest-theory) para os "demais spots", é um ajuste de 1 linha (mover a conversão p/ ANTES do dispatch do wrapper) — **sinalizado para decisão, não assumido**.

## Fora de escopo (reafirmado)
Parte A (re-exportação, A-1–A-5 do Eduardo) não bloqueia. Sem merge/deploy/Stable. Nada aplicado em produção.
