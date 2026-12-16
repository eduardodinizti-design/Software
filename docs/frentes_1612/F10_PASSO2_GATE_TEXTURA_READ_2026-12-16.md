# F10 — Passo 2: gate de textura (OF-1) + fonte do read passivo + A/B re-medido

**Frente:** F10. **Worktree:** `_wt_f10` · branch `frente/f10-overfold-posflop`. **Segue SOMBRA** (offline, nada arma,
caminho vivo intocado — o pacote continua sidecar, não wired). Arme = §7 + Eduardo, depois da homologação da Camille.

---

## 1. Gate de textura no OF-1 — dimensão de board classificada

**Dimensão:** **VANTAGEM DE RANGE DO AGRESSOR** (board coverage). Operacionalizada sobre features que o projeto já
calcula (`postflop_eval.classify_board`): estrutura por famílias **A/H/M/L** (A=Á, H=K–T, M=9–6, L=5–2), `high_rank`,
`straightish`. **Fonte:** skill `poker-fundamentos-posflop` (vocabulário A/H/M/L + vantagem de range/nut) **[CITADO]**;
guia pós-flop (teoria de vantagem de range em board alto) **[CITADO]**.

Classificador `postflop_overfold_shadow.board_favors_aggressor(board, made)` (determinístico, sem solver):
- **(1) board broadway-denso** (≥3 cartas A/K/Q/J/T) com `made ∈ {second_pair, top_pair}` → o PFR domina em valor
  (top pair+, dois-pares de broadway, sequências) → exclui do call.
- **(2) par de BAIXO** (`low_pair`) em board coordenado (`straightish≥3`) de topo alto (`high_rank≥Q`) → catcher mais
  fraco esmagado por Kx/sequências → exclui do call.

