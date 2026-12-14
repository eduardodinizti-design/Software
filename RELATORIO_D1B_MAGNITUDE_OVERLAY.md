# D1b — Cadeia da magnitude do overlay PKO (medição, zero decisão)

Estende o D1 (`d1_reconstruct_mtt.py`). Fonte: `logs/suprema_raw/*.jsonl` (27 arq, 342 MB,
133.452 linhas — cobertura total, censo de eventos soma 133.452). Script reprodutível:
`d1b_overlay_magnitude.py`; agregados carimbados: `d1b_overlay_aggregates.json`.
Alvo: calibrar a magnitude de `PKO_BOUNTY_OVERLAY_10BB`. **Nada armado, nenhum número fabricado.**

## Elo 1 — bounty → bb: **GAP carimbado (R$-only)**
- **O buy-in em R$ NÃO está nos logs.** Varredura profunda em todos os eventos: `game_info`
  não tem buy-in/fee/prize-pool; o único `buyin` é um **flag 0/1** por jogador no `gamestart`
  (`gamer.<uid>.buyin`, 23.386 ocorrências = "pagou por buy-in vs ticket"), **não o montante**.
- Sem taxa R$/ficha, converter R$→bb seria **inventar taxa → proibido** (LEI do carimbo).
- **Magnitude do bounty em R$ (recuperada, confiança ALTA):**
  - `reward` por KO: **mediana R$ 2,25** (n=285; p25 1,12 · p75 2,70 · máx 158,28 [final table/acumulado]; média 3,25).
  - bounty inicial por cabeça (`bountyTmp`): mediana R$ 0,68 (p75 2,20; máx 2,20) — varia por torneio (há torneios de bounty menor e de R$ 2,20).
- **Captura mínima p/ fechar:** buy-in em R$ por torneio (ou a taxa R$/ficha inicial) — um
  campo de registro/caixa, ausente nestes logs de wire.

## Elo 2 — classificador de call-off (stack-off): **medido, confiança MEDIA**
Reconstruído do `gameover` (fração do stack cometida = `chips` investido ÷ stack inicial,
limiar all-in = 0,90) e dos `prompt` do hero.
- **3.056 mãos**; **170 confrontos de stack-off** (≥2 all-in) = **5,56% das mãos**.
- **Stack efetivo no stack-off (RATE-FREE, fichas/bb):** mediana **16,8bb** (p25 8,1 · p75 39,7;
  n=170). Os stack-offs se concentram na faixa curta/média — mesma zona do gatilho do overlay.
- Distribuição de commitment (todos os seats): mediana 0,14 do stack (p75 0,75).
- **Hero** (uids 1754193, 487238): 3.649 prompts válidos; 120 spots "pagar-ou-desistir"
  (proxy de facing all-in = `call` sem `raise`); 107 stack-offs cometidos; **20 KOs ganhos**.
- **"Bounty ao alcance":** captura **100% PKO** — todo coberto carrega bounty; "ao alcance" = o
  menor stack no confronto. **Não há grupo-controle "sem bounty"** no mesmo campo.

## Veredito da magnitude
**Parcialmente calibrada.** FECHOU: o lado R$ (reward ~R$ 2,25/KO) e o comportamento de
stack-off (profundidade mediana 16,8bb; 5,56% das mãos; 285 KOs reais). A premissa do
`PKO_BOUNTY_OVERLAY_10BB` (bounty ≈ 10bb de valor extra) fica **no lugar certo quanto à
profundidade** (stack-offs em p25 8bb → mediana 17bb), mas a **magnitude do bounty em bb não
é confirmável** daqui.

### GAPs residuais (de DADO, não de método — carimbados)
1. **bounty em bb** — buy-in R$ ausente ⇒ R$→bb não calculável sem inventar taxa.
2. **delta do overlay (com × sem bounty)** — captura 100% PKO ⇒ sem controle no mesmo campo.
3. **frequência de call-off de alta confiança** — exige caller × shover por ordem de ação
   (não só `chips` no gameover); aqui fica MEDIA.
