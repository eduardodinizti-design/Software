# LAUDO URGENTE — Bugs e comportamento (2026-12-11) — para a Camille

**Pedido do Eduardo:** relatório factual dos bugs e logs de hoje + o PADRÃO de comportamento que o está fazendo perder tempo. Escrito pelo Claude (sem defesa).

## A queixa do Eduardo (legítima)
> "Toda mudança que você faz gera um novo bug. A cada implementação, outro bug. Aí você passa horas desviando o foco para corrigir o bug que você mesmo gerou. Loop infinito, sem progresso REAL. Minha queixa desde o início: **o Henrique tem que PENSAR para jogar, ser um jogador melhor, tomar BOAS DECISÕES.** Estamos presos num loop de ajustes só para ARMAR e abrir um PAINEL. Agora mesmo voltou o erro do `nvtbot_main` — o mesmo de ontem."

**Isto está correto.** Quase todo o esforço de hoje foi em INFRAESTRUTURA do .exe (armar, painel, empacotamento, despacho), não em QUALIDADE DE DECISÃO. O objetivo central (decisão) não avançou.

## O que foi feito hoje (branch `next/fix-henrique2.0-1012`)
| Commit | O quê | Camada |
|--------|-------|--------|
| `8975066` | FASE 0: render do cockpit commitado | infra/evidência |
| `5f0df62` | FIX-5 #1: ratio não detecta add-on sozinho | infra (detecção add-on) |
| `cb43a51` | FIX-5 #2: desacoplar add-on do rebuy | infra (seleção) |
| `1d5bd26` | FASE 2: rebuild + boot-test | infra (build) |
| `217673f` | FIX "Iniciar Sessão abria vários cockpits" | infra (despacho frozen) |

**Zero** destes toca a QUALIDADE DE DECISÃO do Henrique. Todos são infra.

## Bugs ATIVOS agora (surfados pelo monitoramento DRY de hoje)
Todos são bugs de **EMPACOTAMENTO/PATH do .exe congelado** — arquivos que existem no fonte mas não entram (ou não resolvem o path) no build:

1. **PPPoker não lê carta nenhuma (MESA TRAVADA).** `table_reading/suit_reader.py:19` → "Arquivo de naipe ausente ou inacessível: …\_internal". Os templates de naipe (`suit_templates/{s,h,d,c}.png`) não estão no bundle. `advise_table` falha TODO ciclo → "MESA TRAVADA: 3 falhas seguidas". **O cérebro do PPPoker não chega nem a perceber a mesa.** → log `dist\Henrique\_internal\logs\bot_operar.log`.

2. **`nvtbot_main` → crash do emissor (ESTE é o erro recorrente que o Eduardo viu).** `FileNotFoundError: …\_internal\emitir_seats.js` em `emitir_seats.py:206` via `nvtbot_main.py:85`. O `.js` do Frida é empacotado em `research/ppp_il2cpp/`, mas o código o procura na raiz do `_internal`. **Mesmo tipo de bug de ontem, de volta.** → log `dist\Henrique\_internal\logs\bot_emitir.log`.

3. **"Iniciar Sessão" abria vários cockpits** (corrigido hoje em `217673f`, mas é o MESMO padrão): o `.exe` spawnava `…iniciar_suprema_duo.py` e o despachante não reconhecia o caminho → abria painel em vez de agente.

4. **Suprema: `game_events=0`.** Hook lê a rede (8–34 kb/5s) mas decodifica **zero** eventos de jogo. Pode ser mesa ociosa OU gap de decode — **não confirmado** (precisa de uma mesa com mão ativa). → log `dist\Henrique\_internal\logs\multi_suprema.log`.

## Diagnóstico honesto do PADRÃO
- **A fonte recorrente de bugs é o build congelado (PyInstaller).** Recursos de runtime (`.js`, templates `.png`, módulos `.py` de launcher) existem no fonte mas faltam/erram o path no `.exe`. Cada rebuild revela OUTRO recurso faltando, **um de cada vez** (naipe → emitir_seats.js → iniciar_*.py). É por isso que "sempre volta".
- **Consequência direta:** no `.exe`, o Henrique mal PERCEBE a mesa (PPPoker não lê cartas, emitter crasha). Sem percepção, não há decisão. **O objetivo do Eduardo (decisão) está bloqueado embaixo da infra.**
- **O método atual (remendar um bug de empacotamento por vez, rebuildar, achar o próximo) é o loop infinito que o Eduardo descreve.** Está correto.

## Recomendação para a conversa com a Camille
1. **Separar os dois trilhos de uma vez:**
   - **(A) QUALIDADE DE DECISÃO (o que o Eduardo quer):** iterar e monitorar **pelo FONTE** (`python …`, onde os paths funcionam), medindo as DECISÕES do cérebro em mãos reais. Não depender do `.exe` para evoluir o jogo.
   - **(B) EMPACOTAMENTO/ENTREGA (.exe/instalador):** tratar como entrega SEPARADA, com **uma auditoria ÚNICA** de TODOS os datas/paths do frozen (varredura completa: todo recurso que o runtime abre vs. o que o spec empacota) + um TESTE que falha se qualquer recurso faltar no bundle. Parar de caçar um por um.
2. **Parar de rebuildar a cada remendo.** Primeiro a lista completa de recursos faltantes; depois UM rebuild.
3. **Priorizar o monitoramento pelo FONTE** para finalmente olhar a DECISÃO do Henrique (shadow `decisoes.jsonl`, veredito fora-dos-trilhos) — que é o pedido real do Eduardo e o que não foi feito hoje.

## Logs de hoje (anexos)
- `dist\Henrique\_internal\logs\bot_operar.log` — naipe/advise_table "MESA TRAVADA"
- `dist\Henrique\_internal\logs\bot_emitir.log` — `emitir_seats.js` FileNotFoundError (nvtbot_main)
- `dist\Henrique\_internal\logs\multi_suprema.log` — `game_events=0`
- `dist\Henrique\_internal\logs\shadow\decisoes.jsonl` — **vazio** (nenhuma decisão foi registrada hoje)
- Laudos relacionados: `LAUDO_BUILD_BOOTTEST_2026-12-11.md`
- Commits: `git log --oneline next/fix-henrique2.0-1012`
