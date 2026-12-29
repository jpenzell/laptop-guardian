#!/usr/bin/env python3
"""Guardian archive: move work folders nobody has used for weeks to an external drive.

The biggest thing on the first real Mac's disk was not a cache. It was 41 GB of dated Codex
work folders in ~/Documents/Codex, most of it a month old. That is the owner's data, so:

  * nothing here runs without a yes (the default is a dry run that only measures);
  * "unused" means no file changed AND no Codex / Claude Code thread worked in the folder
    (on that Mac the oldest folder had not changed in two months, and a thread was still
    using it that morning);
  * a folder is removed only after its copy has been read back from the drive and compared
    with the original entry by entry and byte by byte, and only if the folder did not
    change meanwhile. Any doubt at all leaves the folder exactly where it was.

One folder becomes one .tar file: that works on any drive format and keeps symlinks,
permissions and dates. Finder tags and other extended attributes are not kept. The drive's
copy is never deleted by guardian, not even on restore.

Stdlib only. guardian.py owns the asking, the logging and the command line.
"""
import errno
import fcntl
import hashlib
import json
import os
import re
import shutil
import socket
import stat
import sys
import tarfile
import time
from datetime import datetime
from pathlib import Path

HOME = Path.home()


def _mac_name() -> str:
    """This Mac's own name. The network hostname changes with the network (the first real Mac
    was 'Sams-Air' at home and 'Sams-MacBook-Air' on battery elsewhere), which would split
    one Mac's archive across two folders; the name set in Sharing does not."""
    if sys.platform == "darwin":
        try:
            import subprocess
            name = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True,
                                  timeout=5).stdout.strip()
            if name:
                return name
        except Exception:
            pass
    return socket.gethostname().split(".")[0]


HOST = _mac_name()
ARCHIVE_FOLDER = "Guardian Archive"
NOTE_NAME = "ARCHIVED-BY-GUARDIAN.txt"
CHUNK = 1 << 20
IS_MAC = sys.platform == "darwin"
# Never a root: app state (which is where transcripts and sessions live), downloads, apps.
# Every dot-folder (~/.codex, ~/.claude, ~/.ssh ...) is refused as well.
FORBIDDEN_TOP = {"Library", "Downloads", "Applications"}
SF_DATALESS = 0x40000000      # a cloud placeholder: reading it would download the file
GOOD_FS = {"apfs", "hfs", "exfat"}     # msdos cannot hold a file over 4 GB; ntfs is read-only
CWD_RE = re.compile(r'"cwd"\s*:\s*"((?:[^"\\]|\\.)*)"')


class ArchiveError(Exception):
    pass


def _tag(e: OSError, path):
    """A read or write that fails part-way through a file says only "Input/output error": give
    it the file's name, so the message can say which file and which disk."""
    if isinstance(e, OSError) and not e.filename:
        e.filename = str(path)
    return e


def _under(path, top) -> bool:
    if not path or not top:
        return False
    path, top = os.path.abspath(str(path)), os.path.abspath(str(top))
    return path == top or path.startswith(top.rstrip(os.sep) + os.sep)


def explain(e, mac=None, drive=None) -> str:
    """An error in words a person can act on: which file, this Mac or the drive, and what to try.
    `mac` is the folder or file being read on this Mac, `drive` the folder on the drive."""
    if not isinstance(e, OSError):
        return str(e)
    where = e.filename
    name = os.path.basename(str(where).rstrip(os.sep)) if where else ""
    if _under(where, drive):
        side = "drive"
    elif _under(where, mac):
        side = "mac"
        if mac and os.path.abspath(str(where)) != os.path.abspath(str(mac)):
            name = os.path.relpath(str(where), os.path.dirname(os.path.abspath(str(mac))))
    else:
        side = ""
    if e.errno == errno.EIO:
        if side == "drive":
            return (f"the drive failed to read or write {name} (macOS error 5, \"input/output error\"). The "
                    "drive may have slept, been unplugged or be failing: plug it straight into the Mac (not "
                    "through a hub), run First Aid on it in Disk Utility, and try again")
        if side == "mac":
            return (f"this Mac could not read {name} (macOS error 5, \"input/output error\"). That file may "
                    "be damaged, or held by iCloud or Dropbox and not downloaded. Open it once in Finder, run "
                    "First Aid on Macintosh HD in Disk Utility, or leave it out and move the rest")
        return ("macOS reported error 5 (\"input/output error\"): a disk failed to read or write"
                + (f" {name}" if name else "") + ". Run First Aid in Disk Utility on the drive and on this Mac")
    if e.errno == errno.ENOSPC:
        return {"drive": "the drive is full", "mac": "this Mac's disk is full"}.get(
            side, "a disk is full (no space left on device)")
    if e.errno in (errno.ENOENT, errno.ENXIO, errno.ENODEV) and side == "drive":
        return "the drive went away during the copy (unplugged or asleep); try again with it plugged in"
    if e.errno in (errno.EACCES, errno.EPERM):
        return (f"{'the drive' if side == 'drive' else 'macOS'} refused access to {name or 'a file'}"
                + ("" if side == "drive" else "; Guardian may need Full Disk Access"))
    return f"{e.strerror or e}" + (f" ({name})" if name else "")


