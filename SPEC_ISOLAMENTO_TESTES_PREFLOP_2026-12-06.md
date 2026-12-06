# SPEC — Endurecimento de Isolamento dos Testes Pré-flop

**Data:** 2026-12-06
**Branch:** `next/isolamento-testes-spec` (em `418106d`)
**Autor da investigação:** sessão de implementação (Claude Opus 4.8)
**Escopo:** SÓ documento. NENHUM código de produção, NENHUM código de teste.
**Gatilho:** bloqueio do 5B — a suíte pré-flop é **não-determinística por ordem de arquivo**.
**Decisão do Eduardo (06/12):** SEGURAR o 5B; endurecer o isolamento PRIMEIRO; semântica do
candidato A = "fold SÓ quando o call-off abstém" = exatamente o que o `5B.patch` já faz →
ZERO produção além do patch. O 5B fecha DEPOIS do endurecimento, com o diff intocado.

---

## 0. Resumo executivo (a resposta que o coordenador pediu)

- **Há UM defeito real, não dois.** A não-determinância é 100% explicada pelo **Defeito #1
  (sombra do Stable / module shadowing)**. O **Defeito #2 (estado global de decisão vazando
  entre testes) NÃO existe** no cérebro pré-flop — está **refutado com evidência** (§2).
- **O endurecimento é 100% infra-de-teste.** Nenhum código de decisão/produção precisa mudar.
  (Portanto NÃO há achado de produção a sinalizar — ver §3.5 para o único ponto cinza, benigno.)
- **Correção-raiz:** eliminar os `sys.path.insert(0, Stable)` dos testes (trocar pelo padrão
  self-dir) + guarda de procedência fail-loud em todo importador pré-flop.
- **Ligação F-3 (auditoria Fase 2):** é o MESMO defeito de sombra-Stable; esta spec o
  caracteriza no recorte pré-flop. Unificação sugerida em §6.

---

## 1. Defeito #1 — Sombra do Stable (module shadowing + first-import-wins) — **REAL**

### 1.1 O que é
Existem DUAS cópias dos módulos do cérebro no disco:

| Papel | Caminho | `preflop_advisor.py` (sha256-16 / bytes) |
|---|---|---|
| **Next** (o que testamos; recebe 5A/5B) | `C:\NVT_NEXT\Henrique-Next` (worktrees) | `1a52dda14dd2aa87` / 132833 |
| **Stable** (congelado) | `C:\Meus Projetos\Aplicativos\_repo_software` | `07d52e8b149be393` / 129673 |

As cópias **diferem** (conteúdo e tamanho) → carregar uma ou outra **muda o comportamento**
(ex.: o comparador do 5B `SHOVE_ZONE_MAX_BB <= _stk` só existe no Next).

Não é só `preflop_advisor`. Também existem no Stable, sombreáveis pelo mesmo mecanismo:
`auditar_cobertura_preflop.py` (usado pelo helper `_vs3bet` do Muse) e `strategy/scenarios.py`
(`classify_scenario`). O vetor é **multi-módulo**.

### 1.2 O mecanismo exato (arquivo:linha reais na base `418106d`)
1. **38 arquivos de teste** fazem `sys.path.insert(0, r"C:\Meus Projetos\Aplicativos\_repo_software")`
   em escopo de módulo. Confirmado: `grep -rl _repo_software --include=test_*.py` = **38**.
   Exemplos entre os importadores de `preflop_advisor`:
   - `test_preflop_hibrido_muse.py:23` → insere Stable; `:24` `from preflop_advisor import PreflopAdvisor`
   - `test_preflop_cold3bet_deep.py:20`
   - `test_preflop_commit_size.py:6`
   - `test_preflop_fallback_hand_aware.py:22`
   - `test_padrao_vs_limpers.py:9`
   - `test_vs3bet_premium_short_jam.py:13`
   - (+ ~32 não-importadores de preflop — `test_suprema_*`, `test_bounty_*`, `test_postflop_*`,
     `test_commit_authority_fase0.py:4`, `test_sb_complete.py:5`, `test_sitout_defend.py:5`,
     `test_squeeze_sizing.py:4`, `test_table_sticky_bind.py:3`, `test_trap_premium.py:5`,
     `test_villain_stats_shadow.py:13`, … — que também empurram Stable para `path[0]`.)

2. **`sys.path.insert(0, Stable)` persiste** por toda a sessão (nunca é removido). Ele coloca
   o Stable **à frente** do cwd (= raiz do Next) para TODO import subsequente.

