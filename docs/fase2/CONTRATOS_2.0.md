# ETAPA 2.0 — Inventário, Proveniência e Contratos (Fundamentos 2.0)

**Data:** 2026-12-05 · **Escopo:** documental/design. **Não** inicia captura automatizada; **não** conecta perfis ao caminho de decisão; **não** altera gates da Fase 1. Projeto sujeito a diff-audit.

---

## 1. Inventário das fontes de dados e módulos (item 1)

### Camada de CAPTURA (produz eventos brutos)
| Plataforma | Canal | Módulo(s) | Estado |
|---|---|---|---|
| Suprema | SSL_read (hook de rede) | `suprema_net.py`, `suprema_hand_builder.py`, `suprema_state.py` | VIVO (hook funciona) |
| PPPoker | il2cpp (Frida, read-only) | `research/ppp_il2cpp/emitir_seats.js`, `…/capturar_maos.js`, `protobuf_state.py` | VIVO (injeção read-only) |
| X-Poker | WSARecv (socket do exe) | `capturar_xpoker_net.py`, `xpoker_state.py` | LEITOR FUNCIONAL; lacuna = assento do hero |
| (todas) | OCR do feltro | `table_reading/`, `ocr_runtime.py` | fallback/estado ao vivo |

### Camada de ARMAZENAMENTO
| Função | Módulo | Formato |
|---|---|---|
| Gravação de mãos | `hand_recorder.py`, `hand_accumulator.py`, `hand_text_sink.py` | H2N / JSONL em `logs/hands/` |
| Estado decodificado compartilhado | `protobuf_state.py` | em memória → sinks |

### Camada de PERFILAMENTO (consome mãos; **não** liga à decisão na 2.0)
| Função | Módulo | Saída |
|---|---|---|
| Construção do field DB | `field_exploit.py` (`build_field`) | `logs/exploit_db.json` |
| Stats sombra do vilão | `villain_stats_shadow.py` | shadow (não executa) |
| Field ao vivo | `field_live.py` | leitura ao vivo |
| Tags | (tags no exploit_db; tag manual = autoridade) | `tags[]` por jogador |

### Dados (fonte da verdade) e descoberta
- Ranges (pasta-pai, **fora do git**): `nvt-ranges-validados.json` (48,5 MB), `-deep`, `-icm-deep`, `-pko-deep`, `-eduardo`.
- `logs/exploit_db.json` (4,1 MB, **fora do git**).
- `strategy_data/` (packs solver/preflop_trees/hrc — **no git**).
- Descoberta: `app_paths.find_data(nome, subdirs=('', 'data', 'ranges', 'logs'))` + pasta irmã + CWD.

---

## 2. Auditoria de proveniência do `exploit_db.json` (item 2)

- **Natureza:** artefato **derivado** (não é fonte primária). Dicionário com **2658 entradas**, chave = id de jogador da plataforma.
- **Origem:** `field_exploit.build_field()` lê histórico de mãos capturado e agrega por jogador. Escrita via `json.dump(..., ensure_ascii=False, indent=1)` (`field_exploit.py:91`).
- **Conteúdo por entrada:** `category` (reg/fish/…), `hands` (nº de mãos observadas, ex. 4494), `stats` {vpip, pfr, threebet, cbet, foldcbet, fold3bet, af, steal}, `preflop[]`/`postflop[]` (notas de exploração), `tags[]` (ex. `cbet_light`), `summary`, flags `aggressive`/`passive`, `bluffcatch_delta`.
- **Qualidade/integridade:** há **artefatos de codificação** (`�`) em `summary`/notas, originados de leitura com `errors='replace'` (`field_exploit.py:81`). Não corrompe números; afeta texto. ⚠️ Corrigir na reconstrução (ler como UTF-8 estrito ou registrar bytes).
- **Sensibilidade (relevante p/ retenção e termos):** contém **identificadores e perfis comportamentais de terceiros** (outros jogadores). É o principal ativo de dados pessoais do projeto → governado pela política de retenção (§4) e pela revisão de termos (relatório, pendência de parecer).
- **Versionamento/backup:** `.gitignore` exclui `logs/` → **não versionado**; preservado nas duas cópias de backup da Etapa 0 (`data/logs/exploit_db.json`).

---

## 3. Contratos entre captura → armazenamento → perfilamento (item 4)

**Princípio-mestre (inegociável na 2.0):** o perfilamento é um **ramo-sombra**. Nenhum contrato abaixo expõe saída ao `preflop_advisor`/`postflop_advisor`/`commit_authority`. Ligar perfil à decisão é fora de escopo até autorização específica.

### C1 — Captura → Armazenamento
- **Produz:** eventos no envelope `EVENTOS_V1.schema.json`.
- **Garantias:** idempotência por `event_id`; ordem por `hand_ref.seq`; `integrity.complete=false` quando a leitura é ambígua (**nunca adivinhar** — herda a lei do observador passivo). Captura é **read-only** (sem input de jogo).
- **Proíbe:** gravar `actor.player_id_raw` fora da zona bruta de curta retenção.

### C2 — Armazenamento → Perfilamento
- **Produz:** mãos normalizadas agregáveis por `actor.player_ref` (pseudônimo).
- **Garantias:** perfilamento lê **apenas** `player_ref` (hash), nunca o id cru; `hands` mínimo por amostra antes de emitir tag; tag **manual = autoridade** sobre tag automática.
- **Proíbe:** efeito colateral no estado de decisão; qualquer retorno ao executor.

### C3 — Perfilamento → (consumidores sombra)
- **Produz:** `exploit_db`-like (stats + tags) **somente para leitura/relatório**.
- **Garantias:** marca `shadow=true`; auditável por `source.module`/`capture_build`.
- **Gate:** promover sombra→decisão exige diff-audit + autorização expressa (itens 2/3-A do híbrido já sob esse regime; 3-B não autorizado).

### Baseline de latência (item 8) — **DIFERIDO**
Sem medição ao vivo agora (exigiria captura rodando, ainda não autorizada). Método a aplicar quando houver condição segura: cronometrar `captura→envelope` e `envelope→persistência` por evento, p50/p95, por plataforma, em sessão autorizada. Registrar no relatório único.
