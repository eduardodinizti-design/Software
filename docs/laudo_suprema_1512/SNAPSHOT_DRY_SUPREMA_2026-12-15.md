# SNAPSHOT — Sessão DRY Suprema + Pendências que impedem o Henrique de DECIDIR

**Data:** 2026-12-15 ~11:52 (local)
**Artefato medido:** `dist\Henrique\Henrique.exe` (build 2026-12-11 22:44, 21.417.238 bytes) — **11/12**.
**Escopo:** 1 tela, DRY, mesa única (torneio `14625_51722926_4`), ~12 min (11:39→11:52), sessão **em andamento**.
**Fora de escopo (de propósito):** multi-mesa/ID OCR, PPPoker, X-Poker, qualquer arme.
**Autoria:** medição read-only sobre os logs do próprio artefato; nada armado.

---

## A. Portão (DRY PROVADO, não presumido)

- Cmdline do agente (pid 10972) **sem `--armed`**.
- Log: `vigia de RE-ENTRADA ... ATIVO [DRY]` e `AGENTE no ar MULTI-MESA (estado=PAUSED)`.
- **Prova de código** (`suprema_agente.py`): linha 464/477 — `allowed = control.execution_allowed()`; se `not allowed` **loga o PLANO e NÃO clica** (retorna antes da visão/clique). Linha 689/716 — BotControl nasce **PAUSED**; **só `--armed` chama `resume()`**. Logo, **desarmado = estruturalmente PAUSED = nunca clica**.
- Attach OK (`hwnd=1310936 client=753x1339 calibrado=True`), log em disco crescendo, SupremaPoker intacta.
- **0 cliques** na sessão.

---

## B. Snapshot da sessão DRY

### RAISE (2 spots do cérebro, nomeados)
1. **11:40:03** · PRE · col=m0 · pos=**LJ** · A♠K♦ · pot 3.5bb / to_call 1.0bb → **CÉREBRO=raise · PLANO=raise 1200.0 [3X]** · `[PAUSED: não clica]`
2. **11:40:48** · PRE · col=m0 · pos=**LJ** · A♠K♦ · pot 14.5bb / to_call 121.39bb → **CÉREBRO=all_in · PLANO=all_in** · `[PAUSED: não clica]`

- Em DRY o cérebro **decide e resolve o PLANO + a COLUNA** (`col=m0`, sizing `1200 [3X]`), tudo logado.
- **LIMITE ESTRUTURAL (nomeando):** a etapa de **achar a BARRA de raise na tela pela visão/frações** **só roda ARMADO** (código barra antes em DRY). Portanto **a sessão DRY NÃO responde "as frações/visão acharam a barra? onde abstém?"** — a decisão "fiar a rota de visão vs validar as frações" **exige 1 spot ARMADO** (fora do escopo de hoje).

### MUDEZ DO HOOK → **AUSENTE**
- 134 janelas NET-DIAG (5s) ≈ 11 min; `game_events` fluindo (1 a 27 por janela).
- **Maior silêncio consecutivo = 15s** (3 janelas de zero, idle normal entre mãos). **Nenhuma janela ≥60s.** Nenhuma linha de mudez/hook-parado.
- **Leitura:** nesta sessão de mesa única o hook **não** reproduziu o mute como bloqueador — a hipótese P0 "mute-hook" **não se confirma em mesa única** (reavaliar só em multi-mesa).

### LEITURA (fechamento do estado)
- **8 mãos** salvas em H2N (`mão #N | OK`).
- **5** chegaram a decisão do hero (`>>> PRE`): raise, all_in, call, 2× fold.
- **1 de 5 com leitura degradada** (`pot=Nonebb` — 11:46:29, CO, 5♣K♠ → fold). Cartas/posição/to_call fecharam nas 5.
- `decisoes.jsonl`: 10 entradas na sessão.

---

## C. Pendências que IMPEDEM o Henrique de DECIDIR (prioritizado)

> Objetivo desta frente (Eduardo): resolver tudo que trava a **decisão** no Suprema.

