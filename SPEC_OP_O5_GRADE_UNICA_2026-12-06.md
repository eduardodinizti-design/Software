# SPEC — OP O-5: Uma grade só (G-B3) — unificação do store da Grade

**Data:** 2026-12-06
**Branch/worktree:** `next/op-grade-unica` @ `5c43d7a` (worktree `C:/NVT_NEXT/wt-op-o5`)
**Natureza:** SÓ DOCS. Produção byte-idêntica. O `.patch` é o DESENHO para revisão; implementação é ordem SEPARADA.
**Entrega-par:** `DIFF_OP_O5_GRADE_UNICA_2026-12-06.patch` (byte-exato vs `5c43d7a`, só `painel.py`).

---

## 1. Defeito (o que está errado hoje)

Existem **duas grades divergentes**, cada uma com seu arquivo e seu dono:

| Vista | Módulo | Arquivo | Forma | Dono |
|---|---|---|---|---|
| **Painel Tkinter** (aba 🗓️ Grade do Dia) | `painel.py` | `grade_do_dia.json` (base_dir) | **LISTA chata** de `{name, start, buyin_bb, reg_opens?}` | `painel.load_grade/save_grade` |
| **Cockpit** (HTTP `/api/grade`) + **runner armado** | `painel_cockpit.py`, `grade_runner.py` | `logs/grade.json` | **DICT** `{windows, tournaments[], templates[]}` com schema rico (`grade_store.GradeStore`) | `grade_store` |

Consequências provadas por leitura de código:

- O que o gestor cadastra na **aba Tkinter** NÃO aparece no **cockpit**, e o **runner armado** (`grade_runner.watch_grade` → `tick_from_path` → `GradeStore.load(store_path='logs/grade.json')`) **não lê** `grade_do_dia.json`. O runner age sobre `logs/grade.json`, que a aba Tkinter nunca escreve.
- Logo, a "Grade do Dia" editada no painel desktop é efetivamente **inerte para a execução**: ela só alimenta uma consulta de buy-in por nome (ver §2), não o acionamento de registro/entrada.

### 1.1 Divergência EXTRA observada (não inventar, registrar)

- O schema documentado em `grade_do_dia.py` (loader/validador `load_grade`/`normalize_grade`) exige **`id`** obrigatório por torneio. Mas `painel.py` grava **`name`** (não `id`). Ou seja, o arquivo que o painel produz **já não casa** com o validador `grade_do_dia.py`.
- Os consumidores reais de `grade_do_dia.json` (ver §2) casam por **`name`** (normalizado, substring), não por `id`. Na prática, a **identidade de fato** do arquivo legado é o `name`.
- `grade_do_dia.py`/`normalize_grade` e a classe `grind_planner.GrindPlanner` **não são chamados por nenhum módulo de produção** (só por testes). Não fazem parte do caminho vivo da grade. (Tratado no memorando N4 à parte.)

---

## 2. Consumidores de `grade_do_dia.json` (legado) — NÃO podem quebrar

Dois módulos de produção leem `grade_do_dia.json` como **tabela nome→buy-in**:

- `operar_mesa._grade_buyin(name)` — `find_data('grade_do_dia.json')`, cache por mtime, mapa `{name.lower(): buyin_bb}`, casa exato ou substring.
- `suprema_results.buyin_from_grade(name, tournament_id, grade_path='grade_do_dia.json')` — lista; casa por `name` normalizado (substring) ou `id`; lê `buyin_bb` e cai para `buyin`.

**Portanto a unificação tem de manter `grade_do_dia.json` existindo** (como projeção derivada) até esses dois leitores migrarem para o store único. Essa migração dos leitores é **follow-up fora desta ordem** (§6).

---

## 3. Formato canônico (DECIDIDO pela ordem — não é o ponto ambíguo)

A ordem fixa o canônico: **a aba Grade do `painel.py` passa a ler/escrever o MESMO store do cockpit — `grade_store.GradeStore` sobre `logs/grade.json`.** Não há fork de formato canônico a decidir (por isso NÃO se aplica a regra de PARAR por "formato canônico ambíguo"). O que exige cuidado é o **mapeamento de campos** e os **gaps** — declarados em §5.

