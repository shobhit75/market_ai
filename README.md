# market_ai

Two tools for working with markets, in one repository:

1. **Lead scraper** (`main.py`, `api/`, `ui/`): collects publicly listed business contact details and buying signals from company websites you choose, scores each company as a sales lead, and exports a CSV. It is the sales-focused sibling of [nerepo](https://github.com/shobhit75/nerepo), with the same shape: a LangGraph workflow, a FastAPI service, a Streamlit UI and Docker Compose.
2. **Market Pulse** (`simulator/`): a 30-day trading game. You grow play money across six fictional stocks while messages from "the desk" try to talk you into buying the wrong thing. It trains the habit of checking before you act.

---

## Market Pulse (trading simulator)

Open `simulator/index.html` in a browser, or serve the folder:

```bash
python -m http.server -d simulator 8080
# then visit http://localhost:8080
```

**How a round works**

- You start with ₹1,00,000 and have 30 days. Each day, prices move. Buy and sell with a 0.1% fee.
- Messages arrive on your desk: tips, alerts, whispers. Some are sound, some are traps pushing a stock that is going down.
- Before acting on a message you can **check the facts** for ₹300. It lists the red or green flags behind it.
- At the end you get a debrief: every message you faced, what pressure it used, how you responded, what the trade cost you, and your **resistance score**.

**It remembers you.** Your progress is saved in your browser (`localStorage`). How you traded, which pressure worked on you and which didn't, carries into the next round, and the desk leans harder on your weak spots each time. A first round is a clean baseline; by round three the messages are noticeably more tailored and there are more of them.

**Pressure you will meet**: false urgency, social proof, fake authority, fear of missing out, guaranteed returns, chasing your losses, and insider whispers.

**Scoring**: 55% passing on traps, 25% acting on sound tips, 20% checking before you act. Grades A to D.

Educational simulation with invented companies and play money. Nothing here is financial advice.

### Tests

```bash
node --test simulator/tests/engine.test.js
```

The game logic lives in `simulator/engine.js` with no browser dependencies; `app.js` only draws it.

---

## Lead scraper

**What it collects, per company website you give it**

- Company name, description, address and phone (from the page and its structured data)
- Role-based business emails only (`info@`, `sales@`, `support@` and similar) on the company's own domain; named personal mailboxes are ignored
- Social profile links, detected technologies (Shopify, WordPress, HubSpot, Stripe...), and buying signals (pricing page, careers page, online store, contact form)
- A transparent 0-100 **lead score** with a reason for every point

**How it behaves**

- Only visits sites you list, and at most a few pages each (home, contact, about, pricing, careers...).
- Honours `robots.txt`, including `Crawl-delay`; waits between requests to the same host (default 2s); sends an honest user agent.
- Refuses non-public addresses, so it cannot be pointed at an internal network.
- Stores leads in SQLite (`data/leads.db`), one row per domain, re-scrapes update in place.
- CSV export neutralizes cells that start like spreadsheet formulas.

### Run with Docker

```bash
docker compose up --build
```

Open <http://localhost:8501> for the UI or <http://localhost:8000/docs> for the API.

### Run locally

Requires Python 3.11 or newer.

```bash
pip install -r requirements.txt
uvicorn api.main:app --reload                       # API
API_BASE_URL=http://localhost:8000 streamlit run ui/app.py   # UI
```

Without `API_BASE_URL`, the Streamlit app runs the workflow itself, so it also works as a single deployed app.

### Command line

```bash
python main.py --seed examplecompany.com --seed another-business.in \
  --keyword wholesale --keyword bulk --min-score 30 --csv outputs/leads.csv
```

Options: repeatable `--seed`, `--seeds-file` (one site per line, `#` comments allowed), repeatable `-k/--keyword`, `--max-pages` (1-10), `--delay`, `--min-score`, `--no-save`, `-o/--csv`.

### API

| Endpoint | Purpose |
| --- | --- |
| `POST /scrape` | `{"seeds": [...], "keywords": [...], "max_pages": 4, "delay_seconds": 2}` |
| `GET /leads?min_score=&q=&limit=` | stored leads |
| `GET /leads.csv` | export as CSV |
| `GET /health` | database status |

### Use it responsibly

Collect business contact details only, honour opt-outs, and follow the rules that apply where you and your prospects are (email marketing and data-protection law such as CAN-SPAM, GDPR or India's DPDP Act). Check each site's terms before scraping it.

---

## Development

```bash
pip install -e ".[dev]"
ruff check main.py api ingestion sales_agent ui tests
ruff format main.py api ingestion sales_agent ui tests
pytest
node --test simulator/tests/engine.test.js
```

All tests run offline.
