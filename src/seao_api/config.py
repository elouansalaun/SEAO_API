"""Settings: where seao_api writes files, and how its clients talk to SEAO.

Two locations are used:

``output_dir``
    Small result files: open tenders (``open_tender*.parquet``), single
    notices (``<uuid>*.parquet``), detailed databases
    (``filtered_avis*.parquet``) and their ``log.txt``. Defaults to
    ``./seao_data`` in the **current working directory**, so results of
    quick API calls stay next to your project.

``opendata_dir``
    The open-data history database (``opendata.parquet`` and its
    ``log.txt``). It weighs several hundred MB and grows every week, so it
    defaults to the **per-user data folder** of your platform (for example
    ``~/Library/Application Support/seao_api/opendata`` on macOS,
    ``~/.local/share/seao_api/opendata`` on Linux,
    ``%LOCALAPPDATA%\\seao_api\\opendata`` on Windows). It is then shared by
    all your projects and not committed by accident.

Each location is resolved in this order (first match wins):

1. the argument passed to the function (``output_dir=...``, ``opendata_dir=...``),
2. :func:`configure` (``output_dir``, ``opendata_dir``, or ``data_dir`` for both),
3. the environment variable ``SEAO_OUTPUT_DIR`` / ``SEAO_OPENDATA_DIR``,
4. the environment variable ``SEAO_DATA_DIR`` (output files directly in it,
   the database in its ``opendata/`` sub-folder),
5. the default above.

To keep everything inside your workspace::

    import seao_api
    seao_api.configure(data_dir="./seao_data")
    # -> results in ./seao_data, database in ./seao_data/opendata

Run ``seao paths`` to see which locations are in effect and why.
"""

from __future__ import annotations

import logging
import os
import shutil
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import platformdirs

from ._version import __version__
from .exceptions import DataLocationWarning, SEAOWarning

logger = logging.getLogger(__name__)

PROJECT_URL = "https://github.com/elouansalaun/SEAO_API"

ENV_DATA_DIR = "SEAO_DATA_DIR"
ENV_OUTPUT_DIR = "SEAO_OUTPUT_DIR"
ENV_OPENDATA_DIR = "SEAO_OPENDATA_DIR"
ENV_USER_AGENT = "SEAO_USER_AGENT"
ENV_REQUESTS_PER_SECOND = "SEAO_REQUESTS_PER_SECOND"

DEFAULT_OUTPUT_DIRNAME = "seao_data"
OPENDATA_SUBDIR = "opendata"
OPENDATA_DB_NAME = "opendata.parquet"
LOG_NAME = "log.txt"

#: Default request rate shared by every client of the process. SEAO answers
#: HTTP 429 when called too fast and publishes no limit; 2 requests/s has
#: proven safe.
DEFAULT_REQUESTS_PER_SECOND = 2.0
#: Above this rate, :func:`configure` warns: you are likely to be throttled
#: or blocked, and you put load on a public service.
POLITE_REQUESTS_PER_SECOND = 5.0
DEFAULT_TIMEOUT = 30.0
#: Free space under which building the open-data database warns.
MIN_FREE_BYTES_OPENDATA = 2 * 1024**3

Source = Literal["argument", "configure", "env", "default"]

_UNSET: Any = object()


@dataclass
class _Settings:
    output_dir: Path | None = None
    opendata_dir: Path | None = None
    requests_per_second: float | None = None
    user_agent: str | None = None
    timeout: float | None = None


_settings = _Settings()


@dataclass(frozen=True)
class ResolvedDir:
    """A resolved location and where the value came from."""

    path: Path
    source: Source
    detail: str = ""

    def __str__(self) -> str:
        return str(self.path)


# ------------------------------------------------------------------ configure


