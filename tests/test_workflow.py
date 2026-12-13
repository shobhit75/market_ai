import pytest
from ingestion.web_loader import FetchError
from sales_agent.lead_store import LeadStore, leads_to_csv
from sales_agent.workflow import run_scrape

HOME = """
<title>Acme Supplies | Home</title>
<a href="/contact">Contact</a><a href="/pricing">Pricing</a><a href="/careers">Jobs</a>
<p>Wholesale distributor of tools. Mail info@acme.com</p>
"""
CONTACT = '<p>Call us: +91 98765 43210</p><form><textarea name="m"></textarea></form>'


class FakeFetcher:
    def __init__(self, pages):
        self.pages = pages

    def get(self, url):
        if url not in self.pages:
            raise FetchError(f"HTTP 404 for {url}")
        return self.pages[url]


@pytest.fixture
def fetcher():
    return FakeFetcher(
        {
            "https://acme.com/": HOME,
            "https://acme.com/contact": CONTACT,
            "https://acme.com/pricing": "<p>Plans</p>",
        }
    )


def test_scrape_scores_and_stores_leads(fetcher):
    store = LeadStore(":memory:")
    state = run_scrape(
        ["acme.com", "https://acme.com/", "dead.example"],
        keywords=["wholesale", "franchise"],
        fetcher=fetcher,
        store=store,
    )
    leads = state["leads"]
    assert len(leads) == 1  # duplicate seed collapsed, dead site skipped
    lead = leads[0]
    assert lead.name == "Acme Supplies"
    assert lead.emails == ["info@acme.com"]
    assert lead.phones == ["+91 98765 43210"]
    assert lead.keywords_matched == ["wholesale"]
    assert lead.score == 25 + 10 + 10 + 10 + 10 + 5  # email, phone, keyword, pricing, jobs, form
    assert any("dead.example" in warning for warning in state["warnings"])
    assert state["stored_count"] == 1
    assert [stored.domain for stored in store.list()] == ["acme.com"]
    assert store.list(min_score=90) == []
    assert store.list(query="acme")[0].domain == "acme.com"


def test_rescrape_updates_in_place(fetcher):
    store = LeadStore(":memory:")
    run_scrape(["acme.com"], fetcher=fetcher, store=store)
    run_scrape(["acme.com"], keywords=["wholesale"], fetcher=fetcher, store=store)
    assert store.count() == 1
    assert store.list()[0].keywords_matched == ["wholesale"]


def test_csv_neutralizes_formula_cells(fetcher):
    state = run_scrape(["acme.com"], fetcher=fetcher, save=False)
    lead = state["leads"][0]
    lead.name = '=HYPERLINK("http://evil")'
    csv_text = leads_to_csv([lead])
    assert "'=HYPERLINK" in csv_text
    assert "domain,name,score" in csv_text.splitlines()[0]


def test_input_validation(fetcher):
    with pytest.raises(ValueError):
        run_scrape([], fetcher=fetcher)
    with pytest.raises(ValueError):
        run_scrape(["acme.com"], max_pages=0, fetcher=fetcher)
