# SPEC — OP-P2: Endurecimento de CWD (ancorar caminhos relativos a uma RAIZ determinística)

- **Data:** 2026-12-06
- **Ordem:** Eduardo (22:17), OP-1 / P-2 — hardening de CWD, **SPEC + DIFF, SÓ DOCS**.
- **Base:** `5c43d7a` (`next/op-p2-cwd-hardening`, worktree `C:/NVT_NEXT/wt-p2`).
- **Entregáveis:** este SPEC + `DIFF_P2_CWD_HARDENING_2026-12-06.patch` (byte-exato vs `5c43d7a`, **NÃO aplicado**) + `NOTA_P2_CWD_HARDENING_2026-12-06.md`.
- **Fluxo:** implementação pré-autorizada pós-Camille (F-10). Este commit é **SÓ DOCS**: produção `.py` fica **byte-idêntica** (`git diff *.py` = 0).

---

## 1. Problema (o acoplamento ao CWD)

Vários módulos definem o caminho de leitura/gravação do seu estado como um **literal RELATIVO**
(`'logs/...'`), resolvido pelo SO contra o **CWD (current working directory)** do processo. Em produção
isso só funciona por **sorte**: o launcher `iniciar_henrique.py` sobe os subprocessos com `cwd=REPO`
(linhas 99 e 750), e o painel com `cwd=base_dir()` (`painel.py:653`). Se QUALQUER entrypoint rodar com
um CWD diferente (um `.bat` clicado de outra pasta, o `.exe` empacotado com working dir do atalho, uma
ferramenta chamada de outro diretório, uma reentrada), esses módulos leem/gravam **no lugar errado, em
silêncio** — sem erro, sem log.

Dois acoplamentos já são **divergências latentes concretas** (não teóricas):

- **Grade (O-5):** o launcher usa `self._grade_path = os.path.join(LOGS, "grade.json")` =
  `REPO/logs/grade.json` (âncorado, `iniciar_henrique.py:188`), mas o cockpit faz
  `GradeStore.load()` **sem path** (`painel_cockpit._grade_store()`), caindo no default
  `grade_store.DEFAULT_PATH = 'logs/grade.json'` (relativo ao CWD). Se o cockpit rodar de outra pasta,
  **o gestor edita uma grade e o runner lê OUTRA** — dessincronizados sem aviso.
- **Estado vivo:** o cockpit LÊ `painel_cockpit._ESTADO = _HERE/logs/estado_mesa.json` (ancorado), mas
  o agente PPPoker ESCREVE em `pppoker_agente.DEFAULT_LIVE = 'logs/estado_mesa.json'` (relativo). CWD
  divergente → o painel "Ao Vivo" nunca vê o estado que o agente grava.

O painel/cockpit já são portáteis (usam `app_paths.base_dir()`/`find_data()` e `_HERE`); o gap está nos
**módulos de estado compartilhado** que ainda usam o literal relativo.

## 2. Objetivo

Ancorar os caminhos de estado numa **RAIZ determinística do projeto**, com **override explícito** e
**fallback seguro**, **sem quebrar leitores existentes** (compatibilidade). Nenhum valor/caminho
inventado.

## 3. Desenho

### 3.1 Raiz canônica — duas funções novas em `app_paths.py`

```python
def app_home():
    """1) env NVT_HOME se setado/não-vazio; 2) base_dir() (.exe frozen, senão repo). NUNCA o CWD."""
    env = (os.environ.get('NVT_HOME') or '').strip()
    if env:
        try:    return os.path.abspath(env)
        except Exception: pass
    return base_dir()

def anchor(path):
    """Ancora RELATIVO em app_home(); ABSOLUTO/vazio volta INTACTO. Idempotente."""
    if not path or os.path.isabs(path):
        return path
    return os.path.join(app_home(), path)
```

`app_paths` já é o módulo de caminhos portáteis (`base_dir()` entende PyInstaller `sys.frozen`/`_MEIPASS`;
`find_data()`; `data_dir()`). `app_home()`/`anchor()` reusam `base_dir()` — não reinventam.

### 3.2 Padrão de aplicação (por módulo)

Import resiliente + envolver o default no ponto de definição:

```python
try:                                     # P-2: ancora o default numa RAIZ determinística
    from app_paths import anchor as _anchor
except Exception:                        # fallback: comportamento legado (relativo ao CWD)
    def _anchor(p):
        return p

DEFAULT_LOG = _anchor(os.path.join('logs', 'shadow', 'decisoes.jsonl'))
```

### 3.3 Por que é compatível (não quebra leitores)