### 3.1 Schema rico do store único (`grade_store`, resumo dos campos relevantes)

Cada torneio: `id, name, platform, club, tournament_id, date, time, reg_time, late_reg, buyin, fee, abi, type, stack, players_est, obs, active, auto_join, time_chip, reg_lead_min, entry_time, status, manual, template_id`. O store é **indexado por `date`** (`list(date)`), tem `windows[date]`, `templates[]` (recorrência) e a máquina de estados do dia (`compute_states`).

---

## 4. Desenho da unificação (o que o `.patch` faz, só em `painel.py`)

A aba Tkinter continua sendo um **editor simples de 4 campos** (nome / início / buy-in / insc. abre), mas passa a **projetar e editar o recorte de HOJE do store único**, preservando o schema rico.

### 4.1 Caminho de LEITURA (`load_grade`)

1. Abre o store único: `grade_store.GradeStore.load()` **sem path** (= `DEFAULT_PATH='logs/grade.json'`), **idêntico** à forma que o cockpit (`painel_cockpit._grade_store`) e o runner usam → mesmo arquivo por construção.
2. `tours = store.list(hoje)`; projeta cada torneio nos 4 campos + `id` (oculto, para o save casar): `{id, name, start=time, buyin_bb=buyin, reg_opens=reg_time}`.
3. **Migração única:** se `store.list(hoje)` estiver vazio E existir um `grade_do_dia.json` legado não-vazio, **importa** cada linha legada para o store (`store.add`, com `date=hoje` e o mapeamento de §5), salva, e devolve o resultado. (Idempotente na prática: na próxima abertura o store já não está vazio, então não reimporta.)
4. Tolerância: se `grade_store` não importar/instanciar, a aba **cai no legado chato** (lê `grade_do_dia.json` como antes) — nunca quebra.

### 4.2 Caminho de ESCRITA (`save_grade`) — preserva o rico

Cada linha da árvore carrega seu `iid`, que para torneios existentes **é o `id` do store**:

1. `existing = {id de store.list(hoje)}`.
2. Para cada linha:
   - `id` conhecido em `existing` → `store.update(id, {name, time, buyin, reg_time})` — **só os 4 campos**; `platform/club/tournament_id/fee/type/time_chip/reg_lead_min/entry_time/status/manual/template_id` ficam **intactos** (sem perda).
   - `id` novo (linha digitada na aba, iid automático do Tkinter) → `store.add({...4 campos..., date=hoje})`.
3. `store.remove(id)` para os torneios de HOJE que sumiram da árvore (o gestor apagou).
4. `store.save()`.
5. Regrava a **projeção derivada** `grade_do_dia.json` (`name/start/buyin_bb/reg_opens`) a partir do store, para os leitores de §2 seguirem funcionando.

Após salvar, a árvore é recarregada (`_grade_fill`) com os **ids canônicos**, evitando que um 2º save reinsira as linhas novas como duplicatas.

### 4.3 Resumo das mudanças em `painel.py` (todas no .patch)

- `load_grade` / `save_grade`: reescritas para rotear pelo store único (com fallback legado).
- Novos helpers: `_today`, `_grade_store`, `_legacy_rows`, `_row_from_tour`, `_write_legacy_projection`.
- `_tab_grade`: o loop de preenchimento vira `self._grade_fill()`.
- `_grade_fill` (novo método): (re)carrega a árvore com `iid = id`.
- `_grade_save`: carrega o `iid` como `id` na linha e recarrega a árvore após salvar.
- `GRADE_FILE` (constante do arquivo legado) **mantida** — agora é o alvo da projeção derivada.

---

## 5. Mapeamento legado→único e GAPS declarados (nada inventado)

Linha legada (como `painel.py` grava): `{name, start, buyin_bb, reg_opens?}`.

