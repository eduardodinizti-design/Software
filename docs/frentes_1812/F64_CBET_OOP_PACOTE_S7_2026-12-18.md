# F64 — PACOTE §7 · família **cbet-OOP** (c-bet do PFR FORA DE POSIÇÃO) — CENSO

**Data:** 2026-12-18 · **Jogador:** Henrique · **Dono:** Eduardo · **Auditora:** Camille
**Frente:** F64 — ataque offline às 7 famílias do pós-flop · **Branch:** `frente/f64-cbet-oop` (base `7cc2345`)
**Sidecar:** `cbet_oop_shadow.py` (+ `cbet_oop_shadow_audit.py`, introduzido em `d4e57ff`)
**Estado:** CENSO offline/read-only. **Nada arma, nada mergeia, nada toca a linha viva/sessão/pack.**

> Censo = medir o que o motor já faz vs a ação ENSINADA do guia, pela **régua homologada**
> (solver/guia nos marginais · agressão extra OOP só com **PORTÃO DE VILÃO** · freio vs
> station/desconhecido). **Não é implementar estratégia nova.**

---

## 0. Como reproduzir (determinístico, read-only)

```
python cbet_oop_shadow_audit.py --census
python -I -m pytest test_cbet_oop_shadow.py -q        # 25 passed
```

O censo replaya os nós **cbet-OOP de LÍDER no FLOP** do corpus curado
(`fixtures/guia_posflop_fixtures.json`, seção `cbet_oop`) pela decisão **viva**
(`postflop_advisor.advise_postflop`), passa cada resultado pelo **sidecar**
(`cbet_oop_shadow.is_cbet_oop_spot` / `build_record`) e classifica a divergência contra a
ação ensinada do guia pela régua. O sidecar é o **instrumento** (detecção OOP + textura +
`hand_class` + política massa-pontual); não altera a decisão viva (invariância byte-a-byte
provada nos testes do próprio sidecar).

## 1. O que é a família e o que o censo mede

Nó: **PFR c-beta no FLOP, FORA de posição (OOP), liderando** (`to_call==0`, hero **não** age
por último, `aggressor=='hero'`). É **c-bet, não donk** (o hero é o agressor pré-flop). O motor
é a disciplina de check-range OOP homologada (15/12, `CBET_OOP_CHECK_MARGINAL` + carve-out L1
`CBET_OOP_DRY_BOARD_L1`): checa marginais OOP, aposta valor forte / draw forte / board seco L1.

**Ação viva × recomendação do sidecar:** o motor pós-flop é determinístico → a política do
sidecar é **massa pontual** (`policy_kind='point_mass'`): a recomendação do sidecar **é** a
decisão viva, por construção. Logo o eixo de concordância com interesse é **viva × GUIA**
(ensino homologado), classificada pela régua.

## 2. Censo — números

| métrica | valor |
|---|---|
| nós `cbet_oop`/FLOP no corpus | **104** (leader `to_call==0`: **100**) |
| spots c-bet OOP confirmados (`is_cbet_oop_spot`) | **100** (4 descartados: facing/IP/posição incerta) |
| decisão viva | **check 59 · bet 41** |
| abstenções do motor (buraco de cobertura) | **0** — motor opina em 100% dos spots |
| exceções do hook (fail-closed) | **0** |
| **CONCORDÂNCIA viva × guia** (balde AGGRO/CHECK/CALL/FOLD) | **83/100 = 83,0%** |

**83,0% bate a régua histórica da homologação** (`cbet_oop` 56,7% → **83,7%**, +27pp, 15/12) —
o censo confirma o **resíduo homologado**, não uma regressão. Os 41 bets e 59 checks vivos são
idênticos à foto do §7 da F23 (coerência entre fronts).

### 2.1 Divergências pela RÉGUA HOMOLOGADA — contagem por tipo (17 total)

