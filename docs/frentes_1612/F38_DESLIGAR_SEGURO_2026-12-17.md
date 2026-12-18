# F38 — DESLIGAR SEGURO (Ctrl+Alt+D não fecha a Suprema)

**Data:** 2026-12-17 · **Frente:** `frente/f38-desligar-seguro` · **Worktree:** `_wt_f38`
**Autoria:** auditoria por CÓDIGO + LOGS (Camille). **Cercas respeitadas:** nada armado; nenhuma
GUI lançada; nenhum processo vivo anexado/morto/tocado; sem push/merge. **suprema_agente.py e
suprema_net.py são da F34 — aqui só LEITURA.** Entregável: auditoria + prova offline + fix PROPOSTO.

---

## 0. Veredito em 5 linhas (causa-raiz, com arquivo:linha)

O "fatal error que FECHA A SUPREMA" no Ctrl+Alt+D **não é kill por nome nem ordem errada de
teardown**: é o **`script.unload()` do Frida revertendo os trampolines vivos de `SSL_read`/
`SSL_read_ex` no cliente 32-bit V8/Cocos** (`suprema_net.py:292`, hook em `suprema_net.py:131-163`).
Reverter o hook enquanto uma leitura está **EM VOO** derruba o hospedeiro — é a hipótese **(d)**,
confirmada. **PROVA VIVA:** a Camille parou o agente com `Stop-Process` (hard-kill do Python, que
**nunca chama `unload`**) e a **Suprema 3076 SOBREVIVEU** → o único gesto do caminho de off que toca
o hospedeiro e o crasha é o `unload`. A mitigação QUIESCE+dreno existe (`suprema_net.py:125-130,
281-293`) mas é **recente (commit `69cecef`) e incompleta**: o flag `_q` só curto-circuita o CORPO JS
do onLeave, não a máquina nativa do Interceptor, e o dreno é um `time.sleep(0.06)` cego e
não-determinístico. O exe que o Eduardo rodou nas quedas recorrentes **provavelmente é anterior ao
`69cecef`** (unload→detach **sem** quiesce) — por isso recorria.

---

## 1. O QUE SINALIZA O OFF (handler do Ctrl+Alt+D) — passo a passo

| Passo | Arquivo:linha | O que faz |
|---|---|---|
| Bind da tecla | `bot_control.py:112,117` | `VK_D=0x44`; `'disable': (VK_CONTROL, VK_ALT, VK_D)` |
| Captura global | `bot_control.py:126-160` | `HotkeyListener` (thread daemon) faz polling por borda de subida; ao detectar Ctrl+Alt+D chama `control.disable()` (`bot_control.py:149`) |
| Transição de estado | `bot_control.py:102-104` | `disable()` → estado `DISABLED` (puro, thread-safe; **não mata, não sinaliza nada**) |
| Callback | `suprema_agente.py:811-816` | `_on_change(DISABLED)` → `_clean_stop("Ctrl+Alt+D (DESABILITADO)")` |
| Parada limpa | `suprema_agente.py:799-809` | `_clean_stop` imprime o motivo e chama **`_thread.interrupt_main()`** |
| Propagação | `suprema_agente.py:1476-1477` | `interrupt_main` vira `KeyboardInterrupt` na MAIN thread (que está no loop de `run_live`), capturado e repassado ao `finally` |

**Conclusão do passo 1:** o off **NÃO** dispara stop-file, `os._exit`, `kill`, `taskkill` nem
`TerminateProcess`. Dispara **apenas** `interrupt_main()` → `KeyboardInterrupt` → teardown do
`run_live`. Há um segundo gatilho equivalente (SIGBREAK do launcher, `suprema_agente.py:777-784`) que
também só **levanta KeyboardInterrupt** — mesmo caminho limpo. O stop-file
(`suprema_agente.py:1096-1118`) idem: só chama `_clean_stop`.

## 2. COMO SOLTA O HOOK FRIDA (detach/unload) — o ponto do crash

O `finally` de `run_live` (`suprema_net.py:280-298`):

```
280  finally:
281      # QUIESCE -> drain -> unload ANTES do detach. ...
286      if script is not None:
288          script.post({'type': 'quiesce'})   # vira os hooks em no-op
289          time.sleep(0.06)                    # DRENO CEGO de 60 ms
292          try: script.unload()                # <-- REVERTE OS TRAMPOLINES (crash aqui)
293          except Exception: pass
294      if session is not None:
295          try: session.detach()
296          except Exception: pass
297      if _lock is not None:
298          _lock.release()
```

