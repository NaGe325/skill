"""DataSource abstract base + Protocol.

Defines the contract every backend must satisfy. Business code (analyzer,
reporter, SKILL workflow) should only depend on this interface, never on
concrete backends.

Common responsibilities lifted here:
    - SQL template loading from {skill_root}/sql/{dialect}/{name}.sql
    - ${var} placeholder substitution via string.Template
    - Missing-placeholder detection (catch bugs before sending to DB)
    - Uniform DataSourceError so business code catches one exception type
"""
from __future__ import annotations

import re
from pathlib import Path
from string import Template
from typing import Any, Protocol, runtime_checkable

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
SQL_DIR = SKILL_ROOT / "sql"


class DataSourceError(Exception):
    """Base exception. Business code catches this, never the underlying SDK."""


class CredentialsMissingError(DataSourceError):
    """Raised when env vars / KMS / STS source can't satisfy auth."""


class TemplateNotFoundError(DataSourceError):
    """Raised when sql/{dialect}/{name}.sql doesn't exist."""


class UnboundPlaceholderError(DataSourceError):
    """Raised when ${var} placeholders remain after substitution."""


class _SafeTemplate(Template):
    """Allow $-signs in SQL bodies without choking."""
    idpattern = r"[a-zA-Z_][a-zA-Z0-9_]*"


# ---------------------------------------------------------------------------
# Protocol — what business code depends on
# ---------------------------------------------------------------------------

@runtime_checkable
class DataSource(Protocol):
    dialect: str  # e.g. "odps", "holo", "adb", "csv"

    def execute(self, sql: str) -> list[dict[str, Any]]:
        """Run rendered SQL and return rows as list[dict]."""

    def health_check(self) -> bool:
        """Verify connectivity / credentials without running real queries."""

    def render_template(self, name: str, **params: Any) -> str:
        """Render a SQL template by name without executing."""

    def run_template(self, name: str, **params: Any) -> list[dict[str, Any]]:
        """Render then execute."""


# ---------------------------------------------------------------------------
# Abstract base — shared template + render logic
# ---------------------------------------------------------------------------

class BaseDataSource:
    """Inherit + implement `execute` and `health_check`. Template logic is shared."""

    dialect: str = ""  # subclass overrides

    def load_template(self, name: str) -> str:
        path = SQL_DIR / self.dialect / f"{name}.sql"
        if not path.exists():
            available = sorted(p.stem for p in (SQL_DIR / self.dialect).glob("*.sql"))
            raise TemplateNotFoundError(
                f"Template '{name}' not found at {path}. "
                f"Available {self.dialect} templates: {available}"
            )
        return path.read_text(encoding="utf-8")

    @staticmethod
    def render_sql(sql: str, params: dict[str, Any]) -> str:
        rendered = _SafeTemplate(sql).safe_substitute(
            {k: str(v) for k, v in params.items()}
        )
        missing = sorted(set(re.findall(r"\$\{([a-zA-Z_][a-zA-Z0-9_]*)\}", rendered)))
        if missing:
            raise UnboundPlaceholderError(
                f"Unbound SQL placeholders: {missing}. "
                f"Pass them via run_template(..., {missing[0]}=...) or --param."
            )
        return rendered

    def render_template(self, name: str, **params: Any) -> str:
        return self.render_sql(self.load_template(name), params)

    def run_template(self, name: str, **params: Any) -> list[dict[str, Any]]:
        return self.execute(self.render_template(name, **params))

    # Subclasses MUST implement these two:
    def execute(self, sql: str) -> list[dict[str, Any]]:
        raise NotImplementedError

    def health_check(self) -> bool:
        raise NotImplementedError