| tipo (régua) | n | leitura |
|---|---:|---|
| `sobreagressao_valor_sem_portao` | **6** | motor **aposta valor** (top_pair+/overpair/two_pair) onde o guia `check_call` OOP (pot-control). Valor fino sem read. |
| `sobreagressao_semibluff_sem_portao` | **4** | motor **aposta draw forte** (flush-draw/OESD, 8–9 outs) onde o guia `check_call`. Semi-blefe OOP sem read. |
| `sobreagressao_ar_sem_portao_vs_checkfold` | **3** | motor **aposta AR/overcards** onde o guia **`check_fold`**. É o mais agudo da régua (blefe OOP que o guia desiste). |
| `sobreagressao_ar_sem_portao` | **1** | motor aposta AR onde o guia `check_call` (A-high backdoor). |
| `freio_oop_conforme_regua` | **3** | motor **CHECA onde o guia aposta** → **freio** (conforme a régua: freio vs station/desconhecido). Não é leak. |
| `overfold` (guia CALL / motor FOLD) | **0** | — |
| `abstencao_motor` | **0** | — sem buraco de cobertura |

**Soma: 14 sobre-agressão (motor aposta onde o guia freia) + 3 freio = 17.** Todas no eixo
**AGGRO↔CHECK** — nenhuma tocou CALL/FOLD (coerente com nó de líder: a ação imediata OOP é
bet×check).

### 2.2 Por textura e por tier (concorda/total)

| textura | conc./total | | tier da mão | conc./total |
|---|---|---|---|---|
| dry | 18/20 | | valor (top_pair+) | 27/34 |
| wet | 58/71 | | semibluff (draw forte) | 5/9 |
| paired | 7/9 | | ar | 51/57 (56/57 fora do vs_checkfold) |

A sobre-agressão concentra em **wet** (12 das 14) e em **valor/semibluff** — o motor estende
valor/semi-blefe OOP em board molhado onde o ensino prefere pot-control; o guia só **folda**
(`check_fold`) em 3 spots de AR puro, e aí o motor aposta = os 3 spots de maior atrito.

### 2.3 Os 17 spots divergentes (itemizados)

```
board=QcJd5h hero=Ah8h guia=check_call  motor=bet   tier=ar        outs=0  sobreagressao_ar_sem_portao
board=Jc9s7c hero=QsJh guia=bet         motor=check tier=valor     outs=0  freio_oop_conforme_regua
board=Jh9h4h hero=KhKc guia=check_call  motor=bet   tier=valor     outs=9  sobreagressao_valor_sem_portao
board=Kh2s2h hero=Th9h guia=check_call  motor=bet   tier=semibluff outs=9  sobreagressao_semibluff_sem_portao
board=Th7h6d hero=Kc8c guia=bet         motor=check tier=ar        outs=4  freio_oop_conforme_regua
board=AsKsJs hero=8s8c guia=check_call  motor=bet   tier=semibluff outs=9  sobreagressao_semibluff_sem_portao
board=8c7s7d hero=Th9h guia=check_call  motor=bet   tier=semibluff outs=8  sobreagressao_semibluff_sem_portao
board=As9d2d hero=AdTc guia=check_call  motor=bet   tier=valor     outs=0  sobreagressao_valor_sem_portao
board=Ac7s6c hero=QcJh guia=check_fold  motor=bet   tier=ar        outs=0  sobreagressao_ar_sem_portao_vs_checkfold
board=KdQc5c hero=Th9h guia=check_fold  motor=bet   tier=ar        outs=4  sobreagressao_ar_sem_portao_vs_checkfold
board=JcTsTd hero=As4s guia=bet         motor=check tier=ar        outs=0  freio_oop_conforme_regua
board=Kc8h8c hero=Ks7s guia=check_call  motor=bet   tier=valor     outs=0  sobreagressao_valor_sem_portao
board=8d6d4d hero=9s9h guia=check_call  motor=bet   tier=valor     outs=0  sobreagressao_valor_sem_portao
board=Ks9d6d hero=KdTh guia=check_call  motor=bet   tier=valor     outs=0  sobreagressao_valor_sem_portao
board=Ts9s2h hero=AdKs guia=check_fold  motor=bet   tier=ar        outs=0  sobreagressao_ar_sem_portao_vs_checkfold
board=Ad9d3d hero=2d2c guia=check_call  motor=bet   tier=semibluff outs=9  sobreagressao_semibluff_sem_portao
board=Qh3s2d hero=QcTs guia=check_call  motor=bet   tier=valor     outs=0  sobreagressao_valor_sem_portao
```

## 3. Divergências sob a régua — veredito por tipo

