from __future__ import annotations

from dataclasses import asdict, dataclass, field
from hashlib import sha256
from typing import Any


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).replace("\u00a0", " ").split())


@dataclass(slots=True)
class Job:
    company: str
    title: str
    url: str
    source_url: str
    source_kind: str = "html"
    location: str = ""
    department: str = ""
    category: str = ""
    employment_type: str = ""
    salary: str = ""
    description: str = ""
    requirements: str = ""
    published_at: str = ""
    updated_at: str = ""
    apply_url: str = ""
    tags: list[str] = field(default_factory=list)
    tier: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    def normalize(self) -> "Job":
        for name in (
            "company",
            "title",
            "url",
            "source_url",
            "source_kind",
            "location",
            "department",
            "category",
            "employment_type",
            "salary",
            "description",
            "requirements",
            "published_at",
            "updated_at",
            "apply_url",
            "tier",
        ):
            setattr(self, name, clean_text(getattr(self, name)))
        self.tags = list(dict.fromkeys(clean_text(tag) for tag in self.tags if clean_text(tag)))
        return self

    @property
    def key(self) -> str:
        stable = self.url if self.url and self.url != self.source_url else "\x1f".join(
            [self.company.lower(), self.title.lower(), self.location.lower()]
        )
        return sha256(stable.encode("utf-8")).hexdigest()[:20]

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["job_id"] = self.key
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Job":
        fields = cls.__dataclass_fields__
        return cls(**{key: value for key, value in data.items() if key in fields}).normalize()


@dataclass(slots=True)
class CompanyConfig:
    key: str
    name: str
    homepage: str
    tier: str = ""
    enabled: bool = True
    career_urls: list[str] = field(default_factory=list)
    adapter: str = "auto"
    browser: str = "fallback"
    allow_domains: list[str] = field(default_factory=list)
    selectors: dict[str, str] = field(default_factory=dict)
    api: dict[str, Any] = field(default_factory=dict)
    options: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class AppConfig:
    companies: list[CompanyConfig]
    defaults: dict[str, Any] = field(default_factory=dict)
    output_dir: str = "output"
