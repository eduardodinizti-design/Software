# MATRIZ DE COBERTURA DA DECISÃO (P-D1 + P-D2) — 2026-12-11

**De:** Claude · **Para:** Camille/Eduardo · **Ordem:** Camille, "P-D1+P-D2 = uma frente só (matriz de cobertura). Primeira entrega = a MATRIZ com contagens." Métrica da frente: **taxa de EXPLORATORY nos spots reais**.

## Método
- Replay pelo FONTE (`replay_suprema_raw`) sobre **todo o material gravado replayável** do sistema: `hands_2011.jsonl`, `suprema_session2_net.jsonl`, `raw_2026-11-21_sessao.jsonl` (os únicos dumps net crus existentes; os H2N `.txt` são histórico, não o formato do replay). 277 eventos → **9 spots reais**, 0 erro de decode.
- Classificação **derivada SÓ das caveats que o cérebro declarou** — `resolved` (nenhuma caveat de empréstimo) / `borrowed` (emprestou stack e/ou mesa e/ou heurística pós-flop) / `absent`. **Nenhum range foi inventado nem emprestado em silêncio nesta análise.**
- Reprodução: `PYTHONIOENCODING=utf-8 python matriz_cobertura.py baseline_dump.json`.
- ⚠️ **Amostra pequena = sinal, não estatística** (corpus gravado é pequeno; mais sessões net gravadas enriquecem a matriz).

## Spots reais classificados (9)
| # | sessão | tipo spot | mesa | stack real→bucket | hero | ação | classe | motivo do empréstimo | EXPLORATORY |
|---|--------|-----------|------|-------|------|------|--------|----------------------|-------------|
| 0 | session2 | pré: iso vs limp | **4-handed** | 16.5bb→15 | K6o | fold | borrowed | stack-emprestado + mesa→9max | SIM |
| 1 | session2 | pré: vs ação | 8-handed | 19.7bb→20 | T9o | fold | borrowed | stack-emprestado + mesa→9max | SIM |
| 2 | raw1121 | pré: vs ação | 8-handed | 40.1bb→40 | 63s | fold | borrowed | stack-emprestado + mesa→9max | SIM |
| 3 | raw1121 | pré: vs ação | 8-handed | 32.0bb→30 | T2o | fold | borrowed | stack-emprestado + mesa→9max | SIM |
| 4 | hands2011 | pré: open (RFI) | **3-handed** | 26.8bb→25 | KQo | raise | borrowed | stack-emprestado + mesa→9max | SIM |
| 5 | hands2011 | flop (c-bet) | 2 opp | — | KQo | bet | borrowed | pós-flop heurístico (sem solver/sem vilão) | SIM |
| 6 | hands2011 | flop (vs overbet) | 2 opp | — | KQo | fold | borrowed | pós-flop heurístico (sem solver/sem vilão) | SIM |
| 7 | hands2011 | flop (c-bet) | 2 opp | — | KQo | bet | borrowed | pós-flop heurístico (sem solver/sem vilão) | SIM |
| 8 | hands2011 | pré: vs ação | **6-handed** | 5.9bb→5 | J7o | fold | borrowed | stack-emprestado (Nash) + mesa→9max | SIM |

## Agregado (a métrica)
- **resolved: 0/9 · borrowed: 9/9 · absent: 0/9** — ausência não aparece como abstenção porque *Henrique nunca abstém*: ela **vira empréstimo silencioso** (é exatamente o risco que esta matriz expõe).
- **Taxa EXPLORATORY nos spots reais: 9/9 = 100%.** ← linha de base da frente. Prontidão para armar = este número caindo **por cobertura legítima** (célula preenchida), não por empacotamento.

## Eixo "nº de jogadores" (mesa)
| mesa | spots | emprestados | referência nativa |
|------|-------|-------------|-------------------|
| 3-handed | 1 | 1 | **9-max apenas** |
| 4-handed | 1 | 1 | **9-max apenas** |
| 6-handed | 1 | 1 | **9-max apenas** |
| 8-handed | 3 | 3 | **9-max apenas** |
| 2 opp (pós-flop) | 3 | 3 | sem solver/sem vilão |

→ **Todas** as mesas short-handed e 8-handed vistas usam ref 9-max (P-D2). Caso concreto mais suspeito: **K6o BTN 4-handed 16bb → fold** (short-handed deveria ser bem mais largo).

## Eixo "faixa de stack" (pré-flop)
| faixa | spots | referência nativa |
|-------|-------|-------------------|
| ≤10bb | 1 | short-stack / Nash |
| 10–20bb | 2 | **short-stack apenas** |
| 20–30bb | 1 | **short-stack apenas** |
| 30–45bb | 2 | **short-stack apenas** |

→ Todo stack médio (15–40bb) joga com range **emprestada do short-stack** (P-D1).

## Células DISTINTAS que precisam de SOURCING (mesa × stack × spot)
**Nenhum range inventado.** Cada célula se preenche por **decisão de sourcing do Eduardo (estilo Fase 7)**, com esta matriz na mesa:

1. `[4-handed × 10–20bb × iso-vs-limp]` — 1 spot (K6o)
2. `[8-handed × 10–20bb × vs-ação]` — 1 spot
3. `[8-handed × 30–45bb × vs-ação]` — 2 spots
4. `[3-handed × 20–30bb × open/RFI]` — 1 spot
5. `[6-handed × ≤10bb × vs-ação]` — 1 spot (Nash shadow aproximado)
6. `[2 opp × flop]` — 3 spots → remete a **P-D4** (solver/modelo de vilão), não à cobertura pré-flop

## Leitura para a Camille
- A frente P-D1+P-D2 é **1 problema só**: não há **nenhuma** célula resolvida nativamente nos spots reais — toda decisão é empréstimo. O EXPLORATORY de 100% é consequência direta e honesta disso.
- O próximo passo **não é código meu**: é o Eduardo decidir a **origem** dos ranges das 5 células pré-flop (sourcing Fase 7). Assim que uma célula for provida, o replay re-mede e a taxa de EXPLORATORY cai de forma verificável.
- Célula 6 (pós-flop) pertence à P-D4 (já especificada, FIX-3) — fica fora desta frente de cobertura pré-flop.

## Anexos
- `matriz_cobertura.py` (gerador) + `baseline_dump.json` (os 9 spots). Reprodutível.
- Base: `RELATORIO_BASE_DECISAO_2026-12-11.md`.
