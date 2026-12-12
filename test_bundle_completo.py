"""COMPLETUDE DO BUNDLE congelado (PyInstaller) — gate de entrega.

Degrau 1 (roda AGORA, sem build): PARIDADE COM O SPEC. Parseia `nvt_unificado.spec` do
disco e confere que cada recurso de `bundle_manifest.REQUIRED` tem um `datas` que o
depositaria EXATAMENTE no path servido que o codigo congelado vai procurar. Pega regressao
de spec (itens #1-#8 da varredura) sem precisar buildar.

Degrau 2 (GATED/pulado sem build): POS-BUILD REAL. Contra
`dist\\Henrique\\_internal\\...`, confere o arquivo fisico. Desenhado mas SKIPPED se nao
houver build (NAO rebuilda nada aqui — o rebuild e passo posterior, sob gate da Camille).

LEI "validar no artefato que RODA": o path esperado vem da MESMA regra de resolucao do
runtime (bundle_manifest), nao de uma nocao propria do teste.
"""
import ast
import fnmatch
import os

import pytest

import bundle_manifest

_HERE = os.path.dirname(os.path.abspath(__file__))
_SPEC = os.path.join(_HERE, "nvt_unificado.spec")
_DIST_INTERNAL = os.path.join(_HERE, "dist", "Henrique", "_internal")


# ----------------------------- parsing do spec -----------------------------
def _parse_spec_datas(spec_path):
    """Extrai a lista `datas` (tuplas literais (src, dest)) do spec via AST, SEM executar
    o spec (que importaria PyInstaller e chamaria Analysis/EXE). Pega o literal da atribuicao
    `datas = [...]` e, best-effort, `datas.append((...))` com tuplas literais de strings."""
    with open(spec_path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), filename=spec_path)
    pairs = []

    def _lit_tuple(node):
        try:
            val = ast.literal_eval(node)
        except Exception:
            return None
        if isinstance(val, tuple) and len(val) == 2 and all(isinstance(x, str) for x in val):
            return val
        return None

    for node in ast.walk(tree):
        # datas = [ (src, dest), ... ]
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == "datas" and isinstance(node.value, ast.List):
                    for elt in node.value.elts:
                        t = _lit_tuple(elt)
                        if t:
                            pairs.append(t)
        # datas.append((src, dest))  — best-effort (ignora os com variaveis)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "append" and isinstance(node.func.value, ast.Name) \
                and node.func.value.id == "datas" and node.args:
            t = _lit_tuple(node.args[0])
            if t:
                pairs.append(t)
    return pairs


def _norm(p):
    return p.replace("\\", "/").strip("/")


def _spec_deposits_file(served, datas):
    """True se algum `datas` (src, dest) depositaria um arquivo exatamente em `served`
    (relativo a _internal). Espelha a semantica do PyInstaller: file-src -> dest/basename;
    dir-src -> dest/<relpath dentro do src> se o arquivo existir no src."""
    served = _norm(served)
    for src, dest in datas:
        dest_n = "" if dest in (".", "") else _norm(dest)
        src_norm = _norm(src)
        base = os.path.basename(src_norm)
        src_abs = src if os.path.isabs(src) else os.path.join(_HERE, *src_norm.split("/"))
        # file-src depositado em dest/base
        dep = base if not dest_n else dest_n + "/" + base
        if dep == served:
            return True
        # dir-src: served sob dest_n e o arquivo existe dentro do diretorio fonte
        prefix = (dest_n + "/") if dest_n else ""
        if os.path.isdir(src_abs) and served.startswith(prefix):
            rel = served[len(prefix):]
            if rel and os.path.exists(os.path.join(src_abs, *rel.split("/"))):
                return True
    return False


def _spec_glob_count(served_dir, pattern, datas):
    """Conta quantos arquivos casando `pattern` o spec depositaria em `served_dir`,
    via um datas de DIRETORIO cujo dest == served_dir. -1 se nao houver tal deposito."""
    served_dir = _norm(served_dir)
    for src, dest in datas:
        dest_n = "" if dest in (".", "") else _norm(dest)
        src_norm = _norm(src)
        src_abs = src if os.path.isabs(src) else os.path.join(_HERE, *src_norm.split("/"))
        if dest_n == served_dir and os.path.isdir(src_abs):
            return len(fnmatch.filter(os.listdir(src_abs), pattern))
    return -1


