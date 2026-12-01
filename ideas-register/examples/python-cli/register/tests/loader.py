"""Imports the `ideas` script (no .py suffix) as a module."""
import importlib.machinery
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name="ideas_tool"):
    loader = importlib.machinery.SourceFileLoader(name, str(ROOT / "ideas"))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod
