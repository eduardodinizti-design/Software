# NOTA DE RESOLUÇÃO — P-4 Cockpit: cartão de PRONTIDÃO honesto

**Data:** 2026-12-06 · **Branch:** `next/op-p4-prontidao-card` · **Base:** `6abf882` · **Worktree:** `C:/NVT_NEXT/wt-p4`
**Natureza:** SÓ DOCS. Produção (`painel_cockpit.py` / `painel_cockpit.html`) **byte-idêntica** vs `6abf882`. O `.patch` NÃO foi aplicado ao branch (implementação = ordem separada, pré-autorizada pós-Camille / F-10).

## O que foi feito
- Lidos `painel_cockpit.py`/`.html` e o que o **O-4** já expõe (cartão do agente honesto: `_agent()` com `platform`/`current_tournament`/`next_tournament`/`ultima_acao`/`health`, sem `saude` inventada) e o **N4** grind-gate aplicado em `6abf882` (`grade_runner._grind_should_stop`).
- Desenhado um **cartão de PRONTIDÃO** honesto (6 sinais + veredito agregado), 100% sobre fontes REAIS que o cockpit já expõe; sinal sem fonte = `unknown` ("—"), nunca `ok`.
- Correção capturada em `DIFF_P4_CARTAO_PRONTIDAO_2026-12-06.patch` (byte-exato vs `6abf882`), SEM aplicá-la ao branch. SPEC completa em `SPEC_P4_CARTAO_PRONTIDAO_2026-12-06.md`.

## Sinais do cartão → fonte (resumo)
- **S1 Grade do dia** → `_grade_payload(today)` (grade_store / `/api/grade`). ok=≥1 torneio; warn=só janela; bad=vazia; unknown=store ausente.
- **S2 Agentes vivos** → frescor dos estados (`_agent().platform`/`conexao`/`paused`). ok=estado fresco; warn=pausa; bad=obsoleto >90s; unknown=sem estado.
- **S3 Percepção** → componentes de `_agent().health` (Captura/Leitura/Conexão). ok=todos True; warn=parcial; bad=algum False; unknown=só None.
- **S4 Gate de grind (N4)** → **sem fonte persistente** ⇒ **sempre `unknown`** (pendência de dado; runner só loga, não publica estado).
- **S5 Stop-loss** → `day_presets.json` (campo ausente) + FATO do memo N4 (feed de PnL inexistente ⇒ INERTE) ⇒ **sempre `warn`** (rede prevista, não armada), nunca `ok`.
- **S6 Presets do dia** → `_read_day_presets()` (`/api/day`). ok=plataformas+orçamento; bad=em branco (BLOQUEADO).
- **Veredito:** qualquer `bad`→NÃO PRONTO; senão `unknown`→NÃO CONFIRMADO; senão `warn`→PRONTO COM RESSALVAS; tudo `ok`→PRONTO.

## O que PAROU / é PENDÊNCIA (não inventado)
- **S4 (gate N4):** não há arquivo/flag do gate — fica `unknown`. Pendência P-D1: runner gravar `logs/grind_gate.json {stopped, reason, ts}`.
- **S5 (stop-loss):** feed de PnL do dia não existe (memo N4) e não há `stop_loss_bb` nos presets — fica `warn` INERTE. Pendências P-D2.
- **P-D3 (herdada do O-4):** `_agent().status` não liga ONLINE para sessão só-Suprema; S2 contorna via `platform`, mas o `status` global mantém a limitação.
- Por S4(`unknown`)+S5(`warn`), o veredito **nunca** atinge "PRONTO" verde hoje — **honesto e intencional** (sem prova, não afirma prontidão).

## [DECISÃO DO EDUARDO] (ver SPEC §6)
1. Limiar de "grade pronta" (S1). 2. Quais sinais são DUROS vs informativos e se `unknown` bloqueia o verde (em especial S4/S5). 3. Stop-loss: ausência bloqueia? configurar pelo cockpit? 4. Campos de preset obrigatórios (S6).

## Provas
- `git diff --stat 6abf882 -- painel_cockpit.py painel_cockpit.html` → **vazio** (byte-idêntico; working tree limpo após gerar o patch fora da árvore).
- `git apply --check DIFF_P4_CARTAO_PRONTIDAO_2026-12-06.patch` → **OK (plain)**.
- `git apply --check --cached …` → **OK (cached)**.
- Patch aplicado EM TEMP (apply→testa→`git checkout`): `py_compile painel_cockpit.py` → **OK**; `import painel_cockpit`, `_readiness()` e `build_data()` → **OK** (`readiness` presente em `build_data`).
- Smoke de `_readiness()` em dev limpo (sem grade/presets/estado): veredito `NÃO PRONTO`; sinais `grade=bad, agents=unknown, perception=unknown, grind_gate=unknown, stop_loss=warn, presets=bad` — reflete as fontes reais (nada verde sem prova).
- Após o smoke, `git checkout -- painel_cockpit.py painel_cockpit.html` → `git diff` **vazio** (produção restaurada byte-idêntica).

## Stable
Intocável. Sem merge. Trabalho confinado ao worktree `wt-p4` / branch `next/op-p4-prontidao-card`. Não toquei em outros worktrees.
