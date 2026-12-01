"""Tests for dependence-preserving macro-input uncertainty in ARDL forecasts."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import numpy as np
import pandas as pd
import pytest
from statsmodels.tsa.ardl import ARDL
from statsmodels.tsa.api import VAR

from ghana_banking.modeling import forecast_ardl_macro_uncertainty


def _fit_system(n=180, seed=52):
    rng = np.random.default_rng(seed)
    index = pd.date_range("2010-01-01", periods=n, freq="MS")
    inflation_change = np.zeros(n)
    policy = np.zeros(n)
    for t in range(1, n):
        innovation = rng.multivariate_normal([0.0, 0.0], [[0.025, 0.006], [0.006, 0.04]])
        inflation_change[t] = 0.25 * inflation_change[t - 1] + innovation[0]
        policy[t] = 0.35 * policy[t - 1] + 0.15 * inflation_change[t - 1] + innovation[1]
    inflation = 2.0 + np.cumsum(inflation_change)
    y = np.zeros(n)
    y_innovations = rng.normal(0, 0.08, n)
    for t in range(1, n):
        y[t] = 0.55 * y[t - 1] + 0.12 * inflation[t] + 0.18 * policy[t] + y_innovations[t]
    exog = pd.DataFrame({"inflation": inflation, "policy": policy}, index=index)
    endog = pd.Series(y, index=index, name="npl_ratio")
    transformed = exog.copy()
    transformed["inflation"] = transformed["inflation"].diff()
    transformed = transformed.dropna()
    macro_var = VAR(transformed).fit(1, trend="c")
    ardl = ARDL(endog, lags=1, exog=exog, order=1, trend="c").fit()
    future = pd.date_range(index[-1] + pd.offsets.MonthBegin(1), periods=5, freq="MS")
    baseline = pd.DataFrame({
        "inflation": inflation[-1] + np.cumsum(np.repeat(inflation_change[-1], 5)),
        "policy": np.repeat(policy[-1], 5),
    }, index=future)
    adverse = baseline.copy()
    adverse["policy"] += 0.5
    return ardl, macro_var, exog, {"Baseline": baseline, "Adverse": adverse}


def test_macro_uncertainty_is_reproducible_and_paired():
    fitted, macro_var, historical, scenarios = _fit_system()
    first = forecast_ardl_macro_uncertainty(
        fitted, macro_var, historical, scenarios,
        integrated_variables=["inflation"], draws=300, block_length=3, seed=17,
    )
    second = forecast_ardl_macro_uncertainty(
        fitted, macro_var, historical, scenarios,
        integrated_variables=["inflation"], draws=300, block_length=3, seed=17,
    )
    pd.testing.assert_frame_equal(first, second)
    assert len(first) == 10
    assert set(first["uncertainty_type"]) == {
        "joint VAR macro innovation uncertainty in conditional ARDL mean"
    }
    baseline = first[first["scenario"] == "Baseline"]
    assert np.allclose(baseline["change_vs_baseline_mean"], 0.0)
    assert np.allclose(baseline["change_vs_baseline_lower"], 0.0)
    assert np.allclose(baseline["change_vs_baseline_upper"], 0.0)
    assert (first["macro_uncertainty_lower"] <= first["macro_uncertainty_upper"]).all()
    adverse = first[first["scenario"] == "Adverse"]
    assert (adverse["change_vs_baseline_upper"] >= adverse["change_vs_baseline_lower"]).all()


def test_macro_uncertainty_rejects_mismatched_var_and_invalid_inputs():
    fitted, macro_var, historical, scenarios = _fit_system()
    with pytest.raises(ValueError, match="same historical regressors"):
        wrong = VAR(historical).fit(1, trend="c")
        forecast_ardl_macro_uncertainty(
            fitted, wrong, historical, scenarios,
            integrated_variables=["inflation"], draws=100,
        )
    with pytest.raises(ValueError, match="block_length"):
        forecast_ardl_macro_uncertainty(
            fitted, macro_var, historical, scenarios,
            integrated_variables=["inflation"], draws=100, block_length=10000,
        )
    with pytest.raises(ValueError, match="baseline"):
        forecast_ardl_macro_uncertainty(
            fitted, macro_var, historical, {"Adverse": scenarios["Adverse"]},
            integrated_variables=["inflation"], draws=100,
        )


def test_macro_uncertainty_rejects_bad_scenario_dates():
    fitted, macro_var, historical, scenarios = _fit_system()
    bad = scenarios["Adverse"].copy()
    bad.index = bad.index + pd.offsets.MonthBegin(1)
    with pytest.raises(ValueError, match="continue the estimation sample"):
        forecast_ardl_macro_uncertainty(
            fitted, macro_var, historical,
            {"Baseline": scenarios["Baseline"], "Adverse": bad},
            integrated_variables=["inflation"], draws=100,
        )
