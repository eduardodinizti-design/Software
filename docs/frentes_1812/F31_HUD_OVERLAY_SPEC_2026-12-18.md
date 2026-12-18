# F31 — SPEC DO HUD OVERLAY DO HENRIQUE (SÓ PAPEL) · 2026-12-18

**Frente:** F31 (branch `frente/f31-hud-overlay-spec`, off `90850a2`) · **Escopo:** PAPEL apenas —
**nenhum código de produção**, nada arma, nada clica, nada lança GUI. Este documento inventaria o
HUD/tags/notas do **Cash (projeto BRASA)** — o padrão de qualidade —, mede o **gap** contra o estado
atual do Henrique (Suprema MTT), e desenha os **requisitos** da adaptação Suprema. É a frente perdida
no relay de 17/12, recuperada.

> **Cerca (Regras 2/3/4/6):** nenhuma superfície nova é construída aqui. O overlay por-assento sobre a
> mesa Suprema **ainda não existe** e esta spec **não o liga**. A escrita de tag manual + nota continua
> **gated pelo portão F11** (`NVT_TAG_GATE=off` por default) — a spec descreve a integração, **não abre
> o portão**. Implementar qualquer item é passo futuro, separado, com dono único e OK do Eduardo.

---

## 0. Resumo executivo

O Cash desenha, **dentro da própria página** (motor de navegador, via CDP), uma **caixa de stats por
jogador** ancorada ao nick no DOM, com **borda na cor da etiqueta**, **translucidez ajustável**,
**clique que abre o perfil** (tag colorida + notas) e um **watchdog** que apaga o overlay sozinho se o
operador parar de reinjetar. É HUD de **estudo** (visual/read-only), nunca ação de jogo.

O Henrique hoje tem só uma **faixa de status** (`status_overlay.py`) — estado do agente + última ação
por mesa — e **dados de field** (`field_live.py`) que alimentam o cérebro e o **painel web** do
cockpit (`cockpit_panels.build_hud`), mas **nenhum desenho por-assento sobre as janelas da Suprema**.
A tag base (`player_tags.py`) não tem **cor** nem **nota** nem **nick**; a escrita segura existe mas
está **gated** (F11, `tag_store_gate.py`).

Diferença estrutural que governa tudo: **o Cash roda em navegador** (DOM injetável por CDP); **a
Suprema é janela nativa** (Cocos/32-bit). Logo o overlay do Henrique **não pode** injetar DOM — tem de
ser **janela Win32 top-most, layered, click-through**, ancorada ao `GetWindowRect` da mesa (precedente
no repo: `suprema_addon.py` já usa `user32.GetWindowRect`/`SetWindowPos` via ctypes).

---

## 1. Inventário do HUD/tags/notas do Cash (BRASA) — o padrão de qualidade

Arquivos de referência (projeto SEPARADO, lido read-only):
`Cash-BRASA/cash/live/hud_overlay.py`, `Cash-BRASA/cash/hands/player_tags.py`,
`Cash-BRASA/perfil_jogador.py`.

### 1.1 O overlay por-assento (`cash/live/hud_overlay.py`)

