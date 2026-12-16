# Investigação — "morte" pós-flop do suprema_agente (FASE 5, 15/12) — para Camille

**Escopo:** log DESTA sessão (preservado em `evidence_fase5_2026-12-15/`: `agente_armed.out` 444 linhas,
`suprema_raw.jsonl` 769 frames). Mesa `14625_51737450_15`. **Hero = seat 8, uid 1754193.** Sem conserto — só a
causa nomeada, classificada, com a linha que prova.

## Método
Sinal-verdade de "de quem é a vez" = evento `prompt` do protocolo (`msg.event=="prompt"`): quando
`data.gamer_prompt` traz ações `true` (fold/check/call/raise/all_in/bet) é a **vez REAL do hero** com aquelas
opções; quando zera, é fim de vez. Alinhei cada **VEZ-ON real** com o **CLIQUE** do agente (stdout) e medi a
latência, separando pré-flop × pós-flop.

## Tabela (latência vez-real → clique do agente)
| clique | rua | ação | vez-ON real | latência |
|---|---|---|---|---|
| 22:17:12→13 | PRE | call | 22:17:12 | **1s** |
| 22:18:16→20 | PRE | raise | 22:18:16 | **4s** |
| 22:17:44→50 | TURN | raise | 22:17:44 | 6s |
| 22:18:46→51 | FLOP | check | 22:18:46 | 5s |
| **22:19:21 → 22:20:09** | **TURN** | **check** | **22:19:21** | **48s** |
| **22:22:10 → 22:22:30** | **TURN** | **check** | **22:22:10** | **20s** |
| 22:20:33→40 | RIVER | check | 22:20:33 | 7s |

**Padrão:** pré-flop a vez é reconhecida em **1–5s**; pós-flop **estoura** — turn reconhecido **48s** e **20s**
depois de a vez já existir. Prova direta (turn de 48s):
- RAW: `ts 22:19:21  event=prompt  gamer_prompt={fold,check,all_in,bet}  (hero seat8)` ← a vez do hero no turn já estava aberta.
- STDOUT: `22:20:07 >>> POS ... board=['Jc','Td','8d','Kh'] ... CÉREBRO=check` → `22:20:09 CLIQUE check` ← o agente só **enxergou** o turn 46s depois.

## Causa nomeada + classificação (percepção × decisão × execução)

**CAUSA = PERCEPÇÃO — a detecção da vez do hero NO PÓS-FLOP tem latência de dezenas de segundos.** O agente
leva ~20–48s para registrar o `prompt` de ação pós-flop que já existia no protocolo. Num time bank de ~10–30s
isso **estoura a vez** → o hero bate/foldar no automático do cliente / fica "congelado" = a "morte pós-flop"
que o Eduardo viu.

**Descarta as outras duas hipóteses:**
- **Roteamento (decisão): NÃO é a causa.** Toda decisão pós-flop foi **produzida e roteada ao clique**
  (`CÉREBRO=check/raise` → `CLIQUE … clicked:True`). Não houve abstenção nomeada, exceção nem silêncio entre
  `advise_postflop` e o clique.
- **Think floor: NÃO é o locus.** O bucket de think foi pequeno (1.6–5.0s) — no clique que atrasou 48s o
  `think=1.7s`. Ou seja, **o atraso NÃO está no think** (nem loop nem espera indevida do piso); está **a montante,
  na percepção/leitura do prompt**. (O piso ≥3s pós-flop inclusive **não** foi aplicado — fato à parte, já
  reportado — mas não é a causa da morte.)

**Mecanismo a inspecionar no componente de PERCEPÇÃO (o conserto é desse componente e passa pela homologação da
Camille):** por que o leitor pós-flop demora dezenas de segundos a reconhecer a vez — loop de emit/auto_emit
travando entre frames? revalidador exigindo "prova positiva de fim de vez" e re-lendo percepção velha sem
sucesso? o `prompt` pós-flop chega num formato de frame que o parser não casa de imediato (vs o pré-flop)? O log
condena a **percepção**; a discriminação fina entre essas sub-causas é o próximo passo, dentro desse componente.

## Caveat honesto sobre "check fora da vez"
Nos 769 frames, **todo clique teve um `gamer_prompt` ativo antes** — não consegui provar um clique com a vez já
zerada (os "off" que aparecem são o clear **pós-ação**, e o skew de relógio stdout×raw impede ordenar no
sub-segundo). O que está **provado** é a **latência severa**; com o time bank curto, o clique cai muito atrasado
(perto/depois do estouro), o que explica a aparência de "fora da vez"/"congelou". Não afirmo out-of-turn estrito
sem a prova — fica como observação, não como causa.

## Estado
Sessão encerrada por **Ctrl+Alt+D do Eduardo** (parada LIMPA → unload+detach do Frida; **sem hook pendurado**).
Agente fora (0 processos). Log preservado. Nenhum conserto aplicado.
