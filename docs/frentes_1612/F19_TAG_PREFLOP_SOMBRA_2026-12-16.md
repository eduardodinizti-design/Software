# F19 — CONSUMO DE TAG PRÉ-FLOP EM SOMBRA (classe `iso vs limp` primeiro)

**Data:** 2026-12-16 · **Branch:** `frente/f19-tag-preflop-sombra` (base no baseline integrado `0a7e858`)
**Dono:** Eduardo · **Auditora:** Camille. **Autorização:** Eduardo (relaiada).
**Natureza:** SHADOW — nada arma; o flip é §7 (gesto do Eduardo, após homologação da Camille sobre o diff).

Spec de referência (SÓ LEITURA): F16 §4 (`_wt_f16/docs/frentes_1612/F16_SPEC_CONSUMO_TAGS_PREFLOP_2026-12-16.md`).
**Achado do F16 confirmado:** a tag manual tem **ZERO** hooks no pré-flop hoje (o único consumidor de
`tag_plan` é `tag_live`, em sombra, que nem alcança a decisão). **Este é o PRIMEIRO hook de tag manual no
pré-flop** — nasce em sombra.

---

## 1. O hook iso-vs-limp em SOMBRA (regra-âncora, JÁ HOMOLOGADA)

**Ditado do Eduardo (homologado):** *vs limp de 🟡 `bote` (bot) → iso-punish só QQ+/AK.* Contra um bot que
limpa muito valor (range face-up/capado), não se isola largo: só o valor de topo **QQ+/AK** isola; todo o
resto que a régua tight de hoje (`preflop_advisor._is_iso_hand`) isolaria vira **LIMP-BEHIND** (flat) — mais
apertado, **nunca mais largo**.

- **Magnitude:** `[QQ+/AK]` — teto de range **DURO** (não é desvio de frequência; é restrição de range).
  Conjunto EXATO = `{QQ, KK, AA, AKs, AKo}` (`ISO_VALUE_VS_BOTE`). É **mais apertado** que o 3bet-valor
  `QQ+/AK/AQs` do `preflop_exploit` — o ditado do iso-vs-bote **não inclui AQs**.
- **Fundamento:** ditado homologado do Eduardo (F16 §1.5, linha-âncora da frente).
- **SHADOW:** o módulo COMPUTA o que a regra faria e LOGA; **não troca `recommended`**. Arme = §7.

**Módulo:** `tag_preflop_shadow.py` (novo, padrão `villain_stats_shadow`/`tag_live.attach_shadow`):
- `mode()` — `NVT_TAG_PREFLOP` = `shadow`(default)|`armed`|`off`; inválido → shadow (seguro).
- `iso_vs_limp_verdict(hand, tag)` — verdito da regra (`would_modulate`, `base`, `shadow`, `reason`,
  `magnitude='[QQ+/AK]'`, `fundamento='ditado_homologado'`).
- `attach_shadow(advice, *, spot, hand, tag, ...)` — **HOOK de sombra**: anexa `advice['tag_preflop_shadow']`
  (observável) e loga cobertura/delta 1× por spot. **INVARIANTE: `advice['recommended']` sai idêntico ao de
  entrada** (a sombra só ANEXA campos). `off` = no-op.
- **Log próprio:** `logs/shadow/tag_preflop_shadow.jsonl` (records `kind='coverage'|'delta'`).

---

## 2. DIFF ENUMERADO (padrão F9) — regra iso-vs-bote sobre a grade de 169 mãos

Enumeração determinística (sem corpus taggeado — não há tag manual gravada hoje, e a condição de homologação
do F19 é o **diff enumerado + fallback byte-a-byte**, não um corpus): para cada uma das 169 mãos, o iso de
HOJE (`_is_iso_hand`) × o iso sob a regra QQ+/AK.

