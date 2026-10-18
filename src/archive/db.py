"""SQLite manifest access for the Mike Benz archive.

Single-writer model: exactly one process may hold the writer lock at a
time. The lock is an OS-level advisory lock on a sidecar file named
``<db_path>.writer.lock`` (msvcrt on Windows, fcntl elsewhere). A sidecar
file is used instead of a ``writer_lock`` table row so that a crashed or
killed writer can never leave a stale lock behind: the OS releases the
lock automatically when the process exits.

Usage:
    python -m src.archive.db init <dbpath>
"""

from __future__ import annotations

import os
import sqlite3
import sys
import time
from pathlib import Path

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MIGRATIONS_DIR = PROJECT_ROOT / "db" / "migrations"

BUSY_TIMEOUT_MS = 5000


class WriterLockError(RuntimeError):
    """Raised when another process already holds the writer lock."""


def connect(path: os.PathLike | str) -> sqlite3.Connection:
    """Open the manifest DB with WAL, foreign keys and a busy timeout."""
    conn = sqlite3.connect(str(path), timeout=BUSY_TIMEOUT_MS / 1000)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
    return conn


class WriterLock:
    """Exclusive single-writer lock via a sidecar file. Fails fast."""

    def __init__(self, db_path: os.PathLike | str):
        self.lock_path = Path(str(db_path) + ".writer.lock")
        self._fh = None

    def acquire(self) -> "WriterLock":
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(self.lock_path, "a+b")
        fh.seek(0)  # msvcrt locks bytes at the current position; pin to byte 0
        try:
            if sys.platform == "win32":
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            fh.close()
            raise WriterLockError(
                f"another writer holds the lock: {self.lock_path}"
            ) from exc
        # Record holder diagnostics (informational only; the OS lock is
        # the authority, so this text going stale after a crash is fine).
        fh.seek(0)
        fh.truncate()
        fh.write(f"pid={os.getpid()} acquired_at={time.time()}\n".encode("utf-8"))
        fh.flush()
        self._fh = fh
        return self

    def release(self) -> None:
        if self._fh is None:
            return
        fh, self._fh = self._fh, None
        try:
            fh.seek(0)
            if sys.platform == "win32":
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        finally:
            fh.close()

    def __enter__(self) -> "WriterLock":
        return self.acquire()

    def __exit__(self, *exc_info) -> None:
        self.release()


def _migration_version(path: Path) -> int:
    return int(path.name.split("_", 1)[0])


def migrate(conn: sqlite3.Connection, migrations_dir: os.PathLike | str) -> list[int]:
    """Apply pending migrations in version order.

    Each migration file is wrapped in its own BEGIN IMMEDIATE/COMMIT and
    is idempotent, so re-running is a no-op. Returns the versions applied
    during this call.
    """
    migrations_dir = Path(migrations_dir)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " version INTEGER PRIMARY KEY,"
        " applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))"
        ")"
    )
    applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
    newly_applied: list[int] = []
    for path in sorted(migrations_dir.glob("*.sql"), key=_migration_version):
        version = _migration_version(path)
        if version in applied:
            continue
        sql = path.read_text(encoding="utf-8")
        conn.executescript(sql)
        # The script records its own version; this is a safety net.
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)", (version,)
        )
        conn.commit()
        newly_applied.append(version)
    return newly_applied


def write(db_path: os.PathLike | str, fn, *, wait_sec: float = 300.0):
    """Run fn(conn) in one transaction under the single-writer lock, waiting for other workers."""
    import random
    deadline = time.monotonic() + wait_sec
    while True:
        try:
            lock = WriterLock(db_path).acquire()
            break
        except WriterLockError:
            if time.monotonic() > deadline:
                raise
            time.sleep(random.uniform(0.2, 0.8))
    try:
        conn = connect(db_path)
        try:
            with conn:
                return fn(conn)
        finally:
            conn.close()
    finally:
        lock.release()


def init_db(db_path: os.PathLike | str) -> Path:
    """Create (if needed) and migrate the manifest DB under the writer lock."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with WriterLock(db_path):
        conn = connect(db_path)
        try:
            applied = migrate(conn, DEFAULT_MIGRATIONS_DIR)
        finally:
            conn.close()
    if applied:
        print(f"applied migrations: {applied}")
    else:
        print("schema up to date")
    print(f"manifest ready: {db_path}")
    return db_path


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[1] == "init":
        if len(argv) != 3:
            print("usage: python -m src.archive.db init <dbpath>", file=sys.stderr)
            return 2
        init_db(argv[2])
        return 0
    print("usage: python -m src.archive.db init <dbpath>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
