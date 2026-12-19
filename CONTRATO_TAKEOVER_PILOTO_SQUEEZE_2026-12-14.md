# Contrato de integração do PILOTO (squeeze) — spec do TAKEOVER

Camille, 14/12 (Despacho 2b / TRAVA 2). **SPEC APENAS — não implementar o takeover.** Define
o contrato pelo qual, no futuro e só após homologação, a sombra do squeeze deixa de só
OBSERVAR e passa a DECIDIR a família squeeze, com fallback total ao cérebro antigo. Enquanto
este contrato não for implementado e homologado, o squeeze segue 100% sombra (log-only).

Pré-requisito deste contrato: a homologação do sidecar de LOG do squeeze (replay do auditor:
frequência realizada × política — ver `PLANO_SOMBRA_SQUEEZE_E_DIVERGENCIAS_2026-12-14.md` §1.5).
O takeover NÃO é fiado antes dessa porta.

---

## 1. Princípio

O cérebro antigo (`PreflopAdvisor.advise_from_reading`) continua sendo a VERDADE por padrão.
O takeover é uma camada FINA, OPT-IN e POR FAMÍLIA, que — só quando explicitamente armada e
só no nó certo — substitui a ação do cérebro pela AÇÃO AMOSTRADA da política (o mesmo
`squeeze_shadow.sample_action` que a sombra já usa). Qualquer dúvida → cérebro antigo.
**Fail-closed por construção**: o caminho "não tomar o controle" é o default de toda borda.

## 2. Flag de takeover POR FAMÍLIA

- `NVT_TAKEOVER_SQUEEZE` (ou registro equivalente), **OFF por padrão**. Granularidade por
  FAMÍLIA de ação (squeeze), não global: ligar o squeeze não liga 3bet/blind war/etc.
- Estados: `off` (sombra pura — estado atual), `shadow` (idêntico a off para a decisão; só
  reafirma que está logando), `armed` (takeover ativo para a família).
- A flag é lida UMA vez por decisão (sem reconfiguração no meio do nó).
- Ligar exige que o nó esteja homologado para aquela família (ver §7). Sem homologação
  registrada, `armed` é REJEITADO e cai para `shadow` com um caveat `TAKEOVER_NAO_HOMOLOGADO`.

## 3. Amostragem NO NÓ

Quando (e só quando) `armed` E o spot vivo é inequivocamente da família squeeze E há política
amostrável:
- a ação final = `squeeze_shadow.sample_action(mix, seed)` sobre o MESMO `mix` (política) que
  o cérebro produziu, com a MESMA semente reproduzível por spot (`_spot_seed`);
- o size/sizing continua vindo da camada de execução do cérebro (o takeover escolhe a AÇÃO da
  família, não inventa size — LEI: nunca chutar size);
- a amostragem é no NÓ (uma vez), não por frame; re-leituras do mesmo spot reusam a semente
  (decisão estável, sem oscilar entre frames).

## 4. Fallback TOTAL ao cérebro antigo — em QUALQUER dúvida/exceção

O takeover devolve o controle ao cérebro antigo (ação = `recommended` original) em TODOS estes
casos, sem exceção (lista fail-closed, não exaustiva por design — a borda desconhecida também
cai aqui):
- flag ≠ `armed`, ou família não homologada;
- o spot NÃO é inequivocamente squeeze (callers ausentes, classificação ambígua, spot divergente
  entre `infer_live_spot` e o nó do cérebro);
- `status` ≠ `ADVICE`, política vazia/degenerada, ou `mix` ausente;
- a ação amostrada não pertence à família esperada (sanidade);
- QUALQUER exceção em qualquer ponto do caminho de takeover (engolida, CONTADA — §6 do padrão
  de sombra — e seguida de fallback);
- kill switch global ligado (§6).

Invariante: **se o takeover não tem CERTEZA, o cérebro antigo decide.** Nunca o contrário.

## 5. Log base × final (toda decisão auditável)

