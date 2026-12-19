"""P79 (G20.3): one way for a test to change the modes of a folder tree it made."""
import os
import stat


def chmod_folders(top, mode):
    """Set `mode` on `top` and on every folder under it. A link is skipped and never followed, whatever it points to
    (`os.chmod` follows a link, so a link in the tree would change the folder it points to): each path is read with
    lstat first, and the walk goes into real folders only. A `top` that is a link, or is not there, changes nothing.
    Returns the folders changed."""
    top = os.fspath(top)
    try:
        if not stat.S_ISDIR(os.lstat(top).st_mode):
            return []
    except OSError:
        return []
    done = []
    for d, dirs, _ in os.walk(top, topdown=False, followlinks=False):   # deepest first: a mode that shuts a folder
        for n in dirs:                                                 # never hides what is under it from the walk
            p = os.path.join(d, n)
            if stat.S_ISDIR(os.lstat(p).st_mode):
                os.chmod(p, mode)
                done.append(p)
    os.chmod(top, mode)
    return done + [top]


def chmod_files(top, mode):
    """Set `mode` on every plain file under `top` (P287's home that cannot be written). A link is skipped and never
    followed, as in chmod_folders; the walk goes into real folders only. Returns the files changed."""
    top = os.fspath(top)
    try:
        if not stat.S_ISDIR(os.lstat(top).st_mode):
            return []
    except OSError:
        return []
    done = []
    for d, _, files in os.walk(top, followlinks=False):
        for n in files:
            p = os.path.join(d, n)
            if stat.S_ISREG(os.lstat(p).st_mode):
                os.chmod(p, mode)
                done.append(p)
    return done
