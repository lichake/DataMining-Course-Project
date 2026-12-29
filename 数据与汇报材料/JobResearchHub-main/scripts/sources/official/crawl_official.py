#!/usr/bin/env python3
"""Run the config-driven official career-site collector from a source checkout."""

from __future__ import annotations

import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]
SRC_ROOT = PROJECT_ROOT / "src"
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "companies.example.json"

if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from official_careers.cli import main as cli_main


def with_default_config(argv: list[str]) -> list[str]:
    if "--config" in argv:
        return argv
    return ["--config", str(DEFAULT_CONFIG), *argv]


def main(argv: list[str] | None = None) -> int:
    return cli_main(with_default_config(list(sys.argv[1:] if argv is None else argv)))


if __name__ == "__main__":
    raise SystemExit(main())
