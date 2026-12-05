# RELATÓRIO ÚNICO DE EXECUÇÃO — HENRIQUE MTT · Fase 2 / Etapa 0 + Fundamentos 2.0
**Data:** 2026-12-05 · **Autorização:** ordem de execução (plano mestre v5) · **Modo:** sem armar, sem dinheiro real, sem push/merge/deploy, sem tocar o binário Stable além de leitura/cópia.

> Este é o **relatório único** pedido. Não produz novo plano/spec. Evidências versionadas no scratchpad da sessão (`…/scratchpad/etapa0/`): `passo1_hashes_originais.txt`, `passo2_verify_clean.txt`, `passo4_drill_result.txt` + os scripts executados.

---

## RESUMO EXECUTIVO
- **Etapa 0, Passos 1–4: CONCLUÍDOS e verificados.** Stable identificado, preservado em **duas cópias independentes verificadas** e **restaurável por teste** (drill byte-exato, 0 diferenças, 1,1 s).
- **Passo 5 (isolamento Stable/Next): NÃO executado** — a ordem o condiciona à aprovação dos passos anteriores. **Aguarda tua aprovação.**
- **Etapa 2.0:** itens 1, 2, 3, 4 e 7 entregues como specs vivas em `docs/fase2/`. Itens 5 (termos) e 6 (piloto) **dependem do teu parecer**. Item 8 (latência) **diferido** (sem medição viva segura agora).
- **Critério de avanço da Etapa 0:** ATINGIDO exceto o isolamento (Passo 5), que aguarda aprovação.

---

## 1. O QUE FOI EXECUTADO (por passo)

### Passo 1 — Inventário (somente leitura) ✅
- **Executável realmente utilizado:** o atalho de produção `Desktop\Henrique.lnk` roda **a FONTE**: `pythonw.exe "…\_repo_software\iniciar_henrique.py" --gui` (Python **3.12.10**). → **Stable = árvore de fonte + Python 3.12 + dados**, NÃO o exe congelado.
- **Binário congelado** `dist\Henrique\Henrique.exe` (build 28/nov) = empacotamento para PC novo; o próprio `nvtbot_main.py` diz "no FONTE não é usado". **Está desatualizado** (ver Passo 3).
- **Código/branch:** repo git em `_repo_software`; HEAD `7e52a29` na branch **`review/p0-fase1`**; **12 arquivos tracked modificados** + **17 não-tracked** (backlog + X-Poker + testes Fase 2) não commitados. Repo é **shallow clone**.
- **Dados (fonte da verdade, FORA do git):** ranges na pasta-pai (`nvt-ranges-validados.json` 48,5 MB, `-deep`, `-icm-deep`, `-pko-deep`, `-eduardo`), `logs/exploit_db.json` (4,1 MB). `strategy_data/` está no git.
- **Dependências:** `requirements.txt` (numpy, opencv, psutil, pytesseract, pywin32, Pillow, tesserocr, frida) + Tesseract-OCR.
- **Serviços/processos/portas:** Henrique **não abre porta/serviço próprio** (é OCR + injeção Frida read-only, não servidor). Nenhum processo do bot rodando no momento do inventário (inventário não perturbou operação viva). `Cash.lnk`→`%LOCALAPPDATA%\Cash\Cash.exe` é **produto separado (cash)**, fora do escopo MTT.
- **Hashes/tamanhos:** 17 artefatos-chave com SHA-256 em `passo1_hashes_originais.txt` (baseline). Destaques:

| Artefato | Bytes | SHA-256 (prefixo) |
|---|---|---|
| `dist\Henrique\Henrique.exe` | 20.435.308 | `8E6FF30C…` |
| `nvt-ranges-validados.json` | 48.526.396 | `D78AD0B9…` |
| `logs\exploit_db.json` | 4.147.089 | `9C1736E0…` |
| `preflop_advisor.py` | 129.673 | `07D52E8B…` |
| `nvt_unificado.spec` | 4.051 | `420EB879…` |

