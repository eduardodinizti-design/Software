# BLUEPRINT TÉCNICO — HENRIQUE AI 1.0
## Arquitetura de Inteligência Estratégica, Observação e Decisão (baseado no REPOSITÓRIO REAL)
**Projeto:** Henrique AI · **Time:** NVT Poker · **Versão:** 1.0 · **Data:** 04/12/2026
**Natureza:** entrega da **Fase 0** (auditoria + blueprint técnico). Baseado em inspeção real do código, do banco e das integrações — não em conceito.

> **Prioridade do Eduardo (sócio), verbatim:** *"primeiro garantir que Henrique enxergue e registre corretamente tudo o que acontece na mesa; depois transformar essas observações em conhecimento sobre cada adversário; e finalmente usar esse conhecimento para modificar suas decisões."*
> Este blueprint **absorve** a `ESPECIFICACAO_TECNICA_V1` (vira a camada estratégica do Módulo 7) e se apoia na [Auditoria completa](AUDITORIA_HENRIQUE_POSFLOP_2026-12-04.md).

---

## 0. COMO ESTE BLUEPRINT FOI FEITO (evidência, não achismo)
- **Auditoria de código** (4 frentes, reproduzida com `python -I`): agressão, avaliação de mão, defesa, pré-flop.
- **Inspeção de banco e integrações** (04/12): localização e contagem do histórico real.
- **Achados-chave que mudaram o plano:**
  1. **31.740 mãos reais** em `C:\Hand2Note4Hh` (formato PokerStars, TODOS os jogadores, IDs estáveis): 249 sessões PPPoker · 74 Xpoker · 33 Suprema · 2 KKPoker.
  2. O **NvtTracker (NvtVoz)** (`C:\Users\tacao\NvtVoz\nvttracker` + bundle `NvtTracker`) **já ingere** esses .txt → Postgres/Supabase, com motor de stats **homologado 8/9 vs H2N** (16 stats), HUD por jogador e replayer. ⇒ **Módulos 4/5/6 em grande parte JÁ EXISTEM** — desconectados do cérebro vivo.
  3. O store estruturado interno do Henrique (`logs/maos/maos.jsonl`) está quase vazio (2 mãos) — a inteligência de adversário **não** deve nascer dele, e sim do corpus H2N + NvtTracker.
  4. **Não há LLM no caminho de decisão ao vivo hoje** — o cérebro é Python determinístico local (ms).

---

## 1. (A) DIAGNÓSTICO DA ARQUITETURA ATUAL

### 1.1 O que JÁ EXISTE e FUNCIONA (reutilizar — não reconstruir)
| Capacidade | Onde | Estado |
|---|---|---|
| **Cérebro de decisão determinístico** | `preflop_advisor.py`, `postflop_advisor.py` + `postflop_*` (eval, texture, cbet_bb, sizing, turn_barrel, river, antispew) | Maduro; é o Strategic/EV/Validator embrionário |
| **Captura READ-ONLY por plataforma** | Suprema net-hook (SSL_read), PPPoker IL2CPP (Frida), XPoker (WSARecv) | Funcional; passiva (sem input de jogada) |
| **Estado unificado** | `protobuf_state.py`, `suprema_state.py`, `xpoker_state.py` → `advise_postflop` | Funcional (Módulo 1 parcial) |
| **Emissão H2N .txt** (PokerStars) | `hand_accumulator`→`hand_history_emit`→`hand_text_sink` | Suprema + PPPoker gravam .txt completo |
| **CORPUS de campo: 31.740 mãos** | `C:\Hand2Note4Hh\{PPPoker,SupremaPoker,Xpoker,KKPoker}` | Disponível; ações de todos os jogadores |
| **Motor de stats de população/jogador** | **NvtTracker/NvtVoz** (Postgres/Supabase) | Homologado 8/9 vs H2N; 16 stats; por posição; HUD; replayer |
| **MDA no repo** | `henrique_stats.py` (parse H2N, agrega), `hand_db.py` (by_opponent/by_line/leaks/exploit_targets) | Funcional; hoje lê só os exports do hero |
| **Stats de vilão ao vivo** | `villain_stats` + `hud_exploit.py` (delta limitado ±0,07) | Em **SHADOW** por default |
| **Contexto de torneio** | `icm_rp.py`, `advise_call_off`, risk premium, bounty | Funcional (Módulo 2 parcial) |

### 1.2 O que está QUEBRADO (P0 — da auditoria)
- **Dois pares fantasma:** underpair em board pareado vira `two_pair` forte → raise/check-raise. `postflop_eval.py:241` + furo `:312`.
- **Thresholds anti-overbet mortos:** 0,55/0,63 > teto 0,50 → top pair paga overbet 10x. `postflop_advisor.py:86,90`.
- **Fallback pré-flop cego a ação e a modo** (o desastre do TT): flata 3bet-cold OOP + paga shove sem equity; PKO=vanilla. `preflop_advisor.py:1110-1153`.