# Extended attributes that carry no data of their own: losing them on a round trip loses a
# "downloaded from" note, a Finder flag or a tag at most. Anything else (a resource fork above
# all) holds real data the tar does not carry, so whatever has it stays on the Mac.
BENIGN_XATTRS = {"com.apple.quarantine", "com.apple.lastuseddate#PS", "com.apple.FinderInfo",
                 "com.apple.provenance", "com.apple.macl", "com.apple.TextEncoding"}


def _xattr_names(path) -> list:
    if hasattr(os, "listxattr"):
        try:
            return os.listxattr(path, follow_symlinks=False)
        except OSError:
            return []
    if not IS_MAC:
        return []
    try:
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        p = os.fsencode(str(path))
        n = libc.listxattr(p, None, ctypes.c_size_t(0), 1)          # 1 = XATTR_NOFOLLOW
        if n <= 0:
            return []
        buf = ctypes.create_string_buffer(n)
        n = libc.listxattr(p, buf, ctypes.c_size_t(n), 1)
        return [x.decode("utf-8", "replace") for x in buf.raw[:max(n, 0)].split(b"\0") if x]
    except (OSError, AttributeError, ValueError):
        return []


def data_xattr(src):
    """(path, attribute name) of the first entry holding data the archive would not carry, or None."""
    for path, _st in walk_entries(src):
        for name in _xattr_names(path):
            if name not in BENIGN_XATTRS and not name.startswith("com.apple.metadata:"):
                return path, name
    return None


# ----------------------------------------------------------------- what could move

def resolve_root(raw, home: Path = None) -> Path:
    home = home or HOME
    p = Path(str(raw)).expanduser()
    return Path(os.path.normpath(p if p.is_absolute() else home / p))


def root_problem(root: Path, home: Path = None) -> str:
    """'' when guardian may offer this folder's children, else why not."""
    home = home or HOME
    try:
        rel = Path(os.path.realpath(root)).relative_to(os.path.realpath(home))
    except ValueError:
        return "outside the home folder"
    if not rel.parts:
        return "the home folder itself"
    if rel.parts[0] in FORBIDDEN_TOP or rel.parts[0].startswith("."):
        return f"~/{rel.parts[0]} is never archived"
    try:
        if root.is_symlink() or not root.is_dir():
            return "not a folder"
        os.scandir(root).close()
    except PermissionError:
        return "macOS will not let this program read it"
    except OSError as e:
        return f"it cannot be read ({e.strerror or e})"
    return ""


def root_problems(roots, home: Path = None) -> list:
    """[[root, why], ...] for every configured root guardian cannot use. The first real Mac's
    background agent was refused ~/Documents by macOS and reported 'nothing to move'."""
    out = []
    for raw in roots or []:
        root = resolve_root(raw, home)
        why = root_problem(root, home)
        if why:
            out.append([str(root), why])
    return out


def _raise(err):
    raise err


def walk_entries(src):
    """Every directory, file and symlink under src (src itself first) as (path, lstat), in
    one fixed order. The writer, the verifier and the measuring all use this walk, so they
    agree on what the folder contains. Sockets, pipes and devices are skipped: not data.
    An unreadable directory raises instead of being silently treated as empty."""
    src = str(src)
    top = os.lstat(src)
    yield src, top
    if not stat.S_ISDIR(top.st_mode):
        return                       # a single file: it is the whole archive
    for d, dirs, files in os.walk(src, followlinks=False, onerror=_raise):
        dirs.sort()
        links = [n for n in dirs if os.path.islink(os.path.join(d, n))]
        for n in sorted(files + links):
            p = os.path.join(d, n)
            st = os.lstat(p)
            if stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
                yield p, st
        for n in dirs:
            if n not in links:
                p = os.path.join(d, n)
                yield p, os.lstat(p)


def tree_stat(src) -> dict:
    """One walk: bytes on disk, bytes of content, entries, newest change, cloud placeholders."""
    out = {"disk": 0, "logical": 0, "entries": 0, "newest": 0.0, "dataless": 0}
    for _p, st in walk_entries(src):
        out["entries"] += 1
        out["disk"] += st.st_blocks * 512
        if stat.S_ISREG(st.st_mode):
            out["logical"] += st.st_size
            if getattr(st, "st_flags", 0) & SF_DATALESS:
                out["dataless"] += 1
        if st.st_mtime > out["newest"]:
            out["newest"] = st.st_mtime
    return out


def session_cwds(session_dirs, since: float, home: Path = None) -> dict:
    """{working folder: when a thread there was last active} from agent session logs changed
    since the given time. Codex rollouts and Claude Code transcripts both carry "cwd" near
    the top; only the first 16 KB of each recent file is read, and nothing is written."""
    home = home or HOME
    out = {}
    for raw in session_dirs or []:
        base = resolve_root(raw, home)
        try:
            walker = os.walk(base, followlinks=False)
            for d, _dirs, files in walker:
                for f in files:
                    if not f.endswith(".jsonl"):
                        continue
                    p = os.path.join(d, f)
                    try:
                        m = os.lstat(p).st_mtime
                        if m < since:
                            continue
                        with open(p, "rb") as fh:
                            head = fh.read(16384).decode("utf-8", "replace")
                    except OSError:
                        continue
                    for raw_cwd in set(CWD_RE.findall(head)):
                        try:
                            cwd = json.loads('"' + raw_cwd + '"')
                        except ValueError:
                            cwd = raw_cwd
                        if m > out.get(cwd, 0.0):
                            out[cwd] = m
        except OSError:
            continue
    return out


