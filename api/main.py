"""FastAPI endpoints for scraping company websites and reading stored leads."""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sales_agent.lead_store import get_lead_store, leads_to_csv
from sales_agent.workflow import MAX_SEEDS, run_scrape

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="Market AI Lead Scraper",
    version="0.1.0",
    description="Collect public business contact details and buying signals from company sites.",
)


class ScrapeRequest(BaseModel):
    seeds: list[str] = Field(min_length=1, max_length=MAX_SEEDS)
    keywords: list[str] = Field(default_factory=list, max_length=20)
    max_pages: int = Field(default=4, ge=1, le=10)
    delay_seconds: float = Field(default=2.0, ge=1.0, le=30.0)


@app.get("/health")
def health() -> dict:
    try:
        get_lead_store().health()
        return {"status": "ok", "database": "connected"}
    except Exception as exc:
        return {"status": "degraded", "database": str(exc)}


@app.post("/scrape")
def scrape(request: ScrapeRequest) -> dict:
    try:
        state = run_scrape(
            seeds=request.seeds,
            keywords=request.keywords,
            max_pages=request.max_pages,
            delay_seconds=request.delay_seconds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logging.exception("Scrape workflow failed")
        raise HTTPException(status_code=502, detail="Scrape workflow could not complete.") from exc
    return {
        "leads": [lead.to_dict() for lead in state.get("leads", [])],
        "stored_count": state.get("stored_count", 0),
        "warnings": state.get("warnings", []),
    }


@app.get("/leads")
def list_leads(
    min_score: int = Query(0, ge=0, le=100),
    q: str = Query("", max_length=200),
    limit: int = Query(100, ge=1, le=1000),
) -> dict:
    leads = get_lead_store().list(min_score=min_score, query=q, limit=limit)
    return {"leads": [lead.to_dict() for lead in leads]}


@app.get("/leads.csv", response_class=PlainTextResponse)
def leads_csv(min_score: int = Query(0, ge=0, le=100)) -> PlainTextResponse:
    leads = get_lead_store().list(min_score=min_score, limit=10000)
    return PlainTextResponse(
        leads_to_csv(leads),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="leads.csv"'},
    )
