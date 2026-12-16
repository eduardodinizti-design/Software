# F4 — Guardião: os "33 relançamentos" explicados (read-only, só logs)

**Despacho:** Camille — F4 GUARDIÃO (read-only): explicar os 33 relançamentos da sessão (cadência, gatilhos, o padrão `ações=0`) só com logs; relatório, sem tocar código.
**Fonte:** `logs/suprema_c0.log` (stdout do agente). **Nenhum código tocado.**

> **ERRATA (pós-homologação Camille) — 2 números do Achado 2 corrigidos. Rastro preservado: o corpo abaixo fica como estava; só esta nota corrige.**
> 1. **Distribuição por hora (RUNNING):** a lista impressa no Achado 2 soma **32, não 33** — faltou a transição **sem timestamp resolvível (`??:1`)** (marcador cujo último `[AG] HH:MM:SS` corrente não resolveu). Correto: `11h:1 · 12h:2 · 13h:3 · 14h:6 · 15h:3 · 16h:3 · 18h:5 · 20h:1 · 21h:2 · 22h:5 · 23h:1 · **??:1**` = **33**.
> 2. **Dentro da janela armada (13:00–13:50):** o correto é **2**, não "≈3". O "3" é a **hora 13 inteira**; uma das 3 transições caiu **após 13:50**, fora da janela estrita. A conclusão (cadência normal na sessão medida — 2 transições, intervalos de dezenas de minutos) **não muda**.
>
> Os demais números (33 RUNNING, 33 `fim`, `ações=0` = 6/33, zero crash) seguem verificados contra o log.

---

## Achado 1 — o marcador NÃO é "boot de processo"; é transição de estado do controle

`>>> HENRIQUE RUNNING <<<` é impresso em **`suprema_agente.py:800`** pelo callback `on_change` do `BotControl` (`bot_control.py:82` — dispara **só na transição** de estado, confirmado por `test_bot_control.py`). Ou seja: imprime quando o controle **entra em RUNNING** — tanto no resume de partida **quanto em qualquer pause→resume / disable→enable**. **Não é, por si, um reinício de processo.**

`[AG] fim. ações=N | salas(vivas)=… | mãos H2N: …` (**`suprema_agente.py:1412`**) é impresso quando o `main()` do agente **encerra** — com o nº de ações (cliques) daquele ciclo.

> Correção ao laudo: eu havia chamado isso de "33 boots / churn". O número mistura transições de controle e fins de ciclo; não são 33 quedas.

## Achado 2 — os 33 são do DIA INTEIRO, não da sessão armada

Atribuindo cada marcador ao timestamp corrente (carry-forward do último `[AG …] HH:MM:SS`):

| Métrica | Valor |
|---|---|
| Transições para RUNNING (dia todo) | **33** |
| Fins de ciclo `fim` (dia todo) | **33** |
| Distribuição por hora (RUNNING) | 11h:1 · 12h:2 · **13h:3** · 14h:6 · 15h:3 · 16h:3 · 18h:5 · 20h:1 · 21h:2 · 22h:5 · 23h:1 |
| **Dentro da janela armada (13:00–13:50)** | **≈3** |

A janela de medição teve **≈3 transições** — cadência normal (intervalos de dezenas de minutos). O grosso dos 33 está **espalhado por um dia inteiro de grind** (11h→23h), fora da sessão medida.

## Achado 3 — o padrão `ações=0` é MINORIA e está FORA da sessão armada

Distribuição do nº de ações por ciclo `fim` (33 ciclos): `0:6, 1:1, 2:1, 3:2, 4:1, 6:2, 7:1, 8:1, 9:3, 10:2, 11:1, 15:1, 16:1, 20:1, 22:1, 23:1, 34:1, 36:1, 46:1, 65:1, 74:1, 76:1, 87:1`.

- **Só 6 de 33 ciclos** terminaram com `ações=0`.
- Todos os `ações=0` caíram **à noite** (14:18, 18:16, 18:19, 21:36, 22:15×2) — **nenhum na janela armada**.
- A maioria dos ciclos foi **produtiva** (até **87 ações**). Não é "o agente sobe e não faz nada".

## Achado 4 — gatilho: rotina, ZERO crash

As linhas que **antecedem** cada transição/relançamento são de rotina: calibração (`[AG] hwnd=… calibrado=True`), limpeza de órfãos (`[AG] limpeza de rotina: matei cópias órfãs [pid] (hook único garantido)`) e fim de ciclo (`[AG] fim. ações=N`). **Nenhum `Traceback`/`Exception`/`Error` adjacente a qualquer marcador** (grep na incarnação inteira). **Nenhum relançamento foi por queda.**

## Conclusão

Os "33 relançamentos" são, na verdade, **33 transições de controle para RUNNING / 33 fins de ciclo ao longo de um dia inteiro de operação** — não 33 quedas, e não um surto na sessão medida (essa teve ≈3, normais). O padrão `ações=0` é exceção (6/33), toda à noite, fora da medição. Gatilhos de rotina, **zero crash**. **Nada aqui bloqueia.**

## Limite desta análise (honestidade)

O banner e as linhas `fim` **não carregam timestamp próprio** — a hora foi inferida pelo último timestamp corrente. E **o respawn** (quem relança o processo após o `fim`) não é cravável só pelo stdout do agente: candidatos são o lançador (`iniciar_henrique`/`iniciar_multi`) e o start pelo cockpit. Para cravar o mecanismo e a cadência exata seria preciso ler `logs/guardiao.log` + a árvore de processos — **próximo passo se o Eduardo quiser fechar isso** (ainda read-only).
