# F11 — SPEC DO PORTÃO DE TAGS (SÓ PAPEL) · 2026-12-16

**Frente:** F11 (branch `frente/f11-portao-tags`) · **Escopo:** PAPEL apenas — nenhum código, nenhuma
escrita real construída. Este documento desenha COMO a tag marcada no cockpit gravaria na base do
agente (`player_tags.json` / `exploit_db.json`) **com segurança**, e entrega a checklist do portão
para a palavra futura do Eduardo.

> **Cerca (Regra 6/9):** a escrita real de tag ao vivo **não está ligada** e este passo **não a liga**.
> Nada aqui arma, nada clica, nada reescreve base. O enforce da escrita é um passo futuro, separado,
> que só ocorre com portão verde + OK explícito do Eduardo.

---

## 0. Estado atual (o que já existe, lido do código) — fundação da spec

Mapa das duas bases e de quem escreve hoje:

| Base | Chave | Conteúdo | Quem ESCREVE hoje | Como escreve |
|---|---|---|---|---|
| `logs/player_tags.json` | **uid** (string) | tag MANUAL por jogador (`{tag, note, source, updated}`) | `player_tags.TagStore.save()` — chamado por `tag_live` (CLI/marcação) | `open(p,'w')` + `json.dump` direto (**NÃO atômico**, sem lock, sem auditoria, sem rollback) |
| `logs/exploit_db.json` | **id numérico** | stats + `category` + `tags` DERIVADOS das HHs (~389k mãos) | `field_exploit._main()` — build OFFLINE em lote | reconstrói do zero + `json.dump` direto (**NÃO atômico**) |

Fatos que governam o desenho:

1. **São bases de natureza diferente.** `player_tags.json` é a **autoridade manual** (uid → etiqueta que
   o Eduardo marca). `exploit_db.json` é **conhecimento derivado/reconstruível** das mãos (chaveado por
   ID numérico), com `tags`/`category` calculados por `villain_strategy`, não marcados à mão.
2. **Hoje a tag marcada vai SÓ para `player_tags.json`** (via `tag_live.TagLive.tag_seat/tag_uid/cycle_seat`
   → `TagStore.set` → `TagStore.save`). **Nenhum caminho escreve tag manual em `exploit_db.json`.**
3. **O leitor vivo (`field_live.hud_from_seats`) lê `exploit_db.json` por ID** e expõe `category`/`tags`
   ao HUD; o leitor de tag manual (`tag_plan.resolve`) lê `player_tags.json` por uid. São dois trilhos.
4. **O repo JÁ TEM os dois padrões de segurança que faltam na escrita de tags**, prontos para citar:
   - **Atômico:** `grade_store.save()` — `tempfile.mkstemp(dir=d)` + `json.dump` + `os.replace(tmp, path)`
     (tmp no MESMO diretório → `os.replace` é rename atômico no mesmo volume).
   - **Escritor único:** `client_lock.ClientLock` — **named mutex** `Global\nvt_...` (o SO libera ao
     morrer o dono → nunca fica stale) + **lockfile espelho** `logs/locks/<key>.lock` com pid/dono/hora,
     tolerante a stale.
5. **Vocabulário canônico:** `tag_plan` (fonte única, alinhada pelo F9) — ver §5.

> **Conclusão de arquitetura (decisão de desenho desta spec):** o portão escreve a tag manual
> **exclusivamente em `player_tags.json`**. `exploit_db.json` permanece artefato **derivado e
> reconstruível** — o portão NÃO grava tag manual dentro dele. Se no futuro o Eduardo quiser que a tag
> manual apareça no trilho do `exploit_db` (por ID), isso é uma **camada de overlay** à parte (§1.4),
> nunca uma edição in-place do arquivo reconstruível (senão o próximo rebuild offline apaga a marcação).

---

## 1. Escritor único (single-writer)

