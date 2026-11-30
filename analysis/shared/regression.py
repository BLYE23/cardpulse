"""OLS with species-clustered standard errors (moved verbatim from the exploratory Insight 10 script, which is not
part of this module). Used by insight_02_price_fundamentals/valuation_model.py for the generation-premium
robustness checks."""
import numpy as np
import pandas as pd


def ols_cluster(df, feats):
    X = pd.get_dummies(df[feats], drop_first=True).astype(float)
    S = pd.get_dummies(df.stratum, drop_first=True).astype(float)
    A = pd.concat([X, S], axis=1)
    A.insert(0, "const", 1.0)
    y = df.ln_price.values
    M = A.values
    b, *_ = np.linalg.lstsq(M, y, rcond=None)
    e = y - M @ b
    XtXi = np.linalg.pinv(M.T @ M)
    meat = np.zeros((M.shape[1],) * 2)
    for _, idx in df.reset_index(drop=True).groupby("dex_id").groups.items():
        sc = M[idx].T @ e[idx]
        meat += np.outer(sc, sc)
    G, (n, k) = df.dex_id.nunique(), M.shape
    V = XtXi @ meat @ XtXi * G / (G - 1) * (n - 1) / (n - k)
    se = np.sqrt(np.diag(V))
    r = pd.DataFrame({"coef": b, "se_cluster": se, "t": b / se, "multiplier": np.exp(b)}, index=A.columns)
    return r.loc[[c for c in A.columns if c not in S.columns and c != "const"]]
