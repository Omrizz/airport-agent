"""DuckDB access over the committed parquet snapshot (../snapshot/*.parquet).

The TypeScript app builds a DuckDB file from the snapshot; here the four tables are loaded into an
in-memory database on first use (about a second), so nothing is written to disk.
All SQL that takes user input uses bound parameters (`?`), never string formatting.
"""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass, fields
from functools import lru_cache
from pathlib import Path
from typing import Any

import duckdb

SNAPSHOT_DIR = Path(os.environ.get("AIRPORT_SNAPSHOT_DIR", Path(__file__).resolve().parents[3] / "snapshot"))
TABLES = ("airports_ref", "airport_metrics", "otp", "t100")

_lock = threading.Lock()
_con: duckdb.DuckDBPyConnection | None = None


def connection() -> duckdb.DuckDBPyConnection:
    """One shared in-memory database; each query runs on its own cursor, so tools can run in parallel threads."""
    global _con
    with _lock:
        if _con is None:
            missing = [t for t in TABLES if not (SNAPSHOT_DIR / f"{t}.parquet").exists()]
            if missing:
                raise FileNotFoundError(f"Snapshot files missing in {SNAPSHOT_DIR}: {', '.join(missing)}")
            con = duckdb.connect(":memory:")
            for t in TABLES:
                path = (SNAPSHOT_DIR / f"{t}.parquet").as_posix()
                con.execute(f"CREATE TABLE {t} AS SELECT * FROM read_parquet('{path}')")
            _con = con
        return _con


def query(sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
    """Run SQL and return rows as dicts."""
    cur = connection().cursor()
    try:
        cur.execute(sql, params or [])
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        cur.close()


@dataclass(frozen=True)
class AirportMetrics:
    """One row of airport_metrics. Every metric is nullable: missing data must never become a fake 0."""
    iata: str
    name: str | None = None
    city: str | None = None
    state: str | None = None
    ltm_pax: float | None = None
    months_covered: float | None = None
    load_factor: float | None = None
    peak_month_load_factor: float | None = None
    pax_growth_yoy: float | None = None
    seat_growth_yoy: float | None = None
    p90_taxi_out_min: float | None = None
    pct_dep_delayed_15: float | None = None
    nas_delay_share: float | None = None
    otp_coverage: float | None = None
    otp_months: float | None = None
    taf_enpl_2025: float | None = None
    taf_enpl_2035: float | None = None


_TEXT = {"iata", "name", "city", "state"}


@lru_cache(maxsize=1)
def all_metrics() -> tuple[AirportMetrics, ...]:
    names = [f.name for f in fields(AirportMetrics)]
    rows = query(f"SELECT {', '.join(names)} FROM airport_metrics")
    return tuple(
        AirportMetrics(**{k: (r[k] if k in _TEXT or r[k] is None else float(r[k])) for k in names}) for r in rows
    )


def fmt_idx(idx: int) -> str:
    """Month index (year*12 + month-1) -> 'YYYY-MM'."""
    return f"{idx // 12}-{idx % 12 + 1:02d}"


@lru_cache(maxsize=1)
def latest_idx() -> int:
    return int(query("SELECT max(YEAR*12+MONTH-1) AS l FROM t100")[0]["l"])


def ltm_predicate(back: int = 0, col: str = "YEAR*12+MONTH-1") -> str:
    """SQL predicate for the last 12 months (or the 12 before when back=12). Only integers are inlined."""
    latest = latest_idx()
    return f"({col}) > {latest - 12 - back} AND ({col}) <= {latest - back}"


PASSENGER_CLASSES = ("F", "L")  # scheduled / non-scheduled passenger (and combination)
CARGO_CLASSES = ("G", "P")  # scheduled / non-scheduled all-cargo


@lru_cache(maxsize=1)
def data_as_of() -> dict[str, Any]:
    latest = latest_idx()
    otp = query("SELECT DISTINCT Year AS y, Month AS m FROM otp ORDER BY 1, 2")
    return {
        "t100_through": fmt_idx(latest),
        "t100_ltm_window": f"{fmt_idx(latest - 11)} to {fmt_idx(latest)}",
        "otp_months": [f"{o['y']}-{o['m']:02d}" for o in otp],
        "taf_edition": "FAA Terminal Area Forecast, 2025 edition (scenario 1, FY2025-2055)",
        "faa_enplanements": "FAA CY2025 commercial service enplanements (cross-check only)",
    }
