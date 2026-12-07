# NOTA — OP-P2 CWD hardening (SÓ DOCS)

- **Branch:** `next/op-p2-cwd-hardening` · **base:** `5c43d7a` · **worktree:** `C:/NVT_NEXT/wt-p2`.
- **Natureza:** SÓ DOCS. O commit contém apenas `SPEC_P2_CWD_HARDENING_2026-12-06.md`,
  `DIFF_P2_CWD_HARDENING_2026-12-06.patch` e esta nota. **Produção `.py` byte-idêntica** a `5c43d7a`
  (`git diff *.py` = 0). O `.patch` **NÃO** está aplicado — é artefato de revisão.
- **O que o patch faz:** adiciona `app_home()` + `anchor()` em `app_paths.py` e ancora os defaults de
  caminho de 13 módulos de estado (grade, shadow, mãos, métricas, tags, edições, DUO, dumps, sessão) numa
  raiz determinística (`NVT_HOME` → `base_dir()`), em vez de relativos ao CWD. Compatível: caminho
  absoluto/explícito volta intacto; em produção (CWD já = raiz do app) o arquivo resolvido é o mesmo.
- **Payoff central:** elimina a divergência silenciosa grade `cockpit ↔ runner` e estado vivo
  `agente ↔ cockpit` quando o processo roda de um CWD diferente.
- **Adiado (não no patch):** 4 pontos (`screen_count`, `pppoker_agente.DEFAULT_LIVE`,
  `pppoker_results._SESSION_STATE_PPP`, `suprema_results.buyin_from_grade` grade_path) — edição bloqueada
  pelo classificador de permissões nesta sessão; edições exatas no SPEC §4.2 para a implementação.
- **Como aplicar (implementação pós-Camille, à parte):**
  ```
  git -C C:/NVT_NEXT/wt-p2 apply DIFF_P2_CWD_HARDENING_2026-12-06.patch
  # + aplicar manualmente os 4 blocos do SPEC §4.2
  ```
- **Provas:** `git apply --check` plain + cached OK; `py_compile` pós-patch OK; runtime determinístico OK
  (ver SPEC §6).
- **[DECISÃO DO EDUARDO]:** nome do env (`NVT_HOME`), raiz canônica (pasta do app vs `%LOCALAPPDATA%`),
  migração de órfãos, Tier-2 (CLI/evidência), ratificar os 4 adiados. Detalhe no SPEC §5.
