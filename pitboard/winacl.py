"""P267 (G2.1): who else may write in a folder or file on Windows, read from its access list, as setup.who_can_write
reads the mode on Linux and macOS. Reads only; sets nothing. Windows gives the list (GetNamedSecurityInfoW); what it
says is worked out here from its bytes, so that part is the same on every system.

The folders above are not asked: by default Windows lets every user pass a folder that is closed to them on the way to
a file it names (the bypass traverse checking privilege), so the file's own list decides."""
import functools
import os
import struct

from . import leave

EVERYONE, OWNER_RIGHTS = "S-1-1-0", "S-1-3-4"
# SYSTEM, the Administrators group and Windows' own installer: as root on Linux and macOS, never "another account"
MACHINE = {"S-1-5-18", "S-1-5-32-544", "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464"}
APPS = "S-1-15-"                    # an app's own entry: it narrows what an app of an account may do, never an account
# write or add a file, append or add a folder, delete a child, delete, change the list, take the ownership, and
# GENERIC_WRITE, GENERIC_ALL
WRITES = 0x2 | 0x4 | 0x40 | 0x10000 | 0x40000 | 0x80000 | 0x40000000 | 0x10000000
INHERIT_ONLY = 0x08                 # for what is made in the folder, not for the folder


def sid_text(b):
    return "-".join(["S", str(b[0]), str(int.from_bytes(b[2:8], "big"))]
                    + [str(n) for n in struct.unpack_from(f"<{b[1]}I", b, 8)])


def entries(raw):
    """[(0 allow or 1 deny, flags, rights, sid)] of an access list's bytes, in its own order. Another kind of entry (an
    audit, an object's, a conditional deny) gives no account a right to a file; a conditional allow (9) is an allow."""
    out, at = [], 8
    for _ in range(struct.unpack_from("<H", raw, 4)[0]):
        kind, flags, size, mask = struct.unpack_from("<BBHI", raw, at)
        if kind in (0, 1, 9):
            out.append((kind % 9, flags, mask, sid_text(raw[at + 8:at + size])))
        at += size
    return out


def who(owner, listed, mine):
    """The accounts and groups, by SID, other than this account and the machine's administrators, that the list lets
    write. None: no list, which lets everyone in. Windows takes the entries in order, so a right denied to that SID or
    to everyone before it is allowed is not given. An owner may always change the list, unless it has an entry for the
    owner's rights."""
    if listed is None:
        return [EVERYONE]
    here = [e for e in listed if not e[1] & INHERIT_ONLY]
    if not any(sid == OWNER_RIGHTS for _, _, _, sid in here):
        here.insert(0, (0, 0, 0x40000, owner))
    denied, found = {}, set()
    for kind, _, mask, sid in here:
        sid = owner if sid == OWNER_RIGHTS else sid
        if kind == 1:
            denied[sid] = denied.get(sid, 0) | mask
            continue
        given = mask & ~denied.get(sid, 0) & ~denied.get(EVERYONE, 0)
        if given & WRITES and sid != mine and sid not in MACHINE and not sid.startswith(APPS):
            found.add(sid)
    return sorted(found)


@functools.lru_cache(maxsize=1)
def _api():
    import ctypes
    from ctypes import wintypes as w
    a, k = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    p = ctypes.POINTER(ctypes.c_void_p)
    a.GetNamedSecurityInfoW.argtypes = [w.LPCWSTR, ctypes.c_int, w.DWORD, p, p, p, p, p]
    a.GetNamedSecurityInfoW.restype = w.DWORD
    a.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
    a.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
    a.LookupAccountSidW.argtypes = [w.LPCWSTR, ctypes.c_char_p, w.LPWSTR, ctypes.POINTER(w.DWORD), w.LPWSTR,
                                    ctypes.POINTER(w.DWORD), ctypes.POINTER(ctypes.c_int)]
    k.GetCurrentProcess.restype = w.HANDLE
    k.CloseHandle.argtypes = [w.HANDLE]
    k.LocalFree.argtypes, k.LocalFree.restype = [ctypes.c_void_p], ctypes.c_void_p
    return ctypes, w, a, k


def _sid_at(ctypes, at):
    return sid_text(ctypes.string_at(at, 8 + 4 * ctypes.string_at(at, 2)[1]))


def read(path):
    """(the owner's SID, the list's entries or None where there is no list) as Windows keeps them; OSError when it
    does not give them."""
    if os.name != "nt":
        raise OSError(0, "no Windows here")
    ctypes, _, a, k = _api()
    owner, dacl, whole = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    err = a.GetNamedSecurityInfoW(os.path.abspath(path), 1, 1 | 4, ctypes.byref(owner), None, ctypes.byref(dacl), None,
                                  ctypes.byref(whole))         # SE_FILE_OBJECT; the owner's and the list's information
    if err:
        raise ctypes.WinError(err)
    try:
        size = struct.unpack("<H", ctypes.string_at(dacl.value + 2, 2))[0] if dacl.value else 0
        return _sid_at(ctypes, owner.value), entries(ctypes.string_at(dacl.value, size)) if size else None
    finally:
        k.LocalFree(whole)


