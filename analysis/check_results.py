"""Check the outputs of analysis/run_all.py.

    python analysis/check_results.py                       # auto: presentation checks only for 2026-11-29
    python analysis/check_results.py --mode general        # consistency checks only (any analysis date)
    python analysis/check_results.py --mode presentation   # also require the presentation's numbers

Two groups of checks:
* General (any database, any analysis date): every insight used the same analysis date; no date after it was
  used; Insights 08 and 09 use the monthly 8th-of-month grid plus the analysis date as their latest point;
  results are finite and in range.
* Presentation (analysis date 2026-11-29 = REFERENCE_AS_OF): the 37 headline numbers shown in the final
  presentation. They are reproduced exactly only from the original 2026-11-29 database; see the README.

Prints one line per check and exits non-zero if any check fails.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent / "shared"))
from common import OUTPUT, REFERENCE_AS_OF  # noqa: E402

FOLDERS = ["insight_02_generation_premium", "insight_02e_valuation_model", "insight_08_news_events",
           "insight_09_set_lifecycles"]
FAIL = []


def check(label, got, want, tol):
    ok = abs(got - want) <= tol
    print(f"{'PASS' if ok else 'FAIL'}  {label}: {got:.4f} (presentation {want})")
    if not ok:
        FAIL.append(label)


def ok(label, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}  {label}{': ' + str(detail) if detail != '' else ''}")
    if not cond:
        FAIL.append(label)


def load(sub, name="numbers.json"):
    p = OUTPUT / sub / name
    if not p.exists():
        sys.exit(f"missing {p}: run analysis/run_all.py first")
    return json.loads(p.read_text()) if name.endswith(".json") else pd.read_csv(p)


def general_checks():
    """Checks that hold for any database and analysis date. Returns the analysis date."""
    dates = {f: load(f, "analysis_date.json")["as_of"] for f in FOLDERS}
    as_of = dates[FOLDERS[0]]
    ok("all insights used one analysis date", len(set(dates.values())) == 1, dates if len(set(dates.values())) > 1 else as_of)
    on_grid = lambda d: d[8:] == "08" or d == as_of  # noqa: E731

    n = load("insight_02_generation_premium")
    ok("02 numbers.json as_of = analysis date", n["as_of"] == as_of, n["as_of"])
    ok("02 main sample has cards", n["main_sample_cards"] > 0, n["main_sample_cards"])
    ok("02 pooled ratio finite and positive", math.isfinite(n["pooled"]["ratio"]) and n["pooled"]["ratio"] > 0,
       round(n["pooled"]["ratio"], 4))

    e = load("insight_02e_valuation_model")
    r2 = [m["oos_r2"] for m in e["models"] if m["learner"] == "ridge"]
    ok("02E ridge held-out R² between 0 and 1", all(0 < r < 1 for r in r2), [round(r, 3) for r in r2])

    E = load("insight_08_news_events", "event_study_results.csv")
    used = set(E.pre_date.dropna()) | set(E.post_date.dropna())
    ok("08 event-study rows", len(E) > 0, len(E))
    ok("08 no window ends after the analysis date", max(used) <= as_of, max(used))
    ok("08 windows use only the monthly grid + analysis date", all(map(on_grid, used)),
       sorted(d for d in used if not on_grid(d)) or "")
    p = E.placebo_p_two_sided.dropna()
    ok("08 placebo p-values in [0, 1]", p.between(0, 1).all(), f"{len(p)} values")
    P = load("insight_08_news_events", "data_eeveelution_relative_path.csv")
    path_dates = list(P.start) + [P.end.iloc[-1]]
    ok("08 Eeveelution path ends on the analysis date", P.end.iloc[-1] == as_of, P.end.iloc[-1])
    ok("08 path dates unique, increasing, on the grid",
       path_dates == sorted(set(path_dates)) and all(map(on_grid, path_dates)), f"{len(path_dates)} dates")

    A = load("insight_09_set_lifecycles", "data.csv")
    for s, a in A.groupby("set_id", sort=False):
        d = list(a.price_date)
        ok(f"09 {s}: latest point is the analysis date", d[-1] == as_of, d[-1])
        ok(f"09 {s}: dates unique, increasing, on the grid", d == sorted(set(d)) and all(map(on_grid, d)),
           f"{len(d)} dates")
    return as_of


def presentation_checks():
    """The headline numbers of the final presentation (analysis date 2026-11-29, original database)."""
    # Insight 02 (original): generation premium within set x rarity
    n = load("insight_02_generation_premium")
    era = {r["set_id"]: r["ratio"] for r in n["era_by_set"]}
    check("02 cards in main sample", n["main_sample_cards"], 404, 0)
    check("02 Evolving Skies Gen I–II ÷ VI–IX", era["swsh7"], 1.67, 0.005)
    check("02 Prismatic Evolutions ratio", era["sv08.5"], 1.58, 0.005)
    check("02 Mega Evolution ratio", era["me01"], 1.26, 0.005)
    check("02 pooled ratio", n["pooled"]["ratio"], 1.45, 0.005)
    check("02 pooled 95% CI low", n["pooled"]["ci95"][0], 1.32, 0.005)
    check("02 pooled 95% CI high", n["pooled"]["ci95"][1], 1.64, 0.006)
    check("02 Spearman rho (base stats vs premium)", n["bst_spearman"][0], -0.10, 0.005)

    # Insight 02 Extended: predictive models, ablation, robustness, residuals
    e = load("insight_02e_valuation_model")
    r2 = {m["model"][0]: m["oos_r2"] for m in e["models"] if m["learner"] == "ridge"}
    check("02E held-out R² model A (set × rarity)", r2["A"], 0.882, 0.0005)
    check("02E held-out R² model B (+ Pokémon attributes)", r2["B"], 0.897, 0.0005)
    check("02E held-out R² model C (+ fan-favourite flags)", r2["C"], 0.921, 0.0005)
    abl = {a["attribute_group"]: a["delta_oos_r2_when_removed"] for a in e["ablation"]}
    check("02E ablation: generation (R² points)", abl["generation"] * 100, 1.23, 0.005)
    gs = {g["spec"]: g["gen_I_II_multiplier"] for g in e["generation_specs"]}
    check("02E premium, all Pokémon + controls", gs["+ all Pokémon controls"], 2.15, 0.005)
    check("02E premium, superstars excluded", gs["+ controls, superstars excluded"], 1.56, 0.005)
    check("02E premium, one value per species", gs["one value per species (Gen I–II vs VI–IX, no superstars)"], 1.22, 0.005)
    sp = load("insight_02e_valuation_model", "data_species_residuals.csv").set_index("species")
    check("02E residual Sylveon", sp.loc["sylveon", "resid_x"], 4.87, 0.005)
    check("02E residual Lycanroc", sp.loc["lycanroc", "resid_x"], 0.23, 0.005)

    # Insight 08: 15 event-group comparisons, placebo results
    E = load("insight_08_news_events", "event_study_results.csv")
    M = E[E.spec.str.startswith("main") & (E.n_treated >= 3)]
    check("08 event-group comparisons (main spec, ≥ 3 cards)", len(M), 15, 0)
    check("08 comparisons with placebo p < 0.10", int((M.placebo_p_two_sided < 0.10).sum()), 0, 0)
    check("08 lowest placebo p", M.placebo_p_two_sided.min(), 0.12, 0.005)
    row = lambda eid, g: M[(M.event_id == eid) & M.group_test.str.startswith(g)].iloc[0]  # noqa: E731
    check("08 E05 Eeveelution release window (%)", row("E05", "Eevee").effect_pct * 100, 9.9, 0.05)
    check("08 E05 placebo p", row("E05", "Eevee").placebo_p_two_sided, 0.12, 0.005)
    check("08 E03 announcement (%)", row("E03", "Eevee").effect_pct * 100, 1.7, 0.05)
    check("08 E10 Dragonite line (%)", row("E10", "Dragonite").effect_pct * 100, 5.0, 0.05)
    check("08 E10 placebo p", row("E10", "Dragonite").placebo_p_two_sided, 0.30, 0.005)
    P = load("insight_08_news_events", "data_eeveelution_relative_path.csv")
    check("08 Eeveelution relative gain by 2024-06-08 (%)", P.loc[P.end == "2024-06-08", "cum_rel"].iloc[0] * 100, 50.4, 0.05)

    # Insight 09: fixed-cohort lifecycle and chase vs bulk
    s = load("insight_09_set_lifecycles")["sets"]
    check("09 Prismatic peak month", s["sv08.5"]["peak_month"], 2.66, 0.005)
    check("09 Prismatic peak→trough", s["sv08.5"]["drawdown_from_peak_to_trough_pct"], -0.476, 0.0005)
    check("09 Prismatic first→latest", s["sv08.5"]["latest_vs_first_pct"], -0.408, 0.0005)
    check("09 Mega Evolution first→latest", s["me01"]["latest_vs_first_pct"], -0.637, 0.0005)
    check("09 151 peak month", s["sv03.5"]["peak_month"], 29.5, 0.005)
    check("09 151 first→latest", s["sv03.5"]["latest_vs_first_pct"], 0.772, 0.0005)
    check("09 Prismatic chase cards first→latest", s["sv08.5"]["chase_latest_vs_first_pct"], -0.406, 0.0005)
    check("09 Prismatic bulk median first→latest", s["sv08.5"]["bulk_median_latest_vs_first_pct"], 0.764, 0.0005)
    check("09 Mega Evolution chase cards first→latest", s["me01"]["chase_latest_vs_first_pct"], -0.657, 0.0005)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["auto", "general", "presentation"], default="auto",
                    help=f"auto (default): presentation checks only when the analysis date is {REFERENCE_AS_OF}")
    mode = ap.parse_args().mode
    print("General checks")
    as_of = general_checks()
    run_presentation = mode == "presentation" or (mode == "auto" and as_of == REFERENCE_AS_OF)
    if run_presentation:
        print(f"\nPresentation checks (reference analysis date {REFERENCE_AS_OF}; outputs use {as_of})")
        if as_of != REFERENCE_AS_OF:
            ok(f"analysis date is the presentation's {REFERENCE_AS_OF}", False, as_of)
        presentation_checks()
    else:
        print(f"\nPresentation checks skipped: analysis date {as_of}, not {REFERENCE_AS_OF}. To reproduce the "
              f"presentation, run with --as-of {REFERENCE_AS_OF} on the original database (see README).")
    print(f"\n{'All checks passed' if not FAIL else f'{len(FAIL)} check(s) failed: ' + '; '.join(FAIL)}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
