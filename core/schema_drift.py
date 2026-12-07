"""Declared-schema drift detection, collapse and one-shot rebuild (spec 049).

Pure functions — every function takes an open ``sqlite3.Connection`` and never
opens one itself, so ``core/`` stays on the JobStorage path (spec 037 FR-005)
and the declared schema keeps a single source of truth: ``core.storage.SCHEMA``
plus the migrations ``_init_db`` applies, captured by introspecting a *fresh*
``JobStorage`` (see ``scripts/schema_drift_audit.py`` and the guard in
``core/storage``).

Row access is positional (tuples) so this module does not need ``sqlite3``.
"""
from __future__ import annotations

import re

__all__ = [
    "SchemaDriftError",
    "ALLOWLIST",
    "derive_declared",
    "diff_live_schema",
    "collapse_same_status",
    "rebuild_drifted_tables",
    "non_id_checksum",
    "has_jobs",
]


class SchemaDriftError(Exception):
    """A schema rebuild cannot proceed safely (NULL census / verification)."""


def has_jobs(conn) -> bool:
    """True when the ``jobs`` table exists and has at least one row (M1 guard)."""
    try:
        return bool(conn.execute("SELECT 1 FROM jobs LIMIT 1").fetchone())
    except Exception:
        return False


# cto C3 / evals V3 — the three legacy `jobs` columns were moved to `companies`
# (Phase 4) and are dropped from fresh DBs by Phase 5 on SQLite ≥ 3.35. Prod still
# carries them; allowlist now, drop later.
ALLOWLIST: dict[str, frozenset[str]] = {
    "jobs": frozenset({"company_country", "company_size", "industry_sector"}),
}

# Structural drifts that force a table rebuild.
_REBUILD_KINDS = frozenset({"column_type", "column_pk", "column_notnull"})

# Rebuild order: tables whose FKs point at other rebuilt tables go last.
_REBUILD_ORDER = ("search_profiles", "company_status_history", "contacts",
                  "status_history", "interactions")

_CREATE_TABLE_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z_][A-Za-z0-9_]*)",
    re.IGNORECASE,
)


def _tables(conn) -> set[str]:
    return {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()}


def _columns(conn, table) -> dict[str, dict]:
    out = {}
    for r in conn.execute(f'PRAGMA table_info("{table}")').fetchall():
        # (cid, name, type, notnull, dflt_value, pk)
        out[r[1]] = {"type": r[2], "notnull": r[3], "pk": r[5]}
    return out


def _indexes(conn, table) -> dict[str, dict]:
    out = {}
    for r in conn.execute(f'PRAGMA index_list("{table}")').fetchall():
        # (seq, name, unique, origin, partial)
        iname, unique = r[1], r[2]
        cols = [c[2] for c in conn.execute(f'PRAGMA index_info("{iname}")').fetchall()]
        out[iname] = {"unique": unique, "columns": cols}
    return out


def derive_declared(conn) -> dict:
    """Introspect a fresh ``_init_db`` connection into the declared-schema map."""
    declared: dict = {}
    for (name, sql) in conn.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall():
        index_sql = {
            r[0]: r[1]
            for r in conn.execute(
                "SELECT name, sql FROM sqlite_master WHERE type='index' AND tbl_name=? AND sql IS NOT NULL",
                (name,),
            ).fetchall()
        }
        declared[name] = {
            "sql": sql,
            "columns": _columns(conn, name),
            "indexes": _indexes(conn, name),
            "index_sql": index_sql,
        }
    return declared


def diff_live_schema(conn, declared: dict) -> list[dict]:
    """Compare the live schema against ``declared``; return drift entries."""
    drift: list[dict] = []
    live_tables = _tables(conn)
    declared_tables = set(declared)

    for t in sorted(declared_tables - live_tables):
        drift.append({"table": t, "kind": "missing_table"})
    for t in sorted(live_tables - declared_tables):
        drift.append({"table": t, "kind": "extra_table"})

    for t in sorted(declared_tables & live_tables):
        dcols = declared[t]["columns"]
        lcols = _columns(conn, t)
        allow = ALLOWLIST.get(t, frozenset())
        for c in sorted(dcols):
            d = dcols[c]
            if c not in lcols:
                drift.append({"table": t, "kind": "missing_column", "column": c})
                continue
            l = lcols[c]
            if l["type"] != d["type"]:
                drift.append({"table": t, "kind": "column_type", "column": c})
            if l["notnull"] != d["notnull"]:
                drift.append({"table": t, "kind": "column_notnull", "column": c})
            if l["pk"] != d["pk"]:
                drift.append({"table": t, "kind": "column_pk", "column": c})
        for c in sorted(lcols):
            if c not in dcols and c not in allow:
                drift.append({"table": t, "kind": "extra_column", "column": c})
        didx = declared[t]["indexes"]
        lidx = _indexes(conn, t)
        for iname in sorted(didx):
            if iname not in lidx:
                drift.append({"table": t, "kind": "missing_index", "index": iname})
            elif didx[iname] != lidx[iname]:
                drift.append({"table": t, "kind": "index_mismatch", "index": iname})
    return drift


def collapse_same_status(rows) -> list:
    """Keep the first row of each same-status run *per job*, given rows in ``rowid`` order.

    Rows from different jobs are interleaved (the backfill wrote them in batches),
    so the "previous status" is tracked per ``job_id``, not globally.
    """
    kept: list = []
    prev_status: dict[str, str] = {}
    for r in rows:
        job = r["job_id"]
        status = r["status"]
        if prev_status.get(job) != status:
            kept.append(r)
            prev_status[job] = status
    return kept