def last_thread_use(path: str, cwds: dict) -> float:
    """When an agent thread last worked in this folder or anywhere inside it (0.0 = never seen)."""
    prefix = path.rstrip("/") + "/"
    return max([t for c, t in cwds.items() if c == path or c.startswith(prefix)] or [0.0])


def scan(roots, min_age_days: float, min_mb: float = 50, now: float = None, home: Path = None,
         session_dirs=None, restored: dict = None) -> list:
    """Every child folder of every root, each with what it holds and, in 'keep', why it stays
    ('' = it could move). Read-only. Biggest first."""
    now = now or time.time()
    home = home or HOME
    restored = restored or {}
    cwds = session_cwds(session_dirs, now - min_age_days * 86400, home)
    out = []
    for raw in roots or []:
        root = resolve_root(raw, home)
        if root_problem(root, home):
            continue
        try:
            children = sorted(root.iterdir())
        except OSError:
            continue
        for c in children:
            try:
                st = os.lstat(c)       # not pathlib: its is_dir() raises on "Input/output error"
            except OSError:
                continue
            if c.name.startswith(".") or not stat.S_ISDIR(st.st_mode):
                continue
            row = {"root": str(root), "name": c.name, "path": str(c), "mb": 0, "logical_mb": 0,
                   "entries": 0, "newest": 0.0, "age_days": 0, "keep": ""}
            try:
                s = tree_stat(c)
            except OSError as e:
                row["keep"] = f"could not be read ({e.strerror or e})"
                out.append(row)
                continue
            used = last_thread_use(str(c), cwds)
            back = restored.get(str(c), 0.0)
            last = max(s["newest"], used, back)
            age = (now - last) / 86400
            row.update(mb=round(s["disk"] / 1048576), logical_mb=round(s["logical"] / 1048576),
                       entries=s["entries"], newest=s["newest"], age_days=int(age))
            if s["dataless"]:
                row["keep"] = "partly in the cloud, not on this disk"
            elif age < min_age_days:
                what = ("an agent thread worked in it" if last == used else
                        "you brought it back" if last == back else "changed")
                row["keep"] = f"{what} {int(age)} days ago" if age >= 1 else f"{what} today"
            elif s["disk"] < min_mb * 1048576:
                row["keep"] = "small"
            out.append(row)
    return sorted(out, key=lambda r: -r["mb"])


# ----------------------------------------------------------------- where it could go

MOUNT_RE = re.compile(r"^(\S+) on (/.*) \(([^)]*)\)$")


def parse_mounts(text: str) -> list:
    """`mount` on macOS: '/dev/disk7s1 on /Volumes/My Passport (apfs, local, nodev, journaled)'."""
    out = []
    for line in text.splitlines():
        m = MOUNT_RE.match(line.strip())
        if m:
            flags = [f.strip() for f in m.group(3).split(",")]
            out.append({"device": m.group(1), "path": m.group(2), "fs": flags[0], "flags": flags[1:]})
    return out


def _disk_no(device: str):
    m = re.match(r"/dev/disk(\d+)", device)
    return m.group(1) if m else None


