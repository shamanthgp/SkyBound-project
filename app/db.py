"""Database layer supporting PostgreSQL (with connection pooling) and SQLite fallback."""

from __future__ import annotations

import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from app.config import settings

try:
    import psycopg2
    import psycopg2.extras
    from psycopg2.pool import ThreadedConnectionPool

    PSYCOPG2_AVAILABLE = True
except ImportError:
    PSYCOPG2_AVAILABLE = False
    ThreadedConnectionPool = None  # type: ignore[assignment,misc]

PARAM = "%s" if settings.IS_POSTGRES else "?"

_pool_lock = threading.Lock()
_pg_pool: Any = None
_db_ready = False


def _get_pg_pool() -> Any:
    global _pg_pool
    if not PSYCOPG2_AVAILABLE:
        raise RuntimeError(
            "DATABASE_URL is configured for PostgreSQL, but psycopg2-binary is not installed."
        )
    with _pool_lock:
        if _pg_pool is None:
            _pg_pool = ThreadedConnectionPool(
                minconn=1,
                maxconn=10,
                dsn=settings.DATABASE_URL,
                connect_timeout=10,
            )
        return _pg_pool


def close_pool() -> None:
    global _pg_pool
    with _pool_lock:
        if _pg_pool is not None:
            _pg_pool.closeall()
            _pg_pool = None


@contextmanager
def get_conn() -> Iterator[Any]:
    if settings.IS_POSTGRES:
        pool = _get_pg_pool()
        conn = pool.getconn()
        try:
            yield conn
        finally:
            pool.putconn(conn)
    else:
        db_path = Path(settings.SQLITE_PATH)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path), timeout=20.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
        finally:
            conn.close()


def _cursor(conn: Any) -> Any:
    if settings.IS_POSTGRES:
        return conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    return conn.cursor()


def is_duplicate_error(exc: Exception) -> bool:
    if isinstance(exc, sqlite3.IntegrityError):
        return True
    return PSYCOPG2_AVAILABLE and isinstance(exc, psycopg2.IntegrityError)


def init_db() -> None:
    with get_conn() as conn:
        cur = conn.cursor()
        if settings.IS_POSTGRES:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    email VARCHAR(255) UNIQUE NOT NULL,
                    password VARCHAR(255) NOT NULL,
                    created_at BIGINT NOT NULL DEFAULT 0
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS pending_users (
                    email VARCHAR(255) PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    password VARCHAR(255) NOT NULL,
                    otp VARCHAR(6) NOT NULL,
                    expires_at BIGINT NOT NULL DEFAULT 0,
                    attempts INTEGER NOT NULL DEFAULT 0
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS bookings (
                    id SERIAL PRIMARY KEY,
                    conf_code VARCHAR(50) UNIQUE NOT NULL,
                    passenger_name VARCHAR(255) NOT NULL,
                    email VARCHAR(255) NOT NULL,
                    passport VARCHAR(64) NOT NULL,
                    dob VARCHAR(32) NOT NULL,
                    flight_code VARCHAR(32) NOT NULL,
                    airline VARCHAR(100) NOT NULL,
                    price VARCHAR(50) NOT NULL,
                    price_inr INTEGER NOT NULL DEFAULT 0,
                    departure_time VARCHAR(32) NOT NULL,
                    arrival_time VARCHAR(32) NOT NULL,
                    duration VARCHAR(32) NOT NULL,
                    stops VARCHAR(32) NOT NULL,
                    origin VARCHAR(120) NOT NULL,
                    dest VARCHAR(120) NOT NULL,
                    user_email VARCHAR(255) NOT NULL,
                    dep_date VARCHAR(20) NOT NULL,
                    seat VARCHAR(10) NOT NULL,
                    flight_class VARCHAR(50) NOT NULL,
                    created_at BIGINT NOT NULL DEFAULT 0
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS price_alerts (
                    id SERIAL PRIMARY KEY,
                    email VARCHAR(255) NOT NULL,
                    origin VARCHAR(120) NOT NULL,
                    dest VARCHAR(120) NOT NULL,
                    target_price INTEGER,
                    created_at BIGINT NOT NULL DEFAULT 0
                )
            """)
        else:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL,
                    created_at INTEGER NOT NULL DEFAULT 0
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS pending_users (
                    email TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    password TEXT NOT NULL,
                    otp TEXT NOT NULL,
                    expires_at INTEGER NOT NULL DEFAULT 0,
                    attempts INTEGER NOT NULL DEFAULT 0
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS bookings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conf_code TEXT NOT NULL,
                    passenger_name TEXT NOT NULL,
                    email TEXT NOT NULL,
                    passport TEXT NOT NULL,
                    dob TEXT NOT NULL,
                    flight_code TEXT NOT NULL,
                    airline TEXT NOT NULL,
                    price TEXT NOT NULL,
                    price_inr INTEGER NOT NULL DEFAULT 0,
                    departure_time TEXT NOT NULL,
                    arrival_time TEXT NOT NULL,
                    duration TEXT NOT NULL,
                    stops TEXT NOT NULL,
                    origin TEXT NOT NULL,
                    dest TEXT NOT NULL,
                    user_email TEXT NOT NULL,
                    dep_date TEXT NOT NULL,
                    seat TEXT NOT NULL,
                    flight_class TEXT NOT NULL,
                    created_at INTEGER NOT NULL DEFAULT 0
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS price_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL,
                    origin TEXT NOT NULL,
                    dest TEXT NOT NULL,
                    target_price INTEGER,
                    created_at INTEGER NOT NULL DEFAULT 0
                )
            """)

        # Commit CREATE TABLE statements before additive migrations so a failed ALTER
        # on Postgres can never roll back table creation.
        conn.commit()

        # Backward-compatible additive migrations for existing databases
        migrations = [
            ("users", "created_at", "BIGINT NOT NULL DEFAULT 0"),
            ("pending_users", "expires_at", "BIGINT NOT NULL DEFAULT 0"),
            ("pending_users", "attempts", "INTEGER NOT NULL DEFAULT 0"),
            ("bookings", "price_inr", "INTEGER NOT NULL DEFAULT 0"),
            ("bookings", "created_at", "BIGINT NOT NULL DEFAULT 0"),
        ]
        for table, col, ddl in migrations:
            try:
                if settings.IS_POSTGRES:
                    cur.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {ddl}")
                else:
                    cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
                conn.commit()
            except Exception:
                conn.rollback()


def ensure_db() -> None:
    global _db_ready
    if not _db_ready:
        init_db()
        _db_ready = True


def execute_query(query: str, params: tuple[Any, ...] = ()) -> None:
    ensure_db()
    with get_conn() as conn:
        try:
            cur = conn.cursor()
            cur.execute(query, params)
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def fetch_one(query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    ensure_db()
    with get_conn() as conn:
        cur = _cursor(conn)
        cur.execute(query, params)
        row = cur.fetchone()
        return dict(row) if row is not None else None


def fetch_all(query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    ensure_db()
    with get_conn() as conn:
        cur = _cursor(conn)
        cur.execute(query, params)
        return [dict(r) for r in cur.fetchall()]


def ping_db() -> tuple[bool, str]:
    try:
        ensure_db()
        with get_conn() as conn:
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.fetchone()
        return True, "postgresql" if settings.IS_POSTGRES else "sqlite"
    except Exception as exc:
        return False, str(exc)


def now_ts() -> int:
    return int(time.time())
