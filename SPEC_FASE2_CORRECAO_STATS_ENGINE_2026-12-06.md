# SPEC — Correção Fase 2 · Módulo 2.3 `villain_stats_engine.py` (SÓ DOCS)

- **Data:** 2026-12-06
- **Módulo:** 2.3 stats-engine (camada SOMBRA — zero decisão, zero EV)
- **Arquivo-alvo:** `villain_stats_engine.py` (raiz do repo Next)
- **Branch:** `next/fase2-correcao-stats-engine` · base `b3fb260`
- **Natureza:** correção documentada como `.patch` byte-exato. **PATCH NÃO APLICADO** —
  produção byte-idêntica. Implementação é ordem SEPARADA, posterior.
- **Referência (já escrita):** `fase2/correcoes-sombra` `3c40893` (de `f89b25b`) no repo
  `C:/NVT_NEXT/Henrique-Next`. O arquivo em `b3fb260` é **byte-idêntico** à base `f89b25b`
  (mesmo blob `fbb8501`), então o diff da referência mapeia 1:1 sobre `b3fb260`.

---

## Achado F-9 — borda de robustez no cálculo de `af` (engine)

**Onde:** `VillainStatsEngine.model()`, ramo `if p is not None:` (linhas 144-146 em `b3fb260`).

**Defeito:** o campo `observed["af"]["value"]` lê `p.post_aggr` e `p.post_call` por **acesso
direto de atributo**, enquanto todas as demais leituras do mesmo objeto `p` passam pelo helper
defensivo `_raw(p, attr)` (`int(getattr(p, attr, 0) or 0)`, linha 90-91). Um objeto de field
sem esses atributos faz o acesso direto levantar `AttributeError` e **quebra `model()` inteiro**,
mesmo quando o próprio dicionário já registra `"post_aggr"`/`"post_call"` via `_raw` nas chaves
adjacentes (inconsistência interna da própria linha).

**Correção:** calcular `_pa, _pc = _raw(p, "post_aggr"), _raw(p, "post_call")` uma vez e usar
`_pa`/`_pc` tanto no `value` quanto nas chaves `post_aggr`/`post_call`. Ausência do atributo
passa a virar `0` (via `_raw`), sem exceção.

**Invariância de comportamento:** para entrada **válida** (field_stats são contadores inteiros),
o resultado é **IDÊNTICO** ao atual — `_raw` coage para `int`, e os contadores já são inteiros;
`round(_pa/_pc, 3)` e `float(_pa)` produzem os mesmos valores. A mudança **só** adiciona
tratamento para o caso de atributo ausente (antes: exceção; depois: `0`). Zero decisão, zero EV.

## Achado F-11 — docstring de `players()` ≠ comportamento real

**Onde:** `VillainStatsEngine.players()` (linhas 222-225 em `b3fb260`).

**Defeito:** a docstring promete *"União de (jogador,plataforma) com showdown + jogadores do
field (plataforma NA)"*, mas o código sempre devolveu **apenas** os showdowns
(`sorted(set(self.book.keys()))`). Documentação diverge do comportamento.

**Correção (padrão, mínima e segura):** **alinhar a DOCSTRING ao comportamento real** — a função
devolve só as chaves `(jogador, plataforma)` COM showdown registrado. O corpo fica
funcionalmente idêntico (`return sorted(set(self.book.keys()))`; antes `keys = set(...); return
sorted(keys)` — mesmo resultado).

**União field∪showdown = OPÇÃO SINALIZADA, NÃO APLICADA.** Estender o código à união exige
**decisão de contrato** (fora do escopo SÓ-DOCS, decisão/ordem separada):
- o field é indexado **só por NOME**, sem plataforma;
- a união produziria chaves heterogêneas `(nome, "NA")` ao lado das `(jogador, plataforma)` dos
  showdowns;
- **sem consumidores atuais** da função no código.
A docstring corrigida registra essa opção como pendência de decisão, sem alterá-la.

---

## Plano de testes (LISTADO — para a implementação futura, não executado aqui)

**F-9 — `model()` robusto a `post_aggr`/`post_call` ausentes:**
1. Construir um objeto de field `p` **sem** os atributos `post_aggr` e `post_call` (ex.: objeto
   leve com apenas as chaves de `_STAT_SPEC` + `hands`). Chamar
   `VillainStatsEngine(...).model(player, platform)`.
   - **Pré-patch:** levanta `AttributeError` (quebra).
   - **Pós-patch:** retorna normalmente; `observed["af"] == {"value": None, "post_aggr": 0,
     "post_call": 0}`.
2. Regressão de identidade — objeto `p` **com** `post_aggr`/`post_call` inteiros válidos
   (ex.: 6 e 3): `observed["af"]["value"] == round(6/3, 3) == 2.0`, `post_aggr == 6`,
   `post_call == 3` — **idêntico** ao comportamento pré-patch.
3. Borda `post_call == 0`, `post_aggr == 4`: `value == float(4) == 4.0` (ramo `else`),
   idêntico antes/depois.
4. Borda `post_call == 0`, `post_aggr == 0`: `value is None`, idêntico antes/depois.

**F-11 — docstring bate com o retorno real:**
5. `players()` com showdowns registrados para N chaves `(jogador, plataforma)` e jogadores
   SÓ-field (sem showdown): o retorno contém **exatamente** as N chaves de showdown, ordenadas,
   e **nenhuma** chave `(nome, "NA")` do field — confirmando que o retorno = showdowns, como
   a docstring passa a afirmar.
6. Verificação textual: a docstring não menciona mais "união ... jogadores do field" como
   comportamento efetivo, e sinaliza a união como opção não aplicada.

---

## Escopo / regras duras

- SÓ DOCS: patch **não aplicado**; produção byte-idêntica (blob `fbb8501` inalterado).
- Nenhum número alterado, nenhuma decisão/EV tocada, nenhum critério inventado.
- União field do F-11 **não** aplicada ao código (decisão de contrato pendente).
- Stable intocável. Sem merge.
