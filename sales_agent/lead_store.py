"""SQLite storage for scraped leads, plus CSV export."""

from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
import threading
from pathlib import Path

from ingestion.lead import Lead

CSV_COLUMNS = [
    "domain", "name", "score", "emails", "phones", "address", "website", "description",
    "linkedin", "twitter", "facebook", "instagram", "technologies", "signals",
    "keywords_matched", "score_reasons", "fetched_at",
]  # fmt: skip


class LeadStore:
    def __init__(self, path: str | os.PathLike | None = None) -> None:
        self.path = str(path or os.getenv("LEADS_DB", "data/leads.db"))
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS leads ("
            "domain TEXT PRIMARY KEY, score INTEGER NOT NULL, data TEXT NOT NULL, "
            "updated_at TEXT NOT NULL)"
        )
        self._conn.commit()

    def upsert(self, leads: list[Lead]) -> int:
        rows = [
            (lead.domain, lead.score, json.dumps(lead.to_dict()), lead.fetched_at) for lead in leads
        ]
        with self._lock:
            self._conn.executemany(
                "INSERT INTO leads (domain, score, data, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(domain) DO UPDATE SET score=excluded.score, "
                "data=excluded.data, updated_at=excluded.updated_at",
                rows,
            )
            self._conn.commit()
        return len(rows)

    def list(self, min_score: int = 0, query: str = "", limit: int = 100) -> list[Lead]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT data FROM leads WHERE score >= ? ORDER BY score DESC, domain LIMIT ?",
                (min_score, 10000),
            ).fetchall()
        leads = [Lead.from_dict(json.loads(row[0])) for row in rows]
        needle = query.strip().lower()
        if needle:
            leads = [
                lead
                for lead in leads
                if needle in f"{lead.name} {lead.domain} {lead.description}".lower()
            ]
        return leads[:limit]

    def count(self) -> int:
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]

    def health(self) -> None:
        self.count()


def _spreadsheet_safe(value: str) -> str:
    """Stop spreadsheet apps from running scraped text that begins like a formula."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def leads_to_csv(leads: list[Lead]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    for lead in leads:
        row = {
            "domain": lead.domain,
            "name": lead.name,
            "score": lead.score,
            "emails": "; ".join(lead.emails),
            "phones": "; ".join(lead.phones),
            "address": lead.address,
            "website": lead.url,
            "description": lead.description,
            "linkedin": lead.social.get("linkedin", ""),
            "twitter": lead.social.get("twitter", ""),
            "facebook": lead.social.get("facebook", ""),
            "instagram": lead.social.get("instagram", ""),
            "technologies": "; ".join(lead.technologies),
            "signals": "; ".join(name for name, on in lead.signals.items() if on),
            "keywords_matched": "; ".join(lead.keywords_matched),
            "score_reasons": " | ".join(lead.score_reasons),
            "fetched_at": lead.fetched_at,
        }
        writer.writerow({key: _spreadsheet_safe(str(value)) for key, value in row.items()})
    return buffer.getvalue()


_STORE: LeadStore | None = None
_STORE_LOCK = threading.Lock()


def get_lead_store() -> LeadStore:
    global _STORE
    with _STORE_LOCK:
        if _STORE is None:
            _STORE = LeadStore()
        return _STORE


__all__ = ["CSV_COLUMNS", "LeadStore", "get_lead_store", "leads_to_csv"]
