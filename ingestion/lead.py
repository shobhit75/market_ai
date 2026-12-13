"""Normalized business lead record shared by the crawler, scorer, store and API."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields


@dataclass(slots=True)
class Lead:
    """Public business information collected from a company's own website."""

    domain: str
    url: str
    name: str = ""
    description: str = ""
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    address: str = ""
    social: dict[str, str] = field(default_factory=dict)
    technologies: list[str] = field(default_factory=list)
    signals: dict[str, bool] = field(default_factory=dict)
    keywords_matched: list[str] = field(default_factory=list)
    pages_crawled: list[str] = field(default_factory=list)
    score: int = 0
    score_reasons: list[str] = field(default_factory=list)
    fetched_at: str = ""

    @property
    def stable_id(self) -> str:
        """One lead per registrable-looking domain, so re-scrapes update in place."""
        return self.domain

    def to_dict(self) -> dict:
        return {**asdict(self), "id": self.stable_id}

    @classmethod
    def from_dict(cls, data: dict) -> Lead:
        known = {item.name for item in fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in known})


__all__ = ["Lead"]
