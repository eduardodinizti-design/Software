# F14 — READS VIVOS · Passo 2 (base Suprema-only + fiação + prova DRY)

**Data:** 2026-12-16 · **Branch:** `frente/f14-reads-vivos` · **Dono:** Camille (F14)
**Autorização:** Eduardo (relaiada). **NADA ARMA aqui** — o flip do flag que alimenta decisão é palavra do Eduardo, **depois** da homologação desta prova. Cerca: caminho de clique intocado; nenhuma flag virada; base cash PPPoker intocada; **sem** consumo de tags/stats no pré-flop (frente seguinte).

---

## 1. Base de vilões SUPREMA-ONLY (chaveada por uid Suprema)

**Builder (committed):** `suprema_field_build.py` — replay OFFLINE de `logs/suprema_raw/*.jsonl` pelo pipeline **já validado** (`SupremaHandBuilder` → `HandAccumulator` → `hand_history_emit` → texto Hand2Note), extração dos 8 stats por `field_stats.build_field`, saída `logs/suprema_field_db.json` chaveada pelo **uid Suprema**.

**Populações NÃO se misturam:** o builder **não lê nem toca** `exploit_db.json` (cash PPPoker). Fundamento (achado do Passo 1): os id-spaces Suprema×cash se sobrepõem numericamente → casar o uid Suprema contra a cash = ler população errada. Base nova, arquivo separado, proveniência `_source:'suprema_field'`, `_population:'suprema'`.

**Build sobre o corpus real:**
```
linhas lidas .......... 134.551
mesas (roomID) ........ 262
maos reconstruidas .... 2.935   (de 3.072 mãos distintas; ~137 sem gamestart/gameover limpo — gap honesto)
jogadores (uid) ....... 1.195
gravados (>=1 mao) .... 1.195
  destes, >=30 maos ... 205     (úteis na LEITURA; gate MIN_HANDS=30 de field_live)
  destes, >=100 maos .. 8
  categorias (>=30) ... {fish: 109, reg: 69, nit: 27}
```
A população MTT play-money é **fish-heavy** (109 fish / 69 reg / 27 nit) — ao contrário da base cash (reg-heavy), confirmando que misturar as duas distorceria o read. Schema por entry consumível por `field_live.hud_from_seats` (rec['stats'] de 8 chaves + rec['hands'] + category/tags).

**Prova de que a cash ficou intocada:** `exploit_db.json` mantém mtime **Nov 18 02:01** (inalterado) após todo o Passo 2. O builder nunca abre esse arquivo.

---

## 2. Fiação (arquivo:linha — política base inalterada, clique intocado)

### 2.1 `villain_stats_shadow.py` (minha camada de reads)
- Constantes de população: `CASH_DB='exploit_db.json'`, `SUPREMA_DB='suprema_field_db.json'`.
- `load_db(path=None, *, filename=CASH_DB)` — cache **multi-slot por caminho** (`_DB_CACHE` = {path: {db, mtime}}); `filename` escolhe a população. **Default = CASH_DB → caminho protobuf/cash byte-a-byte inalterado.** DB ausente/inválida → `{}` → hud vazio → profile vazio → comportamento de hoje.

### 2.2 `suprema_state.py` (caller Suprema — seleção de FONTE, não de política)
- Pós-flop (linha ~797): `load_db(filename=villain_stats_shadow.SUPREMA_DB)` — a Suprema lê a base da **sua** população.
- Pré-flop (linha ~834): idem, e **só quando `NVT_VILLAIN_STATS=='armed'`** injeta `state['hud']`; shadow/off não injetam nada.

**Nenhuma mudança de política base:** ranges, sizes, roteamento e o caminho de clique (`suprema_act`/`suprema_click`) **não foram tocados** — `git show --stat` prova (só os 2 módulos de reads + builder + testes + doc). O read só faz o `profile` CHEGAR; os únicos canais de efeito são os carve-outs que **já existem** (`bluffcatch_delta` ±0.07 pós-flop, `shove_calloff_delta` ±0.06 call-off), acionados ao passar `villain_stats` à MESMA `advise_postflop`/`advise_call_off`.

### 2.3 Fallback inegociável (preservado por construção)
- SHADOW (default)/OFF: `villain_stats_shadow.apply` devolve `advise_fn(None)` → decisão viva **idêntica ao legado**, qualquer base.
- Pré-flop: sem `state['hud']` fora de armed → idêntico ao legado.
- `profile` vazio (uid fora da base / `hands<30` / confidence≠high / multiway sem agressor) → `ex_delta=0.0` → equity exigida idêntica.
- Base Suprema ausente → `load_db` → `{}` → fallback. **O flip (armed) é flag = Eduardo.**

---

## 3. Instrumentação de chegada (minha camada, FORA da superfície do F12)

Adicionada em `villain_stats_shadow` (log **próprio** `logs/shadow/villain_stats_shadow.jsonl`, record `kind='coverage'`): campos **`profile_nonempty`** e **`profile_category`** = o perfil que ALIMENTARIA a decisão (category != unknown). **Regra 9 respeitada:** NÃO toquei `shadow_mode.make_record` nem `_emit_shadow` de `suprema_agente`/`operar_mesa` (superfície do F12). Nenhum conflito de escopo disparou.

