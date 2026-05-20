"""CSV-backed mock data source for offline tests / demos / CI.

Looks up fixture files at fixtures/{dialect}/{template_name}.json.
This lets unit tests inject deterministic data without ODPS access.

Usage:
    from scripts.data_source import get_data_source
    ds = get_data_source("csv", fixtures_dir="/path/to/fixtures")
    rows = ds.run_template("L1_gmv_achievement")  # reads L1_gmv_achievement.json
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .base import BaseDataSource, DataSourceError


class CsvMockDataSource(BaseDataSource):
    """Returns pre-canned JSON fixtures instead of querying a real DB.

    Why JSON not CSV? Because business code expects list[dict] with mixed
    types (numbers, strings, nulls), and CSV loses type info.
    """

    dialect = "odps"  # claim same dialect so SQL templates resolve

    def __init__(self, fixtures_dir: str | Path):
        self.fixtures_dir = Path(fixtures_dir)
        if not self.fixtures_dir.exists():
            raise DataSourceError(f"Fixtures dir does not exist: {fixtures_dir}")

    def execute(self, sql: str) -> list[dict[str, Any]]:
        raise DataSourceError(
            "CsvMockDataSource.execute(sql) is not supported. "
            "Use run_template(name) instead, which loads fixtures/{name}.json."
        )

    def run_template(self, name: str, **params: Any) -> list[dict[str, Any]]:
        # Validate the template renders cleanly (catch placeholder typos in tests)
        self.render_template(name, **params)

        fixture = self.fixtures_dir / f"{name}.json"
        if not fixture.exists():
            raise DataSourceError(
                f"No fixture for template '{name}' at {fixture}. "
                f"Drop a JSON file there with the expected rows."
            )
        return json.loads(fixture.read_text(encoding="utf-8"))

    def health_check(self) -> bool:
        return self.fixtures_dir.exists()
