"""F49-conserto — CAMINHO DE CLIQUE PRÓPRIO DO CHECK (suprema_action_vision.check_click).

Prova que o CHECK pós-flop deixou de ser a única ação passiva órfã de rota por visão: antes ele só
executava pela rota GEOMÉTRICA que exige COLUNA (band_mode/tiling sem coluna -> ABSTÉM = timeout =
sit-out, §3.1 do diagnóstico F49). Agora `check_click` dá ao check o MESMO alvo físico do call (o
botão verde central 'Passar'='Pagar'), INDEPENDENTE DE COLUNA.

Dets SINTÉTICOS (as capturas PNG de logs/click_shots são gitignored/ausentes nesta worktree) —
mesmo estilo de test_route_none_sem_barra_ou_sem_confianca. PURO, offline.
"""
import suprema_action_vision as AV
import suprema_act as A


def _bar_det(roi=(0, 0, 1000, 1700), fold=(185, 1600), call=(500, 1600), raise_=(815, 1600),
             confident=True):
    """ACTION_BAR confiante (3 botões): fold esq, call/check centro verde, raise dir."""
    return {'state': 'ACTION_BAR', 'confident': confident,
            'targets': {'fold': fold, 'call': call, 'raise': raise_}, 'roi': roi}


# ---- check_click: rota própria do check ---------------------------------------------------------
def test_check_click_devolve_botao_central_somando_roi():
    det = _bar_det(roi=(1000, 500, 1000, 1700))
    # o check cai no botão CENTRAL (o mesmo 'call'/verde), com o offset do ROI somado
    assert AV.check_click(det) == (int(round(1000 + 500)), int(round(500 + 1600)))


def test_check_click_e_o_MESMO_ponto_que_call():
    """O 'Passar' é FISICAMENTE o mesmo botão do 'Pagar' — a rota do check tem de pousar no MESMO
    pixel que route_click_screen(call). É daí que ela herda a robustez validada do fold/call."""
    det = _bar_det(roi=(0, 0, 1000, 1700))
    assert AV.check_click(det) == AV.route_click_screen(det, A.CALL)


def test_check_click_independe_de_coluna_TILING_direita():
    """CRÍTICO (o buraco que o conserto fecha): com a barra DESLOCADA p/ a coluna direita (tiling),
    o check roteia para a DIREITA — sem depender de coluna/geometria, como fold/call já faziam."""
    w = 1000
    det = _bar_det(roi=(0, 0, w * 2, 1700), fold=(w + 185, 1600), call=(w + 500, 1600),
                   raise_=(w + 815, 1600))
    cx, _cy = AV.check_click(det)
    assert cx > w, "check deveria rotear p/ a coluna DIREITA (x=%s, w=%s)" % (cx, w)


def test_check_click_none_sem_barra_ou_sem_confianca_ou_sem_call():
    assert AV.check_click(None) is None
    assert AV.check_click({'state': 'NONE', 'targets': {}, 'confident': False}) is None
    # ACTION_BAR não-confiante (2 botões) -> não arrisca (cai no caminho antigo, nunca pior que hoje)
    assert AV.check_click({'state': 'ACTION_BAR', 'confident': False,
                           'targets': {'fold': (1, 1), 'call': (2, 2)}, 'roi': (0, 0, 9, 9)}) is None
    # BET_PANEL aberto -> None (clique único cairia num preset; preclick_allows já barra, dupla trava)
    assert AV.check_click({'state': 'BET_PANEL', 'confident': True,
                           'targets': {'call': (2, 2)}, 'roi': (0, 0, 9, 9)}) is None
    # ACTION_BAR confiante mas sem alvo 'call' detectado -> None
    assert AV.check_click({'state': 'ACTION_BAR', 'confident': True,
                           'targets': {'fold': (1, 1), 'raise': (3, 3)}, 'roi': (0, 0, 9, 9)}) is None
    # sem roi -> None (não há como somar o offset de tela)
    assert AV.check_click({'state': 'ACTION_BAR', 'confident': True,
                           'targets': {'call': (2, 2)}}) is None


# ---- contrato do worker: com e sem coluna, o check SEMPRE tem rota de clique --------------------
def test_route_click_screen_ainda_ignora_check():
    """route_click_screen segue só FOLD/CALL — o check tem rota PRÓPRIA, não entra nela (contrato
    preservado; raise/all_in continuam fora por serem multi-passo)."""
    det = _bar_det()
    assert AV.route_click_screen(det, A.CHECK) is None
    assert AV.route_click_screen(det, A.RAISE) is None
    assert AV.route_click_screen(det, A.ALL_IN) is None
    assert AV.route_click_screen(det, A.FOLD) is not None
    assert AV.route_click_screen(det, A.CALL) is not None


def test_check_sempre_clica_com_e_sem_coluna():
    """Simula o ramo do worker (suprema_agente ~294-317): _routed = route_click_screen(check) é
    None; o conserto tenta check_click. COM coluna (ri_eff != None) OU SEM coluna (band_mode,
    ri_eff None), com uma barra confiante o check NUNCA abstém — sempre há ponto de clique.
    Antes: sem coluna -> _routed None e ri_eff None -> ABSTÉM (timeout)."""
    det = _bar_det()

    def worker_tem_clique(det, ri_eff):
        _routed = AV.route_click_screen(det, A.CHECK)          # só fold/call -> None p/ check
        if _routed is None and A.CHECK == A.CHECK:             # ramo F49-conserto
            _routed = AV.check_click(det)
        # portão de abstenção do worker (linha 314): abstém SÓ se nem rota nem coluna
        abstem = (_routed is None and ri_eff is None)
        return not abstem

    assert worker_tem_clique(det, ri_eff=0) is True            # COM coluna
    assert worker_tem_clique(det, ri_eff=None) is True         # SEM coluna (band_mode/tiling)
    # contraprova: SEM o conserto (só route_click_screen), sem coluna o check ABSTERIA
    _routed_sem_fix = AV.route_click_screen(det, A.CHECK)
    assert (_routed_sem_fix is None and None is None) is True  # abstenção antiga confirmada
