# SPEC — FRENTE O-2 — Reentrada: defaults divergentes, parâmetro morto, fase ausente

- **Data:** 2026-12-06
- **Worktree:** `C:/NVT_NEXT/wt-op-o2`
- **Branch:** `next/op-reentrada`
- **Base:** `5c43d7a` (`5c43d7ab1645f1efda1e64f26705d1401b7e158b`)
- **Padrão da casa:** **SÓ DOCS**. Este commit entrega SPEC + `.patch` + prova de grep + nota.
  O patch **NÃO foi aplicado** à produção (árvore byte-idêntica a `5c43d7a` fora os docs).
  Implementação é ordem SEPARADA.
- **Regra respeitada:** nenhum valor/limiar/proxy inventado. Nada afirmado como "runtime" por
  leitura de código — o que é inferência estática está marcado como tal.

---

## Mapa dos achados (dois parâmetros, dois arquivos, duas classes distintas)

Há DOIS `rebuy_pko_only` e DOIS `rebuy_trigger_bb` no repo, em classes diferentes. Não confundir:

| Símbolo | Arquivo:linha | Classe | Default `5c43d7a` | Consumido? |
|---|---|---|---|---|
| `rebuy_pko_only` | `reentry_policy.py:53` | `ReentryConfig` (núcleo de decisão) | **False** | SIM (`:139`) → **alvo N1** |
| `rebuy_pko_only` | `session_config.py:34` | `SessionConfig` (seleção/grade) | True | SIM (`:124`) — não mexer |
| `rebuy_trigger_bb` | `reentry_policy.py:52` | `ReentryConfig` | 40.0 | SIM (`:154,156`) — não mexer |
| `rebuy_trigger_bb` | `session_config.py:35` | `SessionConfig` | 40 | **NÃO (morto)** → **alvo N2** |

---

## N1 — Alinhar `ReentryConfig.rebuy_pko_only` default `False` → `True`

### Problema
`ReentryConfig.rebuy_pko_only` nasce **False** (`reentry_policy.py:53`), mas o agente que usa o
núcleo em produção SEMPRE passa o valor explícito, e esse valor é **True**:

- `suprema_agente.py:539` — `ap.add_argument("--rebuy-pko-only", dest="rebuy_pko_only", action="store_true", default=True, ...)`
- `suprema_agente.py:543` — `--no-rebuy-pko-only` → `store_false` (desliga sob demanda).
- `suprema_agente.py:974-977` — `ReentryConfig(addon_enabled=..., rebuy_trigger_bb=..., rebuy_pko_only=args.rebuy_pko_only)`.

Ou seja: o **valor efetivo** no wiring real é `True`. O default `False` só afeta quem instancia o
**núcleo isolado** (`ReentryConfig()` sem argumentos) — testes, scripts ad-hoc, futuros callers —
e portanto é uma **armadilha**: o default diverge do comportamento efetivo de produção.

### Desenho da correção
Mudar o default do campo para `True`, alinhando o núcleo isolado ao valor que o agente já passa.

- **Mudança no wiring real de produção = ZERO.** O agente continua passando `rebuy_pko_only=True`
  explícito; a linha `974-977` não muda; `--no-rebuy-pko-only` continua desligando. A produção
  (`Cash.exe`/agente Suprema) permanece **byte-idêntica** em comportamento — só o default do
  dataclass para instanciação isolada muda.
- Comentário/docstring (`reentry_policy.py:14-19` e `:53`) atualizados para refletir o novo default
  e o porquê (alinhado ao valor efetivo do agente), para não deixar documentação contraditória.

### Garantia de segurança do gate (não barra por falta de dado)
O gate `rebuy_pko_only` (`reentry_policy.py:139`) é:
```python
if cfg.rebuy_pko_only and fmt and str(fmt).lower() != "pko":
    return False, "rebuy_pko_only: formato=%s != pko -> NÃO recompra" % fmt
```
`fmt` vem de `estado["mtt"]["format"]` ou `estado["format"]`. Quando `fmt` é **None** (desconhecido),
a guarda **NÃO** barra (curto-circuito em `fmt` falsy). Logo, flipar o default **não introduz
bloqueio por ausência de dado** — fiel à LEI "Henrique nunca abstém por falta de dado".
No agente (`suprema_agente.py:965`) `format` é SEMPRE preenchido (`"pko"` ou `"freezeout"`,
detectado pelo nome do torneio), então o gate opera com `fmt` conhecido em produção — e já operava,
porque o agente já passava `rebuy_pko_only=True`.

