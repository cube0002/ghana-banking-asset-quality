"""Tests for expanding-window ARDL predictive-distribution backtesting."""
import numpy as np
import pandas as pd
import pytest

from ghana_banking.modeling import expanding_window_ardl_predictive_backtest


def _data(n=150, seed=92):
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
    shocks = rng.normal(0, 0.08, n)
    for t in range(2, n):
        npl[t] = (
            0.55 * npl[t - 1] - 0.08 * npl[t - 2]
            + 0.12 * inflation[t] + 0.18 * policy[t] + shocks[t]
        )
    return pd.DataFrame(
        {"npl": npl, "inflation": inflation, "policy": policy}, index=index
    )


def test_predictive_backtest_is_chronological_and_reports_interval_metrics():
    result = expanding_window_ardl_predictive_backtest(
        data=_data(),
        dependent_variable="npl",
        regressors=["inflation", "policy"],
        ar_lags=2,
        distributed_lags=1,
        initial_window=120,
        macro_var_lag_order=1,
        horizons=[1, 2],
        interval_levels=[0.80, 0.90, 0.95],
        step=10,
        integrated_variables=["inflation"],
        hold_back=2,
        benchmark_ar_lags=2,
        draws=200,
        macro_block_length=2,
        npl_block_length=2,
        seed=17,
    )
    assert result.forecast_origins == 3
    assert result.information_set.startswith("expanding-window")
    assert len(result.forecast_records) == 6
    assert len(result.metrics) == 2
    assert {row["horizon"] for row in result.metrics} == {1, 2}
    for row in result.metrics:
        for level in (80, 90, 95):
            assert 0.0 <= row[f"coverage_{level}"] <= 1.0
            assert row[f"mean_width_{level}"] >= 0.0
            assert row[f"mean_interval_score_{level}"] >= 0.0
        assert row["n_forecasts"] == 3
    for forecast in result.forecast_records:
        assert forecast["lower_80"] <= forecast["upper_80"]
        assert forecast["lower_90"] <= forecast["upper_90"]
        assert forecast["lower_95"] <= forecast["upper_95"]
        assert forecast["origin"] < forecast["target_date"]


def test_predictive_backtest_rejects_invalid_interval_levels_and_insufficient_draws():
    data = _data()
    kwargs = dict(
        data=data,
        dependent_variable="npl",
        regressors=["inflation", "policy"],
        ar_lags=2,
        distributed_lags=1,
        initial_window=120,
        horizons=[1, 2],
        step=10,
        integrated_variables=["inflation"],
    )
    with pytest.raises(ValueError, match="interval_levels"):
        expanding_window_ardl_predictive_backtest(**kwargs, interval_levels=[0.9, 1.0])
    with pytest.raises(ValueError, match="at least 200"):
        expanding_window_ardl_predictive_backtest(**kwargs, draws=100)
    with pytest.raises(ValueError, match="Insufficient observations"):
        expanding_window_ardl_predictive_backtest(
            **{**kwargs, "initial_window": 149}, draws=200
        )
