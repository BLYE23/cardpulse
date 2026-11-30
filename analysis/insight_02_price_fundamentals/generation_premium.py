"""Insight 02 · Nostalgia, not battle power.

Question: holding the card itself constant (same set and same rarity), which Pokémon-level
attributes go with a higher price — in-game strength (base stat total, legendary status) or
how old the Pokémon is (its generation)?

Method
------
1. ln_premium = ln(price) − mean ln(price) of the card's set × rarity stratum (strata with >= 5
   Pokémon cards). exp(ln_premium) − 1 reads as "% above/below a typical card of the same set and rarity".
2. Main sample: the three multi-generation modern sets (Evolving Skies, Prismatic Evolutions,
   Mega Evolution). Base Set and 151 contain only Generation I, so they cannot separate generations.
   Eeveelutions are excluded from the main sample (their premium was a separate earlier finding and
   they would inflate Gen I–II); sensitivity re-includes them.
3. Era premium = exp(median ln_premium of Gen I–II − median of Gen VI–IX), per set and pooled;
   Mann–Whitney U test; 5,000-draw bootstrap CI for the pooled ratio.
4. Battle power: Spearman rho of ln_premium vs base stat total; medians by BST quartile;
   legendary/mythical vs not.
5. Multivariate check: OLS ln_premium ~ era dummies + standardised BST + legendary + set dummies.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "shared"))
from common import *  # noqa: E402,F401,F403

OUT = OUTPUT / "insight_02_generation_premium"  # noqa: F405
OUT.mkdir(parents=True, exist_ok=True)
import matplotlib.pyplot as plt  # noqa: E402

MODERN3 = ["swsh7", "sv08.5", "me01"]
ERAS = ["Gen VI–IX (2013–2023)", "Gen III–V (2002–2011)", "Gen I–II (1996–2000)"]


def era_ratio(df):
    a = df[df.era == ERAS[2]].ln_premium
    b = df[df.era == ERAS[0]].ln_premium
    if len(a) < 3 or len(b) < 3:
        return dict(n_gen12=len(a), n_gen69=len(b), ratio=np.nan, p=np.nan)
    return dict(n_gen12=len(a), n_gen69=len(b), ratio=float(np.exp(a.median() - b.median())),
                p=float(stats.mannwhitneyu(a, b).pvalue))


def ols(df):
    X = pd.get_dummies(df[["era", "set_id"]], drop_first=False).astype(float)
    X = X.drop(columns=[f"era_{ERAS[0]}", f"set_id_{MODERN3[0]}"])
    X["bst_z"] = (df.base_stat_total - df.base_stat_total.mean()) / df.base_stat_total.std()
    X["legendary_or_mythical"] = ((df.is_legendary + df.is_mythical) > 0).astype(float)
    X.insert(0, "const", 1.0)
    y = df.ln_premium.values
    Xv = X.values
    beta, *_ = np.linalg.lstsq(Xv, y, rcond=None)
    resid = y - Xv @ beta
    # HC1 robust standard errors
    n, k = Xv.shape
    XtX_inv = np.linalg.inv(Xv.T @ Xv)
    meat = Xv.T @ (Xv * (resid ** 2)[:, None])
    se = np.sqrt(np.diag(XtX_inv @ meat @ XtX_inv) * n / (n - k))
    return pd.DataFrame({"coef": beta, "se_hc1": se, "t": beta / se, "multiplier": np.exp(beta)}, index=X.columns)


def main():
    as_of = analysis_date()
    record_analysis_date(OUT)
    q = run_sql_file(HERE / "generation_premium.sql")
    allc, strata = q["cards"], q["strata_counts"]
    print(strata)
    main_s = allc[allc.set_id.isin(MODERN3) & (allc.is_eeveelution == 0)].copy()
    print(f"Main sample: {len(main_s)} cards, {main_s.dex_id.nunique()} Pokémon, "
          f"{main_s.groupby(['set_id', 'rarity']).ngroups} set×rarity strata")

    # --- era premium per set and pooled
    rows = []
    for s in MODERN3:
        d = main_s[main_s.set_id == s]
        r = era_ratio(d)
        med = d.groupby("era").ln_premium.median()
        rows.append({"set_id": s, **r, **{f"median_pct_{e}": float(np.exp(med.get(e, np.nan)) - 1) for e in ERAS}})
    pooled = era_ratio(main_s)
    rng = np.random.default_rng(42)
    a = main_s[main_s.era == ERAS[2]].ln_premium.values
    b = main_s[main_s.era == ERAS[0]].ln_premium.values
    boot = [np.exp(np.median(rng.choice(a, len(a))) - np.median(rng.choice(b, len(b)))) for _ in range(5000)]
    pooled["ci95"] = [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))]
    era_tbl = pd.DataFrame(rows)
    print(era_tbl.round(3))
    print("pooled", pooled)

    # --- battle power
    rho = stats.spearmanr(main_s.base_stat_total, main_s.ln_premium)
    main_s["bst_quartile"] = pd.qcut(main_s.base_stat_total, 4, labels=["Q1 (weakest)", "Q2", "Q3", "Q4 (strongest)"])
    bstq = main_s.groupby("bst_quartile", observed=True).agg(
        n=("ln_premium", "size"), bst_min=("base_stat_total", "min"), bst_max=("base_stat_total", "max"),
        median_ln=("ln_premium", "median"))
    bstq["median_pct"] = np.exp(bstq.median_ln) - 1
    main_s["legend"] = np.where(main_s.is_legendary + main_s.is_mythical > 0, "Legendary / mythical", "Other")
    leg = main_s.groupby("legend").agg(n=("ln_premium", "size"), median_ln=("ln_premium", "median"))
    leg["median_pct"] = np.exp(leg.median_ln) - 1
    leg_p = stats.mannwhitneyu(main_s[main_s.legend != "Other"].ln_premium, main_s[main_s.legend == "Other"].ln_premium).pvalue
    print("BST rho", rho)
    print(bstq.round(3))
    print(leg.round(3), "p=", leg_p)

    model = ols(main_s)
    print(model.round(3))

    # --- sensitivity
    sens = {}
    with_eevee = allc[allc.set_id.isin(MODERN3)]
    sens["including_eeveelutions"] = era_ratio(with_eevee)
    sens["only_cards_ge_5usd"] = era_ratio(main_s[main_s.usd >= 5])
    sens["only_cards_lt_1usd"] = era_ratio(main_s[main_s.usd < 1])
    sens["mean_instead_of_median"] = float(np.exp(a.mean() - b.mean()))
    hi = main_s[main_s.usd >= 5]
    sens["bst_rho_cards_ge_5usd"] = [float(x) for x in stats.spearmanr(hi.base_stat_total, hi.ln_premium)]
    sens["bst_rho_all_sets_incl_eevee"] = [float(x) for x in stats.spearmanr(allc.base_stat_total, allc.ln_premium)]
    print(json.dumps(sens, indent=1))

    # --- example pair for the website: same set & rarity, older + weaker Pokémon priced higher
    ex = []
    for (s, r), g in main_s.groupby(["set_id", "rarity"]):
        old = g[g.era == ERAS[2]]
        new = g[g.era == ERAS[0]]
        for _, o in old.iterrows():
            for _, n in new.iterrows():
                if n.base_stat_total - o.base_stat_total >= 100 and o.usd >= 3 * n.usd and n.usd >= 1:
                    ex.append((s, r, o.card_id, o.pokemon, o.base_stat_total, o.usd, n.card_id, n.pokemon,
                               n.base_stat_total, n.usd))
    ex = pd.DataFrame(ex, columns=["set", "rarity", "old_card", "old_pkmn", "old_bst", "old_usd",
                                   "new_card", "new_pkmn", "new_bst", "new_usd"])
    ex.sort_values("old_usd", ascending=False).to_csv(OUT / "data_example_pairs.csv", index=False)
    print(ex.sort_values("old_usd", ascending=False).head(12).to_string())

    # --- outputs
    main_s.drop(columns=["ln_price"]).to_csv(OUT / "data.csv", index=False)
    era_tbl.to_csv(OUT / "data_era_by_set.csv", index=False)
    bstq.to_csv(OUT / "data_bst_quartiles.csv")
    model.to_csv(OUT / "data_ols.csv")
    (OUT / "numbers.json").write_text(json.dumps({
        "as_of": as_of, "main_sample_cards": len(main_s), "main_sample_pokemon": int(main_s.dex_id.nunique()),
        "era_by_set": era_tbl.round(4).to_dict(orient="records"), "pooled": pooled,
        "bst_spearman": [float(rho.statistic), float(rho.pvalue)],
        "bst_quartiles": bstq.round(4).reset_index().astype({"bst_quartile": str}).to_dict(orient="records"),
        "legendary": leg.round(4).reset_index().to_dict(orient="records"), "legendary_p": float(leg_p),
        "ols": model.round(4).reset_index().to_dict(orient="records"), "sensitivity": sens,
    }, indent=2, default=str))

    # --- chart: two panels on one y-scale --------------------------------------------
    style()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 6.4), gridspec_kw={"width_ratios": [1.35, 1], "wspace": 0.12},
                                   sharey=True)
    era_col = {ERAS[0]: SEQ_PURPLE[1], ERAS[1]: SEQ_PURPLE[2], ERAS[2]: SEQ_PURPLE[4]}
    x = np.arange(len(MODERN3))
    w = 0.26
    for j, e in enumerate(ERAS):
        vals = [era_tbl.set_index("set_id").loc[s, f"median_pct_{e}"] * 100 for s in MODERN3]
        ns = [int((main_s[(main_s.set_id == s)].era == e).sum()) for s in MODERN3]
        bars = ax1.bar(x + (j - 1) * w, vals, w, color=era_col[e], label=e, edgecolor="white", linewidth=2)
        for bb, v, n in zip(bars, vals, ns):
            ax1.text(bb.get_x() + bb.get_width() / 2, v + (1.5 if v >= 0 else -1.5), f"{v:+.0f}%",
                     ha="center", va="bottom" if v >= 0 else "top", fontsize=10.5, color=INK)
            ax1.text(bb.get_x() + bb.get_width() / 2, -47, f"n={n}", ha="center", va="bottom", fontsize=8.5, color=MUTED)
    for i, s in enumerate(MODERN3):
        r = era_tbl.set_index("set_id").loc[s, "ratio"]
        ax1.text(i, 42, f"Gen I–II = {r:.2f}×\nGen VI–IX", ha="center", va="center", fontsize=10.5,
                 color=NU_PURPLE, fontweight="bold")
    ax1.axhline(0, color=INK, lw=1)
    ax1.set_xticks(x)
    ax1.set_xticklabels([SET_NAME[s] for s in MODERN3], fontsize=10.5)
    ax1.set_ylabel("Median price vs typical card of the\nsame set & rarity (%)")
    ax1.set_ylim(-50, 52)
    ax1.legend(loc="upper left", bbox_to_anchor=(0, -0.1), ncol=3, fontsize=10)
    ax1.set_title("Older Pokémon carry a premium…", fontsize=15)
    subtitle(ax1, f"Pooled: {pooled['ratio']:.2f}× (95% CI {pooled['ci95'][0]:.2f}–{pooled['ci95'][1]:.2f}), "
                  f"Mann–Whitney p = {pooled['p']:.0e}")
    ax1.grid(axis="x", visible=False)

    labels = [f"{q.split(' ')[0]}\n{int(r.bst_min)}–{int(r.bst_max)}" for q, r in bstq.iterrows()] + \
             [f"Legendary /\nmythical"]
    vals = list(bstq.median_pct * 100) + [leg.loc["Legendary / mythical", "median_pct"] * 100]
    ns = list(bstq.n) + [int(leg.loc["Legendary / mythical", "n"])]
    cols = [LIGHT_GREY] * 4 + [MUTED]
    bars = ax2.bar(range(5), vals, 0.62, color=cols, edgecolor="white", linewidth=2)
    for bb, v, n in zip(bars, vals, ns):
        ax2.text(bb.get_x() + bb.get_width() / 2, v + (1.5 if v >= 0 else -1.5), f"{v:+.0f}%",
                 ha="center", va="bottom" if v >= 0 else "top", fontsize=10.5)
        ax2.text(bb.get_x() + bb.get_width() / 2, -47, f"n={n}", ha="center", va="bottom", fontsize=8.5, color=MUTED)
    ax2.axhline(0, color=INK, lw=1)
    ax2.set_xticks(range(5))
    ax2.set_xticklabels(labels, fontsize=10)
    ax2.set_xlabel("Base stat total quartile (weakest → strongest)", fontsize=10.5)
    ax2.text(2, 42, f"Stronger ≠ pricier: Spearman ρ = {rho.statistic:+.2f}\n(p = {rho.pvalue:.2f}; n.s. once generation is controlled)",
             ha="center", va="center", fontsize=10.5, color=INK, fontweight="bold")
    ax2.set_title("…in-game strength does not", fontsize=15)
    subtitle(ax2, "Base stat total quartiles and legendary status, same sample")
    ax2.grid(axis="x", visible=False)
    fig.suptitle("Card prices follow a Pokémon's age, not its battle stats", x=0.065, y=1.08, ha="left",
                 fontsize=18, fontweight="bold", color=NU_PURPLE)
    footer(fig, f"Source: CardPulse M2 database, TCGplayer prices as of {as_of}, PokéAPI species data. "
                f"{len(main_s)} Pokémon cards in Evolving Skies, Prismatic Evolutions and Mega Evolution, "
                f"Eeveelutions excluded; strata with ≥5 cards.", y=-0.06)
    save(fig, OUT, "chart")

    # --- supplementary: card-level scatter, BST vs premium, coloured by era ---------
    fig, ax = plt.subplots(figsize=(11, 6.2))
    for e in ERAS:
        d = main_s[main_s.era == e]
        ax.scatter(d.base_stat_total, np.exp(d.ln_premium), s=28, color=era_col[e], edgecolor="white",
                   linewidth=0.6, label=f"{e} (n={len(d)})", alpha=0.95, zorder=3)
    ax.set_yscale("log")
    ax.axhline(1, color=INK, lw=1)
    ax.set_xlabel("Pokémon base stat total (PokéAPI)")
    ax.set_ylabel("Price ÷ typical card of same set & rarity (log scale)")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:g}×"))
    ax.set_title("Stronger Pokémon are not priced higher")
    subtitle(ax, f"Each dot = one card. Spearman ρ = {rho.statistic:+.2f}; colour shows generation era")
    ax.legend(loc="upper left", fontsize=10)
    footer(fig, f"Source: CardPulse M2 database ({as_of}) + PokéAPI. Modern three sets, Eeveelutions excluded.")
    save(fig, OUT, "chart_bst_scatter")


if __name__ == "__main__":
    main()
