# PROVA DO REBUILD ÚNICO + ARTEFATO INSTALADO (gate passos 0–4) — 2026-12-11

**Para verificação da Camille.** Executa a sequência da gate (Opção 1). Tudo DRY; **nenhum arme** — o arme e a sessão ao vivo seguem dependendo da palavra do Eduardo (passo 5+).

## Passo 0 — teste stale + QUARENTENA (pré-condição)
- `test_iniciar_multi::test_sobe_os_dois_quando_ambos_abertos`: assert `--armed` corrigido p/ DRY-default (`2df2243`), 7 passed.
- Suíte inteira: **25 reds, TODOS pré-existentes** (0 regressão das Frentes 4–7; isolado byte-idêntico baseline `7ff736a` == tip = 12 failed/58 passed). Catálogo-evidência **QUARENTENA** commitado ANTES do build (`7f9069c`) — 12 genuínos (percepção) + 13 isolamento (sombra-Stable), nenhum na superfície RC-1.

## Passo 1 — build único (spec da Frente 7)
- `pyinstaller --noconfirm --clean nvt_unificado.spec` → **exit 0**. `dist/Henrique/Henrique.exe` 20.2 MB (pasta 737 MB).
- Recursos da Frente 7 presentes no `_internal`: `.js` na raiz (emitir/capturar/ler_tiles/alerta_ft), `painel_cockpit.html`, `table_reading/*` (suit_templates, hud_digit_atlas.npz, …), ranges.

## Passo 2 — completude pós-build (OBRIGATÓRIO verde)
- `NVT_BUNDLE_POSTBUILD=1 pytest test_bundle_completo.py` → **4 passed, 0 skipped** (degrau 2 rodou contra `dist/Henrique/_internal`; todo recurso do manifesto no path servido exato).

## Passo 3 — regenerar o instalado (07/12 aposentado, não deletado)
- Pacote 07/12 **renomeado** → `Desktop\NVT-Henrique-2026-12-07-be2f252-pacote.APOSENTADO-backup-20261211` (+ `.rar` intacto).
- Novo instalado: `Desktop\NVT-Henrique-2026-12-11-7f9069c-pacote\` com build fresco (`Henrique.exe` 20.2 MB, 729 MB) + extras (instalar.ps1/TUTORIAL/ranges/…).

## Passo 4 — provas NO ARTEFATO INSTALADO (`…-2026-12-11-7f9069c-pacote\Henrique\Henrique.exe`)

### 4(a) boot sem argumento → cockpit + 0 agentes ✅
- Janela **`NVT Henrique`** renderizada (handle válido); cockpit em **PARADO / "Inicie a sessão para operar"** (DRY), dashboard Lucro/ROI/ITM/Mesa Final.
- Único filho = `msedgewebview2.exe` (renderer do cockpit). **Processos-agente (Henrique.exe filho) = 0.** Sem console, sem cockpit-fantasma. Parada limpa.
- Print: `scratchpad\boot_cockpit_instalado_1211.png` (tela do Eduardo — mantido local).

### 4(b) `multi` DRY → subcomando dos dois lados, nada armado ✅
```
[pid ..] Henrique.exe suprema-agente --base …\NvtTracker\live --hud-dir …\_live_suprema --tournament suprema_2026-12-11 --dump-raw …\logs\suprema_raw\suprema_2026-12-11.jsonl
[pid ..] Henrique.exe iniciar --no-painel
```
- 2 filhos (suprema-agente + iniciar). **Alvo `.py` = 0** (frozen→subcomando nos dois). **`--armed`/`--armar` = 0** (DRY). Árvore morta, 0 Henrique.exe, clientes intactos.

### 4(c) 2ª instância com hook ocupado → código 3, sem popup ✅
- 1ª `suprema-agente` pega o lock na Suprema viva; 2ª → `RECUSADO` (`suprema_net.py:187` antes do attach) → `nvtbot_main.py:105-107` `SystemExit(3)`.
- **2ª instância EXIT CODE = 3**, saiu sozinha (sem travar, sem diálogo fatal). Contagem de processos estável; 0 Henrique.exe ao final.

### 4(d) launcher PPPoker DRY → subcomando (o fluxo que quebrou de manhã) ✅
```
[pid ..] Henrique.exe emitir
[pid ..] Henrique.exe pppoker-agente --live logs\estado_mesa.json --hwnd 10356704
```
- Emissor **e** agente por **subcomando**. **Alvo `.py` = 0** (era o bug que abria cockpit-fantasma). **Armado = 0**. Árvore morta, 0 Henrique.exe.

## Veredito
RC-1 (spawns + recursos) e RC-2 (artefato que roda = o que o repo produz) **provados no artefato INSTALADO fresco**. Testes de guarda no fonte: `test_frozen_spawn_anti_class` (0 violadores) + `test_bundle_completo` (paridade + pós-build). 

**Próximo = verificação da Camille.** Só então a suspensão da sessão cai — e a sessão de prova ao vivo (mesa única, cockpit, stop-loss) continua dependendo da **palavra de arme do Eduardo**. Pós-rebuild ficam as frentes nomeadas: Qualidade-Percepção (12 genuínos) e R1/R3 isolamento (13).
