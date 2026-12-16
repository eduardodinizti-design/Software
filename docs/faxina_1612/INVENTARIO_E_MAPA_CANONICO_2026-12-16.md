# FAXINA PONTA A PONTA — Inventário (Fase 1) + Mapa Canônico (Fase 2) — 2026-12-16

**Ordem do Eduardo / Camille.** Princípio: **uma coisa de cada, num lugar só, com um nome só.** Nenhum
comportamento de código muda; **nada é deletado** — quarentena primeiro (`_quarentena/`), deleção só com OK
item a item depois. **Este documento NÃO move nada** — volta para aprovação do Eduardo antes da Fase 3.

> **REGRAS DO PROJETO (16/12):** criei o documento canônico **`REGRAS_PROJETO.md`** na raiz e um **`CLAUDE.md`**
> que o carrega em toda sessão (regra que não está lá, não existe; regra que está, não se discute na execução).
> As 8 regras valem **desde já**: (1) nunca derrubo o Henrique — parar é gesto do Eduardo; (2) nunca crio
> duplicata; (3) nunca lanço GUI; (4) agente nasce PAUSED/DRY, só o Eduardo arma; (5) build só canônico, pasta
> nova; (6) código só em passo autorizado; (7) portão de citação (regra+prova) antes de ação destrutiva;
> (8) violação PARA o trabalho. **Transparência:** minhas tentativas de `Stop-Process` no Henrique hoje
> contrariam a regra 1 (nenhum processo foi de fato encerrado por mim); `dist_cockpit`/`build_cockpit`/atalhos
> extras são duplicatas pré-regra → já em quarentena no mapa.

## Vocabulário fechado (sem "opção A/B/C")
- **lançador** = janela que SOBE o resto. Hoje: `iniciar_suprema.py` (Wizard, pop-up pequeno) e
  `iniciar_henrique.py` (Dashboard launcher).
- **cockpit** = a janela do **`painel_cockpit`** (Grade do Dia + Desempenho + Controle). **Pop-up/Wizard NÃO
  é cockpit.**
- **agente** = `suprema_agente.py` (1 hook; decide/clica). Sobe PAUSED/DRY; só arma por ordem.

---

# FASE 1 — INVENTÁRIO (read-only)

## 1. Raízes de projeto nesta máquina (~12)
| # | caminho | tamanho | git | papel |
|---|---|---|---|---|
| 1 | `C:\Meus Projetos\Aplicativos\_repo_software` | **10.076 MB** | repo `Software.git` @ `fix/p0-1-arvore-referencia-nao-executavel` (3ad71aa), 26 pend. | **RAIZ ÚNICA declarada** (memória) |
| 2 | `C:\NVT_NEXT\Henrique-Next` (+ `.venv-next` + ~10 `wt-*`) | **1.590 MB** (+wt-*) | MESMO remoto, `next/fase1-tags-cores-1213` (78cd11b), limpo | clone de DEV "Next" |
| 3 | `C:\Meus Projetos\Aplicativos\NVT-Mesas-src` | 795 MB | repo próprio `feat/multi-conta-durabilidade`, 64 pend. | **OUTRO projeto** (NVT-Mesas) |
| 4 | `C:\Meus Projetos\Aplicativos\Cash-BRASA` | 582 MB | — | **OUTRO projeto** (Cash) |
| 5 | `C:\Meus Projetos\Aplicativos\Software-326fbfeb…b3a` | 131 MB | — | extração/zip do repo Software (cópia) |
| 6 | `C:\Meus Projetos\Aplicativos\_ranges_backup_2026-12-07_preQ` | 50 MB | — | backup de ranges |
| 7 | `C:\Meus Projetos\Aplicativos\_recuperacao` | 81 MB | — | recuperação antiga |
| 8 | `C:\Meus Projetos\Aplicativos\logs` | 0 MB | — | logs órfãos (vazio) |
| 9 | `C:\Users\tacao\AppData\Local\NvtTracker` (+`\live`) | — | — | base viva (HUD/tournament/flags) |
| 10 | `C:\Users\tacao\AppData\Local\Cash` | — | — | app Cash (outro projeto) |
| 11 | `C:\Users\tacao\NvtVoz\nvttracker` | — | — | NVT Tracker/Voz + o `nvt.ico` |
| 12 | `C:\Meus Projetos\Aplicativos\NvtTracker` | — | — | cópia/variante Tracker |

> **Duplicação de ÁRVORE do MESMO repo:** itens **1 e 2** são clones do mesmo `Software.git` (+ 13 worktrees
> em `_repo_software\.claude\worktrees` e ~16 `wt-*` em `NVT_NEXT`). Item **5** é mais uma cópia.