### AVISO MEDIDO (honesto — o ponto central do Passo 2)
A textura **só do board NÃO separa limpo** os 3 desacordos enumerados do p1 sem colateral. O **guia também PAGA 2º par
em board broadway** quando o combo carrega blocker / backdoor / equity de sequência (notas do corpus: *"Call uma vez: o
range de check-raise tem blefes suficientes"*). Medição (§3): o gate **fecha os 3 desacordos, mas re-folda 7 calls
corretos** → fica **pior** que o p1. **O separador real é EQUITY PER-COMBO vs o range do agressor** — que o motor já
aplica no ramo equity-vs-range quando um `villain_range` é passado, e que a base de solver do **F13 (OF-3)** precisa
fornecer. O gate de board é a aproximação; o critério exato é **PENDENTE-F13** (não fabriquei número/threshold).

Por isso o gate é **OPCIONAL e default OFF** (`would_defend(..., texture_gate=False)`): o pacote p1 segue intacto; o
p2 existe só como variante medida, **não armável sozinha** sem a base per-combo do F13.

---

## 2. Fonte do read passivo no caminho vivo (investigação READ-ONLY — nada ligado)

**Pergunta:** o carve-out do OF-1 exclui o call "quando há read passivo". Esse read chega populado no vivo?

**O campo EXISTE** (ponta a ponta):
- Motor: `postflop_advisor.advise_postflop(..., villain_stats=...)` → `hud_exploit.classify_villain(villain_stats)` →
  `profile` com `profile['passive']`, `profile['category']`, `profile['aggressive']`; e a linha
  `villain_line='passive_turned_aggressive'`.
- Ponte viva: `suprema_state.py:773-799` chama `villain_stats_shadow.apply(...)`; `table_advisor.py:109` passa `vstats`.

**Mas chega VAZIO/None na decisão viva** — duas razões independentes, ambas verificadas:
1. **Modo default = SHADOW** (`villain_stats_shadow.mode()`, `villain_stats_shadow.py:31-34`, default `shadow`). Em
   `apply` (linhas 218-243) o **vivo é SEMPRE `advise_fn(None)`** — invariante declarado: *"em shadow/off a advice
   devolvida é exatamente a de advise_fn(None)"*. O `villain_stats` só alimenta a decisão viva com
   `NVT_VILLAIN_STATS=armed` (gesto deliberado).
2. **Base de dados vazia:** `load_db()` busca `exploit_db.json` via `app_paths.find_data`; **não existe
   `exploit_db.json` nesta worktree** → `{}` → sem stats → `profile=None`, mesmo em armed.

**Conclusão (espelha o F7 "tags zeradas"):** o read passivo é **estrutural mas não populado**. No default vivo, o
carve-out "exclui se passivo" **nunca dispara** — o pacote trataria todo vilão como *unknown* e defenderia o
bluff-catcher **inclusive vs pool passivo/underbluffer**. **Dependência de §7:** armar o OF-1 vivo com segurança exige
ou (a) `villain_stats` armado + `exploit_db` populado (read real), ou (b) um default de campo conservador homologado.
Reportado; **nada foi ligado, mutado ou armado.**

---

## 3. A/B re-medido (p1 × p2) — `ab_overfold.py` (`--p2` liga o gate)

Sobre os 1826 fixtures. A = motor atual; B(p1) = OF-1 puro; B(p2) = OF-1 + gate de textura.

| Métrica | A (atual) | B p1 (OF-1) | B p2 (OF-1 + gate) |
|---|---|---|---|
| Concordância (4 baldes) | 64,13% | **66,32% (+2,19 pp)** | 66,10% (+1,97 pp) |
| Over-fold (base 183) | 86 = 47,0% | **43 = 23,5% (−23,5 pp)** | 50 = 27,3% (−19,7 pp) |
| Células mudadas (todas fold→call, todas no OF-1) | — | 48 | 38 |
| ajuda / neutro / **prejudica** | — | 43 / 2 / **3** | 36 / 2 / **0** |

**Os 3 desacordos enumerados: FECHARAM no p2** (prejudica = 0). Mas o gate também re-foldou **7 calls corretos**
(guia=CALL) — enumerados (diff `diff_Bp1_Bp2.txt`, 10 linhas `call→fold`: **3 bons fechamentos** + **7 colaterais**):
- Fecha certo (guia=FOLD): `AsKsQd/Kc5c`, `KhQdTc/Qs5s`, `Kc5h3s4c/Ts3h`.
- Colateral perdido (guia=CALL): `As9s4s5d/8h4h`, `AhKdJc/Kh3h`, `AsQdJc/Qh3s`, `KsJdTc/Jc7c`, `QhJhTd/Jd9s`,
  `JhTd7dKs/AcJc`, `JsTc3cAs/Jc9c`.

**Veredito:** o gate de textura **fecha os 3 mas custa 7** → **p2 < p1** em concordância e em redução de over-fold.
**Recomendação:** manter **p1 como default**; o critério fino que separa os 3 dominados dos bluff-catcháveis é
**per-combo equity (PENDENTE-F13)**, não board-only.

**Invariância FORA do OF-1:** preservada nas duas variantes — toda célula mudada tem `fired=True`; nenhum outro balde
(AGGRO/CHECK) se move (saída (d) do harness).

**Prova reprodutível** (`docs/frentes_1612/F10_prova/`, versionada, não sobrescreve o Passo 1):
- `snapshot_A_motor_atual.txt`, `snapshot_B_motor_pacote.txt` (p1), **`snapshot_B_motor_pacote_p2.txt`** (p2).
- `diff_A_B.txt` (p1, 48), **`diff_A_Bp2.txt`** (p2, 38), **`diff_Bp1_Bp2.txt`** (efeito do gate: 10 `call→fold`).
```
python ab_overfold.py            # p1
python ab_overfold.py --p2       # p2 (gate de textura)
```

---

## 4. Arquivos tocados (prova sombra / vivo intocado)
- **Alterados (sombra/offline):** `postflop_overfold_shadow.py` (+`board_favors_aggressor`, param `texture_gate`
  default OFF — p1 intacto), `ab_overfold.py` (flag `--p2`), `test_postflop_overfold_shadow.py` (+4 testes → 11).
- **Criados:** este doc + `F10_prova/{snapshot_B..._p2.txt, diff_A_Bp2.txt, diff_Bp1_Bp2.txt}`.
- **NÃO tocados (investigação só leitura):** `suprema_state.py`, `table_advisor.py`, `villain_stats_shadow.py`,
  `postflop_advisor.py`, `hud_exploit.py`, `suprema_agente.py`, `commit_authority.py`. Nenhum flag virado; nenhum
  módulo novo wired no caminho vivo. O pacote continua importado só pela medição.

## 5. Decisão do Eduardo / homologação da Camille (§7)
1. **Default p1 (sem gate de board)** — recomendado pela medição; o gate de textura é net-negativo.
2. **Separador fino dos 3 residuais = per-combo equity vs range do agressor → PENDENTE-F13** (OF-3). Não fabriquei.
3. **Read passivo não populado no vivo** (shadow default + db vazia): armar o OF-1 vivo exige read real
   (`villain_stats` armado + `exploit_db`) ou default de campo conservador homologado — decisão de §7.

---

## DECISÃO DO EDUARDO (16/12, via Camille) — registrada

**p1 CONFIRMADO como default do OF-1.** O gate de textura (Passo 2) fica **opcional, default OFF**
(é net-negativo: fecha os 3 desacordos mas re-folda 7 calls corretos). O separador fino dos 3 residuais
= equity per-combo → PENDENTE-F13/OF-3. Arme do OF-1 vivo segue §7 + palavra do Eduardo, e depende dos
reads chegarem populados (frente F14). Nada armado por esta decisão.
