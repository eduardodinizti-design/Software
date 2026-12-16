# MANIFESTO DE BUILD — Henrique (Suprema) — 2026-12-16

Build novo autorizado pelo Eduardo (via Camille) sobre a base **re-auditada** (tip `39aa051`). Rebuild
**único e limpo**. `main`/Stable intocados (o build vive só em `_repo_software\dist`).

## Artefato
| campo | valor |
|---|---|
| exe | `dist/Henrique/Henrique.exe` |
| timestamp | **2026-12-16 11:19:00 -03** |
| tamanho | 20.541.145 bytes (~19,6 MiB) |
| **sha256** | `22e2f6c253fd50cc0f9084b27b35ab69812bac3be07d06f1e8f1722e7ff758cc` |
| spec | `nvt_unificado.spec` (UM exe, despacho por `nvtbot_main.py`) |
| PyInstaller | 6.22.3 · comando: `python -m PyInstaller --noconfirm --clean nvt_unificado.spec` (removi `build/` e `dist/Henrique` antes) |
| console | `console=True` (VALIDADO — não mexer; `console=False` em 28/11 tirou o painel) |

## Lastro — commits no exe (base `39aa051`)
| passo | commit | o quê |
|---|---|---|
| T1 | `9bd9f66` | testes de fiação e2e + bringup frozen + higiene |
| V1+V2 | `3e41379` | a vez: relógio consultivo + board do moveturn + spot-gate por rua + abstenção nomeada |
| V3 | `b99bb5f` | `_click_worker` aborta clique em rua stale |
| S1+S2 | `249a2ce` | `RECUSADO:` → saída limpa + limpezas enxergam o agente FROZEN (casamento exato) |
| A1 | `66f9fab` | `result_state` = desfecho REAL (PLAN vs EXECUTED) |
| I1 | `25e1c58` | piso de reflexão pós-flop ≥3s = HARD-GATE de execução |
| C1 | `e4c9a2d` | sit-out/bust clicam PELO árbitro de cursor |
| A2 | `aece575` | lockfile stale não trava nem libera errado a subida |
| laudo | `8c87740` | auditoria ponta a ponta (congelamento) |
| re-auditoria | `39aa051` | fecho dos Passos 1–6 + diff de inventários |

**Bateria do fecho (lastro de qualidade):** **3.701 passed** (rodada no Passo 6; não re-rodada aqui).
Exceções nomeadas e provadas PRÉ-EXISTENTES: `test_bounty_autoarm` (2) reproduzido em `66f9fab`;
`e2e_vez`/`icm_stage`/`act`/`stage`/`suprema_bounty` passam isolados (flakiness de ordem em lote).
**Re-auditoria limpa** nas 3 classes (quebra-vez/clique/subida): laudo `39aa051` — zero item da `8c87740`
ABERTO; itens NOVOS (N1/N2 telemetria, N3 tensão I1×stale_s a validar ao vivo multi-mesa, N4 teórico)
registrados p/ decisão, nenhum quebra-* NOVO comprovado.

## Item de etiqueta (`validated=False`) — DECISÃO: **FICA FORA + reporta**
A Camille autorizou o flip do rótulo `validated=False` **em commit isolado antes do build SÓ se for
rótulo puro**; se tocar comportamento, fica fora e reporta. **Verificação:** `validated` **não é só
telemetria** — `decision_contract.py:108` lê `advice['validated'] is True` → `source_validated`, e
`:156` `if source_validated and context_match: authority = 'VALIDATED'`, que entra em `execution_allowed`.
`source_validated` **não exclui pós-flop**. Logo virar `suprema_state.py:755` (`validated=False`→True do
pós-flop) **concederia autoridade de execução ao pós-flop** (= armar estratégia pós-flop ainda **não
homologada** pela Camille; concordância 61,9% vs guia, leaks P0/P1/P2 em aberto — `HOMOLOGACAO_POSFLOP_2026-12-15.md`).
Isso **toca comportamento** → pela regra da Camille, **NÃO entra neste build**. Nenhum flip aplicado.
O `validated=False` do pós-flop **sai só quando a Camille homologar** (decisão dela, fora deste build).

## Dívida FORA DO CICLO (não consertada neste build)
- **`suprema_grade_online` (hiddenimports):** importado tardiamente em `painel_cockpit.py:834`
  (`import suprema_grade_online as _sg`); **não está** nos `hiddenimports` do spec (linhas 47–52) e não
  aparece no `warn-nvt_unificado.txt`. Risco: o botão "importar grade do dia" do cockpit pode dar
  `ImportError` no exe congelado se o PyInstaller não o alcançar estaticamente. **Dívida nomeada, não
  tocada** (regra: sem conserto fora de ordem).

## Warnings do build (benignos)
Só 2: `Hidden import "pycparser.lextab"/"yacctab" not found` — tabelas geradas do `cffi`/`pycparser`,
regeneradas em runtime; não afetam a subida nem a execução.

## Estado
- **Nada armado.** Armar é decisão SEPARADA e POSTERIOR do Eduardo.
- Próximo: prova de subida (Eduardo abre pelo atalho; eu verifico **read-only**, nunca lanço GUI) +
  smoke DRY em mesa única — relatório em `DRY_SMOKE_2026-12-16.md` (a seguir).