3. **`sys.modules` cacheia o 1º import (first-import-wins).** O **primeiro** `import
   preflop_advisor` em escopo de módulo durante a coleta do pytest decide qual cópia fica
   cacheada para **todos** os testes seguintes. O `sys.path.insert` dos arquivos posteriores
   é inócuo: o módulo já está no cache.

4. **Qual cópia vence depende da ordem de coleta de arquivos:**
   - Se o 1º importador coletado roda **com Stable já em `path[0]`** (porque um arquivo
     coletado antes — alfabeticamente, ex. `test_bounty_autoarm`, `test_commit_authority_fase0`
     — já inseriu Stable) → **Stable** é cacheado.
   - Se o 1º importador coletado **não** tem Stable à frente (ex. subconjunto que começa por
     `test_preflop_advisor.py`, que **não** insere Stable) → **Next** (cwd) é cacheado.

### 1.3 Inventário dos importadores de `preflop_advisor` (24 arquivos)
`test_hrc_ingest`, `test_ingerir_ranges_transcritos`, `test_multiway_guard`, `test_nash_shadow`,
`test_padrao_vs_limpers`¹, `test_preflop_advisor`, `test_preflop_cold3bet_deep`¹,
`test_preflop_commit_size`¹, `test_preflop_context`, `test_preflop_fallback_hand_aware`¹,
`test_preflop_hibrido_muse`¹, `test_preflop_iso_size_e2e`, `test_preflop_live_coverage`,
`test_preflop_opens_regressao`, `test_preflop_trees`, `test_protobuf_state`, `test_roteamento`,
`test_rp01_soma_zero`², `test_shove_zone_coverage`, `test_source_linkage`,
`test_suprema_icm_stage`, `test_suprema_state`, `test_suprema_vision`,
`test_vs3bet_premium_short_jam`¹.
¹ = insere Stable antes do import. ² = insere **self-dir** (padrão defendido).

**Guarda de procedência:** os 10 `test_preflop_*` importadores verificados têm **guarda=0**
(fail-silent). Nenhum detecta se recebeu a cópia errada. (Contraste: `test_rp01_soma_zero.py:26`
usa self-dir; `test_passo5b_20bb.py` do 5B e os testes do Passo 3 têm guarda `inspect.getsource`
anti-sombra = fail-loud.)

### 1.4 Padrão de falha por ordem (prova relativa já coletada no wt-5b)
Mesma suíte de 11 arquivos `test_preflop_*` (ordem natural da linha de comando, começando por
`test_preflop_advisor` → Next cacheado):
- **BASE `cb39d7b` (sem 5B): 289 passed / 0 failed.**
- **TIP (5B aplicado): 288 passed / 1 failed** — só `test_preflop_hibrido_muse.py::test_e2e_fronteira_20bb_exato_inalterado`.

Arquivo Muse **sozinho** (insere Stable, 1º import = Stable): **50/50 passa** — porque testa a
cópia **Stable** (sem 5B; banda não dispara em 20,0). Subconjunto `equity+exploit+Muse+passo5b`
(1º importador = Muse → Stable cacheado): o guard anti-sombra do `test_passo5b_20bb.py`
**aborta a coleta** (`comparador do 5B ausente (sombra…)`) — fail-loud correto.

> **Conclusão:** o "flip" do teste do Mure entre 20,0→all_in e 20,0→fold **não** era estado de
> equity — era **Stable (sem banda-em-20) vs Next+5B (banda-em-20)**. Correção da atribuição que
> eu havia feito no relatório do 5B.

---

## 2. Defeito #2 — Estado global de decisão vazando entre testes — **REFUTADO**

O coordenador hipotetizou cache de módulo de call-off/equity/packs vazando. **Investigado e
descartado como causa de não-determinância de decisão**, com evidência:

1. **Equity é determinística.** `preflop_advisor.py:1866` assina `… iters=6000, seed=0`; `:1909-1918`
   documenta e usa cache "da EQUITY bruta (determinística dado o seed), por nó+cartas+iters+seed".
   Seed fixo (0) → sem Monte Carlo aleatório.
2. **Caches são por-instância, não de módulo.** `:438-439` `self._shove_cache = {}` /
   `self._equity_cache = {}`. `_adv()` do Muse (`test_preflop_hibrido_muse.py:168-169`) retorna
   `PreflopAdvisor.from_files(*_PACKS)` — **instância NOVA a cada chamada** → caches zerados.
   Não há singleton de módulo compartilhado entre testes.
3. **Packs carregam por-instância.** `from_files(...)`; comentário `:1910` "novo pack = novo
   advisor". Não há `_PACKS` global mutável nem `load_pack` com `lru_cache` de módulo.