Toda decisão sob este contrato grava um registro (sidecar `operar`/sombra) com:
- `base` = ação do cérebro antigo (`recommended` original) + a política (`mix`) + semente;
- `final` = ação efetivamente usada (= `base` quando houve fallback; = amostrada quando takeover);
- `tomou_controle` (bool), `motivo_fallback` (enum quando não tomou), `familia`, `flag_estado`;
- de modo que o auditor possa medir: (a) com que frequência o takeover assumiu, (b) a
  distribuição realizada da família sob takeover × a política (mesma prova do log-only),
  (c) zero surpresa — nenhuma decisão final diverge de {base, amostra_da_política}.

## 6. Kill switch

- `NVT_TAKEOVER_KILL` (global). Ligado → TODO takeover de TODA família volta imediatamente ao
  cérebro antigo, sem reiniciar nada, no próximo nó. É o freio de emergência, acima de qualquer
  flag por família.
- O kill switch é verificado ANTES da flag por família em cada decisão.
- Precedência: `kill` > flag-por-família > homologação > amostragem.

## 7. Porta de homologação (antes de `armed`)

Ordem imutável (espelha a disciplina do projeto: sombra → homologação → armar):
1. sidecar de LOG do squeeze homologado (frequência realizada × política — já especificado);
2. sob ESTE contrato, rodar em `shadow` com o log `base×final` (sem assumir controle) e provar
   que `final == base` em 100% dos spots (invariância: o contrato instalado NÃO muda a decisão
   enquanto `off`/`shadow`);
3. só então a Camille homologa `armed` para a família squeeze — e só para ela.

**Mecanismo da porta (decisão Camille 14/12): a homologação é um ARTEFATO AUDITÁVEL
VERSIONADO, não uma variável de ambiente.** Vive em `takeover_homolog.json` (commitado), com um
registro por família `{homologado, data, por, evidencia, nota}`. `is_homologated(familia)` lê
esse arquivo; arquivo ausente, família ausente ou `homologado:false` ⇒ `armed` REJEITADO → cai
para `shadow` com o caveat `TAKEOVER_NAO_HOMOLOGADO` (fail-closed). O arquivo nasce com squeeze
`homologado:false`. Homologar é um commit que preenche quem/quando/evidência — auditável e
reversível por histórico de git, ao contrário de uma env var efêmera. Os controles de runtime
(arme `NVT_TAKEOVER_SQUEEZE`, kill `NVT_TAKEOVER_KILL`) seguem em ambiente; só a homologação é
arquivo.

## 7.1 Censo F67 — família squeeze/3bet (números para a porta §7)

Frente **F67** (ataque offline às 7 famílias do pós-flop, 18/12). Censo **read-only** da
família squeeze/3bet sobre o log vivo de decisões `logs/shadow/decisoes.jsonl` (campo
`bot_action` = ação viva; `gto_recommended` = recomendação do motor/sidecar), recortado na
janela **17–18/12 (até a estreia)** e com o corpus completo como contexto. Régua homologada:
solver nos marginais · agressão extra só com portão de vilão · freio vs station/desconhecido.

**Fato de cobertura (motor do censo):** os logs nativos dos sidecars desta família —
`logs/shadow/3bet.jsonl` (three_bet_shadow) e `logs/shadow/squeeze_takeover.jsonl`
(squeeze_takeover) — **não existem** nas sessões 17–18/12: as sombras de 3bet/squeeze **não
rodaram** no vivo. Logo `three_bet_shadow_audit` reporta "sem spots logados" e o censo foi
reconstruído do log vivo de decisões (única fonte com ação viva × recomendação no nível da
decisão).

### Pré-flop da família (vs_3bet / 3bet_shove / call-off vs 3bet-shove / threebet_cold-squeeze)

Janela **17–18/12** — **83 spots**, **concordância 100 %** (ação viva == recomendação em
83/83):

| sub-spot                | spots | (viva, recomendação)                      |
|-------------------------|-------|-------------------------------------------|
| threebet_cold (squeeze) | 36    | fold/fold ×36                             |
| 3bet_shove              | 45    | fold/fold ×36 · all_in/all_in ×9          |
| call_off_vs_3bet_shove  | 2     | fold/fold ×1 · call/call ×1               |
| vs_3bet                 | 0     | (nenhum spot vs_3bet "liso" nos 2 dias)   |

**Divergências pela régua, contagem por tipo (realizadas): 0 em todos os tipos** —
agressão-extra-sem-portão 0 · freio-indevido-vs-station 0 · fold↔call 0 · troca-lateral 0.

