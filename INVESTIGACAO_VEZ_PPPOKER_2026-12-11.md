# INVESTIGAÇÃO — detecção de vez do PPPoker ao vivo (prova armada 11/12)

**Escopo (ordem Eduardo/Camille):** com os DADOS GRAVADOS de hoje, investigar a detecção de vez: identificação do assento do hero após troca de mesa/re-entry, a fonte do campo de vez no emitter, e por que as opções de aposta vêm zeradas. Sit-out **riscado** (Eduardo jogou todas as mãos manualmente, inclusive o A-A). Read-only. Causa-raiz antes de correção; sem re-armar.

## CORREÇÃO de um fato que eu reportei errado
Reportei "`heroTurn` nunca true na mesa nova". **Falso** — eu havia checado numa janela ANTES de a linha ser escrita. O log COMPLETO (`emitir_seats_2026-12-11.log`) tem:
```
L698  mesa 15398785: heroSeat=2 actSeat=2 heroTurn=TRUE  _nowTurnActionSeatId=2  _myMin=600000 _myMax=15536700
```
→ Na mesa de re-entrada a **vez do hero FOI detectada** (quando `actSeat==2`), com **opções populadas** (600k–15,5M).

## Os três eixos investigados — NÃO estão quebrados (evidência: VEZ-DIAG de hoje)
| linha | mesa | heroSeat | actSeat | heroTurn | _myMin/_myMax |
|---|---|---|---|---|---|
| 28 | 15398698 | 7 | 6 | false | 2,5M / 22,7M |
| 212 | 15398698 | 5 | 5 | **true** | 0 / 0 |
| 344 | 15398785 | 2 | 7 | false | 480k / 9,95M |
| 350 | 15398785 | 2 | 4 | false | 0 / 0 |
| 698 | 15398785 | 2 | 2 | **true** | 600k / 15,5M |

1. **Assento do hero pós-re-entry:** CORRETO. `heroSeat=2` consistente, e casa (L698 `actSeat==2 → heroTurn=true`).
2. **Fonte do campo de vez:** `heroTurn = (actSeat == heroSeat)`, `actSeat` de `_nowTurnActionSeatId` (IL2CPP via `emitir_seats.js`). FUNCIONA (dispara quando os seats batem).
3. **Opções zeradas:** NÃO é falha geral — zeram quando **não é** o ponto de decisão do hero; **populam no turno real** (L698: 600k–15,5M; L344: 480k–9,95M). O `_myMax=0` é "sem ação disponível agora", não bug.

## Causa-raiz CANDIDATA (hipótese, fundamentada no código)
O agente **decide → espera o think-time → RE-VALIDA no clique → ABORTA se a vez não estiver AINDA confirmada** (`pppoker_agente.py`):
- `:259-261` aplica `human_delay` (piso ≥3s pós-flop) e **dorme** antes de clicar.
- `:267-274` revalida; se `!= OK` → `ABORTA (não commita stale)`.
- `make_revalidator :321-353`: devolve `ABORT_TURN` se `_turn_blocks(_hero_turn_signal(entry))` (vez não confirmada estrita), rua avançou, mão mudou, ou não é mais ADVICE; `ABORT_RAISE` se `to_call` subiu.

Contra um emitter **READ-ONLY cache+2s** (estado latente) e mesa ao vivo em ritmo real: entre a DECISÃO e o CLIQUE (think-time + latência de 2s) a vez "passa" → a revalidação estrita vê a vez não mais confirmada → **ABORT_TURN → não clica**. Sintoma observado batendo 1:1: cartas fluem, vez detectada (L698), decisão tomada, **mas nenhuma mão H2N salva / metrics parado / Henrique nunca age** → blinda sem jogar. **Provavelmente o que o eliminou do 1º torneio** (blindou parado, não misplay).

## Por que NÃO dá para confirmar ainda
Os motivos de aborto (`ABORT_TURN`/`ABORT_RAISE`/`ABORT_READ`) e os cliques (`CLIQUE OK`) vão para `log()` = **stdout**, que o build `console=False` **engole**. Sem log em disco, não dá para ver se o agente está (a) nunca recebendo a vez no `estado_mesa.json`, ou (b) recebendo e **abortando no clique**. Ambos → "não clica".

## Ordem de correção (causa-raiz antes de fix; SEM re-armar)
1. **GATE — log de decisão/clique em disco** no `pppoker_agente`: por tick, gravar `turno_detectado? → decisão → (CLIQUE OK | ABORT_<motivo>)` com timestamp. É o que torna o resto diagnosticável.
2. **Re-run DRY** (não armado) com o log acima: capturar a cadeia vez→decisão→(clique|aborto) por mão e medir **quantas vezes aborta e por quê**.
3. SÓ ENTÃO corrigir a causa confirmada. Se for a hipótese acima, o fix provável é no eixo **frescor/latência vs think-time/revalidação** (ex.: emitter mais fresco na janela de vez; think-time curtíssimo no push/fold short-stack; revalidação que confirma a vez sem exigir que o estado latente ainda a mostre) — a decidir com o dado do passo 2.

Nenhuma linha de produção alterada aqui. Evidência = `emitir_seats_2026-12-11.log` (no pacote 11/12).
