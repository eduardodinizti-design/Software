# R-P0-1 Parte B — diff byte-exato + nota de resolução (§5) — **rev. R-D1**

**Data:** 2026-12-06 · **Tarefa:** Passo 2 — produzir SOMENTE o diff (não aplicar/implementar).
**Base final (D-2):** `8dc65d8` (`next/spec1-arvores`). **Spec:** `SPEC_RP01_TRUNCAMENTO_OUT_OF_RANGE_v1`
+ `REVISAO_SPEC_RP01_v1` (R-1 vinculante: reason = **`ZERO_SUM_IN_EXISTING_NODE`**).
**Diff:** `DIFF_RP01_PARTE_B_2026-12-06.patch` (unified, LF/blob canônico; 4 hunks; **40 inserções / 1 remoção**; 1 arquivo).

> **rev. R-D1 (Camille 06/12):** o Ponto 2 foi movido para **ANTES** do teste do fallback (era no
> `return r`). Só o hunk do wrapper mudou de lugar; os outros 3 hunks (guarda, Ponto 1+gate, helper)
> são idênticos à versão anterior. Nada aplicado/commitado em `preflop_advisor.py`.

## Prova de que aplica limpo (item 3)

```
git apply --check --cached DIFF_RP01_PARTE_B_2026-12-06.patch        -> OK   (blob do index = 8dc65d8)
git -c core.autocrlf=false worktree add --detach <wt> 8dc65d8
git -C <wt> apply --check DIFF_RP01_PARTE_B_2026-12-06.patch         -> OK   (checkout real de 8dc65d8, LF)
git -C <wt> apply ...; python -m py_compile <wt>/preflop_advisor.py  -> OK   (resultado compila)
git -C <wt> diff --stat  -> preflop_advisor.py | 41 +-  (40 inserções, 1 remoção)
```

## O que o diff faz (§5, itens i–vi) — ancorado na base 8dc65d8

| Item | Onde (linha base 8dc65d8) | O quê |
|---|---|---|
| (v) guarda fail-closed | `advise()`, após o loop do mix (`:784`), antes de `recommended` (`:785`) | `if not mix: return dict(base, status='OUT_OF_RANGE')` — mão FORA de `outOfRange` mas freqs todas 0 ⇒ nunca `ADVICE` com `mix=[]`. |
| (ii) Ponto 1 | núcleo `_advise_from_reading_core`, antes de `_vs3b_short` (`:1429`), **a montante** do portão | `OUT_OF_RANGE` + `spot ∈ {vs_3bet, vs_open_shove}` ⇒ `result = self._out_of_range_to_abstain(...)`. |
| (iv) extensão do portão | gate do call-off (`:1431-1432`) | `reason ∈ ('NO_VALIDATED_NODE_FOR_CONTEXT', 'ZERO_SUM_IN_EXISTING_NODE')`; **demais condições do spot intactas**. |
| (iii) Ponto 2 **(R-D1)** | wrapper `advise_from_reading`, logo após `r = …core(...)` (`:1078`), **ANTES** do teste do fallback (`:1079`) | `OUT_OF_RANGE` ⇒ `r = self._out_of_range_to_abstain(r, r.get('spot'))`; o convertido **atravessa o dispatch existente** e o fallback decide. |
| (i)+(vi) reason novo + traceability | novo `@staticmethod _out_of_range_to_abstain` após `_abstain` (`:1963`) | `status='ABSTAIN'`, `reason='ZERO_SUM_IN_EXISTING_NODE'`, `converted_from='OUT_OF_RANGE'`, `context={spot, node_id, zero_sum_converted:True}`, **preservando node_id**. |

**Regra do wrapper e `_PERCEPTION_ABSTAINS` INALTERADAS:** o Ponto 2 só reatribui `r` antes do `if`
existente; o dispatch (`:1079-1087`) e o conjunto `_PERCEPTION_ABSTAINS` não mudam. Como
`ZERO_SUM_IN_EXISTING_NODE ∉ _PERCEPTION_ABSTAINS`, o convertido é tratado como abstain de COBERTURA
e o `_never_abstain_fallback` (`:1129`, **inalterado**) decide pela teoria de tier. Se o fallback
devolver `None`/falhar, o wrapper devolve o `ABSTAIN(ZERO_SUM…)` convertido — explícito, nunca o
`OUT_OF_RANGE` silencioso. `_commit_band_vs3bet_cover` (def `:1207`, chamada `:1467`) inalterado.
**`advise()` INALTERADO no contrato:** segue devolvendo `OUT_OF_RANGE` como status.

