"""Exploratory event-study engine for monthly card prices (read-only on the DB).

Design (documented in Round2_Data_Insights_Report.md):
* Observation dates: the monthly tcgcsv snapshots (8th of each month, from 2024-02-08) before the analysis date,
  plus the analysis date itself (common.snapshot_grid; for the presentation: 2024-02-08 .. 2026-11-08 + 2026-11-29).
  Daily points in between are not used, so every window has monthly resolution.
* Event window: pre = last snapshot strictly BEFORE the event date; post = first snapshot ON/AFTER it.
  A one-month window therefore contains the event somewhere inside it; we never claim a daily reaction.
  Horizon +1 extends the post date by one more month (persistence check).
* Statistic ("matched abnormal return"): within each set x rarity stratum holding at least one treated and
  one control card, (mean treated log return) - (mean control log return); strata averaged with treated-count
  weights. Cards must be priced at both dates and (main spec) worth >= $1 at the pre date.
* 95% CI: 2,000-draw bootstrap resampling Pokémon species (clusters) within treated and control groups.
* Pre-trend: the same statistic over the window immediately before the event window.
* Placebo: the same statistic for every other one-month window of the panel; empirical two-sided
  p = share of placebo windows with |effect| >= |event effect|. With ~33 windows the smallest attainable
  p is ~0.03, so these are exploratory, not confirmatory, tests.
"""
import numpy as np
import pandas as pd

from common import snapshot_grid

RNG = np.random.default_rng(20261129)


def snapshot_dates(wide, as_of=None):
    """Monthly 8th-of-month dates before the analysis date, then the analysis date (see common.snapshot_grid)."""
    return snapshot_grid(wide.columns, as_of)


def window_for(event_date, dates, horizon=0):
    pre = [d for d in dates if d < event_date]
    post = [d for d in dates if d >= event_date]
    if not pre or len(post) <= horizon:
        return None, None
    return pre[-1], post[horizon]


def matched_effect(wide, meta, treated, control, d0, d1, min_price=1.0, return_parts=False):
    """meta: DataFrame indexed by card_id with columns stratum, dex_id. treated/control: boolean Series."""
    X = wide[[d0, d1]].dropna()
    X = X[X[d0] >= min_price]
    m = meta.loc[meta.index.intersection(X.index)].copy()
    m["lr"] = np.log(X.loc[m.index, d1] / X.loc[m.index, d0])
    m["is_t"] = treated.reindex(m.index).fillna(False).astype(bool)
    m["is_c"] = control.reindex(m.index).fillna(False).astype(bool)
    m = m[m.is_t | m.is_c]
    parts = []
    for s, g in m.groupby("stratum"):
        t, c = g[g.is_t], g[g.is_c]
        if len(t) and len(c):
            parts.append((s, len(t), len(c), t.lr.mean() - c.lr.mean(), t.lr.mean(), c.lr.mean()))
    P = pd.DataFrame(parts, columns=["stratum", "n_t", "n_c", "diff", "t_mean", "c_mean"])
    if P.empty:
        return (np.nan, 0, 0, (None, None)) if return_parts else (np.nan, 0, 0)
    eff = float(np.average(P["diff"], weights=P.n_t))
    used = m[m.stratum.isin(P.stratum)]
    out = (eff, int(P.n_t.sum()), int(P.n_c.sum()))
    return (*out, (P, used)) if return_parts else out


def bootstrap_ci(used, draws=2000):
    """Cluster bootstrap by species (dex_id; Trainer cards get their own card-level cluster)."""
    used = used.copy()
    used["cl"] = used.dex_id.fillna(-1).astype(int).astype(str)
    used.loc[used.cl == "-1", "cl"] = used.index[used.cl == "-1"]
    t_cl = used[used.is_t].cl.unique()
    c_cl = used[used.is_c].cl.unique()
    groups = {k: g for k, g in used.groupby("cl")}
    vals = []
    for _ in range(draws):
        samp = pd.concat([groups[k] for k in RNG.choice(t_cl, len(t_cl))] +
                         [groups[k] for k in RNG.choice(c_cl, len(c_cl))])
        diffs, w = [], []
        for s, g in samp.groupby("stratum"):
            t, c = g[g.is_t], g[g.is_c]
            if len(t) and len(c):
                diffs.append(t.lr.mean() - c.lr.mean())
                w.append(len(t))
        if w:
            vals.append(np.average(diffs, weights=w))
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def placebo(wide, meta, treated, control, dates, exclude, min_price=1.0):
    out = []
    for a, b in zip(dates[:-1], dates[1:]):
        if (a, b) in exclude:
            continue
        e, nt, nc = matched_effect(wide, meta, treated, control, a, b, min_price)
        if nt >= 3 and nc >= 3 and not np.isnan(e):
            out.append({"start": a, "end": b, "effect": e, "n_t": nt, "n_c": nc})
    return pd.DataFrame(out)


def run_event(wide, meta, ev, treated, control, dates, min_price=1.0, boot=True):
    d0, d1 = window_for(ev["event_date"], dates)
    if d0 is None:
        return None
    eff, nt, nc, (P, used) = matched_effect(wide, meta, treated, control, d0, d1, min_price, return_parts=True)
    res = {"event_id": ev["event_id"], "event": ev["event"], "event_date": ev["event_date"],
           "group_test": ev["group_label"], "pre_date": d0, "post_date": d1,
           "n_treated": nt, "n_control": nc, "n_strata": 0 if P is None else len(P),
           "effect_log": eff, "effect_pct": np.expm1(eff) if not np.isnan(eff) else np.nan}
    if nt < 3 or nc < 3:
        res["note"] = "too few matched cards"
        return res
    if boot:
        lo, hi = bootstrap_ci(used)
        res.update(ci_low_pct=np.expm1(lo), ci_high_pct=np.expm1(hi))
    i = dates.index(d0)
    if i > 0:
        pe, pnt, pnc = matched_effect(wide, meta, treated, control, dates[i - 1], d0, min_price)
        res.update(pretrend_pct=np.expm1(pe), pretrend_window=f"{dates[i-1]}→{d0}")
    j = dates.index(d1)
    if j + 1 < len(dates):
        h, _, _ = matched_effect(wide, meta, treated, control, d0, dates[j + 1], min_price)
        res.update(horizon2_pct=np.expm1(h), horizon2_window=f"{d0}→{dates[j+1]}")
    pl = placebo(wide, meta, treated, control, dates, {(d0, d1)}, min_price)
    if len(pl):
        res.update(placebo_windows=len(pl), placebo_sd_pct=float(np.expm1(pl.effect).std()),
                   placebo_p_two_sided=float((pl.effect.abs() >= abs(eff)).mean()),
                   placebo_rank_pct=float((pl.effect < eff).mean()))
    return res
