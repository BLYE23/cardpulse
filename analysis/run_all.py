"""Run the analyses behind the final presentation (read-only on data/cardpulse.db).

    python analysis/run_all.py                 # all selected insights: 02 (+02E), 08, 09
    python analysis/run_all.py --insight 08    # one insight (02, 08 or 09; repeatable)

Outputs go to analysis/output/<insight>/ (git-ignored): CSV tables, numbers.json and charts (PNG + SVG).
"""
import argparse
import runpy
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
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
    args = ap.parse_args()
    for key in args.insight or sorted(STEPS):
        for step in STEPS[key]:
            print(f"\n=== Insight {key}: {step} ===", flush=True)
            t0 = time.time()
            runpy.run_path(str(HERE / step), run_name="__main__")
            print(f"--- done in {time.time() - t0:.0f}s")
    print(f"\nOutputs: {HERE / 'output'}")


if __name__ == "__main__":
    sys.exit(main())
