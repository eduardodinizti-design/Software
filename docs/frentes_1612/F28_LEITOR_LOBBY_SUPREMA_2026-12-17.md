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

## 3. Próximo sub-passo (gated — precisa de homologação)
Construir o **leitor de pixels** (OCR dos cartões sobre as fixtures): detectar os cartões (faixa laranja +
badge de buy-in), ler **nome, buy-in, GTD, contagem e, se der, horário/estado** (toggle "Em andamento" ×
"Disponíveis"), devolvendo a lista `cards` que alimenta `match_lobby_card`. É iterativo e precisa de mais
frames (lobby desobstruído, aba "Disponíveis"). **Quando o leitor homologar**, abrem (2) ligar atrás da
grade (register-only, para antes do clique final, reporta "alvo encontrado, aguardando palavra") e (3)
validar o casamento em DRY num torneio aberto. **Nada disso clica** até a palavra do Eduardo.
