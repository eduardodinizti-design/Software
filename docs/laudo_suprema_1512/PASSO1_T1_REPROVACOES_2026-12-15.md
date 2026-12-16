# PASSO 1 (T1) — testes de fiação + higiene — SAÍDA DAS REPROVAÇÕES (anexo p/ Camille)

Ordem do Eduardo, regime enxuto. Produção INTOCADA — só `test_suprema_e2e_wiring.py`,
`test_suprema_bringup_frozen.py`, `conftest.py`, `pytest.ini`. Critério INVERTIDO: os 4 testes
**reprovam** no código atual (prova de captura). O conserto (Passo 2) é que os fará passar, sob
homologação da Camille.

## Resultado: `2 failed` + `2 failed` = **4 reprovações** (0 passaram — como exigido)

```
test_suprema_e2e_wiring.py FF
test_suprema_bringup_frozen.py FF
```

### 1. `test_e2e_vez_do_hero_nunca_fica_sem_decisao`  (captura V1/V2 — morte pós-flop)
Replay do fixture de ouro (`evidence_fase5_2026-12-15/suprema_raw.jsonl`) pelo caminho REAL
(`router.feed_json → make_on_state → make_auto_emit → _click_worker`), relógio virtual, gravador
de cliques. Mede, por SPAN de vez reconhecida (`hero_turn_active=True` aberto por prompt real), a
latência até a 1ª decisão enfileirada (janela limitada pela próxima vez, p/ não cruzar mãos).

**Asserção que falhou** (frame_abertura, rua, latência_s):
```
[(159, 'PRE', 'inf'), (222, 'PRE', 'inf'), (526, 'FLOP', 45.8), (593, 'FLOP', 15.3), (707, 'PRE', 'inf')]
```
- **(526) = a mão 4d Kd (hand 455)**: a vez abre ~22:19:25 e a 1ª decisão só sai ~22:20:11 — **~46s**
  (= a "morte" documentada no laudo). Enqueues reais: flop check 22:18:52 (i519) → turn check
  **22:20:11 (i535)** → river check 22:20:38 (i540).
- `inf` = vez reconhecida sem NENHUMA decisão dentro dela (preflop com leitura não resolvida).
- Loci candidatos (a eleger no Passo 2, sem conserto agora): turn-gate por `countdown.seat`
  (suprema_state.py:224-236) + assinatura de spot estável sobre board/leitura defasados
  (assistir_suprema.py:70-105,149-154; suprema_state.py:445-457/:544).

### 2. `test_e2e_rua_worker_nao_aborta_troca_de_rua`  (captura V3 — clique em rua stale)
Enfileira no `_click_worker` REAL uma decisão de CHECK do turn; no instante do clique a mão já está
no river (mesma hand_id, to_call 0). Um worker correto abortaria (rua mudou); o atual clica.

**Asserção que falhou:**
```
worker CLICOU um CHECK do turn com a mão já no river (cliques=[{'kind':'sendinput','x':100,'y':200,...}])
-- V3: a re-validação anti-stale (suprema_agente.py:304-322) não cobre TROCA DE RUA, só (hand_id,to_call).
```

### 3. `test_bringup_recusado_vira_saida_limpa`  (captura S1)
`RuntimeError('RECUSADO: ...')` legítimo (lock de hook) ao subir o agente tem de virar saída limpa.

**Asserção que falhou:**
```
S1: RECUSADO legítimo estourou o entrypoint (RuntimeError("RECUSADO: cliente 'supremapoker_exe' já
tem um hook ativo (dono: pid=20308 owner=Henrique.exe ...)")) em vez de sair limpo
-- nvtbot_main.py:55-57 chama suprema_agente.main() sem handler de RECUSADO (handler existe nos
worktrees :109-111, não na raiz).
```

### 4. `test_bringup_frozen_should_kill_agent_reconhece_exe`  (captura S2)
`_should_kill_agent` tem de reconhecer o agente FROZEN órfão (`Henrique.exe suprema-agente`).

**Asserção que falhou:**
```
S2: _should_kill_agent NÃO reconhece o agente FROZEN órfão (Henrique.exe suprema-agente) -> a
limpeza de rotina (suprema_agente.py:519,547) é cega ao build .exe; o agente ARMADO anterior
sobrevive e mantém o mutex do hook. (Wizard: iniciar_suprema.py:178 casa 'suprema_agente'
underscore, não 'suprema-agente' hífen.)
```

## Higiene (T2/X1)
- `conftest.py` raiz: fixture autouse CENTRALIZA a restauração dos globais de clique
  (`suprema_click.execute`, `_click_sendinput`) + `time.sleep` entre testes (mata o vazamento
  NOMEADO de `test_suprema_agente.py`).
- `pytest.ini`: `.claude` adicionado a `norecursedirs` → worktrees fora da coleta.

## Contagem honesta (coleta rápida, worktrees excluídos)
```
3690 tests collected in 6.23s      # raiz inteira, SEM .claude/worktrees (antes: import-mismatch
                                    # por 13 cópias de cada test_suprema_* inflavam/quebravam a coleta)
```

Bateria completa NÃO roda neste passo (ordem do Eduardo: roda uma vez no fim de todos os consertos,
junto da re-auditoria). Aguardando homologação da Camille antes do Passo 2 (V1+V2).
