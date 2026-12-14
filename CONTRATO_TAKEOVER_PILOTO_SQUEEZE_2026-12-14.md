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
