# -*- coding: utf-8 -*-
"""Run the author's bounded Sage-Husa comparison with a stubbed matplotlib.

The runtime python has numpy but no matplotlib. We install an import hook that
answers every ``matplotlib*`` import with permissive no-op stubs, then execute
the original analysis script and capture whatever it prints.
"""
import importlib.abc
import importlib.machinery
import importlib.util
import sys
import types


class _Any:
    def __getattr__(self, k):
        return _Any()

    def __call__(self, *a, **k):
        return _Any()

    def __iter__(self):
        return iter(())

    def __getitem__(self, k):
        return _Any()

    def __setitem__(self, k, v):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __mro_entries__(self, bases):
        return (object,)

    def __mul__(self, o):
        return self

    __rmul__ = __mul__

    def __add__(self, o):
        return self

    __radd__ = __add__

    def __len__(self):
        return 0

    def __bool__(self):
        return True


class _StubModule(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Any()


class _Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "matplotlib" or fullname.startswith("matplotlib."):
            return importlib.machinery.ModuleSpec(fullname, self)
        return None

    def create_module(self, spec):
        return _StubModule(spec.name)

    def exec_module(self, module):
        return None


sys.meta_path.insert(0, _Finder())

for name in ("matplotlib", "matplotlib.pyplot", "matplotlib.lines",
             "matplotlib.ticker", "matplotlib.colors", "matplotlib.patches",
             "matplotlib.gridspec", "matplotlib.legend", "matplotlib.transforms"):
    sys.modules.pop(name, None)

# Pre-register the package and its common submodules so that
# ``import matplotlib.pyplot as plt`` and ``from matplotlib.lines import X``
# both resolve without touching the real (absent) package.
_pkg = _StubModule("matplotlib")
_pkg.__path__ = []
sys.modules["matplotlib"] = _pkg
for _sub in ("pyplot", "lines", "ticker", "colors", "patches", "gridspec",
             "legend", "transforms"):
    _m = _StubModule("matplotlib." + _sub)
    sys.modules["matplotlib." + _sub] = _m
    setattr(_pkg, _sub, _m)

target = sys.argv[1]
spec = importlib.util.spec_from_file_location("bounded_compare", target)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
mod.main()