| Recurso | Como o Cash faz |
|---|---|
| **Desenho** | Injeta/atualiza um container fixo (`#cash-hud-overlay`) com **uma caixa `div` por jogador**, via `session.evaluate(overlay_js(...))` (CDP `Runtime.evaluate`). É dentro da página — **read-only p/ o jogo** (não clica, não envia ação). |
| **Ancoragem** | Casa o **nick** do jogador no DOM (`findAnchor` varre `div,span,p,b`, `textContent==nick`), não coordenada fixa → acompanha o assento sozinho. |
| **Multi-mesa** | O BRASA multiplexa mesas numa aba; `isVisible(el)` só ancora no assento **REALMENTE visível** (rect>0, dentro da viewport, não `display:none`/`hidden`/`opacity:0`) → a caixa acompanha a troca de mesa e não fica presa/em branco. |
| **Translucidez** | `OPACITY` (0..1) injetado no `background:rgba(12,18,14,OPACITY)`; `set_opacity()` em tempo real (vale no próximo `update`). `DEFAULT_OPACITY=0.80`, **`_clamp_opacity` com piso 0.15 (legível) e teto 1.0**. |
| **Cor = leitura** | Borda esquerda grossa (`border-left:7px solid <cor>`) na **cor da etiqueta** (`TagStore.color_hex`), senão neutra. |
| **Conteúdo** | `hud_lines(row)`: cabeçalho (nick + `[tag]`), `(N mãos)`, e 8 stats em pares: **VPIP·PFR / 3B·FtB / AF·CB / WTSD·WWSF**. `—` para stat ausente (nunca inventa). |
| **Clique → perfil** | Cada caixa tem `cursor:pointer` e abre `window.open(http://127.0.0.1:<porta>/perfil?pid=...)` — o popup de etiqueta+notas (§1.3). |
| **Não tampar fichas** | Posiciona a caixa p/ **FORA** do centro da mesa (as fichas ficam entre o nome e o pote); se não cabe na horizontal externa, joga p/ a vertical de fora; **nunca vira p/ o centro** (fix Eduardo 03/12) e **clamp** p/ nunca sair da tela. |
| **Watchdog (auto-remoção)** | O operador **reinjeta ~a cada 0,6s**; se parar (Cash fechado, "Parar" = terminate abrupto, jogador saiu), um `setTimeout(...,3000)` **remove o overlay sozinho em ~3s**. Robusto à morte abrupta (SPA sem reload) — resolve o sintoma "caixas congeladas no DOM / HUD não some". `clear_js()` remove E cancela o watchdog. |
| **Pureza/segurança** | `update`/`clear` em try/except → falha de GUI nunca derruba o operador. Offline-testável: `overlay_js(boxes)` e `hud_lines(row)` são puros. |

### 1.2 Tags + cores + notas (`cash/hands/player_tags.py`)

- `TagStore` por `uid` (= player_id do motor), persistente em JSON (`logs/player_tags_cash.json`).
- Registro rico: **`tag` (texto livre) + `note` (texto livre) + `color` (preset ou hex) + `nickname` +
  `source` + `updated`**.
- **`set()` com merge por campo:** cada campo `None` **preserva** o valor anterior → dá p/ trocar só a
  cor, ou só a nota, sem apagar o resto; `color=''` limpa a cor.
- **LEI DAS CORES** (`COLOR_PRESETS` + `COLOR_LABELS`, Eduardo 11–12/12) — a cor **é a leitura** (perfil
  firme do olho do Eduardo, autoridade sobre auto-detecção):
  🟡 amarelo=Bot · 🔴 vermelho=Amigo(anticolisão) · 🟣 roxo=Fish · 🔵 azul=Bom/Reg ·
  🟠 laranja=Maníaco(LAG) · ⬜ cinza=Durinho(nit) · 🟢 verde=Reservado.
- **Distinção dura (ordem Camille 12/12):** "não tagueado" (`color_of`=None, desconhecido <100 mãos →
  ranges padrão) **≠** "tag cinza" (durinho, marcado à mão). Deltas só disparam com **cor explícita**.
- `color_hex()` resolve preset→hex p/ pintar a caixa. Puro armazenamento (não lê tela, não decide).

### 1.3 Popup de perfil — tag colorida + notas (`perfil_jogador.py`)

- Servidor **stdlib** (`http.server`, sem Flask) em `127.0.0.1:8790`, popup **standalone** dark estilo
  PPPoker. Rotas: `GET /perfil?pid=` (HTML), `GET /api/perfil?pid=` (JSON), `POST /perfil` (salva).
- Página: cabeçalho (nick + id + Nº mãos + dot da cor), **grid de stats** (VPIP/PFR/Steal/Check-Raise/
  3-Bet/Fold-3Bet/C-Bet/Fold-C-Bet/AF/WTSD/W$SD — só o que o Hud fornece, **não inventa**), **seletor de
  cor** (swatches das `COLOR_PRESETS`, clicável, toggle), **campo de etiqueta livre**, **textarea de
  notas**, botão **Salvar** → `TagStore.set+save` (persistente).
