"""Tests for the joint-macro operational ARDL backtest."""
import numpy as np
import pandas as pd
import pytest

from ghana_banking.modeling import expanding_window_joint_macro_ardl_backtest


def _data(n=125, seed=932):
    rng = np.random.default_rng(seed)
    index = pd.date_range("2012-01-01", periods=n, freq="MS")
    inflation = np.cumsum(rng.normal(0, 0.04, n))
    policy = np.zeros(n)
    fx_change = rng.normal(0, 0.2, n)
    for t in range(1, n):
        policy[t] = 0.35 * policy[t - 1] + 0.12 * fx_change[t - 1] + rng.normal(0, 0.15)
        fx_change[t] = 0.2 * fx_change[t - 1] + rng.normal(0, 0.18)
    y = np.zeros(n)
    for t in range(1, n):
        y[t] = 0.6 * y[t - 1] + 0.15 * inflation[t] + 0.2 * policy[t] + rng.normal(0, 0.08)
    return pd.DataFrame({"npl": y, "inflation": inflation, "policy": policy, "fx_change": fx_change}, index=index)


def test_joint_macro_operational_backtest_runs_and_records_joint_var_inputs():
    result = expanding_window_joint_macro_ardl_backtest(
        _data(), "npl", ["inflation", "policy", "fx_change"],
        ar_lags=1, distributed_lags=1, initial_window=75,
        macro_var_lag_order=1, horizons=[1, 3], step=3,
        integrated_variables=["inflation"], hold_back=1, benchmark_ar_lags=1,
    )
    assert result.forecast_origins > 0
    assert result.information_set == "jointly_forecast_macro_regressors"
    assert {r["macro_model"] for r in result.macro_forecast_records} == {"joint_VAR"}
    assert all(np.isfinite(r["macro_forecast"]) for r in result.macro_forecast_records)
    assert all(r["ardl_interval_lower"] <= r["ardl_interval_upper"] for r in result.forecast_records)
    assert {r["horizon"] for r in result.metrics} == {1, 3}


def test_joint_macro_backtest_rejects_single_regressor_and_invalid_integration():
    data = _data()
    with pytest.raises(ValueError, match="At least two regressors"):
        expanding_window_joint_macro_ardl_backtest(
            data, "npl", ["inflation"], 1, 1, 75
        )
    with pytest.raises(ValueError, match="integrated_variables"):
        expanding_window_joint_macro_ardl_backtest(
            data, "npl", ["inflation", "policy"], 1, 1, 75,
            integrated_variables=["fx_change"],
        )


def test_joint_macro_backtest_rejects_irregular_or_nonfinite_data():
    data = _data()
    with pytest.raises(ValueError, match="regular"):
        expanding_window_joint_macro_ardl_backtest(
            data.drop(index=data.index[4]), "npl", ["inflation", "policy"], 1, 1, 75
        )
    data.iloc[3, 1] = np.inf
    with pytest.raises(ValueError, match="finite"):
        expanding_window_joint_macro_ardl_backtest(
            data, "npl", ["inflation", "policy"], 1, 1, 75
        )
