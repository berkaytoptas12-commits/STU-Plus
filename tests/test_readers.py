"""Who may read the file with the shared API key: whole crowds are named, a permission list that cannot be read is never
called safe. The Windows part runs on a real permission list (on the build machine)."""

import os
import subprocess

import pytest

from techrag import readers
from techrag.readers import crowds, crowds_of

SYSTEM = "(A;ID;FA;;;SY)(A;ID;FA;;;BA)"
OWN = "(A;;FA;;;S-1-5-21-1111-2222-3333-1104)"


@pytest.mark.parametrize("sddl,want", [
    ("D:AI" + SYSTEM, []), ("D:PAI" + SYSTEM + OWN, []),
    ("D:AI" + SYSTEM + "(A;ID;0x1200a9;;;BU)", ["users"]),
    ("D:AI" + SYSTEM + "(A;ID;0x1301bf;;;AU)(A;ID;0x1200a9;;;BU)", ["authenticated", "users"]),
    ("D:(A;;FR;;;WD)", ["everyone"]), ("D:(A;;GA;;;S-1-1-0)", ["everyone"]),
    ("D:(A;;FA;;;S-1-5-21-1111-2222-3333-513)", ["domain_users"]), ("D:(A;;FRFX;;;DU)", ["domain_users"]),
    ("O:BAG:SYD:(A;;CCDCLCSWRPWPDTLOCRRC;;;AU)", ["authenticated"]),
    ("D:(A;;FW;;;WD)", []), ("D:(A;;0x100116;;;WD)", []),                    # may write, not read
    ("D:AI(A;OICIIO;FA;;;WD)" + OWN, []),                                      # for new files below only
    ("D:(D;;FA;;;WD)(A;;FA;;;AU)", []), ("D:(A;;FR;;;AU)(D;;FA;;;AU)", ["authenticated"]),
    ("D:NO_ACCESS_CONTROL", ["everyone"]), ("O:BAG:SY", ["everyone"]),         # no list at all: open
    ("D:(A;;FA;;;S-1-5-21-1111-2222-3333-5130)", [])])
def test_the_crowds_in_a_permission_list(sddl, want):
    assert crowds_of(sddl) == want


def test_what_cannot_be_found_out_is_not_called_safe(tmp_path):
    assert crowds(tmp_path / "missing.yaml") is None


@pytest.mark.skipif(os.name == "nt", reason="file modes of other systems")
def test_other_systems(tmp_path):
    f = tmp_path / "a.yaml"
    f.write_text("x")
    f.chmod(0o644)
    assert crowds(f) == ["everyone"]
    f.chmod(0o640)
    assert crowds(f) == []


@pytest.mark.skipif(os.name != "nt", reason="a real Windows permission list")
def test_a_real_windows_file(tmp_path):
    f = tmp_path / "kurum ayarları.yaml"
    f.write_text("x")

    def icacls(*args):
        subprocess.run(["icacls", str(f), *args], check=True, capture_output=True)
    icacls("/inheritance:r", "/grant:r", f"{os.environ['USERNAME']}:F")
    assert crowds(f) == []
    icacls("/grant", "*S-1-1-0:R")
    assert crowds(f) == ["everyone"]
    icacls("/remove", "*S-1-1-0", "/grant", "*S-1-5-32-545:RX")
    assert crowds(f) == ["users"]


def test_the_admin_is_told_when_the_key_is_written(cfg, engine, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from techrag import org
    from techrag.server import create_app

    monkeypatch.setenv("TECHRAG_SETTINGS", str(tmp_path / "me" / "settings.json"))
    monkeypatch.delenv("TECHRAG_NO_USER_SETTINGS", raising=False)
    asked = []
    monkeypatch.setattr(readers, "crowds", lambda p: asked.append(str(p)) or ["authenticated"])
    share = tmp_path / "share"
    share.mkdir()
    cfg.auth.api_key = "made-up-key-1"
    with TestClient(create_app(cfg, engine, warmup=False), base_url="http://127.0.0.1") as c:
        r = c.post("/api/org/save", json={"path": str(share), "include_key": False}).json()
        assert r["key_readers"] == [] and asked == []
        assert c.get("/api/org/key-readers").json() == {"key": False, "readers": []}
        r = c.post("/api/org/save", json={"path": str(share), "include_key": True}).json()
        assert r["key_included"] and r["key_readers"] == ["authenticated"] and asked == [str(share / org.ORG_FILE)]
        got = c.get("/api/org/key-readers")
        assert got.json() == {"key": True, "readers": ["authenticated"]} and "made-up-key" not in got.text
