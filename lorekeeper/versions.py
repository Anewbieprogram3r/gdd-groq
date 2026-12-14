"""GDD versions: numbered snapshots (v1, v2, ...) of a GDD file that can be listed, compared and restored."""
import difflib
import json
import shutil
from datetime import datetime
from pathlib import Path


def _folder(name, store):
    """Folder holding every version of one GDD, e.g. gdd_versions/Lantern_Tide_GDD.md/."""
    return Path(store) / name


def _log(name, store):
    """The list of {n, time, note} for one GDD, or [] if it has none yet."""
    f = _folder(name, store) / "log.json"
    if not f.exists():
        return []
    return json.loads(f.read_text(encoding="utf-8"))


def _file(name, n, store):
    """Path of version n's snapshot; ValueError if there is no such version."""
    if not any(v["n"] == n for v in _log(name, store)):
        raise ValueError(f"No version v{n} of {name}.")
    return _folder(name, store) / f"v{n}{Path(name).suffix}"


def save_version(path, note="", store="gdd_versions") -> int:
    """Copy the GDD into the store as the next version and return its number."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    folder = _folder(path.name, store)
    folder.mkdir(parents=True, exist_ok=True)
    log = _log(path.name, store)
    n = len(log)+1                                   # next number: v1 if log is empty
    shutil.copyfile(path, folder / f"v{n}{path.suffix}")   # copies bytes, so CRLF is kept
    log.append({"n": n, "time": datetime.now().isoformat(timespec="seconds"), "note": note})
    (folder / "log.json").write_text(json.dumps(log, indent=2), encoding="utf-8")
    return n


def list_versions(name, store="gdd_versions") -> list[dict]:
    """All versions of one GDD, oldest first."""
    return _log(name,store)


def read_version(name, n, store="gdd_versions") -> str:
    """The text of version n."""
    return _file(name, n, store).read_text(encoding="utf-8")


def restore_version(path, n, store="gdd_versions") -> str:
    """Put version n back into the GDD, saving the current text first so the restore can be undone."""
    path = Path(path)
    src = _file(path.name, n,store)                                 # find v{n} FIRST, so a bad n changes nothing
    save_version(path, f"Before restoring v{n}", store)
    shutil.copyfile(src, path)
    return f"Restored v{n} of {path.name}. The previous text was saved as a new version."


def diff_versions(name, a, b, store="gdd_versions") -> str:
    """Line-by-line changes from version a to version b ('' if they are the same)."""
    old = read_version(name, a, store).splitlines()
    new = read_version(name, b, store).splitlines()
    return "\n".join(difflib.unified_diff(old, new, f"v{a}", f"v{b}", lineterm=""))