| Campo legado | Campo do store | Observação |
|---|---|---|
| `name` | `name` | direto. É a identidade de fato do legado (os leitores de §2 casam por nome). |
| `start` ("HH:MM") | `time` | direto (horário de início). |
| `buyin_bb` | `buyin` | ver **GAP-1**. |
| `reg_opens` ("HH:MM") | `reg_time` | horário absoluto de abertura da inscrição. |
| — (ausente) | `id` | **gerado** pelo store (`add`). |
| — (ausente) | `date` | ver **GAP-2** (atribuído = HOJE). |
| — (ausente) | `platform, club, tournament_id, fee, abi, type, stack, players_est, obs, time_chip, reg_lead_min, entry_time` | **defaults do store** (não inventados aqui). Ver **GAP-3**. |

### GAPS (declarados, sem correção silenciosa)

- **GAP-1 (unidade do buy-in):** o rótulo legado é `buyin_bb` ("Buy-in BB"/fichas); o campo rico `buyin` é consumido como **custo play-money** (`make_pppoker_params_provider` → `authorized_cost = buyin + fee`). O código existente **já trata os dois como intercambiáveis** (`suprema_results.buyin_from_grade` cai `buyin_bb`→`buyin`). Mapear `buyin_bb`→`buyin` é **consistente com o consumidor atual**, mas o nome "BB" é uma inconsistência de rótulo herdada. **Não há conversão de unidade** (seria inventar fator). Registrar; decisão de renomear/validar unidade é do Eduardo.
- **GAP-2 (data):** o store é indexado por `date`; o legado não tem data. A aba chama-se literalmente "Grade do **Dia**", então a leitura/escrita assume **HOJE** (`datetime.now()`). É uma **decisão de desenho documentada** (não um fork de formato canônico). Efeito colateral: a grade do painel deixa de ser uma lista atemporal e passa a ser por-dia (como o cockpit/runner já são).
- **GAP-3 (campos ricos ausentes no legado):** torneios importados do legado nascem com `platform=''`. O `PlatformRegistrar` do runner **não despacha** sem `platform` reconhecida (devolve `SEM_EXECUTOR`, honesto, não clica). Ou seja: um torneio só-legado **não auto-registra ao vivo** até alguém preencher `platform` (via cockpit, que tem o formulário rico). Isso é **igual ao estado de hoje** (o legado nunca teve platform), mas agora fica explícito. Registrar.
- **GAP-4 (projeção derivada é lossy POR DESIGN):** `grade_do_dia.json` regravado só carrega `name/start/buyin_bb/reg_opens`. Isso é **suficiente para seu único uso** (nome→buy-in em §2) e **não** é fonte de verdade — o store único guarda tudo. Não há perda de verdade, só da redundância.

### Round-trip SEM perda (ponto crítico da regra "não perder dados silenciosamente")

A edição na aba faz `update` **campo a campo** nos 4 campos simples, casando por `id`. Os campos ricos de um torneio existente **não passam pela projeção de 4 campos** no caminho store→árvore→store, logo **não são zerados** num salvamento da aba. Esse é o motivo de a árvore carregar o `id` (iid) e o save usar `update` em vez de reescrever o dia inteiro a partir dos 4 campos.

---

## 6. Plano de migração / arquivamento do legado

1. **Imediato (neste desenho):** `grade_do_dia.json` deixa de ser fonte de verdade e passa a ser **projeção derivada** regravada a cada save da aba. Na 1ª abertura com store vazio, o conteúdo legado é **importado** para `logs/grade.json` (migração única, §4.1-3).
2. **Arquivamento:** como `logs/` é git-ignored (ver `.gitignore`) e `grade_do_dia.json`/`logs/grade.json` são **artefatos de runtime** (não versionados), não há churn de repo. Recomenda-se, na IMPLEMENTAÇÃO (ordem separada), renomear o legado para `grade_do_dia.legacy.json` **após** a importação confirmada, mantendo a projeção derivada em `grade_do_dia.json` para os leitores. (Não feito no .patch para manter o escopo mínimo; descrito aqui como plano.)
3. **Follow-up (fora desta ordem):** migrar `operar_mesa._grade_buyin` e `suprema_results.buyin_from_grade` para lerem o store único (buy-in por `name`/`tournament_id` a partir de `grade_store`), e então **aposentar** a projeção `grade_do_dia.json`. Enquanto isso não ocorre, a projeção é o cinto de compatibilidade.