### 1.3 O que está DESCONECTADO (o coração do projeto)
- **O conhecimento de campo (31.740 mãos + NvtTracker) NÃO chega ao cérebro vivo.** `villain_range` nunca é passado → `equity=None` → **equity buckets mortos** (`postflop_texture.py:24-31`).
- **villain_stats em shadow** → o motor decide quase sempre no ramo "sem read".
- **Perfil de adversário em tempo real** existe como stats no NvtTracker, mas **não servido** ao motor com baixa latência.
- **NvtTracker e Henrique são dois mundos** (produtos separados). A ponte é o trabalho central.

---

## 2. (B) OS 9 MÓDULOS MAPEADOS AO CÓDIGO REAL

| # | Módulo | Já existe (reutilizar) | A construir | Arquivos-âncora |
|---|---|---|---|---|
| 1 | **State Intelligence** | estado unificado + captura 3 plataformas | validação de estado explícita (Validator de entrada); número de jogadores ativos robusto | `*_state.py`, hooks de captura |
| 2 | **Tournament Intelligence** | ICM/risk premium/bounty/call-off | expor contexto ao fallback pré-flop (P0.4) | `icm_rp.py`, `preflop_advisor.py` |
| 3 | **Range Intelligence** | ranges pré-flop LOCK (`nvt-ranges-validados/deep`); `nuts_holder`/textura | **`villain_range` ao vivo** (de posição+ação+perfil) → reviver equity buckets; range adv/nut adv como decisão | `postflop_texture.py`, packs de range |
| 4 | **Opponent Intelligence** | NvtTracker captura ações de TODOS; IDs estáveis; 16 stats | **wiring ao vivo + perfis servidos com baixa latência**; classificação probabilística c/ confiança | NvtVoz `stats/*`, `villain_stats`, `hud_exploit.py` |
| 5 | **Population Intelligence** | NvtTracker agrega população; `henrique_stats.aggregate_h2n` | consultas por sizing/textura/rua **com amostra+confiança+suavização**; apontar corpus `C:\Hand2Note4Hh` | `henrique_stats.py`, NvtVoz `stats/by_position` |
| 6 | **Player Intelligence** | base histórica NvtTracker (Postgres/Supabase) por uid | reconhecer jogador entre torneios; individual > população quando confiável | NvtVoz DB, `hand_db.by_opponent` |
| 7 | **Strategic Engine** | todo o `postflop_*` + `preflop_*` (a Espec V1) | tornar **adaptativo ao perfil**; c-bet por frequência; float; raise semiblefe; OOP; multiway | `ESPECIFICACAO_TECNICA_V1` |
| 8 | **EV Decision Engine** | pot odds/equity/implied/call-off; `preflop_equity` | **comparar alternativas** (fold/check/call/bet/raise×sizes) por EV, não cascata | `postflop_advisor`, `preflop_equity.py` |
| 9 | **Decision Validator** | caveats + anti-spew + turn-gate | porteiro formal: 5 perguntas + objetivo + legalidade + coerência + fallback seguro | `postflop_advisor` (saída) |

**Dependências:** 1→(2,3) · (3,4,5,6)→7 · 7→8 · 8→9. Opponent/Population/Player (4/5/6) são a **fundação de dados**; Strategic/EV (7/8) são os **consumidores**.

---

## 3. (F) ARQUITETURA TÉCNICA INTEGRADA + 2 ÂNCORAS INEGOCIÁVEIS

O blueprint oficial pede arquitetura **híbrida** e já afirma: *"Não queremos colocar toda a matemática dentro de um LLM"* e *"O LLM não deve inventar estatísticas, ranges, equidades ou cálculos"*. Fixamos isso como engenharia:

- **ÂNCORA 1 — Motor VIVO 100% determinístico e local.** A decisão no clique (turn-gated, multi-mesa) roda em ms, em Python determinístico, **sem nenhuma chamada externa/LLM**. Reproduzível no dump (LEI teste auto-captura). Se a rede cair no meio da FT, o Henrique decide igual.
- **ÂNCORA 2 — LLM/IA só OFFLINE/ASSÍNCRONO.** A camada de IA ajuda a **construir** ranges, minerar o corpus, escrever/validar a estratégia e gerar casos de teste — **fora** do laço de decisão. Nunca inventa número; consome resultados estruturados dos motores determinísticos.

