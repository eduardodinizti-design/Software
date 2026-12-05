# HENRIQUE-NEXT — ambiente isolado da Fase 2 (Opponent Intelligence)

Cópia isolada do Stable para desenvolver a Fase 2 **sem tocar o Stable** (v5 §3.5).

| Dimensão | Stable | Next (este) |
|---|---|---|
| Diretório | `C:\Meus Projetos\Aplicativos\_repo_software` | `C:\NVT_NEXT\Henrique-Next` |
| Branch git | `review/p0-fase1` (tag rollback `stable-2026-11-28-binario`) | `fase2/opponent-intelligence` (git **próprio**, independente) |
| Dados | fonte-da-verdade na pasta-pai do Stable | **cópia própria**: ranges em `C:\NVT_NEXT`, `exploit_db` em `logs\` |
| Logs | (operação) | `logs\next\` |
| Executável | `dist\Henrique` (vivo) | build separado `dist\Henrique-Next` (quando houver) — **nunca** sobrescreve o Stable |

## Regras (v5 §3.5 + decisão 05/12)
- **Regra de ouro:** o Next **LÊ** o Stable só por cópia; **NUNCA escreve** no Stable. Qualquer escrita cruzada = incidente de isolamento.
- **Captura real OFF:** sem WSARecv real em X-Poker/Suprema, sem engenharia reversa ou contorno de proteções. O leitor é exercitado **apenas com dados sintéticos / ambientes controlados** até **autorização escrita** da plataforma.
- **Sem estado mutável compartilhado:** git próprio (sem worktree/symlink para o Stable); dados e logs próprios.
- **Env próprio:** abra sessões do Next com `next_env.ps1` (define `NVT_ROLE=next` e entra no diretório).

## O que roda aqui agora
- Desenvolvimento da Fase 2 (perfilamento em **sombra**, isolado da decisão — v5 §6.1).
- Testes do leitor (X-Poker/Suprema) **com fixtures sintéticas**, nunca captura viva.

Stable permanece operacional e intocado por este ambiente.
