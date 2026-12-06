# SPEC — OP O-3: Bust → grade (plugar o finalizador G-C3)

- **Data:** 2026-12-06
- **Branch:** `next/op-bust-grade` (worktree `C:/NVT_NEXT/wt-op-o3`)
- **Base:** `5c43d7a`
- **Padrão da casa:** SÓ DOCS. Produção fica **byte-idêntica**; o `.patch` **não é aplicado**.
  A implementação é ordem SEPARADA depois. Nada neste doc afirma comportamento ao vivo
  (runtime) a partir do código — o que está provado é: o patch **aplica limpo** vs `5c43d7a`
  e **py_compila**.

---

## 1. Defeito (G-C3)

O caminho de **bust** (hero eliminado do torneio) **não finaliza** o item correspondente
na **Grade do Dia**. Hoje, ao bustar:

- `suprema_bust.bust_watch` detecta o pop-up de CLASSIFICAÇÃO, chama `on_bust(column, tile)`
  (1× por bust, vale até em DRY) e, **atrás de `control.execution_allowed()`**, clica **SAIR**.
- O `on_bust` real vive em `suprema_agente.py` (`_on_bust`, ~L1130): compõe
  `suprema_results.make_bust_recorder` e **grava a linha de resultado** (`*_results` → jsonl
  do painel) com a identidade do torneio: `room='Suprema'`, `tournament_id=tour_id`,
  `name=args.tournament`, `date`, `ts`.
- **Mas ninguém chama `grade_runner.finalize_tournament`.** O item fica preso em
  `EM_EXECUCAO`/`PROXIMO` na grade — o ciclo de vida nunca chega a `FINALIZADO`.

`grade_runner.make_bust_finalizer(store_path, *, resolve_id=None, log=None)` **já existe** e
já sabe marcar `FINALIZADO` (via `finalize_tournament`), mas:
1. seu `resolve_id` é `None` por default → só loga "SEM atribuição" e nunca marca; e
2. ele **não está plugado** em nenhum chamador vivo.

Faltam, portanto, **(a)** um `resolve_id` que case a identidade do bust com a grade e
**(b)** a plugagem no chamador real, atrás do mesmo gate.

---

## 2. Identidade que o bust JÁ produz (fonte da verdade do casamento)

A linha `*_results` (`suprema_results.build_row`) carrega:

| Campo na linha | Valor no fluxo Suprema | Papel no casamento |
|---|---|---|
| `room` | `'Suprema'` (fixo) | **sala** |
| `tournament_id` | `tour_id` (dígitos de `args.tournament`, ou data) | **torneio** (forte, mas frequentemente vazio no lado da grade) |
| `name` | `args.tournament` | **torneio** (discriminador confiável) |
| `date` | dia local | **horário/dia** (escopo temporal) |

Itens do `grade_store` (`GradeStore.add`) têm: `id` (interno), `name`, `platform`, `club`,
`tournament_id`, `date`, `time`, `status`, …

**Interpretação de "sala/torneio/horário" (declarada, não inventada):**
- **sala** = `platform` (`'Suprema'`) ↔ `room`;
- **torneio** = `tournament_id` quando não-vazio dos dois lados; senão `name`;
- **horário** = **`date` (o dia)**. A linha do bust **não carrega o horário de início
  agendado** (`time`) — carrega `date`/`ts`. O `date` é a coordenada temporal que a identidade
  do bust REALMENTE produz e é o que distingue uma ocorrência (recorrente) de outro dia. **Não
  se casa por `time` de início** porque isso exigiria um critério que a linha não fornece
  (seria inventar) e um torneio busta horas após começar.

**Precedente da casa:** `suprema_results.buyin_from_grade` **já** casa a grade por `id`/nome
(normalizado, substring). `match_grade_row` reusa esse mesmo critério de nome, só que com o
**fail-safe de ambiguidade do `club_grid`** por cima (buyin_from_grade pega o 1º hit; aqui, na
dúvida, NÃO finaliza).