# ----------------------------- fixtures -----------------------------
@pytest.fixture(scope="module")
def spec_datas():
    assert os.path.exists(_SPEC), f"spec ausente (GITIGNORED): {_SPEC}"
    pairs = _parse_spec_datas(_SPEC)
    assert pairs, "nao consegui extrair `datas` do spec"
    return pairs


# ----------------------------- DEGRAU 1: paridade com o spec (SEM build) -----------------------------
def test_spec_parity_todos_arquivos(spec_datas):
    """Cada arquivo-semente do manifesto tem um `datas` que o deposita no path servido certo."""
    faltando = []
    for served in bundle_manifest.all_required_files():
        if not _spec_deposits_file(served, spec_datas):
            faltando.append(served)
    assert not faltando, (
        "Recursos do manifesto SEM datas correspondente no spec (path servido esperado):\n  - "
        + "\n  - ".join(faltando)
    )


def test_spec_parity_globs(spec_datas):
    """Cada diretorio-glob do manifesto e depositado e satisfaz a contagem minima na FONTE."""
    problemas = []
    for served_dir, pattern, minimo in bundle_manifest.all_globs():
        n = _spec_glob_count(served_dir, pattern, spec_datas)
        if n < 0:
            problemas.append(f"{served_dir}: nenhum datas de diretorio com dest={served_dir}")
        elif n < minimo:
            problemas.append(f"{served_dir}: {n} arquivos {pattern} na fonte (< minimo {minimo})")
    assert not problemas, "Paridade de glob falhou:\n  - " + "\n  - ".join(problemas)


# ----------------------------- DEGRAU 2: pos-build real (GATED) -----------------------------
# GATED por OPT-IN explicito: so roda quando o pipeline de empacotamento, DEPOIS de um
# `pyinstaller nvt_unificado.spec` FRESCO, setar NVT_BUNDLE_POSTBUILD=1. Sem esse opt-in o
# teste PULA — assim a suite normal fica verde e um `dist\` ANTIGO/parcial (anterior a estes
# fixes) nao gera falso-negativo. NAO rebuildar aqui (rebuild e passo posterior, gate Camille).
_opt_in = os.environ.get("NVT_BUNDLE_POSTBUILD", "").strip() not in ("", "0", "false", "False")
_have_build = os.path.isdir(_DIST_INTERNAL)
_run_build = _opt_in and _have_build
if _opt_in and not _have_build:
    _reason = f"NVT_BUNDLE_POSTBUILD setado mas sem build em {_DIST_INTERNAL}"
elif not _opt_in:
    _reason = "pos-build gated: defina NVT_BUNDLE_POSTBUILD=1 apos rebuild FRESCO (gate Camille)"
else:
    _reason = ""
_skip_build = pytest.mark.skipif(not _run_build, reason=_reason)


@_skip_build
def test_posbuild_arquivos_presentes():
    """Contra dist\\Henrique\\_internal: todo arquivo-semente existe no path servido."""
    faltando = []
    for served in bundle_manifest.all_required_files():
        if not os.path.exists(os.path.join(_DIST_INTERNAL, *served.split("/"))):
            faltando.append(served)
    assert not faltando, (
        "No bundle, faltam (relativo a _internal):\n  - " + "\n  - ".join(faltando)
    )


@_skip_build
def test_posbuild_globs_contagem():
    """Contra o bundle: cada diretorio-glob existe e satisfaz a contagem minima."""
    problemas = []
    for served_dir, pattern, minimo in bundle_manifest.all_globs():
        d = os.path.join(_DIST_INTERNAL, *served_dir.split("/"))
        if not os.path.isdir(d):
            problemas.append(f"{served_dir}: diretorio ausente no bundle")
            continue
        n = len(fnmatch.filter(os.listdir(d), pattern))
        if n < minimo:
            problemas.append(f"{served_dir}: {n} arquivos {pattern} no bundle (< minimo {minimo})")
    assert not problemas, "Pos-build glob falhou:\n  - " + "\n  - ".join(problemas)
