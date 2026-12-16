# RUNBOOK — FASE 5 (arme cronometrado) + vigia corrigido

**Objetivo:** medir 1 (um) spot armado = o **1º raise/all-in LIMPO** do hero, com pote presente, captura total
e desarme provado logo após. **Sem 2º spot.** Mede 1 clique ≠ "deixar armado".

---

## Pré-condições da Camille (15/12, nesta ordem)

1. **Vigia corrigido provado em DRY ANTES.** Baseline por timestamp no instante do arme; só artefato novo;
   filtro raise/all-in. (Prova offline já feita — ver abaixo. Falta a confirmação em DRY ao vivo imediatamente
   antes da próxima tentativa.)
2. **Nenhuma morte automatizada fora das condições de parada DEFINIDAS.** As condições de parada são, e só:
   - clique fora da vez
   - execução com `execution_allowed=False`
   - think < 3s

   **Screenshot (velho OU novo) NÃO é condição de parada.** Foi esse o erro de 15/12 (matei num screenshot velho).
   O vigia agora **captura+alerta** o spot; o **desarme do 1 spot é manual** (Eduardo, Ctrl+Alt+D) ou, só com aval
   dela, `FASE5_AUTODISARM=1` (desarme planejado, não emergência). As condições de parada de segurança são guardadas
   pelas invariantes internas do agente.

3. **Arme com o spot IMINENTE, não em espera aberta.** O protocolo cabe no ritmo do torneio do Eduardo — não custa
   o torneio. Eduardo vê o spot de raise/all-in chegando → dá o sinal → arme instantâneo.

---

## Prova do fix (offline, 15/12)

Rodada contra as 120 provas antigas em `logs/click_shots/`:
- **Baseline:** marco criado → artefatos novos (mtime > marco) = **0** (todo o histórico ignorado). ✅
- **Filtro:** clique FOLD novo simulado → vigia **não pega** (filtro exclui). ✅
- **Detecção:** clique RAISE novo simulado → vigia **detecta** o artefato. ✅

Pendente: confirmar em **DRY ao vivo** (agente DRY + vigia rodando) que não há falso-positivo, imediatamente antes
da próxima FASE 5.

---

## Procedimento (próxima sessão, Eduardo presente, 1 TELA)

1. **Build:** `dist/Henrique/Henrique.exe` (build 15/12 17:35, validado em DRY na FASE 4).
2. **DRY primeiro:** suba o cockpit normal (sem arme), rode o vigia (`fase5_watch.sh`) e confirme que ele fica
   quieto (heartbeat "sem spot-alvo") — prova da pré-condição 1 ao vivo.
3. **Quando o Eduardo vir um raise/all-in do hero IMINENTE**, no sinal dele:
   - Arme: `powershell -File docs\laudo_suprema_1512\fase5_arm.ps1`
     (limpa só Henrique-suprema por CommandLine, grava o **marco**, cria a flag, sobe o cockpit armado).
   - Vigia: rode `docs/laudo_suprema_1512/fase5_watch.sh` no Monitor **na hora**.
4. O bot clica o spot. O vigia **captura** (artefato + linha do `decisoes.jsonl`) e **alerta**.
5. **Desarme:** Eduardo faz **Ctrl+Alt+D** no cockpit imediatamente (1 spot só). Confirmar desarme:
   0 Henrique, flag removida, cliente SupremaPoker intacto.
6. **Nunca** matar processo que não foi lançado por mim — provar pela CommandLine antes (regra permanente 15/12).

---

## Arquivos do pacote

- `fase5_arm.ps1` — arme cronometrado (marco + flag + cockpit armado).
- `fase5_watch.sh` — vigia corrigido (baseline + filtro raise/all-in; captura+alerta; autodisarm opt-in OFF).
- `RESUMO_SESSAO_2026-12-15.md` — resumo da sessão para a Camille.
- `BUILD_MANIFEST_2026-12-15.md` — manifesto do build.
- `HOMOLOGACAO_CBET_OOP_2026-12-15.md` — relatório cbet_oop (**homologado pela Camille 15/12**).