---

## N2 — REMOVER `SessionConfig.rebuy_trigger_bb` (parâmetro morto)

### Problema
`SessionConfig.rebuy_trigger_bb: int = 40` (`session_config.py:35`) **não tem nenhum consumidor** no
repo além da própria definição. O gatilho de stack de recompra de verdade mora no núcleo
(`ReentryConfig.rebuy_trigger_bb`, usado em `reentry_policy.py:154,156` e alimentado por
`suprema_agente.py` via `args.rebuy_trigger_bb`). O campo em `SessionConfig` é resíduo.

### Prova de grep (arquivo anexo: `GREP_N2_rebuy_trigger_bb_2026-12-06.txt`)

`git grep -n "rebuy_trigger_bb"` (só rastreados) retorna 11 ocorrências em 4 arquivos:

```
reentry_policy.py:11,15,52,154,156   -> ReentryConfig (classe DIFERENTE) — USADO. Não é o alvo.
session_config.py:35                 -> SessionConfig: A DEFINIÇÃO. Único hit de SessionConfig.
suprema_agente.py:537,976,988        -> args.rebuy_trigger_bb (argparse Namespace) -> alimenta ReentryConfig.
test_reentry_policy.py:66,72         -> ReentryConfig(rebuy_trigger_bb=40). Testa ReentryConfig, não SessionConfig.
```

`git grep -n "\.rebuy_trigger_bb"` (acesso a atributo, qualquer instância):
```
reentry_policy.py:154,156  -> cfg.rebuy_trigger_bb  (cfg é ReentryConfig)
suprema_agente.py:976,988  -> args.rebuy_trigger_bb (args é o Namespace do argparse)
```
**Zero** leituras de `.rebuy_trigger_bb` sobre uma instância de `SessionConfig`.

Sítios de construção de `SessionConfig` (nenhum passa `rebuy_trigger_bb`):
- `plugar_lobby.py:85`, `registrar_armado.py:292`, `registrar_supervisionado.py:48` — chamadas por
  kwargs explícitos, sem o campo.
- `test_lobby_runner.py:32`, `test_registration.py:33`, `test_session_config.py:17` — `SessionConfig(**base)`;
  a string `rebuy_trigger_bb` **não** aparece em nenhum desses arquivos (prova pelo grep acima), logo
  nenhum `base` contém a chave.
- `SessionConfig.from_dict` (`session_config.py:38-41`) filtra por `cls.__dataclass_fields__`, então
  um dict legado com `rebuy_trigger_bb` passa a ser **ignorado silenciosamente** após a remoção (não
  levanta erro). Como nenhum caller passa essa chave, é inócuo.

> **Nota sobre `build_tmp/`:** os 11 arquivos rastreados em `build_tmp/NVTBot/*.toc` referenciam o
> **nome do módulo** `session_config` (artefato do PyInstaller), mas **não** contêm a string
> `rebuy_trigger_bb` (o `git grep` acima não retorna nenhum hit em `build_tmp/`). Não são
> consumidores Python; são cache de build apontando para o path Stable antigo.

### Veredito N2
A remoção **não toca nenhum leitor não mapeado** → **PROSSEGUIR** (não é caso de PARAR). O campo é
comprovadamente morto.

---

## N3 — SPEC APENAS (sem diff): a `phase` ausente no `state_fn`

### A cadeia da fase (o gate existe e é consumido corretamente; falta só a FONTE)
1. **Núcleo** `reentry_policy._policy_rebuy` (`:162-164`) barra fases tardias:
   ```python
   phase = mtt.get("phase")
   if phase and phase in cfg.rebuy_block_phases:
       return False, "fase=%s (tarde / sem recompra) -> NÃO recompra" % phase
   ```
   `cfg.rebuy_block_phases = _LATE_PHASES_DEFAULT = ("bubble","itm","final_table","ft_short","heads_up","winner")`.
2. **Watcher** `reentry_watcher.build_suprema_estado` (`:47`) JÁ monta
   `estado["mtt"] = {"phase": extra.get("phase"), "format": extra.get("format")}` — ou seja, o
   watcher já consome `phase` do `state_fn`.
3. **Fonte** `suprema_agente._reentry_state_fn` (`:944-968`) monta `out` com `stack_bb`,
   `tournament_id`, `format`, `rebuy_stack_bb` — e **nunca** inclui `"phase"`.