- `build_profile(pid, hands, tags)` é **função pura** (testável); `found` diz se há stats.

### 1.4 Síntese do padrão de qualidade (o que portar)

1. Caixa **por-assento** sobre a mesa, ancorada ao jogador, **translúcida e ajustável**.
2. **Cor da etiqueta** na borda = leitura instantânea (LEI das cores).
3. **8 stats** legíveis + contagem de mãos; `—` quando ausente (nunca inventa).
4. **Clique → perfil**: tag colorida + etiqueta livre + **notas**, salvar persistente.
5. **Watchdog**: o overlay **some sozinho** quando a fonte para (robusto à morte abrupta).
6. **Read-only p/ o jogo**: HUD é estudo, nunca ação; falha de GUI nunca derruba o operador.

---

## 2. Estado atual do Henrique × o padrão (gap)

| Capacidade (padrão Cash) | Henrique hoje | Gap |
|---|---|---|
| Caixa **por-assento sobre a mesa** | **Faixa de status** (`status_overlay.py`): estado ARMADO/PAUSADO/OFF + última ação por mesa, janela Tk topmost `alpha=0.92`, arrastável. **Não** é por-assento. | **Falta o renderer por-assento sobre as janelas Suprema.** |
| Dados de stats por assento | `field_live.hud_from_seats/hud_from_table` monta `{seat:{stats,category,tags,confidence,_source}}` da NOSSA base (`exploit_db.json`, ~389k mãos) por ID ou por casamento de nick. | Dado **existe** — mas alimenta **o cérebro** e o **painel web** (`cockpit_panels.build_hud`), **não é desenhado** sobre a mesa. |
| Emissão por-assento p/ desenhar | `suprema_agente.py --hud_dir` emite snapshot por SALA (`emit_hud`) "p/ a HUD overlay desenhar cada mesa". | **Produtor existe, consumidor/renderer NÃO.** O `nvttracker.viz.hud_overlay` do relay **não existe** neste repo plano como renderer por-assento. |
| Leitura do HUD da sala | `table_reading/hud_reader.py` lê o HUD VIP (8 stats) por template-matching. | É **entrada** (ler stats da tela), não **saída** (desenhar nosso HUD). |
| Translucidez / tamanho ajustáveis | `status_overlay` tem `alpha` fixo (0.92); sem controle de tamanho/opacidade. | **Falta** o controle ajustável (piso legível, size, opacity). |
| Toggle no Controle | `--no-overlay` (flag de largada do agente); painel web tem `/api/hud` (display). Sem **toggle vivo** do overlay por-assento. | **Falta** o toggle visível no cockpit (ligar/desligar sem relançar). |
| Click-through (não roubar foco/clique) | `status_overlay` é janela Tk normal (recebe clique p/ arrastar). | **Falta** `WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE`. |
| Tag **colorida + nota + nick** na base | `player_tags.py`: só **`tag`+`note`** (sem `color`, sem `nickname`); `tag_colors.py` deriva cor da tag canônica (mesma LEI das 6 cores). | Base **mais pobre** que o Cash; cor é derivada, não marcada livre. |
| Popup de perfil (tag/cor/notas, salvar) | **Não existe** popup equivalente ao `perfil_jogador.py`. O cockpit tem `build_players` (lista read-only). | **Falta** a superfície de marcação/nota por jogador. |
| Escrita segura de tag | `tag_store_gate.py` (F11): escritor-único + atômico + auditoria + rollback — **porém `enabled()`=False** (gated `NVT_TAG_GATE`). | Caminho **pronto mas desligado**; a marcação viva do overlay **tem de passar por aqui** quando o Eduardo ligar. |
| Watchdog / some sozinho | `status_overlay` persiste até `stop()`. | **Falta** o watchdog (auto-hide quando a fonte para / mesa fecha / agente para). |