1. **Produção hoje = idêntico:** em produção o CWD já é a raiz do app (launcher `cwd=REPO`, painel
   `cwd=base_dir()`) e `base_dir()==REPO`; `anchor('logs/x')` → `REPO/logs/x` = exatamente o arquivo que
   os leitores já esperavam. **Mesmo arquivo, mesmo byte.**
2. **Caminho explícito intacto:** `anchor()` devolve ABSOLUTO/vazio **sem tocar**. Todos os testes (que
   passam path de `tmp`) e qualquer `--arg` do operador seguem iguais — provado: os testes só usam
   caminhos explícitos/absolutos (grep em `test_*.py` não achou asserção sobre o valor relativo do
   default).
3. **Convergência:** writers que estavam relativos passam a casar com os readers já ancorados (cockpit
   `_HERE`, painel `base_dir()`, launcher `LOGS=REPO/logs`). Resolve as divergências do §1.
4. **Fallback:** se `app_paths` faltar no import (nunca, em prática), `_anchor` é identidade → volta ao
   comportamento legado. Nunca levanta no import.
5. **Testes com cwd==repo:** o `conftest.py` roda a suíte com `cwd=_NEXT_ROOT==base_dir()`, então até os
   poucos pontos que usam o default sem path continuam idênticos.

## 4. Inventário dos pontos endurecidos

### 4.1 No DIFF (14 arquivos — estado persistente consumido entre processos)

| Arquivo | Símbolo | Antes (relativo ao CWD) | Payoff |
|---|---|---|---|
| `app_paths.py` | `app_home()`, `anchor()` | (novas) | raiz canônica + helper |
| `grade_store.py` | `DEFAULT_PATH` | `'logs/grade.json'` | **casa cockpit↔runner↔launcher (O-5)** |
| `shadow_mode.py` | `DEFAULT_LOG` | `logs/shadow/decisoes.jsonl` | shadow no lugar certo |
| `villain_stats_shadow.py` | `_DEFAULT_LOG` | `logs/shadow/villain_stats_shadow.jsonl` | (override `NVT_VILLAIN_STATS_LOG` ainda vence) |
| `hand_recorder.py` | `DEFAULT_LOG` | `logs/maos/maos.jsonl` | banco de mãos |
| `tournament_metrics.py` | `DEFAULT_LOG` | `logs/metrics/torneios.jsonl` | casa com `painel.METRICS_FILE` |
| `session_summary.py` | `DEFAULT_LOG` | `logs/metrics/torneios_suprema.jsonl` | contrato do painel/cockpit |
| `player_tags.py` | `DEFAULT_PATH` | `logs/player_tags.json` | tags manuais (autoridade Eduardo) |
| `result_edits.py` | `DEFAULT_PATH` | `logs/metrics/result_edits.json` | edições do gestor no painel |
| `duo_partner.py` | `_DEFAULT_PATH` | `logs/duo_partners.json` | **registro COMPARTILHADO do DUO (mesmo arquivo p/ ambas as contas)** |
| `ppp_h2n.py` | `DEFAULT_DIR` | `logs/pppoker_hands` | casa com `painel_cockpit._PPP_HANDS` |
| `ppp_dump.py` | `DUMPS` | `logs/ppp_dumps` | dumps |
| `suprema_results.py` | `_SESSION_STATE` | `logs/metrics/.suprema_session.json` | id de sessão |
| `iniciar_pppoker.py` | `LIVE` | `'logs/estado_mesa.json'` → `os.path.join(REPO, ...)` | ancorado em `REPO` (já definido no módulo) |

> `iniciar_pppoker.py` usa o `REPO` já existente no módulo (mesmo padrão de `EMITTER`/`AGENT`) — não
> precisa de `app_paths`.

### 4.2 ADIADOS do DIFF — 4 pontos (bloqueados pelo classificador nesta sessão)

O classificador de permissões (auto-mode) **recusou** a edição destes 4 arquivos ligados aos agentes
vivos de clique (PPPoker/Suprema). O endurecimento é **idêntico** ao §3.2 e deve ser aplicado na
implementação. Edições exatas propostas:

**`screen_count.py`** (contagem de telas, escrita por cada agente e lida pelo runner/cockpit):
```diff
-_DIR = os.path.join('logs', 'screens')
+try:
+    from app_paths import anchor as _anchor
+except Exception:
+    def _anchor(p):
+        return p
+
+_DIR = _anchor(os.path.join('logs', 'screens'))
```

