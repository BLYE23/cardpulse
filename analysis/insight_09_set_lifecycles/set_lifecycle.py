"""Insight 09 · Launch hype cycles: hyped modern sets peak within ~3 months, then lose 40–60%.

Method
* Fixed cohort per set: every card priced at the set's FIRST snapshot and at every later snapshot (no entries).
* Set index (value-weighted) rebased to the first snapshot; plotted against months since release.
* Chase = worth >= $20 at the first snapshot; bulk = < $1. Bulk index = median of card price relatives.
* Per chase card: month of peak and trough (months since release), max drawdown.
* Stabilisation: mean absolute monthly change of the set index over the last 3 transitions vs the first 3.
* Resistance to the post-launch slide: 12-month log return (first snapshot -> +12 months), demeaned within rarity,
  compared across Pokémon traits (Mann–Whitney); reported even when null.
* Supply context: verified restock listing dates (E07 2025-04-01, E07b 2025-05-10) marked for Prismatic Evolutions.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "shared"))
from insight_data import *  # noqa: E402,F401,F403

OUT = OUTPUT / "insight_09_set_lifecycles"  # noqa: F405
OUT.mkdir(parents=True, exist_ok=True)
import matplotlib.pyplot as plt  # noqa: E402

SETS = {"sv08.5": "Prismatic Evolutions (Jan 2025)", "me01": "Mega Evolution (Sep 2025)", "sv03.5": "151 (Sep 2023) — from month 4.6"}


def main():
    as_of = analysis_date()
    record_analysis_date(OUT)
    df = run_sql_file(HERE / "set_lifecycle.sql")["modern_prices"]
    pm = pd.read_csv(INPUTS / "pokemon_meta.csv")
    out, cards_out, summ = [], [], {}
    for s, label in SETS.items():
        d = df[df.set_id == s]
        P = d.pivot(index="card_id", columns="price_date", values="price").dropna()   # fixed cohort
        age = d.drop_duplicates("price_date").set_index("price_date").months_since_release.reindex(P.columns)
        if P.empty or P.columns[-1] != as_of:  # never report an older date as the latest snapshot
            raise AnalysisDateError(f"{label}: no fixed cohort priced on the analysis date {as_of} "
                                    f"(latest date in the cohort: {P.columns[-1] if len(P.columns) else 'none'})")
        first = P.columns[0]
        vw = P.sum() / P[first].sum()
        chase, bulk = P[P[first] >= 20], P[P[first] < 1]
        cvw = chase.sum() / chase[first].sum()
        bmed = bulk.div(bulk[first], axis=0).median()
        rel = release = d.release_date.iloc[0]
        for c in P.columns:
            out.append({"set_id": s, "set": label, "price_date": c, "months_since_release": age[c], "set_value_index": vw[c],
                        "chase_index": cvw[c], "bulk_median_index": bmed[c], "cohort_cards": len(P),
                        "chase_cards": len(chase), "bulk_cards": len(bulk)})
        peak_m = age[vw.idxmax()]
        after = vw[vw.index >= vw.idxmax()]
        trough_after = after.min()
        ch = chase.div(chase.cummax(axis=1)).min(axis=1) - 1
        tpk = chase.idxmax(axis=1).map(age)
        ttr = chase.idxmin(axis=1).map(age)
        last3 = vw.pct_change().abs().iloc[-3:].mean()
        first3 = vw.pct_change().abs().iloc[1:4].mean()
        summ[s] = {"set": label, "release": rel, "first_snapshot": first, "first_age_months": float(age[first]),
                   "cohort_cards": len(P), "chase_cards": len(chase), "bulk_cards": len(bulk),
                   "set_value_first": float(P[first].sum()), "set_value_peak": float(vw.max() * P[first].sum()),
                   "peak_month": float(peak_m), "peak_vs_first_pct": float(vw.max() - 1),
                   "drawdown_from_peak_to_trough_pct": float(trough_after / vw.max() - 1),
                   "latest_vs_first_pct": float(vw.iloc[-1] - 1), "latest_vs_peak_pct": float(vw.iloc[-1] / vw.max() - 1),
                   "chase_latest_vs_first_pct": float(cvw.iloc[-1] - 1), "bulk_median_latest_vs_first_pct": float(bmed.iloc[-1] - 1),
                   "chase_median_peak_month": float(tpk.median()), "chase_median_trough_month": float(ttr.median()),
                   "chase_median_max_drawdown_pct": float(ch.median()),
                   "chase_share_peaking_within_3m": float((tpk <= 3.5).mean()),
                   "mean_abs_monthly_change_first3": float(first3), "mean_abs_monthly_change_last3": float(last3)}
        cc = pd.DataFrame({"card_id": chase.index, "set_id": s, "price_first": chase[first].values,
                           "price_latest": chase.iloc[:, -1].values, "peak_month": tpk.values,
                           "trough_month": ttr.values, "max_drawdown": ch.values})
        cards_out.append(cc)
        print(s, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in summ[s].items()})
    A = pd.DataFrame(out)
    A.to_csv(OUT / "data.csv", index=False)
    pd.concat(cards_out).merge(df.drop_duplicates("card_id")[["card_id", "name", "rarity"]], on="card_id").to_csv(
        OUT / "data_chase_cards.csv", index=False)

    # ---- trait resistance tests (12 months after first snapshot), Pokémon cards >= $1 ----
    tests = []
    for s, a, b in [("sv08.5", "2025-02-08", "2026-02-08"), ("me01", "2025-10-08", "2026-10-08")]:
        if b > as_of:  # the 12-month window is not complete by the analysis date
            print(f"  skip trait tests for {s}: {a}→{b} ends after the analysis date {as_of}")
            continue
        d = df[(df.set_id == s)].pivot(index="card_id", columns="price_date", values="price")
        info = df[df.set_id == s].drop_duplicates("card_id").set_index("card_id")
        x = pd.DataFrame({"lr": np.log(d[b] / d[a]), "p0": d[a], "rarity": info.rarity, "dex_id": info.dex_id}).dropna()
        x = x[x.p0 >= 1].merge(pm, on="dex_id", how="inner")
        x["res"] = x.lr - x.groupby("rarity").lr.transform("mean")
        x["gen_1_2"] = x.generation_num <= 2
        for trait in ["gen_1_2", "eeveelution", "starter", "mega_capable", "is_legendary", "dual_type"]:
            t = x[x[trait].astype(bool)].res
            c = x[~x[trait].astype(bool)].res
            if len(t) >= 3 and len(c) >= 3:
                tests.append({"set_id": s, "window": f"{a}→{b}", "trait": trait, "n_with": len(t), "n_without": len(c),
                              "diff_pct": float(np.expm1(t.mean() - c.mean())), "mannwhitney_p": float(stats.mannwhitneyu(t, c).pvalue)})
    TT = pd.DataFrame(tests)
    TT.to_csv(OUT / "data_trait_resistance_tests.csv", index=False)
    print(TT.round(3).to_string())
    (OUT / "numbers.json").write_text(json.dumps({"sets": summ, "trait_tests": TT.round(4).to_dict(orient="records")}, indent=2))

    # ---------- chart 1: aligned set indices ----------
    style()
    fig, ax = plt.subplots(figsize=(13, 6.6))
    col = {"sv08.5": UP, "me01": SET_COLOR["me01"], "sv03.5": SET_COLOR["sv03.5"]}
    for s in SETS:
        a = A[A.set_id == s]
        ax.plot(a.months_since_release, a.set_value_index, color=col[s], lw=2.8 if s != "sv03.5" else 2, marker="o", ms=4,
                ls="-" if s != "sv03.5" else "--")
        sm = summ[s]
        ax.text(a.months_since_release.iloc[-1] + 0.4, a.set_value_index.iloc[-1], f"{SETS[s].split(' (')[0]}\n{sm['latest_vs_first_pct']*100:+.0f}% vs first price",
                color=col[s], fontsize=10.5, fontweight="bold", va="center")
    ev = pd.read_csv(INPUTS / "news_event_timeline.csv").set_index("event_id")
    for eid in ["E07", "E07b"]:
        m = (pd.Timestamp(ev.loc[eid, "event_date"]) - pd.Timestamp("2025-01-17")).days / 30.44
        ax.axvline(m, color=UP, lw=1, ls=":")
    ax.text(4.0, 2.05, "Dotted: Prismatic restocks —\nlistings reported Apr 1 2025 (E07);\nETB listing date May 10 2025 (E07b)",
            fontsize=9.5, color=UP, va="top")
    pe, me_ = summ["sv08.5"], summ["me01"]
    me_a = A[A.set_id == "me01"].set_index("price_date")
    me_trough_month = me_a.months_since_release[me_a.set_value_index.idxmin()]
    ax.text(30.5, 1.32, f"Prismatic: peak month {pe['peak_month']:.1f} (+{pe['peak_vs_first_pct']*100:.0f}%),\n"
            f"  then {pe['drawdown_from_peak_to_trough_pct']*100:.0f}% peak→trough;\n"
            f"  {pe['chase_share_peaking_within_3m']*100:.0f}% of chase cards peaked by month 3\n"
            f"Mega Evolution: peak at first price,\n  then {me_['drawdown_from_peak_to_trough_pct']*100:.0f}% by month {me_trough_month:.0f}\n"
            f"151: peak month {summ['sv03.5']['peak_month']:.0f} (×{1+summ['sv03.5']['peak_vs_first_pct']:.1f}), then {summ['sv03.5']['drawdown_from_peak_to_trough_pct']*100:.0f}%",
            fontsize=9.8, va="top", color=INK, bbox=dict(facecolor="white", edgecolor=GRID, boxstyle="round,pad=0.5"))
    ax.axhline(1, color=INK, lw=0.8)
    ax.set_xlabel("Months since the set's release")
    ax.set_ylabel("Set value (sum of card prices), first snapshot = 1")
    ax.set_xlim(0, 44)
    ax.set_ylim(0.2, 3.2)
    ax.set_title("New sets peak early and fall hard; 151 shows the slow-burn alternative")
    subtitle(ax, "Fixed cohort per set (every card priced at every snapshot). Prismatic Evolutions and Mega Evolution observed from launch; 151 from month 4.6")
    footer(fig, "Source: CardPulse M2 database, TCGplayer market prices (monthly). Restock dates from retailer listings reported by VGC (2025-04-01) "
                "and Nintendo Life (2025-04-02); timing only, not a causal claim.", y=-0.03)
    save(fig, OUT, "chart")

    # ---------- chart 2: chase vs bulk small multiples ----------
    fig, axes = plt.subplots(1, 3, figsize=(15, 5), sharey=True)
    for ax, s in zip(axes, SETS):
        a = A[A.set_id == s]
        ax.plot(a.months_since_release, a.chase_index, color=DOWN, lw=2.5, label=f"Chase cards ≥ $20 at launch (n={int(a.chase_cards.iloc[0])})")
        ax.plot(a.months_since_release, a.bulk_median_index, color=NU_PURPLE, lw=2.5, label=f"Bulk cards < $1, median (n={int(a.bulk_cards.iloc[0])})")
        ax.axhline(1, color=INK, lw=0.8)
        ax.set_yscale("log")
        ax.set_title(SETS[s], fontsize=13)
        ax.set_xlabel("Months since release")
        ax.legend(fontsize=9, loc="upper left")
        ax.yaxis.set_major_locator(plt.FixedLocator([0.4, 0.6, 1, 2, 4]))
        ax.yaxis.set_minor_formatter(plt.NullFormatter())
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:g}×"))
    axes[0].set_ylabel("Price relative to first snapshot (log)")
    fig.suptitle("Chase cards carry the crash; bulk cards drift up by cents", x=0.06, ha="left", fontsize=17, fontweight="bold",
                 color=NU_PURPLE, y=1.1)
    footer(fig, "Source: CardPulse M2 database. Bulk-card gains are measured in cents (see round-1 Insight 01 on penny-price noise).", y=-0.06)
    save(fig, OUT, "chart_chase_vs_bulk")


if __name__ == "__main__":
    main()
