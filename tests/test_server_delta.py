"""scripts/server_delta.py: server manifest + changes-only server update zip."""
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "certificate_manager_api"))
import server_delta as sd  # noqa: E402

from routers.server_update import zip_version  # noqa: E402


def _update(root: Path, ver: str, main: str, extra: bool) -> Path:
    d = root / f"CertificateManagerUpdate-{ver}"
    srv = d / "server" / f"CertificateManagerServer-{ver}" / "api"
    srv.mkdir(parents=True)
    (srv / "main.py").write_text(main)
    (srv / "same.py").write_text("same")
    if extra:
        (srv / "old_only.py").write_text("gone later")
    (d / "client").mkdir()
    (d / "client" / f"patch_v{ver}.zip").write_bytes(ver.encode() * 100)
    (d / "client" / f"patch_v{ver}_from_x.zip").write_bytes(b"skip")
    for n in ("update.ps1", "Update.bat", "checksums.txt"):
        (d / n).write_text(n)
    (d / "VERSION.txt").write_text(ver)
    return d


def test_manifest_uses_version_free_paths(tmp_path):
    d = _update(tmp_path, "1.0.0", "a", True)
    m = sd.build_manifest(d, "1.0.0")
    assert "server/CertificateManagerServer-{v}/api/main.py" in m
    assert "client/patch_v{v}.zip" in m
    assert not any("_from_" in p or p == "checksums.txt" for p in m)


def test_delta_holds_only_changes(tmp_path):
    old = _update(tmp_path / "o", "1.0.0", "a", True)
    new = _update(tmp_path / "n", "1.0.1", "b", False)
    dist = tmp_path / "dist"
    dist.mkdir()
    sd.write_manifest(old, "1.0.0", dist)
    for v, files in (("1.0.0", {"x.exe": "1", "gone.dll": "2"}), ("1.0.1", {"x.exe": "3"})):
        (dist / f"manifest_v{v}.json").write_text(json.dumps({"version": v, "files": files}))
    (new / "client" / "patch_v1.0.1_from_1.0.0.zip").write_bytes(b"small")
    out = tmp_path / "small.zip"
    info = sd.write_delta(new, "1.0.1", dist / "server_manifest_v1.0.0.json", dist, out)
    names = zipfile.ZipFile(out).namelist()
    top = "CertificateManagerUpdate-1.0.1/"
    assert top + "server/CertificateManagerServer-1.0.1/api/main.py" in names
    assert top + "server/CertificateManagerServer-1.0.1/api/same.py" not in names
    assert top + "client/patch_v1.0.1.zip" not in names
    assert top + "client/patch_v1.0.1_from_1.0.0.zip" in names
    assert info["deleted"] == ["server/CertificateManagerServer-{v}/api/old_only.py"]
    assert info["client"]["deleted"] == ["gone.dll"]
    full = zipfile.ZipFile(out).read(top + "full_checksums.txt").decode()
    assert "api\\same.py" in full and "patch_v1.0.1.zip" not in full
    assert zip_version(out) == "1.0.1"  # the server's upload check accepts it
