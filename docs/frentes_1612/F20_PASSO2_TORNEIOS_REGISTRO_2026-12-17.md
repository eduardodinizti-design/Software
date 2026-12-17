# F20 — Passo 2: torneios (nome real + dinheiro) no REGISTRO — EXECUÇÃO

**Data:** 2026-12-17 · **Frente:** F20 Passo 2 · **Branch:** `frente/f20p2-torneios-registro`
(base `ff0ddcb` = principal com a F23 dentro) · **Autoria:** Camille · **Dono:** Eduardo · **Jogador:** Henrique

> **Cerca desta entrega (declarada no despacho do Eduardo).** Superfície = **registro/painel**. O toque
> no recorder é **só de registro** — **decisão/clique intocados**. Escopo = os 4 itens homologados no
> inventário do Passo 1 (`F20_TORNEIOS_NOME_DINHEIRO_INVENTARIO_2026-12-16.md`, §4).

---

## 0. Base da worktree — alinhada ANTES de tocar código

A worktree estava em `749561c` (merge da F17), **2 commits atrás** de `ff0ddcb` (a principal com a F23).
A branch `frente/f20p2-torneios-registro` **não tinha commit próprio** → fast-forward limpo para `ff0ddcb`
(`git merge --ff-only`). Confirmado: `749561c` é ancestral de `ff0ddcb`; só entraram os 2 commits da F23
(`cbet_shadow_live.py` + pacotes §7). Agora a base bate com a ordem: **ff0ddcb, com a F23 dentro**.

---

## 1. O que foi ligado (os 4 itens)

### (1) Nome/id REAIS propagados ao registro de bust — casando por horário + tipo (+ buy-in)
- **Novo núcleo PURO** em `grade_store.py`: `match_played(rows, *, now_min, mtt_type, buyin, tol_min)` +
  `GradeStore.resolve_played(date, now, …)`. Casa o torneio **jogado** com a grade **real** do gestor
  (`logs/grade.json`) pelo **horário de largada** (chave forte), **desempatando pelo TIPO** (classe
  pko/regular, lida do **stream vivo** no bust) e, quando sabido, pelo **buy-in**. Tolerância
  `MATCH_TOL_MIN = 30` min.
- **NUNCA chuta:** sem candidato na tolerância, **ou** empate indivisível entre torneios **distintos**
  (mesmo horário + mesma classe de tipo, sem buy-in p/ desempatar) → devolve `None`.
- **Agente** (`suprema_agente.py`, bloco do vigia de bust): a cada bust resolve `(_nm, _rid, _bi)` reais e
  os passa a `make_bust_recorder`. Sem casamento → mantém o **sintético** (`args.tournament` / `tour_id`)
  e `buyin=None`. O id real vem da API (`tournament_id` curto, ex. `51769642`); na falta, o `id` da
  entrada da grade (chave estável), nunca o sintético.

### (2) Buy-in unificado na grade REAL / API — fim do `grade_do_dia.json`
- O agente **não chama mais** `buyin_from_grade(grade_do_dia.json)` (arquivo **inexistente** na instalação
  → sempre `None`). O buy-in agora sai da **entrada casada** do `grade_store` (`logs/grade.json`), que por
  sua vez é alimentado pela **API pokerbyte** (`suprema_grade_online.import_day`, campo `buyin` em R$).
- `suprema_results.buyin_from_grade` **permanece** (é usado pela via **PPPoker** em `pppoker_results.py`
  e tem testes) — só **deixou de ser a fonte do Suprema**. `grade_do_dia.json` segue vivo para
  `operar_mesa`/`painel` legados (outra grade, outro escopo — não tocados).

### (3) `_recent` do painel alinhado ao `_results`
- `painel_cockpit._recent` (linha 233): removido o `r.get("event")` que vazava o literal
  **`"tournament_end"`** como "nome" do torneio (o furo do print do Eduardo). Agora é
  `r.get("name") or r.get("tournament_id") or "—"` — **a mesma ordem** que `_results` (linha 187) já usava.

### (4) Prêmio — segue MANUAL via `result_edits`
- **Sem mudança** (como homologado): nenhuma fonte automática de prêmio até o OCR do pop-up de
  Classificação ser calibrado com um print real. `prize` continua `None` do stream e **só** a edição do
  gestor (`result_edits`, chave `edit_key`, superfície "Resultados a confirmar") o preenche. O painel já
  marca `needs_confirm` quando falta prêmio/buy-in.

---

## 2. PROVA DA CERCA (decisão/clique intocados)

`git diff` só toca **5 arquivos**: `grade_store.py` (núcleo puro novo), `painel_cockpit.py` (rótulo
`_recent`), `suprema_agente.py` (**só** o bloco do vigia de bust) e 2 arquivos de teste.

