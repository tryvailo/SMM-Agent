"""Shared local I/O for trend projections."""
import json
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

UTC = timezone.utc


def read(path, default=None):
    if path.is_symlink():
        raise ValueError('Unexpected link: ' + path.name)
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else default


def instant(value):
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value / 1000, UTC)
    dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    if not dt.tzinfo:
        raise ValueError('Measurement timestamps must include timezone')
    return dt.astimezone(UTC)


def database(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError('Expected a local SQLite file')
    db = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
    db.execute('PRAGMA query_only=ON')
    db.execute('PRAGMA trusted_schema=OFF')
    db.execute('BEGIN')
    return closing(db)


def save(path, data):
    if not isinstance(data, str):
        data = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf8', dir=path.parent, delete=False) as f:
        f.write(data)
    Path(f.name).replace(path)