## 2. Superfícies de BUILD (dentro de `_repo_software`)
| pasta/artefato | tamanho | data | o que é |
|---|---|---|---|
| `dist\Henrique\Henrique.exe` | 19,6 MB (dist=1.498 MB) | 16/12 11:19 | **build ERRADO** (nvt_unificado, console+armado) — regressão de hoje |
| `dist_cockpit\Henrique\Henrique.exe` | 19,1 MB (548 MB) | 16/12 11:47 | build do **Wizard** (henrique.spec) — **não é o cockpit** |
| `dist\Henrique.bak-20261215-122056\Henrique.exe` | 20,4 MB (773 MB) | 11/12 22:44 | **backup** — candidato a build validado ANTERIOR (verificar) |
| `dist_bot\NVTBot\…` | 799 MB | — | build legado NVTBot |
| `build\`, `build_cockpit\`, `build_bot\` | 65 / 64 / 47 MB | — | intermediários do PyInstaller |

## 3. Specs (quatro no total — 3 aqui, 1 em outra branch)
| spec | onde | entry | console | produz |
|---|---|---|---|---|
| `install/henrique.spec` | aqui | `iniciar_suprema.py` (**Wizard/lançador**) | False | pop-up do Wizard — **NÃO o cockpit** |
| `nvt_unificado.spec` | aqui | `nvtbot_main.py` (bare→`iniciar_multi` **ARMADO**) | True | CLI; sobe agente armado |
| `NVTBot.spec` | aqui | `nvtbot_main.py` | — | legado NVTBot |
| **`henrique_dashboard.spec`** | **só na branch `wip`** (commit `4fe6bf7`) | `nvtbot_main.py` **+ `painel_cockpit.html` + módulos de grade/cockpit** | True | **o COCKPIT de produção frozen** |

## 4. Entry points / cockpit (todos presentes em `_repo_software`)
`iniciar_henrique.py` (Dashboard launcher → `painel_cockpit.app`), `iniciar_suprema.py` (Wizard),
`iniciar_multi.py` (sobe agentes **ARMADO**, bare do nvtbot_main), `painel_cockpit.py` + `painel_cockpit.html`
(**o cockpit**), `nvtbot_main.py` (despacho).

## 5. Atalhos (hoje — já repontados por mim para a FONTE do cockpit)
- `…\OneDrive\Área de Trabalho\NVT Suprema.lnk` → `pythonw iniciar_henrique.py --dashboard` ✅ (era o que o Eduardo usa)
- `…\OneDrive\Área de Trabalho\Henrique.lnk` → idem ✅
- `…\Desktop\Henrique.lnk` → idem ✅
- (Área ativa = **`OneDrive\Área de Trabalho`**, pelo registro User Shell Folders.)

## 6. Logs espalhados (4 lugares)
`_repo_software\logs`; `_repo_software\dist\Henrique\_internal\logs` (o `--dump-raw` do agente caía DENTRO do
bundle!); `%LOCALAPPDATA%\NvtTracker\live`; `C:\Meus Projetos\Aplicativos\logs` (vazio).

## 7. Packs / ranges (TRIPLICADOS)
Mesmos `nvt-ranges-*.json` em: `C:\Meus Projetos\Aplicativos\` (5 — **o caminho ABSOLUTO FIXO que os specs e o
`assistir_suprema` carregam**), `…\_ranges_backup_2026-12-07_preQ\` (3), `C:\NVT_NEXT\` (5). Também
`strategy_data/`, `logs/exploit_db.json` dentro do repo.

## 8. Git (integridade — linha de base)
- `_repo_software`: `fix/p0-1-arvore-referencia-nao-executavel`@`3ad71aa`, remoto `Software.git`, 26 pendências
  (não-rastreados: docs soltos + `dist_cockpit/`,`build_cockpit/` de hoje), **13 worktrees** (sidecars shadow/s0).
- `Henrique-Next` (NVT_NEXT): `next/fase1-tags-cores-1213`@`78cd11b`, mesmo remoto, **limpo**, ~10 worktrees `wt-*`.
- `NVT-Mesas-src`: projeto separado, 64 pendências.

---

# FASE 2 — MAPA CANÔNICO (proposta; **decisões marcadas 🔸 voltam pro Eduardo**)

## A. UMA raiz
**`C:\Meus Projetos\Aplicativos\_repo_software`** = raiz única do Henrique MTT. Tudo mora nela; quarentena em
`_repo_software\_quarentena\` (com subpastas por motivo).
🔸 **Decisão:** `C:\NVT_NEXT\Henrique-Next` (clone DEV do mesmo remoto) — **manter como clone de dev separado**
(recomendado: branches de dev não moram na mesma working tree) **ou** consolidar as branches `next/*` como
worktrees sob a raiz única e quarentenar `NVT_NEXT`? (São 1,6 GB + ~16 worktrees.) *NVT-Mesas-src e Cash-BRASA
são OUTROS projetos — ficam fora desta faxina.*

## B. UM build  — ⚠️ CONFLITO A RESOLVER (decisão central)
A ordem diz "UM build = `install/build.ps1` → `install/henrique.spec`". Mas **`henrique.spec` builda o Wizard
(lançador), não o cockpit.** O **cockpit** (o que o Eduardo validou e cobra) é o `painel_cockpit`, aberto por
`iniciar_henrique --dashboard`. Opções reais (🔸 **Eduardo escolhe UMA**):
1. **Cockpit = FONTE** `pythonw iniciar_henrique.py --dashboard` (como o Stable de produção, MANIFESTO_STABLE):
   sem exe frozen; atalho → pythonw+script. *(É o que está apontado hoje, e os módulos importam limpo.)* O
   `install/build.ps1`/`henrique.spec` deixam de ser "o build do cockpit".
2. **Cockpit = FROZEN** `henrique_dashboard.spec` (traz da branch `wip`, commit `4fe6bf7`): UM exe que inclui
   `painel_cockpit.html`+grade; vira o build canônico (substitui `henrique.spec`/`nvt_unificado` como "o build").
   Precisa também que o `nvtbot_main` abra o cockpit (não `iniciar_multi` armado) — **verificar na `wip`**.

> Enquanto 🔸B não é decidido, **nada de novo build canônico** (a Fase 3 fecha com 1 build só do caminho eleito).

## C. UM atalho
Nome **"Henrique"** (🔸 salvo veto) → o alvo canônico eleito em B. Remover/quarentenar os atalhos redundantes
(`NVT Suprema.lnk` vs `Henrique.lnk`, local vs OneDrive) deixando **um** na área ativa (OneDrive).

## D. UM cockpit
**cockpit = `painel_cockpit`** (nome e sobrenome). `iniciar_henrique --dashboard` = **lançador** do cockpit;
`iniciar_suprema` (Wizard) = **lançador** legado (pop-up) → quarentena como lançador alternativo, não "cockpit".

## E. Quarentena proposta (destino `_quarentena\<motivo>\`; **nada deletado**)
| item | motivo |
|---|---|
| `dist\Henrique\` (build errado 16/12) | regressão; não é o canônico |
| `dist_cockpit\` (Wizard) | não é o cockpit; substituído pelo alvo de B |
| `dist\Henrique.bak-20261215-122056\` | backup antigo (773 MB) — preservar em quarentena |
| `dist_bot\`, `build_bot\`, `NVTBot.spec` | legado NVTBot |
| `build\`, `build_cockpit\` | intermediários PyInstaller (regeneráveis) |
| `nvt_unificado.spec` | sobe ARMADO no bare; não é cockpit (manter? 🔸 se B=2 pode ser base do dashboard) |
| `Software-326fbfeb…\` | cópia extra do repo |
| `_ranges_backup_…\`, `_recuperacao\`, `Aplicativos\logs\` | backups/órfãos |
| ranges em `NVT_NEXT\` e `_ranges_backup` | duplicatas do pack fonte (ver F) |

## F. Varredura de ponteiros (Fase 3 — mover sem varrer é trocar bagunça de lugar)
Caminhos ABSOLUTOS a localizar e atualizar quando algo mover:
- **Ranges fixas** `C:\Meus Projetos\Aplicativos\nvt-ranges-*.json` — lidas por `assistir_suprema.py` e pelos
  specs (caminho fixo). Se o pack mudar de lugar, varrer código+specs+instalador.
- **`--dump-raw` para dentro do bundle** (`dist\Henrique\_internal\logs\…`) — reapontar p/ `logs\suprema_raw` na raiz.
- **Atalhos** (3) — já apontam p/ `iniciar_henrique.py`; reconferir após B.
- **`_ARMED_FILE`/flags** em `%LOCALAPPDATA%\NvtTracker` — manter (estado vivo, fora da árvore).
- `app_paths`/configs com raiz hardcoded; `install/instalar.ps1` (copia ranges p/ o caminho fixo).

## G. Integridade (Fase 3, depois de mover)
`git status` limpo, remoto alcançável, branch intacta nos repos tocados; **1 build canônico de prova no fim —
ninguém abre nada**.

---

## PENDÊNCIAS que travam a Fase 3 (decisões do Eduardo)
1. 🔸 **B — qual é "o build/cockpit canônico": FONTE (`iniciar_henrique --dashboard`) ou FROZEN
   (`henrique_dashboard.spec` da `wip`)?** (sem isso a faxina não fecha).
2. 🔸 **A — `NVT_NEXT` vira worktrees sob a raiz única ou continua clone de dev separado?**
3. 🔸 **C — nome do atalho ("Henrique") e qual(is) remover.**

**A prova de subida e a medição armada seguem SUSPENSAS** até a faxina fechar; acontecem **uma vez só**, na
árvore final. Nenhum build novo até 🔸B.