def eligible_volumes(mounts: list, free_mb=None, writable=None) -> list:
    """Drives a folder could move to: mounted under /Volumes, local, writable, a format that
    holds big files, and not another volume of the startup disk (that would free nothing)."""
    free_mb = free_mb or (lambda p: shutil.disk_usage(p).free // 1048576)
    writable = writable or (lambda p: os.access(p, os.W_OK))
    boot = next((_disk_no(m["device"]) for m in mounts if m["path"] == "/"), None)
    out = []
    for m in mounts:
        name = m["path"][len("/Volumes/"):] if m["path"].startswith("/Volumes/") else ""
        if not name or "/" in name or name.startswith("."):
            continue
        if m["fs"] not in GOOD_FS or "local" not in m["flags"] or "read-only" in m["flags"] \
                or "nobrowse" in m["flags"]:
            continue
        if boot is not None and _disk_no(m["device"]) == boot:
            continue
        try:
            if not writable(m["path"]):
                continue
            out.append({"name": name, "path": m["path"], "fs": m["fs"], "free_mb": int(free_mb(m["path"]))})
        except OSError:
            continue
    return out


def volumes() -> list:
    import subprocess
    try:
        text = subprocess.run(["mount"], capture_output=True, text=True, timeout=10).stdout
    except Exception:
        return []
    return eligible_volumes(parse_mounts(text))


def pick_destination(vols: list, wanted: str = "", need_mb: float = 0):
    """(volume, '') or (None, why). wanted is a volume name or a folder on one; '' means the
    connected drive with the most room. The result's 'base' is where Guardian Archive goes."""
    wanted = (wanted or "").rstrip("/")
    if wanted:
        vols = [v for v in vols if wanted in (v["name"], v["path"]) or wanted.startswith(v["path"] + "/")]
        if not vols:
            return None, f"{wanted} is not connected"
    if not vols:
        return None, "no external drive is connected"
    best = max(vols, key=lambda v: v["free_mb"])
    need = need_mb * 1.05 + 1024
    if best["free_mb"] < need:
        return None, f"{best['name']} has {best['free_mb'] / 1024:.0f} GB free; {need / 1024:.0f} GB is needed"
    return dict(best, base=wanted if wanted.startswith("/") else best["path"]), ""


def dest_dir(volume: dict, root: str, home: Path = None, host: str = None) -> Path:
    """<drive>/Guardian Archive/<this Mac>/<the root, relative to home>/"""
    rel = os.path.relpath(os.path.realpath(root), os.path.realpath(home or HOME))
    if rel.startswith(".."):               # never climb out of the archive folder
        rel = os.path.basename(str(root).rstrip("/"))
    return Path(volume["base"]) / ARCHIVE_FOLDER / (host or HOST) / rel


# ----------------------------------------------------------------- copy, check, remove

def _fcntl(f, name: str, number: int):
    if IS_MAC:
        try:
            fcntl.fcntl(f.fileno(), getattr(fcntl, name, number), 1)
        except (OSError, ValueError):
            pass


def _nocache(f):
    """Tens of GB should not pass through the file cache of a Mac that is short of memory;
    and a read-back that skips the cache really comes from the drive."""
    _fcntl(f, "F_NOCACHE", 48)


class _HashWriter:
    def __init__(self, f, path=None):
        self.f, self.h, self.n, self.path = f, hashlib.sha256(), 0, path

    def write(self, b):
        self.h.update(b)
        self.n += len(b)
        try:
            return self.f.write(b)
        except OSError as e:
            raise _tag(e, self.path)

    def tell(self):
        return self.n


class _Reader:
    """A source file whose failed reads name the file."""
    def __init__(self, f, path):
        self.f, self.path = f, path

    def read(self, *a):
        try:
            return self.f.read(*a)
        except OSError as e:
            raise _tag(e, self.path)

    def readinto(self, b):
        try:
            return self.f.readinto(b)
        except OSError as e:
            raise _tag(e, self.path)

    def __getattr__(self, name):         # seek, tell, close ... as the file has them
        return getattr(self.f, name)


def write_tar(src, tar_path) -> dict:
    src = Path(src)
    base = str(src.parent)
    entries = 0
    with open(tar_path, "wb", buffering=4 * CHUNK) as raw:
        _nocache(raw)
        hw = _HashWriter(raw, tar_path)
        with tarfile.open(fileobj=hw, mode="w", format=tarfile.PAX_FORMAT, copybufsize=CHUNK) as tar:
            for path, _st in walk_entries(src):
                ti = tar.gettarinfo(path, arcname=os.path.relpath(path, base))
                if ti is None:
                    raise ArchiveError(f"cannot archive {path}")
                if ti.isreg():
                    with open(path, "rb", buffering=0) as f:
                        _nocache(f)
                        tar.addfile(ti, _Reader(f, path))
                else:
                    tar.addfile(ti)
                tar.members.clear()      # tarfile keeps a record per entry; a big folder has 500,000
                entries += 1
        try:
            raw.flush()
            os.fsync(raw.fileno())
        except OSError as e:
            raise _tag(e, tar_path)
        _fcntl(raw, "F_FULLFSYNC", 51)
    return {"entries": entries, "bytes": hw.n, "sha256": hw.h.hexdigest()}


def _readn(f, n: int) -> bytes:
    parts, got = [], 0
    while got < n:
        b = f.read(n - got)
        if not b:
            break
        parts.append(b)
        got += len(b)
    return b"".join(parts)


def _same_content(tf, path: str) -> bool:
    with open(path, "rb", buffering=0) as f:
        _nocache(f)
        f = _Reader(f, path)
        while True:
            a, b = _readn(tf, CHUNK), _readn(f, CHUNK)
            if a != b:
                return False
            if not a:
                return True


def verify_tar(src, tar_path) -> dict:
    """Read the archive back and compare it with the folder: the same entries in the same
    order, the same types, link targets and sizes, and the same bytes in every file.
    {'ok': bool, 'entries': n, 'why': str}"""
    src = Path(src)
    base = str(src.parent)
    n = 0
    try:
        with open(tar_path, "rb", buffering=4 * CHUNK) as raw:
            _nocache(raw)
            with tarfile.open(fileobj=_Reader(raw, tar_path), mode="r:") as tar:
                for path, st in walk_entries(src):
                    arc = os.path.relpath(path, base)
                    m = tar.next()
                    tar.members.clear()
                    if m is None:
                        return {"ok": False, "entries": n, "why": f"missing from the copy: {arc}"}
                    if m.name.rstrip("/") != arc:
                        return {"ok": False, "entries": n, "why": f"differs: {arc} (the copy has {m.name} there)"}
                    if stat.S_ISDIR(st.st_mode):
                        same = m.isdir()
                    elif stat.S_ISLNK(st.st_mode):
                        same = m.issym() and m.linkname == os.readlink(path)
                    elif m.islnk():        # a second name for a file already in the copy
                        same = os.path.samestat(st, os.lstat(os.path.join(base, m.linkname)))
                    else:
                        same = m.isreg() and m.size == st.st_size and _same_content(tar.extractfile(m), path)
                    if not same:
                        return {"ok": False, "entries": n, "why": f"differs: {arc}"}
                    n += 1
                extra = tar.next()
                if extra is not None:
                    return {"ok": False, "entries": n, "why": f"the copy has an extra entry: {extra.name}"}
    except (OSError, tarfile.TarError, ArchiveError) as e:
        why = explain(e, mac=src, drive=os.path.dirname(os.path.abspath(str(tar_path))))
        return {"ok": False, "entries": n, "why": f"could not be read back ({why})"}
    return {"ok": True, "entries": n, "why": ""}


def free_name(folder: Path, name: str) -> Path:
    p, i = folder / f"{name}.tar", 2
    while p.exists() or p.with_name(p.name + ".partial").exists():
        p, i = folder / f"{name}-{i}.tar", i + 1
    return p


def force_rmtree(path) -> int:
    """Remove a folder even if parts of it are read-only or locked (module caches often are).
    Returns how many entries could not be removed."""
    failed = []
    kw = {"onexc" if sys.version_info >= (3, 12) else "onerror": lambda _f, p, _e: failed.append(p)}
    shutil.rmtree(path, **kw)
    if failed and os.path.lexists(path):
        for d, dirs, files in os.walk(path):       # unlock, top down, then try once more
            for q in [d] + [os.path.join(d, n) for n in dirs + files]:
                try:
                    if hasattr(os, "lchflags"):
                        os.lchflags(q, 0)
                    if not os.path.islink(q):
                        os.chmod(q, 0o700)
                except OSError:
                    pass
        failed.clear()
        shutil.rmtree(path, **kw)
    return len(failed)


def remove_file(path) -> int:
    """Remove one file, unlocking it first if it is locked. Returns 1 if it is still there."""
    for attempt in (1, 2):
        try:
            os.unlink(path)
            return 0
        except FileNotFoundError:
            return 0
        except OSError:
            if attempt == 2:
                return 1
            try:
                if hasattr(os, "lchflags"):
                    os.lchflags(path, 0)
                os.chmod(path, 0o600)
            except OSError:
                pass
    return 1


def read_manifest(path) -> list:
    out = []
    try:
        for line in Path(path).read_text().splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    except OSError:
        pass
    return out


def _append(path, row: dict):
    if path is None:
        return
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(row) + "\n")


