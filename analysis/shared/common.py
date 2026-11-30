"""Shared helpers for the selected CardPulse final-presentation insights (02 + 02E, 08, 09).

* Opens data/cardpulse.db READ-ONLY (sqlite URI mode=ro). Nothing here writes to the DB.
* Northwestern-inspired chart styling (purple/white + a validated categorical palette).

Palette notes
-------------
Brand anchors from northwestern.edu/brand: Purple 100 #4E2A84, Purple 120 #401F68,
Purple 30 #B6ACD1, Purple 10 #E4E0EE, Rich Black 50 #716C6B / 20 #BBB8B8.
The 4-hue categorical set (purple #5B3696, orange #D9741E, blue #0E86C9, magenta #C2338A)
passed the dataviz validator (all-pairs CVD dE >= 9.0, normal-vision dE >= 20.5, contrast >= 3:1).
The fifth set (151) uses neutral Rich Black 50 and is always direct-labelled / given its
own marker, because grey vs magenta is close under deuteranopia.
"""
from __future__ import annotations

import argparse
import datetime
import functools
import json
import os
import sqlite3
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]          # repository root
DB_PATH = Path(os.environ.get("CARDPULSE_DB", ROOT / "data" / "cardpulse.db"))
ANALYSIS = ROOT / "analysis"
INPUTS = ANALYSIS / "inputs"                         # committed reference inputs (metadata, news timeline)
OUTPUT = Path(os.environ.get("CARDPULSE_ANALYSIS_OUT", ANALYSIS / "output"))  # generated, git-ignored

# ---- colours --------------------------------------------------------------------------
NU_PURPLE = "#4E2A84"
NU_PURPLE_DARK = "#401F68"
NU_PURPLE_60 = "#836EAA"
NU_PURPLE_30 = "#B6ACD1"
NU_PURPLE_10 = "#E4E0EE"
INK = "#1F1A24"
MUTED = "#716C6B"
GRID = "#D8D6D6"
LIGHT_GREY = "#BBB8B8"
UP = "#0E86C9"      # used for "positive" when a polarity pair is needed (blue)
DOWN = "#D9741E"    # "negative" (orange) - colour-blind-safe pair, not red/green

SET_ORDER = ["base1", "swsh7", "sv03.5", "sv08.5", "me01"]
SET_NAME = {"base1": "Base Set (1999)", "swsh7": "Evolving Skies (2021)", "sv03.5": "151 (2023)",
            "sv08.5": "Prismatic Evolutions (2025)", "me01": "Mega Evolution (2025)"}
SET_SHORT = {"base1": "Base Set", "swsh7": "Evolving Skies", "sv03.5": "151",
             "sv08.5": "Prismatic Evol.", "me01": "Mega Evolution"}
SET_COLOR = {"base1": "#D9741E", "swsh7": "#5B3696", "sv03.5": "#716C6B",
             "sv08.5": "#0E86C9", "me01": "#C2338A"}
SET_MARKER = {"base1": "o", "swsh7": "s", "sv03.5": "D", "sv08.5": "^", "me01": "v"}
SEQ_PURPLE = ["#E4E0EE", "#B6ACD1", "#836EAA", "#5B3696", "#401F68"]  # light -> dark

EEVEELUTIONS = {133, 134, 135, 136, 196, 197, 470, 471, 700}


def connect() -> sqlite3.Connection:
    """Read-only connection; raises if the DB is missing (never creates one)."""
    if not DB_PATH.exists():
        raise FileNotFoundError(DB_PATH)
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)


def sql(query: str, con: sqlite3.Connection | None = None, params=()) -> pd.DataFrame:
    own = con is None
    con = con or connect()
    try:
        return pd.read_sql_query(query, con, params=params)
    finally:
        if own:
            con.close()


# ---- analysis date (cutoff) ---------------------------------------------------------------
# Every insight uses one analysis date: the latest snapshot it treats as "today"; later prices are ignored.
# Default: the latest US (TCGplayer) price date of the cards' main printings (v_card_history). This is the
# website's v_as_of restricted to the printings the analyses use. Override with --as-of YYYY-MM-DD (any script
# or run_all.py) or the environment variable CARDPULSE_AS_OF. A date without prices is an error: no other date
# is substituted.
REFERENCE_AS_OF = "2026-11-29"   # the snapshot behind the final presentation (check_results.py)
AS_OF_ENV = "CARDPULSE_AS_OF"
MIN_AS_OF_COVERAGE = 0.5         # the analysis date must price at least half of the cards priced up to it


class AnalysisDateError(SystemExit):
    """A clean exit with a message when the analysis date cannot be used."""


def _requested_as_of() -> tuple[str | None, str]:
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--as-of")
    args, _ = ap.parse_known_args(sys.argv[1:])
    value, source = (args.as_of, "--as-of") if args.as_of else (os.environ.get(AS_OF_ENV), AS_OF_ENV)
    if not value:
        return None, "latest US price date in the database"
    try:
        if len(value) != 10:
            raise ValueError
        datetime.date.fromisoformat(value)
    except ValueError:
        raise AnalysisDateError(f"{source}: expected a date as YYYY-MM-DD, got {value!r}") from None
    return value, source


