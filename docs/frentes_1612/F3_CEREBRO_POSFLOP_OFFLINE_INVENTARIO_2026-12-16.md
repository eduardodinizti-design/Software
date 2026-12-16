# F3 — Cérebro pós-flop offline · inventário do trilho sombra

**Despacho:** Camille — F3 (frente paralela, worktree própria): avançar as demandas pós-flop em **spec no trilho sombra** — pacotes de integração das famílias homologadas + motores-guia como mapas de consumo da base, com o **auditor de replay medindo cada pacote**. **Zero contato com o caminho vivo;** armar família segue §7 + palavra do Eduardo, FORA desta frente.

**Escopo/dono (Regra 9):** dono = o **trilho sombra pós-flop** (sidecars `*_shadow`/spec + auditor de replay). **Zero** import/efeito no caminho vivo (`suprema_agente`/`operar_mesa` decisão/clique). Armar família = outro ato (§7 + Eduardo), não é desta frente.

---

## 1. Famílias pós-flop já em SOMBRA (homologadas / sidecars) — invariância fail-closed

- `postflop_antispew.py` — anti-spew (attach_shadow; não muda recommended).
- `postflop_rangebet_shadow.py` — range-bet sombra.
- `postflop_cheap_defense.py` — defesa barata.
- `solver_cbet_shadow.py`, `solver_turn_shadow.py`, `solver_pr12_shadow.py`, `solver_srp_shadow.py`, `solver_sb40_shadow.py` — mapas de solver por spot (c-bet, turn, PR12, SRP, SB40).
- `postflop_advisor.py` — advisor base pós-flop (consumido por ambos os trilhos).

Todas gravam `*_shadow` no advice e logam quando disparam; **não alteram `recommended`/plano** (invariância). São o material dos "pacotes de integração das famílias homologadas".

## 2. Motores-guia (mapas de consumo da base) + auditor de replay

- **Auditor de replay** (mede cada pacote, offline): `replay_suprema_raw.py` (frames crus Suprema), `pppoker_replay.py` (PPPoker), `auditar_postflop_total.py`, `auditar_roteamento.py`.
- **Homologação/scorecard**: `postflop_homologation.py`, `homologate_srp.py`, `scorecard_guia_posflop.py`.
- **Corpus-guia** (teoria codificável): guia pós-flop (116 pág / 1826 ex), guia multiway (135 ex), corpus Reg-Life (22 PDFs) — ver memórias `henrique-guia-posflop`, `henrique-guia-multiway`, `nvt-teoria-reg-life-corpus`.

## 3. Entregável do Passo (spec, não código vivo)

- **Pacotes de integração**: para cada família homologada, a spec de como ela entra no advisor (ordem, precedência, invariância) — **em sombra**.
- **Motores-guia como mapas de consumo**: spec de como o cérebro consome a base (ranges/solver/corpus) por spot pós-flop.
- **Métrica por pacote**: rodar o auditor de replay sobre frames reais e medir cada pacote (cobertura, desvios, fora-dos-trilhos), **sem armar nada**.

**Pendência p/ o trabalho:** criar a worktree própria do F3 antes de escrever spec/código de trilho (Regra 9). Nada toca o vivo; armar família = §7 + Eduardo, fora daqui.

> Nota de precedência honesta: o caminho pós-flop VIVO hoje agride (bet/raise) via carve-out de autoridade (`commit_authority.py:39`) e respeita o piso de think ≥3s (medido 16/12, I1 PASSOU). F3 é o trilho OFFLINE que amadurece as famílias antes de qualquer arme — não muda o vivo.