**Consequência (inferência estática):** `extra.get("phase")` é sempre `None` → `mtt["phase"]` é
sempre `None` → o gate de fases tardias **nunca dispara**. O comentário do próprio agente
(`suprema_agente.py:936`) admite: *"fase/formato ainda não expostos no stream -> None (gate não barra)"*.
O gate está, portanto, **DORMENTE POR OMISSÃO** — não por decisão de design. Ele *parece* ativo
(lista default de fases presente) sem estar.

### Investigação: existe CAMPO REAL que dê a fase?

**SIM.** Os campos crus para derivar a fase JÁ chegam no estado da Suprema:

- `suprema_state.py:263-273` mapeia o `game_info` cru para `table.mtt`:
  - `game_info.playerCount`       → `mtt['players_left']`  (vivos no torneio)
  - `game_info.mttprizecount`     → `mtt['places_paid']`   (lugares pagos / ITM)
  - `game_info.avgStack`          → `mtt['avg_stack']`
  - `game_info.totalPlayerCount`  → `mtt['players_total']`
- Esses MESMOS campos já são consumidos em produção por `suprema_icm_stage.decide_for_table`
  (`suprema_icm_stage.py:213-232`), que roda hoje no caminho de decisão da Suprema (auto-stage ICM).
  Logo, a fonte não é hipotética: é a mesma de uma feature já embarcada.
- `_reentry_state_fn` JÁ lê `t.mtt` no mesmo laço (`suprema_agente.py:961`, para `starting_stack`),
  então tem acesso direto a `players_left`/`places_paid` sem nova plumbing.

**O vocabulário bate exatamente.** `mtt_rank.MttRankInfo.phase` (`mtt_rank.py:110-131`) produz
precisamente os rótulos de `_LATE_PHASES_DEFAULT`:
`early, near_money, bubble, itm, final_table, ft_short, heads_up, winner, unknown`. O comentário
em `reentry_policy.py:39` ("Nomes espelham `mtt_rank.PHASE_*`") confirma que `mtt_rank` é a fonte
PRETENDIDA. `mtt_rank` é um dataclass **puro** (sem I/O PPPoker, apesar da docstring citar a captura
IL2CPP) com campos agnósticos (`alive_player_num`, `itm_player_num`) — reutilizá-lo na Suprema é
legítimo, **não** é proxy inventado.

> Atenção (vocabulário): `suprema_icm_stage.classify_stage` devolve `mid/pre_itm/bubble/ft` —
> vocabulário que **NÃO** bate com `_LATE_PHASES_DEFAULT` (ex.: `ft` ≠ `final_table`). Portanto a
> fonte de `phase` para o gate deve ser `mtt_rank`, **não** `suprema_icm_stage`. Usá-los
> intercambiavelmente seria introduzir um proxy silencioso — proibido.

### Proposta de fiação (SPEC, SEM diff ainda)

Em `_reentry_state_fn` (`suprema_agente.py`), derivar `phase` da MESMA `t.mtt` já lida e devolvê-la
em `out["phase"]`. O watcher (`:47`) e o núcleo já a consomem — **nenhuma mudança** em
`reentry_watcher.py` nem em `reentry_policy.py`.

Esboço (ilustrativo; o diff real virá em ordem separada):
```python
import mtt_rank
# ... dentro do laço, para a mesa candidata (a de MENOR stack = a do rebuy):
m = getattr(t, "mtt", {}) or {}
pl = m.get("players_left"); pp = m.get("places_paid")
if pl is not None and pp is not None:
    cand_phase = mtt_rank.MttRankInfo.from_fields(
        alive_player_num=pl, itm_player_num=pp).phase      # ft_size default 9
# ... out["phase"] = cand_phase  (só quando pl/pp presentes; senão NÃO define -> None -> não barra)
```

Pontos de design a ratificar na ordem de implementação (NÃO decididos aqui — sem inventar):
1. **De qual mesa tirar a fase.** O `state_fn` varre `order.live_rooms()` e escolhe o MENOR
   `stack_bb` (o candidato ao rebuy). A `phase` deve vir da MESMA mesa que produziu esse mínimo
   (hoje o laço guarda `start_ss/cur_bb` da ÚLTIMA sala iterada, não necessariamente a do mínimo —
   mesma imprecisão existente a corrigir no diff).
2. **Fail-open explícito.** Quando `players_left`/`places_paid` ausentes no `game_info`, **não**
   definir `phase` (deixar None) → gate não barra. Jamais inventar fase por falta de dado.
