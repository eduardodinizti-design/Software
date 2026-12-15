"""ROTA DE RAISE/ALL_IN POR VISÃO (Eduardo 04/12). Prova OFFLINE (sem janela/clique) os helpers PUROS
que destravam o raise/all-in no tiling do DUO (cada conta 2 torneios em retrato, binder sem coluna):
localizam 'Aumentar' e o preset/All-In/Confirmar nos PONTOS REAIS do det de visão, e NUNCA chutam o
size (preset ausente -> None -> o agente abstém, jamais confirma às cegas)."""
import suprema_act as A
import suprema_action_vision as AV


def _bar(confident=True, **tgt):
    t = {'fold': (100.0, 560.0), 'call': (400.0, 560.0), 'raise': (700.0, 560.0)}
    t.update(tgt)
    return {'state': 'ACTION_BAR', 'confident': confident, 'roi': (100, 200, 800, 600), 'targets': t}


def _panel(**tgt):
    t = {'preset_0': (80.0, 560.0), 'preset_1': (240.0, 560.0), 'preset_2': (400.0, 560.0),
         'all_in': (520.0, 560.0), 'confirm': (700.0, 560.0)}
    t.update(tgt)
    return {'state': 'BET_PANEL', 'roi': (100, 200, 800, 600), 'targets': t}


# ---- raise_open_click (abre o painel pelo 'Aumentar') -----------------------------------------
def test_raise_open_click_barra_confiante():
    assert AV.raise_open_click(_bar()) == (800, 760)      # roi(100,200)+raise(700,560)


def test_raise_open_click_abstem_sem_confianca_ou_barra():
    assert AV.raise_open_click(_bar(confident=False)) is None
    assert AV.raise_open_click(_panel()) is None          # painel não é a barra de abertura
    assert AV.raise_open_click(None) is None
    bar = _bar(); bar['targets'].pop('raise')
    assert AV.raise_open_click(bar) is None               # sem alvo 'raise'
    bar2 = _bar(); bar2.pop('roi')
    assert AV.raise_open_click(bar2) is None              # sem roi


# ---- panel_size_click (preset do plano / All In) ----------------------------------------------
def test_panel_size_preset_mapeia_slot_esquerda_direita():
    assert AV.panel_size_click(_panel(), {'preset': '2X'}, A.RAISE) == (180, 760)   # preset_0
    assert AV.panel_size_click(_panel(), {'preset': '3X'}, A.RAISE) == (340, 760)   # preset_1
    assert AV.panel_size_click(_panel(), {'preset': '4X'}, A.RAISE) == (500, 760)   # preset_2
    # presets de POTE (pós-flop) usam os MESMOS slots
    assert AV.panel_size_click(_panel(), {'preset': '1/2 POT'}, A.RAISE) == (180, 760)
    assert AV.panel_size_click(_panel(), {'preset': '1 POT'}, A.RAISE) == (500, 760)


def test_panel_size_all_in():
    assert AV.panel_size_click(_panel(), {}, A.ALL_IN) == (620, 760)   # all_in (520,560)


def test_panel_size_abstem_quando_slot_nao_detectado():
    p = _panel(); p['targets'].pop('preset_1')
    assert AV.panel_size_click(p, {'preset': '3X'}, A.RAISE) is None   # pediu 3X mas slot 1 ausente -> None
    assert AV.panel_size_click(_panel(), {'preset': '5X'}, A.RAISE) is None  # preset desconhecido
    assert AV.panel_size_click(_panel(), {}, A.RAISE) is None          # RAISE sem preset -> sem clique de size


def test_panel_size_abstem_fora_do_painel():
    assert AV.panel_size_click(_bar(), {'preset': '2X'}, A.RAISE) is None
    assert AV.panel_size_click(None, {'preset': '2X'}, A.RAISE) is None
    p = _panel(); p.pop('roi')
    assert AV.panel_size_click(p, {'preset': '2X'}, A.RAISE) is None


# ---- panel_confirm_click ----------------------------------------------------------------------
def test_panel_confirm_click():
    assert AV.panel_confirm_click(_panel()) == (800, 760)   # confirm (700,560)
    p = _panel(); p['targets'].pop('confirm')
    assert AV.panel_confirm_click(p) is None
    assert AV.panel_confirm_click(_bar()) is None
    assert AV.panel_confirm_click(None) is None


