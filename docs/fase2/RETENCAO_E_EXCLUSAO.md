# ETAPA 2.0 — Política de Retenção e Exclusão (item 7) — PROJETO

**Data:** 2026-12-05 · **Status:** projeto para parecer do Eduardo (envolve dados de terceiros → decisão dele, não minha). Não entra em vigor nem altera captura antes do parecer de termos.

## 1. Classes de dados e zonas
| Classe | Exemplo | Zona | Retenção proposta |
|---|---|---|---|
| **Bruto de captura** | frames SSL/WSARecv/il2cpp, `player_id_raw` | Zona bruta (curta) | **≤ 24–72 h**, só para montar/depurar eventos; depois purga automática |
| **Evento normalizado** | `EVENTOS_V1` com `player_ref` (hash) | Zona de trabalho | enquanto útil à sessão/relatório |
| **Mãos (hero)** | `logs/hands/*.jsonl` do próprio hero | Operacional | retenção longa (dado próprio) |
| **Perfil de terceiros** | `exploit_db.json` (stats+tags por jogador) | Perfilável (pseudonimizada) | **janela móvel** (ex. 90–180 dias de mãos) + reavaliar |

## 2. Princípios
1. **Pseudonimização por padrão:** fora da zona bruta, jogadores aparecem como `player_ref = HMAC(id, sal_do_dispositivo)`. O id cru não sai da zona bruta.
2. **Minimização:** só capturar o necessário aos eventos definidos; nada de dados fora do envelope.
3. **Purga do bruto:** job de expurgo da zona bruta por idade (≤72 h), idempotente, com log de contagem (não de conteúdo).
4. **Direito de exclusão:** ferramenta `esquecer(player_ref)` que remove o jogador do `exploit_db` e marca o `player_ref` como bloqueado para reagregação.
5. **Sem segredos em claro:** o sal e quaisquer credenciais ficam fora de docs/logs (já respeitado na Etapa 0 — backup não guarda segredos).
6. **Integridade de texto:** corrigir o `errors='replace'` do `exploit_db` (ler UTF-8 estrito) na próxima reconstrução, para não propagar `�`.

## 3. Itens que dependem de decisão/parecer (NÃO decido sozinho)
- Janela exata de retenção do perfil de terceiros (90 vs 180 dias…).
- Se o pilrto permite reter perfil de terceiros sob os termos da plataforma escolhida (→ **revisão de termos**, no relatório, pendência de parecer).
- Local físico da zona bruta e do expurgo (hoje só disco C:).

## 4. Gatilhos de implementação (fora desta etapa)
Nenhum job de purga/expurgo é implementado agora (2.0 é documental). Implementar só após parecer de termos + autorização, com testes em laboratório antes de tocar dados vivos.
