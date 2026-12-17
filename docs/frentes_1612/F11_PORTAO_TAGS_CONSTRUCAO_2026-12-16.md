# F11 — PORTÃO DE TAGS: CONSTRUÇÃO · 2026-12-16

**Frente:** F11 (branch `frente/f11-portao-tags`) · **Escopo:** CONSTRUÇÃO da camada de
PERSISTÊNCIA de tags, com o pacote aceito pelo Eduardo. **CONSTRUIR ≠ LIGAR:** o mecanismo
de escrita segura existe e é testado; o **FLIP** (rotear o fluxo vivo por ele) continua
**GATED** (checklist verde + palavra do Eduardo). Este passo **não liga nada**.

> Base: a spec de papel `F11_SPEC_PORTAO_TAGS_2026-12-16.md` (Passo 1). Aqui o papel virou código.

---

## 0. O que foi construído

Um **módulo único novo** — `tag_store_gate.py` — que é o caminho ÚNICO e SEGURO de escrita da
tag MANUAL em `logs/player_tags.json`, com as 4 propriedades do pacote. Mais a suíte
`test_tag_store_gate.py` (17 testes, todos verdes) provando cada propriedade e as cercas.

**Decisão de desenho (honesta):** construí a gate como módulo **standalone**, **sem editar**
`player_tags.py` nem `tag_live.py`. Assim a escrita viva de hoje continua **byte-idêntica**
(a gate NÃO está no fluxo), e o FLIP fica limpo: ligar = rotear `tag_live`/cockpit para
`mark_via_gate` (um passo futuro, gated). Isso satisfaz "o caminho de escrita existe no código
mas NÃO é acionado automaticamente".

### Pacote aceito pelo Eduardo — construído exatamente assim
- **actor = `"eduardo"`** — `DEFAULT_ACTOR = 'eduardo'`; cada linha de auditoria carrega `actor`.
- **auditoria retida INDEFINIDAMENTE** — `logs/tags_audit.jsonl`, aberto só em modo `'a'`
  (append-only). Nada no código trunca, expira ou reescreve o diário.
- **overlay em ARQUIVO SEPARADO** — `TagGate.export_overlay()` escreve
  `logs/manual_tags_overlay.json` (uid → tag canônica). O `exploit_db.json` **nunca** é aberto
  para escrita (nenhum `open(exploit_db, 'w')` / `os.replace` para ele em todo o módulo).
- **escrita só em `player_tags.json`** sob **mutex + escrita ATÔMICA + auditoria append-only**.

---

## 1. Prova das 4 propriedades (+ cercas)

Mapa teste → propriedade (arquivo `test_tag_store_gate.py`, `17 passed`):

| Propriedade | Como foi construída | Teste que prova |
|---|---|---|
| **Escritor único (mutex)** | Reusa `client_lock.ClientLock(writer_key)` — named mutex `Global\nvt_client_player_tags_writer` + lockfile espelho `logs/locks/player_tags_writer.lock`. 2º escritor levanta `TagGateBusy`, **não** escreve por cima. | `test_segundo_escritor_recusa` (2º recusa, base não é criada/corrompida) |
| **RMW anti-lost-update** | Cada `set`/`remove` **relê o disco** sob lock antes de calcular o de→para (não confia em memória). | `test_rmw_relê_do_disco_anti_lost_update` (escrita concorrente no disco é preservada) |
| **Atomicidade** | `tmp`(mesmo dir)+`fsync`+`os.replace`, com **round-trip** de validação JSON antes do replace (modelo `grade_store.save`). | `test_falha_no_replace_mantem_base_intacta_sem_tmp` (base antiga intacta, tmp removido) · `test_round_trip_rejeita_payload_invalido` |
| **Auditoria append-only** | `logs/tags_audit.jsonl`, 1 linha/escrita APÓS o replace, `'a'` only, best-effort (nunca derruba a escrita). Campos: `ts/actor/source/uid/seat/table/action/from/to/from_canon/to_canon/note/writer_pid/base_version/new_version`. | `test_auditoria_append_only_campos_e_actor` · `test_auditoria_append_only_nunca_reescreve_primeira_linha` · `test_falha_de_auditoria_nao_derruba_escrita` |

Cercas adicionais provadas:

