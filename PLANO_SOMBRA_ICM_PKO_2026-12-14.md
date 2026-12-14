# Sombra ICM+PKO (caça a bounty) — FIADA 2026-12-14

Ordem do Eduardo (14/12): PKO é o MAIOR ROI e o maior volume — esta frente corre em
PARALELO (não espera a S2). Spec Camille "ICM + PKO (caça a bounty) — COMPLETA" (§§1-6).
Fiado como **sidecar de ajuste em SOMBRA**: impacto ZERO na decisão viva, nada armado.

Irmão do sidecar da sombra do squeeze (`PLANO_SOMBRA_SQUEEZE_E_DIVERGENCIAS_2026-12-14.md`),
mesma disciplina: **sombra primeiro, homologação Camille, só então armar.**

---

## §1 — O que é

Em todo spot de modo **ICM/PKO** (`icm`/`pko`/`pko_icm`) com política amostrável
(`result['mix']`), o motor agora **registra**, ao lado da distribuição chipEV viva, a
distribuição **AJUSTADA por ICM/PKO** — sem mudar o que decide. `recommended`/`mix`/`sizing`
vivos **não são tocados**.

Cada registro grava:
- **política base** (`policy_base`) — a distribuição chipEV/gated do motor (o `mix`);
- **política ajustada** (`policy_adjusted`) — após os multiplicadores ICM/PKO;
- **os FATORES** (`factors`) — cada multiplicador DOCUMENTADO `{name, origin:'icm'|'bounty',
  value, reason, action}` — **nenhum ajuste invisível** (spec §6);
- **contexto** (`context`) — `rp`, `bounty_covers`, `bounty_pot_fraction`, `is_calloff`,
  `icm_pressure`, `has_bounty`, **`data_gap`** (gaps de dados nomeados, §5);
- **ação amostrada** (`sampled_action`) da política AJUSTADA sob uma **semente** reproduzível,
  e `sampled_base` da base (contraste);
- **semente** determinística por identidade do spot.

Append-only em `logs/shadow/icm_pko.jsonl`.

## §2 — O contrato do motor (spec §6, à risca)

spec chipEV → distribuição → **ajuste ICM/PKO como MULTIPLICADOR DOCUMENTADO** → lei do
comprometimento → sorteio → log com o ajuste explícito → auditoria de frequência **separando
spots com/sem bounty e com/sem pressão ICM**. Nenhum ajuste invisível, nenhum range novo
inventado — só reescala a distribuição que já existe.

**Precedência ratificada:** gate → **ICM como RESTRIÇÃO** → exploit. A base já vem
gated/exploit do motor (é o `mix`); a camada ICM/PKO entra POR CIMA, documentada.

## §3 — A semântica, como multiplicadores (spec §§1-3)

| Efeito | Regra | Multiplicador | Fonte |
|---|---|---|---|
| **ICM restrição** | perto de bolha/FT, comprometer custa caro | `<1` nos pesos de COMMIT (call/raise/all_in) | `icm_rp.risk_premium` |
| **ICM call-off** | call-off é a ação mais punida | penalidade EXTRA em `call` quando o spot é call-off | idem + `is_calloff` |
| **Bounty (cobrindo)** | só PARA QUEM COBRE o all-in do vilão | `>1` em `call`/`all_in` (coleta), cresce com (bounty÷pote) | `icm_rp.bounty_power` |
| **Bounty (sem cobrir)** | sem cobertura, bounty vale ZERO | `=1.0` neutro (volta ao chipEV/ICM) | `bounty_power.covers=False` |

Constantes (bounded, documentadas em `icm_pko_shadow.py`): `ICM_COMMIT_WEIGHT=2.0`,
`ICM_COMMIT_FLOOR=0.30`, `ICM_CALLOFF_EXTRA=0.75`, `BOUNTY_WIDEN_WEIGHT=1.0`,
`BOUNTY_WIDEN_CAP=2.0`. O módulo **consome** `icm_rp` (não duplica a matemática de ICM/bounty).

PKO×ICM (cedo bounty manda, tarde ICM manda): emerge dos próprios fatores — `risk_premium`
cresce com a fase (bolha/FT) e `bounty_power` decresce quando o pote cresce vs o bounty. A
transição por (bounty médio ÷ payout do salto) depende de dados de torneio (§5, gap).

## §4 — Arquivos