### Passo 2 — Backup ✅
- **Manifesto:** `BACKUP_MANIFEST.md` (em cada cópia) + `MANIFEST.sha256` (SHA-256 de cada arquivo).
- **Duas cópias independentes:**
  - **A** = `C:\NVT_BACKUP_STABLE\A`
  - **B** = `C:\Users\tacao\Desktop\NVT_BACKUP_STABLE\B`
- **Conteúdo (restaura o Stable):** `source_live/` (2088 arquivos, **bytes crus** de toda a fonte viva tracked+untracked, exclui regeneráveis pesados) · `frozen/Henrique/` (exe 28/nov, restauração-por-cópia) · `recipe/` (`nvt_unificado.spec`, `NVTBot.spec`, `requirements.txt`, `nvtbot_main.py`) · `data/logs/exploit_db.json` · `data/ranges/` (5 packs) · `git/` (`HEAD.txt`, `uncommitted_tracked.patch`, `untracked_list.txt`).
- **Verificação:** **A e B = 5922 arquivos / 1.107.699.385 bytes cada, byte-idênticas, 0 divergências (PASS)** — SHA-256 de B recomputado e comparado a A (`passo2_verify_clean.txt`).
- **Segredos:** nenhum segredo/credencial incluído.
- ⚠️ **Limitação (conforme decidido):** ambas as cópias estão **no mesmo disco físico C:** (não há drive externo montado). **Não protege contra falha de disco.** Recomendação: copiar a cópia **B** para HD externo/nuvem autorizada (não OneDrive) assim que possível.

### Passo 3 — Validação do Stable ✅
- **Binário efetivamente utilizado:** confirmado = **FONTE** (Passo 1). Manifesto confrontado com a instalação real: os 17 originais conferem com o baseline; ranges/exploit_db/strategy_data presentes.
- **Ambiente:** Python **3.12.10** ✓. Deps conferem **exceto `numpy` instalado 2.5.4 ≠ pinado 2.2.6** (drift).
- **Reconstrução do exe:** PyInstaller **6.22.3 presente → rebuild é possível**, porém **NÃO bit-reproduzível** (timestamps/paths embutidos; drift de numpy; `.spec` usa caminhos absolutos `C:\Meus Projetos\Aplicativos\…`). **→ Alternativa adotada: restauração por CÓPIA do binário** (já nas duas cópias, em `frozen/Henrique/`).
- **Achado crítico:** o exe congelado é de **28/nov**, **anterior** à fonte viva (05/dez) → **não contém os fixes P0/P4/Muse**. Restaurar pelo exe = regressão do cérebro. **O Stable confiável é a FONTE.**

### Passo 4 — Teste de restauração (drill isolado) ✅
- **Isolado** em `…/scratchpad/etapa0/restore_drill/restored_repo` (não tocou a operação real).
- **Procedimento:** restaurar `source_live` + `recipe` (specs) + `data` (exploit_db + ranges).
- **Conferência de hashes:** **2094 arquivos de fonte+dados comparados contra o VIVO → 0 diferenças de byte.**
- **Fumaça (read-only, sem mesas/cliques):** `import preflop_advisor, postflop_advisor, postflop_eval, postflop_sizing, sizing` → **IMPORT_OK**.
- **Tempo de restauração medido:** **≈ 1,1 s** (source+data; o `frozen/Henrique` copia à parte).
- **Veredito:** **PASS** (`passo4_drill_result.txt`). Dados do Stable preservados (originais intactos; backup byte-exato).

### Passo 5 — Isolamento Stable/Next ⛔ NÃO EXECUTADO (gated)
A ordem: "Somente depois da aprovação dos passos anteriores." **Aguarda tua aprovação** para separar diretórios/execs/configs/bancos/logs e garantir que o Next não sobrescreva o Stable.

---

## 2. ARQUIVOS E COMPONENTES IDENTIFICADOS
Ver `docs/fase2/CONTRATOS_2.0.md §1` (inventário completo captura/armazenamento/perfilamento + descoberta de dados por `app_paths.find_data`).

## 3. COMMITS E HASHES
- HEAD Stable: **`7e52a29a294e7e571c7967ea24fad4b7425748e1`** (branch `review/p0-fase1`).
- Baseline de 17 SHA-256 em `passo1_hashes_originais.txt`; manifestos por cópia em `MANIFEST.sha256`.