- **Freio OOP (3)** — motor checa onde o guia aposta: **conforme a régua** (freio vs
  station/desconhecido). **Não é leak.** São top_pair fino / AR+gutshot / board pareado — o
  motor preferir o check OOP sem read é defensável.
- **Sobre-agressão de VALOR sem portão (6)** — valor fino/médio OOP (KK overpair, two_pair,
  top_pair) apostado onde o guia faz pot-control `check_call`. A régua diz **agressão extra OOP
  só com PORTÃO DE VILÃO**; offline **não há read** → o ensino (check_call) é a linha
  régua-segura. **Com** tag/`villain_stats` de vilão fit-or-fold, o bet de valor se legitima.
  Pendência de **dados** (portão), não de código.
- **Sobre-agressão de SEMI-BLEFE sem portão (4)** — draw forte (8–9 outs) apostado OOP. Mesma
  régua: o semi-blefe tem equity, mas OOP sem read o ensino freia. Atrito **brando**.
- **Sobre-agressão de AR sem portão (1 + 3 vs check_fold = 4)** — o grupo mais agudo: motor
  aposta AR/overcards onde o guia **desiste** (`check_fold`) em 3 spots. É o candidato real a
  **leak de blefe OOP sem portão** — exatamente o que a régua freia. **Não é conserto desta
  frente** (censo); fica **nomeado** para adjudicação da Camille.

## 4. Causa-raiz (nomeada, sem conserto)

A sobre-agressão OOP remanescente vem do **motor estender bet OOP em board molhado** sem exigir
portão de vilão: a disciplina `CBET_OOP_CHECK_MARGINAL` (homologada 15/12) freia **ar/underpair
/top-pair fraco**, mas (a) **valor fino e draws fortes** ficam fora do freio (apostam OOP) e (b)
o carve-out L1 e a extensão de valor não consultam `villain_stats`/tags antes de apostar. Onde o
guia manda `check_fold` (AR puro, 3 spots), o motor ainda aposta → é o atrito a resolver primeiro.
**Localização:** `postflop_advisor.advise_postflop` (gate OOP + carve-out L1) — **read-only nesta
frente**, não editado.

## 5. Pendência exata (o que falta — §7 → Camille/Eduardo)

1. **Portão de vilão (F11 tags/`villain_stats`):** legitimar a agressão extra OOP só quando há
   read fit-or-fold; sem read, cair no ensino (`check`/`check_call`). Isso recolhe as 6 valor +
   4 semi-blefe + 1 ar como **pendência de dados**, não de régua.
2. **AR vs `check_fold` (3 spots):** adjudicar se o freio OOP deve incluir AR puro em board
   molhado onde o ensino desiste — candidato a estreitar o carve-out de bet OOP. **Decisão da
   Camille** (fonte vs patch).
3. **Frames da SESSÃO REAL (17–18/12) — NÃO MEDIDO nesta frente.** Os logs `logs/suprema_raw/
   suprema_c0_2026-12-{17,18}.jsonl` são **dumps de protocolo** (`updateseat`/`prompt`), não
   registros de decisão pós-flop — não há `cbet_oop` estruturado a extrair sem reencenar a
   sessão (fechado: a sessão de prova está **em curso**, fence absoluto). Censo da taxa **da
   própria sessão** fica pendente de rodar o agente com `NVT_CBET_OOP_SHADOW` ligado (sidecar já
   grava por spot) → se auto-prova no `cbet_oop.jsonl`. **Sinalizado, não assumido.**

## 6. Testes

`python -I -m pytest test_cbet_oop_shadow.py -q` → **25 passed** (20 do sidecar: detecção,
massa-pontual, fail-closed, kill-switch, invariância byte-a-byte, abstenção/mapa de cobertura,
auditoria + **5 do censo**: trava `n_spots=100`, `check59/bet41`, concordância `83/100`,
contagem por tipo da régua `6/4/3/1/3`, 0 overfold, 0 abstenção).

## 7. Flip/arme

**Nada arma. Nada mergeia.** Censo volta pra Camille ler o diff e o Eduardo decidir. A disciplina
cbet-OOP já **dirige** a `recommended` (homologada 15/12), mas **não clica**; o arme do pós-flop
e qualquer alargamento (portão de vilão, estreitar bet OOP) são **decisão do Eduardo**.
