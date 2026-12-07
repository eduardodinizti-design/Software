# INSTALADOR NVT Henrique — Notas de Build (2026-12-07)

**Branch:** `next/instalador-0612` · **Tip de origem:** `be2f252` · **Alvo:** instalar o agente
da Suprema no notebook do Eduardo (segunda) para seguir os testes práticos.
**Regras honradas:** nada armado por padrão (modo observação/DRY), zero credenciais embutidas,
Stable intocado, sem merge na main.

> **STATUS (revisão adversarial, 2026-12-07):** (1) **mecânica** corrigida — os 3 packs são
> **EMBARCADOS** no setup (staging no build, sem `external`) e chegam a um **PC limpo** (defeito
> anterior: `external` → skip silencioso). (2) **conteúdo** (AA-fold) **CONSERTADO** — quarentena dos
> packs vivos (99 nós, branch `next/p0-dado-packs-vivos`, Camille APROVA); a build embarca os packs já
> consertados. Ver **§9**. **Falta só:** instalar o **Inno Setup** e gerar o `setup.exe` (§6; PyInstaller
> já presente, app congelado passou no smoke) → smoke do setup → teste no notebook. **Ainda não gerado**
> o `.exe`; não afirmar prontidão até o smoke do setup gerado passar.

---

## 1. Conteúdo do pacote

