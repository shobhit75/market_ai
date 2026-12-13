"""Crawl a handful of pages of one company website into a :class:`Lead`."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from ingestion.extractors import (
    PageData,
    candidate_pages,
    detect_signals,
    extract_page,
    normalize_seed,
    site_domain,
)
from ingestion.lead import Lead
from ingestion.web_loader import FetchError, PoliteFetcher

logger = logging.getLogger(__name__)


def _first(values: list[str]) -> str:
    return next((value for value in values if value), "")


def crawl_site(
    seed: str,
    fetcher: PoliteFetcher,
    keywords: list[str] | None = None,
    max_pages: int = 4,
) -> Lead:
    """Fetch the home page plus up to ``max_pages - 1`` likely pages and merge the facts.

    Raises :class:`FetchError` if the home page itself cannot be fetched.
    """
    if not 1 <= max_pages <= 10:
        raise ValueError("max_pages must be between 1 and 10.")
    start = normalize_seed(seed)
    domain = site_domain(start)

    home_html = fetcher.get(start)
    pages: list[tuple[str, PageData]] = [(start, extract_page(home_html, start, domain))]

    for link in candidate_pages(pages[0][1].links, max_pages - 1):
        try:
            pages.append((link, extract_page(fetcher.get(link), link, domain)))
        except FetchError as exc:
            logger.info("Skipping %s: %s", link, exc)

    emails: dict[str, None] = {}
    phones: dict[str, None] = {}
    social: dict[str, str] = {}
    technologies: dict[str, None] = {}
    links: dict[str, None] = {}
    for _, page in pages:
        emails.update(dict.fromkeys(page.emails))
        phones.update(dict.fromkeys(page.phones))
        for network, url in page.social.items():
            social.setdefault(network, url)
        technologies.update(dict.fromkeys(page.technologies))
        links.update(dict.fromkeys(page.links))

    text = " ".join(page.text for _, page in pages).lower()
    signals = detect_signals(list(links))
    signals["contact_form"] = any(page.has_form for _, page in pages)
    wanted = [word.strip() for word in keywords or [] if word.strip()]

    return Lead(
        domain=domain,
        url=start,
        name=_first([page.name for _, page in pages]) or domain,
        description=_first([page.description for _, page in pages]),
        emails=list(emails),
        phones=list(phones),
        address=_first([page.address for _, page in pages]),
        social=social,
        technologies=list(technologies),
        signals=signals,
        keywords_matched=[word for word in wanted if word.lower() in text],
        pages_crawled=[url for url, _ in pages],
        fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


__all__ = ["crawl_site"]
