# F65 — ICM/PKO PÓS-FLOP · Pacote §7 (censo + calibração)

**Frente:** F65 (ataque offline às 7 famílias do pós-flop) · **Base:** spec F24 + shadow F25
(greenfield — ver F22 §row 3). **Branch:** `frente/f65-icm-pko-posflop` (off `7cc2345`).
**Regra 9 (dono único):** superfície declarada abaixo; não toca `postflop_advisor.py` nem a
superfície de nenhuma outra frente. **Fences:** offline, read-only sobre o corpus; nada arma,
nada mergeia, não toca a linha viva nem a sessão de prova (log `suprema_c0_2026-12-18.jsonl`
**excluído** — era escrito ao vivo durante a auditoria).

---

## 0. Superfície declarada (greenfield)

O motor pós-flop **não computa ICM/PKO**: `postflop_advisor.py:473` carimba o caveat
`ICM_PKO_NOT_APPLIED_POSTFLOP` quando `mode != 'chip_ev'`. ICM/PKO hoje está wired **só
pré-flop** (call-off/push-fold). F65 é a primeira cobertura pós-flop — construída como SOMBRA.

| Arquivo (NOVO, branch F65) | Papel |
|---|---|
| `postflop_icm_pko_shadow.py` | **Sidecar de sombra (F25).** Overlay PURO, `execution_allowed=False`, do ajuste ICM/PKO sobre call-off pós-flop. Importa só `icm_rp` (modelo RP de referência). Não toca o motor. |
| `postflop_icm_pko_audit.py` | **Auditor (_audit).** Reproduz a decisão viva (router por room, mesmo `make_on_state` do vivo) e aplica o overlay sobre cada call-off pós-flop em contexto de torneio. Read-only. |
| `test_postflop_icm_pko_shadow.py` | **Testes do sidecar** (14, verdes). |
| este doc | **Pacote §7/spec da família.** |

Referência consumida (não alterada): `icm_rp.py`, `suprema_bounty.py`, `suprema_icm_stage.py`.

### Régua homologada embutida no sidecar
1. **Solver nos marginais** — o ajuste só morde mão de FRONTEIRA (`top_pair` + pares fracos).
   FORTE (`two_pair`+) commita (ICM não folda o nut); AR/draw já folda em chip_ev.
2. **Agressão extra só com portão de vilão** — o overlay nunca vira call em raise/blefe sem
   leitura de vilão fold-happy. Sem leitura, só pode APERTAR (foldar), nunca atacar.
3. **Freio vs station/desconhecido** — NUNCA afrouxa vs station ou perfil desconhecido.

---

## 1. CALIBRAÇÃO do `BOUNTY_CHIP_SCALE` — **NÃO-CALIBRADO** (regra dura cumprida)

**Veredito: NÃO-CALIBRÁVEL a partir do corpus. Nenhum valor é comprometido (nunca chuta).**

Método (read-only, replica `suprema_state._kodata`/`_gameinfo` e `suprema_bounty.scale_from_structure`):
por torneio PKO, `starting_stack = min(avgStack)` e `base = 2×min(reward de KO)`;
`scale = starting_stack·hf/(1−hf)/base` (hf=0,5 PKO). Corpus = 30 jsonl (excl. 18/12 viva).

Resultado (`scratchpad/f65_calibrar_scale.py`):

| Métrica | Valor |
|---|---|
| Torneios no corpus | 43 (21 PKO com ≥1 KO visto) · 51 mesas-torneio PKO |
| Mesas PKO calibráveis (têm base+ss) | 51 |
| … das quais com `ss` EXATO (nível 1) | **1** de 51 (torneios: **2** de 21) |
| `scale` (todas calibráveis) | n=51 · min 8.962 · max 1.589.300 · mediana 43.275 · **CV 215,4%** |
| `scale` (só nível-1 exato) | n=1–2 · ≈ 21.668–21.693 |

**Três razões duras (qualquer uma já barra uma constante global):**

1. **Estruturalmente per-torneio, não global.** `scale = ss·hf/(1−hf)/base` depende da estrutura
   (stack inicial + cabeça fresca) de CADA torneio. O corpus mistura ≥21 torneios PKO de faixas
   de buy-in distintas — a cabeça fresca crua (`base`) varia **0,30 → 10,80**. Não existe um
   número único; o valor correto é derivado **por-torneio em runtime** por
   `suprema_bounty.scale_from_state` (que já faz isso ao vivo e devolve `None` quando falta dado).
2. **Stack inicial não-recuperável do corpus.** O único elo para o stack inicial é `min(avgStack)`,
   que só iguala o stack inicial no **nível 1** (`ss_level==1`). Apenas **1/51** mesas (2/21 torneios)
   foram capturadas no nível 1; as outras têm `avgStack` já inflado por bustes/consolidação (níveis
   2–24) → `ss` super-estimado → `scale` enviesado e disperso (**CV 215%**, max/min ≈ 177×).
3. **Mesmo o melhor caso é n≤2 e de uma só faixa.** Os 2 torneios nível-1 (mesma estrutura,
   base 4,40) convergem (~21,68 k), mas são **uma única faixa de buy-in, n=2** — insuficiente para
   fixar constante, e inútil como global (as outras faixas têm `base` diferente).

**Consequência para o sidecar (fail-closed):** com `BOUNTY_CHIP_SCALE=None`, o overlay **não aplica
desconto PKO** (nota `SEM_CALIBRACAO_PKO`) e **jamais afrouxa** um call-off por bounty. Para habilitar
o desconto PKO pós-flop é preciso o scale per-torneio vivo (`scale_from_state`, que exige ≥1 KO +
captura do stack inicial), **não** uma constante do corpus.