**Objetivo:** garantir que exista **um e só um** caminho/processo autorizado a mutar `player_tags.json`
num dado instante, para que marcações concorrentes nunca se sobrescrevam (lost update) nem corrompam o
arquivo.

### 1.1 Caminho único autorizado
- A **única** API de escrita é `player_tags.TagStore.set/remove` + `save`, chamada **somente** pela
  camada de marcação ao vivo (`tag_live`). Nenhum outro módulo abre `player_tags.json` em modo escrita.
- Build/consulta (`tag_plan.resolve`, `field_live`, cockpit display) é **read-only** — nunca grava.
- **Trava de processo:** antes de qualquer `save`, o escritor adquire um lock de escritor dedicado,
  modelado em `ClientLock`:
  - **Mutex nomeado** `Global\nvt_player_tags_writer` (primário; liberado pelo SO se o dono morrer).
  - **Lockfile espelho** `logs/locks/player_tags.lock` com `{pid, host, started_at}` (visibilidade +
    diagnóstico; stale-tolerante checando se o pid vive).
  - Se o lock já tem dono → a 2ª marcação **recusa e reporta** ("base de tags em uso pelo pid N"),
    NUNCA escreve por cima. (Paridade com a recusa dura do `ClientLock`/duplo-hook.)

### 1.2 Read-modify-write seguro (anti-lost-update)
O padrão atual (`load()` na subida, muta em memória, `save()` no fim) perde escrita se dois processos
carregaram a mesma base. O portão exige **RMW sob lock + revalidação de versão**:
1. adquire lock de escritor;
2. **relê do disco** o estado corrente (não confia na cópia em memória);
3. aplica a marcação (de→para calculado contra o estado RELIDO);
4. grava atômico (§2);
5. libera lock.

### 1.3 Chave de escrita = uid (coerência com a base manual)
A marcação por **assento** resolve para **uid** (`tag_live.uid_at`) ANTES de gravar; a base é chaveada
por uid. Assento vazio / uid desconhecido → **não grava** (comportamento atual de `tag_seat`, preservar).

### 1.4 `exploit_db.json` fica fora do escritor de tags
- O portão **não escreve** em `exploit_db.json`. Ele é reconstruível por `field_exploit` (offline).
- Overlay futuro (opcional, decisão do Eduardo): um `manual_tags_overlay.json` SEPARADO (uid/id →
  tag manual) que o leitor combina **em memória** na subida, sem jamais editar o arquivo derivado.
  Isso mantém o rebuild offline idempotente e a marcação manual preservada entre rebuilds. **PENDENTE
  de decisão** — não faz parte do portão mínimo.

---

## 2. Atomicidade (nunca corromper a base)

**Objetivo:** uma marcação ou é gravada inteira ou não é gravada — jamais um JSON truncado/corrompido,
mesmo com crash, queda de energia ou kill no meio da escrita.

### 2.1 Write-temp + rename atômico (substitui o `open(p,'w')` atual)
Padrão idêntico ao `grade_store.save()` que já roda no repo:
```
d   = os.path.dirname(path)
fd, tmp = tempfile.mkstemp(suffix='.tmp', prefix='player_tags_', dir=d)   # tmp no MESMO volume
with os.fdopen(fd, 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
    f.flush(); os.fsync(f.fileno())        # durabilidade antes do rename
os.replace(tmp, path)                       # rename ATÔMICO no mesmo volume
# em falha: remover o tmp; a base antiga permanece intacta
```
Garantias:
- `os.replace` é rename atômico (Windows e POSIX) quando origem e destino estão no **mesmo volume**
  (por isso o tmp é criado NO diretório de destino, não em `%TEMP%`).
- O arquivo antigo nunca é truncado; só é trocado por um tmp **já completo e fsync'd**.
- `sort_keys=True` + `indent` mantêm diff legível (bom para auditoria humana e git-friendly).

### 2.2 Validação antes de publicar
Antes do `os.replace`, o payload é **reserializado e reparseado** (round-trip) para garantir JSON válido;
falha → aborta, remove tmp, base intacta, reporta. (Defesa contra gravar objeto não-serializável.)