| O quê | Como entra |
|---|---|
| **Código `be2f252` congelado** (PyInstaller onedir) | `dist\Henrique\Henrique.exe` + `dist\Henrique\_internal\` — dispensa Python e dispensa instalar Frida/OpenCV/Pillow/tesserocr (vão dentro do `.exe`). |
| **Ranges**: `nvt-ranges-validados.json` (48,5 MB), `nvt-ranges-deep.json` (3,6 MB), `nvt-ranges-eduardo.json` (206 KB, AUTORIDADE) | **EMBARCADOS** no setup (staging `dist\staging_ranges` populado pelo `build_installer.ps1`, **sem `external`**). O instalador grava nos **dois** lugares: `C:\Meus Projetos\Aplicativos\` (caminho FIXO que o código carrega) **e** `{app}\` (para o `app_paths.find_data`). *Conteúdo* dos packs CONSERTADO (AA-fold quarentenado, §9).* |
| **Arte**: `nvt.ico`, `Logótipo NVT Poker Team transparente.png` | Em `{app}\assets` + nos caminhos fixos que o Wizard espera. |
| **Scripts Frida (il2cpp)** `research\ppp_il2cpp\*.js` | Embutidos no `_internal` (caminho PPPoker). Suprema usa hook **inline** (`suprema_net._AGENT`), não precisa de `.js` solto. |
| **Atalhos** | Menu Iniciar + Área de Trabalho: **"NVT Henrique — Painel"** (`Henrique.exe painel`) e **"NVT Henrique — Agente (Suprema)"** (`Henrique.exe suprema`). |
| **Primeiros passos / checklist da sessão viva** | `install\primeiros_passos.txt` (mostrado na última página do Wizard, flag `isreadme`). |

Entregáveis versionados (nesta branch): `install\henrique.spec`, `install\henrique_setup.iss`,
`install\build_installer.ps1`, `install\smoke_test.ps1`, `install\primeiros_passos.txt`,
`install\smoke\*.log`, este `INSTALADOR_NOTAS.md`. **O `.exe`/setup e o freeze NÃO são
versionados** (binário grande/regenerável) — ver §7.

---

## 2. Caminho de runtime escolhido: **PyInstaller (congelado)** — e o porquê

- **Decisão:** `--onedir` **windowed** (`console=False`), despachante `nvtbot_main.py`
  (`Henrique.exe <sub>`), via `install\henrique.spec`. PyInstaller **6.22.3**, Python **3.12.10**.
- **Por quê congelar:** o notebook é máquina nova — congelar elimina o maior risco de "PC limpo"
  (Python ausente/na versão errada, `pip install` falhando, Frida/tesserocr sem wheel). O `.exe`
  leva o interpretador e **todas** as libs nativas (`collect_all` de `frida`, `cv2`, `tesserocr`).
  **Frida NÃO precisa ser instalado** no notebook — vai dentro do `.exe`.
- **Por que windowed:** LEI "instalação profissional" = ZERO console. O `rthook_noconsole.py`
  (runtime hook do spec) aponta `sys.stdout/err` para um sink seguro antes de qualquer `print`,
  e o launcher redireciona o stdout dos filhos para `logs\suprema_*.log`.
- **Por que onedir (não onefile):** liga mais rápido (sem descompactar a cada boot) e o
  antivírus reclama menos; o custo é a pasta `_internal` (~510 MB em disco).
- **Entry unificado:** o mesmo `.exe` sobe Suprema (`suprema`, `suprema-agente`), PPPoker
  (`iniciar`, `operar`, …), `painel` e `multi`. Quando congelado, o launcher re-invoca o
  **próprio** `sys.executable` para os filhos (não procura `python.exe`).

---

## 3. MAPA DE CAMINHOS ABSOLUTOS (auditoria — risco nº 1)

Auditoria por `grep` de `C:\`, `C:/`, `_repo_software`, `NvtVoz`, `tacao`, `NVT_NEXT`,
`Meus Projetos` em **todos** os `.py` do worktree (`be2f252`). ~110 ocorrências. O P-2
(`app_paths.app_home()/anchor()`) já ancorou os caminhos **relativos-ao-CWD**; abaixo o que
restava de **ABSOLUTO**, classificado e com a resolução de **cada um**. Nenhuma referência
quebrada silenciosa.

### 3.1 RUNTIME-CRÍTICO (afeta a decisão do agente) — **1 ocorrência**

| Arquivo:linha | Referência | Impacto | Resolução do instalador |
|---|---|---|---|
| `assistir_suprema.py:26-32` | `PACK/DEEP/EDUARDO = C:\Meus Projetos\Aplicativos\nvt-ranges-*.json` | **CRÍTICO**: o agente da Suprema decide via `assistir_suprema.load_advisor()`, que só carrega os packs **existentes** nesse caminho fixo. Sem eles → `packs` vazio → o cérebro não decide (pré-flop). | O instalador **EMBARCA os 3 packs** (staging `dist\staging_ranges`, **sem `external`** — correção do defeito anterior em que `external` apontava p/ o próprio caminho fixo e dava skip silencioso num PC limpo) e os grava em `C:\Meus Projetos\Aplicativos\` (tarefa `fixedranges`, marcada por padrão) **e** em `{app}\`. (A mecânica de CAMINHO foi corrigida; o smoke test T3 validou a leitura do caminho fixo. O **conteúdo** dos packs — AA-fold — é defeito à parte, §9.) |

> **Por que "recriar a pasta" e não corrigir o código:** o enunciado permite resolver por
> *"recriar a estrutura esperada OU gravar a pasta escolhida em config/env"*. Corrigir
> `load_advisor` para passar por `app_paths.find_data` mexe em **módulo de decisão** (exige
> SPEC+DIFF/revisão da Camille, fora do escopo de um agente que monta instalador) e produção
> deixaria de ser byte-idêntica. Fica como **follow-up de código** recomendado (§8).

### 3.2 RUNTIME — cosmético / opcional / externo (nos módulos que o `.exe` roda)

| Arquivo:linha | Referência | Classe | Resolução |
|---|---|---|---|
| `iniciar_suprema.py:43` | `LOGO_PNG` (png do cabeçalho do Wizard) | Cosmético | Instalador grava o PNG no caminho fixo; se faltar, o Wizard roda sem o logo. |
| `iniciar_suprema.py:45` | `ICON_ICO` fallback (`NVT-Mesas-src\assets\nvt.ico`) | Cosmético | Instalador grava `nvt.ico` em `{app}\assets` **e** no caminho fixo; define `HKCU\Environment\NVT_TRACKER_ROOT={app}\assets` → o caminho **primário** do ícone resolve. |
| `iniciar_suprema.py:39`, `suprema_agente.py:42`, `iniciar_suprema_duo.py:20`, `capturar_suprema_net.py:33` | `NvtVoz\nvttracker` (TRACKER_ROOT / `_TRK`) | Opcional | É o parser externo (watcher/overlay/DB + re-validação de saldo H2N). **Env-overridável** (`NVT_TRACKER_ROOT`). Sem ele, o agente **ainda roda e salva as mãos** (observação) — só não ingere no banco nem re-valida. Documentado como lacuna conhecida. |
| `iniciar_suprema.py:110`, `iniciar_suprema_duo.py:39` | glob `C:\Program Files\Python3*\python.exe` | No-op quando congelado | Só usado no `_find_python` em modo FONTE; congelado, os filhos usam `sys.executable`. |
| `iniciar_henrique.py:37` | `NVT_ICON` → `nvttracker\nvt.ico` | Cosmético/opcional | Env-overridável; launcher legado, fora do despacho padrão. |
| `suprema_addon.py`, `suprema_bust.py`, `suprema_results.py`, `suprema_sitout.py`, `suprema_tile_binder.py`, `vision_yolo\ocr_read.py` | `...\Tesseract-OCR\tesseract.exe` (candidatos) | **Pré-req externo** | Candidatos + fallback `shutil.which`. O Wizard **verifica** e orienta instalar (§4). Sem Tesseract, só o anti-sit-out fica off; decisão/salvamento seguem. |
| `emitir_seats.py:275` | `NVT_H2N_BASE` ou `C:\Hand2Note4Hh\PPPoker` | Opcional (PPPoker) | Env-overridável; base dos `.txt` do H2N no fluxo PPPoker. |
| `research\ppp_il2cpp\alerta_ft.py:29`, `capturar_maos.py:22` | `_REPO = ...\_repo_software` (insert no path) | Inócuo quando congelado | O bundle já está no path (hidden imports); inserir um dir inexistente não quebra. Fluxo PPPoker. |
| `emitir_seats.py:41` | `REPO = abspath(join(HERE,'..','..'))` | **Já portátil** | Relativo — não é absoluto. ✓ |

### 3.3 TEST / DEV / INGEST / RESEARCH — **não embarcam no runtime, não rodam no notebook**

- **Todos os `test_*.py`**: `sys.path.insert(0, r"C:\Meus Projetos\Aplicativos\_repo_software")`
  + `PACK/DEEP/VAL` fixos. São **testes** — não são entry points nem rodam na máquina do Eduardo.
  (O `conftest.py:18` `_STABLE_NC` e os guards `'_repo_software' not in __file__` são infra de
  isolamento de teste — ver memória F-3/isolamento.)
- **Ferramentas de ingestão/auditoria/dev** (`auditar_*.py`, `auditoria_preflop_completa.py`
  [já usa `find_data`], `gap_map_preflop.py`, `pipeline_ingest.py`, `grade_felt_rois.py`,
  `sync_ranges.py:121`, `transcrever_sb_vs_open.py`, `ingerir_sb_vs_open.py`, `fixtures\*`,
  `snap_burst.py`): defaults fixos mas **sobrescrevíveis por argumento**; não são chamadas pelo
  launcher/despacho; não são o fluxo do notebook.
- **Research de outras salas** (`research\kkpoker_electron\recon_kkpoker.py`, X-Poker): dev.
- **Portáteis (✓)**: `operar_mesa.py:320-322`, `observar_estado.py:30-32`, `painel.py`,
  `villain_stats_shadow.py` — já passam por `app_paths.find_data`.

> **Nota sobre `COMO_INSTALAR_BOT.txt`:** o teste rápido sugerido lá
> (`python auditoria_preflop_completa.py`) hoje passa por `find_data` (ok); mas é um check de
> DEV com Python — no notebook use os atalhos, não esse comando.

---

## 4. Pré-requisitos (tratados, não presumidos)

| Pré-req | O `.exe` precisa? | Como o instalador trata |
|---|---|---|
| **Python 3.12** | **NÃO** (vai congelado) | — |
| **Frida 17.26.2** | **NÃO** (collect_all embute no `.exe`) | — |
| **OpenCV / Pillow / tesserocr / pywin32** | **NÃO** (embutidos) | — |
| **Tesseract-OCR** (externo) | Só p/ o **anti-sit-out** (OCR do "Estou de volta") | Wizard **verifica** 3 locais e, se ausente, mostra MsgBox com o link UB-Mannheim e a pasta padrão. App funciona sem ele (sem anti-sit-out). |
| **Suprema Poker** instalada + logada | Sim (o agente anexa por rede, read-only) | Wizard/primeiros-passos instruem abrir numa mesa, tiles numa janela, Lobby fechado. |
| **Microsoft VC++ Runtime** | Não (VCRUNTIME140*.dll vão no `_internal`) | — |
| **nvttracker** (NvtVoz) | **NÃO** p/ observação | Opcional (banco/HUD/re-validação). `NVT_TRACKER_ROOT` env. Lacuna documentada. |

Credenciais/senhas: **nenhuma**. `NVT_STOP_LOSS`: **não definido** pelo instalador (é número do
Eduardo ao armar). `suprema_armed.flag`: **não criado** → sobe sempre em DRY.

---

## 5. Resultado do SMOKE TEST — **VERDE** (build congelada, pasta limpa)

Script: `install\smoke_test.ps1` · Log: `install\smoke\smoke_2026-12-07_020131.log`
(cópia em `install\smoke\ULTIMO_SMOKE.log`). Executado na máquina de build, em pasta
**limpa** (sandbox em `%TEMP%`, CWD independente — exercita o endurecimento P-2).

| Teste | O que prova | Resultado |
|---|---|---|
| **T1 — Painel** (`Henrique.exe painel`, congelado) | `.exe` dá boot, despacha `painel`, abre a janela Tkinter sem crash (imports: `session_summary`, `app_paths`, tkinter). | **VERDE** (processo vivo após 8 s). |
| **T2 — Launcher/observação** (`Henrique.exe suprema`, congelado) | `.exe` despacha `iniciar_suprema`, abre o Wizard **sem Suprema aberta** — não anexa, não clica (observação pura). | **VERDE** (processo vivo após 8 s). |
| **T3 — Cérebro + ranges OFFLINE** (`assistir_suprema --selftest`, caminho fixo) | `load_advisor()` acha os 3 packs em `C:\Meus Projetos\Aplicativos\` e decide (BTN J8s→raise; AA→raise). Prova o resgate do runtime-crítico §3.1. | **VERDE** (`exit=0`). |

**Veredito: VERDE** para boot + observação do app congelado. Limitações do teste (honestas):
T1/T2 provam boot/imports/janela por **liveness de processo** (sessão sem interação GUI
manual, Suprema não aberta — logo o fluxo de clique ao vivo **não** foi exercitado aqui; isso é
a sessão viva do notebook). T3 roda pela **fonte** (o agente congelado só decide com cliente
vivo), mas sobre os **mesmos módulos** que estão no bundle (`assistir_suprema`+`preflop_advisor`
estão nos hidden-imports e o T2 provou que a cadeia `suprema` importa).

---

## 6. Inno Setup — **ÚNICO pré-requisito faltante na máquina de build** (BLOCKER do setup.exe)

`ISCC.exe` **não está** na máquina (procurado em `C:\Program Files\Inno Setup 6\`,
`C:\Program Files (x86)\Inno Setup 6\` e no PATH — ausente). **Sem ele não há como gerar o
`NVT-Henrique-2026-12-07-be2f252-setup.exe`.** Tudo o mais está pronto: freeze VERDE, `.iss`
completo, auditoria, notas e smoke test.

**Passo exato para destravar (instalar o Inno Setup 6):**
1. Baixar: https://jrsoftware.org/isdl.php → *innosetup-6.x.x.exe* (inclui o idioma
   *Brazilian Portuguese*, usado pelo `.iss`).
2. Instalar (padrão → `C:\Program Files (x86)\Inno Setup 6\`).
3. Gerar o setup com **um comando** (da raiz do worktree):
   ```powershell
   powershell -ExecutionPolicy Bypass -File install\build_installer.ps1
   ```
   (faz o freeze + compila o `.iss`; saída em `dist\NVT-Henrique-2026-12-07-be2f252-setup.exe`).
   Ou só compilar, se o freeze já existe:
   ```
   "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" install\henrique_setup.iss
   ```

---

## 7. Onde estão os artefatos de build (não versionados)

- **Freeze (app congelado):** `C:\NVT_NEXT\wt-instbuild\dist\Henrique\` (Henrique.exe + `_internal`, ~510 MB).
- **Setup.exe:** **ainda não gerado** (falta Inno — §6). Quando gerado por `build_installer.ps1`,
  sai em `C:\NVT_NEXT\wt-instbuild\dist\NVT-Henrique-2026-12-07-be2f252-setup.exe`; copie-o para
  `C:\Users\tacao\Desktop` e leve ao notebook.
- **Fallback sem Inno (opcional, se precisar instalar já):** `install\instalar.ps1` instala a
  partir de `dist\Henrique\` (copia p/ `%LOCALAPPDATA%\NVT\Henrique`, posiciona ranges, cria
  atalho). Observação: o `.iss` é o caminho **profissional** recomendado.

---

## 8. Passos do Eduardo no notebook (segunda)

1. **Instalar:** dar duplo-clique no `NVT-Henrique-2026-12-07-be2f252-setup.exe` e seguir o
   Wizard (boas-vindas → pasta → progresso → primeiros passos). Deixar marcada a tarefa de
   ranges no caminho fixo. Se aparecer o aviso de Tesseract, instalar depois (opcional).
2. **Abrir a Suprema** e logar; deixar a(s) mesa(s) tiladas numa **única** janela, **Lobby fechado**.
3. **Abrir o Painel** pelo atalho "NVT Henrique — Painel" (grade/desempenho/controle).
4. **Subir o Agente** pelo atalho "NVT Henrique — Agente (Suprema)": sobe em **DRY** (observação).
   Validar o checklist de `primeiros_passos.txt` (badge aparece, plano impresso por mão, mãos salvas).
5. **Só depois do DRY validado:** marcar "Armar — JOGAR sozinho" e reabrir, em sessão **curta**,
   **1 mesa** primeiro (ver lacuna P0-1 abaixo).
6. **Mandar o log:** atalho/instruções em `primeiros_passos.txt` (`suprema_*.log` + `suprema_raw\*.jsonl`).

---

## 9. LACUNAS CONHECIDAS que o instalador carrega (honestas)

- **P0-1 (tiling / multi-mesa armado):** sob várias mesas tiladas na Suprema, o **raise/all-in
  pode "morrer"** — a rota por visão `_raise_by_vision` **não existe** nesta build (correção é
  fase do notebook). Validar ARMADO em **1 mesa** antes de multi-mesa.

- **AA-fold nos packs VIVOS — CONSERTADO (quarentena dos packs vivos, Camille APROVA 07/12):**
  - **O que estava errado:** o P0-dado original quarentenou o pack **HRC**
    `strategy_data/preflop_hrc/...`, que **NENHUM código de produção carrega** (só `sync_ranges.py` o
    produz). Os packs que o cérebro realmente lê — `nvt-ranges-{eduardo,validados,deep}.json` do
    caminho fixo — recomendavam **FOLD de AA/KK/QQ** (`validated=True`, **executável**: o contrato dá
    `SAFETY_NONCOMMIT`/`execution_allowed=True` a qualquer fold, e a recomendação ERA fold) em
    `pko_icm` vs_3bet@100 e em `open_raise` first-in (SB, incl. modo PADRÃO chip_ev e icm/pko_icm 15-100bb).
    Severidade confirmada no código: armado, o Henrique **clicaria fold de AA abrindo**.
  - **Conserto (branch `next/p0-dado-packs-vivos`):** quarentena conservadora via `outOfRange` nos
    packs vivos — **99 (node,hand)** (AA 60/KK 24/QQ 15; open_raise 30 + vs_3bet 69). Critério = freq
    contradiz a própria EV (nonfold_ev>0.05); `open_raise` first-in em qualquer stack (ICM não
    justifica foldar premium abrindo), facing só deep @100. **Nenhuma freq inventada** (diff estrutural
    = só `outOfRange` cresceu). Backup em `_ranges_backup_2026-12-07_preQ\`. Reproduzível por
    `tools/quarentena_packs_vivos_2026_12_07.py --apply` (idempotente).
  - **Verificado:** AA/KK/QQ no SB open = **raise/non-fold**; AA vs_3bet@100 = OUT_OF_RANGE→call;
    controles intactos (72o fold; ICM facing-shove legítimo preservado); 26 testes; Camille APROVA.
  - **Propagação ao instalador:** a build faz staging dos packs vivos (`build_installer.ps1`) → o
    setup embarca os packs **já consertados**. **Instalador DESBLOQUEADO no mérito do dado.**
  - **Resíduo (decisão do Eduardo / Fase 7, NÃO bloqueia):** 147 nós `pko_icm`@100 FACING onde a EV
    NÃO contradiz (solve consistente — não quarentenado p/ não inventar); causa-raiz na origem
    (ingestão HRC + transcrição Reg-Life do SB) a corrigir para aposentar a quarentena.

- **nvttracker ausente no notebook:** sem o pacote `NvtVoz\nvttracker`, não há ingestão no banco
  nem HUD nem re-validação de saldo — o agente **ainda decide, clica (se armado) e salva** as mãos.
- **Tesseract externo:** sem ele, só o anti-sit-out fica off.
- **`assistir_suprema` carrega ranges por caminho FIXO** (§3.1): o instalador agora **EMBARCA** os 3
  packs no setup (staging no build, sem `external`) e os grava nos dois destinos — ver §3.1. (A
  correção deste ciclo foi na **mecânica** do instalador; não no conteúdo dos packs, acima.)
  **Follow-up de código recomendado:** rotear `load_advisor` por `app_paths.find_data`
  (SPEC+DIFF/revisão) para portabilidade 100% sem o caminho fixo.
