"""Scanned pages are read in processes of their own.

The OCR engine keeps Python's lock while it reads: in the app's own process every page (some ten seconds) made the whole
program stand still - no answer, no window, no progress. So the pages are handed to a few helper processes with low priority:
the program goes on, several pages are read at once, and an engine that crashes on a page does not take the program with it.
Where no process can be started (a policy of the computer) the pages are read as before, one after the other.
"""

from __future__ import annotations

import logging
import multiprocessing
import os
import sys
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from typing import Callable, Optional, Union

log = logging.getLogger("techrag.ocr")

# None: as many as fit the computer (half its processors, four at most: each takes some 400 MB). 0: in this process.
WORKERS: Optional[int] = None
Job = tuple[int, Optional[tuple]]           # (page number, None for the page or the area of a picture on it)
_open: dict = {}                            # in a helper process: the document it reads from


def workers() -> int:
    if WORKERS is not None:
        return WORKERS
    return max(1, min(4, (os.cpu_count() or 2) // 2))


def _low_priority() -> None:
    """The computer stays usable while pages are read."""
    try:
        if sys.platform == "win32":
            import ctypes

            kernel = ctypes.windll.kernel32
            kernel.GetCurrentProcess.restype = ctypes.c_void_p
            kernel.SetPriorityClass(ctypes.c_void_p(kernel.GetCurrentProcess()), 0x4000)       # BELOW_NORMAL
        else:
            os.nice(10)
    except Exception:
        pass


def _read(path: str, job: Job, sha: str, cache_dir: Optional[str]) -> dict:
    import pymupdf

    from techrag.ingest import ocr

    if _open.get("path") != path:
        if _open:
            _open["doc"].close()
        _open.update(path=path, doc=pymupdf.open(path))
    page_no, clip = job
    return ocr.read_page(_open["doc"][page_no - 1], page_no, sha, Path(cache_dir) if cache_dir else None, clip)


def _here(path: str, jobs: list[Job], sha: str, cache_dir: Optional[Path], done: Callable, check: Callable) -> None:
    import pymupdf

    from techrag.ingest import ocr

    with pymupdf.open(path) as doc:
        for job in jobs:
            check()
            try:
                got: Union[dict, Exception] = ocr.read_page(doc[job[0] - 1], job[0], sha, cache_dir, job[1])
            except Exception as exc:
                got = exc
            done(job, got)


def _stop(pool: ProcessPoolExecutor) -> None:
    """End the helpers now, also in the middle of a page (what was read is in the cache)."""
    helpers = list((getattr(pool, "_processes", None) or {}).values())
    pool.shutdown(wait=False, cancel_futures=True)
    for p in helpers:
        try:
            p.terminate()
        except Exception:
            pass


def read_pages(path: Union[str, Path], jobs: list[Job], sha: str = "", cache_dir: Optional[Path] = None,
               on_page: Callable[[int, int], None] = lambda n, total: None, check: Callable[[], None] = lambda: None) -> dict[Job, Union[dict, Exception]]:
    """Every job's page as ocr.read_page returns it, or the exception it ended with. ``on_page``: after each one (how many are
    done). ``check`` is called twice a second and may raise to stop."""
    from techrag.ingest import ocr

    path, out = str(path), {}

    def done(job: Job, got) -> None:
        out[job] = got
        on_page(len(out), len(jobs))
    rest = []
    for job in jobs:
        got = ocr.cached(job[0], sha, cache_dir, job[1])
        if got is None:
            rest.append(job)
        else:
            done(job, got)
    n = min(workers(), len(rest))
    if n > 0:
        before = os.environ.get("OMP_THREAD_LIMIT")
        os.environ["OMP_THREAD_LIMIT"] = "1"            # several threads for one page only get into each other's way
        pool = None
        try:
            pool = ProcessPoolExecutor(n, mp_context=multiprocessing.get_context("spawn"), initializer=_low_priority)
            waiting = {pool.submit(_read, path, job, sha, str(cache_dir) if cache_dir else None): job for job in rest}
            while waiting:
                check()
                for f in wait(waiting, timeout=0.5, return_when=FIRST_COMPLETED).done:
                    job = waiting.pop(f)
                    try:
                        got = f.result()
                    except BrokenProcessPool:
                        raise
                    except Exception as exc:
                        got = exc
                    done(job, got)
            pool.shutdown()
            pool = None
        except (BrokenProcessPool, OSError, RuntimeError) as exc:
            log.warning("no helper process for OCR (%s: %s): the pages are read in the program itself", type(exc).__name__, exc)
        finally:
            if pool is not None:
                _stop(pool)
            if before is None:
                os.environ.pop("OMP_THREAD_LIMIT", None)
            else:
                os.environ["OMP_THREAD_LIMIT"] = before
    _here(path, [j for j in rest if j not in out], sha, cache_dir, done, check) if len(out) < len(jobs) else None
    return out
