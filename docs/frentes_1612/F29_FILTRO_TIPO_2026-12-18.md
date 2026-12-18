# F29 — Filtro de TIPO (chips) na Grade do Dia do cockpit

**Data:** 2026-12-18 · **Superfície:** `painel_cockpit.html` (código protegido no commit `bbf1582`)
**Frente de fechamento:** doc + testes para homologação/merge (sem tocar lógica).
**Alimentação (Python):** `suprema_grade_online.py` (`_type_label`, `band_for`).

---

## 1. O que o filtro faz

A Grade do Dia já tinha dois filtros de `<select>`: **Faixa** (band) e **Modalidade**
(NLH/PLO), mais três checkboxes (série / selecionados / dia inteiro). O F29 acrescenta
um filtro de **TIPO** de torneio, como **chips de multisseleção** (não um `<select>`):

- Cada chip é um tipo presente na grade do dia (ex.: `Regular`, `PKO`, `Mystery`,
  `Turbo`, `Hyper`). Torneio sem tipo cai no balde `—`.
- **Clicar** num chip liga/desliga aquele tipo. Vários chips ligados = **união**
  (mostra torneios de qualquer um dos tipos marcados — OR, não AND).
- **Nenhum** chip ligado = **todos** os tipos (filtro neutro; não esconde nada).
- Os chips são **derivados da grade carregada**: só aparecem os tipos que existem
  naquele dia. Se um tipo some da grade (reimport/novo dia), uma seleção morta
  daquele tipo é **solta automaticamente**.

O filtro de TIPO **coexiste** com os demais: um torneio aparece se passar em TODOS os
filtros (Faixa **E** Modalidade **E** série/selecionados **E** TIPO). O TIPO é o único
que é OR *internamente* (entre os chips marcados).

> **TIPO ≠ FAIXA.** São dois eixos independentes. "Tipo" é a estrutura do torneio
> (`t.type`). "Faixa" é a faixa de buy-in (`t.band`: MICRO/LOW/ACIMA). Veja §4.

## 2. Como o usuário usa

1. Abrir o cockpit → aba **Grade do Dia**.
2. Na barra de filtros, ao lado de *Faixa* e *Modalidade*, o rótulo **Tipo** mostra os
   chips do dia.
3. Clicar nos tipos de interesse (ex.: só `PKO`); clicar de novo desliga. A timeline
   re-renderiza no clique.
4. Combinar à vontade com Faixa/Modalidade/checkboxes. Para "limpar" o filtro de tipo,
   basta desligar todos os chips.

**Correção de 1ª interação (parte do `bbf1582`):** se o usuário tocava um filtro
*antes* de a grade ter sido buscada do servidor, `renderTimeline()` dispara
`loadGrade()` e re-renderiza — acaba o "às vezes vai, às vezes não" da primeira
interação com a tela vazia.

## 3. Onde o código vive (mapa do `bbf1582`)

Tudo em `painel_cockpit.html` (o `bbf1582` foi commit de **proteção** — o código só
existia no working tree da worktree, refém de um reset; não mudou comportamento de
outra superfície):

| Peça | Papel |
|------|-------|
| `#f-type` (HTML, barra `#grade-filter`) | contêiner inline dos chips |
| `TYPE_SEL = new Set()` | estado da seleção (tipos ligados) |
| `gradeTypes()` | tipos únicos e ordenados **derivados** de `GRADE.tournaments` (`t.type`, faltando → `—`) |
| `renderTypeFilter()` | pinta os chips; solta seleção morta; marca `aria-pressed` no ligado |
| `gradeFilter(t)` + linha `if(TYPE_SEL.size && !TYPE_SEL.has(t.type\|\|"—")) return false;` | aplica o filtro (vazio = passa tudo) |
| listener de clique em `#f-type` | liga/desliga o chip, re-renderiza |
| `loadGrade()` chama `renderTypeFilter()` | chips refletem a grade recém-carregada |
| guarda em `renderTimeline()` | 1ª interação antes do fetch → carrega e re-renderiza |

## 4. A regra de TIPO e a regra de FAIXA (alimentação Python)

Os chips e a coluna *Faixa* são **alimentados pelo lado Python**, no importador da
grade online (`suprema_grade_online.py`). O JS só **lê** `t.type` e `t.band` prontos.

### 4.1 Tipo — `_type_label(row)` (ordem dos ramos importa)

1. nome contém `mystery` → **Mystery** (vence até sobre `isKO`)
2. `isKO` verdadeiro → **PKO**
3. nome contém `hyper` → **Hyper** (vence sobre `turbo`)
4. nome contém `turbo` → **Turbo**
5. senão → **Regular**

### 4.2 Faixa de buy-in — `band_for(buyin)` (decisão do Eduardo, 15/12)

Limiares em R$, constantes `BAND_MICRO_MAX = 40` / `BAND_LOW_MAX = 80`:

| Buy-in (R$) | Faixa |
|-------------|-------|
| `<= 40` | **MICRO** |
| `41 .. 80` (`> 40` e `<= 80`) | **LOW** |
| `> 80` | **ACIMA** |
| ausente / inválido | `""` (sem faixa) |

Bordas (inclusivas no teto): `40 → MICRO`, `40.01 → LOW`, `80 → LOW`, `80.01 → ACIMA`.

## 5. Testes (fechamento)

Dois arquivos novos, **offline/puros**, sem rede e sem GUI:

- **`test_f29_filtro_tipo.py`** — pytest/unittest, duas naturezas:
  - *Alimentação (Python):* bordas de `band_for` (MICRO/LOW/ACIMA, incl. inválido e
    as constantes), ramos de `_type_label` (prioridade Mystery, isKO→PKO, hyper>turbo,
    default Regular) e garantia de que a **grade real** (fixture `mtt_2026-12-15.json`)
    só produz tipos conhecidos (nada de chip-surpresa).
  - *Filtragem (JS embarcado):* roda o harness Node sobre o HTML real e exige exit 0.
    Pulado com `skipUnless(node)` se o ambiente de homologação não tiver Node.
- **`f29_type_filter_harness.js`** — harness Node que **extrai** o bloco real
  (`gradeFilter`/`gradeTypes`/`renderTypeFilter`) de `painel_cockpit.html` e o executa
  num sandbox mínimo (stubs de `$`/`GRADE`/`TYPE_SEL`). Não reimplementa a lógica:
  prova o **código embarcado**. Cobre 10 asserções:
  1. tipos derivados: únicos + ordenados + bucket `—`
  2. seleção vazia **não quebra** a grade (passa tudo)
  3. um tipo → só aquele tipo
  4. multisseleção → união
  5. bucket `—` pega os sem tipo
  6. tipo ausente na grade → vazio real (sem crash)
  7. **coexistência** com o filtro de Faixa (PKO & MICRO → só o torneio que é os dois)
  8. `renderTypeFilter` solta seleção morta (tipo que saiu da grade)
  9. `renderTypeFilter` marca `aria-pressed="true"` no chip ligado
  10. `renderTypeFilter` com grade vazia → `innerHTML` vazio (sem crash)

**Resultado:** `test_f29_filtro_tipo.py` → **10 passed** (inclui o harness via
subprocess). Suítes irmãs (`test_suprema_grade_online.py`, `test_grade_import.py`,
`test_grade_import_endpoint.py`) → **23 passed**, sem regressão.

## 6. Estado

Pronto para homologação/merge. Doc + testes adicionados sobre o `bbf1582` (que só
protegeu o código). Sem mudança de lógica, sem tocar pack vivo, sem tocar outra
superfície. Merge serial conforme adjudicação da Camille / palavra do Eduardo.