def on_drive(rows: list) -> list:
    """Folders that were moved and have not been brought back, oldest first."""
    back = {r.get("archive") for r in rows if r.get("kind") == "restored"}
    return [r for r in rows if r.get("kind") == "archived" and r.get("archive") not in back]


def restored_at(rows: list) -> dict:
    """{folder: when it was last brought back}: a folder you asked for counts as used then."""
    out = {}
    for r in rows:
        if r.get("kind") == "restored" and r.get("source"):
            out[r["source"]] = max(out.get(r["source"], 0.0), datetime.fromisoformat(r["ts"]).timestamp())
    return out


def _note(root: str, row: dict, restore_hint: str):
    """One plain file in the root saying where things went: found by a person browsing
    Finder long after the notification is forgotten."""
    try:
        p = Path(root) / NOTE_NAME
        new = not p.exists()
        with p.open("a") as f:
            if new:
                f.write("Guardian moved these folders and files to an external drive to free space on this\n"
                        "Mac. Each was copied, the copy was read back and compared byte for byte, and only\n"
                        "then was it removed here. Bring one back with the command on its line.\n\n")
            f.write(f"{row['ts'][:16].replace('T', ' ')}  {row['name']}  ({row['mb'] / 1024:.1f} GB)  ->  "
                    f"{row['archive']}\n    bring it back: {restore_hint} {row['name']}\n")
    except OSError:
        pass