def configure(
    *,
    data_dir: str | os.PathLike[str] | None = _UNSET,
    output_dir: str | os.PathLike[str] | None = _UNSET,
    opendata_dir: str | os.PathLike[str] | None = _UNSET,
    requests_per_second: float | None = _UNSET,
    user_agent: str | None = _UNSET,
    timeout: float | None = _UNSET,
) -> None:
    """Change the settings for the rest of the process.

    Only the arguments you pass are changed. Pass ``None`` to go back to the
    environment variable or the built-in default.

    Args:
        data_dir: Sets both locations at once: result files in ``data_dir``
            and the open-data database in ``data_dir/opendata``. Use
            ``data_dir="./seao_data"`` to keep everything in your workspace.
        output_dir: Folder for result files (overrides ``data_dir``).
        opendata_dir: Folder for the open-data database (overrides ``data_dir``).
        requests_per_second: Request rate shared by every client that is
            not given its own ``RateLimiter`` (default 2). Values above 5
            emit a warning.
        user_agent: ``User-Agent`` header sent to SEAO. The default
            identifies this library and its version.
        timeout: Default timeout of each HTTP request, in seconds.
    """
    if data_dir is not _UNSET:
        base = _as_path(data_dir)
        _settings.output_dir = base
        _settings.opendata_dir = None if base is None else base / OPENDATA_SUBDIR
    if output_dir is not _UNSET:
        _settings.output_dir = _as_path(output_dir)
    if opendata_dir is not _UNSET:
        _settings.opendata_dir = _as_path(opendata_dir)
    if requests_per_second is not _UNSET:
        _settings.requests_per_second = (
            None if requests_per_second is None else _check_rate(float(requests_per_second))
        )
    if user_agent is not _UNSET:
        _settings.user_agent = user_agent or None
    if timeout is not _UNSET:
        if timeout is not None and timeout <= 0:
            raise ValueError("timeout must be > 0")
        _settings.timeout = timeout


def reset_configuration() -> None:
    """Forget every value set with :func:`configure`."""
    global _settings
    _settings = _Settings()


# ------------------------------------------------------------------ locations


def default_output_dir() -> Path:
    """``./seao_data`` in the current working directory."""
    return Path.cwd() / DEFAULT_OUTPUT_DIRNAME


def default_opendata_dir() -> Path:
    """The ``opendata`` folder inside the per-user data folder of the platform."""
    return Path(platformdirs.user_data_dir("seao_api", appauthor=False)) / OPENDATA_SUBDIR


def resolve_output_dir(override: str | os.PathLike[str] | None = None) -> ResolvedDir:
    """Where result files go, and why (see the module docstring for the order)."""
    if override is not None:
        return ResolvedDir(_absolute(override), "argument", "output_dir argument")
    if _settings.output_dir is not None:
        return ResolvedDir(_absolute(_settings.output_dir), "configure", "seao_api.configure()")
    if os.environ.get(ENV_OUTPUT_DIR):
        return ResolvedDir(_absolute(os.environ[ENV_OUTPUT_DIR]), "env", ENV_OUTPUT_DIR)
    if os.environ.get(ENV_DATA_DIR):
        return ResolvedDir(_absolute(os.environ[ENV_DATA_DIR]), "env", ENV_DATA_DIR)
    return ResolvedDir(default_output_dir(), "default", "current working directory")


def resolve_opendata_dir(override: str | os.PathLike[str] | None = None) -> ResolvedDir:
    """Where the open-data database lives, and why (see the module docstring)."""
    if override is not None:
        return ResolvedDir(_absolute(override), "argument", "opendata_dir argument")
    if _settings.opendata_dir is not None:
        return ResolvedDir(_absolute(_settings.opendata_dir), "configure", "seao_api.configure()")
    if os.environ.get(ENV_OPENDATA_DIR):
        return ResolvedDir(_absolute(os.environ[ENV_OPENDATA_DIR]), "env", ENV_OPENDATA_DIR)
    if os.environ.get(ENV_DATA_DIR):
        path = _absolute(os.environ[ENV_DATA_DIR]) / OPENDATA_SUBDIR
        return ResolvedDir(path, "env", ENV_DATA_DIR)
    return ResolvedDir(default_opendata_dir(), "default", "per-user data folder")


def output_dir(override: str | os.PathLike[str] | None = None) -> Path:
    """The folder for result files (not created)."""
    return resolve_output_dir(override).path


def opendata_dir(override: str | os.PathLike[str] | None = None) -> Path:
    """The folder of the open-data database (not created)."""
    return resolve_opendata_dir(override).path


def opendata_path(override: str | os.PathLike[str] | None = None) -> Path:
    """Full path of ``opendata.parquet`` (it may not exist yet)."""
    return opendata_dir(override) / OPENDATA_DB_NAME


