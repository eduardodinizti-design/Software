# P0-dado nos PACKS VIVOS — auditoria + conserto (2026-12-07)

## Resumo
O cérebro vivo foldava **AA/KK/QQ** (validated=True, executável) por dado de range
corrompido nos packs que a produção realmente carrega. Conserto = **quarentena
conservadora via `outOfRange`** (nenhuma frequência inventada). **99 (node,hand)**
quarentenados (AA 60 / KK 24 / QQ 15; open_raise 30 + vs_3bet 69); **1653**
premium-folds deixados intactos (maioria facing-shove ICM legítimo; 147 deep facing
suspeitos = decisão do Eduardo/Fase 7).

> **Nota — 2 ordens:** 1ª ordem (83: validados@100 + eduardo SB). 2ª ordem (+16,
> ressalva da Camille): `open_raise` first-in premium a 15-40bb (AA 30/40bb, KK, QQ)
> com a MESMA contradição freq×EV, que escapavam pelo gate `stack==100` — ICM só
> justifica foldar premium facing-shove, nunca ABRINDO. Gate removido do ramo
> `open_raise`. Total final **99**; classe open-first-in premium = **0 remanescentes**.

## Causa-raiz: o P0-dado mirou o pack errado
- O benchmark (F1-C) e o P0-dado (`286ac54`) trataram **`strategy_data/preflop_hrc/nvt-preflop-hrc-20261114.json`**.
- **Nenhum código de produção carrega esse pack** (grep de consumidores não-teste = vazio; só `sync_ranges.py` o produz).
- O cérebro vivo (`assistir_suprema.load_advisor`, `operar_mesa`, `table_advisor`, `assistir_mesa`, `observar_estado`) carrega **`nvt-ranges-{eduardo,validados,deep}.json`** de `C:\Meus Projetos\Aplicativos\` (arquivos soltos, fora do git).

## Severidade confirmada (reproduzida ponta a ponta)
1. `advise()` nos packs vivos → `rec=fold, validated=True`.
2. `decision_contract.evaluate` → `authority=SAFETY_NONCOMMIT, execution_allowed=True, blockers=[]` (foldar é "sempre seguro"; o carve-out premium só adiciona CALL, não impede foldar; `commit_authority` nunca mexe em fold).
3. `advise_first_in` (SB deep, chip_ev = **modo PADRÃO**) devolve esse fold executável.
→ **Armado, o Henrique clicaria fold de AA no SB.** (Sem dano: nada foi armado.)

## O que foi quarentenado (99 — ver `docs/p0-dado-vivos/quarantine_set.json`)
Critério conservador (espelha o P0-dado — só o inequívoco): `AA/KK/QQ`, `rec==fold`, **max(EV não-fold) > 0.05** (freq CONTRADIZ a própria EV → corrupção).
- **validados (90):** gate de stack = `open_raise` (first-in) em QUALQUER stack; demais spots (facing) só deep @100. → `vs_3bet` pko_icm@100 (69) + `open_raise` icm/pko_icm 15-100bb (21, inclui AA 30/40bb). nonfold_ev de +0.066 a +4.73.
- **eduardo (9):** `spot==open_raise` (SB), `rec==fold`. Pack transcrito sem EV; foldar premium como open first-in é categoricamente errado (autorizado 07/12). Stacks 12/50/60/100.
Por mão: AA 60, KK 24, QQ 15. Por spot: open_raise 30, vs_3bet 69.

## O que NÃO foi tocado (1653 — ver `flag_premium_folds.json`)
- **~1506 facing-shove curtos-ICM** (`icm`/`pko_icm` 8–40bb; vs_3bet/vs_open/3bet_shove/etc.): foldar premium a um shove sob risk premium é **legítimo** (não é bug).
- **147 `pko_icm`@100 FACING deep**: freq=fold mas a EV do nó **NÃO contradiz** (ação não-fold ≤ 0.05). Suspeitos (foldar premium a 100bb), porém sem sinal de corrupção — quarentenar seria **sobrepor uma solve internamente consistente = inventar estratégia**. Encaminhados como **decisão do Eduardo / Fase 7** (mesma filosofia dos 460 FLAG do P0-dado).
- Os 16 `open_raise` first-in que antes estavam aqui foram quarentenados na 2ª ordem (ver nota do resumo).

## Verificação (nos packs VIVOS, após aplicar)
- AA/KK/QQ SB open chip_ev: **fold → raise**. AA UTG vs_3bet@100 pko_icm: **fold → OUT_OF_RANGE** (→ fallback call, hand-aware).
- Controles inalterados: 72o/T8o SB open → fold; AA UTG open → raise; **QQ vs_3bet 15bb ICM bubble → all_in** (fold ICM legítimo preservado).
- Diff estrutural vivo × backup: **só `outOfRange` cresceu (99 índices; 0 encolhimentos); 0 outras diffs** (freq/ev/estrutura idênticos — nenhuma freq inventada). Classe `open_raise` first-in premium (EV>0.05) remanescente = **0**.
- Regressão: `test_preflop_fallback_hand_aware` + `test_preflop_live_coverage` = **26 passed**.

## Backup
`C:\Meus Projetos\Aplicativos\_ranges_backup_2026-12-07_preQ\` (os 3 packs; md5 validados=`03b1aebd…`, deep=`b23b172a…`, eduardo=`3dd3e21f…`).

## Reprodução
`python tools/quarentena_packs_vivos_2026_12_07.py --apply` (idempotente; sem `--apply` = dry-run). Os packs vivos não estão no git; este doc + o script + os manifestos são o registro.

## Pendências (Eduardo / Fase 7)
- **147 deep @100 pko_icm** premium-folds consistentes: revisar/re-solve.
- **Causa-raiz na ORIGEM**: o pako HRC/ingestão produz freq degenerada (fold) em nós @100 e a transcrição Reg-Life do SB está invertida. Corrigir na origem (`sync_ranges`/ingestão + re-transcrever SB) elimina a quarentena.
- Instalador: a build (`build_installer.ps1`) faz staging dos packs vivos em tempo de build → já carrega o conserto; atualizar `INSTALADOR_NOTAS §9` para o status real (consertado via quarentena dos packs vivos).
