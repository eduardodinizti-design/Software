# LAUDO DE MEDIÇÃO ARMADA — Henrique / Suprema — 2026-12-16

**Autorização:** sessão de medição armada autorizada pelo Eduardo (11:29); despacho da Camille.
**Papel do Claude nesta sessão:** OBSERVAR E MEDIR (read-only). Não armou, não desarmou, não matou, não abriu GUI (regras 1, 3, 4).
**Instrumento:** `medir_sessao.py` (read-only tail/report); nenhuma escrita em processo ou flag.
**Encerramento:** a pedido do Eduardo ("pronto").

---

## 0. ERRATA (2026-12-16, pós-revisão de causa-raiz; rastro preservado)

> A versão original deste laudo (commit `c171a19`) continha **erros de medição** que corrigo abaixo. **Causa do erro:** a regex do `medir_sessao.py` lia `hero=(\S+)`, que quebra no espaço de `['5c', 'Tc']` → **nenhuma linha de decisão (`>>> ...`) casava** → todos os cliques caíam em rua `?`, o pós-flop era contado como **0** e os raises pós-flop eram lidos como raises pré-flop. Regex corrigida para `hero=(\[.*?\])` + `PLANO=(.*)$`.

**Correções (o que o laudo original errou → o que é verdade):**

1. **"Todas as 37 decisões pré-flop" / "0 cliques pós-flop" → FALSO.** Houve **14 cliques pós-flop** (FLOP 6, TURN 5, RIVER 3).
2. **"I1 (think pós-flop ≥3s) NÃO testado" → FALSO.** O piso **FOI exercido e PASSOU**: 14/14 cliques pós-flop com think ≥3.0s, **0 violações**. Buckets: FLOP 3.0/3.0/4.1 · TURN 3.0/3.6/4.4 · RIVER 3.0/3.0/3.0 (min/med/max). PRE n=22, 0.1/1.2/3.2.
3. **"2 raises em `spot=None`/`authority=None` (re-clique da mesma mão)" → RE-ENQUADRADO.** São **apostas pós-flop** da mão `T5c`@BB: `16:29:33` = **TURN** (`4c9hTs4d`, bet 1/2 pot), `16:29:43` = **RIVER** (`...7s`, bet 1/2 pot). **Ruas distintas, não re-clique.** O `authority=None`/`spot=None` é **lacuna de LOG** — o pós-flop é carve-out deliberado do portão de autoridade (`commit_authority.py:39`, rótulo `POSTFLOP_FRACTION`), não execução sem autoridade.
4. **Brecha de autoridade: NÃO houve.** Os 18 `authority=None` da sessão (inclusive 3 commits ≥2bb enfrentando aposta: calls de 8,17 / 20,42 / 127,95 bb) são **todos pós-flop** (carve-out). **Zero commit pré-flop sem autoridade.**
5. **Tamanho dos raises:** o size **é calculado e aparece no PLANO** do stdout (pré: `900.0 [3X]`, `800.0 [2X]`; pós: `400.0 [1/2 POT]`). A limitação real é que o `click_result` do `decisoes.jsonl` não persiste esse valor — endereçado no Passo B.

**O que o laudo original acertou e permanece:** subida sem auto-arme (§1); **A1 0 violações em 37** (§3); **0 abortos V3, 0 tracebacks, nenhuma condição de parada** (§7).

> As seções abaixo foram reescritas para refletir a verdade; o texto original vive no histórico git (commit `c171a19`).

---

## 1. Linha do tempo da subida (prova fechada)

| Evento | Horário (local) | Prova |
|---|---|---|
| Cockpit `painel_cockpit` nasceu **PAUSED/DRY** | 12:59:31 | PID 20100 — `pythonw iniciar_henrique.py --dashboard` (fonte B1, DRY) |
| **Armado pelo gesto do Eduardo** | ~13:00:14 | PID suprema_agente `--armed`; confirmado por ele ("eu já armei ele!") |

