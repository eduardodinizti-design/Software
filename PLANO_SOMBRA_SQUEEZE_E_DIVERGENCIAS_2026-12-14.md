# Sombra do squeeze + 3 divergências spec×PDF (Camille) — 2026-12-14

Autorização do Eduardo (14/12): fiar o **sidecar de log em sombra do squeeze**, impacto
ZERO na decisão viva, nada armado; e **incorporar nas fases** as 3 decisões das
divergências spec×PDF que a Camille enviou — **sem recomeçar nada**.

Este documento é a âncora durável dessas duas coisas. O sidecar do squeeze já está fiado
(§1). As 3 decisões entram como ESPECIFICAÇÃO das fases a que pertencem (§2), prontas para
quando cada fase for construída — **sem refatoração global agora**.

---

## §1 — Sidecar de LOG EM SOMBRA do squeeze (FIADO 14/12)

### 1.1 O que é

Em todo spot REAL de squeeze (enfrentar um open com ≥1 caller — `vs_open`/`vs_open_shove`
com `callers ≥ 1`), o motor agora **registra o que faria** — sem mudar o que faz. O cérebro
segue decidindo EXATAMENTE como hoje; `recommended`/`mix`/`sizing` não são tocados.

Cada registro grava:
- **a POLÍTICA** — a distribuição `mix` normalizada (freq por ação);
- **a AÇÃO AMOSTRADA** — uma ação sorteada da política sob uma **semente** reproduzível;
- **a SEMENTE** — determinística por identidade do spot (cartas, posição, balde de stack,
  spot, opener, callers); reproduzível no replay; sobrepujável por `NVT_SQUEEZE_SEED`;
- **os OVERLAYS aplicados** — exploit pré-flop (`result['exploit']` = base→to/reason) e
  caveats de overlay (`EXPLOIT_*`, `SQUEEZE_*`, `*_SHOVE_*`, `ISO_VS_LIMPERS_*`).

Append-only em `logs/shadow/squeeze.jsonl`.

### 1.2 Por que amostrar com semente

A política de squeeze é **mista** (freq por ação). O `recommended` vivo é determinístico
(valor puro / argmax). Para estudar se a mistura está **calibrada**, a sombra sorteia uma
ação da distribuição com semente estável. O auditor depois compara, sobre os spots reais
logados, a **frequência realizada** (ações amostradas) × a **política** (freqs do `mix`).
Mistura calibrada ⇒ realizada ~ política conforme a amostra cresce (L1 → 0).

### 1.3 Arquivos

| Arquivo | Papel |
|---|---|
| `squeeze_shadow.py` | sidecar puro: detecção, amostragem com semente, registro (nunca levanta, nunca altera o `result`) |
| `squeeze_shadow_audit.py` | replay do auditor (frequência realizada × política) + relatório p/ homologação |
| `test_squeeze_shadow.py` | 27 testes (detecção, amostragem, registro, kill-switch, **impacto zero**, auditoria) |
| `preflop_advisor.py` | **único hook**, em `advise_from_reading` antes do `return r`: best-effort em dupla camada; computa o spot via `infer_live_spot` e chama `squeeze_shadow.log_decision` |

### 1.4 Blindagem de impacto zero

- `log_decision` engole qualquer exceção e **devolve None** sem gravar;
- o hook no `advise_from_reading` ainda o envolve em `try/except` (defesa em profundidade);
- a sombra **não escreve** em nenhum campo de decisão do `result` (teste
  `ZeroImpactTests.test_result_not_mutated` prova que o dict sai idêntico);
- kill-switch `NVT_SQUEEZE_SHADOW ∈ {0,off,false,no,nao,disable}` DESLIGA a gravação
  (LIGADO por padrão — a sombra grava em toda sessão);
- **sob pytest o hook NÃO grava** (guarda `PYTEST_CURRENT_TEST` no hook): spots de FIXTURE
  não poluem `logs/shadow/squeeze.jsonl` — o log de homologação vê SÓ sessões reais. Os
  testes do sidecar chamam `log_decision` direto com path de tmp.

### 1.5 Prova de fechamento da fase (homologação Camille)

1. Rodar uma sessão viva com a sombra ligada (padrão) → popula `logs/shadow/squeeze.jsonl`.
2. `python squeeze_shadow_audit.py` → relatório: cobertura (spots, mãos, nós, overlays,
   período), GERAL (realizada × política + L1), ação viva `recommended` p/ contraste, e a
   mesma comparação por tipo de squeeze (valor_puro / 3bet_shove / multiway_approx / misto).
3. Entregar o relatório p/ a homologação da Camille.
4. **Só depois** dessa homologação o **sidecar do 3bet** é fiado. Esta é a porta.

Leitura do relatório: L1 pequeno = mistura calibrada; L1 grande em amostra GRANDE = a
política mista não se realiza como anunciada → investigar ANTES do sidecar do 3bet.

---

## §2 — As 3 decisões spec×PDF da Camille (incorporadas às fases)

As três entram como ESPECIFICAÇÃO das fases a que pertencem. Nenhuma é armada agora;
nenhuma refatora classes agora.

### 2.1 Decisão (1) — BLIND WAR: 4ª tabela/nó PRÓPRIOS "BB vs raise do SB"

