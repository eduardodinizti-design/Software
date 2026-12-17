# Roteiro da sessão monitorada — 17/12/2026

**Dono da sessão: Eduardo.** O Henrique nasce PAUSED/DRY; armar e abrir GUI é gesto do Eduardo
(Regras 3 e 4). Este doc é o roteiro — não autoriza arme nem lançamento por conta própria.
Autoridade de regras: `REGRAS_PROJETO.md`. Baseline da sessão: `fix/p0-1` @ `749561c`.

Três fases: **A** (DRY, 2 mesas — fecha o degrau 1 do F8) · **B** (medição armada, 1 mesa, Eduardo
presente) · **C** (fechamento + relatórios). Antes ou depois do B, 2 min: conferir o replay NVT no cockpit.

---

## 0. Pré-condições (uma vez, antes de tudo)

- [ ] **Exe/baseline validado** pelo caminho canônico (Regra 5); nada de build sobrescrevendo exe no lugar.
- [ ] **Zero órfão**: nenhum `python.exe`/`Henrique.exe` de sessão anterior. Só encerrar processo provado
      meu pela CommandLine (Regra 1/7); o que não lancei, não mato.
- [ ] **Agente PAUSED/DRY** confirmado (`GET /api/agent`) — nasce assim; não armado.
- [ ] Hook de rede READ-ONLY subindo; `hero_uid` resolvido; OCR não-bloqueante.
- [ ] Instrumentação read-only de pé: `decisoes.jsonl`, `logs/shadow/`, `logs/screens`.

### Flags de lançamento (o que define o modo de cada sombra)

| Flag / gesto | Onde | Valor p/ a sessão | Efeito |
|---|---|---|---|
| **"Explorar vilões (stats ARMADOS)"** (checkbox) | `iniciar_henrique.py:717` → seta `NVT_VILLAIN_STATS` (`:433`/`:748`) | **MARCADO** = `armed` (gesto do Eduardo) | liga o consumo de reads de vilão (só vilão com ≥30 mãos na base). Banner de modo no boot (`villain_stats_shadow.emit_mode_banner`, F15) |
| `NVT_OF1_SHADOW` | `of1_shadow_live.py:44` | **default LIGADO** (não setar) | sombra OF-1 (F18) grava divergência fold→call em `logs/shadow/of1_shadow.jsonl`. O switch é só p/ DESLIGAR |
| `NVT_TAG_PREFLOP` | `tag_preflop_shadow.py:61` | **default `shadow`** (não setar) | hook de tag pré-flop (F19) anexa e loga em `logs/shadow/tag_preflop_shadow.jsonl`, **sem mutar** a decisão |

> **Importante:** "Explorar vilões" é o ÚNICO flip da sessão, e é gesto do Eduardo. OF-1 e tag seguem em
> **sombra pura** (medem, não mudam a decisão). O portão de tags (F11) segue **não-chamado / default-off** —
> esta sessão **não** liga `NVT_TAG_GATE`.

---

## FASE A — DRY, 2 mesas (fecha o degrau 1 do F8)

Segue o roteiro `F8_PREP_ROTEIRO_DEGRAU1_2MESAS_DRY_2026-12-16.md`. Resumo operacional:

**O que o Eduardo abre:** cliente Suprema + **2 torneios lado a lado** (+ Lobby numa coluna p/ o teste
anti-Lobby); sobe o cockpit e clica **"Iniciar" (start = DRY)** — nunca "Iniciar armado!".

**O que se observa (sem nenhum clique do agente — é DRY):**
- `_n_rooms` estável em **2** por ≥30s (colapso por torneio).
- Ordem **L→R** (coluna 0 = mesa da esquerda), conferida pelos olhos do Eduardo.
- `col=mNone` aceitável em DRY se a banda de feltro resolver; **anti-conflation** (abstém se >1 coluna pede
  ação); **anti-Lobby** (2 bandas de feltro; Lobby = gap).
- Leitura cruzada das 2 salas **sem misturar estado**; zero traceback.

**Parada da Fase A:** qualquer clique do agente (é DRY), estado cruzado entre mesas, traceback que derruba a
percepção, churn do guardião quebrando os ≥30s, ou sinal do Eduardo. **Screenshot NÃO é parada** (correção 15/12).

**Fecha o degrau 1:** F-1a..F-1e todos passados e registrados (n_rooms=2 ≥30s; binder {0,1} ou mNone+banda sem
clique; L→R confirmado; 2 bandas com Lobby; zero traceback). Entregável = laudo curto por critério.

