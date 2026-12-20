import hashlib
import json
import os
from pathlib import Path
import tempfile

BASE = Path(__file__).resolve().parent
DATA = BASE.parent
PRIVATE = BASE / "private"
VERSION = "1.0.0"
REVISION = "1.1.0"
WORK = PRIVATE / "hardening"


# reject duplicate object members before they can hide conflicting data
def unique_pairs(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate object key")
    return data


# reject nonfinite values and isolated surrogate code points
def decode(raw):
    value = json.loads(raw, object_pairs_hook=unique_pairs)
    json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
    return value


# stream original documents without loading whole books into memory
def file_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


# recover the source key from the last physical-page separator
def source(pid: str) -> str:
    return pid.rsplit("-", 1)[0]


# hash bytes or canonical json for stable artifact keys
def digest(value):
    if not isinstance(value, bytes):
        value = json.dumps(value, sort_keys=True, allow_nan=False).encode()
    return hashlib.sha256(value).hexdigest()


# read a utf8 research artifact including spreadsheet exports
def read(path):
    return decode(path.read_text("utf-8-sig"))


# replace only after flushing a complete sibling temporary file
def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(data, bytes):
        data = (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as out:
        temp = Path(out.name)
        try:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
            out.close()
            os.replace(temp, path)
        finally:
            out.close()
            temp.unlink(missing_ok=True)
