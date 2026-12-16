# LAUDO DE MEDIÇÃO ARMADA — Henrique / Suprema — 2026-12-16

**Autorização:** sessão de medição armada autorizada pelo Eduardo (11:29); despacho da Camille.
**Papel do Claude nesta sessão:** OBSERVAR E MEDIR (read-only). Não armou, não desarmou, não matou, não abriu GUI (regras 1, 3, 4).
**Instrumento:** `medir_sessao.py` (read-only tail/report); nenhuma escrita em processo ou flag.
**Encerramento:** a pedido do Eduardo ("pronto").

---

## 1. Linha do tempo da subida (prova fechada)

| Evento | Horário (local) | Prova |
|---|---|---|
| Cockpit `painel_cockpit` nasceu **PAUSED/DRY** | 12:59:31 | PID 20100 — `pythonw iniciar_henrique.py --dashboard` (fonte B1, DRY) |
| **Armado pelo gesto do Eduardo** | ~13:00:14 | PID suprema_agente `--armed`; confirmado por ele ("eu já armei ele!") |

Não houve auto-arme: o cockpit subiu DRY e o arme foi gesto deliberado do Eduardo. Prova de subida fechada.

> Nota operacional: o `guardião` reiniciou o agente **33 vezes** durante a sessão (banners `>>> HENRIQUE RUNNING <<<` no stdout). Comportamento esperado do guardião; a medição foi feita na **última incarnação viva** (A1/I1 sobre o stdout vivo) e sobre **todas as decisões** da janela de arme no `decisoes.jsonl`.

---

## 2. Janela medida

- Arme: a partir de **16:00 UTC** (= 13:00 local).
- Decisões na janela (`decisoes.jsonl`): **37**.
- Cliques na incarnação viva do stdout: **36**.

---

## 3. A1 — `result_state` × clique real

**37 decisões · 0 violações.** Todo `EXECUTED` correspondeu a `clicou=True`; nenhum `EXECUTED` sem clique nem clique sem `EXECUTED`.

Autoridades observadas: `VALIDATED` (3), `REFERENCE` (maioria pré-flop), `SAFETY_PREMIUM` (1), `NONE`/`None` (casos sem nó resolvido — ver §6).

Todas as 37 decisões foram **pré-flop** (spots: `vs_open`, `open_raise`, `call_off_vs_3bet_shove`, `3bet_shove`, e 3 em `None`).

---

## 4. I1 — think pós-flop ≥ 3s

**Cliques pós-flop = 0 → piso I1 não exercido nesta sessão.**

Esperado: pós-flop o agente ABSTÉM (shadow); só pré-flop e spots armados clicam. Portanto não houve clique pós-flop para medir o piso de 3s. **Nenhuma violação possível, e nenhuma medição de think pós-flop obtida.** O piso I1 permanece **não testado ao vivo** (fica para uma sessão com ação pós-flop armada).

---

## 5. Latência / think por rua

Sem cliques pós-flop, não há buckets de think por rua FLOP/TURN/RIVER nesta sessão. Os cliques pré-flop do stdout vivo não traziam o bucket `think=` em todas as linhas (caminho sync sem bucket), então a tabela de latência prompt→clique por rua fica **vazia para esta sessão** — a medir numa sessão com cliques pós-flop (onde o bucket é sempre emitido).

---

## 6. Spots de raise — tamanho decidido × aplicado (anexo Fase 5)

**7 spots de raise/all_in, todos clicaram (aplicado ⟺ decidido em 7/7).** `gto_recommended` bateu com a ação clicada em todos.

| ts (UTC) | ação | spot | authority | decidido (gto) | clicou |
|---|---|---|---|---|---|
| 16:22:07 | raise | open_raise | REFERENCE | raise | ✅ |
| 16:26:27 | raise | open_raise | REFERENCE | raise | ✅ |
| 16:29:33 | raise | **None** | **None** | bet→raise | ✅ |
| 16:29:43 | raise | **None** | **None** | bet→raise | ✅ (re-clique da mesma mão) |
| 16:36:30 | raise | open_raise | REFERENCE | raise | ✅ |
| 16:37:04 | raise | open_raise | SAFETY_PREMIUM | raise | ✅ |
| 16:45:53 | **all_in** | 3bet_shove | **VALIDATED** | all_in | ✅ |

**Limitação de medição:** o `click_result` **não grava o tamanho aplicado em bb** (`size`/`amount`/`to`/`bb` = `None`); grava as coordenadas do slider em `screen` (o X do slider variou: 319 / 198 / 192 / 560). Logo, "tamanho decidido × tamanho aplicado" só pôde ser conferido no **nível de ação** (raise⟺raise, all_in⟺all_in, 7/7 OK), **não no nível numérico de bb**. Para medir o size em bb ao vivo é preciso que o agente registre o valor aplicado no `click_result` — recomendação abaixo.

**⚠️ Achado para a Camille (não é condição de parada):** dois raises em **`spot=None` / `authority=None`** (16:29:33 e 16:29:43), com `gto_recommended='bet'` coagido para `raise`. O agente **clicou raise sem nó/autoridade resolvidos**. Não violou A1 (EXECUTED+clicou coerentes) e não disparou abort/erro, mas é decisão de agressão sem autoridade — território do P0 conhecido (raise frágil / nó `None`). O `:43` parece re-clique da mesma mão (mesmas coordenadas, 10s depois).

---

## 7. Condições de parada

| Condição | Ocorrências |
|---|---|
| Clique fora da vez / rua velha (V3) | **0** |
| STALE na fila / aborto | **0** |
| Think pós-flop < 3s | **0** (sem clique pós-flop) |
| Execução com `execution_allowed=False` | **0** |
| Traceback / Exception / Error | **0** |

**Nenhuma condição de parada disparou durante toda a sessão.** O monitor read-only ficou ativo do início ao fim e saiu só no encerramento.

---

## 8. Veredito da medição

- **A1 (execução ⟺ clique): LIMPO** — 0 violações em 37 decisões.
- **V3 (rua velha/stale): LIMPO** — 0 abortos.
- **Erros: LIMPO** — 0 tracebacks.
- **Raise/all_in: aplicado ⟺ decidido em 7/7** no nível de ação (incl. 1 all-in VALIDATED).
- **I1 (think pós-flop ≥3s): NÃO TESTADO** — 0 cliques pós-flop (abstenção/shadow).
- **Pendência de instrumentação:** `click_result` não registra size em bb (só coordenadas do slider).
- **Achado aberto:** 2 raises em `spot=None`/`authority=None` (agressão sem autoridade resolvida).

## 9. Recomendações (para ordem do Eduardo / homologação da Camille)

1. **Instrumentar size aplicado:** gravar o valor em bb no `click_result` dos raises (hoje só vai a coordenada do slider) — necessário para o anexo Fase 5 numérico.
2. **Investigar `spot=None` em raise:** por que o roteador pré-flop não resolveu nó em 16:29:33/43 e ainda assim clicou raise — fechar o gap do P0 raise/nó `None`.
3. **Agendar uma sessão com ação pós-flop armada** para exercer o piso I1 ao vivo (nesta não houve clique pós-flop).
