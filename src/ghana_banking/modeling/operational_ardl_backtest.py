"""Operational expanding-window ARDL forecasts with forecasted macro inputs.

At each origin, every exogenous variable is forecast using only its own
historical observations available at that origin. The resulting macro paths
are passed to the ARDL equation. This is a transparent plug-in forecasting
pipeline, not a full joint predictive distribution.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Mapping, Sequence

import numpy as np
import pandas as pd
from statsmodels.tsa.ardl import ARDL
from statsmodels.tsa.ar_model import AutoReg


def _validate_regular_index(index: pd.Index) -> None:
    if isinstance(index, pd.PeriodIndex):
        if index.freq is None or not pd.period_range(index[0], index[-1], freq=index.freq).equals(index):
            raise ValueError("PeriodIndex must be regular with no missing periods.")
    elif isinstance(index, pd.DatetimeIndex):
        if pd.infer_freq(index) is None:
            raise ValueError("DatetimeIndex must be regular with no missing periods.")
    elif pd.api.types.is_numeric_dtype(index.dtype):
        if len(index) > 2:
            differences = np.diff(np.asarray(index, dtype=float))
            if not np.allclose(differences, differences[0]):
                raise ValueError("Numeric index must be equally spaced.")
    else:
        raise TypeError("Index must be a regular DatetimeIndex, PeriodIndex or numeric index.")


@dataclass(frozen=True)
class OperationalARDLBacktestResult:
    """Operational ARDL forecasts and macro-input forecasts by origin."""

    dependent_variable: str
    regressors: list[str]
    ar_lags: int
    distributed_lags: object
    macro_lags: dict[str, int]
    integrated_variables: list[str]
    initial_window: int
    horizons: list[int]
    step: int
    trend: str
    significance_level: float
    forecast_origins: int
    information_set: str
    uncertainty_scope: str
    forecast_records: list[dict]
    macro_forecast_records: list[dict]
    metrics: list[dict]

    def to_dict(self) -> dict:
        return asdict(self)


def expanding_window_operational_ardl_backtest(
    data: pd.DataFrame,
    dependent_variable: str,
    regressors: Sequence[str],
    ar_lags: int,
    distributed_lags,
    initial_window: int,
    horizons: Sequence[int] = (1, 3, 6),
    step: int = 1,
    macro_lags: int | Mapping[str, int] = 2,
    integrated_variables: Sequence[str] = (),
    trend: str = "c",
    hold_back: int | None = None,
    benchmark_ar_lags: int = 2,
    significance_level: float = 0.05,
) -> OperationalARDLBacktestResult:
    """Backtest ARDL forecasts when future macro regressors are unknown.

    Each regressor is forecast independently with an AutoReg model estimated
    at each origin. Variables listed in integrated_variables are modelled in
    first differences and reconstructed by cumulative summation. Other
    regressors are forecast in levels. The macro lag orders and transformations
    are fixed by the caller and must be prespecified.

    ARDL prediction intervals condition on the plug-in macro forecasts. They
    exclude macro forecast error, cross-variable forecast dependence, model
    selection, parameter and vintage/revision uncertainty.
    """
    if not isinstance(data, pd.DataFrame) or data.empty:
        raise TypeError("data must be a non-empty pandas DataFrame.")
    if not data.columns.is_unique:
        raise ValueError("Data columns must be unique.")
    if data.index.has_duplicates or not data.index.is_monotonic_increasing:
        raise ValueError("Data index must be unique and sorted.")
    _validate_regular_index(data.index)
    if not isinstance(dependent_variable, str) or dependent_variable not in data:
        raise ValueError("dependent_variable must name a column in data.")
    if not isinstance(regressors, (list, tuple)) or not regressors:
        raise ValueError("regressors must be a non-empty list or tuple.")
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
    for name, value in (("ar_lags", ar_lags), ("benchmark_ar_lags", benchmark_ar_lags)):
        if not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be a positive integer.")
    if not isinstance(initial_window, int) or initial_window <= max(ar_lags, benchmark_ar_lags) + 5:
        raise ValueError("initial_window is too small for the selected AR lags.")
    if not isinstance(horizons, (list, tuple)) or not horizons:
        raise ValueError("horizons must be a non-empty sequence.")
    if any(not isinstance(h, int) or h < 1 for h in horizons) or len(set(horizons)) != len(horizons):
        raise ValueError("horizons must contain unique positive integers.")
    horizon_list = sorted(horizons)
    if not isinstance(step, int) or step < 1:
        raise ValueError("step must be a positive integer.")
    if trend not in {"n", "c", "ct", "ctt"}:
        raise ValueError("trend must be one of 'n', 'c', 'ct', or 'ctt'.")
    if not isinstance(significance_level, (int, float)) or not 0 < significance_level < 1:
        raise ValueError("significance_level must lie strictly between 0 and 1.")
    if hold_back is not None and (not isinstance(hold_back, int) or hold_back < ar_lags):
        raise ValueError("hold_back must be None or an integer at least as large as ar_lags.")
    integrated = list(integrated_variables)
    if len(set(integrated)) != len(integrated) or not set(integrated).issubset(regressors):
        raise ValueError("integrated_variables must be unique names contained in regressors.")
    if isinstance(macro_lags, int):
        lag_map = {name: macro_lags for name in regressors}
    elif isinstance(macro_lags, Mapping):
        if set(macro_lags) != set(regressors):
            raise ValueError("macro_lags mapping must specify every regressor exactly once.")
        lag_map = dict(macro_lags)
    else:
        raise TypeError("macro_lags must be an integer or mapping by regressor.")
    if any(not isinstance(value, int) or value < 1 for value in lag_map.values()):
        raise ValueError("Every macro lag order must be a positive integer.")
    if initial_window <= max(lag_map.values()) + 5:
        raise ValueError("initial_window is too small for the macro forecast lag orders.")
    if initial_window + max(horizon_list) > len(selected):
        raise ValueError("Insufficient observations after initial_window for maximum horizon.")

    y = selected[dependent_variable].astype(float)
    x = selected[list(regressors)].astype(float)
    origins = list(range(initial_window, len(selected) - max(horizon_list) + 1, step))
    forecast_records, macro_records = [], []

    for origin in origins:
        train_y = y.iloc[:origin]
        train_x = x.iloc[:origin]
        future_index = x.index[origin:origin + max(horizon_list)]
        macro_path = pd.DataFrame(index=future_index, columns=list(regressors), dtype=float)

        for variable in regressors:
            history = train_x[variable]
            if variable in integrated:
                model_series = history.diff().dropna()
            else:
                model_series = history
            lag = lag_map[variable]
            if len(model_series) <= lag + 3:
                raise ValueError(f"Insufficient training observations for macro model {variable!r}.")
            macro_fit = AutoReg(model_series, lags=lag, trend="c", old_names=False).fit()
            macro_prediction = np.asarray(
                macro_fit.predict(start=len(model_series), end=len(model_series) + len(future_index) - 1),
                dtype=float,
            )
            if not np.isfinite(macro_prediction).all():
                raise ValueError(f"Non-finite macro forecast generated for {variable!r}.")
            if variable in integrated:
                macro_prediction = float(history.iloc[-1]) + np.cumsum(macro_prediction)
            macro_path[variable] = macro_prediction
            for j, period in enumerate(future_index):
                macro_records.append({
                    "origin": str(data.index[origin - 1]),
                    "target_date": str(period),
                    "horizon": j + 1,
                    "variable": variable,
                    "actual": float(x.iloc[origin + j][variable]),
                    "macro_forecast": float(macro_prediction[j]),
                    "integrated_reconstruction": variable in integrated,
                })

        fitted = ARDL(
            endog=train_y,
            lags=ar_lags,
            exog=train_x,
            order=distributed_lags,
            trend=trend,
            hold_back=hold_back,
        ).fit()
        prediction = fitted.get_prediction(
            start=origin,
            end=origin + len(future_index) - 1,
            dynamic=True,
            exog_oos=macro_path,
        ).summary_frame(alpha=float(significance_level))
        ar_fit = AutoReg(train_y, lags=benchmark_ar_lags, trend=trend, old_names=False).fit()
        ar_prediction = ar_fit.get_prediction(
            start=origin,
            end=origin + len(future_index) - 1,
            dynamic=True,
        ).summary_frame(alpha=float(significance_level))
        no_change = float(train_y.iloc[-1])
        historical_mean = float(train_y.mean())

        for horizon in horizon_list:
            position = horizon - 1
            target = origin + position
            row, ar_row = prediction.iloc[position], ar_prediction.iloc[position]
            forecast_records.append({
                "origin": str(data.index[origin - 1]),
                "target_date": str(data.index[target]),
                "horizon": int(horizon),
                "actual": float(y.iloc[target]),
                "ardl_operational_forecast": float(row["mean"]),
                "ardl_interval_lower": float(row["mean_ci_lower"]),
                "ardl_interval_upper": float(row["mean_ci_upper"]),
                "ar_forecast": float(ar_row["mean"]),
                "no_change_forecast": no_change,
                "expanding_mean_forecast": historical_mean,
                "information_set": "forecasted_macro_regressors_only",
            })

    forecasts = pd.DataFrame(forecast_records)
    metrics = []
    for horizon, group in forecasts.groupby("horizon", sort=True):
        actual = group["actual"].to_numpy(dtype=float)
        row = {"horizon": int(horizon), "n_forecasts": int(len(group))}
        for name, column in (
            ("ardl_operational", "ardl_operational_forecast"),
            ("ar", "ar_forecast"),
            ("no_change", "no_change_forecast"),
            ("expanding_mean", "expanding_mean_forecast"),
        ):
            errors = actual - group[column].to_numpy(dtype=float)
            row[f"{name}_mae"] = float(np.mean(np.abs(errors)))
            row[f"{name}_rmse"] = float(np.sqrt(np.mean(errors ** 2)))
        row["ardl_interval_coverage"] = float(np.mean(
            (actual >= group["ardl_interval_lower"].to_numpy(dtype=float))
            & (actual <= group["ardl_interval_upper"].to_numpy(dtype=float))
        ))
        row["ardl_mean_interval_width"] = float(np.mean(
            group["ardl_interval_upper"].to_numpy(dtype=float)
            - group["ardl_interval_lower"].to_numpy(dtype=float)
        ))
        metrics.append(row)

    return OperationalARDLBacktestResult(
        dependent_variable=dependent_variable,
        regressors=list(regressors),
        ar_lags=ar_lags,
        distributed_lags=distributed_lags,
        macro_lags=lag_map,
        integrated_variables=integrated,
        initial_window=initial_window,
        horizons=horizon_list,
        step=step,
        trend=trend,
        significance_level=float(significance_level),
        forecast_origins=len(origins),
        information_set="forecasted_macro_regressors_only",
        uncertainty_scope=(
            "ARDL intervals condition on plug-in macro forecasts; macro forecast "
            "error, cross-variable dependence, parameter/model-selection uncertainty "
            "and real-time vintage uncertainty are excluded."
        ),
        forecast_records=forecast_records,
        macro_forecast_records=macro_records,
        metrics=metrics,
    )
