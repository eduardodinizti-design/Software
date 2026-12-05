# MANIFESTO — HENRIQUE STABLE v1 (Fase 2 · Etapa 0 §3.2/§3.10)

**Data:** 2026-12-05 · **Tag git:** `stable-2026-11-28-binario` · **Natureza:** documento (identifica o Stable; não altera código).

> Conforme v5 §3.2: **Stable v1 = o binário de 28 Nov 2026 como operado** — o único estado cuja operação é um fato observado. É o **alvo de rollback** até que exista um Stable v2 (`review/p0-fase1` reconstruído + suíte completa + validação em sombra — **gate próprio, NÃO executado**). A tag marca o **commit do manifesto** (o commit-fonte exato do build 28/nov não é conhecido).

## 1. Artefato de rollback (Stable v1)
| Item | Valor |
|---|---|
| Binário | `dist/Henrique/Henrique.exe` (onedir PyInstaller) |
| Tamanho | 20.435.308 bytes |
| SHA-256 | `8E6FF30CC1F7A8DCB3E55164921DAEF91A17CBC6346F7C84BDEF428AF8842150` |
| Build | 28/nov/2026 |
| Preservado em | backup `frozen/Henrique/` (onedir completo, 3820 arquivos) — cópias A e B |

## 2. Estado-fonte operacional (contexto; promoção a Stable v2 é gate à parte)
| Item | Valor |
|---|---|
| Repo | `eduardodinizti-design/Software` (shallow/partial local) |
| Branch | `review/p0-fase1` |
| HEAD (commit do manifesto) | `9307041bccdc941aa1459ba2b9a891516e16c766` |
| Execução viva | FONTE via `Desktop\Henrique.lnk` → `pythonw iniciar_henrique.py --gui` (Python 3.12.10) |
| Snapshot byte-faithful | backup `source_live/` (2088+ arquivos; `source_live == LIVE` com 0 diffs) |

## 3. Dados "fonte da verdade" (fora do git; preservados no backup `data/`)
| Arquivo | Bytes | SHA-256 |
|---|---|---|
| `nvt-ranges-validados.json` | 48.526.396 | `D78AD0B9E1BD98ED8F86995FAC71704A449868515EDB9CEB30C206E66A0D760E` |
| `nvt-ranges-deep.json` | 3.618.868 | `142090A9F2BE773CBE40DA8A12A0DA66AB38D8880ECBAE8C8B4177F33464F947` |
| `nvt-ranges-icm-deep.json` | 919.090 | `ECCD3232652CCE898FEA83633233D0DD023CFB4FB59C40D590F6E68BB7AD15B9` |
| `nvt-ranges-pko-deep.json` | 925.447 | `E3B5AE24163B99E1B4350A02F81B62F82106F2627428C92E715D1F628CB79232` |
| `nvt-ranges-eduardo.json` | 206.577 | `34BA21711CC0FAE2809ACC725CDDD6ACE3C249876235DDD2A829F9EDB5F62548` |
| `logs/exploit_db.json` | 4.147.089 | `9C1736E0C6FC6552B9050043DAFAFCEAAA8007A7B76AC9945D893CA6CA375F6B` |

Hashes completos por arquivo: `MANIFEST.sha256` em cada cópia do backup.

## 4. Backup (Etapa 0 §3.3) e restauração (§3.7)
- **Cópia A:** `C:\NVT_BACKUP_STABLE\A` · **Cópia B:** `C:\Users\tacao\Desktop\NVT_BACKUP_STABLE\B`
- **Verificação:** 5929 arquivos / 1.108.976.849 bytes cada, **byte-idênticas (0 divergências)**.
- **Drill de restauração:** restaurado em ambiente isolado → **0 diferenças de byte vs vivo**, fumaça (import do cérebro) OK, tempo ≈ 1,1 s. (`passo4_drill_result.txt`)
- ⚠️ **Limitação:** as duas cópias estão no **mesmo disco físico C:** — recomendado copiar a B para HD externo/nuvem autorizada (não OneDrive).
- **Retenção (v5 §3.4):** manter as últimas 3 cópias completas + manifesto de cada; exclusões registradas.

## 5. Procedimento de rollback (resumo; §3.7)
Até existir Stable v2, **rollback = restaurar o binário 28/nov** de `frozen/Henrique/` (restauração por cópia; rebuild NÃO é bit-reproduzível — PyInstaller/timestamps/`numpy` drift/paths absolutos). Para restaurar a FONTE operacional: copiar `source_live/*` + `recipe/*.spec` + `data/*` (ver `BACKUP_MANIFEST.md`).
