# Homologação PÓS-FLOP — qualidade do `advise_postflop` vs referências (2026-12-15)

**Objetivo:** o pós-flop **não está bloqueado** — quando armado, o Henrique decide E age pós-flop;
`validated=False` (`suprema_state.py:755`) é **rótulo de sombra/auditoria**, não gate de execução
(provado: `suprema_agente.py:412` passa `validated` só ao `shadow.observe`, nunca ao gate de clique;
o gate é `execution_allowed()`). Logo este item é de **HOMOLOGAÇÃO/qualidade**: medir quão boas são as
decisões pós-flop contra referência e expor os leaks sistemáticos, pra a Camille decidir o que corrigir
e tirar o `validated=False`. Tudo **offline, não executa, não arma**.

**Método (suíte já existente, reusada):**
- `scorecard_guia_posflop.py` — `advise_postflop` × **corpus do guia do Eduardo** (1826 ex, `fixtures/guia_posflop_fixtures.json`).
- `postflop_homologation.py` / `homologate_srp.py` — `advise_postflop` × **solver** (packs `strategy_data/postflop_solver/btn_vs_bb_25/40/100.json`), combo-a-combo no nó de c-bet do flop.

---

## 1. vs CORPUS DO GUIA (1826 ex) — concordância 61,9%

- **Geral: 1130/1826 = 61,9%** (baldes AGGRO/CHECK/CALL/FOLD). Advisor ABSTAIN = 0.
- **Leak central = PASSIVIDADE: AGGRO virou check/fold em 218/830 = 26,3%.** Matriz: guia-AGGRO → advisor **CHECK 213**, CALL 7, FOLD 5.

| por ação do guia | % | | por família | % |
|---|---|---|---|---|
| all_in | 89,7% | | delayed_cbet | 78,4% |
| fold | 73,7% | | multiway | 75,6% |
| bet | 72,3% | | cbet_ip | 71,8% |
| raise | 71,4% | | probe | 70,1% |
| check | 64,4% | | blind_war | 70,3% |
| **check_fold** | 54,1% | | triple_barrel | 61,2% |
| **check_call** | 43,2% | | **cbet_oop** | **56,7%** |
| **check_raise** | **31,7%** | | float | 57,4% |
| **call** | **28,4%** | | **bluff_catch** | **43,4%** |

- Por street: FLOP 60,2% · TURN 64,4% · RIVER 64,0%.
- Exemplos nomeados do leak de passividade (advisor **checa** onde o guia **aposta**):
  - RIVER valor fino `bet_check_bet`: `Jd8s3dTd3s` Th7h (two_pair), `Qd3h2hAc2d` KdQc (two_pair) → advisor **check**.
  - `blind_war` FLOP c-bet: `7d5c4d` 7s4c (two_pair), `Kh9h6h` Td4s (exploit SB) → advisor **check**.
  - `float` FLOP raise-semiblefe: `Ad8d2d` 6s6d, `9h3h2h` 4s4h (combo draw) → advisor **fold**.

## 2. vs SOLVER (nó c-bet flop, BTN×BB) — 70–74%

| pack | concordância | decisivo (solver ≥80%) |
|---|---|---|
| 25bb | 72,4% | 81,1% |
| 40bb | 74,0% | 78,9% |
| 100bb | 70,6% | 79,9% |

Leaks nos **dois sentidos** (25bb, confusão bet→bet 33498, bet→check 5971, check→bet 8250, check→check 3841):
- **Passivo** (heur **checa**, solver **aposta**): **board pareado 2920**, overcards 1103, top_pair 458, overpair 414.
- **Agressivo demais** (heur **aposta**, solver **checa**): **air 3032**, overcards 1676, underpair 1097, second_pair 932.

---

## 3. TENSÃO entre as referências (decisão da Camille)

O **guia (exploit do Eduardo)** pede **MAIS agressão**; o **solver (GTO)** pede **MENOS blefe de air**.
Nos spots **marginais/air** elas se **contradizem** — corrigir "pro guia" aumenta o blefe que o solver
condena, e vice-versa. Isso é uma escolha de **autoridade/filosofia** (exploit vs GTO), não um bug.

**Onde as duas CONCORDAM: valor feito.** two_pair/top_pair em river/board seco → **ambas apostam**, e o
advisor **checa**. Esse é o leak **inequívoco, de maior confiança e menor risco de spew**.

## 4. Leaks priorizados (pra homologação)

- **P0 (as 2 refs concordam) — passividade com VALOR FEITO:** advisor checa two_pair/top_pair/overpair
  onde guia E solver apostam (river valor fino, c-bet de proteção). EV perdido claro, risco de spew baixo.
  Primeiro alvo de conserto.
- **P1 — CALL/bluff-catch (28% vs guia) e check_raise (32%):** o advisor não paga/não check-raisa onde o
  guia ensina. Família `bluff_catch 43%`, `cbet_oop 57%`. Precisa decisão de quanto seguir o exploit.
- **P2 (refs divergem) — air/marginal:** guia quer c-bet de air; solver quer check. **Fork exploit×GTO —
  decisão da Camille** antes de qualquer ajuste; não mexer sem veredito.

## 5. Natureza do conserto
Cada ajuste mexe na HEURÍSTICA (`postflop_advisor.py`) = mudança de estratégia → **homologação da Camille +
regressão** (este scorecard é a régua antes/depois). Nada aqui arma nada. A ponte pós-flop
(`advise_postflop`+`postflop_sizing.enforce`) já está commitada (`a72ce2b`); o `validated=False` sai quando
a Camille homologar o nível de concordância aceitável.

**Recomendação:** começar pelo **P0 (valor feito)** — ganho claro, consenso das duas referências, baixo risco —
com o scorecard como régua antes/depois; segurar P1/P2 até o veredito exploit×GTO da Camille.
