"""Tests for the combined conditional ARDL predictive distribution."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import numpy as np
import pandas as pd
import pytest
from statsmodels.tsa.ardl import ARDL
from statsmodels.tsa.api import VAR

from ghana_banking.modeling import forecast_ardl_predictive_distribution


def _fit_system(n=180, seed=92):
    rng = np.random.default_rng(seed)
    index = pd.date_range("2010-01-01", periods=n, freq="MS")
    inflation_change = np.zeros(n)
    policy = np.zeros(n)
    for t in range(1, n):
        innovation = rng.multivariate_normal(
            [0.0, 0.0], [[0.025, 0.006], [0.006, 0.04]]
        )
        inflation_change[t] = 0.25 * inflation_change[t - 1] + innovation[0]
        policy[t] = 0.35 * policy[t - 1] + 0.15 * inflation_change[t - 1] + innovation[1]
    inflation = 2.0 + np.cumsum(inflation_change)
    npl = np.zeros(n)
    npl_innovations = rng.normal(0, 0.08, n)
    for t in range(2, n):
        npl[t] = (
            0.55 * npl[t - 1] - 0.08 * npl[t - 2]
            + 0.12 * inflation[t] + 0.18 * policy[t] + npl_innovations[t]
        )
    exog = pd.DataFrame(
        {"inflation": inflation, "policy": policy}, index=index
    )
    endog = pd.Series(npl, index=index, name="npl_ratio")
    transformed = exog.copy()
    transformed["inflation"] = transformed["inflation"].diff()
    transformed = transformed.dropna()
    macro_var = VAR(transformed).fit(1, trend="c")
    ardl = ARDL(endog, lags=2, exog=exog, order=1, trend="c").fit()
    future = pd.date_range(index[-1] + pd.offsets.MonthBegin(1), periods=5, freq="MS")
    baseline = pd.DataFrame(
        {
            "inflation": inflation[-1] + np.cumsum(np.repeat(inflation_change[-1], 5)),
            "policy": np.repeat(policy[-1], 5),
        },
        index=future,
    )
    adverse = baseline.copy()
    adverse["policy"] += 0.5
    return ardl, macro_var, exog, {
        "Baseline": baseline,
        "Adverse": adverse,
    }


def test_predictive_distribution_combines_uncertainty_and_is_reproducible():
    fitted, macro_var, historical, scenarios = _fit_system()
    first = forecast_ardl_predictive_distribution(
        fitted, macro_var, historical, scenarios,
        integrated_variables=["inflation"],
        draws=300,
        macro_block_length=3,
        npl_block_length=2,
        seed=17,
        interval_levels=[0.80, 0.90, 0.95],
    )
    second = forecast_ardl_predictive_distribution(
        fitted, macro_var, historical, scenarios,
        integrated_variables=["inflation"],
        draws=300,
        macro_block_length=3,
        npl_block_length=2,
        seed=17,
        interval_levels=[0.80, 0.90, 0.95],
    )
    pd.testing.assert_frame_equal(first, second)
    assert len(first) == 10
    assert set(first["uncertainty_type"]) == {
        "ARDL parameter + joint VAR macro innovations + ARDL residual innovations"
    }
    assert (first["predictive_lower"] <= first["predictive_upper"]).all()
    for level in (80, 90, 95):
        assert (first[f"predictive_lower_{level}"] <= first[f"predictive_upper_{level}"]).all()
    assert (first["predictive_lower_80"] >= first["predictive_lower_90"]).all()
    assert (first["predictive_upper_80"] <= first["predictive_upper_90"]).all()
    baseline = first[first["scenario"] == "Baseline"]
    assert np.allclose(baseline["change_vs_baseline_mean"], 0.0)
    assert np.allclose(baseline["change_vs_baseline_lower"], 0.0)
    assert np.allclose(baseline["change_vs_baseline_upper"], 0.0)
    adverse = first[first["scenario"] == "Adverse"]
    assert (
        adverse["change_vs_baseline_upper"]
        >= adverse["change_vs_baseline_lower"]
    ).all()


def test_predictive_distribution_rejects_mismatched_var_and_bad_scenarios():
    fitted, macro_var, historical, scenarios = _fit_system()
    wrong_var = VAR(historical).fit(1, trend="c")
    with pytest.raises(ValueError, match="same historical regressors"):
        forecast_ardl_predictive_distribution(
            fitted, wrong_var, historical, scenarios,
            integrated_variables=["inflation"], draws=200,
        )
    with pytest.raises(ValueError, match="baseline"):
        forecast_ardl_predictive_distribution(
            fitted, macro_var, historical,
            {"Adverse": scenarios["Adverse"]},
            integrated_variables=["inflation"], draws=200,
        )
    bad = scenarios["Adverse"].copy()
    bad.index = bad.index + pd.offsets.MonthBegin(1)
    with pytest.raises(ValueError, match="continue the estimation sample"):
        forecast_ardl_predictive_distribution(
            fitted, macro_var, historical,
            {"Baseline": scenarios["Baseline"], "Adverse": bad},
            integrated_variables=["inflation"], draws=200,
        )


def test_predictive_distribution_validates_draws_and_bootstrap_blocks():
    fitted, macro_var, historical, scenarios = _fit_system()
    with pytest.raises(ValueError, match="at least 200"):
        forecast_ardl_predictive_distribution(
            fitted, macro_var, historical, scenarios,
            integrated_variables=["inflation"], draws=100,
        )
    with pytest.raises(ValueError, match="macro_block_length"):
        forecast_ardl_predictive_distribution(
            fitted, macro_var, historical, scenarios,
            integrated_variables=["inflation"], draws=200,
            macro_block_length=10000,
        )
    with pytest.raises(ValueError, match="npl_block_length"):
        forecast_ardl_predictive_distribution(
            fitted, macro_var, historical, scenarios,
            integrated_variables=["inflation"], draws=200,
            npl_block_length=10000,
        )