@functools.lru_cache(maxsize=None)
def _resolve_as_of(requested: str | None, source: str, db: str) -> str:
    counts = sql("SELECT price_date, COUNT(*) AS n FROM v_card_history GROUP BY price_date ORDER BY price_date")
    if counts.empty:
        raise AnalysisDateError(f"{db}: no TCGplayer prices in v_card_history")
    by_date = dict(zip(counts.price_date, counts.n))
    as_of = requested or counts.price_date.iloc[-1]
    if as_of not in by_date:
        before = [d for d in by_date if d < as_of][-2:]
        after = [d for d in by_date if d > as_of][:2]
        raise AnalysisDateError(
            f"No US prices on {as_of} ({source}) in {db}. Nearest price dates: before {before or 'none'}, "
            f"after {after or 'none'}. Choose one with --as-of; no other date is substituted.")
    priced = int(sql("SELECT COUNT(DISTINCT card_id) AS n FROM v_card_history WHERE price_date <= ?",
                     params=(as_of,)).n[0])
    if by_date[as_of] < MIN_AS_OF_COVERAGE * priced:
        raise AnalysisDateError(
            f"{as_of} ({source}) has prices for only {by_date[as_of]} of {priced} cards, so it is not a full "
            f"snapshot. Choose a complete snapshot date with --as-of.")
    return as_of


def analysis_date(verbose: bool = True) -> str:
    """The analysis date (YYYY-MM-DD), validated against the database (see the block comment above)."""
    requested, source = _requested_as_of()
    as_of = _resolve_as_of(requested, source, str(DB_PATH))
    if verbose and not getattr(analysis_date, "printed", False):
        print(f"Analysis date: {as_of} ({source})", flush=True)
        analysis_date.printed = True
    return as_of


def record_analysis_date(folder: Path) -> None:
    """Write <folder>/analysis_date.json, so check_results.py knows which analysis date produced the outputs."""
    folder.mkdir(parents=True, exist_ok=True)
    _, source = _requested_as_of()
    (folder / "analysis_date.json").write_text(json.dumps(
        {"as_of": analysis_date(verbose=False), "chosen_by": source}, indent=2) + "\n")


def run_sql_file(path: Path, con: sqlite3.Connection | None = None) -> dict[str, pd.DataFrame]:
    """Run every statement in a .sql file that starts with a `-- name: <x>` header.
    Statements may use the named parameter :as_of (the analysis date). Returns {name: DataFrame}."""
    text = Path(path).read_text()
    out = {}
    for block in text.split("-- name:")[1:]:
        name, body = block.split("\n", 1)
        body = body.strip().rstrip(";")
        if body:
            params = {"as_of": analysis_date()} if ":as_of" in body else ()
            out[name.strip()] = sql(body, con, params)
    return out


def card_history(con=None, as_of: str | None = None) -> pd.DataFrame:
    """Wide matrix: card_id x price_date (primary printing, TCGplayer USD), dates up to the analysis date."""
    as_of = as_of or analysis_date()
    h = sql("SELECT card_id, price_date, price FROM v_card_history WHERE price_date <= ?", con, params=(as_of,))
    return h.pivot(index="card_id", columns="price_date", values="price")


def snapshot_grid(available, as_of: str | None = None) -> list[str]:
    """Monthly analysis grid: every 8th-of-month price date before the analysis date, then the analysis date
    itself, once (also when it is an 8th). Daily dates in between are not used. Raises if the analysis date
    has no prices, instead of substituting an older date."""
    as_of = as_of or analysis_date()
    available = set(available)
    if as_of not in available:
        raise AnalysisDateError(f"No prices on the analysis date {as_of}; no other date is substituted.")
    return sorted({d for d in available if d[8:] == "08" and d < as_of} | {as_of})


def monthly_dates(wide: pd.DataFrame, as_of: str | None = None) -> list[str]:
    """The 8th-of-month dates before the analysis date."""
    return snapshot_grid(wide.columns, as_of)[:-1]


# ---- chart styling ----------------------------------------------------------------------
def style():
    plt.rcParams.update({
        "font.family": ["Arial", "Helvetica", "DejaVu Sans"],
        "font.size": 12,
        "axes.titlesize": 17, "axes.titleweight": "bold", "axes.titlecolor": NU_PURPLE,
        "axes.titlelocation": "left", "axes.titlepad": 34,
        "axes.labelsize": 12, "axes.labelcolor": INK,
        "axes.edgecolor": LIGHT_GREY, "axes.linewidth": 0.8,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "grid.alpha": 0.7,
        "axes.axisbelow": True,
        "xtick.color": MUTED, "ytick.color": MUTED, "xtick.labelsize": 11, "ytick.labelsize": 11,
        "legend.frameon": False, "legend.fontsize": 11,
        "figure.facecolor": "white", "axes.facecolor": "white",
        "savefig.facecolor": "white", "svg.fonttype": "none",
    })


def subtitle(ax, text, y=1.02):
    """Grey subtitle directly under the axes title (titles use pad=34 to leave room)."""
    ax.text(0, y, text, transform=ax.transAxes, fontsize=11.5, color=MUTED, va="bottom", ha="left")


def footer(fig, text, y=-0.035):
    """Source note placed below everything (bbox_inches='tight' grows the canvas to fit it)."""
    fig.text(0.012, y, text, fontsize=8.5, color=MUTED, ha="left", va="top")


def brand_bar(fig):
    """Thin Northwestern-purple rule across the top of the figure."""
    fig.add_artist(plt.Line2D([0, 1], [0.995, 0.995], color=NU_PURPLE, lw=5, transform=fig.transFigure))


def save(fig, folder: Path, stem: str = "chart"):
    folder.mkdir(parents=True, exist_ok=True)
    fig.savefig(folder / f"{stem}.png", dpi=220, bbox_inches="tight")
    fig.savefig(folder / f"{stem}.svg", bbox_inches="tight")
    plt.close(fig)
    print(f"  wrote {folder.name}/{stem}.png + .svg")


def pct(x, d=0):
    return f"{x * 100:+.{d}f}%"