No `suprema_agente.py`, **toda** a mudança vive dentro do bloco
`if getattr(args, "bust_guard", True):` (o **REGISTRO DE RESULTADO**):
- **Não** toca cérebro/`advisor`/`make_on_state` (decisão), `control`/`CursorController` (clique),
  `SupremaRouter` (roteamento), hotkeys, hook de rede, nem o arme.
- `tour_id` e `args.tournament` **continuam definidos e usados intactos** para a superfície de
  decisão/mesa (`table_tag` nas linhas 1029/1032/1143) — **só as cópias que entram no `make_bust_recorder`**
  passaram a ser os valores reais resolvidos. O estado vivo é lido **uma vez** por bust e reusado no
  gravador (sem fetch duplicado; sem novo acesso à mesa).

---

## 3. PROVA DE TESTE

Baseline (antes): `test_grade_store + test_suprema_results + test_painel_suprema +
test_painel_cockpit_server` = **101 passed, 1 skipped**.
Depois: **112 passed, 1 skipped** (+11 testes novos). O 1 skip é `tkinter` sem display (pré-existente).

- **`test_grade_store.py` — `MatchPlayedTests` (8):** casa pelo horário mais próximo; fora da tolerância
  não casa; **tipo vivo desempata** mesmo horário (pko×regular, nos dois sentidos); **empate indivisível
  → None**; **buy-in desempata** quando sabido; tipo é **preferência, não filtro** (único no horário ainda
  casa); grade vazia / `now=None` → None; `resolve_played` **filtra data e plataforma**.
- **`test_painel_cockpit_server.py` — `RecentNomeRealTests` (3):** nome real vence; sem nome cai no
  `tournament_id` (**nunca** `"tournament_end"`); sem nome e sem id vira `"—"`.
- `suprema_agente.py` **compila** (`py_compile`); a mudança é best-effort e **nunca lança no vigia**
  (try/except em volta da resolução).

### Suíte inteira (honestidade total)
`pytest` inteiro: **3804 passed, 47 failed, 21 skipped**. Investiguei os 47: a maioria foi
**contaminação de concorrência** (rodei um sweep dirigido em paralelo com a suíte inteira; ambos
gravam estado em disco compartilhado — `logs/metrics/*.jsonl`, `logs/grade.json`,
`.suprema_session.json`, flags). **Serial e isolado, sobram 12 falhas**, todas em
`test_suprema_registro` (5, `FileNotFoundError` de PNG de fixture), `test_suprema_vision_routing` (5)
e `test_session_readiness` (2). **PROVA de que não são minhas:** nenhuma delas importa qualquer
módulo que toquei (`grade_store`/`painel_cockpit`/`suprema_results`/`suprema_agente`) — meus 2
commits só mexem nesses 4 módulos + 2 testes, logo falham idênticas em `ff0ddcb`. São do mesmo
naipe já registrado no Passo 1: **PNGs de fixture ignorados pelo `.gitignore`, ausentes numa worktree
nova** (vision/registro), **alheias à F20** e fora da cerca (não as consertei aqui).

---

## 4. LIMITES CONHECIDOS (honestos — não chutados)

- **DUO / multi-mesa com horários coincidentes.** Um agente cobre várias colunas sob o mesmo relógio de
  largada. O **tipo vivo** desempata por coluna (PKO×Regular), mas dois torneios de **mesmo horário e
  mesma classe de tipo** sem buy-in p/ distinguir → `resolve_played` devolve `None` e o registro cai no
  **sintético** (o painel marca `needs_confirm`). É o comportamento seguro: **nunca** casa no chute.
- **Chave de largada.** O casamento usa a **hora de largada do agente** como proxy do início do torneio
  (±30 min). Entrada muito tardia (late-reg > 30 min após o início) pode ficar fora da janela → sintético.
  `MATCH_TOL_MIN` é constante nomeada, afinável se a operação pedir.
- **Prêmio/ROI** seguem dependendo da edição manual até o OCR calibrar (item 4, fora do escopo).

---

## 5. Portão

Passo 2 **implementado e verde**, dentro da cerca. **Não armei nada, não lancei GUI, não derrubei
processo, não criei duplicata, não toquei build/exe.** Aguardo homologação do Eduardo para o passo
seguinte (teste ao vivo do registro com a grade real importada da API populada no dia).

**Commit:** `40b73eb` em `frente/f20p2-torneios-registro` (base `ff0ddcb`). Sem push — a prova é o
relatório. Sweep dos módulos tocados: **270 passed** (`test_suprema_agente`, `test_grade_runner`,
`test_suprema_e2e_wiring`, `test_grade_import`, `test_grade_store`, `test_painel_cockpit_server`, …).
