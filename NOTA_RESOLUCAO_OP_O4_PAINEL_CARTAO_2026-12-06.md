# NOTA DE RESOLUÇÃO — O-4 Painel: cartão do agente HONESTO

**Data:** 2026-12-06 · **Branch:** `next/op-painel-cartao` · **Base:** `5c43d7a` · **Worktree:** `C:/NVT_NEXT/wt-op-o4`
**Natureza:** SÓ DOCS. Produção (`painel_cockpit.py` / `painel_cockpit.html`) **byte-idêntica** vs `5c43d7a`. O `.patch` NÃO foi aplicado ao branch (implementação = ordem separada).

## O que foi feito
- Localizado o defeito: `painel_cockpit.py::_agent()` emite `saude=100` fixo (inventado) e nunca
  popula `platform`/`current_tournament`/`next_tournament`/`ultima_acao`; o indicador de saúde
  "Execução de ações" é `ok:None` fixo. O front (`renderAgent`/`renderControle`) já é honesto.
- Mapeada a fonte REAL de cada campo (ver SPEC §2) — todas já existentes no repo.
- Desenhada a correção e capturada em `DIFF_OP_O4_PAINEL_CARTAO_2026-12-06.patch` (byte-exato vs
  `5c43d7a`), SEM aplicá-la ao branch.

## Mapa campo → fonte (resumo)
- `platform` → procedência de estados frescos (`estado_mesa.json`=PPPoker; `estado_suprema_*`=Suprema). **POPULADO**.
- `current_tournament` → `room` das mesas frescas do `estado_mesa.json` (PPPoker). **POPULADO** (Suprema=follow-up).
- `next_tournament` → `grade_store.next_due(date, now)` (`name`·`time`). **POPULADO** (tolerante).
- `ultima_acao` → última linha de `logs/shadow/decisoes.jsonl` (`bot_action`·`ts`). **POPULADO**.
- `saude` (0-100) → **ELIMINADO** (sem fonte; mostra os componentes reais em `health`).
- `health › "Execução de ações"` → **REMOVIDO** (sem sinal real de clique; shadow log é DRY/decisão).

## Removido / rotulado (nenhum campo inventado)
- `saude` numérico: REMOVIDO do dict e da UI (2 linhas em `painel_cockpit.html`).
- "Execução de ações": REMOVIDO do bloco `health`.

## O que PAROU / decisão de design
- Escore `saude` 0-100 **composto** exigiria peso/limiar sem fonte → pela REGRA DURA e pela cláusula
  de parada, adotei a opção (b) ordenada ("remover e mostrar componentes"). Opção de contagem
  transparente "N de M OK" fica registrada, **não implementada** sem ordem do Eduardo.
- Nome de torneio da Suprema no cartão: NÃO wired (arquivos por conta, tids `sup:<pid>:`) — follow-up
  documentado; não inventado (apenas não contribui nome ainda).

## Provas
- `git diff --stat 5c43d7a -- painel_cockpit.py painel_cockpit.html` → **vazio** (byte-idêntico).
- `git apply --check DIFF_OP_O4_PAINEL_CARTAO_2026-12-06.patch` → OK (plain).
- `git apply --check --cached …` → OK (cached).
- Patch aplicado a cópia temp de `5c43d7a` → `py_compile` OK; `saude` restante só em comentário/docstring
  (nenhuma atribuição `ag["saude"]`); `painel_cockpit.html` com 0 ocorrências de `saude`.
- Smoke test de `_agent()` (cópia temp, fontes forjadas, descartado):
  - FRESCO → `status=ONLINE`, `platform='PPPoker'`, `current_tournament='BINGO R$100K (+1)'`,
    `ultima_acao='raise · 15:40:05'`, `torneios_detectados=2` (metachave `_hero_turn` ignorada),
    `conexao=True`, `'saude' not in dict`, health=[Captura, Leitura, Conexão].
  - OBSOLETO (estado > 90 s) → `status=OFFLINE`, `platform=None`, `current_tournament=None`,
    `conexao=False` (cada campo reflete a fonte real; sem fonte → None).

## Stable
Intocável. Sem merge. Trabalho confinado ao worktree `wt-op-o4` / branch `next/op-painel-cartao`.