4. **Único global mutável de módulo:** `_GAP_SEEN = set()` (`:158`), usado SÓ por `_log_gap`
   (`:161-183`) para **deduplicar escrita** em `logs/gaps_cobertura.jsonl`. **Não** entra em
   `caveats`, **não** altera `recommended`/`status`. Os testes afirmam sobre `r['caveats']`, não
   sobre o arquivo de log → `_GAP_SEEN` **não é observável pela decisão nem pelos testes**.

→ **Não há vazamento de estado global que afete decisão.** Toda a não-determinância observada é
o Defeito #1. **Portanto o endurecimento não exige tocar código de decisão/produção.**

---

## 3. Desenho do endurecimento (100% infra-de-teste)

Objetivo: suíte pré-flop **determinística, independente da ordem de arquivos**, sempre contra o
**Next**, sem nunca testar o Stable em silêncio. Recomenda-se o MÍNIMO (R1+R2); R3 é opcional.

### 3.1 R1 — Eliminar a raiz: remover os `sys.path.insert(0, Stable)` dos testes *(correção-raiz)*
Trocar cada `sys.path.insert(0, r"C:\Meus Projetos\Aplicativos\_repo_software")` pelo padrão
**self-dir** já usado em `test_rp01_soma_zero.py:26` e `test_anticolisao_wiring.py:23`:
```python
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
```
Isso coloca a raiz do **Next** (dir do próprio arquivo de teste) à frente, nunca o Stable.
Como TODO teste vive na árvore do Next, `preflop_advisor`/`auditar_cobertura_preflop`/`strategy`
resolvem para o Next, em qualquer ordem. Abrange os **38** arquivos (não só os pré-flop), pois
qualquer um deles, coletado cedo, envenena `path[0]` para os demais.
- **Por que resolve:** sem Stable em `path`, o first-import-wins sempre cacheia o Next.
- **Risco:** algum teste pode depender *intencionalmente* de um módulo que só existe no Stable
  (paridade). Ver `[A CONFIRMAR]` em §6 — se existir, ele deve importar sob **alias explícito**
  (`import importlib.util`/caminho dedicado), nunca sombrear o nome global.

### 3.2 R2 — `conftest.py` na raiz dos testes do Next *(cinto e suspensório)*
Um único `conftest.py` (coletado pelo pytest ANTES dos módulos de teste) que:
- **(a)** garante a raiz do Next em `sys.path[0]` uma vez (`os.path.dirname(__file__)`);
- **(b)** *(defesa)* se `preflop_advisor`/`auditar_cobertura_preflop`/`strategy.scenarios` já
  estiverem em `sys.modules` resolvidos para fora da árvore do Next, **remove-os** do cache para
  forçar reimport do Next (ou aborta com erro claro).
> Nota: conftest cobre o caso de execução a partir de cwd errado; R1 cobre a raiz. Juntos tornam
> a ordem irrelevante. R2 sozinho **não** basta se um teste reinsere Stable e é o 1º import.

### 3.3 R3 — Guarda de procedência fail-loud em todo importador pré-flop *(opcional, recomendado)*
Em cada `test_preflop_*` importador, logo após o import, afirmar que a cópia é a do Next:
```python
import preflop_advisor
assert os.path.abspath(preflop_advisor.__file__).startswith(_NEXT_ROOT), \
    f"sombra do Stable: {preflop_advisor.__file__}"
```
(ou o padrão sentinela `inspect.getsource(...)` já usado no 5B/Passo 3). Converte qualquer
sombra residual em **falha barulhenta na coleta**, nunca em teste verde-mentiroso.

### 3.4 Recomendação mínima para determinismo independente de ordem
**R1 (raiz) + R3 (fail-loud).** R1 remove a causa; R3 é a rede de segurança que impede
regressão silenciosa (alguém reintroduzir `sys.path.insert(Stable)` no futuro). R2 é um extra
barato de robustez. Nenhum toca decisão/produção.

### 3.5 Único ponto cinza (benigno, NÃO é achado de produção)
`_log_gap` escreve em `logs/gaps_cobertura.jsonl` na árvore do módulo e usa o global `_GAP_SEEN`.
É efeito colateral de log, **não** de decisão. Opcional: sob teste, redirecionar/silenciar essa
escrita (via env/monkeypatch no conftest) para não sujar a árvore. **Não** requer mudar produção
e **não** afeta determinismo dos asserts atuais. Marcado `[A CONFIRMAR]` em §6.

---

## 4. Como o 5B fecha DEPOIS do endurecimento

