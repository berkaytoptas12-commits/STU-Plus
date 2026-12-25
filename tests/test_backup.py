"""Copies of the library's index, the way back to one, and libraries written by another version of the app."""

import os
import re
import sqlite3
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from techrag import __version__, backup
from techrag.ingest.pipeline import Ingestor
from techrag.server import create_app
from techrag.store import LibraryNewer, Store, version_key


def job(engine):
    return Ingestor(engine.cfg, engine.shared, engine.embedder, engine.domains).run()


def damage(db: Path):
    for end in ("-wal", "-shm"):
        db.with_name(db.name + end).unlink(missing_ok=True)
    raw = bytearray(db.read_bytes())
    raw[:4096] = b"x" * 4096
    db.write_bytes(raw)


@pytest.fixture()
def client(cfg, engine):
    with TestClient(create_app(cfg, engine, warmup=False), base_url="http://127.0.0.1") as c:
        yield c


def test_a_job_copies_the_index_first_once_a_day_and_keeps_two(cfg, engine, monkeypatch):
    folder = cfg.db_path.parent / backup.DIR
    assert not folder.exists() or not list(folder.iterdir()), "an empty library is not worth a copy"
    job(engine)
    first = [p.name for p in folder.iterdir()]
    assert len(first) == 1 and re.fullmatch(r"index-\d{8}-\d{6}\.sqlite", first[0])
    job(engine)
    assert [p.name for p in folder.iterdir()] == first, "not twice a day"
    for i in range(3):          # days pass
        for p in folder.iterdir():
            os.utime(p, (time.time() - 90000 * (4 - i),) * 2)
        monkeypatch.setattr(backup, "datetime", type("D", (), {"now": staticmethod(lambda i=i: __import__("datetime").datetime(2030, 1, 1 + i)),
                                                              "strptime": __import__("datetime").datetime.strptime}))
        job(engine)
    assert sorted(p.name for p in folder.iterdir()) == ["index-20300102-000000.sqlite", "index-20300103-000000.sqlite"]
    assert backup.listing(cfg.db_path)[0]["documents"] == len(engine.shared.documents())


def test_a_damaged_index_is_never_copied_over_the_good_ones(cfg, engine):
    good = backup.make(cfg.db_path)
    engine.shared.lock._release()
    damage(cfg.db_path)
    with pytest.raises(backup.IndexDamaged):
        backup.make(cfg.db_path, force=True)
    with pytest.raises(backup.IndexDamaged):
        backup.before_writing(cfg.db_path)
    assert [b["name"] for b in backup.listing(cfg.db_path)] == [good.name] and not list(good.parent.glob("*.part"))


def test_no_copy_is_no_reason_not_to_work(cfg, engine, monkeypatch):
    monkeypatch.setattr(backup, "make", lambda db: (_ for _ in ()).throw(OSError("no space left")))
    assert not job(engine).failed
    monkeypatch.undo()
    monkeypatch.setattr(backup.shutil, "disk_usage", lambda p: type("U", (), {"free": 1})())
    assert backup.make(cfg.db_path, force=True) is None


def test_going_back_to_a_copy(cfg, engine, client):
    docs = len(engine.shared.documents())
    assert client.post("/api/library/backups").json()["ok"]
    name = client.get("/api/library/backups").json()[0]["name"]
    engine.shared.exclude_document(engine.shared.documents()[0].id)
    assert len(engine.shared.documents()) == docs - 1
    r = client.post("/api/library/backups/restore", json={"name": name})
    assert r.status_code == 200, r.text
    assert client.get("/api/info").json()["stats"]["documents"] == docs
    kept = cfg.db_path.with_name(r.json()["kept"])
    assert kept.is_file() and len(Store(kept, read_only=True).documents()) == docs - 1, "the former index is not lost"
    for bad in ("../index.sqlite", "index.sqlite", "index-20300101-000000.sqlite"):
        assert client.post("/api/library/backups/restore", json={"name": bad}).status_code == 404


def test_a_damaged_library_is_named_and_can_be_repaired_from_the_page(cfg, engine, monkeypatch):
    backup.make(cfg.db_path)
    engine.shared.lock._release()
    damage(cfg.db_path)
    with TestClient(create_app(cfg, None, warmup=False), base_url="http://127.0.0.1") as c:
        assert c.get("/api/info").json()["error"] == "index_damaged"
        name = c.get("/api/library/backups").json()[0]["name"]
        assert c.post("/api/library/backups/restore", json={"name": name}).status_code == 200
        i = c.get("/api/info").json()
        assert not i["error"] and i["stats"]["documents"] == 3


def test_a_question_to_a_damaged_index_says_what_is_wrong():
    from techrag.api import error_code

    try:
        try:
            raise sqlite3.DatabaseError("database disk image is malformed")
        except sqlite3.DatabaseError as exc:
            raise RuntimeError("search failed") from exc
    except RuntimeError as exc:
        assert error_code(exc) == "index_damaged"
    assert error_code(sqlite3.OperationalError("database is locked")) == ""


def test_a_read_only_library_is_not_touched(cfg, engine):
    cfg.read_only = True
    with TestClient(create_app(cfg, engine, warmup=False), base_url="http://127.0.0.1") as c:
        assert c.post("/api/library/backups").status_code == 403 and c.post("/api/library/backups/restore", json={"name": "x"}).status_code == 403


# ------------------------------------------------------------------------------------------------------ versions

def test_a_library_of_a_later_version_is_announced(cfg, engine, client):
    assert client.get("/api/info").json()["newer_library"] == "" and engine.shared.get_meta("app_version") == __version__
    engine.shared.set_meta("app_version", "9.10.2")
    assert client.get("/api/info").json()["newer_library"] == "9.10.2"
    Store(cfg.db_path)
    assert engine.shared.get_meta("app_version") == "9.10.2", "an older app does not take the note away"
    engine.shared.set_meta("app_version", "0.1.2")
    Store(cfg.db_path)
    assert engine.shared.get_meta("app_version") == __version__
    assert version_key("0.1.10") > version_key("0.1.9")


def test_a_library_that_needs_a_later_version_is_read_but_not_written(cfg, engine, client):
    engine.shared.set_meta("min_writer", "9.0.0")
    old = Store(cfg.db_path)
    assert old.documents() and old.get_meta("min_writer") == "9.0.0"
    with pytest.raises(LibraryNewer):
        old.set_meta("x", "1")
    r = client.post("/api/ingest", json={})
    assert r.status_code == 409 and r.json()["detail"] == "library_newer|9.0.0"
