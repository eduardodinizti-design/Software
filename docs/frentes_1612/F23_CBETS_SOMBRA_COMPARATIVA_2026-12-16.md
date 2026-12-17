# F23 — CBETS EM SOMBRA COMPARATIVA (relatório da frente)

**Data:** 2026-12-16 · **Jogador:** Henrique · **Dono:** Eduardo · **Auditora:** Camille
**Branch:** `frente/f23-cbets-sombra-s7` (base no baseline integrado `7bd530e`)
**Superfície (Regra 9):** DONO ÚNICO do **seam de sombra pós-flop** (mesmo `if _board:` do F18) +
sidecar novo `cbet_shadow_live.py` + log próprio `logs/shadow/cbet_shadow.jsonl`. **Nada no pré-flop (F19).**

---

## 1. Entrega
Sombra **comparativa viva** (só-log, padrão F18) das duas famílias de c-bet do mapa F22, dono único do seam:
- **cbet-IP**: motores SOLVER (`solver_cbet_shadow`, BTN-vs-BB 25bb) + TEORIA (`postflop_cbet_bb`, c-bet vs BB).
- **cbet-OOP**: DISCIPLINA de check-range OOP (núcleo, homolog. 15/12) × contrafactual NAIVE (bug pré-fix).

Grava 1 linha/spot **por família** com a recomendação de cada motor, a decisão viva, e as classes de divergência.
**Dois pacotes §7** (docs irmãos nesta pasta): `F23_CBET_IP_PACOTE_S7_...` e `F23_CBET_OOP_PACOTE_S7_...`.

## 2. Como liga (wiring)
Em `suprema_agente.py`, dentro do seam de sombra pós-flop já existente (onde `postflop_antispew`/`rangebet`/
`of1_shadow_live` rodam), **gated em `if _board:`** (pós-flop only). **+11 linhas**: uma chamada a
`cbet_shadow_live.observe_live(advice, _sd, table=room, hand_id=...)`, dentro do try/except do seam. A lógica toda
vive no módulo novo. O **plano já foi calculado ANTES** do hook (`assistir_suprema.make_on_state`) → invariância
estrutural.

## 3. Invariância byte-a-byte (CERCA DURA)
`python cbet_shadow_live.py --invariance` → **OK** nos dois nós (IP e OOP); kill-switch `NVT_CBET_SHADOW=off` →
`observe_live` devolve `[]`. `observe_live` não toca `recommended`/`sizing`/`plan`/`caveats`. Reforço em testes
(JSON ordenado idêntico + `== snapshot`; nenhum campo de sombra injetado no advice).

## 4. Divergência medida (corpus do guia + oráculo offline)
- **cbet-IP** (117 spots): teoria×live **90,6%** (11 `check_vs_bet`, advisor conservador em board de perigo);
  solver engajou **40/117**, solver×live **80%** (32 ✓ / 5 bet-vs-check / 3 check-vs-bet). Oráculo offline (F3):
  **73,47% / 82,62% decisivo**.
- **cbet-OOP** (100 spots): disciplina×live **100% concorda** (a disciplina **é** a decisão viva — já governa como
  shadow); disciplina×naive **59% `check_vs_bet`** = a sobre-agressão OOP removida (régua histórica **+27pp**,
  56,7%→83,7%).
- **Sessão viva real: NÃO MEDIDO** (sem sessão armada; dump 15/12 é MTT profundo, o pacote 25bb HU não engajou).
  Infra viva pronta e provada.

## 5. Arquivos tocados (decisão/clique/pré-flop intocados)
- **NOVO** `cbet_shadow_live.py` — sidecar read-only + 2 motores IP + motor OOP + log próprio + CLI.
- **NOVO** `test_cbet_shadow_live.py` — 19 testes (invariância, domínio IP/OOP, divergência, kill-switch, dedup,
  corpus).
- **NOVO** docs §7 (×2) + este relatório.
- **`suprema_agente.py`** — **+11 linhas**, só no seam `if _board:`. **Nada** em decisão/plano/clique/executor nem
  `decisoes.jsonl`. `git diff --stat`: `1 file changed, 11 insertions(+)`.

## 6. Testes / compile
`py_compile` suprema_agente/cbet_shadow_live OK · `test_cbet_shadow_live` 19/19 · regressão
of1/suprema_agente/operar_postflop_route/anticollision/solver_cbet_shadow/postflop_cbet_bb — todos verdes
(69 no recorte F23 + relacionados).

## 7. Flip/arme
Nada arma. Os dois pacotes §7 voltam pro **Eduardo** decidir. Merge gated na homologação da **Camille**.