---

## 2. CENSO da família (corpus real, 30 jsonl, excl. 18/12 viva)

Auditor: `postflop_icm_pko_audit.py --corpus`. Spot = call-off pós-flop (`board≥3`,
`to_call>0`) com contexto de ICM (mtt com `players_left`/`places_paid`). Ação viva = recomendação
reproduzida do motor (ICM **não** aplicado pós-flop ≈ chip_ev). Recomendação do sidecar = overlay.

| | nº |
|---|---|
| **Spots de call-off pós-flop com contexto ICM** | **358** |
| descartados (sem dado de ICM) | 2 |
| overlay = **HOLD** (concorda com a ação viva) | **357** |
| overlay = **TIGHTEN_CALLOFF_TO_FOLD** (ICM aperta) | **1** |
| overlay = LOOSEN_CALLOFF_PKO | 0 |
| **Concordância ação-viva × sidecar** | **357/358 = 99,7%** |

### 2.1 Divergências pela régua (contagem por tipo — `ruler_tag`)

| ruler_tag | nº | leitura |
|---|---|---|
| `INERT_CHIP_EV` | 340 | spot em stage mid/longe da bolha → RP ~2–3,5% (desprezível) → overlay inerte, idêntico ao motor |
| `SOLVER_MARGINAL` | 15 | mão de fronteira em modo ICM (bolha/FT/pre-ITM); dessas, **1** cruza o limiar → TIGHTEN, 14 HOLD (delta pequeno / não call-off) |
| `FOLD_ALREADY_AIR` | 2 | AR — já folda em chip_ev; ICM só reforça (sem divergência nova) |
| `COMMIT_STRONG` | 1 | `two_pair`+ — ICM não folda o nut (commita) |

**TIGHTEN por mão:** `second_pair` ×1. Único spot onde armar ICM pós-flop mudaria a jogada:

```
[14625_51293918_27] board 8d6s3d5c2h  made=second_pair  stage=bubble field=0,51
   rp=0,79%  req_chip=33,3% → req_icm=34,1%  (Δ +0,8 pp)  pot=12,5bb tc=6,25bb  PKO
```
→ segundo par na bolha com RP de ~0,8 pp acima das pot odds vira fold marginal. Ajuste **correto**
de ICM (não é bug): é exatamente a classe "solver nos marginais".

### 2.2 PKO servido por fallback (pendência de calibração)

| | nº |
|---|---|
| Spots PKO em modo near-money servidos **sem desconto de bounty** (`SEM_CALIBRACAO_PKO`) | **18** |

Por mão: `none` 10 · `board_pair_only` 2 · `air` 2 · `top_pair` 1 · `overpair` 1 · `second_pair` 1
· `board_two_pair` 1. São precisamente os spots onde o PKO **afrouxaria** o call-off (hero cobre a
cabeça) — e o overlay **recusa afrouxar** sem calibração (fail-closed, régua 3). Zero `LOOSEN`.

### 2.3 Por que a concordância é tão alta (99,7%)

O efeito do ICM/PKO pós-flop é **estruturalmente concentrado na bolha/FT**, que são raros no corpus
histórico (dominado por spots mid-stage deep). Dos 358 call-offs, só ~18 estão em contexto near-money;
desses, 1 muda. Isso **não** significa "ICM pós-flop é irrelevante" — significa que o retorno é raro
mas certeiro (a mão exata do segundo par na bolha), e que a amostra de bolha/FT no corpus é pequena.

---

## 3. §7 — estado e pendências

| Item | Estado |
|---|---|
| Sidecar de sombra ICM pós-flop (RP sobre call-off marginal) | **PRONTO** (`postflop_icm_pko_shadow.py`), testado, medido. **SHADOW** (`execution_allowed=False`). |
| Medição sobre corpus real | **FEITA** — 358 spots, 99,7% concordância, 1 TIGHTEN, régua aplicada. |
| Desconto PKO pós-flop (afrouxa call-off cobrindo cabeça) | **BLOQUEADO** — depende de `BOUNTY_CHIP_SCALE`, **não-calibrável do corpus** (§1). Caminho vivo: `scale_from_state` per-torneio (≥1 KO + stack inicial). 18 spots esperando. |
| Armar (consumir o overlay no motor) | **FORA DO ESCOPO** (gesto do Eduardo, pós-leitura da Camille). Hoje o motor mantém `ICM_PKO_NOT_APPLIED_POSTFLOP` intacto. |

**Pendência exata que impede o §7 completo:** (a) o lado **PKO** precisa de scale per-torneio vivo —
não há constante de corpus honesta; (b) o lado **ICM** está medido e pronto como sombra, mas armar é
gesto do Eduardo. A amostra de bolha/FT no corpus (18 spots near-money) é pequena para homologar
magnitude de RP pós-flop — recomenda-se medir em mais sessões de bolha antes de armar.

---

## 4. Testes

`python -I -m pytest test_postflop_icm_pko_shadow.py -q` → **14 passed**. Cobrem: `derive_stage`
(bolha/FT/mid/vazio), fail-closed (chip_ev/sem-ICM inertes), régua (forte commita, AR folda,
marginal aperta na bolha), **PKO não-calibrado nunca afrouxa**, freio vs station, sem agressão extra
sem leitura, `overlay_from_state` smoke.