Não houve auto-arme: o cockpit subiu DRY e o arme foi gesto deliberado do Eduardo. Prova de subida fechada.

> Nota operacional (OBSERVAÇÃO NOMEADA — olhar à parte, não bloqueia nada): o `guardião` relançou o agente **33 vezes** na sessão (banners `>>> HENRIQUE RUNNING <<<`). É o **ciclo normal de relançamento** — linhas adjacentes são calibração (`calibrado=True`), limpeza de órfãos (`matei cópias órfãs`) e fim de ciclo (`[AG] fim. ações=N`). **Nenhum traceback adjacente, nenhum crash.** Churn alto (vários ciclos com `ações=0`) fica registrado para investigação posterior; não houve queda no meio de mão detectada. A medição foi feita na **última incarnação viva** (stdout) e sobre **todas as decisões** da janela de arme (`decisoes.jsonl`).

---

## 2. Janela medida

- Arme: a partir de **16:00 UTC** (= 13:00 local).
- Decisões na janela (`decisoes.jsonl`): **37**.
- Cliques na incarnação viva do stdout: **36**.

---

## 3. A1 — `result_state` × clique real

**37 decisões · 0 violações.** Todo `EXECUTED` correspondeu a `clicou=True`; nenhum `EXECUTED` sem clique nem clique sem `EXECUTED`.

Autoridades observadas: `VALIDATED` (3), `REFERENCE` (maioria pré-flop), `SAFETY_PREMIUM` (1), `NONE`/`None` (todos **pós-flop** = carve-out `POSTFLOP_FRACTION`; ver §0 Errata e §6).

Houve pré-flop (22 cliques) **e pós-flop** (14 cliques) — ver §4. Spots pré observados: `vs_open`, `open_raise`, `call_off_vs_3bet_shove`, `3bet_shove`; os `spot=None` são pós-flop (nó pré-flop é naturalmente nulo pós-flop).

---

## 4. I1 — think pós-flop ≥ 3s  ✅ **PASSOU**

**14 cliques pós-flop · think ≥3.0s em 14/14 · 0 violações.** O piso foi exercido e respeitado em toda rua.

Amostra (local): FLOP call 3.0s (13:23) · TURN call 3.0s (13:24) · RIVER fold 3.0s (13:24) · TURN check 3.6s (13:28) · FLOP check 3.0s (13:29) · **TURN raise 3.0s** (13:29) · **RIVER raise 3.0s** (13:29) · FLOP call 3.0s (13:38) · FLOP fold 3.0s (13:40). Inclui folds e checks pós-flop — o piso vale até para desistir, conforme a LEI.

---

## 5. Latência / think por rua

| rua | n | think min / med / max |
|---|---|---|
| PRE | 22 | 0.1 / 1.2 / 3.2 s |
| FLOP | 6 | 3.0 / 3.0 / 4.1 s |
| TURN | 5 | 3.0 / 3.6 / 4.4 s |
| RIVER | 3 | 3.0 / 3.0 / 3.0 s |

Pré-flop rápido (como esperado); pós-flop sempre ≥3.0s. Nenhum think pós-flop abaixo do piso.

---

## 6. Spots de raise/aposta — tamanho decidido × aplicado (anexo Fase 5)

**7 ações de raise/aposta/all_in, todas clicaram (aplicado ⟺ decidido 7/7).** O tamanho **é calculado e consta do PLANO** do stdout:

| ts (local) | rua | ação | spot | authority | PLANO (size) | clicou |
|---|---|---|---|---|---|---|
| 13:22:07 | PRÉ | raise | open_raise | REFERENCE | `900.0 [3X]` | ✅ |
| 13:26:27 | PRÉ | raise | open_raise | REFERENCE | `800.0 [2X]` | ✅ |
| 13:29:33 | **TURN** | bet→raise | — (pós) | POSTFLOP_FRACTION* | `400.0 [1/2 POT]` | ✅ |
| 13:29:43 | **RIVER** | bet→raise | — (pós) | POSTFLOP_FRACTION* | `400.0 [1/2 POT]` | ✅ |
| 13:36:30 | PRÉ | raise | open_raise | REFERENCE | `800.0 [2X]` | ✅ |
| 13:37:04 | PRÉ | raise | open_raise | SAFETY_PREMIUM | `800.0 [2X]` | ✅ |
| 13:45:53 | PRÉ | all_in | 3bet_shove | VALIDATED | `all_in` | ✅ |

