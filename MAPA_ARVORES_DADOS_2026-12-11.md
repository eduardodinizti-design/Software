# MAPA DE ÁRVORES E DADOS — Inventário de divergências na superfície que RODA
**Data:** 2026-12-11 · **Frente 3 (auditoria SOMENTE-LEITURA)** · Autor: agente de auditoria
**Escopo:** boot / spec / packs de ranges / scripts Frida — só o que executa de verdade.
**Método:** `git tag/show/log/diff` (só-leitura) + comparação de bytes/mtime entre árvores. Nenhum `.exe` executado. Nenhuma escrita fora deste `.md`.

> AVISO: o branch foi avançado pelo orquestrador DURANTE esta auditoria (HEAD migrou de `7ff736a` → `2cd7fa2`). Os SHAs abaixo são fotografias; o que importa é a RELAÇÃO entre árvores, não o SHA exato.

---

## 1. As árvores (onde cada uma está, e o que é)

| # | Árvore | Caminho | Identidade | Papel |
|---|--------|---------|------------|-------|
| A | **Next (trabalho)** | `C:\NVT_NEXT\Henrique-Next` | branch `next/fix-henrique2.0-1012`; **HEAD == origin (0 commits não-enviados, working tree limpo)** | FONTE DA VERDADE do CÓDIGO |
| B | **dist/Henrique (build atual)** | `C:\NVT_NEXT\Henrique-Next\dist\Henrique` | exe 21.037.252 B, **2026-12-11 10:08** | Artefato congelado RECÉM-gerado, alinhado ao HEAD/spec |
| C | **Instalado / viagem** | `C:\Users\tacao\Desktop\NVT-Henrique-2026-12-07-be2f252-pacote\Henrique` | exe 14.104.765 B, **2026-12-07 01:58** (commit `be2f252`, 01:44) | O que o Eduardo LEVA/USA — **ESTÁ VELHO** |
| D | **Stable (backup)** | `C:\Users\tacao\Desktop\NVT_BACKUP_STABLE\B` (espelho A em `C:\NVT_BACKUP_STABLE\A`) | snapshot **2026-12-05**; git bundle HEAD `7e52a29` branch `review/p0-fase1`; frozen 28/nov | Restauração |
| — | **Packs VIVOS** | `C:\Meus Projetos\Aplicativos\nvt-ranges-*.json` | `validados` = **58.983.231 B, 2026-12-07 07:29** (pós-quarentena P0-dado) | FONTE DA VERDADE do DADO de ranges (fora de qualquer repo) |
| — | **Atalho `Henrique.lnk`** | `C:\Users\tacao\Desktop\Henrique.lnk` | 2026-12-10 — aponta para OUTRO build (vide memória) | NÃO é o build de viagem |