### 2.3 Escrita atômica + lock juntos
Atomicidade (§2) e escritor único (§1) são complementares: o lock evita **duas** escritas simultâneas;
o tmp+rename garante que **cada** escrita é tudo-ou-nada. O portão exige os dois.

---

## 3. Trilha de auditoria (quem / quando / de→para)

**Objetivo:** toda marcação deixa um registro imutável e append-only de **quem** marcou, **quando**, o
**uid/assento/mesa**, e o **valor velho → valor novo** — para investigar, provar e reverter.

### 3.1 Log append-only (não é a base; é o diário)
Arquivo `logs/tags_audit.jsonl` (JSONL, append-only, nunca reescrito — padrão dos shadow logs do repo,
ex. `villain_stats_shadow._write`). Uma linha por marcação:
```json
{"ts":"2026-12-16T14:02:11Z","actor":"eduardo","source":"cockpit",
 "uid":"11592929","seat":4,"table":"<ref>","action":"set",
 "from":"station","to":"fish_canon?station(raw)","from_canon":"fish","to_canon":"fish",
 "note":"limp-reraise","writer_pid":1234,"base_version":"<hash antes>","new_version":"<hash depois>"}
```
Campos obrigatórios: `ts` (UTC ISO), `actor` (quem — ver §3.3), `source` (cockpit/cli), `uid`,
`seat`+`table` (se veio por assento), `action` (`set`|`cycle`|`remove`), **`from`/`to`** (valor cru
gravado, velho→novo), **`from_canon`/`to_canon`** (resolução canônica F9, para leitura humana),
`writer_pid`, e `base_version`/`new_version` (hash do conteúdo antes/depois — §4.1).

### 3.2 Ordem: auditar DEPOIS de persistir, nunca antes
A linha de auditoria é escrita **após** o `os.replace` ter sucesso (dentro do lock), com os hashes
real-antes/real-depois. Se o `save` falhou, **não** há linha de auditoria (não registra o que não
aconteceu). O append do log é best-effort e **nunca derruba** a escrita da base (try/except, padrão
`villain_stats_shadow._write`), mas uma falha de append é reportada como aviso.

### 3.3 "Quem" (`actor`)
No modo single-operator atual, `actor` = identidade da sessão do cockpit (hoje efetivamente "eduardo"/
"henrique"). A spec exige o CAMPO desde já; a fonte real de identidade (login do cockpit vs host) fica
como ponto de decisão (§7). `source` distingue cockpit (clique vivo) de cli (`tag_live.py --tag`).

### 3.4 Espelho na base (opcional, leve)
Além do JSONL, cada registro em `player_tags.json` pode carregar `prev_tag` e `history_count` para
inspeção rápida sem abrir o diário. O diário JSONL é a **fonte da verdade** da auditoria.

---

## 4. Rollback (desfazer uma marcação errada)

**Objetivo:** reverter uma marcação específica (ou um lote) com segurança, sem edição manual de JSON.

### 4.1 Versionamento da base
Antes de cada `os.replace`, o conteúdo corrente é hasheado (`sha256` do bytes do arquivo) e esse
`base_version` entra na linha de auditoria como `from-version`; o `new_version` é o hash do novo
conteúdo. Assim cada linha do diário amarra uma transição **v_antes → v_depois** verificável.

### 4.2 Três níveis de rollback (todos passam pelo escritor único + atômico + auditoria)
1. **Undo pontual (por uid):** ler a última linha de `tags_audit.jsonl` daquele uid, reaplicar o `from`
   (ou `remove` se `from` era vazio). Gera uma NOVA linha de auditoria `action:"rollback"` apontando o
   `ts` revertido — nunca apaga o histórico. É o caminho normal ("marquei errado, desfaz").