```
grade ............... 169 mãos
iso de HOJE ......... 27 mãos (régua tight _is_iso_hand)
iso sob a REGRA ..... 5 mãos (QQ+/AK): AA AKo AKs KK QQ
DEMOTADAS ........... 22 mãos (iso_raise -> limp_behind):
   66  77  88  99  A2s  A3s  A4s  A5s  A9s  AJo  AJs
   AQo  AQs  ATo  ATs  JJ  JTs  KJs  KQo  KQs  QJs  TT
invariância de direção: regra ⊂ hoje (só APERTA, nunca alarga) OK
```

**27 mãos iso hoje** = pares 66+ (9) + ases suited wheel A2-A5s + A9s+ (9) + suited broadways KQs/KJs/QJs/JTs
(4) + offsuit AKo/AQo/AJo/ATo/KQo (5). A regra mantém as **5** de QQ+/AK e **demota as outras 22** para
limp-behind. `rule_iso ⊂ today_iso` e `rule_iso ∩ demoted = ∅` (só aperta). Reproduzível:
`python f19_tag_preflop_proof.py` (committed; read-only, não wired).

---

## 3. Medição das DEMAIS classes (F16 §1) — fundado × PENDENTE

`measure_classes()` enumera, por classe de nó, o que cada tag MODULARIA, a magnitude bounded e o fundamento.
**NADA arma** — é a medição; só `iso_vs_limp`/`bote` (status `ditado_homologado`) tem regra viva em sombra.

| Classe | armável agora | reads | o que é FUNDADO (direção) | o que é PENDENTE |
|---|---|---|---|---|
| **abertura** | 0 | 5 | `nit`→steal mais largo `[Tier+]`; `fish`/`bote`→apertar ar `[R≥10%]`; `amigo`→avoid (ditado) | `maníaco` (apply=None) |
| **vs_abertura** | 0 | 5 | `amigo`→FOLD 100% (ditado); `fish`→flat+valor QQ+/AK/AQs; `nit`→aperta flat; `bote`→overfold+JAM QQ+/AK (fundado, homologar magnitude) | `maníaco` (apply=None) |
| **vs_3bet** | 0 | 3 | `amigo`→FOLD (ditado); `nit`→overfold 4bet-blefe `[R≥10%]` | `maníaco` (apply=None) + **classe sem hook** (`exploit_preflop` não cobre vs_3bet) |
| **squeeze** | 0 | 3 | `amigo`→avoid (ditado); `fish`→squeeze só valor QQ+/AK | `nit` (dois efeitos opostos) + **LACUNA solver multiway** (F13) + nó hoje abstém |
| **iso_vs_limp** | **1** | 5 | **`bote`→QQ+/AK (DITADO HOMOLOGADO)**; `fish`→iso mais largo; `amigo`→limp-behind (ditado) | `nit` (limp ambíguo), `maníaco` (apply=None) |
| **defesa_blind** | 0 | 4 | `amigo`→fold/check-grátis (ditado); `fish`/`maníaco`→defender largo; `nit`→defender menos | travas de segurança precedem (nunca foldar com CHECK / SB-complete / sit-out) |
| **call_off** | 0 | 4 | `amigo`→fold (ditado); `nit`/`bote`→+Δeq `[Δeq≤+0.06]` | mapear tag→Δeq (hoje o delta vem de stats); `maníaco` (apply=None) |

**Precedência (F16 §2.1):** trava de segurança → ICM (restrição) → exploit bounded. **Tag manual acima de
stats (F16 §2.2):** os ditados (`amigo` fold/avoid; `bote` iso QQ+/AK) vencem qualquer stat contrário.
**Limiares (F16 §2.3):** ≥30 mãos p/ o stat chegar; ≥100 p/ a categoria mover range — relevantes às classes
dirigidas por stats, não ao ditado de tag (que é manual, autoridade imediata).

---

## 4. FALLBACK byte-a-byte (invariância provada)

