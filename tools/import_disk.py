"""Import Chorensha v1.10's disk image into build/orig (never committed).

  .venv/bin/python -I tools/import_disk.py --xdf PATH --out build/orig

PATH is CH68_110.xdf, Chorensha v1.10's disk image as distributed (an .xdf is a .dim without its
256-byte header), either bare or inside a zip (its one .xdf member, at any depth). Exit code 2
if it cannot be read or its SHA-1 or SHA-256 is not the expected one (v0.10's disk is named).
Writes <out>/disk.xdf (the image's bytes, for MAME), <out>/disk/... (the disk's files; CRS68K/ is
the game), CRS68K/assets.tgz unpacked into <out>/disk/CRS68K/ (the game unpacks it at start-up),
and <out>/import.json {sha256, files: {path: sha1}}.

assets.tgz is checked before anything of it is written: only regular files and directories (no
link of any sort), no absolute path, no `..`, no name that clashes (case-insensitively, as Human68k
and macOS see it) with a file of the disk or another member.
"""
import argparse
import hashlib
import io
import json
import os
import posixpath
import sys
import tarfile
import zipfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dimfs  # noqa: E402

XDF_SHA256 = "6d8169ef89654fd7986b65eecfb5444dc496ac8e2f888b385a6b531ea3ef2146"
XDF_SHA1 = "2c0b275d1e27b87309e84c5ab05bcf6356f1affb"
XDF_SIZE = 1261568
V010_DIM_SHA1 = "9eae93138254a277f87039ade791f35301dced93"
GAME = "CRS68K"
ASSETS = GAME + "/assets.tgz"


def sha1(b):
    return hashlib.sha1(b).hexdigest()


def v010_message():
    return ("this is Chorensha v0.10's disk image; this patch builds v1.10 from CH68_110.xdf: "
            "releases v1.0 to v1.2 of the patch build v0.10")


def disk_problem(data):
    """None when data is CH68_110.xdf as distributed, else a sentence saying what it is."""
    got = sha1(data)
    if got == XDF_SHA1:
        return None
    if got == V010_DIM_SHA1:
        return v010_message()
    return ("SHA1 %s; Chorensha v1.10's CH68_110.xdf as distributed is %s (an emulator that has run "
            "the image writes to it: use the file as distributed)" % (got, XDF_SHA1))


def _macos_extra(name):
    """A zip member macOS Finder adds (a resource fork): under __MACOSX/, or named ._NAME."""
    parts = name.split("/")
    return "__MACOSX" in parts[:-1] or parts[-1].startswith("._")


def _read_member(z, path, name):
    """A zip member's bytes; ValueError naming it when zipfile cannot read it (encrypted, or a
    compression method it lacks: unzip it; else damaged: download it again)."""
    try:
        return z.read(name)
    except (RuntimeError, zlib.error, zipfile.BadZipFile, EOFError) as e:
        if z.getinfo(name).flag_bits & 1:
            why = "encrypted"
        elif isinstance(e, NotImplementedError):     # a RuntimeError: a method zipfile lacks
            why = "compression method %d unsupported" % z.getinfo(name).compress_type
        else:                                          # zlib.error, a bad CRC-32, cut short
            raise ValueError("%s: %s cannot be read, the zip is damaged (%s); download it again"
                             % (path, name, e)) from None
        raise ValueError("%s: %s cannot be read (%s: %s); unzip it and give the image itself"
                         % (path, name, why, e)) from None


def read_xdf(path):
    """The image's bytes: a zip's one .xdf member (any case, any depth; macOS Finder's __MACOSX/
    and ._NAME members ignored), else the file itself. ValueError for a zip with no .xdf or several,
    holding v0.10's .dim, or whose .xdf cannot be read (encrypted, an unsupported compression)."""
    if not zipfile.is_zipfile(path):
        with open(path, "rb") as f:
            return f.read()
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if not n.endswith("/") and not _macos_extra(n)]
        xdfs = [n for n in names if n.lower().endswith(".xdf")]
        if len(xdfs) == 1:
            return _read_member(z, path, xdfs[0])
        if xdfs:
            raise ValueError("%s: several .xdf files: %s" % (path, ", ".join(xdfs)))
        for n in names:
            if n.lower().endswith(".dim") and sha1(_read_member(z, path, n)) == V010_DIM_SHA1:
                raise ValueError("%s: %s" % (path, v010_message()))
        raise ValueError("%s: no .xdf in the zip" % path)


