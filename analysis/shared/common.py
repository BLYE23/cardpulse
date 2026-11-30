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

import os
import sqlite3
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


def run_sql_file(path: Path, con: sqlite3.Connection | None = None) -> dict[str, pd.DataFrame]:
    """Run every statement in a .sql file that starts with a `-- name: <x>` header.
    Returns {name: DataFrame}."""
    text = Path(path).read_text()
    out = {}
    for block in text.split("-- name:")[1:]:
        name, body = block.split("\n", 1)
        body = body.strip().rstrip(";")
        if body:
            out[name.strip()] = sql(body, con)
    return out


def card_history(con=None) -> pd.DataFrame:
    """Wide matrix: card_id x price_date (primary printing, TCGplayer USD)."""
    h = sql("SELECT card_id, price_date, price FROM v_card_history", con)
    return h.pivot(index="card_id", columns="price_date", values="price")


def monthly_dates(wide: pd.DataFrame) -> list[str]:
    """The 34 monthly tcgcsv archive dates (the 8th of each month)."""
    return sorted(c for c in wide.columns if c[8:] == "08" and c <= "2026-11-08")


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
