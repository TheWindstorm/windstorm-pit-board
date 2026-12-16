"""A nested pytest run collects only under its own folder (G20). A shared temp folder can hold an entry of another
account that cannot be read, and a run that collects above its own folder stops on it. an_unreadable_entry_beside
plants such an entry next to a folder for the length of a with block: a link into a folder this account cannot
enter, so reading what the link names fails with a permission error."""
import contextlib
import os
from conftest import make_link


@contextlib.contextmanager
def an_unreadable_entry_beside(folder):
    parent = os.path.dirname(os.path.abspath(os.fspath(folder)))
    locked = os.path.join(parent, "an-entry-of-another-account")
    link = os.path.join(parent, "a-link-into-it")
    os.mkdir(locked)
    try:
        make_link(os.path.join(locked, "inside"), link)
    except BaseException:                                  # a skip (no right to make a link) or a fault: nothing left
        os.rmdir(locked)
        raise
    os.chmod(locked, 0)
    try:
        yield link
    finally:
        os.chmod(locked, 0o700)
        os.unlink(link)
        os.rmdir(locked)