## 4. BACKUPS CRIADOS E VERIFICADOS
Cópias A e B, 5922 arquivos / 1.107.699.385 bytes cada, **byte-idênticas (0 divergências)**. Ver Passo 2.

## 5. TESTES EXECUTADOS (PASS/FAIL/SKIP)
| Teste | Resultado |
|---|---|
| Verificação A==B (SHA-256 recomputado em B) | **PASS** (0/5922) |
| Drill: restaurado == vivo (2094 arquivos) | **PASS** (0 byte-diffs) |
| Fumaça: import do cérebro | **PASS** (IMPORT_OK) |
| Clonagem do `git bundle` (abordagem inicial) | **FAIL** → causa: shallow clone → substituída por snapshot raw (ver §7) |
| Suíte pytest completa | **SKIP** (não solicitada nesta etapa; estado da suíte documentado no `RELATORIO_P0_FASE1`: 3570 pass / 5 fail pré-existentes) |

## 6. RESULTADO DO DRILL DE RESTAURAÇÃO
**PASS** · restauração byte-exata · tempo ≈ 1,1 s · fumaça OK · originais preservados.

## 7. PROBLEMAS ENCONTRADOS (e resolução)
1. **`git bundle` não clona offline** — o repositório é **shallow clone** (`.git/shallow`; objeto `67c1b2fe` de história profunda ausente, normalmente lazy-fetch do origin). → **Resolvido:** backup da fonte passou a ser **snapshot raw byte-faithful** (`source_live/`), independente de git; `uncommitted_tracked.patch` mantido só como referência.
2. **Normalização de EOL (LF↔CRLF)** — `git apply`/`git archive` mudam bytes (conteúdo idêntico, hash diferente). → **Resolvido:** backup copia **bytes crus**; drill confirma 0 diferenças.
3. **Drift de `numpy`** (2.5.4 instalado vs 2.2.6 pinado) — risco de reprodutibilidade; registrado.
4. **Exe congelado desatualizado** (28/nov) — não serve como Stable; só fallback.
5. **`exploit_db` com artefatos de codificação** (`�`) por leitura `errors='replace'` — corrigir na próxima reconstrução.

## 8. PENDÊNCIAS QUE BLOQUEIAM A PRÓXIMA ETAPA
1. **Aprovação do Passo 5** (isolamento Stable/Next) — bloqueio por desenho da ordem.
2. **Parecer de termos (2.0 item 5)** — bloqueia qualquer captura automatizada e a vigência da política de retenção.
3. **Definição da plataforma piloto (2.0 item 6)** — decisão tua (candidata técnica: X-Poker, leitor WSARecv funcional; ou Suprema, hook vivo).
4. **Localização do "plano mestre v5"** — não existe como arquivo no repo (provável Claude Doc/artefato de conversa anterior). Necessário para a **sequência e os gates da implementação técnica da Fase 2** (pós G-0). Não bloqueia Etapa 0/2.0.
5. **Independência física do backup** — só disco C: hoje; cópia off-disk recomendada.

## 9. PRÓXIMA AÇÃO RECOMENDADA
Com Passos 1–4 comprovados, **solicito tua aprovação para o Passo 5** (isolamento Stable/Next, com novo backup antes de cada alteração no ambiente vivo). Em paralelo, preciso de: **(a)** teu parecer de termos + plataforma piloto (2.0 itens 5–6); **(b)** o ponteiro do **plano mestre v5** para encadear a implementação técnica da Fase 2 respeitando seus gates. **Nada será armado, conectado à decisão, nem medido ao vivo sem tua ordem.**

---
### Regras inegociáveis — cumprimento
Gates da Fase 1 intactos · spot-gating item 1 **não** implementado · itens 2/3-A sob diff-audit, 3-B não autorizado · perfis **não** ligados à decisão · modo armed **não** ativado · **sem** dinheiro real · binário Stable **não** modificado (backup+restauração comprovados antes) · **sem** push/merge/deploy · nenhum PASS sem evidência.
