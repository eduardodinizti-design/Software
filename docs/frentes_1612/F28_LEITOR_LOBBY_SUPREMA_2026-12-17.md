# F28 — Leitor de cartões do lobby da Suprema — INVENTÁRIO + núcleo de casamento

**Data:** 2026-12-17 · **Frente:** F28 · **Branch:** `frente/f28-leitor-lobby-suprema` (base `01764f5`)
**Autoria:** Camille · **Dono:** Eduardo · **Jogador:** Henrique

> **Cerca.** Nasce **sem clicar**. Habilita o P1 (registro ao vivo). Passos (2) ligar atrás da grade e
> (3) validar em DRY **só abrem quando o leitor homologar**. O clique de registro segue gated, torneio a
> torneio, na palavra do Eduardo.

## 0. Por que a frente existe (Gaps A e B do mapeamento do P1)
- **Gap A:** `grade_reader.py` lê o lobby do **PPPoker** ("Calibrated on the Karekas lobby, client v228").
  Não há leitor dos **cartões de torneio** do lobby da **Suprema**; `window_capture_engine` só permite
  `pppoker.exe/ppclient.exe`. Na Suprema o `registrar_armado` leria zero/ruído.
- **Gap B:** casar só por nome é ambíguo (hoje ~8× "#FS Plus" na grade) e o `next()` pegava o primeiro
  (= posição). Regra do Eduardo: **nome+buy-in+horário**; **>1 candidato = aborta e reporta**.

## 1. Captura real do lobby (observação — nada clicado)
- **Como:** mesma mecânica de produção da visão Suprema (`suprema_action_vision._grab_client`:
  `suprema_click.client_rect_screen(hwnd)` + `PIL.ImageGrab.grab(bbox=...)`), via
  `suprema_operar.find_suprema_hwnd("SupremaPoker.exe")`. Script descartável, não versionado.
- **Fixtures:** `research/suprema_cocos/fixtures/lobby_1712/lobby_01..03.png` (1026×912, hwnd `0x20754`,
  client rect left=69 top=144 w=1026 h=912). Force-add (PNG ignorado pelo `.gitignore`, como as demais
  fixtures do repo).
- **Layout lido nos pixels (ground-truth p/ calibrar o OCR):** clube "Clube dos Vaqueiros ID: 41157";
  abas TODAS/MINHAS/SPIN/…/TUDO; **toggles "Em andamento" / "Disponíveis"**; grade de **cartões**. Cada
  cartão: **faixa laranja com o NOME** ("Step SPT - Foz", "Plus+SPT"), **Buy-in** + valor (1, 5),
  **GTD** + valor (50, 50k), **contagem de jogadores** (12/34, 19/37), modalidade "MTTNLH" + selos de
  série ("STEP 1", "Rio 1M").
- **Achados que mudam o projeto:** (i) o **nome do cartão difere do nome da API** ("Step SPT - Foz" ×
  grade "Step SPT Foz"; "Plus+SPT") → nome entra **normalizado** e como apoio, **buy-in+horário são as
  chaves fortes**; (ii) o screen-grab pega o que está na tela naquele retângulo — na amostra, uma **mesa
  sobrepõe** a faixa direita do lobby → o leitor exige o **lobby desobstruído** (pré-condição do passo 3).

## 2. Entregue agora — núcleo PURO de casamento (Gap B fechado, sem pixels)
`suprema_lobby_match.match_lobby_card(entry, cards)` — juiz isolado da percepção:
- casa a entrada da grade (name/buyin/time/tournament_id) com os cartões lidos;
- **buy-in** é filtro forte (bate ±0.5 quando ambos conhecem); candidato precisa de buy-in compatível
  **E** (nome compatível **OU** horário na tolerância ±20min); **horário desempata** pelo menor |Δ|;
- veredito explícito: **`matched`** (1 só) · **`ambiguous`** (>1, **NÃO clica**, devolve os candidatos) ·
  **`not_found`**. **Nunca por posição, nunca chuta.**
- **Testes:** `test_suprema_lobby_match.py` — 8 passed (inclui 8× "#FS Plus" → ambiguous; horário
  desempata; empate de horário segue ambíguo; casa só por horário quando o nome é ilegível).

## 3. Entregue agora — leitor de pixels (OCR) `suprema_lobby_reader.read_cards`
Lê os cartões do lobby (array/Imagem RGB) → lista `cards` que **alimenta `match_lobby_card` sem afrouxar**:
lê com confiança e **deixa em branco o que não leu** (nome ilegível → `''`); o juiz é quem aborta.

- **Âncora = rótulo "Buy-in"** (via `image_to_data`, **psm 6** — o único que acha o rótulo na janela
  inteira; psm 11/3/12 falham no frame grande). 1 âncora por cartão; a **mesa sobreposta não tem o
  rótulo**, então sai de graça. Por cartão, lê por **offset relativo** ao rótulo (calibrado em lobby_1712):
  - **nome** = palavras da faixa laranja acima do rótulo, na coluna do cartão (guarda à esquerda descarta o
    ícone de ficha). Lê "Step SPT Foz" e "PlustSPT" (="Plus+SPT", o "+" vira "t" — por isso nome é apoio
    **normalizado**, não chave única);
  - **buy-in** = nº abaixo do rótulo, **upscale ×4** (dígito pequeno/estilizado) → `1`, `5`. **Se o buy-in
    não parsear, o cartão NÃO entra** (não chuta a chave de dinheiro);
  - **GTD** → `50`, `50k`→`50000` (`parse_money` com k/M);
  - **contagem** "N/M" (`parse_count`): o **`field`** (depois da barra: 34, 37) é **confiável**; o
    **`registered`** vem inflado por 1 dígito do **ícone de jogador** à esquerda ("12/34"→OCR "212/34") →
    marcado `registered_trusted=False`. **Contagem é informativa, NÃO é chave de casamento** → o artefato
    não afeta a segurança.
- **Estágio IO:** sem tesseract → `read_cards` devolve `[]` (como `suprema_results`); geometria/parse são
  testáveis sobre a fixture. `_ocr` injetável.
- **Testes:** `test_suprema_lobby_reader.py` — 9 (parsers puros + leitura real da fixture, *skip* sem
  tesseract/PIL, cruzada com o ground-truth: acha os 2 cartões, campos conferem, **a saída alimenta o juiz
  → matched**, e **2 cartões iguais sem horário → o juiz aborta `ambiguous`**). Total F28: **17 passed**.

### Limite honesto (por que ainda NÃO é homologação)
Calibrado numa **amostra parcial**: 1ª fileira, **2 cartões**, aba "Em andamento", **mesa sobrepondo** a
faixa direita, e a **face do cartão não mostra o horário de início**. Para homologar o leitor em produção
falta um **frame do lobby desobstruído** com a **grade cheia** (aba "Disponíveis", várias fileiras) — e
confirmar de onde sai o **horário** (se não houver na face, casa por **nome+buy-in**; empate sem desempate
= `ambiguous`, aborta). O Eduardo precisa rolar/trocar a aba (eu não clico/injeto).

## 4. Próximo sub-passo (gated — na palavra do Eduardo)
(2) ligar o leitor atrás da seleção da grade, **register-only** (acha o alvo, **para antes do clique
final**, reporta "alvo encontrado, aguardando palavra"); (3) validar o casamento em **DRY** num torneio
aberto. **Nada disso clica** até a palavra do Eduardo, torneio a torneio.