---

## 4. Prova DRY A/B + fallback re-provado (padrão F9/F12)

Script reprodutível (offline, read-only, não wired, committed): `suprema_reads_ab_proof.py` — replay do corpus → `SupremaTable` (mesmo modelo single-table do `run_live`) → em cada decisão pós-flop do hero roda `advise_postflop`+`enforce` **sem read** (`villain_stats=None`, comportamento de hoje) × **com read** (vstats da base Suprema), pela MESMA seleção viva (`field_live.hud_from_seats` + `pick_villain_seat` + `_stats_of`).

```
decisoes pos-flop ....... 1.688
profile CHEGOU (arrival)  261   (15,46% das decisoes; categorias {fish:129, reg:113, nit:19})
FALLBACK byte-a-byte .... 1.688/1.688 identicas (100,00%)
DECISOES QUE MUDAM ...... 6 de 261 com arrival (2,30%)
```

**Chegada real = 15,46%** com a base Suprema (contra ~0% efetivo hoje no default, e contra os 11% AMBÍGUOS da base cash medidos no Passo 1 — agora população certa).

**Diff enumerado (TODA mudança, de→para — 6/6):**
| mão | rua | hero | board | pos | toCall | vilão | cat | canal | SEM read → COM read |
|---|---|---|---|---|---|---|---|---|---|
| 25 | FLOP | 4c7s | 9cAhKh | HJ | 0.0 | seat1 | reg | exploit | check → bet 1/3 (6.4bb) |
| 25 | FLOP | 4c7s | 9cAhKh | HJ | 0.0 | seat1 | reg | exploit | check → bet 1/3 (2.4bb) |
| 25 | TURN | 4c7s | 9cAhKhQs | HJ | 0.0 | seat1 | reg | exploit | check → bet 1/3 (11.2bb) |
| 24 | TURN | Qs6c | 7d2d9sTd | SB | 0.0 | seat2 | fish | exploit | check → bet 1/3 (0.9bb) |
| 56 | TURN | QdKc | TdJd9dAd | BB | 0.0 | seat2 | fish | exploit | bet 1/2 (4.5bb) → bet 2/3 (6.0bb) |
| 56 | RIVER | QdKc | TdJd9dAdKd | BB | 0.0 | seat2 | fish | exploit | bet 1/2 (3.3bb) → bet 2/3 (6.0bb)→4.4bb |

- Todas as 6 são mudanças de **linha de aposta do hero** (toCall=0), atribuíveis **exclusivamente** ao input `villain_stats` (único argumento que difere) — carve-outs de exploit que **já existiam**. Nenhuma troca de range/size fora do slider; nenhuma política base mexida.
- **Nenhuma** virada fold→call de bluff-catch (to_call>0) apareceu: com a cobertura/magnitude atuais, o read CHEGA mas raramente cruza o limiar de over-fold. Finding honesto e alinhado ao F10 (o OF-1 precisa do read + de amostra; o read agora chega, a amostra ainda é fina — só 8 vilões >100 mãos).

**Fallback re-provado:** 1.688/1.688 decisões byte-a-byte idênticas entre `advise_fn(None)` e o caminho de profile vazio; testes `test_f14_reads_wiring.py` reprovam o invariante em shadow com base populada.

---

## 5. Testes / compile

- `test_f14_reads_wiring.py` (novo, 5 testes, importa os módulos DESTA worktree): roteamento por população + cache por caminho, populações não se misturam, fallback byte-a-byte em shadow com base populada, instrumentação de chegada no log próprio. **5/5 verde.**
- `test_villain_stats_shadow.py`, `test_field_live.py`, `test_hud_exploit.py`, `test_suprema_hand_builder.py`: 47/47. Suítes de decisão (`test_table_advisor/suprema_state/hand_accumulator/preflop_advisor/postflop_advisor/postflop_bluffcatch_gate`): 230/230. `py_compile` OK nos 3 módulos tocados.
  - Nota: as suítes existentes fixam `sys.path` em `_repo_software` (raiz), então validam o baseline da raiz; minhas edições de worktree são provadas por (a) `test_f14_reads_wiring.py` (importa a worktree) e (b) o A/B offline ponta a ponta sobre o corpus real usando os módulos da worktree.

---

## 6. O que fica para o Eduardo / Camille

1. **Homologação desta prova** (Camille) → depois, **flip do flag** `NVT_VILLAIN_STATS=armed` é palavra do Eduardo (nada arma por mim).
2. Em armed, a Suprema passa a alimentar decisão com a base Suprema (15,46% de chegada hoje; cresce com o grind — a base re-builda offline pelo `suprema_field_build.py`).
3. Cobertura limitada por amostra (8 vilões >100 mãos). Para o OF-1 morder de fato (fold→call), a base precisa engordar e/ou o gate de textura do F10 entrar — fora do escopo desta frente.
4. Pré-flop (consumo de tags/stats) segue frente seguinte, intocado aqui.