1. **Pin canônico do 20,0:** `test_passo5b_20bb.py` (já escrito, untracked no `wt-5b`), que usa
   um `_vs3bet` **sem** `to_call/pot` injetados e tem **guarda anti-sombra**. Com o Next sempre
   carregado, ele passa determinístico (15/15) e pinça 20,0 → fold via banda (candidato A).
2. **Reespecificar/aposentar o teste do Muse** `test_e2e_fronteira_20bb_exato_inalterado`:
   após o endurecimento, o Muse carregará o **Next+5B** de forma determinística → esse teste
   (que afirma `COLD_3BET_COMMIT_BAND_21_25 NOT in` em 20,0) **falhará de forma determinística**
   (a banda dispara). Opções: **(i)** atualizar para o candidato A (caveat presente + `fold`),
   ou **(ii)** aposentar (o pin canônico passa a ser o `test_passo5b_20bb.py`).
   **Cross-workstream (Híbrido Muse) → exige autorização explícita do Eduardo. Aqui só registro
   o plano; nenhuma mudança.**
3. **Produção do 5B:** permanece **exatamente** o `5B.patch` (1 linha). ZERO produção além do
   patch — confirmado pela refutação do Defeito #2.

---

## 5. Plano de testes — "pronto quando"

- **(P1) Invariância por ordem (prova relativa):** a suíte pré-flop produz contagens
  **idênticas** em ≥3 ordens de arquivo distintas — p.ex. (a) alfabética natural, (b) reversa,
  (c) começando pelo `test_preflop_hibrido_muse` (o pior caso atual que cacheia Stable). Mesmo
  pass/fail nas três. Hoje FALHA (Muse sozinho testa Stable).
- **(P2) Nenhuma cópia Stable testada em silêncio:** todo importador pré-flop ou prova carregar
  o Next (`__file__` sob a raiz do Next) ou **falha barulhento** na coleta. Varredura:
  `grep` não acha `sys.path.insert(0, …_repo_software…)` em nenhum `test_*.py`.
- **(P3) Critério (ii) O-6:** evidência isolada + prova relativa base-vs-tip; **zero falhas
  novas**; sem pressupor máquina limpa (comparar BASE vs TIP na mesma árvore/ordem).
- **(P4) Regressão do 5B pós-endurecimento:** com o Next determinístico, `test_passo5b_20bb.py`
  15/15 em qualquer ordem; suíte ampla verde exceto o(s) teste(s) do Muse que o item §4.2
  reespecificará sob autorização.

---

## 6. Pontos abertos `[A CONFIRMAR]`

- **[A CONFIRMAR]** Algum teste precisa, de propósito, exercitar a cópia **Stable** (teste de
  paridade/contrato Next-vs-Stable)? Se sim, ele deve importar sob **alias explícito por
  caminho** (`importlib`), nunca sombrear o nome de módulo global. Caso contrário, R1 remove
  todos os inserts de Stable sem exceção.
- **[A CONFIRMAR]** Os **38** inserts de Stable abrangem suítes não-preflop (`suprema`, `bounty`,
  `postflop`). Converter TODAS (recomendado, pois qualquer uma envenena `path[0]`) ou só as
  pré-flop neste ciclo? Recomendo todas, numa única passada de infra.
- **[A CONFIRMAR]** `logs/gaps_cobertura.jsonl` (via `_GAP_SEEN`): silenciar/redirecionar sob
  teste? (Benigno; só higiene da árvore.)
- **[A CONFIRMAR]** Ligação **F-3 (auditoria Fase 2)**: é o MESMO sombra-Stable. Unificar esta
  spec com o F-3 num único ticket de "isolamento de testes", ou manter o F-3 como guarda-chuva e
  esta como o recorte pré-flop executável primeiro? (A correção R1/R3 serve aos dois.)
- **[A CONFIRMAR]** Ordenação do pytest: assumi coleta alfabética/ordem de args. Confirmar que
  não há plugin de randomização (`pytest-randomly`) ativo que mude a ordem a cada run (se houver,
  reforça a urgência de R1 e já dá a P1 "de graça").

---

## 7. Relato de conformidade

- **Endurecimento = 100% infra-de-teste.** Nenhum defeito exige tocar produção/decisão.
  (Defeito #2 refutado; o único global `_GAP_SEEN` é só-log.) **Nenhum achado de produção a
  sinalizar.**
- Nada de código de produção/teste nesta entrega; só este documento.
- Stable intocado; sem merge/deploy; `wt-5b` intocado (5B SEGURADO; untracked preservados).
