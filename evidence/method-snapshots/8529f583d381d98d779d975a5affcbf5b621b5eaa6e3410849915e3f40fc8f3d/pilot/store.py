"""Bounded local run ledger with immutable admission and revisioned cancellation."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
import uuid

from .contract import canonical, digest, now, request


class Conflict(ValueError):
    pass


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS runs(
                    id TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL,
                    payload TEXT NOT NULL, payload_sha TEXT NOT NULL,
                    status TEXT NOT NULL, revision INTEGER NOT NULL,
                    created TEXT NOT NULL, updated TEXT NOT NULL,
                    cancelled INTEGER NOT NULL DEFAULT 0,
                    report_sha TEXT, error TEXT);
                CREATE TABLE IF NOT EXISTS history(
                    run_id TEXT NOT NULL REFERENCES runs(id), revision INTEGER NOT NULL,
                    at TEXT NOT NULL, status TEXT NOT NULL, detail TEXT NOT NULL,
                    PRIMARY KEY(run_id, revision));
            """)

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def transaction(self):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def row(self, db, run_id):
        found = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if not found:
            raise KeyError("Unknown run")
        return dict(found)

    def append(self, db, row, status, detail, **fields):
        version, timestamp = row["revision"] + 1, now()
        values = {"status": status, "revision": version, "updated": timestamp, **fields}
        db.execute(
            "UPDATE runs SET " + ",".join(f"{key}=?" for key in values) + " WHERE id=?",
            (*values.values(), row["id"]),
        )
        db.execute(
            "INSERT INTO history VALUES(?,?,?,?,?)",
            (row["id"], version, timestamp, status, detail),
        )

    def submit(self, key, options, method, source):
        if (
            not isinstance(key, str)
            or not 8 <= len(key) <= 64
            or any(
                c
                not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
                for c in key
            )
        ):
            raise ValueError("Use an 8–64 character ASCII request key")
        payload = {
            "request": request(options),
            "implementation": method,
            "source_sha256": source,
        }
        encoded = canonical(payload).decode()
        content_sha = digest(encoded.encode())
        with self.transaction() as db:
            existing = db.execute(
                "SELECT * FROM runs WHERE request_key=?", (key,)
            ).fetchone()
            if existing:
                if existing["payload_sha"] != content_sha:
                    raise Conflict("Request key already binds different inputs")
                return dict(existing), False
            if db.execute("SELECT count(*) FROM runs").fetchone()[0] >= 24:
                raise Conflict("Local history is full; use a new named runtime")
            if (
                db.execute(
                    "SELECT count(*) FROM runs WHERE status IN ('queued','running','cancelling')"
                ).fetchone()[0]
                >= 2
            ):
                raise Conflict("Two-run admission limit reached")
            run_id, timestamp = str(uuid.uuid4()), now()
            db.execute(
                "INSERT INTO runs(id,request_key,payload,payload_sha,status,revision,created,updated) VALUES(?,?,?,?,?,?,?,?)",
                (run_id, key, encoded, content_sha, "queued", 1, timestamp, timestamp),
            )
            db.execute(
                "INSERT INTO history VALUES(?,?,?,?,?)",
                (
                    run_id,
                    1,
                    timestamp,
                    "queued",
                    "Source, method and requested navigation case frozen",
                ),
            )
            return self.row(db, run_id), True

    def get(self, run_id):
        with self.connect() as db:
            row = self.row(db, run_id)
            row["history"] = [
                dict(item)
                for item in db.execute(
                    "SELECT * FROM history WHERE run_id=? ORDER BY revision", (run_id,)
                )
            ]
            return row

    def list(self):
        with self.connect() as db:
            return [
                dict(row)
                for row in db.execute("SELECT * FROM runs ORDER BY created DESC")
            ]

    def claim(self):
        with self.transaction() as db:
            row = db.execute(
                "SELECT * FROM runs WHERE status='queued' ORDER BY created LIMIT 1"
            ).fetchone()
            if not row:
                return None
            self.append(db, dict(row), "running", "Owned ROS execution started")
            return self.row(db, row["id"])

    def cancel(self, run_id, version):
        if type(version) is not int:
            raise ValueError("Expected an integer revision")
        with self.transaction() as db:
            row = self.row(db, run_id)
            if row["revision"] != version or row["status"] not in ("queued", "running"):
                raise Conflict("Run changed or is not cancellable")
            self.append(
                db,
                row,
                "cancelled" if row["status"] == "queued" else "cancelling",
                "Cancellation requested",
                cancelled=1,
            )
            return self.row(db, run_id)

    def finish(self, run_id, report_sha=None, error=None, outcome=None):
        with self.transaction() as db:
            row = self.row(db, run_id)
            if row["status"] not in ("running", "cancelling"):
                raise Conflict("Only the active worker may publish a result")
            # A terminal ROS report can describe success, failure or cancellation.
            # A later UI cancellation is never relabeled as a successful execution.
            status = (
                "completed"
                if report_sha and not error
                else "interrupted"
                if row["cancelled"]
                else "failed"
            )
            if row["cancelled"] and outcome not in (
                "cancelled",
                "interrupted",
                "timed_out",
            ):
                status, report_sha = "cancelled", None
                error = "Cancellation won local publication; no success report exposed"
            self.append(
                db,
                row,
                status,
                "Verified terminal evidence published"
                if status == "completed"
                else "No verified terminal report published",
                report_sha=report_sha if status == "completed" else None,
                error=error,
            )

    def recover(self):
        with self.transaction() as db:
            for row in db.execute(
                "SELECT * FROM runs WHERE status IN ('running','cancelling')"
            ).fetchall():
                self.append(
                    db,
                    dict(row),
                    "interrupted",
                    "Previous controller ended without publishing; retained stage is not a verified result",
                    report_sha=None,
                )
