# HOMOLOGAÇÃO — família `cbet_oop` (pós-flop) — 2026-12-15

**Commit:** `4f6b531` (`fix(postflop): range-bet OOP vazava e pisava o check -> cbet_oop`).
**Status:** SHADOW (`validated=False`) — **devido à homologação da Camille ANTES de qualquer sessão armada de estratégia pós-flop.** NÃO bloqueia o spot de execução pré-flop desta sessão (pré-flop ≠ pós-flop).
**Régua:** `scorecard_guia_posflop.py` (× corpus guia 1826) + solver IP (`postflop_homologation`/`homologate_srp`, BTN vs BB 25/40/100bb). Regressão: `test_postflop_cbet_oop_rangebet.py`.

## 1. Diagnóstico (a classificação pedida: passividade × artefato × freio correto)
`cbet_oop` era **a pior família do scorecard original (56,7%)**. Diagnóstico = **SOBRE-AGRESSÃO OOP** — nem passividade, nem artefato de régua, nem freio correto. O advisor estava **apostando OOP onde devia checar**: com o hero OOP (ex. CO vs BTN) em board onde deveria rodar a check-range, saía c-bet.

## 2. Causa-raiz (bug de implementação ≠ intenção declarada)
O pós-processador `_apply_postflop_overrides` chama `postflop_rangebet_shadow.rangebet_verdict`, cujo override se declara **"PFR EM POSIÇÃO"** (`RANGEBET_CBET_SMALL`). Mas ele só checava se `cbet_freq_vs_bb(hero_pos)` **existe** (CO tem freq) — **não se o hero estava de fato IP**. Logo, com hero OOP mas numa posição que *tem* freq de c-bet, o override **pisava o check OOP do núcleo** (gate `CBET_OOP_CHECK_MARGINAL`, :1056) e re-promovia a c-bet. É **bug (implementação ≠ intenção "em posição")**, não exploit — consertar casa o design declarado.

## 3. Recorte cirúrgico
Threadar a posição real do hero ao override:
- `_apply_postflop_overrides(..., hero_in_position=None)`;
- o override de range-bet só dispara quando **`hero_in_position is not False`** (IP ou desconhecido intactos; bloqueado só quando **provadamente OOP**);
- o wrapper `advise_postflop` computa `hip = _hero_in_position(ts.get('positions'))` (vivo = confiável via `protobuf_state`/positions) e o repassa.

Nada de novo size, nada de nova linha de agressão — só **deixa de pisar** o check OOP que o núcleo já produzia.

## 4. Réguas — antes → depois
| régua | antes → depois |
|---|---|
| **`cbet_oop` (guia)** | **56,7% → 83,7%** |
| geral (scorecard) | 62,9% → **64,1%** |
| **solver IP (25 / 40 / 100bb)** | **INALTERADO** (IP preservado — o override só é bloqueado quando OOP) |

## 5. Preservações provadas
- **IP intacto:** BTN(IP) com air em board seco **segue apostando** (c-bet pequeno IP). Solver IP inalterado.
- **L1 board seco pró-PFR (Eduardo 30/11) preservado:** a iniciativa/c-bet de board seco **em posição** não foi tocada.
- OOP air/underpair volta a **checar** (check-range OOP restabelecida).

## 6. Regressão (fresca, 15/12)
`test_postflop_cbet_oop_rangebet.py` — **3 passed**: OOP air checa; OOP underpair checa; IP air aposta.

## 7. Flips (sentido do conserto)
Os flips são **BET→CHECK apenas OOP** (remoção da sobre-agressão); nenhum flip IP. O consenso guia×solver pró-check-range OOP governa; a agressão IP (onde ambas as refs apostam) fica intocada.

## 8. Pendência
SHADOW até a homologação da Camille. Pela sequência fixada por ela: este relatório é **devido e homologado antes de qualquer OUTRA sessão armada**; o spot de execução **pré-flop** desta sessão não depende dele.
