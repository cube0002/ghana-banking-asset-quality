"""Tests for operational expanding-window ARDL forecasting."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import numpy as np
import pandas as pd
import pytest

from ghana_banking.modeling import expanding_window_operational_ardl_backtest


def _data(n=110, seed=821):
    rng = np.random.default_rng(seed)
    index = pd.date_range("2015-01-01", periods=n, freq="MS")
    x = np.cumsum(rng.normal(0, 0.05, n))
    z = rng.normal(0, 0.3, n)
    y = np.zeros(n)
    eps = rng.normal(0, 0.1, n)
    for t in range(1, n):
        y[t] = 0.55 * y[t - 1] + 0.25 * x[t] + 0.15 * z[t] + eps[t]
    return pd.DataFrame({"npl": y, "inflation": x, "policy_change": z}, index=index)


def test_operational_backtest_forecasts_macro_inputs_without_future_data():
    result = expanding_window_operational_ardl_backtest(
        _data(), "npl", ["inflation", "policy_change"], 1, 1, 65,
        horizons=[1, 3], step=2, macro_lags={"inflation": 2, "policy_change": 2},
        integrated_variables=["inflation"], hold_back=2, benchmark_ar_lags=1,
    )
    assert result.forecast_origins > 0
    assert result.information_set == "forecasted_macro_regressors_only"
    assert set(row["horizon"] for row in result.metrics) == {1, 3}
    assert all(row["ardl_operational_mae"] >= 0 for row in result.metrics)
    assert all(row["ardl_interval_lower"] <= row["ardl_interval_upper"] for row in result.forecast_records)
    assert all(row["information_set"] == "forecasted_macro_regressors_only" for row in result.forecast_records)
    assert len(result.macro_forecast_records) == result.forecast_origins * 2 * 3


def test_integrated_macro_forecasts_reconstruct_from_differences():
    data = _data()
    result = expanding_window_operational_ardl_backtest(
        data, "npl", ["inflation"], 1, 1, 65, horizons=[1], step=5,
        macro_lags=2, integrated_variables=["inflation"], benchmark_ar_lags=1,
    )
    first = result.macro_forecast_records[0]
    assert first["integrated_reconstruction"] is True
    assert np.isfinite(first["macro_forecast"])


def test_operational_backtest_rejects_bad_inputs():
    data = _data()
    with pytest.raises(ValueError, match="integrated_variables"):
        expanding_window_operational_ardl_backtest(
            data, "npl", ["inflation"], 1, 1, 65, integrated_variables=["policy_change"]
        )
    with pytest.raises(ValueError, match="macro_lags"):
        expanding_window_operational_ardl_backtest(
            data, "npl", ["inflation"], 1, 1, 65, macro_lags={"inflation": 2, "policy_change": 2}
        )
    with pytest.raises(ValueError, match="finite"):
        bad = data.copy()
        bad.iloc[3, 0] = np.inf
        expanding_window_operational_ardl_backtest(
            bad, "npl", ["inflation"], 1, 1, 65
        )
    with pytest.raises(ValueError, match="regular"):
        expanding_window_operational_ardl_backtest(
            data.drop(index=data.index[4]), "npl", ["inflation"], 1, 1, 65
        )