---

## 3. Desenho do `resolve_id` (`grade_runner.py`)

Duas peças novas, PURAS/testáveis, no estilo `club_grid.match_club`:

### 3.1 `match_grade_row(rows, *, platform, name, tournament_id, date) -> dict(id, ambiguous, reason)`

1. **Escopo (sala + dia):** candidatos = itens do mesmo `date` **e** da mesma `platform`. A
   plataforma só **exclui** quando AMBOS os lados têm o campo e diferem (não exclui item com
   plataforma vazia).
2. **Torneio, em ordem (early-exit por etapa):**
   - `tournament_id` EXATO (ambos não-vazios): 1 → casa (`TOURNAMENT_ID`); >1 → `ambiguous`.
   - senão `name` normalizado IGUAL: 1 → casa (`NOME_EXATO`); >1 → `ambiguous`.
   - senão `name` SUBSTRING (`nn in rn or rn in nn`, precedente `buyin_from_grade`):
     1 → casa (`NOME_SUBSTRING`); >1 → `ambiguous`.
3. Nenhum candidato → `SEM_CANDIDATOS`; candidatos mas nada casou → `NAO_ENCONTRADO`.
   Em ambos, `id=None`, `ambiguous=False`.

**Fail-safe (club_grid):** `>1 candidato equivalente ⇒ ambiguous=True, id=None` — **NUNCA chuta**
entre torneios parecidos.

### 3.2 `make_grade_resolver(store_path, *, platform, name, tournament_id, date, log) -> resolve_id(**_)`

- Fecha a **identidade FIXA** deste agente (um agente Suprema = um `args.tournament`).
- A cada bust: `GradeStore.load(store_path)` (pega o estado CORRENTE da grade) → `match_grade_row`.
- `ambiguous` → **loga, devolve None** (não finaliza). `id` vazio → loga, None. Senão devolve o
  **`id` INTERNO** da grade (o que `finalize_tournament`/`store.mark` consome).
- **Ignora `column`/`tile` de propósito:** índice de tela / imagem não dizem QUAL torneio é; a
  identidade vem do torneio que o agente opera (o mesmo `name`/`tour_id` que o recorder carimba).

> Compatível com o contrato atual: `make_bust_finalizer.on_bust` chama
> `resolve_id(column=column, tile=tile)`. `make_bust_finalizer` **não muda**.

---

## 4. Ponto de plugagem + GATE (`suprema_agente.py`, bloco `--bust-guard`)

O chamador **real** do fluxo de bust (onde a auditoria mostrou o fluxo vivo) é o `_on_bust` de
`suprema_agente.py`, passado a `suprema_bust.bust_watch`. Plugagem:

1. **Construção** (ao montar o vigia, junto do recorder): import tardio `grade_runner as _GR`
   (mesmo padrão dos `import suprema_bust` / `suprema_results`); grade = `os.path.join(_HERE,
   "logs", "grade.json")` — **o MESMO arquivo** que o launcher usa
   (`iniciar_henrique._grade_path = LOGS/grade.json`). Monta
   `_grade_finalize = _GR.make_bust_finalizer(grade, resolve_id=_GR.make_grade_resolver(grade,
   platform="Suprema", name=args.tournament, tournament_id=tour_id, date=hoje), log=…)`.

2. **Chamada, dentro do `_on_bust`, DEPOIS de gravar o resultado** e **atrás do MESMO gate do
   clique SAIR**:
   ```python
   row = rec(column=column, tile=tile)      # grava o resultado (vale em DRY)
   try:
       if control is None or control.execution_allowed():
           _grade_finalize(column=column, tile=tile)
   except Exception:
       pass
   ```

