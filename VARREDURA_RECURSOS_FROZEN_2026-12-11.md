# VARREDURA DE RECURSOS DE RUNTIME — BUILD CONGELADO (PyInstaller)
**Data:** 2026-12-11 · **Branch:** `next/fix-henrique2.0-1012` · **Frente 1 (auditoria somente-leitura)**
**Spec auditado:** `C:\NVT_NEXT\Henrique-Next\nvt_unificado.spec` (GITIGNORED — lido do disco)
**Entry/despachante frozen:** `nvtbot_main.py` (um `.exe`, subcomandos `operar/emitir/capturar/alerta/suprema/...`)

> Escopo: carregamento de recurso em **código de produção** (NÃO `dist/`, NÃO `tests/`, NÃO scripts
> `research/*` de recon que não entram no despacho frozen). "Produção" = o grafo alcançável a partir
> de `nvtbot_main.main()` pelos subcomandos reais.

---

## 1. Mecânica de resolução (duas famílias, resultado oposto no frozen)

Existem **dois** jeitos de resolver recurso no código, e eles se comportam de forma **oposta** sob PyInstaller:

**(A) `app_paths.find_data(nome, subdirs=('', 'data','ranges','logs'))`** — `app_paths.py:18`
Procura em `sys._MEIPASS` (raiz do bundle) + `base_dir()` + pai + CWD, cada um cruzado com os `subdirs`.
→ **Resolve certo no frozen** para recursos empacotados na **raiz** do bundle ou em `ranges/`/`logs/`.
Usado por: ranges validadas/deep, `exploit_db.json`, `alerta_ft.js`, `estado_mesa.json`, `grade_do_dia.json`.

