# CardPulse · Final-presentation analyses

Reproducible code for the three insights in the final presentation:

| Insight | Question | Scripts |
|---|---|---|
| **02 + 02 Extended · Price fundamentals** | What makes a Pokémon card more valuable? | `insight_02_price_fundamentals/generation_premium.py` (original 02), `valuation_model.py` (02 Extended) |
| **08 · News & market events** | Does Pokémon news boost the value of older cards? | `insight_08_news_events/event_study.py`, `eeveelution_and_charts.py` |
| **09 · Set lifecycles** | Do new Pokémon sets hold their value after release? | `insight_09_set_lifecycles/set_lifecycle.py` |

All scripts only **read** the pipeline's SQLite database (`sqlite:///…?mode=ro`); they never write to it, to
`data/` or to `site/`. Everything they produce goes to `analysis/output/` (git-ignored).

## Requirements

**Data.** The analyses need `data/cardpulse.db`, built by the pipeline (see the main README: `python pipeline/run_all.py`
or `docker compose run --rm pipeline`). To use a database somewhere else, set `CARDPULSE_DB=/path/to/cardpulse.db`.

**Committed inputs** (`analysis/inputs/`):

* `pokemon_meta.csv` holds one row per Pokémon species (403): PokéAPI attributes plus derived flags such as starter, Mega‑capable, evolution stage and superstar.
* `card_meta.csv` holds one row per card (914), with TCGdex card attributes.
* `news_event_timeline.csv` is the 17 verified news events and the groups tested.
* `news_sources.md` gives the sources and URLs used to verify each event date.

`shared/build_metadata.py` regenerates the two metadata files. It reads the pipeline's `data/_cache` API responses, plus PokéAPI evolution chains fetched once by `shared/fetch_evolution_chains.py`, which needs internet. The analyses themselves need no network access.