def non_id_checksum(conn, table: str, columns: list[str]) -> str:
    """Hex SHA-256 over the non-``id`` columns, ordered by ``rowid`` (verification, C6)."""
    import hashlib
    non_id = [c for c in columns if c != "id"]
    if not non_id:
        return hashlib.sha256(b"").hexdigest()
    sel = ", ".join(f'"{c}"' for c in non_id)
    h = hashlib.sha256()
    for r in conn.execute(f'SELECT {sel} FROM "{table}" ORDER BY rowid').fetchall():
        for v in r:
            h.update(repr(v).encode())
    return h.hexdigest()


def _recreate_sql(sql: str, new_name: str) -> str:
    m = _CREATE_TABLE_RE.match(sql)
    if not m:
        raise SchemaDriftError(f"cannot parse CREATE TABLE sql: {sql[:80]!r}")
    return sql[: m.start(1)] + new_name + sql[m.end(1):]


def _read_rows(conn, table, columns):
    sel = ", ".join(f'"{c}"' for c in columns)
    return [tuple(r) for r in conn.execute(f'SELECT {sel} FROM "{table}" ORDER BY rowid').fetchall()]


def _expected_rows(before_rows, columns, *, collapse, default_user_id):
    rows = list(before_rows)
    if collapse:
        recs = [{c: r[i] for i, c in enumerate(columns)} for r in rows]
        recs = collapse_same_status(recs)
        rows = [tuple(rec[c] for c in columns) for rec in recs]
    if "user_id" in columns:
        ui = columns.index("user_id")
        rows = [
            tuple((default_user_id if r[i] is None else r[i]) if i == ui else r[i]
                  for i in range(len(columns)))
            for r in rows
        ]
    return rows


def _null_census(conn, tables, declared) -> list[dict]:
    """Rows with NULL in a non-user_id NOT NULL declared column (needs a PO decision)."""
    problems = []
    for t in sorted(tables):
        for c, info in declared[t]["columns"].items():
            if c in ("id", "user_id") or not info["notnull"]:
                continue
            n = conn.execute(f'SELECT COUNT(*) FROM "{t}" WHERE "{c}" IS NULL').fetchone()[0]
            if n:
                problems.append({"table": t, "column": c, "null_count": n})
    return problems


def _rebuild_table(conn, table: str, d: dict, *, default_user_id: str, collapse: bool):
    new = f"{table}_new"
    conn.execute(_recreate_sql(d["sql"], new))
    columns = list(d["columns"].keys())

    if collapse:
        # status_history: collapse same-status runs, reassign ids 1..N in rowid order.
        rows = _read_rows(conn, table, ["user_id", "job_id", "status", "changed_at"])
        recs = [dict(zip(["user_id", "job_id", "status", "changed_at"], r)) for r in rows]
        kept = collapse_same_status(recs)
        for i, rec in enumerate(kept, 1):
            conn.execute(
                f'INSERT INTO "{new}" (id, user_id, job_id, status, changed_at) VALUES (?,?,?,?,?)',
                (i, rec["user_id"] or default_user_id, rec["job_id"], rec["status"], rec["changed_at"]),
            )
    else:
        target = ", ".join(f'"{c}"' for c in columns)
        parts: list[str] = []
        params: list = []
        for c in columns:
            if c == "user_id":
                parts.append("COALESCE(\"user_id\", ?)")
                params.append(default_user_id)
            else:
                parts.append(f'"{c}"')
        conn.execute(f'INSERT INTO "{new}" ({target}) SELECT {", ".join(parts)} FROM "{table}"', params)

    conn.execute(f'DROP TABLE "{table}"')
    conn.execute(f'ALTER TABLE "{new}" RENAME TO "{table}"')
    for isql in d["index_sql"].values():
        conn.execute(isql)


def rebuild_drifted_tables(conn, declared: dict, *, default_user_id: str,
                           collapse: bool = True) -> dict:
    """Rebuild every drifted table (one transaction, managed by the caller).

    Raises :class:`SchemaDriftError` on a NULL-census stop or a verification
    mismatch, so the caller's transaction rolls back. Returns a per-table
    ``{before, after, verified}`` report.
    """
    drift = diff_live_schema(conn, declared)
    structural = {d["table"] for d in drift if d["kind"] in _REBUILD_KINDS}

    problems = _null_census(conn, structural, declared)
    if problems:
        raise SchemaDriftError(
            f"NULL census needs a PO decision (not silently dropped): {problems!r}"
        )

    report: dict = {}
    ordered = [t for t in _REBUILD_ORDER if t in structural]
    ordered += sorted(structural - set(_REBUILD_ORDER))

    for table in ordered:
        columns = list(declared[table]["columns"].keys())
        non_id = [c for c in columns if c != "id"]
        before_rows = _read_rows(conn, table, non_id)
        before = len(before_rows)
        expected = _expected_rows(
            before_rows, non_id, collapse=collapse and table == "status_history",
            default_user_id=default_user_id,
        )

        _rebuild_table(
            conn, table, declared[table], default_user_id=default_user_id,
            collapse=collapse and table == "status_history",
        )

        after_rows = _read_rows(conn, table, non_id)
        verified = list(after_rows) == list(expected)
        report[table] = {"before": before, "after": len(after_rows), "verified": verified}
        if not verified:
            raise SchemaDriftError(
                f"verification mismatch for {table}: "
                f"before={before} after={len(after_rows)} expected={len(expected)}"
            )

    remaining = [d for d in diff_live_schema(conn, declared) if d["table"] in structural]
    if remaining:
        raise SchemaDriftError(f"drift remains after rebuild: {remaining!r}")

    return report
