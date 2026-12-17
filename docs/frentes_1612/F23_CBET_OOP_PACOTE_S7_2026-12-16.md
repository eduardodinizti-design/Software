# F23 — PACOTE §7 · família **cbet-OOP** (c-bet do PFR FORA DE POSIÇÃO)

**Data:** 2026-12-16 · **Jogador:** Henrique · **Dono:** Eduardo · **Auditora:** Camille
**Frente:** F23 — CBETS EM SOMBRA COMPARATIVA · **Branch:** `frente/f23-cbets-sombra-s7` (base `7bd530e`)
**Estado:** SOMBRA comparativa LIGADA (só-log). **Nada arma.** Este doc volta pro Eduardo decidir o arme.

> §7 = o pacote de decisão de arme por família: **divergência medida · carve-outs · kill-switch · prova de
> invariância byte-a-byte · o que falta pra armar**.

---

## 1. O que é a família cbet-OOP e como a sombra a mede

Nó: **PFR c-beta no FLOP, FORA de posição (OOP), liderando** (`to_call==0`, hero **não** age por último). O motor
é a **disciplina de check-range OOP** já HOMOLOGADA no núcleo (15/12, gate `CBET_OOP_CHECK_MARGINAL`): o PFR OOP
**checa** marginais (ar/underpair/top-pair fraco) e só aposta **valor forte / draw forte** — mais o carve-out L1
(`CBET_OOP_DRY_BOARD_L1`: board seco pró-PFR com top pair valor ou ar+backdoor → bet 1/3).

A sombra `cbet_shadow_live.py` (family=`cbet_oop`) compara, por spot OOP de lider no flop:
- **DISCIPLINA** = a decisão do núcleo (= a decisão viva; sinaliza se o gate de check-marginal ou o L1 atuaram);
- **NAIVE** = o **contrafactual pré-fix** (o bug que `range-betava OOP` sempre que a posição tinha freq de c-bet —
  `RANGEBET_CBET_SMALL` pisava o check OOP). `postflop_cbet_bb.cbet_freq_vs_bb(pos,stack)` reconhece a posição →
  o naive teria apostado.

A divergência **`disciplina CHECA onde o naive APOSTAVA`** é exatamente a **sobre-agressão OOP removida** pela
homologação de 15/12 — é a "foto" viva do leak que o conserto matou.

## 2. Divergência MEDIDA

### 2.1 Corpus do guia (100 spots cbet-OOP de LIDER no FLOP) — `python cbet_shadow_live.py`
| métrica | valor |
|---|---|
| decisão viva | **check 59 · bet 41** |
| gate `CBET_OOP_CHECK_MARGINAL` disparou | **57** |
| carve-out L1 board seco (bet) disparou | **13** |
| **DISCIPLINA × decisão viva** | **100/100 = concorda** (a disciplina **é** o núcleo → nunca treme a decisão viva) |
| **DISCIPLINA × NAIVE (pré-fix)** | **59/100 = 59% `check_vs_bet`** (41 concordam: valor/draw/L1 apostam dos dois lados) |

**Leitura:** em **59% dos spots OOP** a disciplina **checa onde o range-bet ingênuo apostaria** — essa é a massa de
sobre-agressão OOP que a correção removeu. Os 41% restantes são spots em que ambos apostam (valor/draw/L1 dry) —
agressão legítima **intocada** (o conserto é cirúrgico: só deixa de pisar o check marginal).

### 2.2 Régua histórica da homologação (autoritativa — `HOMOLOGACAO_CBET_OOP_2026-12-15.md`)
- Seção `cbet_oop` do scorecard do guia: **56,7% → 83,7%** (**+27pp**) — era **a pior família** do scorecard.
- Geral (scorecard): 62,9% → **64,1%**.
- **Solver IP (25/40/100bb): INALTERADO** — o override só é bloqueado quando **provadamente OOP**; IP preservado.
- Flips são **BET→CHECK apenas OOP** (remoção da sobre-agressão); **nenhum flip IP**.

