"""Expanding-window backtest for the combined ARDL predictive distribution.

At every chronological origin, the macro VAR and NPL ARDL are re-estimated
using only the training prefix. Joint macro-innovation, ARDL parameter and
NPL-innovation uncertainty are simulated from that origin's fitted models.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Sequence

import numpy as np
import pandas as pd
from statsmodels.tsa.ardl import ARDL
from statsmodels.tsa.api import VAR
from statsmodels.tsa.ar_model import AutoReg

from .ardl_predictive_distribution import forecast_ardl_predictive_distribution


@dataclass(frozen=True)
class ARDLPredictiveBacktestResult:
    """Forecast records and interval/point metrics from a chronological backtest."""

    dependent_variable: str
    regressors: list[str]
    ar_lags: int
    distributed_lags: object
    macro_var_lag_order: int
    integrated_variables: list[str]
    initial_window: int
    horizons: list[int]
    interval_levels: list[float]
    step: int
    draws: int
    macro_block_length: int
    npl_block_length: int
    forecast_origins: int
    information_set: str
    uncertainty_scope: str
    forecast_records: list[dict]
    macro_forecast_records: list[dict]
    metrics: list[dict]

    def to_dict(self) -> dict:
        return asdict(self)


def _regular_index(index: pd.Index) -> None:
    if isinstance(index, pd.DatetimeIndex):
        if len(index) < 3 or pd.infer_freq(index) is None:
            raise ValueError("DatetimeIndex must be regular with no missing periods.")
    elif isinstance(index, pd.PeriodIndex):
        if index.freq is None or not pd.period_range(index[0], index[-1], freq=index.freq).equals(index):
            raise ValueError("PeriodIndex must be regular with no missing periods.")
    elif pd.api.types.is_numeric_dtype(index.dtype):
        if len(index) > 2:
            differences = np.diff(np.asarray(index, dtype=float))
            if not np.allclose(differences, differences[0]):
                raise ValueError("Numeric index must be equally spaced.")
    else:
        raise TypeError("Index must be a regular DatetimeIndex, PeriodIndex or numeric index.")


def _future_index(index: pd.Index, horizon: int) -> pd.Index:
    if isinstance(index, pd.DatetimeIndex):
        return pd.date_range(index[-1], periods=horizon + 1, freq=pd.infer_freq(index))[1:]
    if isinstance(index, pd.PeriodIndex):
        return pd.period_range(index[-1] + 1, periods=horizon, freq=index.freq)
    step = float(np.diff(np.asarray(index[-2:], dtype=float))[0]) if len(index) > 1 else 1.0
    return pd.Index(float(index[-1]) + step * np.arange(1, horizon + 1), name=index.name)


def _interval_score(actual: float, lower: float, upper: float, coverage: float) -> float:
    alpha = 1.0 - coverage
    score = upper - lower
    if actual < lower:
        score += (2.0 / alpha) * (lower - actual)
    elif actual > upper:
        score += (2.0 / alpha) * (actual - upper)
    return float(score)


def expanding_window_ardl_predictive_backtest(
    data: pd.DataFrame,
    dependent_variable: str,
    regressors: Sequence[str],
    ar_lags: int,
    distributed_lags,
    initial_window: int,
    macro_var_lag_order: int = 1,
    horizons: Sequence[int] = (1, 3, 6),
    interval_levels: Sequence[float] = (0.80, 0.90, 0.95),
    step: int = 1,
    integrated_variables: Sequence[str] = (),
    trend: str = "c",
    hold_back: int | None = None,
    benchmark_ar_lags: int = 2,
    draws: int = 500,
    macro_block_length: int = 1,
    npl_block_length: int = 1,
    seed: int = 12345,
) -> ARDLPredictiveBacktestResult:
    """Backtest ARDL predictive distributions with expanding chronological windows.

    Macro regressors must be supplied in their documented modelling scale.
    Integrated variables are differenced for the macro VAR and reconstructed
    to levels. Lag orders, transformations and interval levels are fixed by
    the caller. The interval score is the proper Winkler score for a central
    prediction interval, penalising misses as well as interval width.
    """
    if not isinstance(data, pd.DataFrame) or data.empty:
        raise TypeError("data must be a non-empty pandas DataFrame.")
    if not data.columns.is_unique or data.index.has_duplicates or not data.index.is_monotonic_increasing:
        raise ValueError("Data columns and index must be unique; index must be sorted.")
    _regular_index(data.index)
    if not isinstance(dependent_variable, str) or dependent_variable not in data:
        raise ValueError("dependent_variable must name a column in data.")
    if not isinstance(regressors, (list, tuple)) or len(regressors) < 2:
        raise ValueError("At least two regressors are required for the joint macro VAR.")
    if len(set(regressors)) != len(regressors) or dependent_variable in regressors:
        raise ValueError("Regressors must be unique and exclude the dependent variable.")
    missing = sorted(set(regressors) - set(data.columns))
    if missing:
        raise ValueError(f"Missing regressor columns: {missing}")
    selected = data[[dependent_variable] + list(regressors)]
    if not all(pd.api.types.is_numeric_dtype(selected[c]) for c in selected):
        raise TypeError("All model variables must be numeric.")
    if not np.isfinite(selected.to_numpy(dtype=float)).all():
        raise ValueError("Backtest data must be complete and finite.")

    for name, value in (("ar_lags", ar_lags), ("benchmark_ar_lags", benchmark_ar_lags),
                        ("macro_var_lag_order", macro_var_lag_order)):
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise ValueError(f"{name} must be a positive integer.")
    minimum_window = max(ar_lags, benchmark_ar_lags,
                         macro_var_lag_order * len(regressors) + len(regressors) + 2)
    if not isinstance(initial_window, int) or initial_window <= minimum_window:
        raise ValueError("initial_window is too small for the requested ARDL and macro VAR.")
    if not isinstance(horizons, (list, tuple)) or not horizons:
        raise ValueError("horizons must be a non-empty sequence.")
    if any(not isinstance(h, int) or isinstance(h, bool) or h < 1 for h in horizons) or len(set(horizons)) != len(horizons):
        raise ValueError("horizons must contain unique positive integers.")
    horizon_list = sorted(horizons)
    if not isinstance(interval_levels, (list, tuple)) or not interval_levels:
        raise ValueError("interval_levels must be a non-empty sequence.")
    levels = [float(level) for level in interval_levels]
    if any(not 0 < level < 1 for level in levels) or len(set(levels)) != len(levels):
        raise ValueError("interval_levels must contain unique values strictly between 0 and 1.")
    if len({int(round(level * 100)) for level in levels}) != len(levels):
        raise ValueError("interval_levels must map to distinct whole-percentage labels.")
    levels.sort()
    if not isinstance(step, int) or isinstance(step, bool) or step < 1:
        raise ValueError("step must be a positive integer.")
    if trend not in {"n", "c", "ct", "ctt"}:
        raise ValueError("trend must be one of 'n', 'c', 'ct', or 'ctt'.")
    if hold_back is not None and (not isinstance(hold_back, int) or hold_back < ar_lags):
        raise ValueError("hold_back must be None or an integer at least as large as ar_lags.")
    if not isinstance(draws, int) or isinstance(draws, bool) or draws < 200:
        raise ValueError("draws must be an integer of at least 200.")
    for value, name in ((macro_block_length, "macro_block_length"), (npl_block_length, "npl_block_length")):
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise ValueError(f"{name} must be a positive integer.")
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("seed must be an integer.")
    integrated = list(integrated_variables)
    if len(set(integrated)) != len(integrated) or not set(integrated).issubset(regressors):
        raise ValueError("integrated_variables must be unique names contained in regressors.")
    if initial_window + max(horizon_list) > len(selected):
        raise ValueError("Insufficient observations after initial_window for maximum horizon.")

    y = selected[dependent_variable].astype(float)
    x = selected[list(regressors)].astype(float)
    origins = list(range(initial_window, len(selected) - max(horizon_list) + 1, step))
    forecast_records: list[dict] = []
    macro_records: list[dict] = []

    for origin_number, origin in enumerate(origins):
        train_y, train_x = y.iloc[:origin], x.iloc[:origin]
        future_index = _future_index(train_x.index, max(horizon_list))
        stationary_macro = train_x.copy()
        for variable in integrated:
            stationary_macro[variable] = train_x[variable].diff()
        stationary_macro = stationary_macro.dropna()
        if len(stationary_macro) <= macro_var_lag_order + len(regressors) + 1:
            raise ValueError("Insufficient transformed observations for macro VAR estimation.")

        macro_fit = VAR(stationary_macro).fit(macro_var_lag_order, trend="c")
        if not macro_fit.is_stable():
            raise ValueError(f"Macro VAR is unstable at forecast origin {train_x.index[-1]!s}.")
        macro_array = macro_fit.forecast(
            stationary_macro.iloc[-macro_var_lag_order:].to_numpy(dtype=float),
            steps=max(horizon_list),
        )
        macro_path = pd.DataFrame(macro_array, index=future_index, columns=list(regressors))
        for variable in integrated:
            macro_path[variable] = float(train_x[variable].iloc[-1]) + macro_path[variable].cumsum()

        fitted_ardl = ARDL(
            endog=train_y, lags=ar_lags, exog=train_x,
            order=distributed_lags, trend=trend, hold_back=hold_back,
        ).fit()
        fitted_ar = AutoReg(
            train_y, lags=benchmark_ar_lags, trend=trend, old_names=False
        ).fit()
        nobs = len(train_y)
        conditional = fitted_ardl.get_prediction(
            start=nobs, end=nobs + max(horizon_list) - 1,
            dynamic=True, exog_oos=macro_path,
        ).summary_frame()
        ar_prediction = fitted_ar.get_prediction(
            start=nobs, end=nobs + max(horizon_list) - 1, dynamic=True,
        ).summary_frame()

        simulated = forecast_ardl_predictive_distribution(
            fitted_ardl=fitted_ardl,
            fitted_macro_var=macro_fit,
            historical_exog=train_x,
            scenarios={"Baseline": macro_path},
            integrated_variables=integrated,
            baseline_name="Baseline",
            draws=draws,
            macro_block_length=macro_block_length,
            npl_block_length=npl_block_length,
            significance_level=1.0 - max(levels),
            seed=seed + origin_number,
            interval_levels=levels,
        ).reset_index(drop=True)

        for horizon in horizon_list:
            position = horizon - 1
            target_position = origin + position
            actual = float(y.iloc[target_position])
            record = {
                "origin": str(train_y.index[-1]),
                "target_date": str(y.index[target_position]),
                "horizon": int(horizon),
                "actual": actual,
                "ardl_conditional_forecast": float(conditional["mean"].iloc[position]),
                "ar_forecast": float(ar_prediction["mean"].iloc[position]),
            }
            for level in levels:
                distribution_row = simulated.iloc[position]
                suffix = int(round(level * 100))
                lower = float(distribution_row[f"predictive_lower_{suffix}"])
                upper = float(distribution_row[f"predictive_upper_{suffix}"])
                record[f"predictive_mean_{suffix}"] = float(distribution_row["predictive_mean"])
                record[f"predictive_median_{suffix}"] = float(distribution_row["predictive_median"])
                record[f"lower_{suffix}"] = lower
                record[f"upper_{suffix}"] = upper
                record[f"covered_{suffix}"] = bool(lower <= actual <= upper)
                record[f"interval_score_{suffix}"] = _interval_score(actual, lower, upper, level)
            forecast_records.append(record)

        for position, period in enumerate(future_index):
            for variable in regressors:
                macro_records.append({
                    "origin": str(train_x.index[-1]),
                    "target_date": str(period),
                    "horizon": position + 1,
                    "variable": variable,
                    "macro_actual": float(x.iloc[origin + position][variable]),
                    "macro_forecast": float(macro_path.iloc[position][variable]),
                    "integrated_reconstruction": variable in integrated,
                })

    forecasts = pd.DataFrame(forecast_records)
    metrics: list[dict] = []
    for horizon, group in forecasts.groupby("horizon", sort=True):
        actual = group["actual"].to_numpy(dtype=float)
        row: dict = {"horizon": int(horizon), "n_forecasts": int(len(group))}
        for name, column in (("ardl_conditional", "ardl_conditional_forecast"), ("ar", "ar_forecast")):
            error = actual - group[column].to_numpy(dtype=float)
            row[f"{name}_mae"] = float(np.mean(np.abs(error)))
            row[f"{name}_rmse"] = float(np.sqrt(np.mean(error ** 2)))
        for level in levels:
            suffix = int(round(level * 100))
            lower = group[f"lower_{suffix}"].to_numpy(dtype=float)
            upper = group[f"upper_{suffix}"].to_numpy(dtype=float)
            row[f"coverage_{suffix}"] = float(np.mean((actual >= lower) & (actual <= upper)))
            row[f"mean_width_{suffix}"] = float(np.mean(upper - lower))
            row[f"mean_interval_score_{suffix}"] = float(group[f"interval_score_{suffix}"].mean())
        metrics.append(row)

    return ARDLPredictiveBacktestResult(
        dependent_variable=dependent_variable, regressors=list(regressors),
        ar_lags=ar_lags, distributed_lags=distributed_lags,
        macro_var_lag_order=macro_var_lag_order, integrated_variables=integrated,
        initial_window=initial_window, horizons=horizon_list, interval_levels=levels,
        step=step, draws=draws, macro_block_length=macro_block_length,
        npl_block_length=npl_block_length, forecast_origins=len(origins),
        information_set="expanding-window; only observations through each origin used for fitting",
        uncertainty_scope=(
            "ARDL parameter + joint VAR macro innovations + ARDL residual innovations; "
            "VAR parameter, model-selection, transformation, structural-change and real-time "
            "data-vintage uncertainty are excluded."
        ),
        forecast_records=forecast_records, macro_forecast_records=macro_records,
        metrics=metrics,
    )