**Fluxo vivo (baixa latência):**
1. Captura (hook) → 2. Estado (State) → 3. **Perfil do(s) vilão(s) lido de CACHE** (pré-computado, atualizado entre mãos) → 4. Range estimado (Range Int.) → 5. Contexto torneio → 6. Strategic → 7. **EV compara alternativas** → 8. Validator → 9. Clique.
**Fluxo de conhecimento (assíncrono):** captura → .txt H2N → NvtTracker ingere → stats/ perfis no DB → **snapshot de perfil por uid** servido ao motor (arquivo/cache local), atualizado por mão **sem** análise pesada no clique.

---

## 4. (G) ESTRUTURA DE DADOS NECESSÁRIA
Reutiliza o esquema do NvtTracker (Postgres/Supabase) + corpus H2N. Separação obrigatória (auditável):
1. **Observado** (mãos/ações brutas) — .txt H2N + dumps.
2. **Calculado** (estatísticas) — motor NvtVoz (homologado).
3. **Hipótese** (tendências comportamentais) — camada nova, com confiança.
4. **Classificação** (recreativo/reg/station/…/NVT/possível-bot) — probabilística, com amostra+evidência.
5. **Decisão produzida** — log auditável (já temos `logs/shadow/decisoes.jsonl`).
**Snapshot de perfil por uid** (o que o motor vivo lê): `{uid, sala, n_maos, vpip, pfr, 3bet, f3b, cbet_flop/turn/river, fold_to_cbet, raise_vs_cbet, checkraise, wtsd, por_posição, por_sizing, classe, confiança, atualizado_em}`. Exemplo de explicabilidade exigido: *"station: 78% de call vs aposta no flop em 41 oportunidades"*.

---

## 5. (H) FLUXO DE CAPTURA E ATUALIZAÇÃO EM TEMPO REAL
**Só métodos permitidos / passivos** (AGENTS.md: capturar/ler é passivo, sem input de jogada).
| Plataforma | Canal (real) | Mãos no corpus | Observação de TODOS os jogadores |
|---|---|---|---|
| Suprema | net-hook SSL_read (builder+watcher) | 33 sessões | sim (9 assentos) |
| PPPoker | Frida IL2CPP (read-only) | 249 sessões | sim (via handlers Pb.*) |
| XPoker | WSARecv (socket do exe) | 74 sessões | parcial (assento do hero é a lacuna nº1) |
| KKPoker | CDP (planejado) | 2 sessões | a avaliar |
- **Identificação de jogador:** uid numérico estável (visto no .txt). Base para perfil entre torneios.
- **Latência:** perfis atualizados **entre mãos** (assíncrono) e lidos de cache no clique. Nunca ingestão/consulta pesada no laço vivo.
- **Robustez:** reconexão de hook sem crash; `aggressor=None` não pode colapsar o motor (leak L5 da auditoria).

---

## 6. (I) ESTRATÉGIA DE INTEGRAÇÃO ENTRE MÓDULOS — A PONTE
O trabalho central não é reescrever: é **ligar o NvtTracker (conhecimento) ao cérebro (decisão)**.
1. **Produtor de perfil** (assíncrono): serviço/processo que lê o DB do NvtTracker (ou o corpus H2N para priors) e escreve `logs/perfis/<sala>_<uid>.json` + um snapshot populacional por bucket.
2. **Consumidor no motor** (vivo): `*_state.py` injeta `villain_range`/`villain_stats`/`population` no `advise_*` a partir dos snapshots → reviva equity buckets e o `hud_exploit` (bounded).
3. **Prioridade individual > população** quando a amostra individual for confiável; senão população; senão teoria (ranges LOCK).
4. **Contrato estável** entre produtor e consumidor (schema do snapshot), para NvtTracker e Henrique evoluírem independentes.

---

## 7. (J) PLANO DE FASES — NA ORDEM DO EDUARDO (ver → perfilar → decidir)
Mapeado às fases do blueprint oficial. Cada fase só fecha com testes + evidência (LEI não-concluir-sem-validação).

### FASE 0 — ESTE BLUEPRINT ✅ (entregue)

### FASE 1 — CONFIABILIDADE DO ESTADO E DO MOTOR · **P0 · IMEDIATA**
*"O motor precisa de base matemática confiável antes da expansão."* (os dois sócios concordam)
- Corrigir **P0.1** dois pares fantasma · **P0.2** thresholds overbet · **P0.3/P0.4** fallback pré-flop + PKO≠vanilla · validar **P0.5** piso de preço barato (223 verdes, confirmar em produção) · **P0.6** regressão total.
- *Critério:* nenhuma mão fraca promovida a forte; nenhuma decisão ignora a estrutura da ação; suíte verde.

