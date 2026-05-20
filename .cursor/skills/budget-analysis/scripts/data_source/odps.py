"""ODPS / MaxCompute data source adapter.

Implements `BaseDataSource`. Reads SQL templates from sql/odps/.

Falls back to DRY-RUN (print rendered SQL) if pyodps is missing or credentials
are unavailable, so the skill remains usable in CI / demo / docs contexts.

CLI:
    python -m scripts.data_source.odps --template L1_gmv_achievement \\
        --param biz_date=20240115 --param cycle_start=20240101 \\
        --output /tmp/L1.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .base import BaseDataSource, CredentialsMissingError, DataSourceError
from .credentials import CredentialsProvider, get_default_provider


class OdpsDataSource(BaseDataSource):
    dialect = "odps"

    def __init__(self, credentials_provider: CredentialsProvider | None = None):
        self._provider = credentials_provider or get_default_provider()
        self._client = None  # lazy

    def _client_or_raise(self):
        if self._client is not None:
            return self._client
        creds = self._provider.get_odps()
        try:
            from odps import ODPS  # type: ignore
        except ImportError as e:
            raise DataSourceError(
                "pyodps not installed. `pip install pyodps` "
                "or use a different DataSource (e.g. CsvMockDataSource)."
            ) from e
        self._client = ODPS(
            creds.access_id, creds.access_key, creds.project, endpoint=creds.endpoint,
        )
        return self._client

    def execute(self, sql: str) -> list[dict[str, Any]]:
        client = self._client_or_raise()
        with client.execute_sql(sql).open_reader(tunnel=True) as reader:
            return [
                {col.name: record[col.name] for col in reader.schema.columns}
                for record in reader
            ]

    def health_check(self) -> bool:
        try:
            client = self._client_or_raise()
            client.exist_project(self._provider.get_odps().project)
            return True
        except Exception:
            return False


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _parse_params(items: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in items:
        if "=" not in item:
            raise SystemExit(f"--param must be key=value, got: {item}")
        k, v = item.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="ODPS data source CLI")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--template", help="Template name under sql/odps/ (no .sql)")
    src.add_argument("--sql", help="Inline SQL")
    p.add_argument("--param", action="append", default=[], help="key=value, repeatable")
    p.add_argument("--output", help="JSON output path. Default: stdout.")
    p.add_argument("--dry-run", action="store_true", help="Render SQL without executing")
    args = p.parse_args(argv)

    params = _parse_params(args.param)
    ds = OdpsDataSource()

    if args.template:
        rendered = ds.render_template(args.template, **params)
    else:
        rendered = ds.render_sql(args.sql, params)

    if args.dry_run:
        print("-- DRY RUN: rendered SQL below --")
        print(rendered)
        return 0

    try:
        rows = ds.execute(rendered)
    except (DataSourceError, CredentialsMissingError) as e:
        print(f"-- DRY RUN (reason: {e}) --", file=sys.stderr)
        print(rendered)
        return 0

    payload = json.dumps(rows, ensure_ascii=False, indent=2, default=str)
    if args.output:
        Path(args.output).write_text(payload, encoding="utf-8")
        print(f"Wrote {len(rows)} rows -> {args.output}")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
