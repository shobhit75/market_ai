# market_ai — business lead research first

`market_ai` is a sales-prospecting scraper with a separate market-decision practice feature. The Streamlit **home screen is the Business Lead Scraper**: submit company websites, collect role-based public business contact details and buying signals, review transparent scores, and export CSV. The accelerated intraday lab is a secondary page in Streamlit.

## Streamlit experience

- **Business Lead Scraper (`ui/app.py`) — home screen:** crawls only the company websites you provide; collects company descriptions, addresses, public role-based emails and phones, social links, technologies, and buying signals; scores each lead with explainable reasons; exports CSV.
- **Adaptive Intraday Lab (`ui/pages/1_Accelerated_Intraday.py`) — secondary page:** one synthetic 6.5-hour trading day represented by 78 five-minute bars. Advance the tape by 1, 3, 6, or 12 bars per tap; choose paper long, paper short, or wait; review the six-bar outcome and decision-quality score.
- **Round-to-round behavioural adaptation:** the trainer remembers recent entry bars and the most-used side, plus fakeout entries, chasing, countertrend attempts, and protected no-trade decisions. The next round shifts its deceptive impulse toward the player's habitual entry window and can make its initial impulse match the player's preferred side. Recent mistakes weigh more heavily than old ones. The learning profile can be exported and restored as JSON.
- **Legacy Market Pulse (`simulator/`)** remains as the earlier standalone 30-day browser demo.

## How the intraday training loop works

1. A round generates a synthetic intraday tape with momentum, an accelerated impulse, and a reversal window.
2. The player advances the market in configurable jumps and chooses paper long, paper short, or wait.
3. The app reveals the next six bars and diagnoses timing: fakeout-zone entry, chased move, unconfirmed countertrend entry, planned-direction entry, or protected capital.
4. Decision-quality points reward process discipline rather than simply rewarding a lucky P/L result.
5. The next round uses recent behaviour to retarget the deceptive impulse's timing and direction.

The trainer is **rules-based behavioural adaptation**, not a neural network or market-prediction model. It uses generated prices only; it does not use live market data, historical exchange feeds, brokerage connections, or order routing. Results are not a forecast and a profitable paper trade does not prove a strategy works. Profile state lasts in the active Streamlit session; export the JSON profile to carry it into another session.

## Scraper behavior and responsible use

The scraper visits only submitted public websites and a small set of likely pages, honors `robots.txt` and `Crawl-delay`, spaces same-host requests, uses an honest user agent, caps response size, and refuses non-public hosts. It extracts generic role-based email addresses on the company's own domain; named personal mailboxes are intentionally excluded. SQLite stores one lead per domain, and CSV export neutralizes formula-like cells. Collect business contact data responsibly, honor opt-outs, check site terms, and follow applicable email-marketing and data-protection rules.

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
