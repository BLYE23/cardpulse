"""Run the analyses behind the final presentation (read-only on data/cardpulse.db).

    python analysis/run_all.py                          # all selected insights: 02 (+02E), 08, 09
    python analysis/run_all.py --insight 08             # one insight (02, 08 or 09; repeatable)
    python analysis/run_all.py --as-of 2026-11-29       # fix the analysis date (default: latest US price date)

Outputs go to analysis/output/<insight>/ (git-ignored): CSV tables, numbers.json, analysis_date.json and charts
(PNG + SVG). All insights in one run use the same analysis date.
"""
import argparse
import os
import runpy
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "shared"))
from common import AS_OF_ENV, DB_PATH, OUTPUT, analysis_date  # noqa: E402

STEPS = {
    "02": ["insight_02_price_fundamentals/generation_premium.py",   # original Insight 02
           "insight_02_price_fundamentals/valuation_model.py"],     # Insight 02 Extended
    "08": ["insight_08_news_events/event_study.py",                 # all event x group tests
           "insight_08_news_events/eeveelution_and_charts.py"],
    "09": ["insight_09_set_lifecycles/set_lifecycle.py"],
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--insight", action="append", choices=sorted(STEPS), help="run only this insight (repeatable)")
    ap.add_argument("--as-of", metavar="YYYY-MM-DD",
                    help="analysis date: the latest snapshot used; later prices are ignored "
                         f"(default: ${AS_OF_ENV} if set, else the latest US price date in the database)")
    args = ap.parse_args()
    print(f"Database: {DB_PATH}")
    os.environ[AS_OF_ENV] = analysis_date()   # validated once; every step uses this same date
    for key in args.insight or sorted(STEPS):
        for step in STEPS[key]:
            print(f"\n=== Insight {key}: {step} ===", flush=True)
            t0 = time.time()
            runpy.run_path(str(HERE / step), run_name="__main__")
            print(f"--- done in {time.time() - t0:.0f}s")
    print(f"\nOutputs: {OUTPUT}")


if __name__ == "__main__":
    sys.exit(main())
