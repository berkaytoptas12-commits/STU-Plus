"""Copies of the library's index, and the way back to one.

The index holds days of work (page images read by the vision model, embeddings, OCR). A disk fault, a lost network drive in the
middle of a write or a wrong hand can leave it unreadable; the documents are still there, but everything would have to be
processed again. So before a job writes the library, the index is copied into ``yedek`` beside it - at most once a day, only
while it is sound (SQLite's own check runs on the copy), and only the newest copies are kept.

Going back puts a copy in the index's place under the library's lock. The unreadable file is kept under another name: nothing
is deleted here but copies this module made itself.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Optional

from techrag.liblock import LibraryLock

log = logging.getLogger("techrag.backup")

DIR, KEEP, EVERY = "yedek", 2, 20 * 3600        # beside index.sqlite; copies kept; seconds between two of them
_NAME = re.compile(r"index-(\d{8}-\d{6})\.sqlite")
_DAMAGED = ("malformed", "not a database", "file is encrypted", "disk image")


class IndexDamaged(RuntimeError):
    """The index file cannot be read as a database any more."""

    code = "index_damaged"


def is_damage(exc: BaseException) -> bool:
    return isinstance(exc, IndexDamaged) or isinstance(exc, sqlite3.DatabaseError) and any(x in str(exc).lower() for x in _DAMAGED)


def _uri(path: Path) -> str:
    from techrag.store import sqlite_ro_uri

    return sqlite_ro_uri(path)


def _documents(path: Path) -> int:
    with closing(sqlite3.connect(_uri(path), uri=True, timeout=10)) as con:
        return int(con.execute("SELECT COUNT(*) FROM documents").fetchone()[0])


def _files(db_path: Path) -> list[Path]:
    """The copies, newest first."""
    d = Path(db_path).parent / DIR
    return sorted((p for p in d.glob("index-*.sqlite") if _NAME.fullmatch(p.name)), reverse=True) if d.is_dir() else []


def listing(db_path: Path) -> list[dict]:
    out = []
    for p in _files(db_path):
        try:
            when = datetime.strptime(_NAME.fullmatch(p.name).group(1), "%Y%m%d-%H%M%S")
            out.append({"name": p.name, "made": when.astimezone().isoformat(timespec="seconds"), "size": p.stat().st_size, "documents": _documents(p)})
        except (OSError, sqlite3.Error, ValueError):
            continue
    return out


def make(db_path: Path, force: bool = False) -> Optional[Path]:
    """Copy the index; None when there is nothing to copy or a recent copy. IndexDamaged when the index is not sound (the
    copies made before stay as they are)."""
    db_path = Path(db_path)
    if not db_path.is_file():
        return None
    size = db_path.stat().st_size
    folder = db_path.parent / DIR
    try:
        files = _files(db_path)
        if not _documents(db_path) or files and not force and time.time() - files[0].stat().st_mtime < EVERY:
            return None             # (counted first: a file that is no database any more is noticed before every job)
        folder.mkdir(exist_ok=True)
        if shutil.disk_usage(folder).free < 1.5 * size + 200 * 2**20:
            log.warning("no copy of the index: not enough disk space")
            return None
        target = folder / f"index-{datetime.now():%Y%m%d-%H%M%S}.sqlite"
        part = target.with_suffix(".part")
        part.unlink(missing_ok=True)
        t = time.time()
        try:
            with closing(sqlite3.connect(_uri(db_path), uri=True, timeout=30)) as src, closing(sqlite3.connect(str(part))) as dst:
                src.backup(dst, pages=4096)
                dst.execute("PRAGMA journal_mode=DELETE")
                if dst.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise IndexDamaged("the library's index did not pass its integrity check")
            os.replace(part, target)
        finally:
            part.unlink(missing_ok=True)
    except sqlite3.DatabaseError as exc:
        if is_damage(exc):
            raise IndexDamaged(str(exc)) from exc
        raise
    log.info("the index was copied to %s in %.1f s", DIR, time.time() - t)
    for old in _files(db_path)[KEEP:]:
        old.unlink(missing_ok=True)
    return target


def before_writing(db_path: Path) -> None:
    """At the start of a job that writes the library. A copy that cannot be made is no reason not to work; a damaged index is."""
    try:
        make(db_path)
    except IndexDamaged:
        raise
    except (OSError, sqlite3.Error) as exc:
        log.warning("no copy of the index was made: %s: %s", exc.__class__.__name__, exc)


def restore(db_path: Path, name: str) -> str:
    """Put a copy in the index's place. Returns the name the index had there until now is kept under."""
    db_path = Path(db_path)
    source = next((p for p in _files(db_path) if p.name == name), None)
    if source is None:
        raise FileNotFoundError(name)
    with LibraryLock.of(db_path).hold():
        fresh = db_path.with_name("index.sqlite.geri")
        shutil.copyfile(source, fresh)
        with closing(sqlite3.connect(_uri(fresh), uri=True)) as con:
            if con.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                fresh.unlink(missing_ok=True)
                raise IndexDamaged("the copy did not pass its integrity check")
        kept = ""
        if db_path.exists():
            kept = f"index-onceki-{datetime.now():%Y%m%d-%H%M%S}.sqlite"
            for end in ("-wal", "-shm", "-journal"):        # they belong to the file that goes
                side = db_path.with_name(db_path.name + end)
                if side.exists():
                    os.replace(side, db_path.with_name(kept + end))
            os.replace(db_path, db_path.with_name(kept))
        os.replace(fresh, db_path)
    log.warning("the index was replaced by the copy %s; the former one is kept as %s", name, kept)
    return kept