def write_file(root, rel, data):
    """Write root/rel, refusing a path that resolves outside root (through a link already there)."""
    dest = os.path.join(root, *rel.split("/"))
    real_root = os.path.realpath(root)
    if os.path.commonpath([real_root, os.path.realpath(dest)]) != real_root:
        raise ValueError("%s: outside %s" % (rel, root))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "wb") as f:
        f.write(data)


def member_path(m):
    """A member's path relative to the destination (ValueError when it is refused)."""
    name = m.name
    if not (m.isfile() or m.isdir()):
        raise ValueError("assets.tgz: %r refused (not a regular file or directory)" % name)
    if name.startswith("/") or "\\" in name or "\0" in name:
        raise ValueError("assets.tgz: %r refused (absolute or odd path)" % name)
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if ".." in parts:
        raise ValueError("assets.tgz: %r refused (..)" % name)
    if not parts and m.isfile():
        raise ValueError("assets.tgz: %r refused (no name)" % name)
    return posixpath.join(*parts) if parts else ""


def unpack_assets(tgz, dest, existing=()):
    """Unpack the .tgz bytes into dest; return {relative path: data} of the files written.
    `existing`: the relative paths already in dest (the disk's), never overwritten. Every member is
    checked before any is written."""
    taken = {p.upper() for p in existing}
    files = {}
    with tarfile.open(fileobj=io.BytesIO(tgz), mode="r:gz") as t:
        members = t.getmembers()
        for m in members:
            rel = member_path(m)
            if m.isfile():
                if rel.upper() in taken:
                    raise ValueError("assets.tgz: %r clashes with a file already there" % m.name)
                taken.add(rel.upper())
        for m in members:
            if m.isfile():
                files[member_path(m)] = t.extractfile(m).read()
    for rel, data in files.items():
        write_file(dest, rel, data)
    return files


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--xdf", required=True, help="CH68_110.xdf")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        xdf = read_xdf(a.xdf)
    except (OSError, zipfile.BadZipFile, ValueError) as e:
        print("%s: %s" % (a.xdf, e) if not isinstance(e, ValueError) else str(e), file=sys.stderr)
        return 2
    problem = disk_problem(xdf)
    if problem:
        print("%s: %s" % (a.xdf, problem), file=sys.stderr)
        return 2
    got = hashlib.sha256(xdf).hexdigest()
    if got != XDF_SHA256:
        print("disk image SHA-256 mismatch: found %s, expected %s" % (got, XDF_SHA256), file=sys.stderr)
        return 2
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "disk.xdf"), "wb") as f:
        f.write(xdf)
    entries = dimfs.read_dim(bytes(dimfs.HEADER) + xdf)
    disk = os.path.join(a.out, "disk")
    files = {}
    for e in entries:
        if e.is_dir:
            os.makedirs(os.path.join(disk, *e.path.split("/")), exist_ok=True)
        else:
            write_file(disk, e.path, e.data)
            files["disk/" + e.path] = sha1(e.data)
    tgz = next(e.data for e in entries if e.path == ASSETS)
    game = [e.path[len(GAME) + 1:] for e in entries if not e.is_dir and e.path.startswith(GAME + "/")]
    try:
        assets = unpack_assets(tgz, os.path.join(disk, GAME), existing=game)
    except (ValueError, tarfile.TarError) as e:
        print(str(e), file=sys.stderr)
        return 2
    for rel, data in assets.items():
        files["disk/%s/%s" % (GAME, rel)] = sha1(data)
    with open(os.path.join(a.out, "import.json"), "w") as f:
        json.dump({"sha256": got, "files": dict(sorted(files.items()))}, f, indent=1, ensure_ascii=False)
    print("imported %d files (%d from assets.tgz) into %s" % (len(files), len(assets), a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
