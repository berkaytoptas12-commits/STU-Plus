"""Who can read a file: does its permission list let whole crowds in?

The organization file may hold the shared API key in plain text (techrag.org); the folder's permissions are all that
protects it, and nobody looks at them when ticking a box. ``crowds`` names the groups that hold everybody and may read the
file, so that the admin is told in words. Only the file's own permission list is read - a network share may be narrower than
that, never wider - and nothing is changed.
"""

from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Optional

log = logging.getLogger("techrag.readers")

EVERYONE, SIGNED_IN, USERS, DOMAIN_USERS = "everyone", "authenticated", "users", "domain_users"
# as a security descriptor writes them: an abbreviation or the identifier itself
_CROWDS = {"WD": EVERYONE, "S-1-1-0": EVERYONE, "AN": EVERYONE, "S-1-5-7": EVERYONE, "AU": SIGNED_IN, "S-1-5-11": SIGNED_IN,
           "IU": SIGNED_IN, "S-1-5-4": SIGNED_IN, "NU": SIGNED_IN, "S-1-5-2": SIGNED_IN, "BU": USERS, "S-1-5-32-545": USERS,
           "DU": DOMAIN_USERS}
_DOMAIN_USERS_SID = re.compile(r"S-1-5-21-\d+-\d+-\d+-513")
_ORDER = (EVERYONE, SIGNED_IN, DOMAIN_USERS, USERS)
_READ_BITS = 0x1 | 0x10000000 | 0x80000000      # read data, generic all, generic read
_READ_NAMES = {"FA", "FR", "GA", "GR", "CC"}


def _reads(rights: str) -> bool:
    if rights.lower().startswith("0x"):
        return bool(int(rights, 16) & _READ_BITS)
    return any(rights[i:i + 2] in _READ_NAMES for i in range(0, len(rights), 2))


def crowds_of(sddl: str) -> list[str]:
    """The crowds a security descriptor ("D:AI(A;ID;FA;;;BA)(A;;0x1200a9;;;BU)") lets read; a file without a permission
    list is open to everyone."""
    dacl = re.search(r"D:(?P<flags>[A-Z_]*)(?P<aces>(?:\([^()]*\))*)", sddl)
    if dacl is None or "NO_ACCESS_CONTROL" in dacl.group("flags"):
        return [EVERYONE]
    allowed: set[str] = set()
    denied: set[str] = set()
    for ace in re.findall(r"\(([^()]*)\)", dacl.group("aces")):
        kind, flags, rights, _, _, sid = (ace.split(";") + [""] * 6)[:6]
        crowd = DOMAIN_USERS if _DOMAIN_USERS_SID.fullmatch(sid) else _CROWDS.get(sid)
        if crowd is None or "IO" in [flags[i:i + 2] for i in range(0, len(flags), 2)] or not _reads(rights):
            continue
        if kind == "D" and crowd not in allowed:        # Windows takes the first entry that decides
            denied.add(crowd)
        elif kind == "A" and crowd not in denied:
            allowed.add(crowd)
    if EVERYONE in denied:
        return []
    return [c for c in _ORDER if c in allowed]


def _descriptor(path: str) -> str:
    """The file's permission list as text (Windows)."""
    import ctypes
    from ctypes import wintypes

    adv, kernel = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    pointer = ctypes.c_void_p
    adv.GetNamedSecurityInfoW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD, pointer, pointer, pointer, pointer,
                                          ctypes.POINTER(pointer)]
    adv.GetNamedSecurityInfoW.restype = wintypes.DWORD
    adv.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [pointer, wintypes.DWORD, wintypes.DWORD,
                                                                         ctypes.POINTER(pointer), pointer]
    adv.ConvertSecurityDescriptorToStringSecurityDescriptorW.restype = wintypes.BOOL
    kernel.LocalFree.argtypes, kernel.LocalFree.restype = [pointer], pointer
    sd, text = pointer(), pointer()
    code = adv.GetNamedSecurityInfoW(path, 1, 4, None, None, None, None, ctypes.byref(sd))     # a file's DACL
    if code:
        raise OSError(code, "GetNamedSecurityInfo")
    try:
        if not adv.ConvertSecurityDescriptorToStringSecurityDescriptorW(sd, 1, 4, ctypes.byref(text), None):
            raise OSError(ctypes.get_last_error(), "ConvertSecurityDescriptor")
        try:
            return ctypes.wstring_at(text.value)
        finally:
            kernel.LocalFree(text)
    finally:
        kernel.LocalFree(sd)


def crowds(path: str | Path) -> Optional[list[str]]:
    """[] when no crowd may read the file, None when it cannot be found out (never "it is safe")."""
    try:
        if os.name == "nt":
            return crowds_of(_descriptor(str(path)))
        return [EVERYONE] if os.stat(path).st_mode & 0o004 else []
    except Exception as exc:
        log.warning("the permissions of the organization file could not be read: %s", exc.__class__.__name__)
        return None
