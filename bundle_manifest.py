"""MANIFESTO DECLARATIVO dos recursos de runtime do build congelado (PyInstaller).

Fonte da verdade: VARREDURA_RECURSOS_FROZEN_2026-12-11.md (Frente 1), tabela §2.
Cada item mapeia um recurso de runtime -> o PATH SERVIDO esperado dentro de
`dist\\Henrique\\_internal\\` (a raiz do bundle no frozen), DERIVADO da mesma regra de
resolucao que o runtime usa:

  * Familia A (`app_paths.find_data`): procura em _MEIPASS (= raiz do _internal) +
    subdirs ('', 'data', 'ranges', 'logs'). -> servido na RAIZ ou em `ranges/`/`logs/`.
  * Familia B top-level (`__file__`/`HERE` de modulo importado por NOME CURTO): no frozen
    `__file__` = _internal\\<mod>.py -> HERE = RAIZ do _internal. -> servido na RAIZ.
  * Familia B pacote (`Path(__file__).with_name(...)` de modulo de PACOTE, ex.
    `table_reading.*`): `__file__` = _internal\\table_reading\\<mod>.py ->
    servido em `table_reading\\<subdir>\\...`.

Este manifesto NAO tem nocao propria de "onde o recurso deveria estar": ele descreve o
path que o CODIGO vai procurar. O teste de paridade confere que o `datas` do spec deposita
exatamente nesse path; o teste pos-build confere o arquivo fisico. (LEI: validar no
artefato que RODA.)

Cada entrada:
  name   -> rotulo humano
  family -> 'A-root' | 'B-root' | 'B-pkg' | 'dir' | 'file'  (doc da regra de resolucao)
  loader -> quem carrega (arquivo:linha), p/ rastreio
  files  -> lista de paths SERVIDOS (relativos a _internal) que DEVEM existir (arquivos-semente)
  glob   -> (dir_servido, padrao, minimo) opcional: conta arquivos num diretorio inteiro
"""

# (regra documentada; os paths usam '/' e sao relativos a _internal)
REQUIRED = [
    # ---------- Familia B pacote: assets de table_reading ----------
    {
        "name": "suit_templates (naipes)",
        "family": "B-pkg",
        "loader": "table_reading/suit_reader.py:12",
        "files": [
            "table_reading/suit_templates/s.png",
            "table_reading/suit_templates/h.png",
            "table_reading/suit_templates/d.png",
            "table_reading/suit_templates/c.png",
        ],
    },
    {
        "name": "rank_template_assets (ranks de carta)",
        "family": "B-pkg",
        "loader": "table_reading/rank_templates.py:9",
        "files": [],
        "glob": ("table_reading/rank_template_assets", "*.png", 110),
    },
    {
        "name": "button_template_assets (rotulos de botao)",
        "family": "B-pkg",
        "loader": "table_reading/button_templates.py:8",
        "files": [
            "table_reading/button_template_assets/Check.png",
            "table_reading/button_template_assets/Fold.png",
        ],
        "glob": ("table_reading/button_template_assets", "*.png", 7),
    },
    {
        "name": "hud_digit_atlas.npz (HUD de assentos)",
        "family": "B-pkg",
        "loader": "table_reading/hud_reader.py:49",
        "files": ["table_reading/hud_digit_atlas.npz"],
    },
    {
        "name": "table_anchor_templates (ancoras de canto)",
        "family": "B-pkg",
        "loader": "table_reading/table_corner_anchors.py:65",
        "files": [
            "table_reading/table_anchor_templates/cards.png",
            "table_reading/table_anchor_templates/chat.png",
            "table_reading/table_anchor_templates/menu.png",
            "table_reading/table_anchor_templates/signal.png",
        ],
    },
    # ---------- Familia B top-level / A: .js e html na RAIZ ----------
    {
        "name": "emitir_seats.js (subcomando emitir, OBRIGATORIO)",
        "family": "B-root",
        "loader": "research/ppp_il2cpp/emitir_seats.py:206 (find_data)",
        "files": ["emitir_seats.js"],
    },
    {
        "name": "capturar_maos.js (subcomando capturar, OBRIGATORIO)",
        "family": "B-root",
        "loader": "research/ppp_il2cpp/capturar_maos.py:202 (find_data)",
        "files": ["capturar_maos.js"],
    },
    {
        "name": "ler_tiles.js (emitter best-effort, binding multi-mesa)",
        "family": "B-root",
        "loader": "research/ppp_il2cpp/emitir_seats.py:223 (find_data)",
        "files": ["ler_tiles.js"],
    },
    {
        "name": "alerta_ft.js (subcomando alerta)",
        "family": "A-root",
        "loader": "research/ppp_il2cpp/alerta_ft.py:119 (find_data)",
        "files": ["alerta_ft.js"],
    },
    {
        "name": "painel_cockpit.html (cockpit)",
        "family": "B-root",
        "loader": "painel_cockpit.py:47 (_HERE)",
        "files": ["painel_cockpit.html"],
    },
    # ---------- Familia A: ranges (find_data acha na raiz ou em ranges/) ----------
    {
        "name": "nvt-ranges-validados.json",
        "family": "A-root",
        "loader": "operar_mesa.py:321 (find_data)",
        "files": ["nvt-ranges-validados.json"],
    },
    {
        "name": "nvt-ranges-deep.json",
        "family": "A-root",
        "loader": "operar_mesa.py:322 (find_data)",
        "files": ["nvt-ranges-deep.json"],
    },
    {
        "name": "exploit_db.json (semente)",
        "family": "A-root",
        "loader": "operar_mesa.py:608 (find_data subdir logs)",
        "files": ["logs/exploit_db.json"],
    },
    # ---------- Familia B top-level: strategy_data ----------
    {
        "name": "ranges_reg_life_homologado.json",
        "family": "file",
        "loader": "operar_mesa.py:326 (__file__/strategy_data)",
        "files": ["strategy_data/ranges_reg_life_homologado.json"],
    },
    {
        "name": "postflop_solver (packs shadow)",
        "family": "dir",
        "loader": "solver_srp_shadow.py:43 / solver_turn_shadow.py:33 (__file__/strategy_data/postflop_solver)",
        "files": [
            "strategy_data/postflop_solver/sb40_srp_shadow.json.gz",
            "strategy_data/postflop_solver/turn_pack_24boards.json.gz",
        ],
    },
    {
        "name": "preflop_trees",
        "family": "dir",
        "loader": "preflop_tree_book.py:14 (__file__/strategy_data/preflop_trees)",
        "files": [],
        "glob": ("strategy_data/preflop_trees", "*", 1),
    },
    {
        "name": "preflop_hrc",
        "family": "dir",
        "loader": "packs HRC (__file__/strategy_data/preflop_hrc)",
        "files": [],
        "glob": ("strategy_data/preflop_hrc", "*", 1),
    },
    # ---------- Familia B top-level: descriptors protobuf do X-POKER ----------
    {
        "name": "xpoker_pb (descriptors protobuf)",
        "family": "B-root",
        "loader": "xpoker_proto.py:23 (__file__/research/xpoker/pb; glob *.pb)",
        "files": [],
        "glob": ("research/xpoker/pb", "*.pb", 14),
    },
]


def all_required_files():
    """Lista achatada de todos os paths servidos (relativos a _internal) que devem existir."""
    out = []
    for r in REQUIRED:
        out.extend(r.get("files", []))
    return out


def all_globs():
    """Lista de (dir_servido, padrao, minimo) a conferir por contagem."""
    return [r["glob"] for r in REQUIRED if r.get("glob")]