3. **`ft_size`.** `mtt_rank` usa 9 por default; se a Suprema expuser tamanho de mesa real, passar;
   senão manter 9 (documentar como suposição, não como medição).

### Caveat de runtime (não afirmar por código)
A conclusão "os campos chegam" é por **leitura de código**: `suprema_state.py:263-273` só preenche
`mtt['players_left']/['places_paid']` **se** o `game_info` daquele tick trouxer
`playerCount`/`mttprizecount`. Que um `game_info` real de MTT na Suprema de fato carregue essas
chaves deve ser **confirmado por captura ao vivo** (dump de `game_info`) ANTES de implementar e
armar. O comentário de calibração em `suprema_icm_stage.py:64` ("casa com 28/25=3 real") indica que
o par vivos/pagos JÁ foi observado em captura real no ecossistema, mas isso é evidência de contexto,
não prova para a Suprema deste torneio específico.

### Veredito N3
**CAMPO REAL EXISTE** (`table.mtt['players_left']` + `['places_paid']`, de `game_info`, já populados
e já consumidos por `suprema_icm_stage`). O gate NÃO precisa sair do núcleo nem ser marcado DORMANT:
ele está dormente apenas porque o `state_fn` omite `phase`. **Proposta = fiar** a `phase` via
`mtt_rank` (puro, vocabulário idêntico), fail-open, após confirmação de captura ao vivo dos campos.
Nenhum proxy inventado.

---

## Plano de testes (para a ordem de IMPLEMENTAÇÃO de N1/N2 — listado, não executado além do abaixo)

### N1 (`ReentryConfig.rebuy_pko_only` default True)
- **Novo:** `assert ReentryConfig().rebuy_pko_only is True` (novo default).
- **Regressão (já verificada, ver abaixo):** a suíte `test_reentry_policy.py` passa inalterada —
  nenhum teste de rebuy com config DEFAULT fornece `format`, então o gate pko (que só barra com
  `fmt` conhecido e != pko) não dispara; os testes que exercitam o gate pko já passam
  `rebuy_pko_only=True` explícito (`:98,105,113`).
- **Produção:** confirmar que `suprema_agente.py:974-977` segue passando `rebuy_pko_only` explícito
  (byte-idêntico) — i.e., o flip não altera o wiring real.

### N2 (remoção de `SessionConfig.rebuy_trigger_bb`)
- **Regressão:** `test_session_config.py`, `test_lobby_runner.py`, `test_registration.py` passam
  (nenhum referencia o campo).
- **from_dict:** `SessionConfig.from_dict({"rebuy_trigger_bb": 99})` não levanta e ignora a chave
  (campo inexistente é filtrado) — opcional, documenta a tolerância a dict legado.

### Evidência de verificação JÁ RODADA nesta SPEC (com o patch aplicado a cópia temporária, depois revertido)
- `py_compile` (cópia temp, pós-patch): **OK** para `reentry_policy.py` e `session_config.py`.
- `git apply --check` (plain): **OK**; `git apply --cached --check`: **OK**; `--3way`: aplica limpo.
- `python -m pytest test_reentry_policy.py test_session_config.py -q` com o patch aplicado:
  **45 passed**. Árvore revertida e limpa (`git status` vazio, HEAD `5c43d7a`).

---

## Nota de resolução

- **N1:** DIFF pronto (default `False`→`True` + docstring/comentário coerentes). Risco de produção:
  nulo (agente já passa explícito True). Benefício: elimina a divergência default-vs-efetivo para o
  núcleo isolado.
- **N2:** DIFF pronto (remove 1 linha). Prova de grep anexa. **Nenhum leitor não mapeado tocado →
  não houve PARADA.** Campo morto removido com segurança.
- **N3:** SEM diff (conforme ordem). Veredito: **campo real existe**; gate está dormente por omissão
  do `state_fn`; proposta de fiação via `mtt_rank` (puro, vocabulário idêntico), fail-open,
  condicionada a captura ao vivo confirmando `playerCount`/`mttprizecount` no `game_info`.
- **Entregáveis:** este `.md`, `DIFF_OP_O2_REENTRADA_2026-12-06.patch` (N1+N2, byte-exato vs
  `5c43d7a`, NÃO aplicado), `GREP_N2_rebuy_trigger_bb_2026-12-06.txt`.
- **Stable intocável. Sem merge.**