**Ordem:** `unload` (`:292`) **ANTES** de `detach` (`:295`) — **CORRETO** (refuta hipótese "fora de
ordem"). O hook JS está em `suprema_net.py:123-165`: `Interceptor.attach` em `SSL_read` (`:135`) e
`SSL_read_ex` (`:152`), com o guard `if (_q) return;` no onEnter/onLeave (`:136-138, :153-155`) e
`recv('quiesce', ...)` (`:130`).

**Por que ainda crasha (mecanismo exato):**
1. `_clean_stop` roda na thread do HotkeyListener; o `KeyboardInterrupt` acorda a MAIN thread. Mas o
   **onLeave do hook roda nas threads nativas do cliente** que chamam `SSL_read` — podem estar EM VOO.
2. `script.post({'quiesce'})` + `sleep(0.06)` tenta drenar. Mas o flag `_q` só pula o **corpo JS**
   (`readByteArray`/`send`). **Não há como o `_q` impedir a thread nativa de estar DENTRO do
   trampoline do Interceptor** (o stub ASM que salva/restaura registradores em volta do callback).
3. `script.unload()` **reverte esse trampoline**. Se qualquer thread estiver executando o stub (ou um
   onLeave que já passou do `if(_q)`), o patch some embaixo dela → **"fatal error" e a Suprema fecha**.
4. O `sleep(0.06)` é um **chute**: num cliente 32-bit lento/ocupado, 60 ms pode não cobrir uma leitura
   em voo. É mitigação, não garantia.

## 3. QUAIS PIDs O TEARDOWN TOCA

**Nenhum, por PID ou por NOME.** O off **não enumera processos nem mata ninguém**: só
`interrupt_main()` na própria MAIN thread (`suprema_agente.py:809`). Varredura de todo o caminho:

- `suprema_agente.py` / `suprema_net.py`: **zero** `taskkill` / `Stop-Process` / `os.kill` /
  `TerminateProcess` / `.terminate()` no teardown (confirmado por grep; `suprema_agente.py:1498`
  é só `print`).
- `guardiao.py` (sobe junto, `suprema_agente.py:1120-1131`, **`stand_down=False`**): só **VIGIA**
  `supremapoker.exe` (`guardiao.py:53-56`, CLIENTS, read-only) p/ alarme de crash. O único kill de
  processos (`guardiao.stand_down_bot_stack`, `guardiao.py:303-349`) **só roda com `stand_down=True`
  (desligado aqui)** e, mesmo assim, casa por **CMDLINE** com `_FRIDA_HOSTS`+`_OTHER_BOT`
  (`guardiao.py:59-60`: `emitir_seats/capturar_maos/operar_mesa/alerta_ft/painel.py`), pula `me`
  (`:319`) e **nunca** `supremapoker.exe` nem `suprema_agente`.
- `iniciar_bot.py` (launcher — caminho SEPARADO, não é o Ctrl+Alt+D): limpeza de órfãos
  (`iniciar_bot.py:40-95`) e `_shutdown` (`:122+`) também casam por **CMDLINE** com a lista de scripts
  do bot e pulam `me`; o fallback `taskkill` (`:85`) usa `wmic ... commandline like '%<script>%'` —
  **por cmdline, nunca `/IM supremapoker.exe`**.

**Conclusão do passo 3:** nada no caminho de off mira o cliente — por PID ou por nome. Refuta a
hipótese (b).

## 4. CLIENT_LOCK / estado

`run_live` segura um `ClientLock` por nome ou por `PID` (`suprema_net.py:180-192`) e **libera no
finally** (`suprema_net.py:297-298`, `_lock.release()`) — é um lockfile NOSSO
(`client_lock.py`), **não toca nada do cliente**. A liberação de lock é inócua ao `SupremaPoker.exe`.
Refuta qualquer suspeita de que o off mexa em arquivo/estado do jogo.

---

## 5. Hipóteses — confirmar / refutar (cada uma com arquivo:linha)

- **(a) Frida detach/unload fora de ordem ou ausente → crash.**
  **REFUTADA como enunciada / CONFIRMADA em forma refinada.** A ordem está CERTA: `unload`
  (`suprema_net.py:292`) antes de `detach` (`:295`), cada um em try/except. O que crasha não é a
  ORDEM — é o **próprio `unload` revertendo o trampoline vivo** (ver passo 2). Antes do commit
  `69cecef` o `finally` fazia `unload→detach` **sem** quiesce/dreno (`git show 69cecef -- suprema_net.py`
  mostra o comentário antigo `# unload ANTES do detach: ... -> sem crash` substituído) → essa é a
  versão que crashava recorrentemente.

- **(b) Kill por NOME pega a Suprema.**
  **REFUTADA.** Não existe kill por nome em nenhum ponto do caminho de off (passo 3). Os únicos kills
  do projeto (`guardiao.py:331-345`, `iniciar_bot.py:61-87`) casam por **CMDLINE** e excluem o
  cliente e o próprio processo.

- **(c) `os._exit`/`TerminateProcess` com script injetado.**
  **REFUTADA.** O off encerra por `interrupt_main()` → `KeyboardInterrupt` → `finally`
  (`suprema_agente.py:809, 1476-1477`). O Python **só sai DEPOIS** do `unload`+`detach`
  (`suprema_net.py:280-298`). Não há `os._exit` nem `TerminateProcess` no caminho.

- **(d) O hook SSL_read deixa o cliente em estado ruim ao sair no meio de uma chamada.**
  **CONFIRMADA — é a causa-raiz.** É exatamente o que o QUIESCE tenta evitar (`suprema_net.py:125-130`)
  e evita só em parte. Reverter o trampoline de `SSL_read` com uma leitura em voo = fatal error no
  cliente 32-bit. A prova viva (Stop-Process não chama unload → Suprema viva) isola o `unload` como o
  gesto culpado.

---

## 6. FIX PROPOSTO (doc — **NÃO aplicado**; edita a superfície da F34 DEPOIS do pouso dela)

> **Regra 9 (dono único por superfície):** `suprema_net.py` e `suprema_agente.py` são da F34. A F38 NÃO
> edita. Este patch é **homologado offline** (seção 7) e entra **depois** que a F34 pousar — ou
> incorporado pela própria F34. Ordem de pouso na seção 8.

**Princípio:** nunca reverter hook vivo. Trocar o dreno CEGO por um dreno **determinístico** e, se não
drenar, **não forçar o unload** (detach-only — o mesmo efeito seguro provado do Stop-Process).

**(i) JS (`suprema_net.py:123-165`) — contador de in-flight + eco:**
```js
let _q = false; let _inflight = 0;
recv('quiesce', function () { _q = true; });
recv('inflight?', function () { send({inflight: _inflight}); recv('inflight?', arguments.callee); });
// nos DOIS hooks:
onEnter(args) { if (_q) return; _inflight++; this._c = true; /* ...captura buf... */ }
onLeave(ret)  { try { if (_q || !this._c) return; /* ...send... */ } finally { if (this._c) _inflight--; } }
```
**(ii) Python finally (`suprema_net.py:280-296`) — dreno por polling + skip seguro:**
substituir `time.sleep(0.06)` por: postar `quiesce`, então **esperar `_inflight==0`** (polling curto,
orçamento limitado ~0.5 s). Só então `script.unload()`. Se o orçamento esgotar com `_inflight>0`,
**pular o unload** e ir direto ao `detach()` (não reverte trampolim vivo). Mantém `unload`→`detach`,
cada um em try/except. (Lógica de referência validada em `test_f38_teardown.py::safe_frida_teardown`.)
**(iii) Alvo do sinal** (se algum dia o off precisar sinalizar outro processo): **só por CMDLINE**
(`suprema_agente.py --pid X`), **nunca** por nome que pegue o cliente, **nunca** o PID do
`SupremaPoker.exe`. Referência: `resolve_agent_pids_by_cmdline` / `authorize_signal` no teste.
**(iv) Portão de citação** (REGRAS regra 7): nenhum kill sem cmdline-prova do agente; o próprio off
não mata nada — só `interrupt_main()` (já é o caso).

**Por que é seguro:** (1) o único gesto que toca o hospedeiro (`unload`) passa a só ocorrer com
**in-flight provadamente zero**; (2) no limite, cai no comportamento **já comprovado vivo** (detach
sem revert = Suprema sobrevive); (3) não introduz nenhum kill por nome nem toca o PID do cliente;
(4) preserva a ordem `unload`→`detach` e o try/except por passo.

**Operacional (fora de código):** confirmar que o **.exe validado em uso** inclui o commit `69cecef`
(QUIESCE). Se for anterior, as quedas recorrentes se explicam por si — e o rebuild (caminho canônico,
pasta nova, regra 5) já reduz o crash mesmo antes deste patch.

---

## 7. PROVA OFFLINE — `test_f38_teardown.py` (11/11 OK)

`py_compile` OK. `python test_f38_teardown.py` → **Ran 11 tests — OK**. Prova, com mocks de
script/sessão Frida e de lista de processos (sem frida, sem processo vivo, sem GUI):

1. `post(quiesce)` → `unload` → `detach`, **nessa ordem** (invariante dura: detach nunca precede unload).
2. Dreno **espera** o in-flight zerar antes do unload (não é cego).
3. In-flight **preso** → **não** chama unload (`unload_skipped_inflight`) e **detach mesmo assim** —
   espelha o Stop-Process que deixou a Suprema viva.
4. Falha de unload **não** impede detach (robustez / try-except por passo).
5. Alvo do sinal = **só** o PID do agente casado por CMDLINE; cliente **nunca**; o próprio PID
   excluído; "kill por NOME" **recusado** pelo portão de citação.
6. Guarda de regressão sobre o código VIVO: em `suprema_net.py`, `unload` precede `detach` e **não há**
   `taskkill`/`TerminateProcess`/`/IM`/`Stop-Process` no teardown.

---

## 8. ORDEM DE POUSO relativa à F34

1. **A F38 entrega AGORA** (auditoria + `test_f38_teardown.py` homologado offline). **Nenhum edit** em
   `suprema_net.py`/`suprema_agente.py` (regra 9 — superfície da F34).
2. **F34 pousa** sua correção de amarração instância↔conta nessas superfícies.
3. **Depois** do pouso da F34, o patch da seção 6 é aplicado **na superfície da F34** (pela F34 ou por
   uma frente de off com dono declarado), com **prova viva** do off (um Ctrl+Alt+D real: Suprema
   permanece viva + relançar sem reabrir o cliente).
4. **Pré-requisito do corte vivo F33/F34:** não dá para reiniciar o c0 com código novo enquanto o off
   fecha a Suprema. Este laudo + teste destrava o passo seguinte; o patch de código fica gated ao
   pouso da F34.