def archive_one(cand: dict, folder: Path, manifest=None, restore_hint: str = "guardian.py archive --restore",
                host: str = None) -> dict:
    """Copy one folder (or one file) to <folder>/<name>.tar, read the copy back, and only if it
    matches and the original did not change, remove the original. Returns {'ok', 'name', 'why', ...}."""
    src = Path(cand["path"])
    res = {"ok": False, "name": src.name, "source": str(src), "why": "", "mb": cand.get("mb", 0)}
    part = made = None
    t0 = time.time()
    try:
        before = tree_stat(src)
        if before["dataless"]:
            raise ArchiveError("partly in the cloud, not on this disk")
        extra = data_xattr(src)
        if extra:
            what = "a resource fork" if extra[1] == "com.apple.ResourceFork" else f"extra Mac data ({extra[1]})"
            raise ArchiveError(f"{os.path.basename(extra[0])} holds {what} that the drive's copy cannot carry, "
                               "so it stays on this Mac")
        if cand.get("newest") and before["newest"] > cand["newest"] + 1:
            raise ArchiveError("it changed after it was measured")
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        tar_path = free_name(folder, src.name)
        part = tar_path.with_name(tar_path.name + ".partial")
        w = write_tar(src, part)
        v = verify_tar(src, part)
        if not v["ok"]:
            raise ArchiveError("the copy does not match: " + v["why"])
        after = tree_stat(src)
        if v["entries"] != w["entries"] or any(after[k] != before[k] for k in ("newest", "entries", "logical")):
            raise ArchiveError("the folder changed while it was being copied")
        os.replace(part, tar_path)
        part, made = None, tar_path
        # Step it aside before removing it, then look once more: an app that saves into it after the
        # last check saves into the renamed one, and that is seen here and the original put back.
        hold = src.with_name(f".guardian-moving-{os.getpid()}-{src.name}")
        os.rename(src, hold)
        last = tree_stat(hold)
        if any(last[k] != before[k] for k in ("newest", "entries", "logical")):
            if not os.path.lexists(src):
                os.rename(hold, src)
            try:
                tar_path.unlink()
            except OSError:
                pass
            raise ArchiveError("it changed while it was being copied" +
                               ("" if not os.path.lexists(hold) else f"; it is at {hold}"))
    except (OSError, tarfile.TarError, ArchiveError) as e:
        for leftover in (part, made):          # a copy that is not recorded is not left on the drive
            if leftover is not None:
                try:
                    leftover.unlink()
                except OSError:
                    pass
        res["why"] = explain(e, mac=src, drive=folder)
        if isinstance(e, OSError):
            res["error"] = repr(e)
        return res
    row = {"ts": datetime.now().isoformat(timespec="seconds"), "host": host or HOST, "kind": "archived",
           "name": src.name, "source": str(src), "root": cand.get("root", str(src.parent)),
           "archive": str(tar_path), "mb": round(before["disk"] / 1048576), "entries": w["entries"],
           "bytes": w["bytes"], "sha256": w["sha256"], "seconds": round(time.time() - t0, 1)}
    try:                                   # a small card next to the archive, for whoever finds the drive
        Path(str(tar_path) + ".json").write_text(json.dumps(row, indent=1) + "\n")
    except OSError:
        pass
    _append(manifest, row)                 # recorded before anything is removed
    left = force_rmtree(hold) if stat.S_ISDIR(os.lstat(hold).st_mode) else remove_file(hold)
    if left and os.path.lexists(hold) and not os.path.lexists(src):
        os.rename(hold, src)               # what could not be removed goes back under its own name
    _note(row["root"], row, restore_hint)
    res.update(ok=True, archive=str(tar_path), mb=row["mb"], entries=row["entries"],
               seconds=row["seconds"], leftover=left)
    if left:
        res["why"] = (f"copied and checked to {tar_path}, but {left} items could not be removed here; they are "
                      f"still in {src}")
    return res


# ----------------------------------------------------------------- a cloud folder as the destination
# A Mac with no drive plugged in can still move things off its disk: into a cloud folder
# (Dropbox). The archive is written there like on a drive and checked the same way; the cloud
# app uploads it; and once the upload is done the local copy is given back ("online-only").
# Only macOS can do that last step, and it refuses until the upload has really finished (tried
# on a real Mac, Dec 2026: "The file couldn't be saved" twice while a 3 MB file uploaded, then
# yes; the file read back from Dropbox byte for byte). So nothing here decides when a file is
# safe to give back: it asks, and takes no for an answer.

def is_dataless(path) -> bool:
    """True when the file is a cloud placeholder: its contents are not on this disk."""
    try:
        return bool(os.lstat(path).st_flags & SF_DATALESS)
    except (OSError, AttributeError):
        return False


def is_cloud_path(path, home: Path = None) -> bool:
    """Inside a folder a cloud app keeps in step (macOS puts them all under ~/Library/CloudStorage,
    and iCloud Drive under ~/Library/Mobile Documents)."""
    home = os.path.realpath(home or HOME)
    real = os.path.realpath(path)
    return any(real.startswith(os.path.join(home, top) + os.sep)
               for top in ("Library/CloudStorage", "Library/Mobile Documents"))


_OBJC = None


def _objc():
    """Foundation through ctypes (no third-party module): just enough to call NSFileManager."""
    global _OBJC
    if _OBJC is None:
        import ctypes
        import ctypes.util
        lib = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        ctypes.cdll.LoadLibrary("/System/Library/Frameworks/Foundation.framework/Foundation")
        lib.objc_getClass.restype = ctypes.c_void_p
        lib.objc_getClass.argtypes = [ctypes.c_char_p]
        lib.sel_registerName.restype = ctypes.c_void_p
        lib.sel_registerName.argtypes = [ctypes.c_char_p]

        def send(restype, *argtypes):
            return ctypes.cast(lib.objc_msgSend, ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *argtypes))
        _OBJC = (ctypes, lib, send)
    return _OBJC