**P0 — Leitura incompleta do feltro (estado com campos `None`).**
- Evidência viva hoje: `pot=Nonebb` em 1/5 decisões. Aqui a decisão (fold) sobreviveu, mas `pot=None` **distorce pot-odds/sizing** e pode inverter uma decisão marginal.
- Onde: `suprema_state.py` (montagem do `table_state`) + OCR/estabilização do feltro (`field_stabilizer`/`board_memory`). Ver memória `nvt-gargalo-ocr-ao-vivo`.
- Ataque: fechar o estado completo antes de decidir (reusar último valor estável quando o frame pisca `None`), e **marcar** decisão tomada sobre estado degradado.

**P0 — Pós-flop em SHADOW.**
- O cérebro pós-flop registra mas **não dirige** a decisão viva (conforme laudo completo `e0d176d`). Nesta sessão todas as mãos encerraram no pré, então **não há evidência viva pós-flop hoje** — pendência herdada, a confirmar em sessão com mãos que vão ao flop.
- Ataque: decidir o destino (sair de shadow → autoridade) por spot, com cobertura sem gap.

**P1 — RAISE: plano OK, rota de execução/visão frágil e NÃO decidida.**
- O cérebro decide o raise e o sizing; a fragilidade está em **transformar o plano em clique** (visão da barra/frações). **Medição exige 1 spot ARMADO autorizado** (fora do escopo DRY).

**P1 — Tags/stats/adaptação em SHADOW, não plugadas à decisão.**
- Exploit/adaptação por vilão não alimenta a decisão (shadow). Ataque: plugar como *delta bounded* sobre a referência, por perfil.

**P2 — Add-on falso-positivo "15/16".**
- **Corrigido offline** (`10b7928`, FIX-5: ratio sozinho nunca dispara; keyword OU ratio+custo+botão vermelho). **NÃO está no build 11/12.** Aguarda **RC-2 + build**. (Desvio a ratificar: adotei `ratio + custo "NN,NN"` porque a keyword "entradas" não sai no OCR do frame real.)

**P2 — Multi-mesa (coluna/ID OCR).** Fora do escopo hoje; em mesa única a coluna resolveu (`col=m0`).

---

## D. RC-2 PENDENTE (trava build)
4 módulos **não-commitados** ainda devem ser auditados **antes de qualquer build** que carregue o fix do add-on:
`suprema_action_vision.py (+247)`, `suprema_agente.py (+109)`, `suprema_state.py (+89)`, `suprema_tile_binder.py (+52)`.
Regra RC-2: código em sombra commitado não arma nada; trabalho não-commitado não é auditado e pode se perder.

---

## E. Incidente do dia (contexto p/ Camille)
Ao abrir o portão desta sessão, o stack estava **ARMADO** rodando contra a premissa DRY (2º episódio de "armado contra read-only" hoje): agentes `--armed` + `estado=RUNNING`, com clique real provado (`11:12:59 CLIQUE {'action':'raise','clicked':True}`).
- **Causa-raiz:** `agent_cmd.json = {"action":"arm", platforms:["suprema_duo"]}` — o caminho **"Iniciar Autônomo" (armado)** do dashboard. Não nasceu DRY.
- **Parada limpa** (autorizada): encerrado o servidor do cockpit; o launcher DUO viu `suprema_duo_stop.flag` e **encerrou LIMPO** (desanexou o Frida — SupremaPoker **sem crash**). Confirmado `Henrique.exe = 0` sustentado.
- **Reboot DRY** pelo Wizard (`Henrique.exe suprema`, Armar desmarcado) → agente DRY provado (seção A).
- **Mecanismo aprendido** (`iniciar_suprema_duo.py`): o launcher apaga o stop-file do filho a cada respawn (linha 122) e o stale no boot (linha 110) — por isso stop-file de agente sozinho não segura; o lever é o `suprema_duo_stop.flag` em `REPO/logs` (frozen: `dist\Henrique\_internal\logs`).

---

## F. Recomendação (para Camille homologar)
1. **Atacar P0 Leitura** (fechar estado completo; eliminar `pot=None` em decisão). Maior alavanca de DECISÃO.
2. **Decidir destino do pós-flop** (sair de shadow, com cobertura sem gap) — confirmar antes em sessão que vá ao flop.
3. **RAISE:** a rota de visão/frações **só se mede ARMADO** — pedir 1 spot armado autorizado quando a Camille decidir medir.
4. **Build do fix add-on** só após **RC-2** dos 4 módulos.
5. Baixar a prioridade de **mute-hook** em mesa única (não reproduziu); manter na lista só para multi-mesa.
