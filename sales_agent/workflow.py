"""LangGraph workflow: crawl sites in parallel, deduplicate, score, then store."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import TypedDict

from ingestion.crawler import crawl_site
from ingestion.extractors import normalize_seed, site_domain
from ingestion.lead import Lead
from ingestion.web_loader import FetchError, PoliteFetcher
from langgraph.graph import END, START, StateGraph

from sales_agent.lead_store import LeadStore, get_lead_store
from sales_agent.scoring import apply_score

logger = logging.getLogger(__name__)

MAX_SEEDS = 50
MAX_WORKERS = 4


class ScrapeState(TypedDict, total=False):
    seeds: list[str]
    keywords: list[str]
    max_pages: int
    crawled: list[Lead]
    leads: list[Lead]
    warnings: list[str]
    stored_count: int


def _build_graph(fetcher: PoliteFetcher, store: LeadStore | None):
    def crawl(state: ScrapeState) -> dict:
        seeds: list[str] = []
        warnings: list[str] = []
        for raw in state["seeds"]:
            try:
                seeds.append(normalize_seed(raw))
            except ValueError as exc:
                warnings.append(str(exc))

        def one(seed: str) -> tuple[Lead | None, str | None]:
            try:
                return (
                    crawl_site(seed, fetcher, state.get("keywords"), state.get("max_pages", 4)),
                    None,
                )
            except (FetchError, ValueError) as exc:
                return None, f"{site_domain(seed)}: {exc}"

        # Different hosts crawl in parallel; each host still obeys its own delay.
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            results = list(pool.map(one, seeds))
        crawled = [lead for lead, _ in results if lead]
        warnings.extend(message for _, message in results if message)
        return {"crawled": crawled, "warnings": warnings}

    def dedupe_and_score(state: ScrapeState) -> dict:
        unique: dict[str, Lead] = {}
        for lead in state.get("crawled", []):
            unique.setdefault(lead.stable_id, lead)
        leads = sorted(
            (apply_score(lead) for lead in unique.values()), key=lambda item: -item.score
        )
        return {"leads": leads}

    def persist(state: ScrapeState) -> dict:
        if store is None:
            return {"stored_count": 0}
        try:
            return {"stored_count": store.upsert(state.get("leads", []))}
        except Exception as exc:
            logger.exception("Could not store leads")
            return {"stored_count": 0, "warnings": [*state.get("warnings", []), str(exc)]}

    graph = StateGraph(ScrapeState)
    graph.add_node("crawl", crawl)
    graph.add_node("dedupe_and_score", dedupe_and_score)
    graph.add_node("persist", persist)
    graph.add_edge(START, "crawl")
    graph.add_edge("crawl", "dedupe_and_score")
    graph.add_edge("dedupe_and_score", "persist")
    graph.add_edge("persist", END)
    return graph.compile()


def run_scrape(
    seeds: list[str],
    keywords: list[str] | None = None,
    max_pages: int = 4,
    delay_seconds: float = 2.0,
    fetcher: PoliteFetcher | None = None,
    store: LeadStore | None = None,
    save: bool = True,
) -> ScrapeState:
    """Crawl the given company sites and return scored leads (and store them)."""
    seeds = [seed for seed in (seeds or []) if seed and seed.strip()]
    if not seeds:
        raise ValueError("Provide at least one website to scrape.")
    if len(seeds) > MAX_SEEDS:
        raise ValueError(f"At most {MAX_SEEDS} websites per run.")
    if not 1 <= max_pages <= 10:
        raise ValueError("max_pages must be between 1 and 10.")
    fetcher = fetcher or PoliteFetcher(delay_seconds=delay_seconds)
    if save and store is None:
        store = get_lead_store()
    graph = _build_graph(fetcher, store if save else None)
    return graph.invoke({"seeds": seeds, "keywords": keywords or [], "max_pages": max_pages})


__all__ = ["MAX_SEEDS", "ScrapeState", "run_scrape"]
