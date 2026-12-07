# Inventário do DADO de sombra existente na máquina — Fase 2 (F2-3 / F2-C)

**Data:** 2026-12-06 · **Ordem:** Eduardo 22:17 · **Natureza:** SÓ DOCS (levantamento; nenhuma implementação, nenhuma geração de dado)
**Branch:** `next/fase2-inventario-sombra` @ base `5c43d7a` · **Worktree:** `C:/NVT_NEXT/wt-f2c`

> Objetivo: medir o que JÁ existe de **dado** (não código) de sombra capturado na máquina,
> para dimensionar se há material para a **1ª validação da Fase 2** (sensores sombra:
> observar showdowns de adversários → `showdown_knowledge.json`; agregar por vilão/plataforma).
> Nada foi gerado, nada foi inventado: só foram lidos os arquivos que já estavam no disco.

---

## 1. Onde o dado vive

Os dados de runtime são **gitignored** (`logs/`, `*.sqlite`, `*.png`…) — não estão no repositório.
O único diretório com dado de sombra REAL capturado na máquina é:

```
C:/NVT_NEXT/Henrique-Next/logs/
```

(Os 13 worktrees `wt-*` e o backup `Desktop/NVT_BACKUP_STABLE` contêm apenas **código** —
`villain_stats_shadow.py`, `field_stats.py`, etc. —, nenhum dado capturado.)
Busca em `Desktop`, `AppData` e demais raízes: **nenhum outro** `showdown_knowledge.json`,
`exploit_db.json` ou dump de showdown fora de `Henrique-Next/logs/`.

---

## 2. Tabela de fontes encontradas

| # | Arquivo | Formato / esquema | Volume | Recência | Plataforma | Camada |
|---|---------|-------------------|--------|----------|-----------|--------|
| A | `logs/next/showdown_knowledge.json` | JSON (store do `ShowdownObserver`): `players[uid].samples[]` | **1 mão, 2 jogadores, 2 showdowns** | 2026-12-05 11:42 | n/d (sem campo `room`) | **Fase 2 (observer 2.1)** |
| B | `logs/exploit_db.json` | JSON `{uid_numérico: {stats, tags, postflop, preflop, hands…}}` | **2658 vilões, Σ 1.469.585 mãos** (reg 2096 / fish 464 / nit 80 / lag 18) | 2026-11-18 02:01 | IDs numéricos (PPPoker/Suprema HH) | **Fase 1 (HUD/exploit)** |
| C | `logs/shadow/villain_stats_shadow.jsonl` | JSONL, 1 registro/spot; aqui **162 registros, todos `kind=coverage`** | 162 linhas, 7 com `villain_matched` | 2026-12-05→06 (vivo) | pppoker 107 / suprema 55 | **Fase 1 P1(b) (instrumentação HUD)** |
| — | `logs/gaps_cobertura.jsonl` | JSONL gaps de cobertura pré/pós | 60 KB | 2026-12-06 | — | cobertura (não é sombra de vilão) |
| — | `logs/grade.json`, `logs/screens/tables_suprema_1.json` | runtime/grade/telas | pequeno | 2026-12-06 | — | operacional (não é sombra) |

Não há **nenhum** dump de showdown adicional (`showdown*.jsonl`, H2N exportado em `logs/`,
`field_stats*.json`). `maos/` e exports de hand history não existem em `Henrique-Next/`.

---

## 3. Aderência de esquema à Fase 2

A Fase 2 que vai ser validada é a dupla **observer (2.1) + aggregator (2.1.1)**, cujo código
vive nos worktrees `wt-r1-observer` / `wt-r2-aggr`. O que o observer ATUAL grava por amostra
são **11 chaves**: `hand_id, cards, line, board, mucked, hero_in_hand, room, position, actions, bb, ts`.
O aggregator consome `samples[]` e agrupa por `(player, room)`.

- **Fonte A (`showdown_knowledge.json`) — a única que o aggregator consome:**
  - **Volume insuficiente E sintético.** É **1 mão de teste**: `hand_id "9000001"`, jogadores
    `"111"` e `"222"`, cartas/linhas/board redondos de fixture. Não é captura de campo real.
  - **Esquema DEFASADO.** As amostras têm só **6 chaves** (`hand_id, cards, line, board, mucked,
    hero_in_hand`) — faltam `room, position, actions, bb, ts`. Foi gravada por uma versão
    ANTERIOR do observer, antes dos campos 2.1.1. Consequência prática: o aggregator agruparia
    em `room="desconhecida"`, `position="NA"` e `by_sizing` vazio (sem `actions`/`bb`).
  - Veredito: **não serve** para validar observer 11-chaves nem o aggregator por
    plataforma/posição/sizing.

