# F27 — Grade do Dia utilizável — ENTREGA (a)(b)(c)

**Data:** 2026-12-17 · **Frente:** F27 · **Branch:** `frente/f27-grade-utilizavel` (base `01764f5`)
**Autoria:** Camille · **Dono:** Eduardo · **Jogador:** Henrique

> Liberada por inteiro pelo Eduardo após o diagnóstico read-only do item (c). Superfície: a **Grade do
> Dia** do cockpit (cliente `painel_cockpit.html`); não cruza com a F26 (botão Abrir Suprema) nem com a F28.

## (a) Visão padrão "de agora em diante", seções por estado
- **Padrão** da Timeline do Dia agora é **de agora em diante**, agrupado por estado (derivado de
  `status` + horário reais — `gradeSection`):
  - **● Em andamento** (laranja): `INICIANDO/EM_EXECUCAO/AGUARDA_MESA/REGISTRADO`, `waiting_table`, ou já
    passou do fim da inscrição sem status final.
  - **🪙 Registro aberto** (dourado): agora está dentro da janela de inscrição (`reg_time`→`late_reg`;
    sem esses campos, abre no horário de início).
  - **🔵 Próximos** (azul): ainda vai abrir a inscrição.
  - **🟢 Grade pronta (concluídos)** — **lista própria** ao final: `FINALIZADO/CANCELADO/IGNORADO/
    NAO_ENCONTRADO/FALHA`.
- **O dia inteiro virou filtro, não o padrão:** checkbox **"📅 dia inteiro"** na barra de filtros volta à
  timeline achatada (comportamento antigo). Estados vazios têm texto honesto ("Nada de agora em diante…",
  "a grade do dia já foi concluída"). O marcador **AGENTE INICIADO** aparece em todas as visões.

## (b) Selo de status ponta a ponta (torneio selecionado)
`lifecycleBadge(t)` — só p/ torneios **selecionados** (`auto_join !== false`), uma linha sob o torneio:
**selecionado → na grade → aguardando janela → registrado**, com os passos cumpridos em dourado (●) e os
pendentes apagados (○). Quando **não há executor**, o último passo vira **◆ ⚠ com o motivo visível**:
- `sem executor — só Suprema registra hoje` (plataforma ≠ Suprema);
- `sem executor — não achado no lobby` (`NAO_ENCONTRADO`);
- `sem executor — falha no registro` (`FALHA`).
Tudo derivado de dados reais (seleção, janela de operação, `reg_time`, `status`) — **nunca inventa
progresso**: "registrado" só acende com `REGISTRADO/EM_EXECUCAO/INICIANDO/AGUARDA_MESA/FINALIZADO`.

## (c) Feedback do "Aplicar na grade de hoje"
Diagnóstico read-only (reportado antes): não "não habilita" por bug de lógica — **(1) 0 modelos
cadastrados** → `apply_templates` itera vazio → nada a criar (os torneios de hoje vieram do IMPORT da API,
`template_id=None`); **(2)** o handler `#tpl-apply` fazia `if(!SERVER)return;` **mudo** em `file://`.
Conserto entregue no handler:
- `file://` → **alerta** "Abra o Dashboard pelo app para aplicar os modelos — o modo arquivo é só leitura.";
- **0 modelos** → "Nenhum modelo cadastrado — cadastre um torneio com Recorrência…";
- sucesso → **"N torneio(s) criado(s) na grade ✓"** (de `{n}` do `/api/grade/apply`), ou "Modelos já
  estavam na grade de hoje — nada a criar." quando `n==0`.

## Prova
- **Sem mudança de endpoint/servidor** — tudo em `painel_cockpit.html` (cliente). `POST /api/grade/apply`
  intocado (já devolvia `{created, n}`).
- `node --check` do script embutido: **JS SYNTAX OK**; `py_compile painel_cockpit.py` OK; suíte do servidor
  do cockpit: **28 passed**.
- Checagem determinística de `gradeSection` às 14:00 (6 casos: concluído→done, em execução→run, futuro→next,
  janela aberta→regopen, pós-late sem final→run, começa agora→regopen) — **todos corretos**.

## Fora do escopo
Sem alteração em como o servidor calcula `status` (apenas consumido no cliente). O selo "sem executor" usa
os sinais disponíveis no cliente (plataforma + status); presença/ausência do agente em si não é inferida
além desses sinais.