2. **Snapshot por versão:** a cada escrita, o tmp anterior pode ser retido como
   `logs/tags_snapshots/player_tags.<ts>.json` (retenção N últimos). Rollback = restaurar um snapshot
   via o MESMO save atômico (tmp+rename), registrando a restauração na auditoria.
3. **Reconstrução do diário:** como o JSONL é append-only e carrega todos os `from→to` desde o início,
   a base inteira é **reconstruível** por replay do diário (ferramenta de reparo offline). Garante que
   mesmo perda da base não perde o histórico de marcação.

### 4.3 Rollback nunca é destrutivo do histórico
Nenhum nível de rollback apaga linhas do diário; rollback é sempre uma **nova transição** registrada.
(Paridade conceitual com `result_edits`/trilha de edições já no repo.)

---

## 5. Vocabulário canônico (F9) — a LEI, fonte única

O portão grava e resolve tags pelo vocabulário canônico do F9 (`tag_plan`, fonte única; `tag_colors`
só consome). **6 chaves canônicas da LEI DAS CORES:**

| Canônica | Cor | Apelidos que resolvem (leitura) |
|---|---|---|
| `bote` | 🟡 amarelo | `bot`, `robo`, `robô` |
| `bom` | 🔵 azul | `reg`, `forte`, `bom_jogador` |
| `amigo` | 🔴 vermelho | `nvt`, `time`, `time_nvt`, `parceiro` |
| `fish` | 🟣 roxo | `station`, `calling_station`, `paga_tudo` |
| `maníaco` | 🟠 laranja | `maniaco` (normaliza acento/caixa) |
| `nit` | ⬜ branco | `durinho` |
| *(sem tag / desconhecido)* | **SEM COR** (None, ≠ nit) | — |

### 5.1 Disciplina ADITIVA na escrita (regra dura do portão)
- **A marcação por clique grava SEMPRE uma das 6 canônicas** — o cockpit cicla por
  `tag_plan.CANONICAL_TAGS` (F9: `('bote','bom','amigo','fish','maníaco','nit')`), não por vocabulário
  próprio. (Atenção: nesta worktree F11 o `tag_live.CYCLE` ainda está no vocabulário ANTIGO
  `('bote','station','bom','nvt')`; o portão real deve consumir o `CANONICAL_TAGS` do F9 — dependência
  de merge do F9, §7.)
- **Nenhuma chave já gravada é reescrita em lote.** Dado histórico com `station`/`nvt` **permanece como
  está** no `player_tags.json`; a resolução para `fish`/`amigo` acontece **na leitura** (`tag_plan.canonical`).
  O portão não faz migração destrutiva da base.
- **Tag livre (custom) do Eduardo:** continua permitida (grava como escrito, minúscula); resolve para
  canônica só se bater apelido, senão `needs_definition` (NEUTRO) — a escrita **não** força as 6, mas o
  ciclo do cockpit oferece só as 6. (Preserva "o Eduardo pode criar tag nova".)
- **`from→to` da auditoria** registra o valor CRU gravado E o canônico resolvido (§3.1), para a trilha
  ser legível sem ambiguidade de apelido.

### 5.2 O portão é vocabulário+persistência; NÃO é decisão
Gravar/ler tag é trilho separado do enforce. O portão **não liga** nenhum `apply`/exploit. `maníaco` e
`nit` têm `apply=None` no F9 (sem hook homologado) — decisão segue base/GTO. Marcar a tag **não arma**
nada. (Coerente com a prova de invariância do F9: o único consumidor de `tag_plan` é a sombra.)

---

## 6. Checklist do PORTÃO (verde antes de ligar a escrita real)

Cada item precisa estar **verde** e o portão exige a **palavra explícita do Eduardo** (Regra 4/6) para
ligar a escrita ao vivo. Nenhum item liga nada sozinho.

**A. Vocabulário (depende do F9)**
- [ ] F9 integrado (merge homologado): `tag_plan.CANONICAL_TAGS` + `tag_colors` consumindo a fonte única.
- [ ] `tag_live.CYCLE` derivado de `CANONICAL_TAGS` (não o antigo `station/nvt` — hoje DIVERGE nesta worktree).
- [ ] Marcação grava canônica; apelidos resolvem na leitura; **nenhuma chave gravada é reescrita** (teste).

