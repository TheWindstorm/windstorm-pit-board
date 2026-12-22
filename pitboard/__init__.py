"""Windstorm Pit Board."""
import sys

__version__ = "0.1.7-dev"

_program = sys.modules.get("__main__")
if getattr(_program, "HANDED", None) is not None and hasattr(_program, "keep_named"):    # P86: the launcher, run as a
    from . import compiled                                                               # program, and nothing else
    compiled.on(__path__[0], _program._home(), _program._link, sys.argv[1:2] in (['status'], ['hook']))