Os **9 jams 3bet-shove** (todos live==rec, nenhum any-two cego): `47o`@16,4bb BB-vs-SB
PKO · `A3s`@14,9 · `KJo`@20,4 · `KJs`@13,2 · `22`@12,9 · `77`@17,4 · `A2s`@6,8 · `KTs`@12,9.
**1 marginal sinalizado para adjudicação** (não é divergência F67, pois live==rec): o
`47o` 3bet-jam @16,4bb em blind-war PKO — recomendação-em-si marginal; pertence à régua
pré-flop (frente degen/F46.1), fora do escopo do takeover squeeze.

Corpus completo (todas as datas do `decisoes.jsonl`): 3bet-pot 348 spots · threebet_cold 70.
Concordância entre **spots executados** (com ação viva presente) = **100 %**; as não-
concordâncias (98 no 3bet-pot, 15 no threebet_cold) são **rec-only** (`bot_action=None`:
recomendação não executada — mão do Eduardo / ponto sem clique), **não** divergências de
política. True-divergências (ação viva presente E ≠ recomendação) no corpus inteiro: **0**.

### Pós-flop da família (escopo real da F67) — **PENDÊNCIA nomeada**

O censo do **pós-flop em potes 3betados/squeeze não é recuperável** da linha offline, por três
causas exatas:
1. **Sem tag de tipo-de-pote no pós-flop.** Os registros pós-flop (`spot='postflop'`, 70 recs)
   têm `node_id = postflop|RUA|POS` apenas — zero marca de "pote foi 3bet/squeeze pré-flop".
   Impossível separar continuação de pote-3betado de pote-single-raised no log vivo.
2. **Sidecars são decisores pré-flop.** three_bet_shadow (`spot=='vs_3bet'`) e
   squeeze_takeover/shadow (`vs_open`/`vs_open_shove` com `callers>=1`) **não produzem
   recomendação pós-flop** — não há nada contra o que medir a ação viva pós-flop da família.
3. **Zero cobertura nativa.** As sombras de 3bet/squeeze não logaram nas sessões (§ fato acima).

Além disso, o **squeeze PRÓPRIO** (herói enfrentando open + caller) é inauditável pelo
`decisoes.jsonl`: `callers` não é persistido (cauda do node_id = `-` em 1013/1031 vs_open).
`threebet_cold` é o rótulo vivo que serve de proxy da agressão cold-3bet/squeeze.

**Conclusão da porta §7:** o takeover squeeze permanece `homologado:false` (inalterado — homologar
é ato da Camille). Na parte **mensurável** (pré-flop da família), a família está **limpa**: 100 %
de concordância, zero 3bet-de-lixo sem leitura, zero jam any-two cego, zero freio indevido. A
parte do **nome da frente** (pós-flop continuação) fica **bloqueada por dados** (causas 1–3) —
destravar exige: (a) tag de tipo-de-pote no registro pós-flop, (b) um recomendador pós-flop da
família para a comparação, (c) ligar as sombras 3bet/squeeze numa sessão. Sem isso, não há censo
pós-flop a homologar.

## 8. O que este contrato NÃO faz (fronteiras)

- Não implementa o takeover (isto é spec).
- Não altera `squeeze_shadow.py` (log-only) — o takeover é uma camada SEPARADA que REUSA
  `sample_action`/`_spot_seed`; a sombra continua existindo e logando por baixo.
- Não inventa size, não inventa range, não toca outras famílias.
- Não é global: 3bet/blind war/c-bet/turn-river/multiway seguem o MESMO molde, cada um com sua
  própria flag e sua própria homologação — este documento é o gabarito do piloto para elas.

## 9. Resumo do fluxo (uma decisão)

```
kill? ──sim──────────────────────────────────► ação = cérebro antigo (base)
  │não
flag[familia]==armed E homologado? ──não──────► ação = cérebro antigo (base)
  │sim
spot inequívoco da família E política amostrável? ──não──► ação = cérebro antigo (base)
  │sim
ação = sample_action(mix, seed)   [takeover]
  │
qualquer exceção em qualquer ponto ───────────► conta + ação = cérebro antigo (base)
  │
log(base, final, tomou_controle, motivo)
```

Tudo o que não é o caminho feliz central cai no cérebro antigo. É o contrato.