\* As duas apostas pós-flop são carve-out de autoridade (`commit_authority.py:39`); o `decisoes.jsonl` as logava como `authority=None` por lacuna de log — corrigido no **Conserto de LOG** (commit separado) para gravar `POSTFLOP_FRACTION`.

**Limitação de medição (endereçada no Passo B):** o `click_result` do `decisoes.jsonl` **não persiste o size em bb** (grava só as coordenadas do slider em `screen`). Por isso "tamanho decidido × aplicado" foi conferível aqui via **PLANO do stdout** (size presente) e no **nível de ação** (7/7), mas o shadow estruturado não carrega o número. Passo B grava o size em bb no `click_result`.

**Sobre as 2 apostas pós-flop (ex-"achado"):** re-enquadradas — são **turn e river** da mesma mão (`T5c`@BB, board `4c9hTs4d7s`), apostas 1/2 pot em pote sem dívida (`to_call=0.0`). **Não é re-clique** (ruas distintas) e **não é execução sem autoridade** (pós-flop é carve-out por LEI). Ver §0 Errata.

---

## 7. Condições de parada

| Condição | Ocorrências |
|---|---|
| Clique fora da vez / rua velha (V3) | **0** |
| STALE na fila / aborto | **0** |
| Think pós-flop < 3s | **0** (em 14 cliques pós-flop) |
| Execução com `execution_allowed=False` | **0** |
| Traceback / Exception / Error | **0** |

**Nenhuma condição de parada disparou durante toda a sessão.** O monitor read-only ficou ativo do início ao fim e saiu só no encerramento.

---

## 8. Veredito da medição (pós-errata)

- **A1 (execução ⟺ clique): LIMPO** — 0 violações em 37 decisões.
- **I1 (think pós-flop ≥3s): PASSOU** — 14/14 cliques pós-flop ≥3.0s, 0 violações.
- **V3 (rua velha/stale): LIMPO** — 0 abortos.
- **Erros: LIMPO** — 0 tracebacks.
- **Raise/aposta/all_in: aplicado ⟺ decidido em 7/7**; size presente no PLANO (pré 2X/3X, pós 1/2 pot, all_in).
- **Autoridade: LIMPA** — 0 commit pré-flop sem autoridade; todo `authority=None` era pós-flop (carve-out).
- **Pendência de instrumentação:** `click_result` não persiste size em bb — endereçada no Passo B.
- **Lacuna de LOG (não-comportamento):** pós-flop logava `authority=None`/`spot=None` em vez de `POSTFLOP_FRACTION` — endereçada no Conserto de LOG.

## 9. Encaminhamentos (homologados — Passo A cancelado)

1. **Conserto de LOG (neutro):** shadow pós-flop grava `POSTFLOP_FRACTION` + rótulo do nó pós-flop em vez de `None`/`None`. Diff prova que decisão/clique não foram tocados.
2. **Passo B (instrumentação):** gravar o size em bb no `click_result` dos raises — commit separado, sem mudar comportamento.
3. **Observação nomeada:** churn do guardião (33 relançamentos, sem crash) — olhar à parte, não bloqueia.
4. **Correção de ferramenta:** regex do `medir_sessao.py` corrigida (`hero=(\[.*?\])`), que originou os erros desta errata.

> **Passo A (fail-closed de autoridade) CANCELADO:** aplicaria abstenção ao pós-flop e quebraria a LEI do Eduardo (carve-out `posflop_exec` / "nunca abstém"). A premissa (raise pré-flop sem autoridade + re-clique) era artefato do bug de medição corrigido nesta errata.