**Por que esse gate (não burlar):** o clique SAIR em `bust_watch` é gated por
`control.execution_allowed()` (L120). A finalização **muta a grade** (estado real), então segue
**o mesmo gate** da ação real do bust: em **DRY/pausado** o resultado é gravado (o bust
aconteceu, independe de clicarmos), mas a grade **NÃO** é mutada. Best-effort: exceção nunca
derruba o vigia nem impede o SAIR.

**Escopo:** só o fluxo **Suprema** (o vivo, com `bust_watch`). O `pppoker_agente`
(`on_bust(table_key, entry)`) é análogo e fica para ordem futura — fora do G-C3.

---

## 5. Plano de testes (LISTADO — não implementado)

Offline, injetando `store_path`/grade em `tempfile` (padrão de `test_grade_runner.py`,
helpers `_store`/`_add`). Sem janela, sem OCR, sem clique.

### `match_grade_row` / `make_grade_resolver` (puros)
1. **Casa por nome exato → marca FINALIZADO.** grade com 1 torneio `name='MINI'`,
   `platform='Suprema'`, `date=D`; identidade (Suprema/MINI/D) → `resolve_id` devolve o `id`;
   `on_bust` do finalizer marca `FINALIZADO`.
2. **Casa por `tournament_id` exato** (ambos não-vazios) tem prioridade sobre nome.
3. **Casa por substring** (`name` da grade contém o do bust, ex.: "MINI" ⊂ "MINI KO") quando
   não há exato — 1 candidato.
4. **Ambíguo → NÃO marca, só loga.** 2 itens no mesmo dia/sala com o mesmo `name` (ou 2
   substrings) → `ambiguous=True`, `id=None`; grade permanece no status anterior; log contém
   "AMBÍGUO".
5. **Sem match → NÃO marca.** nome/tournament_id inexistentes → `NAO_ENCONTRADO`/
   `SEM_CANDIDATOS`, `id=None`; grade intacta.
6. **Escopo por dia/sala:** item de OUTRO `date` ou de OUTRA `platform` não-vazia é excluído
   do conjunto de candidatos (não casa, não ambígua contra ele).
7. **Grade ausente/corrompida:** `GradeStore.load` tolerante → sem candidatos → None (não
   levanta).

### Plugagem + gate (`suprema_agente._on_bust`) — via helper injetável
8. **ARMADO (execution_allowed=True):** bust casável → `finalize_tournament` chamado → grade
   `FINALIZADO`.
9. **DRY/pausado (execution_allowed=False):** bust → resultado **gravado** (recorder), grade
   **NÃO** mutada (não finaliza) — mesmo gate do SAIR.
10. **Finalizador nunca derruba o vigia:** exceção dentro de `_grade_finalize` é engolida
    (best-effort), `on_bust` retorna a `row` e o SAIR segue seu curso.

---

## 6. Entregáveis / provas

- `SPEC_OP_O3_BUST_GRADE_2026-12-06.md` (este).
- `DIFF_OP_O3_BUST_GRADE_2026-12-06.patch` (byte-exato vs `5c43d7a`; **não aplicado**).
- `NOTA_RESOLUCAO_OP_O3_2026-12-06.md`.
- Provas (worktree limpo em `5c43d7a`):
  - `git apply --check` **plain** → OK.
  - `git apply --check --cached` → OK.
  - `py_compile` de `grade_runner.py` + `suprema_agente.py` no estado **pós-patch** (cópia
    temp, descartada) → OK.

## 7. O que NÃO foi feito (fronteira explícita)

- Patch **não aplicado** (produção byte-idêntica).
- Testes **não implementados** (só listados — §5).
- Fluxo **PPPoker** não plugado (fora do G-C3).
- Nenhuma afirmação de runtime ao vivo. O casamento por `name`/substring + o fail-safe de
  ambiguidade são a defesa; a validação ao vivo (ex.: nomes reais da Suprema vs. os cadastrados
  na grade, `tournament_id` vazio nas ocorrências) é passo posterior.