**Python 3.12** and the packages in `analysis/requirements.txt` (numpy, pandas, scipy, scikit-learn, matplotlib):

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r analysis/requirements.txt
```

## Running

From the repository root:

```bash
python analysis/run_all.py                          # all three insights (about 2 min, mostly the bootstraps)
python analysis/run_all.py --insight 02             # one insight: 02, 08 or 09 (repeatable)
python analysis/run_all.py --as-of 2026-11-29       # fix the analysis date
python analysis/check_results.py                    # check the outputs (see below)
```

Each script also runs on its own and takes the same `--as-of`, for example
`python analysis/insight_09_set_lifecycles/set_lifecycle.py --as-of 2026-11-29`.
For Insight 08, run `event_study.py` before `eeveelution_and_charts.py`, with the same analysis date.

### Analysis date

Every run uses one **analysis date**: the snapshot the analyses treat as "today".

* **Default:** the latest TCGplayer (US) price date of the cards' main printings in the database. This matches
  the website's `v_as_of`, restricted to the printings the analyses use. It moves forward with every daily
  pipeline run.
* **Fixed:** `--as-of YYYY-MM-DD` (or `CARDPULSE_AS_OF=YYYY-MM-DD`). `run_all.py` passes one date to every insight.
* **Prices after the analysis date are ignored** everywhere. Insights 02 and 02E use each card's latest price on or
  before it. Insights 08 and 09 use the monthly grid (the 8th of each month before it) plus the analysis date
  as the latest point. Daily prices in between are not used, and a date that is both is used once.
* **Missing or partial dates stop the run with a message.** This applies to a date with no prices, or one that
  prices fewer than half of the cards (for example a partly loaded day). The message names the nearest
  available dates. No other date is substituted.

Each output folder gets `analysis_date.json`, recording the date the outputs were made with.

### Checking the results

`check_results.py` runs two groups of checks:

| Group | When | What it checks |
|---|---|---|
| General | always | All insights used the same analysis date; no window or point after it; Insights 08 and 09 end on the analysis date and use only the monthly grid plus that date; values are finite and in range |
| Presentation | analysis date = **2026‑11‑29** (or `--mode presentation`) | The 35 headline numbers shown in the final presentation |

With `--mode auto` (the default), the presentation checks run only when the outputs were made with
2026‑11‑29. `--mode general` skips them, and `--mode presentation` requires them.

### Reproducing the presentation exactly

The presentation used the database of **2026‑11‑29** (details below). To reproduce its numbers, run
`python analysis/run_all.py --as-of 2026-11-29` and then `python analysis/check_results.py` on that database, or on
any later database that still holds the same prices up to that date.

* **Why a later database usually still works:** later prices are ignored, and the monthly prices come from the
  tcgcsv archive, which does not change.
* **The exception is the 2026‑11‑29 daily snapshot.** It exists only in the folder
  `data/snapshots/2026-11-29/` from that day's pipeline run. The one-time daily backfill stops at 2026‑11‑28.
* **A database built from scratch on a later day has no 2026‑11‑29 prices.** `--as-of 2026-11-29` then stops
  with a message rather than using another date. Without `--as-of`, the analyses use that database's latest
  date; the numbers are close to the presentation's but not identical. Exact reproduction needs the original
  database or its `data/snapshots/2026-11-29/` folder.

## Outputs (`analysis/output/`)

| Folder | Files |
|---|---|
| `insight_02_generation_premium/` | `numbers.json`, `data.csv` (404 cards), `data_era_by_set.csv`, `data_bst_quartiles.csv`, `data_ols.csv`, `data_example_pairs.csv`, `chart` (generation vs battle stats), `chart_bst_scatter` |
| `insight_02e_valuation_model/` | `numbers.json`, `data.csv` (model scores), `data_ablation.csv`, `data_generation_premium_specs.csv`, `data_species_residuals.csv`, `data_card_predictions.csv`, `chart` (models + ablation), `chart_generation_robustness`, `chart_species_residuals` |
| `insight_08_news_events/` | `event_study_results.csv` (every event × group test, both specs), `data.csv` (the 15 main comparisons), `data_eeveelution_relative_path.csv`, `numbers.json`, `chart` (forest plot), `chart_eeveelution_relative_path` |
| `insight_09_set_lifecycles/` | `numbers.json`, `data.csv` (set, chase and bulk indices by month), `data_chase_cards.csv`, `data_trait_resistance_tests.csv`, `chart` (lifecycle), `chart_chase_vs_bulk` |

Each chart is saved as PNG and SVG.

## Methodology

### Insight 02 · Generation premium (original)
* **Sample:** 404 Pokémon cards in the three multi‑generation sets (Evolving Skies, Prismatic Evolutions, Mega Evolution). Strata need at least 5 cards. Eeveelutions are excluded. Base Set and 151 contain only Gen I and cannot separate generations.
* **Premium:** `ln_premium` = ln(price) − mean ln(price) of the card's set × rarity stratum.
* **Generation ratio:** exp(median Gen I–II − median Gen VI–IX), per set and pooled. Tested with Mann–Whitney, with a 5,000‑draw bootstrap CI (seed 42).
* **Battle stats:** Spearman correlation of base stat total with the premium, plus quartile medians and an OLS with HC1 errors.

### Insight 02 Extended · Valuation model
* **Sample and target:** 721 Pokémon cards and 403 species across all five sets; the target is ln(TCGplayer price).
* **Models (ridge regression):**
  - A = set × rarity
  - B = A + PokéAPI attributes
  - C = B + fan‑favourite flags (Charizard/Pikachu, Eeveelutions)
* **Validation:** species‑grouped 5‑fold cross‑validation × 5 random group assignments (seeds 0–4), so a species is never in both training and test data. Reported R² is the held‑out R² of log price, averaged over repeats. Gradient boosting is reported for comparison.
* **Ablation:** drop‑group refits of Model B; the change in held‑out R² measures predictive contribution, not a causal effect.
* **Robustness:** OLS with set × rarity fixed effects and species‑clustered 95% CIs (`shared/regression.py`). Specifications: generation only, + controls, superstars excluded, 3 modern sets. A species‑level comparison (one value per species) uses a bootstrap CI (5,000 draws, seed 2).
* **Residuals:** held‑out Model B residuals, averaged by species with ≥ 3 cards. These are descriptive, not evidence of mispricing.

### Insight 08 · News event study
* **Events:** 17 verified events (`inputs/news_event_timeline.csv`); 12 had enough cards to test, giving **15 event × group comparisons** in the main spec (cards ≥ $1, at least 3 treated cards).
* **Matched abnormal return:** within each set × rarity stratum, compare older cards of the featured Pokémon with other Pokémon's cards. The statistic is the mean log price change of the featured cards minus that of the others, over the monthly window containing the event (snapshots on the 8th). Strata are weighted by the number of treated cards.
* **95% CI:** 2,000‑draw bootstrap resampling species clusters (`RNG = default_rng(20261129)`).
* **Placebo:** the same statistic in every other monthly window (about 33). The two‑sided empirical p is the share of ordinary months with an effect at least as large.
* **Eeveelution path:** cumulative matched relative return of the 39 Eeveelution cards in older sets, month by month.

### Insight 09 · Set lifecycles
* **Cohort:** a fixed cohort per set (cards priced at every monthly snapshot and on the analysis date) for Prismatic Evolutions, Mega Evolution and 151. "Latest" below means the analysis date.
* **Set value index:** summed price ÷ the summed price at the set's first observed snapshot, plotted against months since release.
* **Measures:** peak month; peak→trough and peak→latest drawdowns; first→latest change.
* **Chase vs bulk:**
  - **Chase:** cards ≥ $20 at the first snapshot, measured as an index of their total value.
  - **Bulk:** cards < $1, measured as the median of each card's price relative to its first snapshot.
* **Trait tests:** Mann–Whitney tests of 12‑month returns by Pokémon trait; these are null results, reported for completeness.

## Data snapshot used in the presentation

| | |
|---|---|
| Database | `data/cardpulse.db`, as of **2026‑11‑29** (pipeline run `run_all-20261129T184147Z`; MD5 `ed678086cab6b77e45cba4fd3b29d003`) |
| Coverage | 914 cards, 403 Pokémon, 5 sets, 54,340 price observations, 2024‑02‑08 → 2026‑11‑29 (monthly snapshots on the 8th; daily from 2026‑11‑20) |

On this database, `run_all.py` (whose default analysis date there is 2026‑11‑29) reproduces the presentation's
output files exactly, and `check_results.py` passes every check. On a newer analysis date the numbers will move,
because the latest prices change and new months add placebo windows; the methods are unchanged.

## Limitations
* **Monthly resolution:** each event is located only within a month, so short‑lived reactions can be missed. These are exploratory event studies with about 33 placebo windows, so the smallest attainable p is about 0.03.
* **Correlation, not causation:** generation is a proxy for familiarity, and print runs, pull rates and artwork are unobserved. Model residuals do not predict returns.
* **Limited coverage:** five sets only. 151 is observed from 4.6 months after release, and Base Set and Evolving Skies launches predate the data. The first observed price is not the launch‑day price.
* **Prices:** prices are TCGplayer market estimates for the primary printing.
* **Not included:** website and news screenshots and the presentation itself. The other exploratory insights from the project's analysis workspace are also not included.
