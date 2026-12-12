"""BLINDAGEM anti-LOBBY (Eduardo 29/11, teste 2 contas ao vivo): no duo (1 mesa por janela), se a janela
está com o LOBBY ABERTO, a MESA fica espremida numa fatia estreita e o clique de ação (fold em frac
0.184 da largura) cai DENTRO da lista de torneios do lobby ("clicando no chat"). O design assume o Lobby
FECHADO (mesa preenche a janela). Esta guarda MEDE a cobertura do FELTRO VERDE: mesa limpa = feltro
preenche a janela; lobby aberto = feltro só numa fatia. Sem mesa cheia -> o agente ABSTÉM (LEI: leitura
ruim não clica; clicar no lobby é pior que abster). PURA/TESTÁVEL (recebe o array RGB). Validada nos
pixels reais: research/suprema_cocos/fixtures/lobby_guard_2911/ (lobby_aberto=0.13 cov, mesa_limpa=0.92).
"""
from __future__ import annotations

MIN_COVERAGE = 0.40      # fração MÍNIMA de colunas com feltro p/ considerar "mesa cheia" (lobby=0.13, limpa=0.92)
MIN_FELT_FRAC = 0.15     # fração MÍNIMA de pixels-feltro na janela (lobby=0.06, limpa=0.62)
_COL_V_FRAC = 0.15       # uma coluna "conta" se >=15% da altura dela é feltro


def felt_coverage(rgb):
    """(coverage, felt_frac, center_x) do FELTRO VERDE no array RGB HxWx3 (ints 0..255). PURA.
    coverage = fração das COLUNAS que têm feltro relevante; felt_frac = fração total de pixels-feltro;
    center_x = centro de massa X (0..1) das colunas com feltro (-1 se nenhuma)."""
    import numpy as np
    a = np.asarray(rgb)
    if a.ndim != 3 or a.shape[2] < 3:
        return 0.0, 0.0, -1.0
    a = a[..., :3].astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    felt = (g > 55) & (g > r + 15) & (g > b + 10) & (r < 150)   # verde do feltro (não lobby azul/branco)
    h, w = felt.shape
    if h == 0 or w == 0:
        return 0.0, 0.0, -1.0
    colfrac = felt.sum(axis=0) / float(h)
    feltcols = colfrac > _COL_V_FRAC
    coverage = float(feltcols.sum()) / float(w)
    felt_frac = float(felt.mean())
    xs = np.where(feltcols)[0]
    center_x = float(xs.mean() / w) if xs.size else -1.0
    return coverage, felt_frac, center_x


def is_clean_table(rgb, *, min_coverage=MIN_COVERAGE, min_felt=MIN_FELT_FRAC):
    """True se a janela mostra uma MESA que preenche (feltro cobre a janela) — seguro p/ clicar.
    False = lobby aberto / mesa espremida / sem feltro -> ABSTER. PURA/TESTÁVEL."""
    cov, felt_frac, _cx = felt_coverage(rgb)
    return cov >= min_coverage and felt_frac >= min_felt


def window_is_clean_table(hwnd, *, _grab=None, _rect=None):
    """Captura a JANELA (client rect) e diz se a mesa preenche (seguro clicar) ou se o lobby está
    aberto (abster). BEST-EFFORT: se não conseguir capturar/medir, devolve True (FAIL-OPEN — não
    congela o bot; a guarda só BLOQUEIA quando VÊ com clareza que a mesa não está cheia)."""
    try:
        import numpy as np
        if _rect is not None:
            left, top, w, h = _rect
        else:
            import suprema_click as C
            left, top, w, h = C.client_rect_screen(hwnd)
        if w <= 0 or h <= 0:
            return True
        if _grab is not None:
            img = _grab(left, top, w, h)
        else:
            from PIL import ImageGrab
            img = ImageGrab.grab(bbox=(left, top, left + w, top + h))
        return is_clean_table(np.asarray(img.convert('RGB')))
    except Exception:
        return True       # não dá p/ medir -> não bloqueia (fail-open)