def evict(path) -> tuple:
    """Ask macOS to keep this file in the cloud only. (True, '') when its contents are no longer
    on this disk; (False, why) otherwise, which is the normal answer while it is still uploading."""
    if not IS_MAC:
        return False, "only on a Mac"
    if is_dataless(path):
        return True, ""
    try:
        ctypes, lib, send = _objc()
        cls, sel = lib.objc_getClass, lib.sel_registerName
        pool = send(ctypes.c_void_p)(send(ctypes.c_void_p)(cls(b"NSAutoreleasePool"), sel(b"alloc")), sel(b"init"))
        try:
            text = send(ctypes.c_void_p, ctypes.c_char_p)(cls(b"NSString"), sel(b"stringWithUTF8String:"),
                                                          os.fsencode(str(path)))
            url = send(ctypes.c_void_p, ctypes.c_void_p)(cls(b"NSURL"), sel(b"fileURLWithPath:"), text)
            fm = send(ctypes.c_void_p)(cls(b"NSFileManager"), sel(b"defaultManager"))
            err = ctypes.c_void_p(0)
            ok = send(ctypes.c_bool, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
                fm, sel(b"evictUbiquitousItemAtURL:error:"), url, ctypes.byref(err))
            why = ""
            if not ok and err.value:
                desc = send(ctypes.c_void_p)(err, sel(b"localizedDescription"))
                raw = send(ctypes.c_char_p)(desc, sel(b"UTF8String")) if desc else None
                why = (raw or b"").decode("utf-8", "replace")
        finally:
            send(None)(pool, sel(b"drain"))
    except Exception as e:                 # a Mac without the call, a path it cannot express
        return False, f"macOS could not be asked ({e.__class__.__name__})"
    if is_dataless(path):
        return True, ""
    return False, why or ("it has not finished uploading" if ok else "macOS said no")


def cloud_rows(rows: list, home: Path = None) -> list:
    """The archives that were written into a cloud folder (still archived, not restored)."""
    return [r for r in on_drive(rows) if is_cloud_path(r["archive"], home)]


def settle_cloud(rows: list, give_back=evict, home: Path = None) -> dict:
    """Give back the local copy of every cloud archive that has finished uploading.
    {'freed': [(name, mb)], 'waiting': [(name, mb, why)], 'online': n}. Safe to call any time."""
    out = {"freed": [], "waiting": [], "online": 0}
    for r in cloud_rows(rows, home):
        p = r["archive"]
        if not os.path.lexists(p):
            continue
        if is_dataless(p):
            out["online"] += 1
            continue
        ok, why = give_back(p)
        if ok:
            out["freed"].append((r["name"], r.get("mb", 0)))
        else:
            out["waiting"].append((r["name"], r.get("mb", 0), why))
    return out


# ----------------------------------------------------------------- a second home
# A folder that has been moved exists in one place: the drive. The copy was checked, but one
# drive is not a backup. Guardian keeps track of where each archive has copies, says so while
# there is only one, and can make a checked second copy on another drive.

def archive_rel(path: str) -> str:
    """The part of an archive's path below the 'Guardian Archive' folder ('' if it has none)."""
    marker = "/" + ARCHIVE_FOLDER + "/"
    return path.split(marker, 1)[1] if marker in path else ""


def recorded_copies(rows: list) -> dict:
    """{first copy: [second copies...]} as written in the manifest."""
    out = {}
    for r in rows:
        if r.get("kind") == "second" and r.get("archive") and r.get("copy"):
            if r["copy"] not in out.setdefault(r["archive"], []):
                out[r["archive"]].append(r["copy"])
    return out


def find_copies(row: dict, places: list) -> list:
    """Files that look like another copy of this archive: the same name and the same number of
    bytes, under any of the given places (a drive, or a folder the owner named), either at the
    usual spot below 'Guardian Archive' or straight inside."""
    first, size = row["archive"], row.get("bytes")
    rel, name = archive_rel(first), os.path.basename(first)
    out = []
    for place in places:
        spots = ([os.path.join(place, ARCHIVE_FOLDER, rel), os.path.join(place, rel)] if rel else []) + \
                [os.path.join(place, name)]
        for cand in spots:
            try:
                if os.path.abspath(cand) != os.path.abspath(first) and os.path.isfile(cand) and \
                        (size is None or os.path.getsize(cand) == size):
                    out.append(cand)
                    break
            except OSError:
                continue
    return out


def copy_still_counts(copy: str, size: int = None) -> bool:
    """A recorded copy counts while its drive is away. It stops counting when the folder it
    was in is there and the file is not, or the file is no longer the size it should be."""
    try:
        if os.path.isfile(copy):
            return size is None or os.path.getsize(copy) == size
    except OSError:
        return False
    return not os.path.isdir(os.path.dirname(copy))


def _same_disk(a, b) -> bool:
    return os.stat(a).st_dev == os.stat(b).st_dev


def _file_sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb", buffering=0) as f:
        _nocache(f)
        while True:
            b = _readn(f, CHUNK)
            if not b:
                return h.hexdigest()
            h.update(b)