### 6.1 CAVEAT de caminho (CWD) — declarado, não "corrigido"

O cockpit (`painel_cockpit._grade_store`) e o runner usam o path **relativo** `logs/grade.json` (resolvido contra o CWD). Para a aba Tkinter atingir **o mesmo arquivo**, o desenho usa `GradeStore.load()` **sem path** (mesma convenção). Isso pressupõe que painel, cockpit e runner rodem com **o mesmo CWD** (a base do app) — que é a convenção da casa (launcher/`INICIAR_BOT.bat` sobem tudo da base). Esse pressuposto **já existe** para cockpit+runner; a unificação apenas o herda. Tornar o path robusto a CWD (resolver via `base_dir()`) exigiria tocar também o cockpit/runner e está **fora do escopo** desta ordem — registrado como risco.

---

## 7. Plano de TESTES (LISTADO — não implementado nesta ordem)

Alvo sugerido: estender `test_painel_suprema.py` (já importa `painel`) ou um novo `test_painel_grade_unica.py`. Todos com `grade_store` real sobre um `logs/grade.json` em `tmp_path` e CWD controlado.

1. **Leitura converte o formato antigo:** store vazio + `grade_do_dia.json` legado com `[{name,start,buyin_bb,reg_opens}]` → `load_grade()` importa para o store (`store.list(hoje)` passa a conter os torneios com `time/buyin/reg_time` mapeados) e devolve as linhas projetadas.
2. **Escrita vai para o store único:** `save_grade([{name,start,buyin_bb,reg_opens}])` cria torneios em `logs/grade.json` com `date=hoje`; `GradeStore.load().list(hoje)` reflete o salvo.
3. **Itens aparecem iguais nas duas vistas:** o que `save_grade` grava é visto por `painel_cockpit._grade_payload(hoje)['tournaments']` (mesmo arquivo) com `name/time/buyin/reg_time` coincidentes.
4. **Preserva campos ricos (anti-perda):** dado um torneio de hoje no store com `platform/time_chip/status/template_id` preenchidos, um `load_grade()`→`save_grade()` (round-trip pelos 4 campos, casando por `id`) mantém os campos ricos **inalterados**.
5. **ADD / REMOVE / UPDATE por id:** linha nova (iid automático) vira ADD; linha ausente vira REMOVE (só de HOJE); linha com `id` existente vira UPDATE dos 4 campos.
6. **Projeção derivada (compat):** após `save_grade`, `grade_do_dia.json` contém `[{name,start,buyin_bb,reg_opens?}]` e `operar_mesa._grade_buyin(name)` / `suprema_results.buyin_from_grade(name)` continuam achando o buy-in.
7. **Migração única não duplica:** 2º `load_grade()` (store já populado) não reimporta o legado.
8. **Fallback sem store:** com `grade_store` indisponível (monkeypatch do import), `load_grade`/`save_grade` operam só sobre o `grade_do_dia.json` chato, sem exceção.
9. **Dia diferente não vaza:** torneios de outra `date` no store não aparecem na aba nem são removidos por um save de hoje.

---

## 8. O que PAROU / decisões do Eduardo

- Nada PAROU por ambiguidade de formato canônico (a ordem fixou o canônico = `grade_store`/`logs/grade.json`).
- Pendem **decisões do Eduardo** (registradas, não decididas aqui): GAP-1 (unidade/rótulo `buyin_bb` vs `buyin`), GAP-3 (torneios só-legado sem `platform` não auto-registram), e o CAVEAT de CWD (§6.1). Nenhuma delas bloqueia o desenho; são escolhas de política/robustez.