**Conclusão do gap:** o Henrique tem **dado** (field), **faixa de estado** (status_overlay), **painel
web** (cockpit) e **escrita segura gated** (F11) — mas **não** tem o **renderer por-assento sobre a
mesa**, **nem** a superfície de **tag colorida + notas por jogador**, **nem** os atributos de janela
(click-through/NOACTIVATE/translucidez ajustável) e **nem** o watchdog. E, por ser **janela nativa**, o
caminho do Cash (injeção de DOM) **não se aplica** — precisa de janela Win32 layered ancorada ao rect.

---

## 3. Spec de adaptação Suprema (requisitos — NÃO implementação)

Requisitos numerados (R#). Cada um é **testável**; nenhum liga nada sozinho.

### R1 — Renderer por-assento como janela Win32 layered (não DOM)
- O overlay é **uma janela own** top-most, **separada** das janelas da Suprema, desenhando **uma caixa
  por assento ocupado** da(s) mesa(s) visível(is). (Não é injeção de DOM — a Suprema é Cocos nativo.)
- **Ancoragem por rect:** posição da caixa derivada do `GetWindowRect` da janela da mesa (precedente
  `suprema_addon.py`) + layout de assentos (`table_reading/seat_layout.SEAT_ANCHORS`, já usado pelo
  `hud_reader`). Acompanha mover/redimensionar a janela.
- **Fonte de dados:** reusar `field_live.hud_from_seats/hud_from_table` (ID→stats da nossa base) e/ou os
  snapshots de `--hud_dir`/`emit_hud` já emitidos — **sem** recomputar poker, **sem** ler a tela de novo.
- **Read-only duro:** o overlay **nunca** clica, arma, decide ou envia ação (paridade com o Cash e com
  a Regra 4). É HUD de estudo.

### R2 — Piso legível (tamanho mínimo)
- Fonte/linha com **piso de legibilidade** (ex.: ≥11px, modelo `status_overlay` usa Segoe UI/Consolas
  11; Cash usa `font:11px/1.35 monospace`). O ajuste de tamanho (R3) **não pode** descer abaixo do piso.
- Conteúdo da caixa espelha o Cash: **cabeçalho** (nick + `[tag]`) + **(N mãos)** + **8 stats** em pares,
  `—` para ausente (herdar a honestidade do `hud_reader`/`field_live`: nunca inventa stat).

### R3 — Tamanho e translucidez ajustáveis
- **Translucidez** ajustável em tempo real (modelo `HudOverlay.set_opacity` + `_clamp_opacity`): **piso**
  (ex.: 0.15) p/ continuar legível, **teto** 1.0. Default translúcido (~0.80–0.90).
- **Tamanho** da caixa/fonte ajustável (escala), **respeitando o piso R2**.
- Os valores persistem entre sessões (config local; **não** toca pack vivo nem base de tags).

### R4 — Click-through / não roubar foco (WS_EX_NOACTIVATE)
- A janela do overlay **não recebe** clique nem foco: estilo estendido
  **`WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE`** (via `user32.SetWindowLong(GWL_EXSTYLE)`),
  top-most (`SetWindowPos HWND_TOPMOST`). O clique **atravessa** p/ a mesa; o foco **nunca** sai da
  Suprema (crítico: o agente/Eduardo clica na mesa por baixo do HUD).
- **Toolwindow** (`WS_EX_TOOLWINDOW`) p/ não aparecer na barra de tarefas/Alt-Tab.
- Consequência de desenho: como a janela é click-through, o **clique→perfil** (R6) **não** pode ser na
  própria caixa; ver R6 p/ a via de abertura do perfil.

### R5 — Toggle visível no Controle (cockpit)
- Um **toggle** no plano de controle (cockpit — `painel_cockpit`) liga/desliga o overlay por-assento
  **ao vivo**, sem relançar o agente (o `--no-overlay` atual é só de largada). Estado visível (on/off).
- O toggle controla **apresentação**; não arma, não muda decisão (paridade com a invariância do F9/F11).
- Opcional: sliders de **opacidade/tamanho** (R3) no mesmo painel.

### R6 — Watchdog / some sozinho
- O overlay **auto-oculta/fecha** quando a fonte **para de atualizar** (snapshot `--hud_dir` velho, agente
  PARADO, mesa fechada/trocada) — modelo do `setTimeout(...,3000)` do Cash, adaptado à janela nativa
  (ex.: timer que esconde a janela se o snapshot não é renovado em ~3s). Robusto à **morte abrupta**
  (Ctrl+Alt+D, kill), sem depender de teardown limpo. Resolve o sintoma conhecido "HUD não desabilita"
  (ref. `hud não desabilita.png` na raiz) — o análogo nativo do overlay congelado no DOM do Cash.
- **Multi-mesa:** só desenha a caixa do assento cuja janela está **visível/na frente** (análogo ao
  `isVisible` do Cash) — nunca caixa presa de mesa de fundo.

### R7 — Tag manual + notas pela via do portão F11 (GATED)
- O **clique→perfil** abre a superfície de marcação (tag colorida + etiqueta livre + **notas**), modelo
  `perfil_jogador.py` do Cash. Como a janela do overlay é **click-through** (R4), a abertura do perfil
  vem de **outra via** (não de clicar na caixa): opções (decisão futura) — atalho/hotkey do operador,
  botão no cockpit por assento, ou um painel/porta local (o cockpit já serve HTTP local). A spec **não
  fixa** a via; fixa que **não** pode quebrar o click-through.
- **A escrita atravessa o portão F11** (`tag_store_gate.TagGate` / `mark_via_gate`): escritor-único
  (mutex + lockfile), RMW sob lock, atômico (tmp+fsync+replace), auditoria append-only, rollback. Hoje
  **`enabled()`=False** (`NVT_TAG_GATE=off`) → marcar **devolve `skipped`** sem tocar a base. **Esta
  spec não liga o portão** — descreve a integração; o flip é gesto explícito do Eduardo (Regra 4) com o
  checklist do F11 verde (`docs/frentes_1612/F11_SPEC_PORTAO_TAGS_2026-12-16.md`).
- **Cor/nota na base:** a base atual do Henrique (`player_tags.py`) só tem `tag`+`note`. Para paridade
  com o Cash (cor marcada + nick) há **duas opções** (decisão do Eduardo, §5):
  (a) estender o `TagStore` com `color`/`nickname` (merge por campo, modelo Cash), ou
  (b) manter cor **derivada** da tag canônica (`tag_colors.color_for_tag`, LEI das 6 cores) e persistir
  só `tag`+`note`. A LEI das cores já é **idêntica** nos dois projetos (bote/bom/amigo/fish/maníaco/nit).
- **Leitura ≠ decisão:** marcar tag **não arma** nada (paridade F9/F11). A cor pinta a borda (R1); o
  enforce de exploit segue trilho separado e gated.

### R8 — Segurança / cercas (Regras do projeto)
- Agente nasce PAUSED/DRY; o overlay é **display**; nenhum item arma/clica/decide.
- O overlay **não** toca `suprema_state` nem o emit pré/pós-flop; só **lê** field/snapshots.
- Falha de GUI **nunca** derruba o operador (try/except, modelo `status_overlay`/`HudOverlay`).
- **Não criar duplicata** (Regra 2): o renderer por-assento é superfície **nova** → só com OK do
  Eduardo; reusa `status_overlay` (badge) e `field_live` (dado) onde der, sem um 2º caminho de estado.
- **Pack vivo intocado**; nenhuma base de tags escrita enquanto o portão F11 estiver `off`.

---

## 4. Checklist de prontidão (verde antes de implementar/ligar)

Nenhum item liga nada sozinho; a implementação é passo futuro com dono único + OK do Eduardo.

**A. Renderer por-assento (R1/R2)**
- [ ] Janela Win32 own, top-most, ancorada ao `GetWindowRect` da mesa + `SEAT_ANCHORS` (uma caixa/assento).
- [ ] Caixa espelha o Cash (cabeçalho+tag, N mãos, 8 stats, `—` p/ ausente); fonte ≥ piso legível.
- [ ] Dado de `field_live`/`emit_hud` (sem recomputar poker, sem reler tela).

**B. Ajustes (R3)**
- [ ] Opacidade ajustável em tempo real com piso (0.15) e teto (1.0); default translúcido.
- [ ] Tamanho/escala ajustável respeitando o piso R2; valores persistem (config local).

**C. Click-through (R4)**
- [ ] `WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE` (+ `TOOLWINDOW`); clique atravessa, foco
      nunca sai da Suprema (teste: clicar "através" da caixa aciona a mesa por baixo).

**D. Controle (R5)**
- [ ] Toggle vivo no cockpit liga/desliga o overlay sem relançar o agente; estado visível.

**E. Watchdog (R6)**
- [ ] Auto-oculta em ~3s quando o snapshot não renova / agente para / mesa fecha; robusto à morte abrupta.
- [ ] Só desenha assento de janela visível/na frente (multi-mesa; análogo `isVisible`).

**F. Tags/notas via F11 (R7)**
- [ ] Superfície de perfil (tag colorida + etiqueta livre + notas) aberta por via que **não** quebra o
      click-through.
- [ ] Toda escrita roteada por `tag_store_gate` (gated); com `NVT_TAG_GATE=off` → `skipped`, base intocada.
- [ ] Decisão (a)/(b) de cor/nick na base registrada (§5); LEI das cores reusada de `tag_colors`.

**G. Cercas (R8)**
- [ ] Nada arma/clica/decide; não toca `suprema_state`/emit; falha de GUI não derruba o operador.
- [ ] Sem duplicata de superfície de estado; pack vivo e base de tags intocados; OK do Eduardo registrado.

---

## 5. Pontos que ficam dependendo de decisão do Eduardo

1. **Renderer novo (Regra 2):** o overlay por-assento sobre a Suprema é **superfície nova** — autorizar a
   construção (dono único, worktree própria) é decisão do Eduardo.
2. **Cor/nick na base de tags:** opção (a) estender `player_tags.TagStore` com `color`/`nickname`
   (paridade Cash) **ou** (b) manter cor **derivada** da tag canônica (`tag_colors`). A LEI das cores já
   é idêntica nos dois projetos.
3. **Via de abertura do perfil** sem quebrar o click-through (R4/R7): hotkey do operador × botão por
   assento no cockpit × painel/porta local. A spec não fixa; o Eduardo escolhe.
4. **Flip do portão F11:** a escrita viva de tag/nota só liga com o **checklist F11 verde** +
   `NVT_TAG_GATE=on` + palavra explícita do Eduardo (Regra 4). Fora do escopo desta spec.
5. **Fonte do desenho:** consumir diretamente `field_live` no processo do agente × ler os snapshots de
   `--hud_dir` num processo separado de overlay (desacopla a GUI do agente — robustez). Decisão de
   arquitetura do passo de implementação.
6. **Persistência dos ajustes** (opacidade/tamanho): onde guardar a config local do overlay (não pode
   tocar pack vivo nem base de tags).

---

## 6. Arquivos lidos (fundação desta spec)

**Henrique (`_wt_f31`):** `status_overlay.py` (faixa de estado), `field_live.py` (field→HUD),
`cockpit_panels.py` `build_hud` (painel web), `table_reading/hud_reader.py` (leitor HUD VIP),
`player_tags.py` + `tag_store_gate.py` + `tag_colors.py` + `hud_exploit.py` (tags/LEI/exploit),
`suprema_agente.py` (wiring do overlay + `--hud_dir`/`emit_hud` + `--no-overlay`),
`suprema_addon.py` (precedente ctypes/user32 `GetWindowRect`/`SetWindowPos`),
`docs/frentes_1612/F11_SPEC_PORTAO_TAGS_2026-12-16.md` (portão de tags).

**Cash (BRASA, read-only, padrão de qualidade):** `cash/live/hud_overlay.py` (overlay por-assento,
opacidade, cor, watchdog, clique→perfil), `cash/hands/player_tags.py` (tag+cor+nota+nick, LEI das cores),
`perfil_jogador.py` (popup de perfil: stats + swatches + notas + salvar).

---

*F31 — spec de papel. Nenhum código de produção, nenhuma superfície construída, nada armado, nada
clicado, nenhuma base ou pack tocado. Portão F11 segue gated.*
