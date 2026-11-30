"""Insight 02 Extended · What determines a Pokémon card's value? (hedonic model, grouped CV by species)

Builds on round-1 Insight 02 (unchanged). Questions:
1. Does the Gen I–II premium survive controls for type, starter, Mega, evolution stage, legendary, size, BST,
   superstar exclusion and one-value-per-species weighting?
2. How much card-price variation do Pokémon attributes explain beyond set × rarity, out of sample?
   Models: A set×rarity only; B + PokéAPI attributes; C + "fame" flags (Charizard/Pikachu, Eeveelutions).
   Ridge (one-hot) and HistGradientBoosting; GroupKFold by species (5 folds × 5 random group assignments) so no
   Pokémon appears in both training and test folds.
3. Which attribute groups matter? Drop-group ablation on model B (refit without the group, ΔOOS R²).
4. Which Pokémon sit far above/below what set, rarity and attributes predict? (OOS residuals averaged by species;
   descriptive — NOT evidence of mispricing or of future returns.)
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.metrics import r2_score

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "shared"))
from insight_data import *  # noqa: E402,F401,F403
from regression import ols_cluster  # noqa: E402  (originally Insight_10/analysis.py)

OUT = OUTPUT / "insight_02e_valuation_model"  # noqa: F405
OUT.mkdir(parents=True, exist_ok=True)
import matplotlib.pyplot as plt  # noqa: E402

N_REPEATS, N_FOLDS = 5, 5


def group_folds(groups, seed):
    rng = np.random.default_rng(seed)
    uniq = np.unique(groups)
    perm = rng.permutation(uniq)
    fold_of = {g: i % N_FOLDS for i, g in enumerate(perm)}
    f = np.array([fold_of[g] for g in groups])
    return [(np.where(f != k)[0], np.where(f == k)[0]) for k in range(N_FOLDS)]


def oos(X, y, groups, make):
    preds = []
    for rep in range(N_REPEATS):
        p = np.zeros(len(y))
        for tr, te in group_folds(groups, rep):
            p[te] = make().fit(X[tr], y[tr]).predict(X[te])
        preds.append(p)
    P = np.vstack(preds)
    r2s = [r2_score(y, p) for p in P]
    return float(np.mean(r2s)), float(np.std(r2s)), P.mean(axis=0)


def main():
    as_of = analysis_date()
    record_analysis_date(OUT)
    d = run_sql_file(HERE / "valuation_model.sql")["cards"]
    pm = pd.read_csv(INPUTS / "pokemon_meta.csv")
    d = d.merge(pm, on="dex_id").reset_index(drop=True)
    for c in ["starter", "superstar_core", "mega_capable", "is_legendary", "is_mythical", "dual_type", "eeveelution", "is_baby"]:
        d[c] = d[c].astype(bool)
    y, g = d.ln_price.values, d.dex_id.values
    feat = {
        "set × rarity": pd.get_dummies(d.stratum, prefix="s").astype(float),
        "generation": pd.get_dummies(d.generation_num, prefix="gen").astype(float),
        "type": pd.concat([pd.get_dummies(d.type_primary, prefix="t1"), pd.get_dummies(d.type_secondary, prefix="t2")], axis=1).astype(float),
        "starter": d[["starter"]].astype(float),
        "Mega-capable": d[["mega_capable"]].astype(float),
        "evolution stage": pd.concat([pd.get_dummies(d.evo_class, prefix="evo").astype(float), d[["chain_stage"]].astype(float)], axis=1),
        "legendary/mythical/baby": d[["is_legendary", "is_mythical", "is_baby"]].astype(float),
        "battle stats": pd.DataFrame({"bst": d.base_stat_total, "capture": d.capture_rate}).astype(float),
        "size": pd.DataFrame({"lw": np.log(d.weight_kg), "lh": np.log(d.height_m), "dual": d.dual_type.astype(float)}),
        "fame flags": d[["superstar_core", "eeveelution"]].astype(float),
    }
    pokeapi = [k for k in feat if k not in ("set × rarity", "fame flags")]
    specs = {"A: set × rarity": ["set × rarity"], "B: + PokéAPI attributes": ["set × rarity"] + pokeapi,
             "C: + fame flags": ["set × rarity"] + pokeapi + ["fame flags"]}
    ridge = lambda: RidgeCV(alphas=np.logspace(-2, 3, 30))  # noqa: E731
    gbm = lambda: HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=10, random_state=0)  # noqa: E731
    res, preds = [], {}
    for name, groups_ in specs.items():
        X = pd.concat([feat[k] for k in groups_], axis=1).values
        for mname, mk in [("ridge", ridge), ("gradient boosting", gbm)]:
            r2, sd, p = oos(X, y, g, mk)
            rmse = float(np.sqrt(((y - p) ** 2).mean()))
            res.append({"model": name, "learner": mname, "oos_r2": r2, "oos_r2_sd": sd, "rmse_log": rmse,
                        "median_abs_pct_error": float(np.median(np.abs(np.expm1(p - y))))})
            preds[(name, mname)] = p
            print(res[-1])
    RES = pd.DataFrame(res)
    base_mse = RES[(RES.model.str.startswith("A")) & (RES.learner == "ridge")].rmse_log.iloc[0] ** 2
    RES["residual_variance_explained_vs_A"] = 1 - RES.rmse_log ** 2 / base_mse

    # ablation on B (ridge)
    full = specs["B: + PokéAPI attributes"]
    XB = pd.concat([feat[k] for k in full], axis=1).values
    r2B, _, _ = oos(XB, y, g, ridge)
    abl = []
    for k in pokeapi:
        Xk = pd.concat([feat[j] for j in full if j != k], axis=1).values
        r2k, _, _ = oos(Xk, y, g, ridge)
        abl.append({"attribute_group": k, "delta_oos_r2_when_removed": r2B - r2k, "share_of_B_gain": (r2B - r2k)})
    ABL = pd.DataFrame(abl).sort_values("delta_oos_r2_when_removed", ascending=False)
    gainB = r2B - RES[(RES.model.str.startswith("A")) & (RES.learner == "ridge")].oos_r2.iloc[0]
    ABL["share_of_B_gain"] = ABL.delta_oos_r2_when_removed / gainB
    print(ABL.round(4).to_string())

    # species residuals from model B ridge OOS
    d["pred_B"] = preds[("B: + PokéAPI attributes", "ridge")]
    d["resid_B"] = d.ln_price - d.pred_B
    sp = d.groupby(["dex_id", "species"]).agg(cards=("resid_B", "size"), resid=("resid_B", "mean"),
                                              median_price=("usd", "median")).reset_index()
    sp["resid_x"] = np.exp(sp.resid)
    sp2 = sp[sp.cards >= 3].sort_values("resid_x")
    print(sp2.tail(10).round(2).to_string())
    print(sp2.head(10).round(2).to_string())

    # generation premium robustness (OLS with clustered SE, reusing Insight 10's estimator)
    j = d.copy()
    j["gen_era"] = pd.Categorical(np.where(j.generation_num <= 2, "I-II", np.where(j.generation_num <= 5, "III-V", "VI-IX")), ["VI-IX", "III-V", "I-II"])
    j["type1"] = pd.Categorical(j.type_primary, ["normal"] + sorted(set(j.type_primary) - {"normal"}))
    j["evo"] = pd.Categorical(j.evo_class, ["unevolved", "intermediate", "fully evolved", "single-stage"])
    j["legendary_or_mythical"] = j.is_legendary | j.is_mythical
    j["ln_weight"] = np.log(j.weight_kg)
    j["bst_z"] = (j.base_stat_total - j.base_stat_total.mean()) / j.base_stat_total.std()
    j = j[j.groupby("stratum").ln_price.transform("size") >= 5]
    controls = ["type1", "dual_type", "evo", "starter", "mega_capable", "legendary_or_mythical", "ln_weight", "bst_z"]
    gen_specs = []
    for lab, df_, feats in [
        ("generation only (all 5 sets)", j, ["gen_era"]),
        ("+ all Pokémon controls", j, ["gen_era"] + controls),
        ("+ controls, superstars excluded", j[~j.superstar_core], ["gen_era"] + controls),
        ("+ controls, superstars excl., 3 modern sets only", j[~j.superstar_core & j.set_id.isin(["swsh7", "sv08.5", "me01"])], ["gen_era"] + controls),
    ]:
        o = ols_cluster(df_.reset_index(drop=True), feats)
        r = o.loc["gen_era_I-II"]
        gen_specs.append({"spec": lab, "cards": len(df_), "species": int(df_.dex_id.nunique()), "gen_I_II_multiplier": float(r.multiplier),
                          "ci_low": float(np.exp(r.coef - 1.96 * r.se_cluster)), "ci_high": float(np.exp(r.coef + 1.96 * r.se_cluster)), "t": float(r.t)})
    # one value per species: species-mean residual (within stratum) regressed on era
    jj = j[~j.superstar_core].copy()
    jj["ln_premium"] = jj.ln_price - jj.groupby("stratum").ln_price.transform("mean")
    spm = jj.groupby("dex_id").agg(prem=("ln_premium", "mean"), gen=("generation_num", "first"), sets=("set_id", lambda s: "|".join(sorted(set(s)))))
    spm = spm[~spm.sets.isin(["base1", "sv03.5", "base1|sv03.5"])]   # species seen only in all-Gen-I sets carry no contrast
    a = spm[spm.gen <= 2].prem
    b = spm[spm.gen >= 6].prem
    rng = np.random.default_rng(2)
    boot = [np.mean(rng.choice(a.values, len(a))) - np.mean(rng.choice(b.values, len(b))) for _ in range(5000)]
    gen_specs.append({"spec": "one value per species (Gen I–II vs VI–IX, no superstars)", "cards": int(len(jj)), "species": int(len(a) + len(b)),
                      "gen_I_II_multiplier": float(np.exp(a.mean() - b.mean())), "ci_low": float(np.exp(np.percentile(boot, 2.5))),
                      "ci_high": float(np.exp(np.percentile(boot, 97.5))), "t": np.nan})
    GS = pd.DataFrame(gen_specs)
    print(GS.round(3).to_string())

    RES.to_csv(OUT / "data.csv", index=False)
    ABL.to_csv(OUT / "data_ablation.csv", index=False)
    sp.sort_values("resid_x").to_csv(OUT / "data_species_residuals.csv", index=False)
    GS.to_csv(OUT / "data_generation_premium_specs.csv", index=False)
    d[["card_id", "name", "set_id", "rarity", "species", "usd", "pred_B", "resid_B"]].to_csv(OUT / "data_card_predictions.csv", index=False)
    (OUT / "numbers.json").write_text(json.dumps({"models": RES.round(4).to_dict(orient="records"), "ablation": ABL.round(4).to_dict(orient="records"),
                                                   "generation_specs": GS.round(4).to_dict(orient="records"),
                                                   "top_species": sp2.tail(10).round(3).to_dict(orient="records"),
                                                   "bottom_species": sp2.head(10).round(3).to_dict(orient="records"),
                                                   "cards": len(d), "species": int(d.dex_id.nunique())}, indent=2, default=str))

    # ---------- chart 1: what explains price ----------
    style()
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(14.5, 6.3), gridspec_kw={"width_ratios": [1, 1.2], "wspace": 0.45})
    rr = RES[RES.learner == "ridge"].reset_index(drop=True)
    cols = [LIGHT_GREY, NU_PURPLE_60, NU_PURPLE]
    bars = ax.bar(range(3), rr.oos_r2 * 100, color=cols, edgecolor="white", lw=2, width=0.62)
    for i, r in rr.iterrows():
        extra = "" if i == 0 else f"\n{r.residual_variance_explained_vs_A*100:.0f}% of what\nrarity leaves unexplained"
        ax.text(i, r.oos_r2 * 100 + 0.3, f"{r.oos_r2*100:.1f}%{extra}", ha="center", va="bottom", fontsize=10)
    ax.set_ylim(80, 100)
    ax.set_xticks(range(3))
    ax.set_xticklabels(["Set × rarity\nonly", "+ PokéAPI\nattributes", "+ fame flags\n(Charizard, Pikachu,\nEeveelutions)"], fontsize=10)
    ax.set_ylabel("Out-of-sample R² of log price (%)")
    ax.set_title("Rarity sets the price…", fontsize=15)
    subtitle(ax, f"Ridge, grouped CV by species ({N_FOLDS} folds × {N_REPEATS} repeats), {len(d)} cards")
    ax.grid(axis="x", visible=False)
    A2 = ABL.sort_values("delta_oos_r2_when_removed")
    ax2.barh(range(len(A2)), A2.delta_oos_r2_when_removed * 100, color=[NU_PURPLE if v > 0.002 else NU_PURPLE_30 for v in A2.delta_oos_r2_when_removed],
             edgecolor="white")
    for i, (_, r) in enumerate(A2.iterrows()):
        ax2.text(max(r.delta_oos_r2_when_removed * 100, 0) + 0.02, i, f"{r.delta_oos_r2_when_removed*100:+.2f} pts", va="center", fontsize=9.5)
    ax2.set_yticks(range(len(A2)))
    ax2.set_yticklabels(A2.attribute_group)
    ax2.axvline(0, color=INK, lw=0.8)
    ax2.set_xlabel("Drop in out-of-sample R² when the attribute group is removed (points)")
    ax2.set_title("…the Pokémon sets the premium", fontsize=15)
    subtitle(ax2, "Ablation on the PokéAPI model; generation, starter status and type carry the signal")
    ax2.grid(axis="y", visible=False)
    fig.suptitle("What determines a Pokémon card's price?", x=0.05, ha="left", y=1.07, fontsize=19, fontweight="bold", color=NU_PURPLE)
    gb = RES[(RES.learner == "gradient boosting")]
    footer(fig, f"Source: CardPulse M2 database ({as_of}) + PokéAPI. Gradient boosting scored lower (OOS R² {gb.oos_r2.min()*100:.0f}–{gb.oos_r2.max()*100:.0f}%) "
                "at this sample size, so the linear model is reported. Grouped CV keeps every Pokémon species in a single fold.", y=-0.06)
    save(fig, OUT, "chart")

    # ---------- chart 2: generation premium robustness ----------
    fig, ax = plt.subplots(figsize=(12, 4.8))
    yy = np.arange(len(GS))[::-1]
    for i, r in GS.iterrows():
        ax.plot([r.ci_low, r.ci_high], [yy[i], yy[i]], color=NU_PURPLE_30, lw=6, solid_capstyle="round")
        ax.scatter(r.gen_I_II_multiplier, yy[i], s=110, color=NU_PURPLE, edgecolor="white", lw=1.5, zorder=3)
        ax.text(r.ci_high + 0.04, yy[i], f"×{r.gen_I_II_multiplier:.2f}  (n={r.cards} cards, {r.species} species)", va="center", fontsize=10)
    ax.axvline(1, color=INK, lw=1)
    ax.axvline(1.45, color=DOWN, lw=1, ls="--")
    ax.text(1.46, -0.45, "round-1 estimate ×1.45", color=DOWN, fontsize=9.5, ha="left")
    ax.set_yticks(yy)
    ax.set_yticklabels(GS.spec)
    ax.set_xlim(0.8, 2.9)
    ax.set_xlabel("Gen I–II premium vs Gen VI–IX (multiplier, 95% CI)")
    ax.set_title("The generation premium shrinks once superstars are removed, but survives every control")
    ax.set_ylim(-0.7, len(GS) - 0.5)
    subtitle(ax, "Clustered-by-species OLS with set × rarity fixed effects; last row: one value per species, bootstrap CI")
    ax.grid(axis="y", visible=False)
    footer(fig, "Controls: primary/secondary type, dual type, evolution stage, starter, Mega-capable, legendary/mythical, ln(weight), base stat total.")
    save(fig, OUT, "chart_generation_robustness")

    # ---------- chart 3: species residuals ----------
    fig, ax = plt.subplots(figsize=(12, 6.6))
    S = pd.concat([sp2.head(8), sp2.tail(8)])
    S = S.sort_values("resid_x")
    ax.barh(range(len(S)), np.log2(S.resid_x), color=[DOWN if v < 1 else NU_PURPLE for v in S.resid_x], edgecolor="white")
    for i, (_, r) in enumerate(S.iterrows()):
        ax.text(np.log2(r.resid_x) + (0.05 if r.resid_x >= 1 else -0.05), i, f"{r.resid_x:.2f}×  ({int(r.cards)} cards)",
                va="center", ha="left" if r.resid_x >= 1 else "right", fontsize=9.5)
    ax.set_yticks(range(len(S)))
    ax.set_yticklabels([s.replace("-", " ").title() for s in S.species])
    ax.axvline(0, color=INK, lw=1)
    ax.set_xlim(-3.2, 3.2)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{2**v:g}×"))
    ax.set_xlabel("Actual price ÷ model prediction (geometric mean over the species' cards; out-of-sample)")
    ax.set_title("Fan favourites the stats can't explain — and the Pokémon that underwhelm")
    subtitle(ax, "PokéAPI model (B); species with ≥ 3 cards. Descriptive only: not evidence of mispricing or future returns")
    ax.grid(axis="y", visible=False)
    footer(fig, "Source: CardPulse M2 database + PokéAPI. Residuals come from folds in which the species was never seen in training.")
    save(fig, OUT, "chart_species_residuals")


if __name__ == "__main__":
    main()
