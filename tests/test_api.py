from api import main as api_main
from fastapi.testclient import TestClient
from ingestion.lead import Lead
from sales_agent.lead_store import LeadStore

client = TestClient(api_main.app)


def test_scrape_endpoint_returns_leads(monkeypatch):
    lead = Lead(domain="acme.com", url="https://acme.com/", name="Acme", score=40)

    def fake_run_scrape(**kwargs):
        assert kwargs["seeds"] == ["acme.com"]
        return {"leads": [lead], "stored_count": 1, "warnings": []}

    monkeypatch.setattr(api_main, "run_scrape", fake_run_scrape)
    response = client.post("/scrape", json={"seeds": ["acme.com"]})
    assert response.status_code == 200
    body = response.json()
    assert body["stored_count"] == 1
    assert body["leads"][0]["id"] == "acme.com"


def test_scrape_validates_input():
    assert client.post("/scrape", json={"seeds": []}).status_code == 422
    assert client.post("/scrape", json={"seeds": ["a.com"], "delay_seconds": 0}).status_code == 422


def test_list_and_csv_endpoints(monkeypatch):
    store = LeadStore(":memory:")
    store.upsert([Lead(domain="acme.com", url="https://acme.com/", name="Acme", score=55)])
    monkeypatch.setattr(api_main, "get_lead_store", lambda: store)

    listing = client.get("/leads", params={"min_score": 50}).json()
    assert [item["domain"] for item in listing["leads"]] == ["acme.com"]
    assert client.get("/leads", params={"min_score": 60}).json()["leads"] == []

    csv_response = client.get("/leads.csv")
    assert csv_response.headers["content-type"].startswith("text/csv")
    assert "acme.com" in csv_response.text
    assert client.get("/health").json()["status"] == "ok"
