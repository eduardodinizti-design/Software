# SPEC — FRENTE O-1: repasse do `--addon` no launcher do PPPoker (G-C8)

**Data:** 2026-12-06
**Branch:** `next/op-launcher-addon` (base `5c43d7a`)
**Arquivo-alvo (produção):** `iniciar_pppoker.py`
**Natureza:** SÓ DOCS + `.patch` byte-exato (patch **NÃO aplicado**; produção byte-idêntica a `5c43d7a`).
Implementação é ordem SEPARADA (revisão Camille → autorização Eduardo). **Nenhuma afirmação de runtime
por código** — validação ao vivo é etapa do Eduardo.

---

## 1. Defeito (auditoria G-C8)

`iniciar_pppoker.py` é a ENTRADA ÚNICA do PPPoker usada pelo launcher (`iniciar_henrique.py` →
`PlatformSpec("pppoker", ..., "iniciar_pppoker.py", armar_flag="--armar", extra_args=["--sizing"])`).
Ele sobe o EMITTER e depois o AGENTE (`pppoker_agente.py`), montando a linha de comando do agente em
`main()`:

```
cmd = [sys.executable, AGENT, "--live", LIVE, "--hwnd", str(hwnd)]
if args.armar:
    cmd.append("--armar")
if args.sizing:
    cmd.append("--sizing")
agent = subprocess.Popen(cmd, cwd=REPO, env=env, creationflags=NEW_GROUP)
```

O agente **já tem** o vigia de ADD-ON pronto e provado (`pppoker_agente.py`):

- flag `--addon` (`ap.add_argument('--addon', action='store_true', ...)`, linha ~467);
- gating do vigia: `if args.addon and execute is not None:` (linha ~572) — e `execute` só é não-`None`
  quando há `--armar` **e** o clicker físico montou (o que exige `control.resume()` →
  `execution_allowed()` True);
- o clique de confirmação do add-on passa por `addon_runner.confirm_addon` →
  `registrar_armado._click_step(..., control=control, ...)`, gated+revalidado por `execution_allowed`.

**Mas o launcher NUNCA repassa `--addon` ao subprocesso do agente.** Logo, numa sessão iniciada pelo
launcher, o vigia de add-on **nunca liga**, mesmo armado. É a quebra de integração G-C8: a rotina
pronta no agente fica morta no caminho que o Eduardo realmente usa.

---

## 2. Desenho da correção (repasse preservando o gating)

Repassar `--addon` ao agente **no caminho do launcher**, com default **LIGADO** (é o comportamento da
rotina da casa — [[nvt-rotina-addon-torneio]]) e uma forma explícita de **DESLIGAR**. O gating do
agente é preservado integralmente — o launcher só passa a flag; quem decide armar o vigia continua
sendo o agente.

### 2.1. Default LIGADO + repasse

No bloco que monta `cmd`, após `--armar`/`--sizing`, repassar `--addon` por padrão:

```
if not (args.no_addon or os.environ.get("NVT_PPP_NO_ADDON") == "1"):
    cmd.append("--addon")
```

### 2.2. Desligar explícito (flag **e** env)

- CLI: nova flag `--no-addon` em `iniciar_pppoker.py` (`action="store_true"`).
- Env: `NVT_PPP_NO_ADDON=1` (mesmo estilo dos toggles já usados no repo, p.ex.
  `NVT_SUPREMA_ARMED == "1"` em `iniciar_suprema.py`). O env serve o caminho launcher-do-launcher
  (`iniciar_henrique.py` usa `extra_args` FIXO e não expõe flags novas por mesa), então o env é o
  kill-switch prático sem tocar o `iniciar_henrique`.

### 2.3. Gating preservado (NÃO burlado)

- O launcher repassa **apenas a flag `--addon` crua** — não acrescenta `--armar`, não toca
  `control`, não mexe em `execution_allowed`, não passa valor de custo.
- O vigia só sobe no agente quando `args.addon and execute is not None` — ou seja, **só com `--armar`**
  (DRY continua DRY: a flag chega, mas `execute is None` → vigia não sobe).
- O clique de confirmação segue gated+revalidado por `execution_allowed` em `_click_step`.
- Resultado: o repasse ativa a rotina **sem** afrouxar nenhuma das três guardas
  (`--addon` + armado + `execution_allowed`).

### 2.4. Sem valor/limiar novo

`iniciar_pppoker.py` passa `--addon` **crua**. O agente usa seu próprio default já existente
`--addon-max-cost=10` (não é tocado nem reespecificado aqui). **Nenhum número novo inventado.**

---

## 3. Plano de testes (LISTADO — não implementar)

Testes de spawn do launcher cobrindo o repasse da flag. Como `iniciar_pppoker.main()` chama
`subprocess.Popen` e `_pppoker_pid_hwnd()` diretamente, os testes isolam o spawn por monkeypatch
(capturar `cmd`, sem abrir processo nem janela real): fixam `_pppoker_pid_hwnd` → `(pid, hwnd)` fake,
`_kill_stale_ppp_stacks` → no-op, `time.sleep` → no-op, e `subprocess.Popen` → fake que registra o
`cmd` e expõe `poll()` devolvendo um código na 1ª chamada (encerra o laço `while agent.poll() is None`).
O `cmd` do AGENTE é o 2º Popen registrado.

- **T1 — default LIGADO (armado):** `main(["--armar", "--sizing"])` → o `cmd` do agente contém
  `--addon` (além de `--armar` e `--sizing`).
- **T2 — default LIGADO (DRY):** `main([])` → o `cmd` do agente contém `--addon` **sem** `--armar`
  (comprova que o launcher repassa a flag e deixa o gating com o agente; DRY não arma o vigia).
- **T3 — desligável por flag:** `main(["--armar", "--no-addon"])` → o `cmd` do agente **não** contém
  `--addon`.
- **T4 — desligável por env:** `main(["--armar"])` com `NVT_PPP_NO_ADDON=1` no ambiente → o `cmd` do
  agente **não** contém `--addon`.
- **T5 — gating preservado (não burla):** em T1–T4 o launcher **nunca** injeta `--armar` por causa do
  add-on, não passa `--addon-max-cost` nem qualquer valor novo, e não altera o `env` além do já
  existente (`NVT_PPP_PID`, `NVT_PARENT_PID`); quando `--armar` ausente, `--armar` segue ausente no
  `cmd`.

---

## 4. Desvios / pontos em aberto

- O ponto de spawn ficou **claro** (bloco único em `main()`); repasse **não exige** mudar gating nem
  inventar valor → prossegui dentro das regras (sem contorno).
- O caminho launcher-do-launcher (`iniciar_henrique.py`) **não** precisa de mudança: default LIGADO já
  entrega o comportamento esperado; o desligar por `NVT_PPP_NO_ADDON=1` cobre esse nível sem tocar o
  `extra_args` fixo. Expor um `--no-addon` por `PlatformSpec` seria ordem separada, fora do escopo O-1.

---

## 5. Provas (cópia TEMPORÁRIA, descartada — produção byte-idêntica)

- `git apply --check` (plain) vs `5c43d7a`: **OK**.
- `git apply --check --cached` vs `5c43d7a`: **OK**.
- `py_compile` + `ast.parse` do conteúdo pós-patch (reconstruído do `.patch` em cópia de scratchpad):
  **OK**.
- Working tree restaurado: `git diff 5c43d7a -- iniciar_pppoker.py` **vazio** (byte-idêntico).