def copy_archive(row: dict, dest_root, manifest=None, same_disk=None) -> dict:
    """Make a second copy of one archive under <dest_root>/Guardian Archive/. The first copy is
    read once and must still match the checksum recorded when it was written; the new copy is
    then read back and must match too. Nothing is ever removed. {'ok', 'name', 'why', ...}"""
    src = Path(row["archive"])
    res = {"ok": False, "name": row["name"], "why": "", "mb": row.get("mb", 0)}
    dest = Path(dest_root) / ARCHIVE_FOLDER / (archive_rel(str(src)) or src.name)
    part = None
    try:
        if not src.is_file():
            raise ArchiveError(f"the first copy is not reachable ({src})")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if (same_disk or _same_disk)(src, dest.parent):
            raise ArchiveError("that is the same drive as the first copy")
        if dest.exists():
            raise ArchiveError(f"{dest} already exists")
        part = dest.with_name(dest.name + ".partial")
        h = hashlib.sha256()
        with open(src, "rb", buffering=0) as fi, open(part, "wb", buffering=4 * CHUNK) as fo:
            _nocache(fi)
            _nocache(fo)
            while True:
                b = _readn(fi, CHUNK)
                if not b:
                    break
                h.update(b)
                fo.write(b)
            fo.flush()
            os.fsync(fo.fileno())
            _fcntl(fo, "F_FULLFSYNC", 51)
        if row.get("sha256") and h.hexdigest() != row["sha256"]:
            res["first_copy_damaged"] = True
            raise ArchiveError("the first copy no longer matches the checksum recorded when it was written")
        if _file_sha256(part) != h.hexdigest():
            raise ArchiveError("the second copy does not read back the same")
        os.replace(part, dest)
        part = None
        try:
            shutil.copyfile(str(src) + ".json", str(dest) + ".json")
        except OSError:
            pass
    except (OSError, ArchiveError) as e:
        if part is not None:
            try:
                part.unlink()
            except OSError:
                pass
        res["why"] = explain(e, drive=dest.parent)
        return res
    _append(manifest, {"ts": datetime.now().isoformat(timespec="seconds"), "host": row.get("host", HOST),
                       "kind": "second", "name": row["name"], "archive": str(src), "copy": str(dest),
                       "verified": True})
    res.update(ok=True, copy=str(dest))
    return res


# ----------------------------------------------------------------- bring one back

_TRUSTED = {"filter": "fully_trusted"} if hasattr(tarfile, "fully_trusted_filter") else {}


def _extract(tar, into):
    """Unpack one entry at a time (no per-entry record kept in memory). Folders get their
    permissions and dates last, so a read-only folder can still be filled; links get their
    dates too, which tarfile leaves at 'now'. The archive is our own, checked when written."""
    into = str(into)
    folders = []
    while True:
        m = tar.next()
        tar.members.clear()
        if m is None:
            break
        tar.extract(m, into, set_attrs=not m.isdir(), **_TRUSTED)
        target = os.path.join(into, m.name)
        if m.isdir():
            folders.append((target, m.mode, m.mtime))
        elif m.issym():
            try:
                os.utime(target, (m.mtime, m.mtime), follow_symlinks=False)
            except (OSError, NotImplementedError):
                pass
    for target, mode, mtime in reversed(folders):
        os.utime(target, (mtime, mtime))
        os.chmod(target, mode & 0o7777)


def restore(row: dict, manifest=None, keep_free_mb: int = 2048, source: str = None) -> dict:
    """Put an archived folder back where it was. The drive's copy stays. `source` names another
    copy of the archive to read when the first one's drive is not connected."""
    tar_path, target = Path(source or row["archive"]), Path(row["source"])
    res = {"ok": False, "name": row["name"], "source": str(target), "why": ""}
    if not tar_path.exists():
        res["why"] = f"its drive is not connected (looked for {tar_path})"
        return res
    if target.exists() or target.is_symlink():
        res["why"] = f"{target} already exists"
        return res
    parent = target.parent
    try:
        parent.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(parent).free // 1048576
        need = row.get("bytes", 0) // 1048576
        if is_dataless(tar_path):          # a cloud copy comes down first, then is unpacked: twice the room
            need *= 2
        if free - need < keep_free_mb:
            raise ArchiveError(f"it needs {need / 1024:.1f} GB and this Mac has {free / 1024:.1f} GB free")
        # The drive's copy must still be the one made on the day: a drive can hand back a file that
        # reads cleanly but changed. Checked against the checksum recorded when the folder moved.
        if row.get("sha256") and _file_sha256(tar_path) != row["sha256"]:
            raise ArchiveError("the drive's copy has changed since it was made (its checksum no longer "
                               "matches); nothing was restored. Try the second copy if there is one")
        tmp = parent / f".guardian-restore-{os.getpid()}"
        try:
            with tarfile.open(tar_path, "r:") as tar:
                _extract(tar, tmp)
            v = verify_tar(tmp / target.name, tar_path)
            if not v["ok"]:
                raise ArchiveError("what came back does not match the drive's copy: " + v["why"])
            os.rename(tmp / target.name, target)
        finally:
            if tmp.exists():
                force_rmtree(tmp)
    except (OSError, tarfile.TarError, ArchiveError) as e:
        res["why"] = explain(e, mac=parent, drive=tar_path.parent)
        return res
    _append(manifest, {"ts": datetime.now().isoformat(timespec="seconds"), "host": row.get("host", HOST),
                       "kind": "restored", "name": row["name"], "source": str(target), "archive": row["archive"],
                       "read_from": str(tar_path)})
    res.update(ok=True, archive=str(tar_path), mb=row.get("mb", 0))
    return res
