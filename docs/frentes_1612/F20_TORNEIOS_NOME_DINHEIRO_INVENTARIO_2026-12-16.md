# F20 — Torneios: nome real + dinheiro — INVENTÁRIO (Passo 1, read-only)

**Data:** 2026-12-16 · **Frente:** F20 · **Branch:** `frente/f20-torneios-nome-dinheiro` (base `17017b5`)
**Autoria:** Camille (auditora) · **Dono:** Eduardo · **Jogador:** Henrique

> **Cerca desta entrega.** Passo 1 é **inventário read-only** + a fixture da galeria. **NÃO** liga nada no
> painel (`painel_cockpit`) — isso é o Passo 2, GATED nesta medição. Nenhuma decisão/clique/arme.

---

## 1. A lacuna, confirmada nos dados reais da instalação

O painel **Torneios** lê `logs/metrics/torneios_suprema.jsonl` pelo contrato puro `session_summary`
(`painel_cockpit._rows` → `ss.load_rows`). Medição sobre o arquivo **real** da instalação
(`_repo_software/logs/metrics/torneios_suprema.jsonl`, 23 linhas — 22 Suprema + 1 PPPoker):

| Campo no painel | Estado real | Nº |
|---|---|---|
| `name` | sintético `suprema_c0_2026-12-16` (ou `suprema_2026-11-26`) | 22/22 Suprema sintéticos; só o PPPoker tem nome real ("3K NITRO") |
| `buyin` | **vazio** (null) | 0/23 preenchidos |
| `prize` | **vazio** (null) | 0/23 preenchidos |
| `lucro`/`ROI` | **vazios** (derivam de buyin+prize) | 0/23 |

### Por que — cadeia de origem (3 causas-raiz)

1. **NOME sintético.** O lançador DUO (`iniciar_suprema_duo.py:129`) sobe o agente com
   `--tournament 'suprema_c%d_%s' % (conta, data)`. No agente (`suprema_agente.py:1323`),
   `name = args.tournament` → o nome gravado é `suprema_c0_<data>`. **O nome REAL do lobby nunca é lido.**
2. **tournament_id sintético.** `suprema_agente.py:840`: `tour_id = só-os-dígitos(args.tournament)` →
   `020261216` (prefixo da conta `0`/`1` + data). **Não é o id real da Suprema** (que, via API pokerbyte,
   é um inteiro curto tipo `51769642`).
3. **BUY-IN sem fonte casável.** `suprema_agente.py:1285`:
   `buyin_from_grade(name=args.tournament, tournament_id=tour_id)` lê `grade_do_dia.json`
   (`suprema_results.buyin_from_grade`, path default). **Esse arquivo NÃO existe na instalação**
   (só `grade_do_dia.example.json`) → retorna None → `buyin` null. A grade real do gestor vive em
   **outro** arquivo e **outro** schema (`logs/grade.json`, `GradeStore`).
4. **PRÊMIO só por OCR bloqueado.** `prize` só acende via `suprema_results.parse_classificacao` (OCR do
   pop-up de Classificação), que a própria docstring marca **"BLOQUEADO em amostra viva"** → sempre None.

---

## 2. Inventário por fonte — campos | chave | taxa de casamento MEDIDA

Medição sobre as 22 linhas Suprema reais do painel. Match testado por `tournament_id` e por nome
(substring normalizado, a mesma lógica de `buyin_from_grade`).

| Fonte | Arquivo / módulo | Campos que tem | Chave p/ casar com o painel | Taxa de casamento MEDIDA |
|---|---|---|---|---|
| **Registro da grade (store)** | `logs/grade.json` via `grade_store.GradeStore` | `name`, `buyin`, `fee`, `type`, `gtd`, `time`, `date`, `tournament_id`, `band`, `serie` | `tournament_id` ou (`name`,`time`) | **0/22 por id · 0/22 por nome.** Instalação só tem 2 entradas de teste PPPoker ("PROX"/"INI", `tournament_id=""`, data 2026-11-26) — zero Suprema, zero overlap. |
| **Grade estática (loader)** | `grade_do_dia.json` via `grade_do_dia.load_grade` / `buyin_from_grade` | `id`(=nome lobby), `start`, `buyin_bb`, `club` | nome (substring) ou id | **Arquivo NÃO existe** na instalação (só `.example.json`). É o que o agente consulta hoje → 0/22. Fonte morta na prática. |
| **API pokerbyte** | `suprema_grade_online.py` → `GET api.pokerbyte.com.br/mtt/list/106/all/<data>/guaranteed/desc` | `id`, `name` (ex.: "#FS Plus"), `buyin` (R$), `guaranteed` (GTD = pote garantido, **não** prêmio do hero), `date/late`, `isKO`, `type`, `stack` | `tournament_id` (id real curto) ou `name` | **0/22 por id** (ids do painel são sintéticos `0202612…`, da API são `5176…`) · **0/22 por nome** (painel `suprema_c0_…` × API `#FS Plus`). Fixture real `fixtures/suprema_mtt/mtt_2026-12-15.json` = 83 torneios bem estruturados. |
| **Resultados (edição manual)** | `result_edits.json` via `result_edits` (mesclado em `session_summary.load_rows`) | `prize`, `buyin`, `bounty`, `rank`, rótulos, `final_table_shot` | `edit_key` = `session_id\|tournament_id\|account` | Camada de **correção do gestor no painel** — sobrepõe prêmio/buy-in digitados. Não é fonte automática; depende de digitação. Nenhuma edição medida na instalação. |
| **Galeria (prints)** | `suprema_galeria` → `<liveroot>/premios/*.png` (print do pop-up Classificação no bust) | imagem (sem texto estruturado) | só visual / timestamp | Prova visual do resultado; **não** carrega nome/buy-in/prêmio estruturados. Útil para o gestor conferir, não para casar dado. |

