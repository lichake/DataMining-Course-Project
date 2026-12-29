from __future__ import annotations

import json
import re
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlparse

from .models import AppConfig, CompanyConfig


class ConfigError(ValueError):
    pass


def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path).resolve()
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"Config not found: {config_path}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Invalid JSON in {config_path}: {exc}") from exc

    if data.get("version") != 1:
        raise ConfigError("Config field 'version' must be 1")
    raw_companies = data.get("companies")
    if not isinstance(raw_companies, list) or not raw_companies:
        raise ConfigError("Config must contain a non-empty 'companies' list")

    companies: list[CompanyConfig] = []
    names: set[str] = set()
    for index, raw in enumerate(raw_companies):
        if not isinstance(raw, dict):
            raise ConfigError(f"companies[{index}] must be an object")
        name = str(raw.get("name", "")).strip()
        homepage = str(raw.get("homepage", "")).strip()
        if not name or not homepage:
            raise ConfigError(f"companies[{index}] requires name and homepage")
        if name in names:
            raise ConfigError(f"Duplicate company name: {name}")
        if urlparse(homepage).scheme not in {"http", "https"}:
            raise ConfigError(f"Invalid homepage for {name}: {homepage}")
        names.add(name)
        key = str(raw.get("id", "")).strip()
        if not key:
            key = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        if not key:
            key = sha256(name.encode("utf-8")).hexdigest()[:10]
        companies.append(
            CompanyConfig(
                key=key,
                name=name,
                homepage=homepage,
                tier=str(raw.get("tier", "")),
                enabled=bool(raw.get("enabled", True)),
                career_urls=list(raw.get("career_urls", [])),
                adapter=str(raw.get("adapter", "auto")),
                browser=str(raw.get("browser", data.get("defaults", {}).get("browser", "fallback"))),
                allow_domains=list(raw.get("allow_domains", [])),
                selectors=dict(raw.get("selectors", {})),
                api=dict(raw.get("api", {})),
                options=dict(raw.get("options", {})),
            )
        )

    output_dir = Path(data.get("output_dir", "output"))
    if not output_dir.is_absolute():
        output_dir = config_path.parent.parent / output_dir
    return AppConfig(
        companies=companies,
        defaults=dict(data.get("defaults", {})),
        output_dir=str(output_dir.resolve()),
    )
