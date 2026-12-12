# RELATÓRIO ÚNICO DA AUDITORIA — Henrique (consolidação da Camille, 2026-12-11)

**Pedido do Eduardo:** um documento só — o que trava, o que quebra, o que é dúvida — do projeto inteiro. **Base verificada pela Camille:** linha de base da decisão + matriz de cobertura + spec P-D3 (Trilho A); varredura de recursos (Frente 1, `2cd7fa2`); mapa de fluxos/processos (Frente 2, `6a84df5`); mapa de árvores/dados (Frente 3, `44d4e5e`); implementações das Frentes 4 (`9a30a80`) e 5 (`b8dca91`). Âncoras decisivas conferidas no código: `iniciar_pppoker.py:93,97` (spawn .py sem ramo frozen ✓), `grade_runner.py:554` (idem ✓), `operar_mesa.py:1018-1025` (fiação P-D3 no lugar ✓), `suit_reader.py:12`, `operar_mesa.py:224-225`, `suprema_state.py:285-291`.

> Este arquivo é a consolidação escrita pela Camille, persistida na árvore pelo orquestrador (regra de visibilidade: push faz parte da entrega).

## A foto inteira: DUAS causas-raiz explicam quase tudo
**RC-1 — O .exe não é o fonte, e nada cobrava a diferença.** Código escrito contra o layout do fonte quebra no congelado de duas maneiras irmãs: (a) **recursos** — 8 de 19 mal-resolvidos/ausentes (5 grupos de assets de `table_reading/` fora do spec, `emitir_seats.js` e `capturar_maos.js` depositados na subpasta errada, `ler_tiles.js` ausente); (b) **spawns** — `Popen([sys.executable, algo.py])` no frozen vira "abrir cockpit" (o despachante não reconhece `.py`): fechado no 1º nível (217673f/f14a8c3), **aberto no 2º nível** (`iniciar_pppoker.py:93,97` — é o que o Eduardo viveu hoje de manhã; `grade_runner.py:554`, gated). Sem teste de completude, cada rebuild revelava UM item — o loop infinito tinha esta mecânica.

**RC-2 — O artefato que roda não é o artefato que o repo produz.** O instalado (pacote de 07/12) está **26 commits atrás**, foi montado fora do spec commitado (irreproduzível: D5) e carrega bugs já corrigidos no código; os packs rodam de um **caminho absoluto externo** (`C:\Meus Projetos\Aplicativos\*.json`), não do bundle. Fontes-da-verdade fixadas: código = Next HEAD; dado = packs vivos; "Stable" é apelido físico, não tag git.

**E o cérebro (Trilho A):** decide 100% dos spots reais com referência emprestada (matriz 0/9) — não é bug, é **cobertura**: 5 células pré-flop aguardam sourcing do Eduardo; pós-flop aguarda o modelo de vilão (P-D4/FIX-3, em andamento: Frente 5 entregou G5+G1; o consumidor `field_live` casar pela chave composta é dependência registrada para o próximo passo do FIX-3). PPPoker decidia com ICM estático — **corrigido** (Frente 4; e a autocorreção do Claude vale: `players=9` NÃO se mexe — os packs são 9max; o P-D2 é cobertura, não fiação).

## Matriz de impacto (quem toca quem)
| Área | Toca | É tocada por | Raio |
|---|---|---|---|
| Despachante + spec (`nvtbot_main`, `nvt_unificado.spec`) | TODOS os subcomandos e recursos do frozen | qualquer mudança de recurso/spawn | **máximo** — escritor único, gates = testes de completude/spawn |
| Launcher + bridge + cockpit (`iniciar_henrique`, `painel_cockpit`) | ciclo de sessão inteiro, grade, todos os agentes | despachante, comandos do cockpit | alto |
| Launchers de plataforma (`iniciar_pppoker`, `iniciar_bot`, `iniciar_suprema*`, `iniciar_multi`, `grade_runner`) | spawn de agentes/emissores/registrador | bridge, despachante | alto — a classe .py mora aqui |
| Agentes (`suprema_agente`, `operar_mesa`, emissores) | percepção→decisão→execução | launchers, packs, exploit_db, templates | alto |
| Decisão (advisors, `icm_rp`, contexto de torneio) | a jogada em si | cobertura dos packs, fiação de torneio, reads | o objetivo do projeto |
| Dados (packs vivos, `exploit_db`) | decisão e HUD | quarentena, builder offline (Frente 5) | fora do repo — mudança aqui não aparece em diff |

## Status consolidado
- **Provado e fechado:** quarentena dos packs (99 nós); Bloco 0 fiado; Bloco 1; cockpit aprovado portado; Painel de Gestão deletado; FIX-5 #1 (ratio) e #2 (desacoplamento); `game_events=0` = mesa ociosa (não é bug).
- **Corrigido no código, aguardando o rebuild único:** tudo acima + Frente 4 (ICM no PPPoker) + Frente 5 (exploit_db composta) + 217673f/f14a8c3 (f14a8c3: revisão concluída — válido no escopo que declarou; a classe fecha na Frente 6).
- **Aberto, com dono e ordem:** Frente 6 (spawns) e Frente 7 (recursos) abaixo; dependência FIX-3 (consumidor `field_live`); backup Stable cópia B incompleta (D9, moderado — restauração usa o espelho A + origin).
- **Decisões do Eduardo (sem pressa imposta):** sourcing das 5 células; G-PD3-4 (ICM real) estacionado; Fase 7/Passos 6–7/147 FLAG no gabinete.

## Plano de correção ordenado (autorizado pela Camille)
1. **Frente 6 — matar a classe dos spawns:** ramos frozen em `iniciar_pppoker` (subcomando novo `pppoker-agente` + hiddenimport) e `grade_runner` (`registrar-armado`), **+ o teste genérico anti-classe** (varre todo `Popen(sys.executable)`; frozen, `argv[1]` nunca termina em `.py`). Escritor único da área de despacho.
2. **Frente 7 — recursos conforme a varredura:** datas do pacote `table_reading` inteiro; os `.js` na raiz (padrão `alerta_ft`) ou via `find_data`; `bundle_manifest.py` + `test_bundle_completo.py` (paridade com o spec + pós-build). Escritor único da área de spec/resolução.
3. **UM rebuild** do Next HEAD + **regenerar o instalado** (aposentar o pacote de 07/12) + prova: teste de completude verde, teste anti-spawn verde, boot/fluxo completo **com print no artefato INSTALADO**, itens #2/#3 em DRY. Só então a suspensão da sessão cai — com o roteiro e a palavra de arme do Eduardo.
4. Sessão ao vivo de prova (mesa única, cockpit, stop-loss dele) → a linha BLOCO0 + o corpus novo alimentam a próxima medição da matriz.

**Freeze segue valendo fora das Frentes 6/7.** Nenhuma frente nova de implementação até o passo 3 estar provado.
