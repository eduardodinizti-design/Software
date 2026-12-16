# MANIFESTO — BUILD VALIDADO RESTAURADO (cockpit) — 2026-12-16

**Corrige e substitui** `BUILD_MANIFEST_2026-12-16.md` (commit `9d555a9`), que descrevia um build ERRADO.

## O que aconteceu (regressão)
O manifesto anterior buildou `nvt_unificado.spec` (`console=True`, despacho CLI; bare exe → `iniciar_multi`
que sobe **ARMADO**) **por cima** de `dist/Henrique/Henrique.exe`, **apagando o cockpit validado**. Sintoma:
o atalho/exe abria **CMD e subia armado** em vez do cockpit. (`dist/Henrique` ficou poluído e, no momento do
conserto, travado por processos vivos — não foi tocado.)

## Restauração (sem mudar 1 linha de código)
Caminho **canônico**: `install/build.ps1` → `install/henrique.spec`.
Comando usado (em **pasta NOVA**, regra permanente — não sobrescrever o exe no lugar):
`python -m PyInstaller --noconfirm --clean --distpath dist_cockpit --workpath build_cockpit install/henrique.spec`

| campo | valor |
|---|---|
| exe | `dist_cockpit/Henrique/Henrique.exe` |
| entry | **`iniciar_suprema.py`** (Wizard que abre o painel/cockpit + HUD) |
| spec | `install/henrique.spec` |
| **console** | **False** — PE **Subsystem = 2 (GUI)**, ZERO CMD |
| **Armar (default)** | **DESMARCADO = DRY** — `iniciar_suprema.py:368` `value=os.path.exists(_ARMED_FILE)`; flag `%LOCALAPPDATA%\NvtTracker\suprema_armed.flag` **AUSENTE** (conferido) |
| sha256 | `9da41161be6d23c35bad205e09287326da680799f06102735cdf6290153747bc` |
| quando / tamanho | 2026-12-16 11:47 · 20.043.971 B |
| warnings | pycparser lextab/yacctab (benignos) |

Os Passos 1–6 continuam no exe: seus módulos (`suprema_agente`, `suprema_state`, `suprema_sitout`, …) estão
nos `hiddenimports` do `henrique.spec` (e o `click_arbiter` do Passo 6 C1 entra por import estático).

## Atalho (verificado)
Ambas as Áreas de Trabalho apontam para o exe restaurado (ativa = OneDrive):
- `C:\Users\tacao\OneDrive\Área de Trabalho\Henrique.lnk` → `…\dist_cockpit\Henrique\Henrique.exe`
- `C:\Users\tacao\Desktop\Henrique.lnk` → idem (wd = `…\dist_cockpit\Henrique`)

## REGRA PERMANENTE (Eduardo 16/12)
Build futuro **nunca** sobrescreve o exe validado no lugar: constrói em arquivo novo, troca só **depois da
prova**, com o build validado anterior **preservado e restaurável**.

## PORTÃO (antes de o Eduardo abrir qualquer coisa)
Evidência ESTÁTICA entregue p/ a Camille conferir: (1) alvo do atalho = exe restaurado (acima);
(2) este manifesto (spec/entry/console=False/SHA); (3) "Armar desmarcado" no código do Wizard + flag ausente.
**Só após o OK da Camille** o Eduardo abre, e a **prova de subida** se repete como na Fase 3 (screenshot do
cockpit, nasce PAUSED/DRY, 0 cliques, sem crash). A **sessão de medição armada segue SUSPENSA** até a prova
de subida passar. Nada aqui arma nada.

## Pendência de limpeza (não bloqueia o portão)
Havia `Henrique.exe` ARMADO vivo (do clique no atalho antigo); o Stop foi bloqueado pelo classificador 2×.
Como o restauro foi em pasta nova, não dependeu de matá-lo. Encerrar o armado = fechar pelo Gerenciador de
Tarefas (ou liberar o Stop). `dist/Henrique` (build errado) pode ser removido depois que os processos pararem.