def ensure_output_dir(override: str | os.PathLike[str] | None = None) -> Path:
    """Create the result folder if needed and return it."""
    resolved = resolve_output_dir(override)
    if not resolved.path.exists():
        logger.info(
            "Creating %s for result files (change it with output_dir=..., "
            "seao_api.configure(output_dir=...) or %s).",
            resolved.path, ENV_OUTPUT_DIR,
        )
    resolved.path.mkdir(parents=True, exist_ok=True)
    return resolved.path


def ensure_opendata_dir(override: str | os.PathLike[str] | None = None) -> Path:
    """Create the database folder if needed and return it.

    Warns with :class:`~seao_api.exceptions.DataLocationWarning` when the
    database is about to be created in the default location (you did not
    choose it) or when the disk has less than 2 GB free.
    """
    resolved = resolve_opendata_dir(override)
    db_exists = (resolved.path / OPENDATA_DB_NAME).exists()
    if resolved.source == "default" and not db_exists:
        warnings.warn(
            f"The SEAO open-data database (several hundred MB, growing every week) "
            f"will be stored in {resolved.path}. To choose another folder, pass "
            f"opendata_dir=..., call seao_api.configure(opendata_dir=...) or set "
            f"{ENV_OPENDATA_DIR}.",
            DataLocationWarning,
            stacklevel=3,
        )
    resolved.path.mkdir(parents=True, exist_ok=True)
    check_free_space(resolved.path, MIN_FREE_BYTES_OPENDATA)
    return resolved.path


def check_free_space(path: Path, min_bytes: int) -> int:
    """Warn when the disk holding ``path`` has less than ``min_bytes`` free.
    Returns the free space in bytes (``-1`` if it cannot be measured)."""
    probe = Path(path)
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    try:
        free = shutil.disk_usage(probe).free
    except OSError:
        return -1
    if free < min_bytes:
        warnings.warn(
            f"Only {free / 1024**3:.1f} GB free on the disk holding {path}; "
            f"at least {min_bytes / 1024**3:.0f} GB is recommended.",
            DataLocationWarning,
            stacklevel=3,
        )
    return free


def describe() -> dict[str, ResolvedDir]:
    """The locations in effect, for display (``seao paths``)."""
    return {"output_dir": resolve_output_dir(), "opendata_dir": resolve_opendata_dir()}


# --------------------------------------------------------------- HTTP settings


def requests_per_second() -> float:
    """Shared request rate: :func:`configure`, then ``SEAO_REQUESTS_PER_SECOND``, then 2."""
    if _settings.requests_per_second is not None:
        return _settings.requests_per_second
    env = os.environ.get(ENV_REQUESTS_PER_SECOND)
    if env:
        try:
            return _check_rate(float(env))
        except ValueError as exc:
            raise ValueError(f"invalid {ENV_REQUESTS_PER_SECOND}={env!r}: {exc}") from None
    return DEFAULT_REQUESTS_PER_SECOND


def default_user_agent() -> str:
    return f"seao-api/{__version__} (+{PROJECT_URL})"


def user_agent() -> str:
    """``User-Agent`` header: :func:`configure`, then ``SEAO_USER_AGENT``, then
    ``seao-api/<version> (+<project url>)``."""
    return _settings.user_agent or os.environ.get(ENV_USER_AGENT) or default_user_agent()


def timeout() -> float:
    """Default timeout of one HTTP request, in seconds."""
    return _settings.timeout if _settings.timeout is not None else DEFAULT_TIMEOUT


# ------------------------------------------------------------------- helpers


def _as_path(value: str | os.PathLike[str] | None) -> Path | None:
    return None if value is None else Path(value).expanduser()


def _absolute(value: str | os.PathLike[str]) -> Path:
    return Path(value).expanduser().absolute()


def _check_rate(rate: float) -> float:
    if not rate > 0:
        raise ValueError("requests_per_second must be > 0")
    if rate > POLITE_REQUESTS_PER_SECOND:
        warnings.warn(
            f"requests_per_second={rate:g} is above {POLITE_REQUESTS_PER_SECOND:g}. SEAO is a "
            "public service: high rates get throttled (HTTP 429) or blocked, and heavy "
            "traffic can be treated as an attack. See the legal notice in the documentation.",
            SEAOWarning,
            stacklevel=3,
        )
    return rate