**(B) `__file__`-relativo** (`os.path.dirname(os.path.abspath(__file__))` ou `Path(__file__).with_name(...)`)
No frozen, `__file__` de um módulo aponta para dentro de `_internal\` (onde o PyInstaller descompacta o
PYZ). **O diretório muda conforme o módulo foi empacotado:**
- Módulo **top-level** (ex. `emitir_seats`, `capturar_maos`, `operar_mesa` — todos importados por nome
  curto em `nvtbot_main.py`): `__file__` = `_internal\<modulo>.py` → `_HERE` = **raiz do `_internal`**.
- Módulo de **pacote** (ex. `table_reading.suit_reader`, importado como `from table_reading. ...`):
  `__file__` = `_internal\table_reading\suit_reader.py` → `with_name('x')` = `_internal\table_reading\x`.

**A causa-raiz de TODOS os defeitos abaixo é descasamento entre (B) e onde o `datas` do spec deposita o
arquivo.** Onde o código usa (A) `find_data`, está são; onde usa (B), o spec precisa depositar o recurso
**exatamente** no diretório que o `__file__` do módulo congelado aponta — e em vários casos não deposita,
ou deposita num subdiretório errado.

---

## 2. TABELA DE RECURSOS

Legenda da coluna **Bate no bundle?**: compara o path que o CÓDIGO monta (resolução B/A no frozen) com o
destino do `datas` no spec.

| # | Recurso | Quem carrega (arquivo:linha) | Resolução | No spec? | Path que o código espera (frozen) | Onde o spec põe | Bate? / Causa-raiz |
|---|---------|------------------------------|-----------|----------|-----------------------------------|-----------------|--------------------|
| 1 | `suit_templates/{s,h,d,c}.png` | `table_reading/suit_reader.py:12,15` (`Path(__file__).with_name('suit_templates')/(suit+'.png')`) | B (pacote) | **NÃO** | `_internal\table_reading\suit_templates\s.png` … | — (nenhum entry `table_reading`) | ❌ **FALTA.** Confirma bug observado (`suit_reader.py:19` "Arquivo de naipe ausente"). Alcançado por `operar` via `community_cards.read_board`→`read_suit`→`load_templates`. |
| 2 | `rank_template_assets/*.png` (112 arq.) | `table_reading/rank_templates.py:9` (`Path(__file__).with_name('rank_template_assets')`) | B (pacote) | **NÃO** | `_internal\table_reading\rank_template_assets\` | — | ❌ **FALTA.** Mesmo pacote, mesma causa. Leitura de ranks de carta no `operar`. |
| 3 | `button_template_assets/*.png` (9 arq.) | `table_reading/button_templates.py:8` (`Path(__file__).with_name('button_template_assets')`) | B (pacote) | **NÃO** | `_internal\table_reading\button_template_assets\` | — | ❌ **FALTA.** Leitura de botões (`action_buttons`) no `operar`. |
| 4 | `hud_digit_atlas.npz` | `table_reading/hud_reader.py:49` (`np.load(Path(__file__).with_name('hud_digit_atlas.npz'))`) | B (pacote) | **NÃO** | `_internal\table_reading\hud_digit_atlas.npz` | — | ❌ **FALTA.** HUD de assentos (via `reader_cache.read_seat_huds`). |
| 5 | `table_anchor_templates/{cards,chat,menu,signal}.png` (+`provenance.json`) | `table_reading/table_corner_anchors.py:65` (`Path(__file__).with_name('table_anchor_templates')/(name+'.png')`) | B (pacote) | **NÃO** | `_internal\table_reading\table_anchor_templates\` | — | ❌ **FALTA.** Âncoras de canto de mesa. |
| 6 | `emitir_seats.js` | `research/ppp_il2cpp/emitir_seats.py:206` (`open(join(HERE,'emitir_seats.js'))`, **obrigatório, fora de try**) | B (top-level) | SIM, mas subdir errado | `_internal\emitir_seats.js` (HERE=raiz) | `research/ppp_il2cpp\emitir_seats.js` | ❌ **MAL-RESOLVIDO.** Confirma bug `emitir_seats.py:206` FileNotFoundError `...\_internal\emitir_seats.js`. Módulo é top-level (import curto em `nvtbot_main`) → HERE=raiz; spec empacota no subdir. **Crash duro do subcomando `emitir`.** |
| 7 | `capturar_maos.js` | `research/ppp_il2cpp/capturar_maos.py:202` (**obrigatório**) **e** `emitir_seats.py:278` (best-effort) | B (top-level) | SIM, mas subdir errado | `_internal\capturar_maos.js` | `research/ppp_il2cpp\capturar_maos.js` | ❌ **MAL-RESOLVIDO.** Mesma causa do #6. **Crash duro do subcomando `capturar`** (`:202` fora de try); no `emitir` degrada só o H2N (dentro de try). |
| 8 | `ler_tiles.js` | `research/ppp_il2cpp/emitir_seats.py:223` (best-effort, dentro de try) | B (top-level) | **NÃO** | `_internal\ler_tiles.js` | — | ❌ **FALTA** (nem no spec). Degrada binding multi-mesa (tiles.json) — não derruba o emitter. Casa com a "lacuna tiling P0-1" da memória. |
| 9 | `alerta_ft.js` | `research/ppp_il2cpp/alerta_ft.py:119` (`open(find_data('alerta_ft.js'))`) | **A** | SIM (raiz `.`) | `_MEIPASS\alerta_ft.js` (via find_data) | `.` (raiz) | ✅ **OK.** "fix 1.3" — usa find_data + spec na raiz. |
| 10 | `painel_cockpit.html` | `painel_cockpit.py:47,806,1116` (`_TEMPLATE = join(_HERE,'painel_cockpit.html')`, `_read_template`) | B (top-level) | SIM (raiz `.`) | `_internal\painel_cockpit.html` (_HERE=raiz) | `.` (raiz) | ✅ **OK.** `painel_cockpit` é top-level → _HERE=raiz; spec na raiz bate (fix 10/12). |
| 11 | `nvt-ranges-validados.json` | `operar_mesa.py:321` / `observar_estado.py:31` / `auditoria_preflop_completa.py:14` (`find_data(...)`) | **A** | SIM (`.` **e** `ranges`) | `_MEIPASS\nvt-ranges-validados.json` | `.` + `ranges` | ✅ **OK.** |
| 12 | `nvt-ranges-deep.json` | `operar_mesa.py:322` / `observar_estado.py:32` (`find_data`) | **A** | SIM (`.` + `ranges`) | `_MEIPASS\nvt-ranges-deep.json` | `.` + `ranges` | ✅ **OK.** |
| 13 | `exploit_db.json` | `operar_mesa.py:608` (`find_data('exploit_db.json')`) ; `plano_mesa.py:22` usa `__file__/logs` | **A** (operar) | SIM (`logs`) | `_MEIPASS\logs\exploit_db.json` (subdir `logs` do find_data) | `logs\exploit_db.json` | ✅ **OK** pela rota `operar` (find_data cobre subdir `logs`). ⚠️ `plano_mesa.py:22` monta `__file__/logs/exploit_db.json` → `_internal\logs\...` que também bate com o spec; ok. |
| 14 | `strategy_data/ranges_reg_life_homologado.json` | `operar_mesa.py:326` (`join(dirname(__file__),'strategy_data')`) | B (top-level) | SIM | `_internal\strategy_data\ranges_reg_life_homologado.json` | `strategy_data\...` | ✅ **OK.** operar_mesa top-level → `_internal\strategy_data` = destino do spec. |
| 15 | `strategy_data/postflop_solver/*` (inclui `sb40_srp_shadow.json.gz`, `turn_pack_24boards.json.gz`, `btn_vs_bb_*.json`) | `solver_srp_shadow.py:43`, `solver_sb40_shadow.py:22`, `solver_turn_shadow.py:33`, `solver_cbet_shadow.py:49`, `postflop_homologation.py:23` (todos `__file__/strategy_data/postflop_solver/...`) | B (top-level) | SIM (dir inteiro) | `_internal\strategy_data\postflop_solver\` | `strategy_data\postflop_solver` | ✅ **OK** (shadow mods são top-level → _internal\strategy_data bate). |
| 16 | `strategy_data/preflop_trees/*` | `preflop_tree_book.py:14` (`Path(__file__).resolve().parent/'strategy_data/preflop_trees'`) | B (top-level) | SIM (dir) | `_internal\strategy_data\preflop_trees\` | `strategy_data\preflop_trees` | ✅ **OK.** |
| 17 | `strategy_data/preflop_hrc/*` | packs HRC (ingest/advisor) | B (top-level) | SIM (dir) | `_internal\strategy_data\preflop_hrc\` | `strategy_data\preflop_hrc` | ✅ **OK** quanto ao PATH (defeito de conteúdo soma-0 é outra frente). |
| 18 | `logs/exploit_db.json` (semente) | spec `datas` linha 24 | — | SIM | — | `logs\exploit_db.json` | ✅ embarcado (consumido via #13). |
| 19 | `assets/nvt.ico` + `Logótipo NVT Poker Team transparente.png` | `nvt_unificado.spec` (ícone do EXE) ; **logo**: `iniciar_suprema.py:43` `LOGO_PNG = r"C:\Meus Projetos\Aplicativos\Logótipo...png"` | B/abs | parcial | ícone: via `EXE(icon=...)` ok | `assets\` (condicional) | ⚠️ **FRÁGIL.** `iniciar_suprema.py:43` usa **caminho absoluto hardcoded** (não `find_data`) → em outra máquina o logo do Wizard some (best-effort, não crash). Baixa severidade. |

### Recursos fora de escopo (confirmados NÃO-produção no frozen)
Os `.js` `discrim_mesa.js`, `emitir_seats_multi.js`, `actions.js`, `recon*.js`, `hook_*.js`,
`emitir_tiles`→`ler_tiles` standalone, e os scripts `research/suprema_cocos/*.js`
(`suprema_capture_agent.js`, `inject_recon.js`, `inject_emit.js`) são carregados só por scripts de
**recon/diagnóstico** que **não** estão nos `hiddenimports` nem são importados por nenhum módulo
despachado por `nvtbot_main`. Não precisam estar no bundle. (A Suprema em produção usa `suprema_net`
hook de rede, não os `.js` Frida de recon — confirmar numa Frente de Suprema se algum `suprema_*`
despachado abre `.js`; nesta varredura nenhum caminho `suprema_agente/suprema_operar/iniciar_suprema*`
abre arquivo `.js`.)

---

## 3. RESUMO RANKEADO (severidade)

**P0 — CRÍTICO (crash duro de subcomando de produção):**
1. **Assets de `table_reading/` (itens #1–#5): 5 grupos, nenhum no spec.** O mais grave é
   `suit_templates/*.png` (#1) — leitura de naipe na mão viva do `operar` quebra na primeira carta
   (bug já observado). Junto caem ranks (#2), botões (#3), HUD (#4) e âncoras (#5). **Correção: acrescentar
   um entry `datas` do pacote `table_reading` inteiro** (`('table_reading/suit_templates','table_reading/suit_templates')` etc., ou
   coletar o diretório), de modo que caiam em `_internal\table_reading\...`.
2. **`emitir_seats.js` (#6)** — load obrigatório (`:206`, fora de try) → `FileNotFoundError` derruba o
   subcomando `emitir`. Spec empacota em `research/ppp_il2cpp\` mas o código (módulo top-level) procura em
   `_internal\` (raiz).
3. **`capturar_maos.js` (#7)** — idêntico; load obrigatório em `capturar_maos.py:202` → derruba o
   subcomando `capturar`. Mesmo descasamento de subdir.

**P1 — ALTO (degrada feature, sem crash):**
4. **`ler_tiles.js` (#8)** — ausente do spec; best-effort em `emitir_seats.py:223`. Sem ele o binding
   multi-mesa (tiles.json) não sobe → multi-tabling fica sem bind (lacuna tiling P0-1).

**P2 — BAIXO:**
5. **Logo do Wizard Suprema (#19)** — caminho absoluto hardcoded em `iniciar_suprema.py:43`; best-effort,
   só afeta o logo em máquinas que não sejam a do dev. Trocar por `find_data` resolveria.

**Correção de FUNDO comum aos #6/#7/#8:** os três `.js` de PPPoker são abertos por `__file__/HERE` de
módulos que o despachante importa por **nome curto** (viram top-level → HERE=raiz do `_internal`).
Ou (a) o spec deposita esses `.js` **na raiz** (`'.'`) como já faz com `alerta_ft.js`, **ou** (b) o código
passa a usar `find_data(...)`. A opção (a) é a mínima e consistente com o padrão que já funciona (#9).

---

## 4. DESENHO DO TESTE DE COMPLETUDE DO BUNDLE (não implementado — só o desenho)

**Objetivo:** garantir, a cada build, que **todo recurso da tabela §2 existe no path exato que o código
congelado vai procurar** — travando a build quando faltar, em vez de descobrir ao vivo (como aconteceu
com `suit_templates` e `emitir_seats.js`).

**O que verifica (um caso por linha da tabela §2 marcada ✅/❌):** para cada recurso, a existência do
arquivo no **path derivado da MESMA regra de resolução que o runtime usa**, dentro do artefato
`dist\Henrique\_internal\`:
- Recursos resolvidos por `find_data` (família A): existe em `_internal\<nome>` **ou** em um dos
  `subdirs` (`ranges\`, `logs\`) — espelhar a busca de `app_paths.find_data`.
- Recursos `__file__`-relativos top-level (família B-raiz): existe em `_internal\<nome>` (ex.
  `emitir_seats.js`, `capturar_maos.js`, `ler_tiles.js`, `painel_cockpit.html`).
- Recursos de pacote (família B-pacote): existe em `_internal\table_reading\<subdir>\<arquivo>`
  (suit/rank/button/anchor/npz).
- Diretórios inteiros (`strategy_data\postflop_solver`, `preflop_trees`, `preflop_hrc`): existe o
  diretório **e** pelo menos os arquivos-semente nomeados nos loaders (ex. `sb40_srp_shadow.json.gz`).

**Estrutura (um MANIFESTO declarativo + um verificador):**
```
# bundle_manifest.py (lista única, fonte da verdade — derivada da tabela §2)
REQUIRED = [
  # (regra, path_relativo_ao_internal, [arquivos_ou_glob])
  ("pkg",  "table_reading/suit_templates",       ["s.png","h.png","d.png","c.png"]),
  ("pkg",  "table_reading/rank_template_assets",  ["*.png"]),        # >=112
  ("pkg",  "table_reading/button_template_assets",["*.png"]),        # >=9
  ("pkg",  "table_reading",                        ["hud_digit_atlas.npz"]),
  ("pkg",  "table_reading/table_anchor_templates",["cards.png","chat.png","menu.png","signal.png"]),
  ("root", ".", ["emitir_seats.js","capturar_maos.js","ler_tiles.js",
                 "alerta_ft.js","painel_cockpit.html",
                 "nvt-ranges-validados.json","nvt-ranges-deep.json"]),
  ("root", "logs", ["exploit_db.json"]),
  ("dir",  "strategy_data/postflop_solver", ["sb40_srp_shadow.json.gz","turn_pack_24boards.json.gz"]),
  ("dir",  "strategy_data/preflop_trees",   ["*"]),
  ("dir",  "strategy_data/preflop_hrc",     ["*"]),
  ("file", "strategy_data", ["ranges_reg_life_homologado.json"]),
]
```
```
# test_bundle_completo.py  (roda PÓS-build, aponta p/ dist\Henrique\_internal)
#   para cada item: resolve o path esperado e asserta existência (+ contagem mínima p/ globs).
#   Falha lista TODOS os faltantes de uma vez (não aborta no 1º), com o path exato esperado.
```

**Onde roda (gate de entrega):**
1. **Degrau 1 — paridade com o spec (rápido, sem build):** parsear `nvt_unificado.spec` e checar que cada
   `("...")` do MANIFESTO tem um `datas` que o depositaria no path esperado. Pega regressão de spec sem
   precisar buildar. (Teria pego #1–#8.)
2. **Degrau 2 — pós-build real:** depois de `pyinstaller nvt_unificado.spec`, rodar
   `test_bundle_completo.py` contra `dist\Henrique\_internal\`. **Exit code != 0 → a build falha**
   (no `instalador-0612`/pipeline de empacotamento, antes do smoke do cockpit). É a prova física; pega
   também recurso que o spec lista mas o PyInstaller colocou noutro lugar.
3. **Degrau 3 (opcional) — smoke de import congelado:** `Henrique.exe emitir --dry` / `operar --selftest`
   que só carrega os recursos e sai 0, garantindo que a REGRA de resolução (não só a presença do arquivo)
   casa de ponta a ponta.

**Princípio (LEI "validar no artefato que RODA"):** o manifesto deve derivar a regra de path do MESMO
código de resolução (importar `app_paths.find_data` e espelhar `__file__`→`_internal`), para o teste não
ter sua própria noção de onde o recurso "deveria" estar — senão ele passa e o runtime quebra, que é
exatamente o modo de falha de hoje.