## Resolução dos pontos de desenho (item 2)

### (a) Pontos exatos de inserção — tabela acima. Hunks: `@@ -782` (guarda), `@@ -1078` (Ponto 2), `@@ -1426` (Ponto 1 + gate), `@@ -1962` (helper).

### (b) Forma do registro de origem (vi)
Helper único `_out_of_range_to_abstain(result, spot)` via `dict(result, …)`: **preserva node_id** e os
campos do `base` do OUT_OF_RANGE (incl. `execution_allowed=False`, `exploratory=True`); adiciona
`converted_from='OUT_OF_RANGE'` e `context={spot, node_id, zero_sum_converted:True}`. **R-A/R-B:** só
ROTEIA/rotula — não inventa `recommended` nem `sizing` (no retorno do núcleo `:1808`, `recommended` None
⇒ nenhum size fabricado).

### (c) Independência do bloco de caveats (`:1695`)
`if … status in ('ADVICE', 'OUT_OF_RANGE')`. O Ponto 1 converte para `ABSTAIN` **antes** desse bloco
(~`:1429` vs `:1695`); um `result` convertido tem `status='ABSTAIN'` ⇒ o bloco é **pulado** (não toca,
não erra). Independente do valor novo. (Idem `:1581`.)

### (d) Caminho do consumidor borrow (`:1581`) até o Ponto 2 — **conforme §7.1 após R-D1**
`:1581` (ramo `first_in`/`vs_limp`): borrow `r25` `OUT_OF_RANGE` recebe `VS_LIMP_RANGE25BB_APROX` e vira
`result`. `vs_limp`/`first_in` **não** estão em `{vs_3bet, vs_open_shove}` ⇒ Ponto 1 não toca; o
`OUT_OF_RANGE` sobe pelo `return result` (`:1812`), e no wrapper o **Ponto 2 (antes do dispatch)** o
converte ⇒ atravessa o dispatch ⇒ **o fallback decide** (exatamente a matriz §8 / §7.1).

### (e) Grep de consumidores de `reason` na base
Únicos `==` em runtime: `preflop_advisor.py:943`/`:955` (`== 'NO_VALIDATED_NODE_FOR_CONTEXT'`, iso em
`advise_first_in`; `ZERO_SUM…` não dispara) e `:1432` (o próprio portão, estendido). Demais usos de
`.get('reason')` são logging/auditoria. `_PERCEPTION_ABSTAINS = {HERO_POSITION_UNKNOWN,
HERO_CARDS_UNKNOWN, STACK_UNKNOWN}` — `ZERO_SUM…` NÃO está (correto: não é falha de percepção, e é o que
faz o convertido ser elegível ao fallback). Nenhum `reason == 'ZERO_SUM…'` pré-existe.
**STATUS a jusante (`suprema_act.py:121/124`):** lê `status`, não `reason`; comportamento idêntico ao
OUT_OF_RANGE anterior, EXCETO onde o Ponto 1 roteia pro call-off e onde o Ponto 2+fallback agora dão ação.

### (f) Reconfirmação das citações (base 8dc65d8)
`preflop_advisor.py`: **776-777**, **779-785**, **1079-1087** (wrapper; Ponto 2 entra entre `:1078` e `:1079`),
**1129**, **1180-1190**, **1431-1432**, **1467**, **1207**, **1581**, **1695** — todas conferidas.
`suprema_act.py`: **121**, **124** — conferidas.

## Consequências de fluxo (após R-D1) — todas conformes a spec, sem assimetria

1. **vs_3bet/vs_open_shove facing-shove soma-0** → Ponto 1 → portão (estendido) → **call-off por equity**.
2. **vs_3bet DEEP não-allin soma-0** → Ponto 1 converte → portão não dispara → wrapper → **fallback decide** (como um `NO_VALIDATED…` deep).
3. **Demais spots (open_raise/first_in/vs_open/limp_call…) soma-0** → chegam ao wrapper como `OUT_OF_RANGE` → **Ponto 2 converte ANTES do dispatch** → **fallback decide pela teoria de tier**.

Em particular (R8): **AA soma-0 em `limp_call`** → Ponto 2 → fallback (tier premium) → `raise`/`all_in`,
**nunca** `ABSTAIN(ZERO_SUM…)` puro/time-fold. (O desvio da versão anterior — Ponto 2 no `return r` —
quebrava R8; corrigido por R-D1.)

## Fora de escopo
Parte A (re-exportação, A-1–A-5 do Eduardo) não bloqueia. Sem merge/deploy/Stable. Nada aplicado em produção.
