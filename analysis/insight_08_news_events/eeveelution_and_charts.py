"""Insight 08 · Franchise hype rarely spills over to older cards — the Eeveelution exception.

Reads output/insight_08_news_events/event_study_results.csv (produced by event_study.py; run that first)
and draws (1) a forest plot of every testable event x group test, main spec (cards >= $1), with 95% cluster
bootstrap CIs and placebo p-values; (2) the cumulative matched relative price path of Eeveelution cards in the
older sets (Base Set, Evolving Skies, 151) vs other Pokémon cards in the same set x rarity, month by month,
with the verified Prismatic Evolutions events marked.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "shared"))
from insight_data import *  # noqa: E402,F401,F403
from event_engine import matched_effect, snapshot_dates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402


def main():
    OUT = OUTPUT / "insight_08_news_events"
    src = OUT / "event_study_results.csv"
    if not src.exists():
        sys.exit(f"{src} not found: run analysis/insight_08_news_events/event_study.py first")
    made_with = json.loads((OUT / "analysis_date.json").read_text())["as_of"] if (OUT / "analysis_date.json").exists() else None
    if made_with != analysis_date():
        sys.exit(f"{src.name} was made with analysis date {made_with}, not {analysis_date()}: "
                 "rerun event_study.py with the same --as-of first")
    E = pd.read_csv(src)
    M = E[(E.spec.str.startswith("main")) & (E.n_treated >= 3)].copy()
    M = M.sort_values(["event_date", "group_test"]).reset_index(drop=True)
    print(f"{len(M)} testable main-spec tests; CI excludes 0: {int(((M.ci_low_pct > 0) | (M.ci_high_pct < 0)).sum())}; "
          f"placebo p < 0.10: {int((M.placebo_p_two_sided < 0.10).sum())}")
    M.to_csv(OUT / "data.csv", index=False)

    # Eeveelution relative path
    W = card_history()
    dates = snapshot_dates(W)
    d = load_cards().set_index("card_id")
    meta = d[["stratum", "dex_id"]]
    older = d.set_id.isin(["base1", "swsh7", "sv03.5"]) & d.category.eq("Pokemon")
    T = older & d.eeveelution
    C = older & ~d.eeveelution
    path = []
    for a, b in zip(dates[:-1], dates[1:]):
        e, nt, nc = matched_effect(W, meta, T, C, a, b, min_price=1.0)
        path.append({"start": a, "end": b, "rel_lr": e, "n_t": nt, "n_c": nc})
    P = pd.DataFrame(path)
    P["cum_rel"] = np.expm1(P.rel_lr.cumsum())
    P.to_csv(OUT / "data_eeveelution_relative_path.csv", index=False)
    win = P[(P.start >= "2024-09-08") & (P.end <= "2025-03-08")]
    print(P.round(3).to_string())
    (OUT / "numbers.json").write_text(json.dumps({
        "tests": len(M), "ci_excludes_zero": M[(M.ci_low_pct > 0) | (M.ci_high_pct < 0)][["event_id", "group_test", "effect_pct", "ci_low_pct", "ci_high_pct", "placebo_p_two_sided"]].to_dict(orient="records"),
        "placebo_p_lt_0.10": int((M.placebo_p_two_sided < 0.10).sum()),
        "eeveelution_cum_rel_full_period": float(P.cum_rel.iloc[-1]),
        "eeveelution_cum_rel_2024-09-08_to_2025-03-08": float(np.expm1(win.rel_lr.sum())),
        "eeveelution_cards_older_sets": int(T.sum())}, indent=2))

    # ---------- chart 1: forest plot ----------
    style()
    fig, ax = plt.subplots(figsize=(13, 8.2))
    y = np.arange(len(M))[::-1]
    for i, r in M.iterrows():
        sig = (r.ci_low_pct > 0) or (r.ci_high_pct < 0)
        col = NU_PURPLE if sig else MUTED
        ax.plot([r.ci_low_pct * 100, r.ci_high_pct * 100], [y[i], y[i]], color=NU_PURPLE_30 if not sig else NU_PURPLE_60, lw=5,
                solid_capstyle="round")
        ax.scatter(r.effect_pct * 100, y[i], s=90, color=col, edgecolor="white", lw=1.5, zorder=3)
        ax.text(31, y[i], f"n={int(r.n_treated)} · placebo p={r.placebo_p_two_sided:.2f}", va="center", fontsize=9.5,
                color=NU_PURPLE if sig else MUTED)
    ax.axvline(0, color=INK, lw=1)
    ax.set_yticks(y)
    ax.set_yticklabels([f"{r.event_id} {pd.Timestamp(r.event_date):%b %Y} · {r.group_test}" for _, r in M.iterrows()], fontsize=10)
    ax.set_xlim(-20, 48)
    ax.set_xlabel("Abnormal return of the 'featured' group vs matched cards (same set & rarity), event month (%)")
    ax.set_title("Franchise news rarely moved older cards featuring the same Pokémon", pad=48)
    subtitle(ax, f"All {len(M)} event × group tests reported (cards ≥ \\$1). Two confidence intervals exclude zero, but no test beats\n"
                 "the placebo distribution of ordinary months at p < 0.10. Purple = CI excludes zero.")
    ax.grid(axis="y", visible=False)
    footer(fig, "Source: CardPulse M2 database (monthly snapshots), News_Event_Timeline.csv. Bars: 95% species-cluster bootstrap CI. "
                "Placebo p: share of the other ~33 months with an equal or larger effect. Monthly data: no daily reactions are claimed.", y=-0.04)
    save(fig, OUT, "chart")

    # ---------- chart 2: Eeveelution relative path ----------
    fig, ax = plt.subplots(figsize=(13, 5.6))
    x = pd.to_datetime([P.start.iloc[0]] + list(P.end))
    ax.plot(x, np.r_[0, P.cum_rel] * 100, color=NU_PURPLE, lw=2.8)
    ax.axhline(0, color=INK, lw=0.8)
    ev = pd.read_csv(INPUTS / "news_event_timeline.csv").set_index("event_id")
    for eid, yy in [("E03", 22), ("E05", 8), ("E07", 112)]:
        dte = pd.Timestamp(ev.loc[eid, "event_date"])
        ax.axvline(dte, color=MUTED, lw=1, ls=":")
        ax.text(dte + pd.Timedelta(days=5), yy, f"{eid} {dte:%b %d %Y}\n{ev.loc[eid, 'event'][:42]}…", fontsize=9, color=INK)
    ax.axvspan(pd.Timestamp("2025-01-08"), pd.Timestamp("2025-02-08"), color=NU_PURPLE_10)
    ax.set_ylabel("Eeveelution cards vs other Pokémon\n(cumulative, matched within set & rarity, %)")
    ax.set_title("Older Eeveelution cards were outrunning other Pokémon long before Prismatic Evolutions was announced")
    subtitle(ax, f"{int(T.sum())} Eeveelution cards in Base Set, Evolving Skies and 151 vs other Pokémon cards of the same set and rarity (≥ $1 at each month start)")
    ax.set_ylim(-5, 125)
    footer(fig, "Source: CardPulse M2 database. Shaded: the launch window (2025-01-08 → 02-08, +9.9% that month) containing E04 (reprint promise) and E05 (release). "
                "+50% of the gap had built up by June 2024, before any Prismatic news.")
    save(fig, OUT, "chart_eeveelution_relative_path")


if __name__ == "__main__":
    main()
