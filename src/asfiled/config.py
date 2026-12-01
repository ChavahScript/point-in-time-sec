"""Settings from environment variables (SPEC 3.2) and the error type of the command line."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict

ROOT = Path(__file__).resolve().parents[2]
"""The project folder: sql/, reference/, manifest/ and reports/ are below it."""

EXIT_OK = 0
EXIT_CHECK = 1
EXIT_USAGE = 2
EXIT_NETWORK = 3

DEFAULT_DSN = "host=/tmp port=5433 dbname=asfiled user=asfiled"
DEFAULT_TEST_DSN = "host=/tmp port=5433 dbname=asfiled_test user=asfiled"


class AsFiledError(Exception):
    """An expected failure. The command line prints it and exits with `code`."""

    def __init__(self, message: str, code: int = EXIT_CHECK) -> None:
        super().__init__(message)
        self.code = code


class UsageError(AsFiledError):
    """Bad usage or configuration (exit code 2)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, EXIT_USAGE)


class NetworkRefused(AsFiledError):
    """A request was refused, by a limit of this program or by the server (exit code 3)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, EXIT_NETWORK)


@dataclass(frozen=True)
class Config:
    """The four variables of SPEC 3.2. The contact is never shown in a repr."""

    dsn: str
    test_dsn: str
    data_dir: Path
    user_agent: str = field(repr=False, default="")

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def api_dir(self) -> Path:
        return self.data_dir / "api"

    @property
    def golden_dir(self) -> Path:
        return self.data_dir / "golden"


def load_config() -> Config:
    """Read the environment. Everything but the contact has a default (EN-3)."""
    data_dir = Path(os.environ.get("ASFILED_DATA_DIR") or "data")
    if not data_dir.is_absolute():
        data_dir = ROOT / data_dir
    return Config(
        dsn=os.environ.get("ASFILED_DSN") or DEFAULT_DSN,
        test_dsn=os.environ.get("ASFILED_TEST_DSN") or DEFAULT_TEST_DSN,
        data_dir=data_dir,
        user_agent=os.environ.get("SEC_USER_AGENT", "").strip(),
    )


def require_user_agent(config: Config) -> str:
    """EN-1: fail before the first request when the contact is missing or is the example."""
    agent = config.user_agent
    if not agent or "example" in agent.lower():
        raise UsageError(
            "SEC_USER_AGENT is not set or still holds the example value. Copy .env.example to "
            ".env, put your name and contact into SEC_USER_AGENT, and run: "
            "uv run --env-file .env asfiled ..."
        )
    if any(ord(char) < 32 or ord(char) > 126 for char in agent):
        raise UsageError("SEC_USER_AGENT must hold printable ASCII only. Edit it in .env.")
    return agent


def database_name(dsn: str) -> str:
    """The database a DSN names, or an empty string."""
    return str(conninfo_to_dict(dsn).get("dbname") or "")


def require_test_dsn(dsn: str) -> str:
    """EN-2: a test database is one whose name ends in _test."""
    name = database_name(dsn)
    if not name.endswith("_test"):
        raise UsageError(
            f"ASFILED_TEST_DSN names the database '{name}'. Tests run only on a database whose "
            "name ends in _test (EN-2)."
        )
    return dsn