# ---- column_from_bar (coluna derivada da barra LIMPA, anti-conflation) ------------------------
def _bar_boxes(centers, state='ACTION_BAR', w=1000):
    return {'state': state, 'confident': len(centers) == 3, 'roi': (0, 0, w, 800),
            'boxes': [{'box': [0, 0, 10, 10], 'color': 'green', 'center': (float(cx), 560.0)}
                      for cx in centers]}


def test_column_from_bar_mesa_esquerda_e_direita():
    assert AV.column_from_bar(_bar_boxes([200, 275, 350]), 2) == 0   # cluster na metade ESQ -> col 0
    assert AV.column_from_bar(_bar_boxes([650, 725, 800]), 2) == 1   # cluster na metade DIR -> col 1


def test_column_from_bar_recusa_bet_panel():
    # painel (>=4 botões) pode ser as 2 mesas tiladas SOMADAS -> NUNCA deriva coluna (misclick = bust)
    assert AV.column_from_bar(_bar_boxes([100, 300, 700, 900], state='BET_PANEL'), 2) is None


def test_column_from_bar_recusa_conflation_espalhada():
    assert AV.column_from_bar(_bar_boxes([150, 850]), 2) is None     # botões nas 2 metades -> ambíguo -> None


def test_column_from_bar_degenera_1_mesa():
    assert AV.column_from_bar(_bar_boxes([400, 500, 600]), 1) == 0


def test_column_from_bar_sem_roi_ou_poucos_boxes():
    d = _bar_boxes([200, 300]); d.pop('roi')
    assert AV.column_from_bar(d, 2) is None
    assert AV.column_from_bar(_bar_boxes([200]), 2) is None          # <2 boxes
    assert AV.column_from_bar(None, 2) is None
    assert AV.column_from_bar(_bar_boxes([200, 300]), 0) == 0        # n_cols<=1 clampa p/ 1 mesa


# ---- detecção POR COLUNA (anti-conflation no tiling) ------------------------------------------
def test_pick_active_column_unica():
    dets = [{'col': 0, 'state': 'NONE'}, {'col': 1, 'state': 'ACTION_BAR', 'confident': True}]
    col, d = AV.pick_active_column(dets)
    assert col == 1 and d['state'] == 'ACTION_BAR'


def test_pick_active_column_zero_ou_multiplas_abstem():
    assert AV.pick_active_column([{'col': 0, 'state': 'NONE'}, {'col': 1, 'state': 'NONE'}]) == (None, None)
    # 2 mesas pedindo ação ao mesmo tempo sem binder p/ desempatar -> ABSTÉM (nunca chuta)
    assert AV.pick_active_column([{'col': 0, 'state': 'ACTION_BAR'},
                                  {'col': 1, 'state': 'BET_PANEL'}]) == (None, None)
    assert AV.pick_active_column([]) == (None, None)


def test_pick_active_column_bet_panel_unico_vale():
    col, d = AV.pick_active_column([{'col': 0, 'state': 'BET_PANEL'}, {'col': 1, 'state': 'NONE'}])
    assert col == 0


def test_detect_action_columns_smoke_estrutura_e_offset():
    import numpy as np
    img = np.zeros((400, 800, 3), dtype=np.uint8)   # preto -> nenhuma mesa mostra botão
    dets = AV.detect_action_columns(img, 2)
    assert len(dets) == 2
    assert [d['col'] for d in dets] == [0, 1]
    assert all(d['state'] == 'NONE' for d in dets)   # sem conflation inventada


# ---- mapa de slots ----------------------------------------------------------------------------
def test_preset_slot_mapa():
    assert AV._PRESET_SLOT == {'2X': 0, '3X': 1, '4X': 2, '1/2 POT': 0, '2/3 POT': 1, '1 POT': 2}


if __name__ == '__main__':
    for name in list(globals()):
        if name.startswith('test_') and callable(globals()[name]):
            globals()[name]()
            print('OK', name)
    print('TODOS PASSARAM')
