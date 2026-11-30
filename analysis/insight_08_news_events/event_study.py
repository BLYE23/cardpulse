"""Run every event x group test listed in inputs/news_event_timeline.csv and write event_study_results.csv.

All tests are reported, including null and contradictory ones (no cherry-picking).
Main spec: cards worth >= $1 at the pre-event snapshot; sensitivity: all cards (min_price = 0.01).
Run:  python analysis/insight_08_news_events/event_study.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "shared"))
from insight_data import *  # noqa: E402,F401,F403
from event_engine import run_event, snapshot_dates  # noqa: E402

ORIGINAL_MEGA = {3, 6, 9, 15, 18, 65, 80, 94, 115, 127, 130, 142, 150, 181, 208, 212, 214, 229, 248, 254, 257, 260,
                 282, 302, 303, 306, 308, 310, 319, 323, 334, 354, 359, 362, 373, 376, 380, 381, 384, 428, 445,
                 448, 460, 475, 531, 719}  # the 46 Megas of X/Y + ORAS (2013-14), by species


def main():
    W = card_history()                       # prices up to the analysis date
    dates = snapshot_dates(W)                # monthly 8th-of-month grid + the analysis date
    d = load_cards()
    meta = d.set_index("card_id")[["stratum", "dex_id", "set_id", "category", "generation_num", "mega_capable",
                                    "eeveelution", "species"]]
    pk = meta.category.eq("Pokemon")
    older = ~meta.set_id.isin(["sv08.5", "me01"])          # sets that existed before the 2025 launches
    not_me = meta.set_id.ne("me01")
    eev = meta.eeveelution.fillna(False).astype(bool)
    mega = meta.mega_capable.fillna(False).astype(bool)
    gen1 = meta.generation_num.eq(1)
    newmega = mega & ~meta.dex_id.isin(ORIGINAL_MEGA)
    origmega = mega & meta.dex_id.isin(ORIGINAL_MEGA)
    pocket3 = meta.dex_id.isin([6, 25, 150])
    gardlu = meta.species.isin(["ralts", "kirlia", "gardevoir", "riolu", "lucario"])
    dragonite = meta.species.isin(["dratini", "dragonair", "dragonite"])
    classic = pd.Series(meta.index.isin(["base1-4", "base1-58"]), index=meta.index)
    base_other = meta.set_id.eq("base1") & ~classic

    ev = pd.read_csv(INPUTS / "news_event_timeline.csv").set_index("event_id")
    tests = [  # (event_id, group label, treated, control)
        ("E01", "Mega-capable vs other Pokémon", pk & mega, pk & ~mega),
        ("E01", "Gen I vs later-gen Pokémon", pk & gen1, pk & ~gen1),
        ("E02", "Charizard/Mewtwo/Pikachu vs other Gen I", pk & pocket3, pk & gen1 & ~pocket3),
        ("E03", "Eeveelutions vs other Pokémon (older sets)", pk & eev & older, pk & ~eev & older),
        ("E05", "Eeveelutions vs other Pokémon (older sets)", pk & eev & older, pk & ~eev & older),
        ("E06", "Mega-capable vs other Pokémon", pk & mega & not_me, pk & ~mega & not_me),
        ("E06", "Gardevoir/Lucario lines vs other Pokémon", pk & gardlu & not_me, pk & ~gardlu & not_me),
        ("E08", "Mega-capable vs other Pokémon", pk & mega & not_me, pk & ~mega & not_me),
        ("E09", "Mega-capable vs other Pokémon", pk & mega & not_me, pk & ~mega & not_me),
        ("E10", "Dragonite line vs other Pokémon", pk & dragonite, pk & ~dragonite),
        ("E10", "New Z-A Megas vs original Megas", pk & newmega & not_me, pk & origmega & not_me),
        ("E11", "Mega-capable vs other Pokémon (excl. Mega Evolution set)", pk & mega & not_me, pk & ~mega & not_me),
        ("E12", "Mega-capable vs other Pokémon (excl. Mega Evolution set)", pk & mega & not_me, pk & ~mega & not_me),
        ("E12", "New Z-A Megas vs original Megas", pk & newmega & not_me, pk & origmega & not_me),
        ("E13", "Gen I vs later-gen Pokémon", pk & gen1, pk & ~gen1),
        ("E14", "Base Set Charizard & Pikachu vs other Base Set cards", classic, base_other),
        ("E15", "Base Set Charizard & Pikachu vs other Base Set cards", classic, base_other),
        ("E15", "Gen I vs later-gen Pokémon", pk & gen1, pk & ~gen1),
    ]
    rows = []
    for eid, label, T, C in tests:
        e = ev.loc[eid].to_dict() | {"event_id": eid, "group_label": label}
        for mp, spec in [(1.0, "main (>= $1)"), (0.01, "all cards")]:
            r = run_event(W, meta, e, T, C, dates, min_price=mp, boot=(mp == 1.0))
            if r:
                r["spec"] = spec
                rows.append(r)
                print(f"{eid} {label[:45]:45s} {spec:12s} {r['pre_date']}→{r['post_date']} "
                      f"eff={r['effect_pct']*100:+6.1f}% nT={r['n_treated']:3d} nC={r['n_control']:4d} "
                      f"CI=[{r.get('ci_low_pct', np.nan)*100:+.1f},{r.get('ci_high_pct', np.nan)*100:+.1f}] "
                      f"pre={r.get('pretrend_pct', np.nan)*100:+.1f}% h2={r.get('horizon2_pct', np.nan)*100:+.1f}% "
                      f"placebo_p={r.get('placebo_p_two_sided', np.nan):.2f}")
    out = pd.DataFrame(rows)
    cols = ["event_id", "event_date", "event", "group_test", "spec", "pre_date", "post_date", "n_treated", "n_control",
            "n_strata", "effect_pct", "ci_low_pct", "ci_high_pct", "pretrend_window", "pretrend_pct",
            "horizon2_window", "horizon2_pct", "placebo_windows", "placebo_sd_pct", "placebo_p_two_sided",
            "placebo_rank_pct", "note"]
    out = out.reindex(columns=cols)
    for c in [c for c in cols if c.endswith("_pct")]:
        out[c] = out[c].round(4)
    OUT = OUTPUT / "insight_08_news_events"
    OUT.mkdir(parents=True, exist_ok=True)
    record_analysis_date(OUT)
    out.to_csv(OUT / "event_study_results.csv", index=False)
    print(f"wrote {OUT.name}/event_study_results.csv ({len(out)} rows)")


if __name__ == "__main__":
    main()