### Nota sobre a "tag Stable" (`stable-2026-11-28-binario`)
**Essa tag NÃO existe como ref git** — nem local, nem em `origin` (verificado por `git tag -l`, `git ls-remote --tags`, `packed-refs`). As únicas tags são `hu-*`. O "Stable 28/nov binário" é FÍSICO, não um ref: é o `NVT_BACKUP_STABLE\B\frozen\Henrique\Henrique.exe` (**20.435.308 B, 2026-11-28 11:59**). O "Stable VIVO" (segundo o próprio `BACKUP_MANIFEST.md`) é a árvore de FONTE `.py` em `source_live\` + Python 3.12 + packs — **não** o exe congelado. O nome "tag" na memória é um apelido, não um objeto git.

---

## 2. Tabela de divergências (arquivo × árvores × risco × fonte-da-verdade)

| Divergência | Onde difere | Risco | Fonte-da-verdade |
|-------------|-------------|-------|------------------|
| **D1. `emitir_seats.js` — path não resolve no frozen** | Código (A/B/C idênticos) procura `_internal\emitir_seats.js` (RAIZ) via `os.path.join(HERE,...)`, mas o `.js` está empacotado em `_internal\research\ppp_il2cpp\`. Atinge B e C (ambos frozen). | 🔴 **PERIGOSA** — o emissor de assentos (Frida) **não carrega o script** no exe; percepção IL2CPP do PPPoker quebra no frozen | CÓDIGO (Next) — corrigir a resolução (usar `app_paths.find_data`, como já se fez p/ `alerta_ft`) e alinhar spec↔código |
| **D2. Build INSTALADO está 26 commits atrás do HEAD** | C (be2f252, 07/12) vs A (HEAD). Faltam: fixes cockpit-frozen (`f14a8c3`,`217673f` "Iniciar Sessão → vários cockpits"), PORTE do cockpit aprovado (`321c9af`), DELETE painel Tkinter (`a3bc0b5`), FIX-5 add-on (`cb43a51`,`5f0df62`) | 🔴 **PERIGOSA** — o exe de viagem AINDA tem o bug "abre vários cockpits" e o falso-positivo de add-on (15/16) | CÓDIGO: Next HEAD. **C precisa ser re-gerado a partir de B/HEAD** |
| **D3. `painel_cockpit.html`** | C = 70.730 B (cockpit ANTIGO) · A/B(dist) = 59.161 B (cockpit APROVADO portado) — **DIFERENTES** | 🔴 **PERIGOSA** (consequência de D2) — instalado renderiza o cockpit pré-porte | Next HEAD (== dist 11/12) |
| **D4. Packs de ranges: spec declara na RAIZ, mas o artefato RODA de caminho fixo externo** | spec (`nvt_unificado.spec` :22-23) empacota os packs de 58 MB em `_internal\.`; **o instalado C NÃO os tem no `_internal`** (só no nível-pacote `Henrique\ranges\`); o runtime lê de `C:\Meus Projetos\Aplicativos\nvt-ranges-*.json` (caminho ABSOLUTO fixo, cf. caveat de `install\henrique.spec`) | 🟠 **MODERADA** — funciona porque o loader usa caminho fixo + instalador copia; mas é mina de portabilidade (hardcode `C:\Meus Projetos\Aplicativos`) e o artefato **não bate com o que o spec produziria** | DADO: `C:\Meus Projetos\Aplicativos\*.json` (packs vivos pós-Q). Fix de portabilidade pendente no CÓDIGO |
| **D5. Artefato instalado NÃO é reproduzível pelo spec commitado** | spec `be2f252`==`HEAD` (diff vazio) declara packs + `alerta_ft.js` + `painel_cockpit.html` na RAIZ do `_internal`. Em C: **só `painel_cockpit.html` está na raiz**; packs e `alerta_ft.js` AUSENTES da raiz. Exe C = 14 MB vs dist B = 21 MB (sem webview?) | 🔴 **PERIGOSA (rastreabilidade)** — não dá pra reconstruir o build que roda a partir do repo; C foi montado/aparado fora do spec commitado (ou de spec mais antigo) | PROCESSO de build: Next spec + rebuild limpo (= o que o dist B faz) |
| **D6. `alerta_ft.js` fora da raiz no instalado** | spec :20 manda `('...\alerta_ft.js','.')`; em C o `.js` só existe em `research\ppp_il2cpp\`, **não** na raiz. (dist B tem na raiz, correto.) | 🟠 **MODERADA** — subcomando `alerta` via `find_data` pode falhar em C; mesma classe de D1 | Next HEAD + rebuild (dist B) |
| **D7. Packs do Stable são mais antigos/menores** | D: `data\ranges\nvt-ranges-validados.json` = **48.526.396 B (16/11)** vs vivo 58.983.231 B (07/12, pós-Q). `eduardo` 206.577 vs 208.043 | 🟢 **INOFENSIVA** (esperada — Stable é foto de 05/12 pré re-export) | DADO vivo em `C:\Meus Projetos\Aplicativos` |
| **D8. Scripts Frida `.js`** | C vs A: deltas de ~60–130 B em quase todos (`actions` 5934/5811, `alerta_ft` 4579/4517, etc.); `emitir_seats.js` e `capturar_maos.js` **byte-idênticos** | 🟢 **INOFENSIVA** — delta = normalização CRLF na cópia do build; conteúdo equivalente | Next HEAD |
| **D9. Integridade do backup Stable (cópia B)** | `BACKUP_MANIFEST.md` promete `git\repo.bundle` + `working_untracked\`; **em B só existem** `HEAD.txt`, `uncommitted_tracked.patch`, `untracked_list.txt`. Sem bundle, sem untracked | 🟠 **MODERADA** — restauração "byte-exata" por B está incompleta; HEAD.txt admite "repo é SHALLOW clone; bundle NÃO clona offline" (restauro real = copiar `source_live\*`) | Espelho A (`C:\NVT_BACKUP_STABLE\A`) + `origin` p/ histórico |

**Resumo de contagem:** 9 divergências relevantes → **4 PERIGOSAS** (D1, D2, D3, D5), **3 MODERADAS** (D4, D6, D9), **2 INOFENSIVAS** (D7, D8).

---

## 3. Caso obrigatório: `emitir_seats` (âncora que "não resolveu no branch")

### Onde o `.js` está em cada árvore
| Árvore | `emitir_seats.py` | `emitir_seats.js` |
|--------|-------------------|-------------------|
| **A Next (fonte)** | `research\ppp_il2cpp\emitir_seats.py` | `research\ppp_il2cpp\emitir_seats.js` (30.195 B) |
| **B dist (frozen)** | dentro do PYZ (não é arquivo solto) | `_internal\research\ppp_il2cpp\emitir_seats.js` |
| **C instalado (frozen)** | dentro do PYZ (não é arquivo solto) | `_internal\research\ppp_il2cpp\emitir_seats.js` (30.195 B) |
| **D Stable frozen** | PYZ | `_internal\research\ppp_il2cpp\emitir_seats.js` |

### Por que o path diverge (a causa-raiz, verificada no fonte)
1. **O CÓDIGO lê o `.js` relativo ao próprio módulo.** `research\ppp_il2cpp\emitir_seats.py`:
   - linha **40**: `HERE = os.path.dirname(os.path.abspath(__file__))`
   - linha **206**: `with open(os.path.join(HERE, "emitir_seats.js"), ...)`
2. **No FONTE (A)** isso funciona: `__file__` = `...\research\ppp_il2cpp\emitir_seats.py` → `HERE` = `research\ppp_il2cpp\` → acha o `.js` ao lado. ✅
3. **No FROZEN (B/C/D)** o `emitir_seats` entra no PYZ como módulo top-level (está em `hiddenimports` e `pathex=['.', 'research/ppp_il2cpp']`, `nvt_unificado.spec` :48 e :72; e é importado como `import emitir_seats` por `nvtbot_main.py` :49-50). O `__file__` de um módulo do PYZ colapsa para a **raiz do `_internal`** (`_internal\emitir_seats.py`, nocional). Logo **`HERE` = raiz do `_internal`** e a linha 206 procura **`_internal\emitir_seats.js`**. ❌
4. **MAS o spec empacota o `.js` como DADO em subpasta** — `nvt_unificado.spec` :18: `('research/ppp_il2cpp/emitir_seats.js', 'research/ppp_il2cpp')` → o arquivo vai para `_internal\research\ppp_il2cpp\emitir_seats.js`.
5. **Resultado:** o código procura na RAIZ, o dado está na SUBPASTA → `FileNotFoundError` → o emissor de assentos não injeta o script Frida no exe. Confirmado **idêntico em `be2f252` e no HEAD** (`git show be2f252:research/ppp_il2cpp/emitir_seats.py` mostra as mesmas linhas 40/206) — por isso "não resolveu no branch": **ninguém tocou na resolução de path**.

### A correção JÁ existe no repo — mas só foi aplicada a OUTRO script
O mesmo projeto já resolveu essa classe de bug para o `alerta_ft.js`: o spec empacota `alerta_ft.js` na **raiz** (`'.'`, :20) com o comentário *"RAIZ do bundle p/ find_data achar no frozen (fix 1.3)"*, e o código usa `app_paths.find_data`. **Esse padrão (`find_data`) nunca foi portado para o `emitir_seats`** — ele continua com o `os.path.join(HERE, ...)` cru. É a assimetria exata do bug.

### Fonte-da-verdade e correção recomendada (decisão do Eduardo — não aplicar aqui)
- **CÓDIGO manda:** trocar a linha 206 por resolução via `app_paths.find_data("research/ppp_il2cpp/emitir_seats.js")` (ou equivalente que cubra fonte E frozen), OU alinhar o spec para também copiar o `.js` à raiz (como `alerta_ft`). O ideal é code+spec concordarem.
- **ATENÇÃO (D6):** o instalado C **nem o `alerta_ft.js` tem na raiz** → mesmo o "fix 1.3" pode estar quebrado no artefato de viagem, porque C foi gerado fora do spec atual.

---

## 4. Resumo: o que está desalinhado entre o que RODA e o que o código ESPERA

1. **Dois builds frozen DISCORDAM.** O que o Eduardo leva (C, `be2f252`, 07/12, 14 MB) está **26 commits atrás** e com `_internal` aparado (sem packs/`alerta_ft` na raiz, cockpit antigo). O build fresco do repo (B `dist`, 11/12, 21 MB) bate com o HEAD/spec. **O artefato de produção não é o artefato atual.**

2. **`emitir_seats` quebra em QUALQUER frozen** (B, C, D): o código procura o `.js` na raiz do `_internal`; o spec o coloca em `research\ppp_il2cpp\`. Bug de código não corrigido (o padrão `find_data` existe, mas só foi usado no `alerta_ft`).

3. **Packs de ranges rodam de um caminho ABSOLUTO externo** (`C:\Meus Projetos\Aplicativos\nvt-ranges-*.json`, pós-quarentena, 58.983.231 B), **não** de dentro do bundle. O spec finge empacotá-los na raiz do `_internal`, mas (a) o instalado C nem os tem lá, (b) o loader ignora o bundle e lê o caminho fixo. Funciona por sorte (instalador copia), mas é frágil e irreprodutível.

4. **O build de produção não é reproduzível pelo spec commitado** (D5): mesmo spec em `be2f252` e HEAD, mas o `_internal` de C não corresponde ao que esse spec geraria → a cadeia "repo → artefato" está quebrada para o build de viagem.

5. **O "Stable" não é uma tag git** — é a árvore de fonte `source_live\` (05/12) + o binário congelado de 28/nov, ambos no backup; e a cópia B do backup está **incompleta** vs seu próprio manifesto (sem `repo.bundle`/`working_untracked`).

### Quem deveria mandar, por área
- **CÓDIGO (boot, resolução de path, lógica):** **Next HEAD** (A). Rebuild limpo pelo `nvt_unificado.spec` = `dist\Henrique` (B).
- **ARTEFATO que o cliente usa:** deve ser **re-gerado de A** — hoje o instalado (C) está obsoleto e deve ser substituído pelo equivalente a B.
- **DADO de ranges:** os **packs vivos** em `C:\Meus Projetos\Aplicativos\*.json` (pós-quarentena). O repo NÃO os versiona; o Stable tem cópia velha.
- **RESTAURAÇÃO/HISTÓRICO:** `origin` (histórico git completo) + `NVT_BACKUP_STABLE\A` (espelho íntegro); a cópia B é fallback parcial.
