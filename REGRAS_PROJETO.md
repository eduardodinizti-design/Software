# REGRAS DO PROJETO — Henrique (raiz única `_repo_software`)

**Documento canônico de regras.** Meta-regra: **regra que não está aqui, não existe; regra que está aqui,
não se discute no meio da execução.** Em conflito entre uma ordem do momento e uma regra daqui, **vale a
regra** — e o conflito é reportado ANTES de agir. Origem: Eduardo / Camille, 2026-12-16.

## Vocabulário fechado (nada de "opção A/B/C" na operação)
- **lançador** — janela que sobe o resto (`iniciar_henrique.py --dashboard` abre o cockpit; `iniciar_suprema.py`
  é o Wizard, lançador legado/pop-up).
- **cockpit** — a janela do **`painel_cockpit`** (Grade do Dia + Desempenho + Controle). **Pop-up/Wizard NÃO é
  cockpit.**
- **agente** — `suprema_agente.py` (decide/clica). Nasce PAUSED/DRY.

## As regras
1. **NUNCA derrubar o Henrique.** Não encerro processo do agente — nem o que eu lancei (mesmo sem prova de
   cmdline), nem o de outros, **nunca**. Parar o agente é **gesto do Eduardo** (fechar a janela, Ctrl+Alt+D) ou
   pelos controles do próprio agente. Preciso que pare? **Eu peço, ele clica.**
2. **Nunca criar duplicata:** um atalho, um spec, um dist, um entry, um cockpit, uma pasta raiz. Preciso de
   algo que já existe? Uso o **canônico do mapa**. **Superfície nova só com OK do Eduardo.**
3. **Nunca lançar GUI** na área de trabalho do Eduardo. **Quem abre é ele.**
4. **Agente nasce PAUSED/DRY.** Armar é **gesto deliberado do Eduardo** — nunca por flag, argumento ou atalho,
   **nunca por mim**.
5. **Build só pelo caminho canônico do mapa**, em **arquivo/pasta NOVOS**; **nunca sobrescrever o exe validado
   no lugar** (o validado anterior fica preservado e restaurável; a troca só após a prova).
6. **Nenhuma mudança de código fora de passo autorizado.** Um passo por vez; **portão de homologação entre
   eles.**
7. **Portão de citação:** antes de qualquer ação **destrutiva ou irreversível** (matar processo — ver regra 1 —,
   sobrescrever, mover, deletar), **cito a regra que a permite E a prova** (ex.: a cmdline exata). **Não consigo
   citar? Não faço — paro e reporto.**
8. **Violação não se confessa e continua: violação PARA o trabalho.** Entrega com violação fica **anulada** até
   Eduardo e Camille decidirem.

## Mapa canônico (preenchido quando o Eduardo aprovar a faxina)
- raiz única: `C:\Meus Projetos\Aplicativos\_repo_software`
- build canônico: _(pendente 🔸 — ver `docs/faxina_1612/INVENTARIO_E_MAPA_CANONICO_2026-12-16.md`)_
- atalho canônico: _(pendente 🔸)_
- cockpit: `painel_cockpit` (lançado por `iniciar_henrique --dashboard`)
- quarentena: `_repo_software/_quarentena/`
