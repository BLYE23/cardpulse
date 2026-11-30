"""Card + Pokémon metadata joins shared by the analyses (originally final_analysis/round2/_shared/r2common.py).
Read-only on data/cardpulse.db."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import *  # noqa: E402,F401,F403

META = INPUTS  # noqa: F405
TYPE_COLORS = {  # muted, Northwestern-compatible stand-ins for the 18 biological types (labels always shown)
    "normal": "#A8A29E", "fire": "#D9741E", "water": "#0E86C9", "grass": "#4E8A3A", "electric": "#C9A227",
    "psychic": "#C2338A", "ice": "#6FB6D9", "dragon": "#4E2A84", "dark": "#3A3340", "fairy": "#D98BB8",
    "fighting": "#9C3D2E", "poison": "#7D4E9E", "ground": "#B08A4A", "flying": "#8EA6C9", "bug": "#8A9A2E",
    "rock": "#8C7A5B", "ghost": "#5B4A7A", "steel": "#7F8C8D"}


def load_cards(con=None):
    """One row per priced card: v_card_metrics + set release + card meta + Pokémon meta (NaN for Trainers/Energy).
    usd is the card's latest price on or before the analysis date (v_card_metrics itself uses the database's
    latest date); cards without a price by then are dropped. Other v_card_metrics columns are not cut off."""
    m = sql("""SELECT m.*, s.release_date, s.name AS set_name FROM v_card_metrics m JOIN sets s USING (set_id)
               WHERE m.usd IS NOT NULL""", con)
    as_of = analysis_date()  # noqa: F405
    last = sql("""SELECT card_id, price AS usd, price_date AS usd_date FROM (
                      SELECT card_id, price, price_date,
                             ROW_NUMBER() OVER (PARTITION BY card_id ORDER BY price_date DESC) AS rn
                      FROM v_card_history WHERE price_date <= ?) WHERE rn = 1""", con, params=(as_of,))
    last = last.set_index("card_id")
    m["usd"] = m.card_id.map(last.usd)
    m["usd_date"] = m.card_id.map(last.usd_date)
    m = m[m.usd.notna()].reset_index(drop=True)
    cm = pd.read_csv(META / "card_meta.csv")
    pm = pd.read_csv(META / "pokemon_meta.csv")
    d = m.merge(cm, on="card_id", how="left").merge(pm, on="dex_id", how="left", suffixes=("", "_pk"))
    for c in ["dual_type", "is_legendary", "is_mythical", "is_baby", "fully_evolved", "starter", "mega_capable",
              "eeveelution", "superstar_core", "has_ability"]:
        d[c] = d[c].fillna(False).astype(bool)
    d["ln_price"] = np.log(d.usd)
    d["stratum"] = d.set_id + "|" + d.rarity.fillna("NA")
    return d


def add_residual(d, col="ln_premium", min_n=5):
    """ln price minus mean ln price of the set x rarity stratum (computed on the rows passed in)."""
    g = d.groupby("stratum").ln_price
    d = d.assign(_n=g.transform("size"))
    d = d[d._n >= min_n].copy()
    d[col] = d.ln_price - d.groupby("stratum").ln_price.transform("mean")
    return d.drop(columns="_n")