- **Fonte B (`exploit_db.json`):** dado REAL e robusto (2658 vilões, ~1,47M mãos agregadas,
  categorias e tags de exploração), **mas é outra camada**. É o DB de HUD/exploit (Fase 1),
  gerado por `field_exploit.py` a partir de `.txt` de hand history (min_hands=200), não o
  store de showdown observado da Fase 2. Esquema **não bate** com observer/aggregator (não tem
  `cards` mostradas por mão, `line`, `board`, `ts` por amostra). Útil como **contexto de campo**
  e para a camada de HUD, não como entrada da validação 2.1/2.1.1.

- **Fonte C (`villain_stats_shadow.jsonl`):** é a instrumentação de SOMBRA da Fase 1 P1(b)
  (casar `seat→uid` no `exploit_db`). 162 registros vivos (Dez 5–6), mas:
  - **Todos `kind=coverage`, ZERO `kind=delta`** → nenhuma divergência de decisão com/sem stats
    foi logada (não houve vilão casado com delta, ou cobertura nula).
  - **Cobertura praticamente nula ao vivo:** `matched=0` em **155/162** registros; `matched=1`
    em só 7. Os `uids` observados são placeholder (`seat0: 1000`) que **não existem** no
    `exploit_db` (daí `matched=0`) — ou seja, o cabeamento `seat→uid` live ainda não resolve.
  - Confirma `db_size=2658` (bate com a Fonte B) mas **não é dado de showdown** e não alimenta a Fase 2.

---

## 4. Veredito

**Há material para a 1ª validação da Fase 2 (observer + aggregator)? NÃO — [ETAPA VIVA].**

- O **único** store que a Fase 2 consome (`showdown_knowledge.json`) contém **1 mão sintética**
  (fixture `9000001`), em esquema de 6 chaves já defasado. **Não há showdown de campo real
  capturado** — nem Suprema nem PPPoker nem MTT.
- O dado volumoso que existe (`exploit_db.json`, 2658 vilões / 1,47M mãos) é da **Fase 1
  (HUD/exploit)**, esquema incompatível; serve de contexto de campo, não de entrada da validação.
- A instrumentação viva (`villain_stats_shadow.jsonl`) mostra, aliás, que o casamento
  `seat→uid` ao vivo está **majoritariamente falhando** (uid placeholder 1000, matched=0 em 96%).

**Conclusão:** a 1ª validação da Fase 2 **depende de CAPTURA VIVA** — rodar o
`ShowdownObserver` (versão atual, 11 chaves) em sombra sobre sessões reais até acumular
showdowns de vilões em volume. Com o aggregator atual, os limiares são `MIN_HIPOTESE=3` e
`MIN_EVIDENCIA=8` showdowns **por contexto** por vilão; hoje há **0** showdown real.

### Gaps a fechar antes de validar
1. **[ETAPA VIVA]** Capturar showdowns reais com o observer atual (11 chaves), por plataforma.
   Apagar/ignorar o fixture `9000001` para não poluir a agregação.
2. **Cabeamento `seat→uid` vivo** (Fonte C): resolver os placeholders (`1000`) para que a
   identidade do vilão case com `exploit_db` — pré-requisito para ligar HUD e observação ao mesmo jogador.
3. **Carimbar plataforma/posição/sizing** (`room`, `position`, `actions`, `bb`, `ts`) na captura
   viva — sem isso o aggregator não segmenta por plataforma/posição/sizing.
4. **Meta mínima de volume** para um primeiro corte: ao menos alguns vilões com ≥3 showdowns num
   mesmo contexto (HIPÓTESE) e, idealmente, ≥8 (EVIDÊNCIA) para exercitar `proven`.

---

*Produção byte-idêntica: este levantamento adiciona apenas este `.md`; nenhum arquivo de
produção foi tocado. Nenhum dado foi gerado ou inventado.*

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
