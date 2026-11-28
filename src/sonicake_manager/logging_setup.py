"""Persistent error log shared by the GUI and the CLI.

Logs go to ``$XDG_STATE_HOME/sonicake-manager/sonicake-manager.log``
(``~/.local/state`` by default) so they survive restarts and can be shown in
the About tab.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

LOGGER = logging.getLogger("sonicake_manager")
_LOG_NAME = "sonicake-manager.log"


def log_path() -> Path:
    """Return the location of the persistent log file."""
    base = os.environ.get("XDG_STATE_HOME")
    root = Path(base) if base else Path.home() / ".local" / "state"
    return root / "sonicake-manager" / _LOG_NAME


def setup_logging(level: int = logging.INFO) -> Path:
    """Attach a rotating file handler once and return the log path."""
    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    already = any(
        isinstance(handler, logging.FileHandler)
        and getattr(handler, "baseFilename", None) == str(path)
        for handler in LOGGER.handlers
    )
    if not already:
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        )
        LOGGER.addHandler(handler)
        LOGGER.info("--- session started ---")
    LOGGER.setLevel(level)
    LOGGER.propagate = False
    return path


def read_log_lines(limit: int = 200) -> list[str]:
    """Return the last ``limit`` log lines, oldest first."""
    path = log_path()
    if not path.exists():
        return []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return lines[-limit:]