### 2.3 Frames vivos de sessão real — **NÃO MEDIDO**
Sem sessão viva armada neste trabalho. No dump de evidência 15/12 a família `cbet_oop` **tagueou** (F3 §3.5), mas
a amostra pós-flop é pequena (11 decisões) e não dá taxa estável. A infra viva está pronta (grava por spot); a
taxa **da própria sessão** fica pendente de rodar o agente com `NVT_CBET_SHADOW` ligado. **Sinalizado, não assumido.**

## 3. Carve-outs (o que a disciplina respeita)
- **Só quando o hero TEM iniciativa e está COMPROVADAMENTE OOP** (`_hero_in_position is False`). IP e posição
  desconhecida ficam **intactos** (o fix de 15/12 só bloqueia o range-bet quando provadamente OOP).
- **Valor forte / draw forte** apostam OOP (não entram no check) — a disciplina só freia marginal/ar.
- **`villain_line` delayed / checked_turn** (flop check-check / check no turn): o range do vilão está **capado** e
  o hero LIDERA mesmo OOP → o check-OOP padrão **não se aplica** (preservado).
- **L1 board seco pró-PFR** (alto/pareado, sem flush/seq, HU single-raised): top pair valor ou ar+backdoor **bet**
  1/3 (`CBET_OOP_DRY_BOARD_L1`) — a disciplina não é "check 100%".
- Não toca c-bet vs SB (nó próprio), nem turn/river (famílias próprias).

## 4. Kill-switch
`NVT_CBET_SHADOW` — **default LIGADO-sombra**; `{0,off,...}` desliga. Comum às duas famílias. Desligado →
`observe_live` devolve `[]`, nada computa/grava.

## 5. Prova de invariância byte-a-byte (CERCA DURA)
`observe_live` **nunca muta o advice**; e no caminho vivo o plano já foi calculado **antes** do hook → invariância
estrutural. `python cbet_shadow_live.py --invariance`:
```
INVARIANCIA OOP (CO vs BTN, flop, lider): advice byte-identico on/off -> OK
```
Reforço: `test_cbet_shadow_live.py::test_observe_live_does_not_mutate_advice_oop` +
`test_oop_discipline_equals_live_and_naive_divergence` (disciplina = live; naive diverge `check_vs_bet`).
Seam = **+11 linhas**, só dentro do `if _board:`.

## 6. O que falta pra ARMAR (pendências §7 → Eduardo)
1. **Estado do arme na Suprema:** a disciplina cbet-OOP **já vive no núcleo** `advise_postflop` (homologada 15/12,
   `validated=False` = shadow até palavra do Eduardo) — e o caminho vivo da Suprema **usa** esse núcleo. Então,
   diferente da cbet-IP, a cbet-OOP **já governa a `recommended` da Suprema hoje** como SHADOW (não clica: o
   pós-flop só executa pelo carve-out de autoridade). **Armar = o Eduardo homologar o pós-flop pra clicar**, não
   adicionar motor novo.
2. **Medir a divergência da SESSÃO REAL** (frames vivos OOP) com `NVT_CBET_SHADOW` ligado — hoje só corpus +
   régua histórica. Confirmar ao vivo que a disciplina checa onde o naive apostaria.
3. **Afinação por read de vilão:** o check marginal OOP assume campo sem read; com `villain_stats`/tags (F11) o
   gate pode alargar o valor fino OOP vs station. Pendência de dados (tags nascem quando o Eduardo taggear).
4. **Gate de execução:** segue `execution_allowed=False` / pós-flop não-clicável sem o carve-out de autoridade.

## 7. Flip/arme
Nada arma. Sombra segue sombra. A disciplina já **dirige** a advice (homologada), mas **não clica**. O arme do
pós-flop (clicar) e qualquer alargamento são **decisão do Eduardo**.
