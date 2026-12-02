"""Server update manifest and the changes-only server update zip.

Usage:
  py -3 scripts/server_delta.py manifest <update_dir> <version> <out_dir>
      writes <out_dir>/server_manifest_v<version>.json (path -> sha256 of every file of
      CertificateManagerUpdate-<version>\\, the version in paths written as {v}).
  py -3 scripts/server_delta.py delta <update_dir> <version> <old_server_manifest> <dist_dir> <out_zip>
      writes <out_zip>: a CertificateManagerUpdate folder holding only new/changed files plus
      delta.json. update.ps1 on the server rebuilds the full folder from the copy of the
      last applied update (<TargetDir>\\_update_base) and then runs as usual.
      The client full patch (87 MB) is NOT carried: it is rebuilt on the server from the old
      full patch + patch_v<new>_from_<old>.zip (dist_dir must hold both client manifests).
"""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

CONTROL = {"checksums.txt", "delta.json", "full_checksums.txt", "client_manifest.json"}


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def norm(rel: str, version: str) -> str:
    return rel.replace(version, "{v}")


def skip(rel: str) -> bool:
    name = rel.split("/")[-1]
    return (name in CONTROL or name.startswith("update-log-")
            or (rel.startswith("client/") and "_from_" in name))


def build_manifest(update_dir, version) -> dict:
    root = Path(update_dir)
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            rel = p.relative_to(root).as_posix()
            if not skip(rel):
                out[norm(rel, version)] = sha256_file(p)
    return out


def write_manifest(update_dir, version, out_dir) -> Path:
    path = Path(out_dir) / f"server_manifest_v{version}.json"
    path.write_text(json.dumps({"version": version, "files": build_manifest(update_dir, version)},
                               indent=0), encoding="utf-8")
    return path


def write_delta(update_dir, version, old_manifest_path, dist_dir, out_zip) -> dict:
    root = Path(update_dir)
    old = json.loads(Path(old_manifest_path).read_text(encoding="utf-8"))
    base = old["version"]
    new = build_manifest(root, version)
    client_zip = "client/patch_v{v}.zip"
    always = {"update.ps1", "Update.bat", "VERSION.txt"}
    changed = sorted(p for p, h in new.items()
                     if p != client_zip and (p in always or old["files"].get(p) != h))
    deleted = sorted(p for p in old["files"] if p not in new and p != client_zip)
    info = {"base": base, "version": version, "deleted": deleted, "client": None}
    top = f"CertificateManagerUpdate-{version}"
    files = {}  # path inside the top folder -> bytes or source path
    for p in changed:
        files[p.replace("{v}", version)] = root / p.replace("{v}", version)
    if client_zip in new:
        dist = Path(dist_dir)
        cnew = json.loads((dist / f"manifest_v{version}.json").read_text(encoding="utf-8"))
        cold = json.loads((dist / f"manifest_v{base}.json").read_text(encoding="utf-8"))
        from_name = f"patch_v{version}_from_{base}.zip"
        from_zip = root / "client" / from_name
        if not from_zip.exists():
            from_zip = dist / from_name
        if not from_zip.exists():
            raise FileNotFoundError(f"{from_name} not found: make it with make_client_patch.ps1 -Changes")
        files[f"client/{from_name}"] = from_zip
        info["client"] = {"from_zip": from_name,
                          "deleted": sorted(p for p in cold["files"] if p not in cnew["files"])}
        files["client_manifest.json"] = json.dumps(cnew, indent=0).encode("utf-8")
    info_bytes = json.dumps(info, indent=1).encode("utf-8")
    files["delta.json"] = info_bytes
    # checksums of the FULL folder (without the client full zip, which is checked file by file)
    full = [f"{h}  {p.replace('{v}', version)}".replace("/", "\\")
            for p, h in sorted(new.items()) if p != client_zip]
    files["full_checksums.txt"] = ("\n".join(full) + "\n").encode("utf-8")
    sums = []
    for rel in sorted(files):
        src = files[rel]
        data = src if isinstance(src, bytes) else None
        h = hashlib.sha256(data).hexdigest() if data is not None else sha256_file(src)
        sums.append(f"{h}  {rel}".replace("/", "\\"))
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in sorted(files):
            src = files[rel]
            if isinstance(src, bytes):
                z.writestr(f"{top}/{rel}", src)
            else:
                z.write(src, f"{top}/{rel}")
        z.writestr(f"{top}/checksums.txt", "\n".join(sums) + "\n")
    info["changed"] = len(changed)
    return info


def main(argv) -> int:
    if argv and argv[0] == "manifest" and len(argv) == 4:
        p = write_manifest(argv[1], argv[2], argv[3])
        print(f"server manifest: {p.name}")
        return 0
    if argv and argv[0] == "delta" and len(argv) == 6:
        info = write_delta(*argv[1:])
        print(f"server changes {info['base']} -> {info['version']}: {info['changed']} changed, "
              f"{len(info['deleted'])} deleted -> {Path(argv[5]).name}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
