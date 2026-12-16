# F9 — Vocabulário de Decisão alinhado à LEI · PROVA DE INVARIÂNCIA (2026-12-16)

**Frente:** F9 (dono único do sistema de vocabulário de tags) · branch `frente/f9-vocabulario-decisao`
**Despacho:** Camille, aprovado pelo Eduardo. Alinhar o canônico do `tag_plan` à LEI DAS CORES; fazer
`tag_colors` CONSUMIR o canônico (fonte única); provar que NENHUMA ação recomendada muda e enumerar
toda mudança de rótulo/categoria. **Nada arma; sombra segue sombra. Homologação da Camille sobre o diff
antes de qualquer merge.**

## 1. O que mudou (de→para)

### Chaves canônicas (antes → depois)
- Antes: `bote, station, bom, nvt` (4).
- Depois: **`bote, bom, amigo, fish, maníaco, nit`** (6) — exatamente as 6 da LEI DAS CORES.

### Disciplina de apelidos (resolvem na leitura; NUNCA reescrevem a chave gravada)
| apelido (gravado/livre) | canônica ANTES | canônica DEPOIS |
|---|---|---|
| `station`, `calling_station`, `paga_tudo`, `STATION` | `station` | **`fish`** |
| `nvt`, `time`, `time_nvt`, `parceiro`, `" nvt "` | `nvt` | **`amigo`** |
| `durinho` | `durinho` (custom) | **`nit`** |
| `maniaco`, `MANIACO`, `Maniaco` | `maniaco` (custom, sem acento) | **`maníaco`** (normalização de acento) |
| `bot`, `robo`, `robô`, `Bote`, `BOT` | `bote` | `bote` (inalterado) |
| `reg`, `forte`, `bom_jogador` | `bom` | `bom` (inalterado) |
| `amigo`, `fish`, `nit`, `maníaco` (literais) | custom/needs_definition | **canônica conhecida** |

ADITIVO: `player_tags` (base gravada) e `exploit_db` NÃO são tocados. Dado antigo com `station`/`nvt`
continua gravado como está; só a canonicalização de leitura resolve para `fish`/`amigo`.

### CYCLE (ciclo de marcação por clique, em `tag_live`)
- Antes: `('bote', 'station', 'bom', 'nvt')`.
- Depois: **`('bote', 'bom', 'amigo', 'fish', 'maníaco', 'nit')`** — derivado de `tag_plan.CANONICAL_TAGS`
  (sem vocabulário próprio).

### Fonte única: `tag_colors` passa a CONSUMIR `tag_plan`
- `tag_colors.normalize` agora é `tag_plan.lei_canonical` (apelidos + acento/caixa vêm do `tag_plan`).
- `tag_colors` não tem mais `LEI_ALIASES`/`_strip_accents` próprios. A API pública (`LEI_DAS_CORES`,
  `color_for_tag`, `normalize`, `GREEN_RESERVED`) permaneceu estável — `cockpit_panels` (F2) **não mudou**.
- Trava de coerência no módulo: `set(LEI_DAS_CORES) == set(tag_plan.CANONICAL_TAGS)`.

### Categorias NOVAS (não existiam no `tag_plan` antigo) — LISTADAS, não escondidas
- **`maníaco`** (🟠): `known=True`, `hostile=True`, `aggression='value'`, **`apply=None`**.
- **`nit`** (⬜): `known=True`, `hostile=True`, `aggression='solid'`, **`apply=None`**.
- `apply=None` ⇒ **sem hook de exploit homologado** ⇒ `actionable=False` em sombra ⇒ **nada arma**.
  O enforce de exploit para maníaco/nit **aguarda a definição/homologação do Eduardo** (ponto de decisão).

## 2. Prova (a): NENHUMA ação recomendada muda

Método: para cada string de tag do corpus, monta-se um HUD com um vilão carregando a tag, roda-se o
pipeline de sombra REAL (`tag_live.annotate_hud` → `tag_live.attach_shadow`) sobre um `advice` com
`recommended='call'`/`size_bb=2.5`, e compara-se ANTES×DEPOIS.