@functools.lru_cache(maxsize=1)
def _open_api():
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    k.CreateFileW.restype = w.HANDLE
    k.CloseHandle.argtypes = [w.HANDLE]
    return ctypes, w, k


def may_write(path):
    """P374: may this process add files and folders in this folder, or write this file? Asked of Windows by opening it
    for that right alone and closing it: nothing is made and no date moves. True, False (access denied, or a disk that
    is write protected), or None where Windows gave another answer: that is not asked, never a yes."""
    try:
        ctypes, w, k = _open_api()
        folder = os.path.isdir(path)
        # add a file | add a folder, or write; every sharing; it must be there; a folder may be opened
        h = k.CreateFileW(os.path.abspath(path), 0x2 | (0x4 if folder else 0), 1 | 2 | 4, None, 3, 0x02000000, None)
        if h not in (None, w.HANDLE(-1).value):
            k.CloseHandle(h)
            return True
        return False if ctypes.get_last_error() in (5, 19) else None
    except (OSError, AttributeError, ImportError, ValueError):
        return None


def me():
    """This account's SID, from the process's own token."""
    if os.name != "nt":
        raise OSError(0, "no Windows here")
    ctypes, w, a, k = _api()
    token, buf, n = w.HANDLE(), ctypes.create_string_buffer(256), w.DWORD()
    if not a.OpenProcessToken(k.GetCurrentProcess(), 8, ctypes.byref(token)):                     # TOKEN_QUERY
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not a.GetTokenInformation(token, 1, buf, len(buf), ctypes.byref(n)):                   # TokenUser
            raise ctypes.WinError(ctypes.get_last_error())
        return _sid_at(ctypes, ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0])
    finally:
        k.CloseHandle(token)


def name(sid):
    """The account's or group's name as Windows says it, else the SID itself."""
    try:
        ctypes, w, a, _ = _api()
        _, rev, auth, *subs = sid.split("-")
        raw = bytes([int(rev), len(subs)]) + int(auth).to_bytes(6, "big") + struct.pack(f"<{len(subs)}I", *map(int, subs))
        n, d = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(256)
        kind = ctypes.c_int()
        if a.LookupAccountSidW(None, raw, n, ctypes.byref(w.DWORD(256)), d, ctypes.byref(w.DWORD(256)), ctypes.byref(kind)):
            return f"{d.value}\\{n.value}" if d.value else n.value
    except (OSError, AttributeError, ImportError, ValueError):
        pass
    return sid


def under(top):
    """(the path and everything in it, the folders that could not be listed); a link is named by nobody and never
    gone into (P324)."""
    out, unread = ([top] if os.path.lexists(top) and not leave._linked(top) else []), []
    if out and os.path.isdir(top):
        for d, dirs, files in os.walk(top, onerror=lambda e: unread.append(e.filename or top)):
            own = [n for n in sorted(dirs) + sorted(files) if not leave._linked(os.path.join(d, n))]
            dirs[:] = [n for n in dirs if n in own]
            out += [os.path.join(d, n) for n in own]
    return out, unread


def others(top):
    """(the paths others may write, who, the paths whose list could not be read) at `top` and in it."""
    try:
        paths, unread = under(os.path.realpath(top) if leave._linked(top) else top)
        mine = me() if paths else None
    except OSError:
        return [], [], [top]
    found, sids = [], set()
    for p in paths:
        try:
            got = who(*read(p), mine)
        except FileNotFoundError:                             # gone since it was listed
            continue
        except OSError:
            if p not in unread:
                unread.append(p)
            continue
        if got:
            found.append(p)
            sids.update(got)
    return found, sorted(sids), unread


def not_mine(paths):
    """P268: ([(path, its owner's SID)] of these paths and every folder above each, where the owner is neither this
    account nor the machine's own (SYSTEM, the administrators, Windows' installer), the paths whose owner could not be
    read). An owner may always change the list, whatever it says. Each path is asked once; one that is gone is
    neither."""
    found, unread, seen, mine = [], [], set(), None
    for path in paths:
        chain, p = [], os.path.abspath(path)
        while p not in seen:
            seen.add(p)
            chain.append(p)
            p = os.path.dirname(p)
        for p in chain:
            try:
                mine = mine or me()
                owner = read(p)[0]
            except FileNotFoundError:
                continue
            except OSError:
                unread.append(p)
                continue
            if owner != mine and owner not in MACHINE:
                found.append((p, owner))
    return found, unread


def closing(top, sids):
    """The one command that takes those accounts off and keeps this one: the inherited entries become the folder's
    own, this account is given full rights by name, and the others' rights are removed."""
    tree = os.path.isdir(top)
    return (f'icacls "{os.path.normpath(top)}" /inheritance:d /grant "*{me()}:{"(OI)(CI)" if tree else ""}F" /remove:g '
            + " ".join(f'"*{s}"' for s in sids) + (" /t" if tree else "") + " /c")
# P417: the last line of winacl.py.