| Arquivo | Papel |
|---|---|
| `icm_pko_shadow.py` | sidecar puro: fatores ICM/PKO documentados, ajuste+renormalização, amostragem com semente, registro (nunca levanta, nunca altera o `result`) |
| `icm_pko_shadow_audit.py` | replay do auditor: realizada×política (base e ajustada) **separando bounty e pressão ICM** + relatório p/ homologação |
| `test_icm_pko_shadow.py` | 18 testes (gatilho por modo, ICM encolhe commit, call-off punido, bounty alarga coleta/neutro sem cobertura, gap nomeado, **impacto zero**, auditoria) |
| `preflop_advisor.py` | hook no `advise_from_reading`, no MESMO bloco de sombra (sob guard `PYTEST_CURRENT_TEST`), logo após o log do squeeze; best-effort próprio |

## §5 — GAP DE DADOS DECLARADO (spec §5 — "sem esses dados, esta spec é papel")

NÃO são dado estruturado do motor hoje (percepção a construir):
**bounty atual por jogador · cobertura · estrutura de bounty (split do buy-in) · jogadores
restantes · prize pool · próximos payouts (ICM)**.

Comportamento da sombra sob o gap: registra o baseline com os fatores de bounty **neutros
(1.0)** e marca `context.data_gap=['bounty', ...]`. O sidecar FUNCIONA em sombra mesmo assim —
loga o que dá, **nomeia o que falta**. O auditor conta os gaps por tipo.

**Dependência para ARMAR (bloqueio explícito):** Fase 0 do banco de mãos/HUD + **percepção de
bounty ao vivo** (valor do bounty por assento no cliente PPPoker/Suprema). Enquanto o
`data_gap` de bounty não zerar nos spots PKO, a parte de bounty da spec continua papel — o
S0 mede o COMPORTAMENTO (caçador × indiferente, call-off × bounty), a percepção entrega os
NÚMEROS ao vivo. A camada ICM (RP por fase) já funciona hoje (usa `stage`/stacks).

## §6 — Camada HUD/TAGS (spec §4 — medida na S0, não aqui)

Tags de perfil PKO ficam para a S0 (banco de mãos): **🟢 Caçador** (call-off mais largo com
bounty em jogo → nossos shoves de valor sobem, blefes caem, opens médios encolhem), **⚪
Indiferente** (joga freezeout → specs base sem ajuste), **🟡 Bot em PKO** (call-off de bot
mais largo que o field → seção PKO medida no banco), **🔴 Amigo/NVT** (anticolisão
SOBREPÕE a caça — nem iso nem call-off de bounty contra amigo marcado). Stats: call-off ×
cobertura/bounty, shove × cobertura, ≥100 mãos ou por ditado do Eduardo. **Pendência da S0**,
fora deste sidecar.

## §7 — Prova de fechamento da fase (homologação Camille)

1. Rodar sessão viva ICM/PKO com a sombra ligada (padrão) → popula `logs/shadow/icm_pko.jsonl`.
2. `python icm_pko_shadow_audit.py` → relatório: cobertura + gaps de dados nomeados; GERAL e
   os cortes **(a) com/sem bounty** e **(b) com/sem pressão ICM**, cada um com base chipEV ×
   ajustada e o **efeito do ajuste** por ação.
3. Entregar à Camille. Leitura esperada: sob pressão ICM o efeito ENCOLHE commit/call-off;
   com bounty (cobertura) ALARGA a coleta; `data_gaps != {}` = spec ainda papel nesses spots.
4. **Só depois** da homologação + do fechamento do gap de percepção de bounty esta frente é
   ARMADA. Até lá, tudo sombra.

## §8 — Pendências que só Eduardo/Camille decidem (LEI "nunca decido sozinho")

- **Calibração dos pesos** (`ICM_COMMIT_WEIGHT`, `ICM_CALLOFF_EXTRA`, `BOUNTY_WIDEN_*`): são
  valores de PARTIDA conservadores; a magnitude final sai da homologação sobre spots reais.
- **Estrutura de bounty por torneio** (split 50/50, 75/25…): parâmetro lido dos dados, nunca
  chutado (spec §1) — depende da percepção/entrada, não inventar.
- **Iso pra caçar / overcall que divide o bounty** (spec §3): a INTENÇÃO está na spec; o
  sizing é governado pelas specs de squeeze/3bet. Fica para quando aquelas fases armarem —
  não se arma iso-caça isolado aqui.
