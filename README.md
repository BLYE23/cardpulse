# CardPulse

**A price tracker for Pokémon Trading Card Game (TCG) players and collectors.**

CardPulse answers the questions players ask before they buy, sell or trade a card:
_What is my card worth? Is it going up or down? Is it cheaper in the US or in Europe?
Which version of my favorite Pokémon can I afford?_

It combines four free public APIs: card data, US and European market prices, Pokémon
species data, and euro-to-dollar exchange rates. The result is a single website with price history going back to February 2024.

> Status: working prototype. It covers 5 sets (914 cards, 403 Pokémon) as a proof of
> concept. See [Roadmap](#roadmap) for what comes next.

---

## Contents

- [Who it is for](#who-it-is-for)
- [Features and the player needs they solve](#features-and-the-player-needs-they-solve)
- [Quick start](#quick-start)
- [Insight analyses](#insight-analyses)
- [Data sources](#data-sources)
- [How the data fits together](#how-the-data-fits-together)
- [Project structure](#project-structure)
- [Known limitations](#known-limitations)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [Disclaimer](#disclaimer)

---

## Who it is for

| User                   | What they want                                                                                                          |
| ---------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| **Collectors**         | Track what their cards are worth, find the right moment to buy a chase card, and know what it costs to complete a set.  |
| **Casual fans**        | Find an affordable card of their favorite Pokémon and see why two cards of the same Pokémon have very different prices. |
| **Traders and buyers** | Spot cards that are rising or falling, and compare US and European prices before ordering.                              |

A quick note on the domain: one Pokémon (for example Charizard) is printed on many
different cards. Each card has a set, a rarity, artwork and a printing (normal, holofoil,
reverse holofoil), and each card is sold on several marketplaces. The same Pokémon with the
same in-game stats can sell for **$8 or $288** depending on the card. CardPulse is built
around that layering: **Pokémon → card → printing → market price over time**.

---

## Features and the player needs they solve

### 1. Global card search

A search box on every page. Search by card name, set, rarity or card number, alone or
combined (for example `151 charizard` or `umbreon vmax`). Results show a thumbnail and the
current price; arrow keys and Enter work.

**Player need:** _"I have this card in my hand. What is it worth?"_ This is the most common
question, and it should take one search to answer.

### 2. Card detail page

Every card has its own page with a shareable link:

- large card image, set, card number, rarity, artist and HP
- current TCGplayer market price, plus the price of each printing when there are several
- 7-day, 3-month and 12-month price change, and when tracking started
- **12-month price range** (see feature 6)
- **price history chart** (6 months, 1 year or all): monthly points since February 2024, daily points since 20 November 2026
- **US vs Europe comparison** (see feature 3)
- links to the other cards of the same Pokémon

**Player need:** _"Should I buy or sell this card now?"_ Price history shows whether today's
price is a peak, a dip or normal, and the link can be shared with a trading partner.

### 3. US vs Europe price comparison

Cards carry a tag such as **"EU 23% cheaper"** or **"US 18% cheaper"**. The card page puts
the TCGplayer (US, USD) price next to the Cardmarket (Europe, EUR) price and says which market is cheaper.

- Euros are converted to dollars at the European Central Bank reference rate of the build day.
- Only the same printing is compared (the standard or holofoil version against Cardmarket's base trend price).
- Gaps under 10% count as "about the same price". Gaps over 50% are not tagged, because they usually mean the
  two markets list different card conditions. The card page asks the user to compare condition instead.
- Shipping, fees and import costs are not included, and the page says so.

**Player need:** _"Where should I buy?"_ Many players can order from either market, and the
difference on a single card can be large.

### 4. Pokémon page

Pick a Pokémon (searchable list, sorted by its most valuable card) to see:

- sprite, generation, types and in-game base stats (from PokéAPI)
- number of cards, cheapest card, most valuable card, and the 12-month change of a typical card
- **price range strip**: all of its cards placed on one price axis, from cheapest to most valuable
- every card as a grid, sorted by most valuable or cheapest, with US/EU tags

**Player need:** _"I love Umbreon. Which Umbreon card fits my budget?"_ Fans usually collect by
Pokémon, not by set. This page shows the entry price and the top end side by side.

### 5. Movers

The biggest gainers and fallers, each with a sparkline:

- time window: 12 months, 3 months or 7 days
- filters: set, rarity, minimum current price ($1, $5, $20, $100), and list length (12, 25, 50)
- every row opens the card page

**Player need:** _"What is hot right now, and did anything I own just jump?"_ Collectors also
use fallers to time purchases. In the current data, newly released sets drop sharply in the
months after release while 1999 Base Set cards keep rising.

### 6. 12-month price range

Every card page has a bar from the card's lowest to its highest price of the last 12 months,
with a marker at today's price. A label says where the price sits: **Near 12-month low**
(bottom 20% of the range), **Mid-range** or **Near 12-month high** (top 20%). The same label
appears as a small tag on card grids and Movers rows. Cards with less than a year of history
show the range since tracking started.

The page states that this is price history only, not a buy or sell recommendation.

**Player need:** _"Is this a good price compared with the last year?"_ The bar answers that at
a glance, without reading a chart.

### 7. Sets

For each set: release date, the **total cost of buying every single card in the set** today,
how that total changed month by month, and the set's six most valuable cards.

**Player need:** _"What will it cost to complete this set, and which cards make it expensive?"_
It also shows which sets as a whole are gaining value.

---

## Quick start

### View the site

Public site: **https://blye23.github.io/cardpulse/**

The public site is published **by hand**, so it can be older than your local build. The
header shows **Prices updated &lt;date&gt;**: that date is the latest price date in the
database the site was built from.

To publish a new version after the pipeline has rebuilt `site/` (needs Git and push access):

```bash
python scripts/publish_site.py
```

The script commits the contents of `site/` to the `gh-pages` branch and pushes it. GitHub
Pages serves that branch, usually within a few minutes. Your current branch is not changed.

A local copy is in `site/`: open `site/index.html` in a browser, or run
`docker compose up -d web` and open http://localhost:8000. An internet connection is needed
for the chart library and fonts.

### Rebuild with fresh data

Requires Python 3.12 on macOS or Linux. **On Windows, use Docker (next section):**
`pipeline/snapshot_prices.py` uses the Unix-only `fcntl` module, so the daily snapshot step
fails in Windows Python.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python pipeline/run_all.py   # all five steps, see "Pipeline steps" below
```

The first run takes about 30 minutes (measured in Docker, see below). Later runs take a few minutes.
`collect.py` caches every API response and every tcgcsv archive in `data/_cache/`, so an
interrupted run resumes where it stopped. `data/` is git-ignored. Each person builds their own copy.

### Run with Docker

Install and start Docker Desktop (and Git). Get the code, then run every command below
from the repository folder:

```bash
git clone https://github.com/BLYE23/cardpulse.git
cd cardpulse
```

#### Build and run the pipeline

```bash
docker compose build pipeline
docker compose run --rm pipeline
```

This runs all five pipeline steps (see [Pipeline steps](#pipeline-steps)).
Measured on a fresh clone with Docker Desktop on Windows:

| Run | Time |
| --- | ---- |
| `docker compose build pipeline` | under 1 minute (plus the one-time download of the Python base image) |
| First `docker compose run --rm pipeline`, empty `data/` | about 31 minutes: 26 min reference data and price history (42 tcgcsv archives, 914 TCGdex cards), then about 3 min for the snapshot, 1.5 min for the checks and 3 min for the website |
| Second run on the same day | about 3 minutes (reference data and today's snapshot are skipped) |
| Run on a new day | about 5–8 minutes (the snapshot adds about 3 minutes) |

Outputs are stored on your computer: raw data and the database `data/cardpulse.db` in
`data/`, the website in `site/`.

#### View the website

```bash
docker compose up -d web
```

Open http://localhost:8000. The service serves the existing contents of `site/`.

#### Start Airflow

```bash
docker compose --profile airflow up -d --build airflow
```

Airflow needs about 2 minutes to start. Then open http://localhost:8080 and log in as
`admin` with the password Airflow generated for your installation:

```bash
docker compose exec airflow cat /opt/airflow/standalone_admin_password.txt
```

Do not commit the password. Each local installation generates its own credentials.

The `cardpulse_daily` DAG is listed **paused**. Switch it on with the toggle left of its
name. Airflow then immediately runs the most recent missed day once (`catchup=False` means
only that one), and afterwards runs every day at 21:30 UTC. To run it now, press ▶
(*Trigger DAG*). A run is done when all 7 tasks (`start_run`, the five steps, `finish_run`)
are green. Airflow uses the same `data/` and `site/` folders as `docker compose run`.

On Linux, run `export AIRFLOW_UID=$(id -u)` before running any of these commands.
Docker Desktop on macOS and Windows does not require this setting. The pipeline and
Airflow containers run as the same user, so both can write `data/` and `site/`.

#### Stop the services

```bash
docker compose --profile airflow down
```

Files in `data/` and `site/` remain on your computer. Airflow metadata and logs
persist in the `airflow-home` Docker volume. Adding `-v` to the shutdown command
deletes that volume.

### Airflow UI does not load after restarting Docker Compose

If [localhost:8080](http://localhost:8080) does not load after `docker compose down` followed by `docker compose up`, check the Airflow logs:

```bash
docker compose --profile airflow logs --tail=100 airflow
```

If the logs report an existing `airflow-webserver.pid` file, remove the stale PID file and restart Airflow:

```bash
docker compose --profile airflow exec airflow rm -f /opt/airflow/airflow-webserver.pid
docker compose --profile airflow restart airflow
```

Once Airflow starts, reload [localhost:8080](http://localhost:8080). This preserves the Airflow volume and its run history.
### Pipeline steps

`pipeline/steps.py` holds one ordered list of steps. Both runners use it, so they always
run the same steps in the same order:

- Airflow: the `cardpulse_daily` DAG (one task per step, plus `start_run` and `finish_run`).
- Without Airflow: `python pipeline/run_all.py`, or `docker compose run --rm pipeline`.

| # | Step | Script | What it does |
| - | ---- | ------ | ------------ |
| 1 | `collect_reference` | `pipeline/collect.py` | Reference data: TCGdex cards and sets, PokéAPI species, tcgcsv price history. **Skipped** when `data/tcgdex.json`, `data/pokeapi.json` and `data/history.json` exist (set `CARDPULSE_FORCE_COLLECT=1` to run it anyway). |
| 2 | `snapshot_prices` | `pipeline/snapshot_prices.py` | Today's prices (TCGplayer via tcgcsv, Cardmarket via TCGdex, EUR→USD via Frankfurter) into `data/snapshots/<UTC date>/`, with `_SUCCESS` written last. Skips if today's folder is already complete. |
| 3 | `load_db` | `pipeline/load_db.py` | Loads the reference data and every complete snapshot into `data/cardpulse.db` and recreates the views. |
| 4 | `validate` | `pipeline/validate.py` | Runs the data quality checks in `sql/checks.sql`. A failed `error` check exits 2; `warn` checks never fail the run. |
| 5 | `build_site` | `pipeline/build.py` | Rebuilds `site/index.html` and `site/img/`. |

**When a step fails**, the run stops there and the later steps do not run, so a failed
check never publishes a website built from bad data. `run_all.py` exits with the failed
step's exit code (2 for a failed check). In Airflow, a failed task is retried once after
10 minutes; if it fails again, the later tasks are marked `upstream_failed`,
`finish_run` still records the result, and the DAG run is shown as failed.

**Run records** are kept in the database:

- `pipeline_runs`: one row per run (`run_id`, `trigger` = `airflow` or `run_all`,
  start and end time, `status`).
- `pipeline_steps`: one row per step and run (start and end time, `duration_s`, `status` =
  `success`, `failed` or `skipped`, and the last 500 characters of stderr on failure).
- `data_quality_results`: the result of every check in every run.

```sql
SELECT step, status, ROUND(duration_s, 1) AS seconds FROM pipeline_steps
WHERE run_id = (SELECT run_id FROM pipeline_runs ORDER BY started_at DESC LIMIT 1);
```

**Schedule:** `30 21 * * *` in UTC, every day at 21:30 UTC, about 90 minutes after tcgcsv's
daily refresh (around 20:00 UTC). In Chicago that is **3:30 pm** in winter (CST, UTC−6,
early November to mid-March) and **4:30 pm** in summer (CDT, UTC−5). Airflow runs the DAG
only while Docker and the Airflow container are running. Days the computer was off are
not run later (`catchup=False`); the next run simply adds that day's snapshot.

A snapshot is named after the **UTC date** of the run. A run started by hand between
00:00 and 20:00 UTC (6 pm to 2 pm the next day in Chicago, winter time) still gets the
previous day's tcgcsv prices but stores them under the new date, and the scheduled run
that day then skips its snapshot. Trigger manual runs after 20:00 UTC when possible.

---

## Insight analyses

The three insights in our final presentation (price fundamentals, news events, set
lifecycles) are reproducible from [`analysis/`](analysis/README.md). The scripts only read
`data/cardpulse.db`; see that folder's README for requirements and how to run them.

---

## Data sources

All sources are free and need no API key.

| Source                                 | What we use                                                                                                                         | Notes                                                                                                     |
| -------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| [TCGdex](https://tcgdex.dev)           | Sets, cards (name, rarity, HP, artist, Pokédex number, images) and current prices from **Cardmarket (EUR)** and **TCGplayer (USD)** | Prices are embedded in each card response. Updated daily.                                                 |
| [tcgcsv](https://tcgcsv.com)           | Daily archive of **TCGplayer** prices since 2024-02-08, used for price history                                                      | Requests must send a custom `User-Agent`. Download each archive once (one-time backfill), not repeatedly. |
| [PokéAPI](https://pokeapi.co)          | Species: types, generation, base stats, legendary flag, sprites                                                                     | Fair-use policy. Responses are cached locally.                                                            |
| [Frankfurter](https://frankfurter.dev) | EUR→USD reference rate (European Central Bank)                                                                                      | One call per build                                                                                        |

We looked at the Pokémon TCG API (pokemontcg.io). It is now part of Scrydex, its price history
is paid, and its free prices were stale when we checked, so we use TCGdex instead.

---

## How the data fits together

```
TCGdex card ──dexId──────────────────────► PokéAPI species (types, generation, stats, sprite)
     │
     └─ pricing.tcgplayer.productId + printing ─► tcgcsv daily price archive (history)
     └─ pricing.cardmarket.trend × ECB rate ────► Europe price in USD (US vs EU comparison)
```

- **Card ↔ Pokémon:** joined on the National Pokédex number (`dexId`), not on names, because card
  names include suffixes such as "ex" or "VMAX". Trainer and Energy cards have no Pokémon.
- **Card ↔ price history:** TCGdex exposes the TCGplayer `productId`. Together with the printing
  (`Normal`, `Holofoil`, …) it is the key into tcgcsv. All 913 cards matched.
- **Main price:** the TCGplayer market price of the standard printing (holofoil if the card has one,
  otherwise normal). This keeps the price comparable with Cardmarket and the history consistent.
- **Price change:** current price divided by the price at the first snapshot on or after the
  start of the window, minus 1. Pokémon-level change is the median over its cards worth at least $1.
  The 7-day change compares with the latest price 7 to 14 days earlier, so one missed day does not
  blank it; with no price in that window it shows "—".
- **One source of numbers:** prices, changes, ranges and US vs EU gaps are computed by the SQL views
  in `sql/views.sql`. `pipeline/build.py` copies them into the page and does not recompute them.

---

## Project structure

```
cardpulse/
├── pipeline/
│   ├── config.py           # shared constants (sets, thresholds, paths)
│   ├── collect.py          # reference data: TCGdex, PokéAPI, tcgcsv archives → data/
│   ├── snapshot_prices.py  # daily prices → data/snapshots/<date>/
│   ├── load_db.py          # data/ → data/cardpulse.db (SQLite) + views
│   ├── validate.py         # data quality checks from sql/checks.sql
│   ├── build.py            # database views → site/index.html (data inlined) and site/img/
│   ├── steps.py            # the ordered step list shared by both runners
│   ├── run_all.py          # runs all steps without Airflow
│   └── runlog.py           # run and step timing → database
├── sql/                    # schema, views, data quality checks, example queries
├── dags/                   # Airflow DAG cardpulse_daily
├── docker/, Dockerfile, docker-compose.yml   # containers: pipeline, web, Airflow
├── scripts/publish_site.py # publishes site/ to GitHub Pages (gh-pages branch)
├── web/
│   └── template.html       # the website: layout, styles and all front-end logic (ECharts)
├── analysis/               # reproducible code for the presentation insights (see analysis/README.md)
├── site/                   # built website output; the committed copy is the first prototype,
│                           # run the pipeline to rebuild it or see the public site
├── data/                   # raw API data, snapshots, database and caches (git-ignored)
├── docs/specs/         # development specs: shared contracts (00) and one spec per module
├── .github/            # pull request and issue templates
├── CONTRIBUTING.md     # team workflow: branches, pull requests, reviews
├── requirements.txt
└── README.md
```

### Database

The SQLite database is generated locally at `data/cardpulse.db` (git-ignored).

- `sets` — Pokémon TCG set metadata and TCGplayer group IDs.
- `pokemon` — Pokédex identifiers, types, and base stats.
- `cards` — individual TCG cards and their primary printings.
- `card_printings` — normalized printings mapped to TCGplayer products.
- `price_observations` — dated US/EU prices by card and printing.
- `fx_rates` — EUR-to-USD exchange rates.
- `pipeline_runs` — pipeline execution status and timing.
- `pipeline_steps` — individual pipeline step results.
- `data_quality_results` — persisted SQL validation results.

Views (recomputed on every load, relative to the latest price date `as_of_date`):

- `v_as_of` — the latest TCGplayer price date.
- `v_card_history` — every TCGplayer price of each card's main printing (charts, set values).
- `v_card_metrics` — one row per card: current US and EU price, US vs EU gap, 7-day,
  3-month and 12-month change, and the 12-month low/high range.
- `v_set_value_series` — total value of each set on every date with at least 60% of its cards priced.

`price_observations.source` says where each price came from: `tcgcsv_archive` (monthly
archive since 2024-02-08), `tcgcsv_archive_daily` (one-time daily backfill, 2026-11-20 to
2026-11-28), `tcgcsv_daily` (daily snapshots) and `tcgdex` (TCGdex card responses).
When two sources have a price for the same card, printing, market and date, the daily
snapshot wins over the archives, and the archives win over TCGdex.

`load_db.py` loads only snapshot folders that contain `_SUCCESS`, so an interrupted
snapshot is never half-loaded. Run `python pipeline/load_db.py --rebuild` once after
pulling a schema change, because existing tables keep their old definition.

**Upgrading an existing `data/` folder** (one that was created before the daily backfill):

1. The next pipeline run collects the reference data again, because `data/history_daily.json`
   is missing. Cached API responses and archives are reused, so only the daily archives are
   downloaded.
2. The database schema changed (new source `tcgcsv_archive_daily`), so rebuild the database
   once: `python pipeline/load_db.py --rebuild`, or with Docker
   `docker compose build pipeline` then `docker compose run --rm pipeline python pipeline/load_db.py --rebuild`.

---

## Known limitations

- **Coverage:** 5 sets for now: Base Set (1999), Evolving Skies (2021), 151 (2023),
  Prismatic Evolutions (2025) and Mega Evolution (2025).
- **History granularity:** monthly points (the 8th of each month) from February 2024, then
  daily points from 20 November 2026 (a one-time backfill of tcgcsv daily archives, followed by
  the daily snapshots).
- **Images:** the 480 most valuable cards have images. Other cards show a placeholder.
- **Prices are estimates:** TCGplayer "market price" and Cardmarket "trend" summarize recent
  sales and listings across conditions. Vintage cards are most affected by condition differences.
- **Daily updates need a running machine:** Airflow runs inside Docker on a team member's
  computer, so a day is skipped while that computer or Docker is off. The public site is
  published by hand; check the **Prices updated** date in its header.

---

## Roadmap

Done: SQLite database with SQL views and data quality checks, a daily Airflow DAG with daily
price snapshots, and Docker packaging.

Next:

1. Expand to more sets.
2. Run the daily pipeline on an always-on host and publish the site automatically.

Feature ideas from the team go in GitHub Issues (see [CONTRIBUTING.md](CONTRIBUTING.md)).

---

## Contributing

We work in feature branches and merge through reviewed pull requests. Read
[CONTRIBUTING.md](CONTRIBUTING.md) before your first change.

---

## Disclaimer

Unofficial fan project. Not affiliated with Nintendo, The Pokémon Company, TCGplayer or
Cardmarket. Card images and names belong to their respective owners. Prices are market
estimates for information only, not financial advice.