**`pppoker_agente.py`** (estado vivo lido pelo cockpit — ver §1):
```diff
-DEFAULT_LIVE = os.path.join('logs', 'estado_mesa.json')
+try:
+    from app_paths import anchor as _anchor
+except Exception:
+    def _anchor(p):
+        return p
+DEFAULT_LIVE = _anchor(os.path.join('logs', 'estado_mesa.json'))
```
> `DEFAULT_CAPTURE` (captura de exemplo em `research/...`) é dado de repo versionado, não estado
> gravável — pode ser ancorado por consistência, mas não é CWD-crítico.

**`pppoker_results.py`** (state de sessão PPPoker):
```diff
-_SESSION_STATE_PPP = SR.os.path.join('logs', 'metrics', '.pppoker_session.json')
+try:
+    from app_paths import anchor as _anchor
+except Exception:
+    def _anchor(p):
+        return p
+_SESSION_STATE_PPP = _anchor(SR.os.path.join('logs', 'metrics', '.pppoker_session.json'))
```

**`suprema_results.py` → `buyin_from_grade`** (default do `grade_path`, hoje `'grade_do_dia.json'`
relativo ao CWD; o painel grava em `base_dir/grade_do_dia.json`):
```diff
-def buyin_from_grade(name=None, tournament_id=None, grade=None, grade_path='grade_do_dia.json'):
+def buyin_from_grade(name=None, tournament_id=None, grade=None, grade_path=_anchor('grade_do_dia.json')):
```
> (`suprema_results.py` já recebeu o import `_anchor` e o `_SESSION_STATE` ancorado no DIFF; falta só
> esta assinatura.)

### 4.3 Tier-2 — NÃO no DIFF (defaults de CLI / diretórios de evidência) — [DECISÃO DO EDUARDO]

Defaults de `argparse`/diretórios de print que o operador normalmente sobrescreve pela linha de comando
e **não** são lidos de forma cruzada por outro processo. Recomenda-se ancorar os que gravam estado, mas
fica a critério do Eduardo (podem quebrar fluxos de operador que dependem do CWD atual):

- `observar_estado.py` (`logs/estado/...`), `session_readiness.py` (`ESTADO_GLOB`),
  `suprema_evidence.py` (`logs/click_shots`, `logs/vision_abstain`), `suprema_addon.py`
  (`logs/addon_shots`), `cursor_test_app.py` (`logs/cursor`), `windows_capture_diagnostics.py`
  (`logs/diagnostics`), `ler_mesas.py` / `coletar_amostras.py` / `coletar_sessao.py` / `field_exploit.py`
  (defaults de `--out`/`--logs-root`), `ppp_grab.py` (`logs/tiles.json`), `ppp_dump.py` args `--live`/`--tiles`.

## 5. [DECISÃO DO EDUARDO]

- **D-1 — Nome do env de override:** adotado `NVT_HOME` (convive com `NVT_ICON`, `NVT_SHADOW`,
  `NVT_VILLAIN_STATS`). Confirmar o nome.
- **D-2 — Raiz canônica:** default = `base_dir()` (pasta do app/repo; = comportamento de produção hoje).
  Alternativa é um diretório de dados do usuário (ex.: `%LOCALAPPDATA%\NvtTracker`, já usado por
  `painel_cockpit._LIVEROOT` p/ a galeria). Ficar na pasta do app mantém byte-idêntico; mudar p/ LOCALAPPDATA
  é uma migração à parte. **Decisão de design.**
- **D-3 — Migração de arquivos órfãos:** se algum processo já gravou sob um CWD estranho, esses arquivos
  ficam fora da raiz canônica. Proposta: NÃO migrar automaticamente (sem evidência de que existam);
  `find_data()` do painel ainda varre o CWD como candidato de leitura. Confirmar.
- **D-4 — Tier-2 (§4.3):** ancorar também os defaults de CLI/diretórios de evidência? Recomendado p/ os
  que gravam estado; deixado fora do DIFF por serem operator-overridable.
- **D-5 — 4 pontos adiados (§4.2):** ratificar as edições propostas (idênticas ao padrão) para incluí-las
  na implementação.

## 6. Provas (nesta sessão)

- `py_compile` dos 14 arquivos com o patch aplicado: **OK**.
- Runtime: `grade_store.DEFAULT_PATH` resolve p/ `C:\NVT_NEXT\wt-p2\logs\grade.json` =
  `normpath(base_dir()/logs/grade.json)`, absoluto e **independente do CWD**: **OK**.
- `git apply --check` (plain): **OK**. `git apply --cached --check`: **OK**.
- `git apply` (unidade) → `py_compile` pós-patch → `git checkout -- *.py` → `git diff *.py` = **0**.
- Produção **byte-idêntica** (branch contém só os 3 docs).