### FASE 2 — OBSERVAÇÃO E PERFILAMENTO *(prioridade nº1 do Eduardo: "ver e registrar")*
- Garantir captura das ações de **todos** os jogadores nas 3 salas vivas; identificação por uid; **produtor de perfil** (NvtTracker + corpus H2N como prior) escrevendo snapshots; classificação probabilística com confiança+amostra (suavização: 80% em 5 ≠ 80% em 500).
- *Reusa:* NvtTracker stats homologado, `henrique_stats`, `hand_db`. *Constrói:* o produtor de snapshot + classificador.
- *Critério:* para um uid com amostra, o snapshot traz stats corretos com confiança; explicável ("station: 78% call flop / 41 opps").

### FASE 3 — RANGE + POPULATION INTELLIGENCE *(prioridade nº2: "virar conhecimento")*
- `villain_range` ao vivo (de posição+ação+perfil); **reviver equity buckets**; range advantage → frequência; nut advantage → tamanho; individual vs população; distinguir HU×multiway.
- *Critério:* o motor dá avaliação **diferente** ao mudar posição/range/textura/nº de jogadores/perfil.

### FASE 4 — STRATEGIC ENGINE ADAPTATIVO *(prioridade nº3: "modificar decisões")*
- Integrar perfil às decisões (c-bet 85% → mais raise de blefe/float; c-bet 35% → mais crédito à aposta; station → menos blefe, mais valor). c-bet por frequência; float IP; raise semiblefe; OOP estruturado; multiway. **Sizes no slider; frequências `[A CALIBRAR → solver/GTOWizard]`.**
- *Critério:* mesmo spot, decisão diferente conforme o adversário — **sem** aumentar agressão indiscriminadamente.

### FASE 5 — EV E INTELIGÊNCIA DE TORNEIO
- EV Decision Engine comparando ações×sizings (chip-EV/ICM/bounty/risk premium); planos condicionais de rua.

### FASE 6 — AGENTE INTEGRADO + EVOLUÇÃO
- Ciclo contínuo observar→interpretar→atualizar→decidir; relatórios de desempenho/auditoria; controle de versão de estratégia.

---

## 8. (K) RISCOS TÉCNICOS E REGRESSÕES
- **Regressão no cérebro vivo** ao mexer no eval/advisor (P0) → cada mudança com teste + reprodução no dump; suíte travada.
- **Latência** se o perfil for consultado no clique → obrigatório cache/snapshot assíncrono (Âncora 1).
- **Amostra pequena** virar "verdade" → suavização + confiança + nunca inventar frequência (LEI referência=autoridade).
- **Qualidade do corpus** (mãos de captura parcial com net ruim) → filtrar/quarentena (o parser estrito do NvtTracker já faz Σnet+rake≈0).
- **villain_range errado** piorar decisão → começar conservador; individual só domina com confiança; fallback para teoria.
- **XPoker assento do hero** (lacuna nº1) → abstém até resolver (não chutar).
- **Integridade** → anti-colisão NVT e só métodos permitidos (ver §10).

## 9. (L) CRITÉRIOS OBJETIVOS DE CONCLUSÃO + COMO MEDIR
**Concluído quando**, em mãos reais do corpus: leitura de mesa correta; jogadores identificados; stats batendo com NvtTracker/H2N; ranges coerentes; decisões adaptando ao adversário; EV estimado; latência dentro do turn; regressão verde.
**Painel (qualidade, não volume):** C-bet accuracy · Missed value · Missed aggression · Float/Raise opportunities · Barrel/Bluff/Bluff-catch accuracy · Overfold/Overcall freq · Sizing accuracy · Multiway accuracy · **Latência** · **Taxa de falhas**. **Erro técnico ≠ resultado** (mão certa que perdeu não é erro).

## 10. INTEGRIDADE (inegociável)
- **Anti-colisão NVT:** detectar jogador do time na mesa → **sinalizar e evitar conflito**, **sem** coordenação, troca de info privada ou cartas (já temos `duo_partner`/`duo_avoid`; a LEI recusa "melhor mão joga"). Prevenir colisão, não coordenar.
- **Possível bot:** gerar indício+confiança, **nunca** rótulo definitivo por poucas mãos.
- **Captura só por métodos permitidos e passivos.** LLM nunca inventa número.

## 11. PRÓXIMO INCREMENTO (aguarda tua aprovação)
Conforme o blueprint ("depois da aprovação, implementação incremental com código+testes+evidência a cada etapa") e a ordem do sócio, o passo 1 é a **Fase 1 (confiabilidade/P0)** — correções objetivas que **não** inventam frequência — começando por **P0.1 (dois pares fantasma)** e **P0.2 (overbet)**, com testes e reprodução no dump, **sem armar nem deployar sem ordem**.

---
*Blueprint técnico único e consolidado. Supera a Especificação V1 (absorvida no Módulo 7). Orienta a implementação incremental do Henrique AI 1.0.*
