"""Windstorm Pit Board."""
import sys

__version__ = "0.1.7-dev"

_program = sys.modules.get("__main__")
if getattr(_program, "HANDED", None) is not None and all(hasattr(_program, n) for n in ("keep_named", "_home", "_link")):
    from . import compiled           # P86: this launcher, run as a program, and nothing else. P363: an earlier version's
    #                                  launcher starts this code too, and has not every name asked for here
    compiled.on(__path__[0], _program._home(), _program._link, sys.argv[1:2] in (['status'], ['hook']))
# P417: the last line of __init__.py.
