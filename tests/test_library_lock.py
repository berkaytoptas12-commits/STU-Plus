"""One writer at a time: two admins' computers never write the shared library's index together (techrag/liblock.py)."""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from techrag import liblock
from techrag.ingest.pipeline import Ingestor
from techrag.liblock import FILE, STALE, LibraryBusy, LibraryLock
from techrag.store import Store


@pytest.fixture()
def other(cfg):
    """The app on another computer: a lock object of its own on the same file."""
    lock = LibraryLock(cfg.db_path)
    yield lock
    lock._release()


def grow_old(cfg, seconds=STALE + 5):
    p = cfg.db_path.with_name(FILE)
    t = time.time() - seconds
    os.utime(p, (t, t))


def pipeline(engine):
    return Ingestor(engine.cfg, engine.shared, engine.embedder, engine.domains)


def test_who_writes_keeps_the_others_out_and_reading_goes_on(engine, cfg, other, monkeypatch):
    monkeypatch.setattr(liblock, "_me", lambda: {"user": "ayse", "machine": "PC-12"})
    docs = engine.shared.documents()
    with other.hold():
        for write in (lambda: engine.shared.exclude_document(docs[0].id), lambda: engine.shared.set_meta("x", "1"),
                      lambda: engine.shared.add_root("/x"), lambda: pipeline(engine).sync_all()):
            with pytest.raises(LibraryBusy) as e:
                write()
            assert (e.value.user, e.value.machine) == ("ayse", "PC-12") and "ayse on PC-12" in str(e.value)
        assert len(engine.shared.documents()) == len(docs) and engine.shared.get_meta("x") is None
        assert "295" in engine.ask("DDR5 tRFC değeri nedir?")["answer"], "questions are not affected"
    engine.shared.set_meta("x", "1")
    assert engine.shared.get_meta("x") == "1"


def test_the_lock_is_given_back(engine, cfg, other, monkeypatch):
    monkeypatch.setattr(liblock, "IDLE", 0.3)
    file = cfg.db_path.with_name(FILE)
    pipeline(engine).sync_all()
    assert not file.exists(), "a run gives it back at its end"
    engine.shared.set_meta("x", "1")
    with pytest.raises(LibraryBusy):
        other.touch()
    end = time.time() + 5
    while file.exists() and time.time() < end:
        time.sleep(0.1)
    assert not file.exists(), "a single write a moment later"
    other.touch()


