"""data_source · pluggable data backend layer.

Business code (analyzer, reporter, SKILL workflow) imports from here only:

    from scripts.data_source import get_data_source, DataSource

    ds = get_data_source("odps")
    rows = ds.run_template("L1_gmv_achievement",
                           biz_date="20240115",
                           cycle_start="20240101")

Switching to Hologres / ADB / Mock is one keyword change:

    ds = get_data_source("csv", fixtures_dir="./tests/fixtures")

Adding a new backend:
    1. Subclass BaseDataSource in a new file (e.g. holo.py)
    2. Set `dialect = "holo"` and implement execute() + health_check()
    3. Register in get_data_source() below
    4. Drop SQL templates under sql/holo/
"""
from __future__ import annotations

from typing import Any

from .base import (
    BaseDataSource,
    CredentialsMissingError,
    DataSource,
    DataSourceError,
    TemplateNotFoundError,
    UnboundPlaceholderError,
)
from .credentials import (
    CredentialsProvider,
    EnvCredentialsProvider,
    OdpsCredentials,
    get_default_provider,
    set_default_provider,
)
from .csv_mock import CsvMockDataSource
from .odps import OdpsDataSource

__all__ = [
    "BaseDataSource",
    "CredentialsMissingError",
    "CredentialsProvider",
    "CsvMockDataSource",
    "DataSource",
    "DataSourceError",
    "EnvCredentialsProvider",
    "OdpsCredentials",
    "OdpsDataSource",
    "TemplateNotFoundError",
    "UnboundPlaceholderError",
    "get_data_source",
    "get_default_provider",
    "set_default_provider",
]


def get_data_source(name: str, **kwargs: Any) -> BaseDataSource:
    """Factory. Business code uses this; never instantiate adapters directly.

    Args:
        name: "odps" | "csv" (future: "holo" | "adb")
        **kwargs: forwarded to the adapter's __init__

    Returns:
        A BaseDataSource that satisfies the DataSource Protocol.
    """
    name = name.lower()
    if name == "odps":
        return OdpsDataSource(**kwargs)
    if name in ("csv", "mock", "csv_mock"):
        return CsvMockDataSource(**kwargs)
    raise ValueError(
        f"Unknown data source: {name!r}. "
        f"Supported: 'odps', 'csv'. "
        f"To add a new one, see scripts/data_source/__init__.py docstring."
    )