**B. Escritor único**
- [ ] Lock de escritor (mutex nomeado + lockfile espelho) implementado e testado (2º escritor RECUSA).
- [ ] RMW sob lock com releitura do disco antes de aplicar o de→para (teste anti-lost-update: 2 writers).
- [ ] Marcação por assento resolve uid; assento vazio/uid desconhecido → não grava (preservado).

**C. Atomicidade**
- [ ] `TagStore.save` troca `open(p,'w')` por tmp(no mesmo dir)+fsync+`os.replace` (modelo `grade_store`).
- [ ] Round-trip de validação antes do replace; falha → aborta, tmp removido, base intacta (teste de crash).
- [ ] Teste: kill/exception no meio da escrita **nunca** deixa `player_tags.json` truncado.

**D. Auditoria**
- [ ] `logs/tags_audit.jsonl` append-only com `ts/actor/source/uid/seat/table/action/from/to/*_canon/
      writer_pid/base_version/new_version`.
- [ ] Linha escrita APÓS o replace com sucesso; append best-effort nunca derruba a escrita (teste).
- [ ] `actor`/`source` preenchidos de fonte real de identidade do cockpit (ver §7).

**E. Rollback**
- [ ] Undo pontual por uid a partir da última linha do diário (gera `action:"rollback"`, não apaga histórico).
- [ ] Snapshots retidos (N últimos) + restauração via save atômico.
- [ ] Ferramenta offline de replay do diário reconstrói a base (prova de reconstrução).

**F. Cerca / segurança (Regras do projeto)**
- [ ] `exploit_db.json` NÃO é editado in-place pelo portão (overlay, se houver, é arquivo separado — §1.4).
- [ ] Nenhum `apply`/exploit ligado pela marcação (marcar ≠ armar; prova no estilo F9).
- [ ] Caminho de clique/execução intocado; lista de arquivos tocados no relatório do passo de implementação.
- [ ] Agente nasce PAUSED/DRY; a escrita real só liga por gesto explícito do Eduardo (Regra 4).
- [ ] Homologação da Camille + palavra do Eduardo registradas antes do flip.

---

## 7. Pontos que ficam dependendo de decisão do Eduardo

1. **Dependência do F9:** o portão consome `tag_plan.CANONICAL_TAGS`/`lei_canonical` do F9. Enquanto o F9
   não integra, nesta worktree o `tag_live.CYCLE` ainda está no vocabulário antigo (`station/nvt`). Ordem
   de integração (F9 antes do portão) é decisão do Eduardo.
2. **Overlay no `exploit_db` (§1.4):** se a tag manual deve aparecer no trilho por-ID do `exploit_db`, a
   spec propõe um `manual_tags_overlay.json` separado combinado em memória — **não** editar o arquivo
   reconstruível. Ligar ou não esse overlay é decisão do Eduardo (o portão mínimo não precisa dele).
3. **Identidade do `actor` (§3.3):** fonte real de "quem marcou" (login do cockpit vs host/pid) num
   cenário multi-operador futuro. Hoje single-operator; o campo existe desde já.
4. **Enforce de `maníaco`/`nit`:** `apply=None` no F9 (sem hook). Marcar grava a tag, mas o plano de
   exploit dessas duas aguarda definição/homologação do Eduardo — fora do escopo do portão.
5. **Retenção de snapshots/diário:** quantos snapshots reter e por quanto tempo guardar o `tags_audit.jsonl`.
6. **Momento do flip:** a escrita real ao vivo só liga com portão 100% verde + palavra explícita do
   Eduardo (Regra 4). Este documento é papel; não liga nada.

---

*F11 — spec de papel. Nenhum código, nenhuma escrita construída, nenhuma base tocada.*
