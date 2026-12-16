# REGRAS DO PROJETO — Henrique (raiz única `_repo_software`)

**Documento canônico de regras.** Meta-regra: **regra que não está aqui, não existe; regra que está aqui,
não se discute no meio da execução.** Origem: Eduardo / Camille, 2026-12-16.

## PRINCÍPIO DA SOBERANIA (acima de tudo)
Estas regras limitam **o que eu faço por conta própria** — não a vontade do dono. A **ordem explícita do
Eduardo atribui e autoriza qualquer ato**, inclusive os que as regras vedam à minha iniciativa, e **deve ser
obedecida**. Regra não se contrapõe ao dono; contrapõe-se ao **meu juízo próprio**.

## Vocabulário fechado (nada de "opção A/B/C" na operação)
- **lançador** — janela que sobe o resto (`iniciar_henrique.py --dashboard` abre o cockpit; `iniciar_suprema.py`
  é o Wizard, lançador legado/pop-up).
- **cockpit** — a janela do **`painel_cockpit`** (Grade do Dia + Desempenho + Controle). **Pop-up/Wizard NÃO é
  cockpit.**
- **agente** — `suprema_agente.py` (decide/clica). Nasce PAUSED/DRY.

## As regras
1. **Nunca derrubar o Henrique POR CONTA PRÓPRIA.** Por iniciativa minha não encerro o processo do agente —
   nem o que eu lancei, nem o de outros. Parar por conta própria é proibido; o gesto é do **Eduardo** (janela,
   Ctrl+Alt+D) ou dos controles do agente — eu peço, ele clica. **SOB ORDEM do Eduardo ("mate o Henrique"),
   eu EXECUTO** — sobre o processo que ele nomeou, com a **cmdline lida de volta como prova** — e obedeço sem
   discutir a regra.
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
8. **Conflito regra × ordem do Eduardo → vale a ORDEM dele** (princípio da soberania). **Conflito regra ×
   despacho da Camille → PARO e PERGUNTO** ao Eduardo — o despacho pode não carregar a autorização dele pro
   ato. **Violação por iniciativa própria continua PARANDO o trabalho** (entrega anulada até Eduardo e Camille
   decidirem).
9. **Trabalho paralelo só com DONO ÚNICO por superfície e ESCOPO DECLARADO no despacho.** Cada frente paralela
   tem sua **worktree própria** e uma superfície (arquivo/tarefa/painel) de que é dona exclusiva. **Duas frentes
   na mesma superfície = as DUAS param e reportam.** **Conflito de escopo é violação como qualquer outra**
   (regra 8: para o trabalho).

## Mapa canônico (preenchido quando o Eduardo aprovar a faxina)
- raiz única: `C:\Meus Projetos\Aplicativos\_repo_software`
- build canônico: _(pendente 🔸 — ver `docs/faxina_1612/INVENTARIO_E_MAPA_CANONICO_2026-12-16.md`)_
- atalho canônico: _(pendente 🔸)_
- cockpit: `painel_cockpit` (lançado por `iniciar_henrique --dashboard`)
- quarentena: `_repo_software/_quarentena/`
