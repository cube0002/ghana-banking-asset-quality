"""Run stationarity and one-break diagnostics for the monthly ARDL baseline."""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import adfuller, kpss, zivot_andrews

ROOT = Path(__file__).resolve().parents[1]
RAW_FILE = ROOT / "data" / "raw" / "data_first.csv"
OUT = ROOT / "artifacts" / "actual_ardl_predictive_backtest"
OUT.mkdir(parents=True, exist_ok=True)

DATE_COL = "Name of Series"
NPL = "Non Performing Loan Ratio"
POLICY = "Monetary Policy Rate (%)"
CPI = "Consumer Price Index, All Items"
FX = "USD Exchange Rate, monthly averages"


def test_series(name: str, series: pd.Series, transformation: str) -> dict:
    values = series.dropna().astype(float)
    if len(values) < 40:
        raise ValueError(f"Too few observations for {name} ({transformation}): {len(values)}")
    adf = adfuller(values, regression="c", autolag="AIC")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        kp = kpss(values, regression="c", nlags="auto")
    za = zivot_andrews(values, regression="c", autolag="AIC")
    return {
        "variable": name,
        "transformation": transformation,
        "n": int(len(values)),
        "start": str(values.index[0]),
        "end": str(values.index[-1]),
        "adf_statistic": float(adf[0]),
        "adf_pvalue": float(adf[1]),
        "adf_lags": int(adf[2]),
        "kpss_statistic": float(kp[0]),
        "kpss_pvalue": float(kp[1]),
        "kpss_lags": int(kp[2]),
        "zivot_andrews_statistic": float(za[0]),
        "zivot_andrews_pvalue": float(za[1]),
        "zivot_andrews_critical_values": {
            str(k): float(v) for k, v in za[2].items()
        },
        "zivot_andrews_lags": int(za[3]),
        "zivot_andrews_break_index": int(za[4]),
        "zivot_andrews_break_date": str(values.index[int(za[4])]),
        "interpretation_note": (
            "ADF and Zivot-Andrews null: unit root; KPSS null: level stationarity. "
            "Zivot-Andrews allows one endogenous break in the intercept."
        ),
    }


def main() -> None:
    raw = pd.read_csv(RAW_FILE)
    raw["date"] = pd.to_datetime(raw[DATE_COL], format="%d/%m/%Y", errors="coerce")
    raw = raw.loc[raw["date"].notna()].copy()
    for col in (NPL, POLICY, CPI, FX):
        raw[col] = pd.to_numeric(raw[col], errors="coerce")
    raw = raw.sort_values("date").drop_duplicates("date").set_index("date")
    if raw[[NPL, POLICY, CPI, FX]].isna().any().any():
        raise ValueError("Missing observations found in required diagnostic series.")
    if (raw[[CPI, FX]] <= 0).any().any():
        raise ValueError("CPI and FX must be positive to calculate log changes.")

    # Original macro levels are included separately because an ECM/bounds
    # specification must be assessed in economically meaningful levels.
    series = {
        "npl_ratio": raw[NPL],
        "log_cpi_level": np.log(raw[CPI]),
        "log_exchange_rate_level": np.log(raw[FX]),
        "policy_rate_level": raw[POLICY],
        "monthly_inflation_pct": 100.0 * np.log(raw[CPI]).diff(),
        "cedi_depreciation_pct": 100.0 * np.log(raw[FX]).diff(),
        "policy_rate_change_pp": raw[POLICY].diff(),
    }
    rows = []
    for name, values in series.items():
        rows.append(test_series(name, values, "level_or_model_scale"))
        rows.append(test_series(name, values.diff(), "first_difference_of_model_scale"))

    results = pd.DataFrame(rows)
    results.to_csv(OUT / "ardl_specification_diagnostics.csv", index=False)
    report = {
        "purpose": "Assess integration order and a possible single endogenous intercept break before changing the ARDL specification.",
        "sample_start": str(raw.index.min().date()),
        "sample_end": str(raw.index.max().date()),
        "n_months": int(len(raw)),
        "tests": {
            "ADF": "Null hypothesis is a unit root; rejection supports stationarity.",
            "KPSS": "Null hypothesis is level stationarity; rejection is evidence against stationarity.",
            "Zivot-Andrews": "Null hypothesis is a unit root with one endogenous intercept break; rejection supports trend stationarity with one break.",
        },
        "cautions": [
            "Unit-root tests have limited power in short samples and can disagree.",
            "The one-break Zivot-Andrews test does not rule out multiple breaks or changing volatility.",
            "A break date is a statistical candidate, not proof of an economic event.",
            "Do not infer cointegration from these tests alone; test a levels relationship only if the variables' integration orders justify it.",
        ],
        "results_file": "ardl_specification_diagnostics.csv",
    }
    (OUT / "ardl_specification_diagnostics.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print(results[[
        "variable", "transformation", "n", "adf_pvalue",
        "kpss_pvalue", "zivot_andrews_pvalue", "zivot_andrews_break_date",
    ]].to_string(index=False))


if __name__ == "__main__":
    main()