| Cerca | Teste |
|---|---|
| **exploit_db nunca editado** + overlay é arquivo separado | `test_exploit_db_nunca_e_escrito_e_overlay_e_arquivo_separado` |
| **Marcar ≠ armar** (registro só tem `tag/note/source/updated`; sem `apply`/`exploit`/`recommended`) | `test_marcar_nao_arma_registro_so_tem_campos_de_tag` |
| **Formato byte-compatível** com `TagStore` (drop-in da base viva) | `test_set_persiste_e_formato_compativel_com_tagstore` |
| **Rollback** (undo por uid gera `action:"rollback"` sem apagar histórico; undo da 1ª marcação remove; snapshots retidos; replay reconstrói a base) | `test_undo_por_uid_*` · `test_undo_de_primeira_marcacao_remove` · `test_snapshots_retidos_ate_o_limite` · `test_replay_reconstroi_a_base` |
| **uid vazio / tag vazia não gravam** | `test_uid_vazio_e_tag_vazia_nao_gravam` |
| **FLIP desligado por default** (`NVT_TAG_GATE` ausente → `enabled()=False`; `mark_via_gate` recusa) | `test_flip_desligado_por_default` · `test_flip_ligado_so_com_kill_switch_on` |

---

## 2. O FLIP está DESLIGADO (construir ≠ ligar)

- Kill-switch: `enabled()` lê `NVT_TAG_GATE` (default **`off`**). O único ponto de entrada vivo,
  `mark_via_gate(...)`, **recusa** (`skipped=True, reason='tag_gate_off'`) enquanto desligado.
- **Nada no fluxo vivo chama a gate hoje.** `tag_live.py`/cockpit continuam gravando como antes
  (via `TagStore.save` direto) — não foram tocados. Ligar = passo futuro, gated.
- A biblioteca `TagGate` é exercitada só pelos testes (caminhos explícitos em `tmp_path`); não
  escreve em `logs/` real durante a suíte.

### Checklist do FLIP que FALTA ficar verde (para a palavra do Eduardo)
Herdado da spec §6; estado após esta construção:

- [x] **C. Atomicidade** — tmp+fsync+replace + round-trip (construído e testado).
- [x] **B. Escritor único** — mutex + lockfile + RMW sob lock (construído e testado).
- [x] **D. Auditoria** — JSONL append-only com todos os campos, após o replace, best-effort.
- [x] **E. Rollback** — undo por uid + snapshots + replay de reconstrução.
- [x] **F (parcial).** exploit_db não editado; overlay separado; marcar ≠ armar; caminho de
      clique/decisão intocado; agente/gate nasce DESLIGADO.
- [ ] **A. Vocabulário (depende do F9).** `canonical()` nesta worktree ainda é o vocab PRÉ-F9
      (`bote/station/bom/nvt`); o mapa 6-chaves (fish/amigo/maníaco/nit) entra com o **merge do F9**.
      A gate resolve o que `canonical()` der — quando o F9 integrar, `from_canon`/`to_canon` e o
      overlay passam ao vocab canônico sem mudar a gate.
- [ ] **Flip real:** rotear `tag_live`/cockpit por `mark_via_gate` + `NVT_TAG_GATE=on`
      (um passo próprio, gated).
- [ ] **Homologação da Camille + palavra do Eduardo** registradas antes de ligar.

---

## 3. Arquivos tocados (cerca de escopo)

**Criados (2):**
- `tag_store_gate.py` — a gate (persistência).
- `test_tag_store_gate.py` — 17 testes (todos verdes).
- `docs/frentes_1612/F11_PORTAO_TAGS_CONSTRUCAO_2026-12-16.md` — este doc.

**INTOCADOS (prova pelo `git status`: só os arquivos acima aparecem):**
`player_tags.py`, `tag_live.py`, `exploit_db.json`, `suprema_state`/emit (superfície da **F19**,
que roda em paralelo no seam de CONSUMO pré-flop — **não bati nela**), e todo o caminho de
decisão/clique/ranges. A gate reusa `client_lock`, `grade_store` (modelo), `player_tags`
(normalização) e `tag_plan` (canonical) **sem editá-los**.

---

## 4. Verificação

- `python -c "import tag_store_gate"` → OK.
- `python -m pytest test_tag_store_gate.py -q` → **17 passed**.
- `python -m pytest test_player_tags.py test_tag_live.py test_tag_plan.py -q` → **25 passed**
  (caminho vivo byte-idêntico, não regrediu).

---

*F11 — construção da persistência. O mecanismo existe e é provado; o flip continua GATED.*