**Camille:** o 4º grupo do solver — "BB contra o raise do SB" — vira **tabela e nó
PRÓPRIOS**. Onde há solve, **o solve governa**: o raise do SB é o topo de um range
limp-cêntrico, e a defesa genérica BB×open **precifica errado** esse spot.

**Onde entra:** complemento na branch, **antes da fase do sidecar do blind war**.
Pertence ao Bloco 1 do `PLANO_FASE7` (§3.1 "Blind war, limp, iso raise…", linha 214).

**Estado atual (a mudar quando a fase rodar):** hoje o BB vs SB é coberto por
`vs_limp`/`vs_open`/`vs_open_shove` BB (PLANO_FASE7 §2.2). O "BB vs raise do SB" cai hoje
na defesa genérica BB×open — é exatamente a precificação errada que a decisão corrige.

**Spec para a fase (sem armar):**
- criar o nó/tabela PRÓPRIO `blindwar_bb_vs_sb_raise` (ou equivalente no pack), alimentado
  pelo 4º grupo do solver;
- roteamento: quando o agressor é o **SB** e a ação é **raise** (não limp/complete) e o
  hero é **BB** → esse nó próprio governa, **precedendo** a defesa genérica BB×open;
- o sidecar do blind war mede esse nó como mede o squeeze (sombra antes de armar).

### 2.2 Decisão (2) — BLIND WAR: banda de iso **3–4×, INDEXADA POR STACK**

**Camille:** a banda de iso sobe para **3–4×**, indexada por stack — **não** é alargamento
plano:
- **3–3,5×** a **25/40bb**;
- **3,5–4×** só a **100bb**, onde o range de limp do SB é o mais largo (**77%**).

**Onde entra:** Bloco 1 do `PLANO_FASE7` (§3.1 "iso raise"), na **fase do sidecar do blind
war** (junto com 2.1).

**Estado atual (a mudar quando a fase rodar):** o size do iso hoje sai de `sizing.py`
(`recommend_size`: +1bb/limper, cap 4X) e, sub-20bb, o iso vira shove
(`ISO_VS_LIMPERS_SHOVE_SUB20`, `preflop_advisor.py`). A banda nova **substitui a régua
plana** por uma indexada por profundidade.

**Spec para a fase (sem armar):**
- tabela de banda por bucket de stack:
  `25bb → 3,0–3,5× · 40bb → 3,0–3,5× · 100bb → 3,5–4,0×` (interpolar buckets intermediários
  conservando a monotonicidade: mais fundo ⇒ maior, porque o limp do SB é mais largo);
- aplicar no `sizing.py` (fonte do size do iso), **não** inflar fora da banda;
- a justificativa é o range de limp (77% a 100bb) — a banda larga só onde o range é largo;
- medir em sombra (sidecar do blind war) antes de armar.

### 2.3 Decisão (3) — C-BET IP: "par baixo + draw" e "OESD" como NÓS PRÓPRIOS na v2

**Camille:** "**par baixo + draw**" e "**duas pontas/OESD**" viram **nós PRÓPRIOS na v2 do
motor** de c-bet IP: o solver os publicou **separados** porque as frequências diferem;
dobrá-los apaga a distinção que a doutrina de frequência existe para preservar.

**Onde entra:** **preparo da fase do sidecar do c-bet IP** — **sem refatoração global de
classes agora** (a consolidação unifica depois).

**Estado atual (a mudar quando a fase rodar):** as gavetas já existem em `postflop_eval.py`
(`low_pair`, `oesd`, `gutshot`, `combo`, outs). O que falta é o motor de c-bet IP tratar
"par baixo + draw" e "OESD" como **nós distintos** (freqs distintas), em vez de cair num
balde comum. O guard de range-bet de flop já é sombra (`postflop_rangebet_shadow.py`), e a
freq c-bet vs BB vem de `cbet_freq_vs_bb` (`postflop_cbet_bb.py`).

**Spec para o preparo (sem armar, sem refatorar classes):**
- na v2 do motor de c-bet IP, separar dois nós:
  `cbet_ip_low_pair_plus_draw` (hero tem `low_pair` E alguma gaveta — `oesd`/`gutshot`/
  `flush_draw`/`combo`) e `cbet_ip_oesd` (`oesd` sem par feito);
- cada nó carrega sua **própria frequência** do solver — **não** mesclar;
- entra no **preparo** da fase do sidecar do c-bet IP; a consolidação de classes é depois;
- medir em sombra (sidecar do c-bet IP) antes de armar.

---

## §3 — Ordem e portas

1. **Sidecar do squeeze (§1)** — FIADO. Roda em sombra; auditor + relatório → homologação Camille.
2. **Sidecar do 3bet** — só depois da homologação do §1.
3. **Sidecar do blind war** — incorpora as decisões **2.1** e **2.2** (4ª tabela própria +
   banda de iso 3–4× indexada por stack).
4. **Sidecar do c-bet IP** — incorpora a decisão **2.3** (nós próprios par-baixo+draw / OESD
   na v2; sem refatoração global de classes agora).

Cada fase segue a mesma disciplina do §1: **sombra primeiro, homologação, só então armar.**
Nada neste documento recomeça trabalho — é incremento sobre o que já existe.