---

## FASE B — medição armada, 1 mesa, Eduardo presente

O padrão da sessão de hoje: **1 mesa**, agente **armado** pelo Eduardo, ele **presente** o tempo todo.

**Setup:** 1 torneio; checkbox **"Explorar vilões" MARCADO** (flip provado ao vivo — banner no boot confirma
`NVT_VILLAIN_STATS=armed`); OF-1 (F18) e tag (F19) em sombra medindo a divergência da sessão real.

**O que medir / observar:**
- **Reads chegando:** vilão com ≥30 mãos na base é explorado; cobertura acumulada p/ a Fase C.
- **Sombra OF-1:** cada spot pós-flop de bluff-catch loga `decisao_real × decisao_of1` + divergência em
  `logs/shadow/of1_shadow.jsonl` (hoje a 1ª vez que roda ao vivo — popula o log que o F21 apontou vazio).
- **Sombra de tag:** `logs/shadow/tag_preflop_shadow.jsonl`. **Se o Eduardo taggear 2–3 vilões na mesa**, a
  divergência de tag sai do **sintético** (prova do F19) pro **real** — as marcações nascem quando ele taggear.
- **Anexo numérico do raise:** o clique de raise carrega `size_bb` + autoridade `POSTFLOP_FRACTION`
  (`suprema_agente.py:458-479`) no `decisoes.jsonl` (chave `frame`=game_counter) → **decidido × aplicado em bb**,
  conferível por mão.

**Condições de parada da Fase B (de sempre):**
- **Clique fora da vez** do Henrique (turn-gate violado) → parar.
- **`execution_allowed=False`** sendo ignorado (clique onde não devia) → parar.
- **Think pós-flop < 3s** (piso pós-flop ≥3s; **river ≥5s**, até no fold) → parar.
- Estado cruzado/traceback na percepção; ou sinal do Eduardo.
- **Screenshot NÃO é parada** (correção 15/12). O Henrique **nunca** é derrubado por minha iniciativa —
  parar é gesto do Eduardo (janela / Ctrl+Alt+D); sob ordem dele eu executo no processo nomeado.

---

## FASE C — fechamento + relatórios

Saem três insumos (todos display/relatório — nada arma):

1. **Relatório de cobertura dos reads** — `villain_coverage_report.report()` (F15): modo de boot + transições
   (records `kind='mode_banner'`), quantos vilões/spots tiveram read presente. Fonte: o JSONL de cobertura
   (`NVT_VILLAIN_STATS_LOG`).
2. **Divergências das sombras:**
   - **OF-1** (`logs/shadow/of1_shadow.jsonl`): taxa fold→call da sessão real × a decisão viva → insumo do
     **pacote §7 do OF-1**.
   - **Tag pré-flop** (`logs/shadow/tag_preflop_shadow.jsonl`): marcações reais (se houve tag) × fallback.
   - **Cbets** (se a F23 mergear a tempo): `logs/shadow/cbet_shadow.jsonl` → insumo dos **pacotes §7 de
     cbet-IP/cbet-OOP**.
3. **Anexo numérico do raise:** decidido × aplicado em bb, extraído do `decisoes.jsonl` da sessão.

**2 minutos (antes ou depois):** conferir o **replay NVT no cockpit** (🎬) — a junção exata por `game_counter`
(F17) deve mostrar `matched=1a1` na maioria; parcialidades (`associacao_provavel`, cartas n/d, rota pós-flop
ausente) sinalizadas. Display-only.

**Onde ficam:** os logs de sombra em `logs/shadow/`; o relatório de cobertura é impresso no fechamento do
agente (F15) e no JSONL de cobertura; o laudo do degrau 1 (Fase A) e o anexo do raise (Fase B) ficam no doc de
fechamento da sessão.

---

## Pendências que NÃO entram nesta sessão (registro)
- **F11 portão de tags:** construído e inerte; `NVT_TAG_GATE` **fica off**. Flip é outro gesto, depois.
- **F23 cbets §7:** se mergear antes da sessão, mede junto na Fase B; senão, fica p/ a próxima.
- **F25 (sombra ICM/PKO nó 1.A):** na fila, abre depois da F23; 1º entregável = contar `N_calloff_pos` + KOs
  pós-flop do corpus real + calibrar `BOUNTY_CHIP_SCALE` das capturas (nunca chutado).
- **F20 Passo 2 (registro/painel de Torneios):** autorizada, mas **segurada** até depois da sessão (foco).