def test_a_run_that_fails_gives_it_back_too(engine, cfg, monkeypatch):
    p = pipeline(engine)
    monkeypatch.setattr(p, "_check_embedding", lambda *_: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        p.sync_all()
    assert not cfg.db_path.with_name(FILE).exists()


def test_a_lock_nobody_renews_is_taken_over(engine, cfg, other):
    other.touch()
    other._held = False                     # that computer crashed: its file stays
    grow_old(cfg, STALE - 20)
    with pytest.raises(LibraryBusy):
        engine.shared.set_meta("x", "1")
    grow_old(cfg)
    engine.shared.set_meta("x", "1")
    assert json.loads(cfg.db_path.with_name(FILE).read_text(encoding="utf-8"))["token"] == engine.shared.lock.token


def test_a_computer_that_slept_does_not_write_on(engine, cfg, other):
    """Its lock was taken over meanwhile: the next write stops, and the run ends as a whole - no document is called faulty."""
    p, seen = pipeline(engine), []

    def steal(message):
        if not seen and "[1/" in message:
            seen.append(message)
            grow_old(cfg)
            other.touch()
    p.progress = steal
    with pytest.raises(LibraryBusy):
        p.sync_all(rebuild=True)
    assert seen and other._read()["token"] == other.token, "and the other one's lock is not removed"
    assert not [q for q in (engine.shared.quality() or {}).values() if q["status"] == "failed"]


def test_it_is_renewed_while_a_long_document_is_worked_on(engine, cfg, other, monkeypatch):
    monkeypatch.setattr(liblock, "BEAT", 0.5)
    lock, file = engine.shared.lock, cfg.db_path.with_name(FILE)
    with lock.hold():
        since = json.loads(file.read_text(encoding="utf-8"))["since"]
        grow_old(cfg)
        end = time.time() + 6
        while time.time() - file.stat().st_mtime > 10 and time.time() < end:
            time.sleep(0.1)
        assert time.time() - file.stat().st_mtime < 10
        assert json.loads(file.read_text(encoding="utf-8"))["since"] == since, "still since when it began"
        with pytest.raises(LibraryBusy):
            other.touch()


def test_a_lock_taken_again_at_once_is_renewed_as_the_new_one(tmp_path, monkeypatch):
    """The thread that renews it outlives a short hold by up to a second: it went on with the first one's start time."""
    from datetime import datetime, timezone

    clock = [datetime(2026, 1, 1, 8, tzinfo=timezone.utc)]
    monkeypatch.setattr(liblock, "datetime", type("Clock", (), {"now": staticmethod(lambda tz: clock[0])}))
    monkeypatch.setattr(liblock, "BEAT", 0.1)
    lock = LibraryLock(tmp_path / "index.sqlite")
    since = lambda: json.loads(lock.path.read_text(encoding="utf-8"))["since"]  # noqa: E731
    with lock.hold():
        first = lock._beat
        assert since().startswith("2026-01-01T08")
    clock[0] = datetime(2026, 1, 1, 9, tzinfo=timezone.utc)
    with lock.hold():
        assert lock._beat is first, "the same thread goes on"
        os.utime(lock.path, (1, 1))
        end = time.time() + 6
        while time.time() < end and lock.path.stat().st_mtime < 10:
            time.sleep(0.1)
        assert lock.path.stat().st_mtime > 10 and since().startswith("2026-01-01T09")
    first.join(5)
    assert lock._beat is None, "the next one starts its own"
    with lock.hold():
        assert lock._beat is not None and lock._beat is not first and lock._beat.is_alive()


def test_giving_it_back_while_somebody_reads_it(tmp_path, monkeypatch):
    lock, tries, real = LibraryLock(tmp_path / "index.sqlite"), [], Path.unlink

    def unlink(self, missing_ok=False):
        if self.name == FILE:
            tries.append(1)
            if len(tries) < 3:
                raise PermissionError("in use")
        real(self, missing_ok=missing_ok)
    monkeypatch.setattr(Path, "unlink", unlink)
    with lock.hold():
        pass
    assert len(tries) == 3 and not lock.path.exists()


def test_opening_the_library_does_not_disturb_the_run_of_another(engine, cfg, other):
    run = engine.shared.start_ingest_run("sync")
    engine.shared.lock._release()
    status = lambda st: next(r["status"] for r in st.ingest_runs() if r["id"] == run)  # noqa: E731
    with other.hold():
        second = Store(cfg.db_path)
        assert status(second) == "running", "it was marked as interrupted"
        assert second.documents()
        with pytest.raises(LibraryBusy):
            second.set_meta("x", "1")
    second.set_meta("x", "1")
    assert status(second) == "interrupted" and second.columns["documents"], "opened properly by its first write"


def test_a_library_without_write_permission_for_the_lock_says_what_the_index_says(cfg, engine, monkeypatch):
    real = os.open
    monkeypatch.setattr(liblock.os, "open", lambda p, *a, **k: (_ for _ in ()).throw(PermissionError("no")) if str(p).endswith(FILE) else real(p, *a, **k))
    engine.shared.set_meta("x", "1")
    assert engine.shared.get_meta("x") == "1"


def test_on_a_network_folder_the_index_uses_the_plain_journal(tmp_path, monkeypatch):
    def mode(store):
        with store.connect() as con:
            return con.execute("PRAGMA journal_mode").fetchone()[0]
    assert mode(Store(tmp_path / "a" / "index.sqlite")) == "wal"
    monkeypatch.setattr("techrag.mirror.is_network", lambda p: True)
    assert mode(Store(tmp_path / "a" / "index.sqlite")) == "delete", "an index made on this computer is changed over"


def test_the_page_is_told_who_is_at_work(engine, cfg, other, tmp_path, monkeypatch):
    from techrag.server import create_app

    monkeypatch.setattr(liblock, "_me", lambda: {"user": "ay|se", "machine": "PC-12"})
    with TestClient(create_app(cfg, engine, warmup=False), base_url="http://127.0.0.1") as c, other.hold():
        doc = engine.shared.documents()[0].id
        published = LibraryLock(tmp_path / "pub" / "index.sqlite")
        published.path.parent.mkdir()
        with published.hold():
            answers = [c.post("/api/ingest", json={}), c.post("/api/library/migrate"), c.delete(f"/api/library/documents/{doc}"),
                       c.post("/api/library/publish", json={"dest": str(tmp_path / "pub")})]
        for r in answers:
            assert r.status_code == 409, r.text
            assert r.json()["detail"].startswith("library_busy|ay se|PC-12|20")
        assert not any(j["status"] in ("queued", "running") for j in c.app.state.jobs.items.values())


def test_closing_the_app_leaves_no_lock_behind(engine, cfg):
    from techrag.server import create_app

    app = create_app(cfg, engine, warmup=False)
    engine.shared.set_meta("x", "1")
    assert cfg.db_path.with_name(FILE).exists()
    assert app.state.jobs.shutdown(5) and not cfg.db_path.with_name(FILE).exists()


WRITER = """
import sys, time
from techrag import liblock
from techrag.liblock import LibraryBusy, LibraryLock
from pathlib import Path
db, out = Path(sys.argv[1]), Path(sys.argv[2])
lock, end, n = LibraryLock.of(db), time.time() + 60, 0
while n < 6 and time.time() < end:
    try:
        with lock.hold():
            with open(out, "a") as fh: fh.write(f"in {lock.token}\\n")
            time.sleep(0.05)
            with open(out, "a") as fh: fh.write(f"out {lock.token}\\n")
        n += 1
    except LibraryBusy:
        time.sleep(0.02)
"""


def test_several_programs_never_write_together(tmp_path):
    db, out = tmp_path / "index.sqlite", tmp_path / "log.txt"
    root = str(Path(liblock.__file__).parent.parent)
    procs = [subprocess.Popen([sys.executable, "-B", "-c", WRITER, str(db), str(out)], cwd=root) for _ in range(4)]
    assert [p.wait(90) for p in procs] == [0] * 4
    lines = out.read_text().split("\n")[:-1]
    assert len(lines) == 48
    for a, b in zip(lines[::2], lines[1::2]):
        assert a.startswith("in ") and b == "out " + a[3:], "one began while another was writing"


def test_threads_of_one_app_share_the_lock(tmp_path):
    lock, errors = LibraryLock.of(tmp_path / "index.sqlite"), []

    def work():
        try:
            for _ in range(10):
                with lock.hold():
                    lock.touch()
        except Exception as exc:
            errors.append(exc)
    threads = [threading.Thread(target=work) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors and lock._holds == 0 and not lock.path.exists()