**Sem tag manual / tag ≠ `bote` → verdito SEM modulação (decisão intocada).** Prova enumerada:

```
checagens ........... 1859 (169 mãos × 11 tags não-bote: None, '', fish, nit, amigo, maníaco, bom,
                              station, nvt, reg, durinho)
modulações .......... 0
VEREDITO ............ byte-a-byte IDÊNTICO ao legado (0 modulações)
```

E no hook: `attach_shadow` em `shadow`/`off` devolve `advice['recommended']`/`mix`/`sizing` **idênticos** ao
de entrada (teste `test_attach_shadow_nao_altera_recommended` / `..._off_eh_noop`). Aliases de `bote`
(`bot`/`robo`/`robô`/`BOTE`) canonizam via `tag_plan.canonical` e modulam igual (`test_aliases_de_bote`).

---

## 5. Superfície (Regra 9) — distinta da F18, sem conflito

- **Minha superfície:** o sidecar de consumo de tag **PRÉ-FLOP** (`tag_preflop_shadow.py`) + log próprio
  (`logs/shadow/tag_preflop_shadow.jsonl`). Cálculo em sidecar próprio, hook anexador tipo
  `tag_live.attach_shadow` (não altera decisão).
- **NÃO toquei:** o ponto de decisão/emit PÓS-FLOP, `postflop_overfold_shadow` (sidecar da **F18**),
  `shadow_mode.make_record`/`_emit_shadow` (F12), `preflop_advisor`/`suprema_state`/`preflop_exploit`
  (merge, SÓ LEITURA), clique/executor, ranges base, `decisoes.jsonl`. **Nenhum conflito de escopo com a F18
  disparou** (a F18 roda em paralelo na sombra pós-flop; superfícies distintas).
- **Wiring vivo do hook** (chamar `attach_shadow` no ponto de emit pré-flop da Suprema) é o passo GATED
  seguinte — tocaria `suprema_state` (superfície de merge). Entrego o sidecar + a prova offline (padrão F14,
  que proveu por A/B offline); o plugue vivo entra sob ordem, pelo dono daquela superfície.

---

## 6. Arquivos / testes / compile

**Tocados (3 arquivos NOVOS — clique/ranges/`decisoes.jsonl`/F18 intocados):**
- `tag_preflop_shadow.py` — o sidecar (hook iso-vs-bote em sombra + medição das classes + log próprio).
- `test_tag_preflop_shadow.py` — 12 testes (grade 169, teto QQ+/AK exato, diff enumerado, QQ+/AK mantém ×
  demais demotam, fallback byte-a-byte, hook não altera `recommended`, off no-op, medição das classes).
- `f19_tag_preflop_proof.py` — prova offline reproduzível (diff enumerado + fallback + medição).

**Testes:** `test_tag_preflop_shadow.py` 12/12 verde. Suítes de superfície (`test_tag_plan`, `test_tag_live`,
`test_tag_colors`, `test_preflop_advisor`) **115/115 verde** com os módulos novos presentes. `py_compile` OK
nos 3 arquivos. `git status` prova: só os 3 arquivos novos; nenhum arquivo existente alterado.

---

## 7. O que fica para o Eduardo / Camille

1. **Homologação (Camille)** sobre o diff enumerado (§2) + fallback (§4) → depois o **flip** da regra
   iso-vs-bote é palavra do Eduardo (`NVT_TAG_PREFLOP=armed` só no iso-vs-limp; nada mais arma em lote).
2. **Wiring vivo** do `attach_shadow` no emit pré-flop (passo gated — toca `suprema_state`, superfície de merge).
3. As demais classes seguem **medidas, não armadas** (§3): ordem de ataque = decisão do Eduardo. `maníaco`
   e os `nit` ambíguos ficam PENDENTES (apply=None no `tag_plan`); `vs_3bet`/`squeeze` exigem hook novo +
   (squeeze) a LACUNA de solver multiway já aceita (F13).
