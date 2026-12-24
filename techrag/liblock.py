"""One writer at a time: the lock that keeps two computers from writing the same library index together.

The shared library lies on a network folder, and every admin's app can index it. SQLite's own locking is meant for programs on
one computer and is not dependable over a network share; two rescans at once could damage the index. So whoever writes first
puts a small file beside the index (who, on which computer, since when) and renews it while writing; everyone else is told
who is at work instead of writing, too. Reading is not affected.

* ``hold()`` for a whole job (minutes can pass between two documents), ``touch()`` before every single write (Store): the lock
  is taken if it is free and given back a few seconds after the last write.
* A lock that is not renewed any more (the app crashed, the computer lost the network) is taken over after ``STALE`` seconds.
  Its age is measured by the file server's clock only: the computers' clocks may differ.
* Before every write the file is looked at again: a computer that slept while another one took over does not go on writing.
"""

from __future__ import annotations

import atexit
import json
import logging
import os
import platform
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

log = logging.getLogger("techrag.liblock")

FILE = "yaziliyor.lock"             # beside index.sqlite
BEAT, STALE, IDLE = 15.0, 60.0, 8.0


class LibraryBusy(RuntimeError):
    """Somebody else is writing the library now."""

    def __init__(self, owner: dict):
        self.user, self.machine = str(owner.get("user") or "?"), str(owner.get("machine") or "?")
        self.since = str(owner.get("since") or "")
        super().__init__(f"the library is being written by {self.user} on {self.machine} (since {self.since}); try again when it is done")

    def code(self) -> str:
        """For the page, which words it (techrag/web/app.js: libraryBusy)."""
        return "|".join(["library_busy", self.user.replace("|", " "), self.machine.replace("|", " "), self.since])


def _me() -> dict:
    from techrag.admins import current

    try:
        user = current()
    except Exception:
        user = ""
    return {"user": user or "?", "machine": platform.node() or "?"}


class LibraryLock:
    """The lock of one index file; one object per file and process (``of``)."""

    _all: dict[str, "LibraryLock"] = {}
    _guard = threading.Lock()

    @classmethod
    def of(cls, db_path: str | Path) -> "LibraryLock":
        key = os.path.normcase(os.path.abspath(str(db_path)))
        with cls._guard:
            return cls._all.setdefault(key, cls(Path(db_path)))

    def __init__(self, db_path: Path):
        self.path = Path(db_path).with_name(FILE)
        self.token = uuid.uuid4().hex
        self._lock = threading.RLock()
        self._held = False
        self._holds = 0
        self._last = 0.0
        self._since = ""                # when it was taken; renewing it does not change that
        self._beat: Optional[threading.Thread] = None

    # ------------------------------------------------------------------------------------- the file
    def _write(self, fd_or_path) -> None:
        data = json.dumps({"token": self.token, **_me(), "since": self._since})
        if isinstance(fd_or_path, int):
            with os.fdopen(fd_or_path, "w", encoding="utf-8") as fh:
                fh.write(data)
        else:
            Path(fd_or_path).write_text(data, encoding="utf-8")

    def _read(self) -> Optional[dict]:
        """The lock file's content; None when there is none, {} when it cannot be read (it is being written this moment, or
        the network hesitates): somebody's, but not known whose."""
        for wait in (0.05, 0.2, 0):
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
            except FileNotFoundError:
                return None
            except (OSError, ValueError):
                time.sleep(wait)
        return {}

    def _age(self) -> float:
        """Seconds since the lock was renewed, by the clock of the computer the files are on."""
        probe = self.path.with_name(f".{self.token[:12]}.saat")
        try:
            probe.write_text("", encoding="ascii")
            return probe.stat().st_mtime - self.path.stat().st_mtime
        except OSError:
            return 0.0
        finally:
            try:
                probe.unlink(missing_ok=True)
            except OSError:
                pass

    # ------------------------------------------------------------------------------------- taking it
    def owner(self) -> Optional[dict]:
        """Who else is writing now; None: nobody (or this app)."""
        data = self._read()
        if data is None or data.get("token") == self.token or self._age() > STALE:
            return None
        return data

    def _acquire(self) -> None:
        if self._held:
            now = self._read()
            if now is not None and now.get("token") == self.token:
                return
            self._held = False      # taken over while this computer slept, or removed: ask for it like anybody else
        self._since = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for _ in range(3):
            try:
                self._write(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                break
            except FileExistsError:
                other = self.owner()
                if other is not None:
                    raise LibraryBusy(other) from None
                if (self._read() or {}).get("token") == self.token:
                    break
                log.warning("a library lock that was not renewed for %d s is taken over", int(STALE))
                mine = self.path.with_name(f".{self.token[:12]}.kilit")
                try:
                    self._write(mine)
                    os.replace(mine, self.path)
                    time.sleep(0.15)        # two computers may do this at once: the last one's file stands
                except OSError:
                    time.sleep(0.15)
                now = self._read()
                if now is not None and now.get("token") == self.token:
                    break
            except OSError as exc:          # no new file may be made here: the index itself will say what is allowed
                log.warning("the library lock could not be made: %s", exc.__class__.__name__)
                return
        else:
            raise LibraryBusy(self._read() or {})
        self._held = True
        if self._beat is None or not self._beat.is_alive():
            self._beat = threading.Thread(target=self._renew, name="library-lock", daemon=True)
            self._beat.start()

    def _renew(self) -> None:
        renewed = time.monotonic()
        while True:
            time.sleep(1.0)
            with self._lock:
                if self._held and not self._holds and time.monotonic() - self._last > IDLE:
                    self._release()
                if not self._held:
                    self._beat = None       # said under the lock: whoever takes it next starts a new one (this thread is
                    return                  # still "alive" for a moment, and the lock would not be renewed any more)
                if time.monotonic() - renewed < BEAT:
                    continue
                now = self._read()
                if now is not None and "token" not in now:
                    continue        # not readable this moment: looked at again in a second
                if now is None or now["token"] != self.token:
                    self._held, self._beat = False, None
                    return
                try:        # written again, not only touched: the server sets the time then, not this computer
                    self._write(self.path)
                    renewed = time.monotonic()
                except OSError as exc:
                    log.warning("the library lock could not be renewed: %s", exc.__class__.__name__)

    def _release(self) -> None:
        if self._held and (self._read() or {}).get("token") == self.token:
            for wait in (0.05, 0.15, 0.3, 0):
                try:
                    self.path.unlink(missing_ok=True)
                    break
                except OSError:         # Windows deletes no file that somebody is reading this moment
                    time.sleep(wait)
        self._held = False

    def touch(self) -> None:
        """Before a write. LibraryBusy when somebody else is writing."""
        with self._lock:
            self._acquire()
            self._last = time.monotonic()

    @contextmanager
    def hold(self) -> Iterator[None]:
        """For a job of many writes."""
        with self._lock:
            self._acquire()
            self._holds += 1
        try:
            yield
        finally:
            with self._lock:
                self._holds -= 1
                self._last = time.monotonic()
                if not self._holds:
                    self._release()

    def check(self) -> None:
        """LibraryBusy when somebody else is writing; takes nothing."""
        other = self.owner()
        if other is not None:
            raise LibraryBusy(other)


@atexit.register
def release_all() -> None:
    """The app is closing (its writes are over): nobody has to wait for the lock to grow old."""
    for lock in list(LibraryLock._all.values()):
        with lock._lock:
            lock._release()