**Conclusão de casamento:** nenhuma fonte automática casa com os registros ATUAIS (0% em todas),
porque a chave do painel (`tournament_id`/`name`) é **sintética** — gerada no lançador, não vinda da sala.
O problema não é "qual fonte tem o dado" (a API tem nome+buy-in para 83 torneios/dia); é que **o registro
não guarda uma chave real** que case com a fonte.

---

## 3. Recomendação (fonte do NOME × fonte do DINHEIRO)

- **NOME real:** **API pokerbyte** (`suprema_grade_online.normalize_row` → campo `name`, ex.: "#FS Plus").
  É a única fonte com o nome do lobby, já normalizado, sem login, com fixture real de 83 torneios/dia.
  Alternativa de curto prazo: o **registro da grade** (`grade.json`) quando o gestor cadastra o torneio —
  mas hoje está vazio de Suprema.
- **DINHEIRO (buy-in):** **API pokerbyte** (`buyin` em R$) como fonte primária; **registro da grade**
  (`grade_store`, campo `buyin`/`gtd`) como fonte editável pelo gestor. GTD (`guaranteed`) é o pote
  garantido — serve de contexto, **não** é o prêmio do hero.
- **DINHEIRO (prêmio/lucro/ROI):** não há fonte automática confiável hoje. Ordem de preferência:
  1. **Edição manual do gestor** (`result_edits`) — já existe a superfície "Resultados a confirmar" e a
     chave `edit_key`; é o caminho mais honesto e imediato.
  2. OCR do pop-up de Classificação (`parse_classificacao`) — **bloqueado**, precisa de print calibrado.

**A chave que falta:** para QUALQUER casamento automático funcionar, o registro de fim-de-torneio precisa
guardar o **id real da Suprema** (o `id` da API) e/ou o **nome real** — hoje grava o sintético.

---

## 4. O que o Passo 2 precisaria ligar (GATED nesta medição — não feito aqui)

1. **Propagar nome/id reais ao registro.** Fazer o agente levar o nome/id reais do torneio até
   `make_bust_recorder` (hoje recebe `args.tournament` sintético). Opções:
   - casar o torneio jogado com a grade importada da API por **horário + buy-in + tipo** no momento do
     registro (via `grade_store.import_day`, que já casa por `(platform, tournament_id)` ou `(name, time)`);
   - ou ler o nome/id do lobby na captura (hook de rede), se disponível.
2. **Unificar a fonte de buy-in.** `buyin_from_grade` lê `grade_do_dia.json` (inexistente). Passo 2 deveria
   apontar o buy-in para o **`grade_store` real** (`logs/grade.json`) OU para a grade importada da API,
   casando pela chave real — não pelo nome sintético.
3. **Corrigir o rótulo de NOME no painel (`_recent`).** `painel_cockpit.py:233` usa
   `name = r.get("event") or r.get("name") or ...` — como `event` é sempre `"tournament_end"`, **é esse
   literal que aparece como nome do torneio** no painel (a lacuna do print do Eduardo). A seção
   "Resultados" (`_results`, linha 187) já usa a ordem correta (`name or tournament_id`); o `_recent`
   precisa alinhar para `r.get("name") or r.get("tournament_id") or "—"` (remover o `event`). **Mudança
   de painel = Passo 2.**
4. **Prêmio:** expor/forçar a confirmação manual (`result_edits`) no fluxo, e/ou destravar o OCR com um
   print real calibrado do pop-up.

---

## 5. Fixture restaurada

- **Qual:** `research/suprema_cocos/fixtures/premio_2911/classificacao.png` (372 KB) — print real do pop-up
  de Classificação, ground-truth de `test_suprema_galeria.py` (e de `suprema_bust._is_classificacao`).
- **Onde deveria viver / por que sumiu:** o arquivo é `*.png`, **ignorado pelo `.gitignore` (linha 16)** e
  **nunca foi versionado** (ausente de HEAD). Existe só na worktree `_repo_software`; numa worktree nova
  (como a da F20) ele não aparece → `test_suprema_galeria.py` quebrava com `FileNotFoundError` (3 testes).
- **Como restaurei:** copiei o PNG de `_repo_software` para a worktree e fiz **`git add -f`** — mesmo
  tratamento dos outros PNGs de fixture já versionados assim apesar do ignore (ex.:
  `fixtures/suprema_addon/drawer_clipped.png`; 495 PNGs force-added no repo). Agora é durável.
- **Prova:** antes = `3 failed (FileNotFoundError), 4 passed`; depois = o teste que depende do pixel real
  (`test_deteccao_classificacao_no_pixel_real`) e os de save passam. Resta **1 falha pré-existente**
  (`test_salva_print_e_respeita_cooldown`) que **reproduz idêntica no `_repo_software` intocado** quando o
  arquivo roda inteiro — é flake de isolamento (estado global `G._last_save`), **alheia à F20 e à fixture**
  (isolada, o teste passa). Fora do escopo desta frente.
