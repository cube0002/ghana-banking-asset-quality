"""Run the actual-data monthly ARDL predictive backtest.

This is a fixed, transparent baseline specification, not an automatic model
selection exercise. Quarterly GDP is deliberately excluded. M2+ is audited
but excluded from the baseline because the archived monthly source contains
repeated, unusually large September discontinuities that require reconciliation.
"""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import adfuller, kpss

from ghana_banking.modeling import expanding_window_ardl_predictive_backtest


ROOT = Path(__file__).resolve().parents[1]
RAW_FILE = ROOT / "data" / "raw" / "data_first.csv"
OUT = ROOT / "artifacts" / "actual_ardl_predictive_backtest"
OUT.mkdir(parents=True, exist_ok=True)

DATE_COL = "Name of Series"
NPL = "Non Performing Loan Ratio"
POLICY = "Monetary Policy Rate (%)"
CPI = "Consumer Price Index, All Items"
FX = "USD Exchange Rate, monthly averages"
M2 = "Total Liquidity (M2+)"


def stationarity_diagnostics(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name in frame.columns:
        series = frame[name].dropna().astype(float)
        adf = adfuller(series, regression="c", autolag="AIC")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            kp = kpss(series, regression="c", nlags="auto")
        rows.append({
            "variable": name,
            "n": int(len(series)),
            "start": str(series.index[0]),
            "end": str(series.index[-1]),
            "adf_statistic": float(adf[0]),
            "adf_pvalue": float(adf[1]),
            "adf_lags": int(adf[2]),
            "kpss_statistic": float(kp[0]),
            "kpss_pvalue": float(kp[1]),
            "kpss_lags": int(kp[2]),
        })
    return pd.DataFrame(rows)


def main() -> None:
    if not RAW_FILE.exists():
        raise FileNotFoundError(f"Expected archived source file: {RAW_FILE}")

    raw = pd.read_csv(RAW_FILE)
    if DATE_COL not in raw:
        raise ValueError(f"Missing date field {DATE_COL!r}")
    raw["date"] = pd.to_datetime(raw[DATE_COL], format="%d/%m/%Y", errors="coerce")
    raw = raw.loc[raw["date"].notna()].copy()
    required = [NPL, POLICY, CPI, FX, M2]
    missing = [c for c in required if c not in raw.columns]
    if missing:
        raise ValueError(f"Missing expected source columns: {missing}")
    for col in required:
        raw[col] = pd.to_numeric(raw[col], errors="coerce")
    raw = raw.sort_values("date").drop_duplicates("date").set_index("date")
    raw.index.name = "date"

    expected_index = pd.date_range(raw.index.min(), raw.index.max(), freq="MS")
    if not raw.index.equals(expected_index):
        missing_months = expected_index.difference(raw.index)
        raise ValueError(
            "The monthly source is not a complete month-start sequence; "
            f"missing dates: {[str(x.date()) for x in missing_months]}"
        )

    if (raw[[CPI, FX]] <= 0).any().any():
        raise ValueError("CPI and exchange-rate series must be positive for log changes.")

    # M2+ is retained in the audit output, not silently repaired or modelled.
    m2_growth = 100.0 * np.log(raw[M2] / raw[M2].shift(1))
    m2_audit = pd.DataFrame({
        "m2_level": raw[M2],
        "m2_log_growth_pct": m2_growth,
        "large_absolute_monthly_change_over_20pct": m2_growth.abs() > 20.0,
    })
    m2_audit.to_csv(OUT / "m2_quality_audit.csv")

    # The transformations follow the research protocol:
    # CPI and FX become monthly log changes; policy rate becomes pp change.
    # This avoids putting trending raw levels into the macro VAR.
    model = pd.DataFrame(index=raw.index)
    model["npl_ratio"] = raw[NPL]
    model["monthly_inflation_pct"] = 100.0 * np.log(raw[CPI]).diff()
    model["cedi_depreciation_pct"] = 100.0 * np.log(raw[FX]).diff()
    model["policy_rate_change_pp"] = raw[POLICY].diff()
    model = model.replace([np.inf, -np.inf], np.nan).dropna()

    if model.isna().any().any() or not np.isfinite(model.to_numpy()).all():
        raise ValueError("Model dataset contains missing or non-finite observations.")
    if len(model) < 126:
        raise ValueError(
            f"Only {len(model)} usable monthly observations; at least 126 are required."
        )

    diagnostics = stationarity_diagnostics(
        model[["npl_ratio", "monthly_inflation_pct",
               "cedi_depreciation_pct", "policy_rate_change_pp"]]
    )
    diagnostics.to_csv(OUT / "stationarity_diagnostics.csv", index=False)

    # Fixed parsimonious baseline; no lag search is performed inside the
    # backtest. 120 months are reserved for the first estimation window.
    result = expanding_window_ardl_predictive_backtest(
        data=model,
        dependent_variable="npl_ratio",
        regressors=[
            "monthly_inflation_pct",
            "cedi_depreciation_pct",
            "policy_rate_change_pp",
        ],
        ar_lags=2,
        distributed_lags=1,
        initial_window=120,
        macro_var_lag_order=1,
        horizons=(1, 3, 6),
        interval_levels=(0.80, 0.90, 0.95),
        step=1,
        integrated_variables=(),
        trend="c",
        benchmark_ar_lags=2,
        draws=500,
        macro_block_length=3,
        npl_block_length=3,
        seed=20261201,
    )

    pd.DataFrame(result.metrics).to_csv(OUT / "metrics.csv", index=False)
    pd.DataFrame(result.forecast_records).to_csv(
        OUT / "forecast_records.csv", index=False
    )
    pd.DataFrame(result.macro_forecast_records).to_csv(
        OUT / "macro_forecast_records.csv", index=False
    )

    metadata = {
        "project": "Ghana Banking Asset Quality",
        "specification": "monthly ARDL(2) with one lag for each macro regressor; VAR(1) macro forecast",
        "sample_start": str(model.index.min().date()),
        "sample_end": str(model.index.max().date()),
        "n_observations": int(len(model)),
        "initial_window": 120,
        "forecast_origins": int(result.forecast_origins),
        "horizons_months": [1, 3, 6],
        "interval_levels": [0.80, 0.90, 0.95],
        "draws_per_origin": 500,
        "macro_block_length": 3,
        "npl_block_length": 3,
        "dependent_variable": NPL,
        "regressors": [
            "100 * diff(log(CPI))",
            "100 * diff(log(GHS per USD))",
            "diff(policy rate in percentage points)",
        ],
        "excluded": {
            "quarterly_GDP": "Excluded from monthly model; no interpolation treated as observed monthly GDP.",
            "M2+": "Audited but excluded pending reconciliation of repeated large September discontinuities in the archived monthly series.",
            "CAR_ROA_gold": "Excluded from this parsimonious baseline; potential simultaneity or measurement issues.",
        },
        "uncertainty_scope": result.uncertainty_scope,
        "interpretation": (
            "Predictive evaluation only. Fixed transformations and lag orders; "
            "no causal interpretation, no automatic model selection, and no "
            "real-time data-vintage reconstruction."
        ),
        "stationarity_diagnostics_file": "stationarity_diagnostics.csv",
        "m2_quality_audit_file": "m2_quality_audit.csv",
    }
    (OUT / "metadata.json").write_text(json.dumps(metadata, indent=2))
    print(json.dumps(metadata, indent=2))
    print("\nBACKTEST METRICS")
    print(pd.DataFrame(result.metrics).to_string(index=False))


if __name__ == "__main__":
    main()
