# Runtime hook (PyInstaller): em modo WINDOWED (console=False) o sys.stdout/stderr ficam None,
# e qualquer print(...) do app levantaria AttributeError. Aqui garantimos um sink seguro (devnull)
# ANTES de qualquer código do app rodar, mantendo ZERO console (LEI instalação profissional) sem
# quebrar os prints de log espalhados. Os logs "de verdade" já vão p/ arquivos em logs/.
import sys, os


class _NullWriter:
    def write(self, *a, **k):
        return 0
    def flush(self, *a, **k):
        pass
    def isatty(self):
        return False


def _ensure(stream_name):
    s = getattr(sys, stream_name, None)
    if s is None:
        try:
            setattr(sys, stream_name, open(os.devnull, "w", encoding="utf-8"))
        except Exception:
            setattr(sys, stream_name, _NullWriter())


_ensure("stdout")
_ensure("stderr")