**Resultado: 0 mudanças em `recommended`/`size_bb` nos 33 inputs.** `recommended` permanece `call`,
`size_bb` permanece `2.5` para todos. (Ver `f9_evidence/diff_antes_depois.txt`, seção (a).)

**Por que é estrutural (e não só empírico):** o ÚNICO consumidor de `tag_plan` em toda a base é
`tag_live` (sombra). O caminho de clique/execução não importa `tag_plan`. Os campos `apply`
(ex.: `'bot_exploit.exploit_vs_bot'`, `'nvt_policy.apply'`) são STRINGS DESCRITIVAS — nenhum código faz
dispatch por `plan['apply']` (verificado por grep). Os módulos de exploit reais (`postflop_exploit`)
chaveiam por `prof['category']=='fish'` / `'station' in prof['tags']` (dados crus do `exploit_db`),
independentes de `tag_plan.canonical`. Logo renomear o canônico não alcança decisão alguma.

## 3. Prova (b): toda mudança de rótulo/categoria, enumerada

Enumeração exaustiva de `canonical()` e dos planos de sombra em `f9_evidence/diff_antes_depois.txt`
(seções b1/b2/b3) e nos snapshots `snapshot_before.json` / `snapshot_after.json` (reprodutível com
`snap_tags.py <worktree> <out.json>`). Resumo:

- **Mudanças de `canonical()`** (13 inputs): grupo station→`fish`, grupo nvt→`amigo`, `durinho`→`nit`,
  variações de maniaco→`maníaco`. Todo o resto inalterado.
- **Ganho de categoria** (`known` False→True): `amigo`, `fish`, `nit`, `maníaco` e variações passam a
  ser canônicas reconhecidas (antes eram custom/needs_definition).
- **Mudanças de rótulo em sombra** (DISPLAY): labels atualizados (ex.: `Station (paga tudo)` →
  `Fish (peixe) — station/paga-tudo`; `Time NVT (parceiro)` → `Amigo / Time NVT (parceiro)`;
  `Bom jogador (respeitar)` → `Bom jogador (reg)`). `actionable` só passa a `True` para `amigo`/`fish`
  LITERAIS (porque agora herdam o plano de nvt/station) — mudança de SOMBRA, sem efeito em decisão (prova a).
- **Inalterados** (10): vazio, grupo `bote`, e customs desconhecidos (`agressivo_demais`, `peixe`, `xyz`).

## 4. Diff sobre LOGS REAIS de decisão — cobertura honesta

Logs inspecionados: `docs/laudo_suprema_1512/evidence_fase5_2026-12-15/` (`decisoes_repo.jsonl` 5257 linhas,
`decisoes_internal.jsonl` 23, `suprema_raw.jsonl` 769). **Nenhum contém tag de vilão, `tag_plan_shadow`
nem `bot_suggestion`** (grep = 0). Consistente com o F7 (tag/stat ZERO no pré-flop medido).

**Portanto o diff sobre dado REAL é NULO por AUSÊNCIA de tags** — não há registro de sombra de tag nos
logs para divergir. A prova (b) vem da ENUMERAÇÃO SINTÉTICA do mapeamento (§3), e a prova (a) é estrutural
(§2) e corroborada pelos registros reais, cujos `gto_recommended`/`bot_action` não têm qualquer campo
alimentado por `tag_plan`.

## 5. Cerca (caminho de clique/execução INTOCADO)

Arquivos de código tocados: `tag_plan.py`, `tag_live.py`, `tag_colors.py` (+ testes). **Nenhum** arquivo
de execução/clique/agente foi tocado (`suprema_agente`, `operar_mesa`, `action_executor`, `suprema_click`,
etc. — intactos). `cockpit_panels.py` (F2) **não** foi tocado (API pública de `tag_colors` preservada).
`player_tags.json`/`exploit_db.json` **não** foram reescritos.

## 6. Pontos para o Eduardo

1. **Enforce de exploit para `maníaco` e `nit`**: deixei `apply=None` (reconhecidas como categorias, mas
   sem hook — decisão segue base/GTO, nada arma). O plano de exploit dessas duas aguarda sua definição/
   homologação (há teoria no Cash, mas é projeto separado — não importei nada).
2. Confirmar os rótulos de display novos (sombra apenas).
