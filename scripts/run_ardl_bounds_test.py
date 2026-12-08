"""Run finite-sample ARDL bounds tests on the original monthly series.

The specification is a levels relationship between the NPL ratio and
log(CPI), log(GHS/USD), and the monetary policy rate. This is a screening
exercise, not evidence of causality. Bounds tests are not valid if any
included variable is I(2); integration diagnostics must be reviewed first.
"""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.tsa.ardl import UECM
from statsmodels.stats.diagnostic import acorr_ljungbox, het_arch, het_breuschpagan
from statsmodels.stats.stattools import jarque_bera

ROOT = Path(__file__).resolve().parents[1]
RAW_FILE = ROOT / "data" / "raw" / "data_first.csv"
OUT = ROOT / "artifacts" / "actual_ardl_predictive_backtest"
OUT.mkdir(parents=True, exist_ok=True)

DATE_COL = "Name of Series"
NPL = "Non Performing Loan Ratio"
POLICY = "Monetary Policy Rate (%)"
CPI = "Consumer Price Index, All Items"
FX = "USD Exchange Rate, monthly averages"


def main() -> None:
    raw = pd.read_csv(RAW_FILE)
    raw["date"] = pd.to_datetime(raw[DATE_COL], format="%d/%m/%Y", errors="coerce")
    raw = raw.loc[raw["date"].notna()].copy()
    for col in (NPL, POLICY, CPI, FX):
        raw[col] = pd.to_numeric(raw[col], errors="coerce")
    raw = raw.sort_values("date").drop_duplicates("date").set_index("date")
    if raw[[NPL, POLICY, CPI, FX]].isna().any().any():
        raise ValueError("Missing observations found in bounds-test variables.")
    if (raw[[CPI, FX]] <= 0).any().any():
        raise ValueError("CPI and FX must be positive before taking logarithms.")

    y = raw[NPL].astype(float).rename("npl_ratio")
    x = pd.DataFrame({
        "log_cpi": np.log(raw[CPI].astype(float)),
        "log_exchange_rate": np.log(raw[FX].astype(float)),
        "policy_rate": raw[POLICY].astype(float),
    }, index=raw.index)
    data = pd.concat([y, x], axis=1).dropna()
    data.index = pd.DatetimeIndex(data.index, freq="MS")

    # Case 3: unrestricted intercept, no deterministic trend. A common
    # parsimonious lag design is assessed at p=1,2,3 for the NPL equation;
    # each long-run regressor receives one lagged difference term.
    rows = []
    detail = {}
    common_hold_back = 3
    for p in (1, 2, 3):
        model = UECM(
            endog=data["npl_ratio"],
            lags=p,
            exog=data[["log_cpi", "log_exchange_rate", "policy_rate"]],
            order=1,
            trend="c",
            hold_back=common_hold_back,
        )
        fitted = model.fit()
        result = fitted.bounds_test(
            case=3,
            asymptotic=False,
            nsim=20000,
            rng=20261208 + p,
        )
        critical = result.critical_values
        pvalues = result.pvalue
        # Explicit residual checks: ARDLResults.test_serial_correlation has
        # version-dependent output layouts; use the standard diagnostic APIs.
        lb = acorr_ljungbox(fitted.resid, lags=[12, 24], return_df=True)
        # Use the fitted conditional mean as the variance auxiliary regressor.
        # The full internal ARDL design matrix can be rank-deficient, making
        # the standard Breusch-Pagan auxiliary regression unreliable.
        bp = het_breuschpagan(
            fitted.resid,
            np.column_stack([np.ones(len(fitted.resid)), np.asarray(fitted.fittedvalues)]),
        )
        arch_stat, arch_pvalue, _, _ = het_arch(fitted.resid, nlags=12)
        jb_stat, jb_pvalue, _, _ = jarque_bera(fitted.resid)
        row = {
            "npl_lags": p,
            "exog_lags": 1,
            "nobs": int(fitted.nobs),
            "aic": float(fitted.aic),
            "bic": float(fitted.bic),
            "bounds_f_statistic": float(result.statistic),
            "lower_pvalue": float(pvalues.iloc[0]),
            "upper_pvalue": float(pvalues.iloc[1]),
            "critical_90_lower": float(critical.loc[90.0, "lower"]),
            "critical_90_upper": float(critical.loc[90.0, "upper"]),
            "critical_95_lower": float(critical.loc[95.0, "lower"]),
            "critical_95_upper": float(critical.loc[95.0, "upper"]),
            "critical_99_lower": float(critical.loc[99.0, "lower"]),
            "critical_99_upper": float(critical.loc[99.0, "upper"]),
            "error_correction_y_lag1": float(fitted.params.get("npl_ratio.L1", np.nan)),
            "ljung_box_pvalue_lag12": float(lb.loc[12, "lb_pvalue"]),
            "ljung_box_pvalue_lag24": float(lb.loc[24, "lb_pvalue"]),
            "breusch_pagan_fitted_mean_pvalue": float(bp[1]),
            "arch_lm_pvalue_lag12": float(arch_pvalue),
            "jarque_bera_pvalue": float(jb_pvalue),
        }
        rows.append(row)
        detail[str(p)] = {
            "model_summary": str(fitted.summary()),
            "bounds_null": result.null,
            "bounds_alternative": result.alternative,
            "critical_values": critical.to_dict(),
            "pvalues": pvalues.to_dict(),
        }

    results = pd.DataFrame(rows)
    results.to_csv(OUT / "ardl_bounds_test_results.csv", index=False)
    report = {
        "sample_start": str(data.index.min().date()),
        "sample_end": str(data.index.max().date()),
        "n_observations": int(len(data)),
        "dependent_variable": "NPL ratio",
        "long_run_regressors": ["log(CPI)", "log(GHS/USD)", "policy rate level"],
        "deterministic_case": 3,
        "lag_sensitivity": [1, 2, 3],
        "common_hold_back": common_hold_back,
        "critical_values": "Finite-sample simulated bounds; 20,000 simulations per lag specification; homoskedastic null simulation.",
        "interpretation": (
            "For each F-statistic, below the lower bound indicates no levels "
            "relationship; above the upper bound indicates evidence of a levels "
            "relationship; between bounds is inconclusive. The bounds test does "
            "not establish causality. Interpret alongside integration tests, "
            "residual diagnostics, structural-break sensitivity and economic theory."
        ),
        "results_file": "ardl_bounds_test_results.csv",
        "models": detail,
    }
    (OUT / "ardl_bounds_test_results.json").write_text(json.dumps(report, indent=2))
    print(results.to_string(index=False))
    print("\n" + json.dumps({k: v for k, v in report.items() if k != "models"}, indent=2))


if __name__ == "__main__":
    main()
