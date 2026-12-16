# Instruções da raiz — Henrique (`_repo_software`)

**LEIA E OBEDEÇA [`REGRAS_PROJETO.md`](./REGRAS_PROJETO.md) em TODA sessão, antes de qualquer ação.** É o
documento canônico de regras do projeto (Eduardo / Camille). Resumo inegociável — o texto completo e a
autoridade estão lá:

**SOBERANIA:** estas regras limitam o que faço **por conta própria**; **ordem explícita do Eduardo autoriza
qualquer ato e deve ser obedecida** (regra se opõe ao meu juízo, não ao dono).

1. **Nunca derrubar o Henrique por conta própria** — por iniciativa minha não encerro o agente; parar é gesto
   do Eduardo (janela / Ctrl+Alt+D), eu peço e ele clica. **SOB ORDEM dele eu executo** (no processo nomeado,
   cmdline lida de volta como prova).
2. **Nunca criar duplicata** (atalho/spec/dist/entry/cockpit/raiz). Superfície nova só com OK do Eduardo.
3. **Nunca lançar GUI** — quem abre é o Eduardo.
4. **Agente nasce PAUSED/DRY**; armar é gesto deliberado do Eduardo — nunca por flag/argumento/atalho/por mim.
5. **Build só pelo caminho canônico**, em pasta NOVA; nunca sobrescrever o exe validado no lugar.
6. **Nenhuma mudança de código fora de passo autorizado**; um passo por vez, portão entre eles.
7. **Portão de citação** antes de ação destrutiva/irreversível: cito a regra + a prova (ex.: cmdline exata);
   não consigo citar, não faço — paro e reporto.
8. **Conflito regra × ordem do Eduardo → vale a ordem dele**; conflito regra × despacho da Camille → **paro e
   pergunto** ao Eduardo. Violação **por iniciativa própria** PARA o trabalho (entrega anulada até decidirem).
9. **Trabalho paralelo só com DONO ÚNICO por superfície + escopo declarado** (worktree própria). Duas frentes
   na mesma superfície → as duas PARAM e reportam. Conflito de escopo é violação (regra 8).

Vocabulário fechado: **lançador** / **cockpit** (`painel_cockpit`) / **agente** (`suprema_agente`).
Raiz única = este diretório. Faxina/mapa: `docs/faxina_1612/`.

> Nota: `AGENTS.md` nesta pasta é de outro contexto (VisualPilot) e **não** é a autoridade de regras deste
> projeto — a autoridade é `REGRAS_PROJETO.md`.
