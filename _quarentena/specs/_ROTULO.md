# specs em quarentena — "NÃO são o build do cockpit"

Faxina 16/12 (mapa `60af670`, decisão **B1**): o **cockpit canônico é a FONTE** —
`pythonw iniciar_henrique.py --dashboard` (cockpit = `painel_cockpit`). **Nenhum** destes specs
produz o cockpit; ficam aqui preservados (git-ignored; mover, nunca deletar):

- `henrique.spec` (era `install/henrique.spec`) — builda o **Wizard** (entry `iniciar_suprema.py`), pop-up, não o cockpit.
- `nvt_unificado.spec` — entry `nvtbot_main.py`; no bare sobe o `iniciar_multi` **ARMADO** (viola "nasce DRY").
- `NVTBot.spec` — legado NVTBot.

Se um dia o Eduardo decidir um build congelado do cockpit, o spec de referência é `henrique_dashboard.spec`
(existe na branch `wip`), **não** estes.
