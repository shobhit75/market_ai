# market_ai — business lead research first

`market_ai` is a sales-prospecting scraper with a separate market-decision practice feature. The Streamlit **home screen is the Business Lead Scraper**: submit company websites, collect role-based public business contact details and buying signals, review transparent scores, and export CSV. The accelerated intraday lab is a secondary page in Streamlit—not the landing experience.

## Streamlit experience

- **Business Lead Scraper (`ui/app.py`) — home screen:** crawls only the company websites you provide; collects company descriptions, addresses, public role-based emails and phones, social links, technologies, and buying signals; scores each lead with explainable reasons; exports CSV.
- **Accelerated Intraday Lab (`ui/pages/1_Accelerated_Intraday.py`) — secondary page:** a synthetic, five-minute-bar replay. Fast-forward the tape by 1, 3, 6, or 12 bars per tap; choose paper long, paper short, or wait; then review a six-bar debrief. `floor/engine.py` learns coarse timing tendencies across rounds and retargets the next deceptive move toward repeated early fakeout entries, chasing, or unconfirmed countertrend decisions. Its profile is session-local.
- **Legacy Market Pulse (`simulator/`)** remains as the earlier standalone 30-day browser demo and is not the main experience. The new intraday lab is available through the Streamlit Pages navigation.

## Scraper behavior and responsible use

The scraper visits only submitted public websites and a small set of likely pages, honors `robots.txt` and `Crawl-delay`, spaces same-host requests, uses an honest user agent, caps response size, and refuses non-public hosts. It extracts generic role-based email addresses on the company's own domain; named personal mailboxes are intentionally excluded. SQLite stores one lead per domain, and CSV export neutralizes formula-like cells. Collect business contact data responsibly, honor opt-outs, check site terms, and follow applicable email-marketing and data-protection rules.

## Simulator boundaries

The accelerated lab uses **generated prices only**. It is not live market data, financial advice, a trained market-prediction model, or a trading system. No brokerage connection or order routing exists. The P/L display is a short replay in index points—not currency or a forecast—and a good simulated outcome does not validate a decision process.

## Run with Docker

```bash
docker compose up --build
```

Open <http://localhost:8501> for the Streamlit app (lead scraper home) or <http://localhost:8000/docs> for the API.

## Run locally

Requires Python 3.11 or newer.

```bash
python -m pip install -r requirements.txt
uvicorn api.main:app --reload
```

In a second terminal:

```bash
API_BASE_URL=http://localhost:8000 streamlit run ui/app.py
```

Without `API_BASE_URL`, the Streamlit app runs the sales workflow locally and stores records in `.streamlit/leads.db`.

## Command line

```bash
python main.py --seed examplecompany.com --seed another-business.in \
  --keyword wholesale --keyword bulk --min-score 30 --csv outputs/leads.csv
```

Options include repeatable `--seed`/`--keyword`, `--seeds-file`, `--max-pages` (1–10), `--delay`, `--min-score`, `--no-save`, and `--csv`.

## API

| Endpoint | Purpose |
| --- | --- |
| `POST /scrape` | Crawl and score submitted business websites |
| `GET /leads?min_score=&q=&limit=` | Search stored leads |
| `GET /leads.csv` | Export stored leads |
| `GET /health` | Check service and database status |

## Quality checks

```bash
python -m pip install -e ".[dev]"
ruff check main.py api floor ingestion sales_agent ui tests
ruff format --check main.py api floor ingestion sales_agent ui tests
pytest
node --test simulator/tests/engine.test.js
```

Python tests run offline; simulator tests use seeded synthetic market data.
