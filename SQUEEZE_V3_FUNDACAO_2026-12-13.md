# SQUEEZE v3 — FUNDAÇÃO do motor (política em frequência)

**Data:** 2026-12-13 · **Branch:** `next/squeeze-v3-1213` (worktree isolado) · **Linhagem:** Next
**Spec:** Camille v3 (13/12, substitui v1/v2), aprovada pelo Eduardo. **Impacto em decisão: ZERO**
— este módulo é SOMBRA e standalone; não está fiado no `preflop_advisor`/decisão viva.

## O que entrou (`squeeze_policy.py` + `test_squeeze_policy.py`, 10 passed)

Fundação auditável, fiel à doutrina §0 (distribuição, não veredito) e ao §9 (não inventar
frequência que o solve não publicou):

- **§1 Tabela-mãe** (`MOTHER_TABLE`): os 5 spots resolvidos (CO/BTN→BB, CO/BTN→SB, UTG/BTN→BB,
  HJ/CO→BTN, UTG/HJ→BTN) × 20/30/40/100bb, com fold/call/sized/all_in + size da ÁRVORE.
  `interpolate_distribution(spot, stack)` interpola linear por stack (clamp fora de 20–100).
- **§5 Overlay do field** (`apply_field_overlay`): vs station/desconhecido a fatia de BLEFE
  (Axs baixo) vai a zero e migra p/ call/fold; vs folder/tag = solve integral; valor = no-op.
- **§8.4 ICM** (`apply_icm_discount`): encolhe a fatia de squeeze perto de bolha/FT, nunca cresce.
- **§8.2 Amostrador** (`sample_action`): distribuição → ação sorteada + registro
  {distribution, action, seed}; determinístico por semente. Teste de **§8.3 convergência**:
  freq. realizada ≈ política em 30k amostras (± 0,02).
- **§4 Exemplos resolvidos** (`RESOLVED_EXAMPLES`): ATs/A4s/KJo/AQo/QJo como âncoras EXATAS
  (source='solve'). QTo (a mão do Eduardo) **não** mora no squeeze por construção (role=None).
- **§2 Construção** (`combo_role`): classifica o PAPEL do combo (value/bluff) por faixa — é a
  classe publicada, não frequência. **§3 size de jogo**: base IP 3× / OOP 4× (`ip_base_mult`);
  o +1 open por caller já vive em `sizing.recommend_size` (não duplicar).

`decide(opener, caller, hero, stack, combo, field, seed, icm_discount)` orquestra: exemplo
resolvido (source='solve') senão agregado+papel (source='construcao') → overlay → ICM → sorteio.

## O que FALTA (próximos passos, sob homologação)

1. **Base de combo completa** (§8.1): o paste trouxe a tabela AGREGADA + 5 exemplos. As
   frequências COMBO-a-COMBO do guia cap.15 precisam ser transcritas p/ um arquivo de dados
   (ex. `squeeze_solve_base.json`) que o `decide` consome como 'solve'; sem elas, combos fora
   dos exemplos saem como 'construcao' (marcado, nunca como solve — §9).
2. **Integração no `preflop_advisor`** (§8): rotear o spot de squeeze (opener+caller→herói) por
   este motor, substituindo o atual (valor-puro HU + supressão de blefe multiway). Faixas de
   profundidade e o teto 40%→jam da v1/v2 reconciliados com a amostragem. **Em sombra primeiro.**
3. **Auditor de replay** (§8.3): no corpus, freq. realizada por (spot×stack) converge p/ a
   política; desvio = defeito. Reaproveitar o `shadow_mode`/replay existente.
4. **§6 contra o squeeze** e **§7 pós-flop de pote de squeeze**: fases próprias.

## Para a Camille
As frequências da tabela-mãe foram transcritas exatamente do seu documento. Confirme antes de
eu avançar: (a) a base combo-a-combo (passo 1) — você me passa o arquivo/transcrição do cap.15
ou eu extraio do guia? (b) ordem de integração: sombra no advisor (passo 2) antes ou depois da
base completa (passo 1)?
