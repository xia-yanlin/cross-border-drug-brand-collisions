"""Cache territorial market codes for locally mounted immutable SQLite files."""
from contextlib import closing
from functools import lru_cache
import os
from pathlib import Path
import sqlite3
from threading import RLock

_lock = RLock()

def _snapshot(path):
    # SQLite's fixed-size header includes the transaction change counter.
    with path.open("rb") as stream:
        stat = os.fstat(stream.fileno())
        return (path, stat.st_size, stat.st_mtime_ns, (stat.st_dev, stat.st_ino, stream.read(100)))

@lru_cache(maxsize=32)
def _catalog(identity):
    path = identity[0]
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
        markets = tuple(code for code, in db.execute(
            "SELECT DISTINCT market FROM product WHERE market GLOB '[A-Z][A-Z]' ORDER BY market"
        ))
    if _snapshot(path) != identity:
        raise ValueError("Snapshot changed during market discovery. Retry on the completed mount.")
    return markets

def supported_markets(index_path):
    path = Path(index_path).resolve()
    try:
        with _lock:
            identity = _snapshot(path)
            return list(_catalog(identity))
    except (OSError, sqlite3.Error) as exc:
        raise ValueError("Cannot read product markets. Mount a rebuilt SQLite snapshot using --db PATH.") from exc

def clear_market_catalog_cache():
    with _lock:
        _catalog.cache_clear()

