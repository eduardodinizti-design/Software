# Roteiro da sessão monitorada — 17/12/2026

**Dono da sessão: Eduardo.** O Henrique nasce PAUSED/DRY; armar e abrir GUI é gesto do Eduardo
(Regras 3 e 4). Este doc é o roteiro — não autoriza arme nem lançamento por conta própria.
Autoridade de regras: `REGRAS_PROJETO.md`. Baseline da sessão: `fix/p0-1` @ `749561c`.

**Passo 0** (frame do lobby → homologação de produção do leitor F28) na abertura · depois três fases: **A** (DRY,
2 mesas — fecha o degrau 1 do F8) · **B** (medição armada, 1 mesa, Eduardo presente, **flip ligado**) · **C**
(fechamento + relatórios). Antes ou depois do B, 2 min: conferir o replay NVT no cockpit.

---

## 0. Pré-condições (uma vez, antes de tudo)

- [ ] **Exe/baseline validado** pelo caminho canônico (Regra 5); nada de build sobrescrevendo exe no lugar.
- [ ] **Zero órfão**: nenhum `python.exe`/`Henrique.exe` de sessão anterior. Só encerrar processo provado
      meu pela CommandLine (Regra 1/7); o que não lancei, não mato.
- [ ] **Agente PAUSED/DRY** confirmado (`GET /api/agent`) — nasce assim; não armado.
- [ ] Hook de rede READ-ONLY subindo; `hero_uid` resolvido; OCR não-bloqueante.
- [ ] Instrumentação read-only de pé: `decisoes.jsonl`, `logs/shadow/`, `logs/screens`.
- [ ] **Grade do dia importada da API** (pokerbyte) no cockpit **antes da Fase B** — **pré-condição nova**: sem
      ela o casamento do registro de bust **não tem nome real** (F20-P2 fica sem teste vivo; cai pro sintético).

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

## PASSO 0 — FRAME DO LOBBY (homologação de PRODUÇÃO do leitor F28)

**Na abertura, antes da Fase A.** O Eduardo abre o lobby na aba **"Disponíveis"**, com a **grade cheia visível**,
e deixa a **tela parada ~10s**. Nesse intervalo:
- **Captura (só observação — nenhum clique do agente):** 1 frame limpo da grade cheia.
- **Leitor F28 roda sobre a grade cheia** → **homologação de PRODUÇÃO**: acertos **por campo** (nome, buy-in,
  horário, contagem de inscritos…) **contra o que está visível** na tela. É o frame desobstruído que faltava
  pra homologar (ver memória F28).

**Portão:** homologou (acertos por campo batem o visível) → **passos 2/3 do P1 ficam APTOS a abrir**. O **clique
de registro segue POR TORNEIO, na palavra do Eduardo** — nada registra em lote, nada por minha iniciativa
(Regras 2/4).

**Entregável (vai pro laudo da Fase C):** **veredito do leitor F28** — acertos/erros por campo sobre o frame real.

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

**Ponto da fase (o número que falta):** **`read_present > 0` nas sombras.** É o **flip** ("Explorar vilões") que
faz os reads chegarem — e é o read que o **OF-1 precisa pra morder**. Sem flip, o OF-1 concorda **por construção**
(a 1ª amostra viva de 17/12 teve `read_present=0` → 0/24, concordância trivial, não teste do pacote). Deliverables
da fase: **`read_present > 0`** + **anexo do raise** + **2–3 vilões taggeados** pelo Eduardo. **F11 fica off.**
**Paradas: só as três de sempre** (lista abaixo).

**O que medir / observar:**
- **Reads chegando:** vilão com ≥30 mãos na base é explorado; cobertura acumulada p/ a Fase C.
- **Sombra OF-1:** cada spot pós-flop de bluff-catch loga `decisao_real × decisao_of1` + divergência em
  `logs/shadow/of1_shadow.jsonl` (hoje a 1ª vez que roda ao vivo — popula o log que o F21 apontou vazio).
- **Sombra de tag:** `logs/shadow/tag_preflop_shadow.jsonl`. **Se o Eduardo taggear 2–3 vilões na mesa**, a
  divergência de tag sai do **sintético** (prova do F19) pro **real** — as marcações nascem quando ele taggear.
- **Anexo numérico do raise:** o clique de raise carrega `size_bb` + autoridade `POSTFLOP_FRACTION`
  (`suprema_agente.py:458-479`) no `decisoes.jsonl` (chave `frame`=game_counter) → **decidido × aplicado em bb**,
  conferível por mão.

**Condições de parada da Fase B — AS TRÊS DE SEMPRE (+ invariantes permanentes):**
- **(1) Clique fora da vez** do Henrique (turn-gate violado) → parar.
- **(2) `execution_allowed=False`** sendo ignorado (clique onde não devia) → parar.
- **(3) Think pós-flop < 3s** (piso pós-flop ≥3s; **river ≥5s**, até no fold) → parar.
- _Invariantes permanentes (valem sempre, não são "a quarta parada"):_ estado cruzado/traceback na percepção; ou sinal do Eduardo.
- **Screenshot NÃO é parada** (correção 15/12). O Henrique **nunca** é derrubado por minha iniciativa —
  parar é gesto do Eduardo (janela / Ctrl+Alt+D); sob ordem dele eu executo no processo nomeado.

---

## FASE C — fechamento + relatórios

Saem os insumos (todos display/relatório — nada arma):

1. **Relatório de cobertura dos reads** — `villain_coverage_report.report()` (F15): modo de boot + transições
   (records `kind='mode_banner'`), quantos vilões/spots tiveram read presente. Fonte: o JSONL de cobertura
   (`NVT_VILLAIN_STATS_LOG`).
2. **Divergências das sombras — com `n` DECLARADO por família** (é a **1ª amostra viva**, não a medição da
   Fase B offline/corpus; amostra pequena declara-se como tal):
   - **OF-1** (`logs/shadow/of1_shadow.jsonl`): taxa fold→call da sessão real × a decisão viva → insumo do
     **pacote §7 do OF-1**. Declarar `read_present` (sem read, a concordância é trivial, não teste).
   - **Tag pré-flop** (`logs/shadow/tag_preflop_shadow.jsonl`): marcações reais (se houve tag) × fallback;
     declarar quantos spots tinham tag.
   - **Cbets** (se a F23 mergear a tempo): `logs/shadow/cbet_shadow.jsonl` → insumo dos **pacotes §7 de
     cbet-IP/cbet-OOP**. Referência viva do IP = **teoria** (`div_theory_vs_live`); lado **solver** só mede
     em BTN-vs-BB ~25bb (lacuna conhecida de captura, §6.1 do pacote IP).
3. **Anexo numérico do raise:** decidido × aplicado em bb, extraído do `decisoes.jsonl` da sessão.
4. **Laudo do degrau 1 (Fase A):** F-1a..F-1e por critério (modelo do F8) — o entregável que fecha o degrau.
5. **Veredito do leitor F28 (Passo 0):** acertos/erros por campo sobre o frame real da grade cheia — é a
   homologação de produção que destrava os passos 2/3 do P1.
6. **Registro de bust com NOME REAL — teste vivo da F20-P2:** **SE** houver bust **E** a grade do dia tiver sido
   importada da API, o casamento torneio jogado × grade real deve gravar **nome/id/buy-in REAIS** (não
   sintético). Sem bust, ou sem grade importada, **declarar como não-exercitado** (não inventar registro).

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
