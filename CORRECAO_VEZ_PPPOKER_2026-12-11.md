# CORREÇÃO — aborto de clique na revalidação do PPPoker (Camille 11/12)

**Ordem (Camille, direta):** corrigir na RAIZ o aborto de clique do `pppoker_agente`. Mecanismo da falha: decide → think-time → revalida contra estado LATENTE → `ABORT_TURN`. **Think-time ≥3s é INTOCÁVEL** (correção da Camille): o fix é SÓ na revalidação. Prova = replay nos dados de hoje (os spots que abortavam agora commitam, com o think-time preservado) + suíte verde. Push. Sem re-armar.

## O que mudou (só o revalidador — `pppoker_agente.py`)
Reescrita de `make_revalidator`. Antes: abortava se a vez não estivesse POSITIVAMENTE confirmada no frame relido (`signal != 'YES'`), tratando **foto velha como prova de vez perdida** — e abortava `ABORT_READ` na 1ª falha de leitura (arquivo em reescrita). Agora:

- **Foto velha NÃO é prova.** O clique confere o estado **mais fresco disponível** e aborta **só com PROVA POSITIVA**:
  - `ABORT_HERO_OUT` — mesa sumiu / hero sem cartas;
  - `ABORT_HAND` — cartas do hero mudaram (comparação code-a-code com o estado da decisão);
  - `ABORT_STREET` — a rua avançou;
  - `ABORT_PASSED` — o frame atual diz `actseat != heroseat` (a vez passou);
  - `ABORT_RAISE` — `to_call` subiu > eps (entrou raise/SHOVE — mantém a trava "cliquei call e veio shove").
- **Ainda é a vez → OK (CLICA)**, mesmo que o estado não tenha mudado desde a decisão.
- **Sem prova E sem estado atual legível dentro do relógio** (`_FRESH_WAIT_S=2,0s`, re-tentando leituras que falham por reescrita atômica) → `ABORT_STALE` (ou `ABORT_READ`). **Contado nos stats + logado em disco — nunca silencioso.**
- `advisor` deixou de re-decidir: a prova é o ESTADO, não a opinião do cérebro (removido o `ABORT` por "não é mais ADVICE").

## Decisão de design a ratificar: `ts` ATUAL (`>=`), não estritamente maior (`>`)
O emitter escreve o `estado_mesa.json` **ON-MESSAGE** (`emitir_seats.py:164/173`, `_write_atomic`), **não por timer**. Durante o hero PENSANDO (sem mensagem nova do servidor) o `ts` do frame **legitimamente não muda**. Portanto "estado fresco (mais novo que a decisão)" é tratado como **`ts` NÃO anterior à decisão** (`>=`): um frame com `ts == ts-da-decisão` é o turno em andamento (saudável) e **commita**. Exigir `ts` estritamente MAIOR abortaria `STALE` um turno saudável a cada mão — exatamente o sintoma que estamos corrigindo. Só uma foto **anterior** à decisão (`ts < dec_ts`) é descartada como não-atual. **Isto está na ordem? Peço ratificação:** é a leitura fiel de "foto velha não é prova" dado o cadência on-message do emitter.

## Think-time — INTOCADO (+ um flag honesto)
O fix **não chama nem encurta** o think-time: ele continua no worker (`pppoker_agente.py`, `sleep(think)`), ANTES do revalidate. Prova: `test_commit_no_worker_think_time_integral_antes_do_clique` (think de 3,5s é esperado por INTEIRO e só então commita).
**Flag p/ a Camille (fora do escopo deste fix, NÃO alterei):** a política real em `human_timing._base_delay` dá, pós-flop, ~**0,7–3,0s** (uniform(0.7,1.8), 15% em (1.8,3.0)); **não há piso fixo ≥3s** nesse caminho. Ou seja, "≥3s" como piso não está implementado aqui hoje. Se a intenção é um piso duro ≥3s (e ≥5s no river), é uma mudança SEPARADA na `human_timing`, que a ordem manda não tocar — então deixei como está e sinalizo.

## Prova — replay sobre os dados de HOJE (`test_ppp_revalidate_vez_1211.py`)
Frame embutido = o spot REAL que NÃO jogou (`estado_mesa.json`, mesa **15398785**, L698 do `emitir_seats_2026-12-11.log`): `heroseat=2 actseat=2 heroturn=True tocall=300000` (=1,0bb; sb=150000), hero no assento 2 com cartas `[779,1033]`, `ts=1797003101.6454916`.
- **COMMITA** (os spots que abortavam): turno ocioso com estado imutável → `OK`; arquivo em reescrita (falha 2x) → re-tenta → `OK`; cadeia no worker com think-time integral → clica.
- **ABORTA só com prova positiva:** vez passou → `ABORT_PASSED`; rua avançou → `ABORT_STREET`; entrou shove → `ABORT_RAISE`; hero sem cartas → `ABORT_HERO_OUT`; mão mudou → `ABORT_HAND`.
- **STALE contado:** só foto anterior à decisão dentro do relógio → `ABORT_STALE`; mesa sumiu → `ABORT_HERO_OUT`.

**Suítes:** `test_pppoker_agente.py` 31/31; `test_ppp_revalidate_vez_1211.py` 10/10; regressão PPPoker inteira **231/231**. Os abortos/commits caem no log de disco (`logs/pppoker_agente_<data>.log`, passo 1 `bf8b9b1`). **Sem re-armar — quem arma é o Eduardo, depois da verificação da Camille.**
