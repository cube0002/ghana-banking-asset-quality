"""Operational ARDL backtest with jointly forecast macroeconomic inputs.

At each expanding-window origin, a VAR is fitted to the macro regressors after
applying the caller-reviewed stationarity transformations. I(1) regressors are
modelled in first differences and reconstructed in levels. The VAR forecast
path is passed to the NPL ARDL equation. This preserves estimated cross-variable
lag dynamics in conditional-mean forecasts; it is not a joint predictive
distribution and does not propagate macro forecast uncertainty.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Sequence

import numpy as np
import pandas as pd
from statsmodels.tsa.api import VAR
from statsmodels.tsa.ardl import ARDL
from statsmodels.tsa.ar_model import AutoReg


@dataclass(frozen=True)
class JointMacroOperationalARDLBacktestResult:
    dependent_variable: str
    regressors: list[str]
    macro_var_lag_order: int
    ar_lags: int
    distributed_lags: object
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


def _validate_index(index: pd.Index) -> None:
    if isinstance(index, pd.PeriodIndex):
        if index.freq is None or not pd.period_range(index[0], index[-1], freq=index.freq).equals(index):
            raise ValueError("PeriodIndex must be regular with no missing periods.")
    elif isinstance(index, pd.DatetimeIndex):
        if pd.infer_freq(index) is None:
            raise ValueError("DatetimeIndex must be regular with no missing periods.")
    elif pd.api.types.is_numeric_dtype(index.dtype):
        if len(index) > 2 and not np.allclose(np.diff(np.asarray(index, dtype=float)), np.diff(np.asarray(index, dtype=float))[0]):
            raise ValueError("Numeric index must be equally spaced.")
    else:
        raise TypeError("Index must be a regular DatetimeIndex, PeriodIndex or numeric index.")


def expanding_window_joint_macro_ardl_backtest(
    data: pd.DataFrame,
    dependent_variable: str,
    regressors: Sequence[str],
    ar_lags: int,
    distributed_lags,
    initial_window: int,
    macro_var_lag_order: int = 1,
    horizons: Sequence[int] = (1, 3, 6),
    step: int = 1,
    integrated_variables: Sequence[str] = (),
    trend: str = "c",
    hold_back: int | None = None,
    benchmark_ar_lags: int = 2,
    significance_level: float = 0.05,
) -> JointMacroOperationalARDLBacktestResult:
    """Backtest ARDL using a jointly forecast VAR path for its macro inputs.

    All regressor transformations and integration labels must be reviewed in
    advance. The VAR lag order and ARDL specification remain fixed at all
    origins. At each origin, only the training prefix is used to fit the macro
    VAR and the NPL ARDL. ARDL intervals condition on point macro forecasts.
    """
    if not isinstance(data, pd.DataFrame) or data.empty:
        raise TypeError("data must be a non-empty pandas DataFrame.")
    if not data.columns.is_unique:
        raise ValueError("Data columns must be unique.")
    if data.index.has_duplicates or not data.index.is_monotonic_increasing:
        raise ValueError("Data index must be unique and sorted.")
    _validate_index(data.index)
    if not isinstance(dependent_variable, str) or dependent_variable not in data:
        raise ValueError("dependent_variable must name a column in data.")
    if not isinstance(regressors, (list, tuple)) or len(regressors) < 2:
        raise ValueError("At least two regressors are required for joint macro VAR forecasting.")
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
        if not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be a positive integer.")
    if not isinstance(initial_window, int) or initial_window <= max(ar_lags, benchmark_ar_lags, macro_var_lag_order * len(regressors) + len(regressors) + 2):
        raise ValueError("initial_window is too small for the requested ARDL and macro VAR.")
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
    if initial_window + max(horizon_list) > len(selected):
        raise ValueError("Insufficient observations after initial_window for maximum horizon.")

    y = selected[dependent_variable].astype(float)
    x = selected[list(regressors)].astype(float)
    origins = list(range(initial_window, len(selected) - max(horizon_list) + 1, step))
    forecast_records, macro_records = [], []

    for origin in origins:
        train_y, train_x = y.iloc[:origin], x.iloc[:origin]
        future_index = x.index[origin:origin + max(horizon_list)]
        stationary_macro = train_x.copy()
        for variable in integrated:
            stationary_macro[variable] = train_x[variable].diff()
        stationary_macro = stationary_macro.dropna()
        if len(stationary_macro) <= macro_var_lag_order + len(regressors) + 1:
            raise ValueError("Insufficient transformed observations for macro VAR estimation.")

        macro_fit = VAR(stationary_macro).fit(macro_var_lag_order, trend="c")
        if not macro_fit.is_stable():
            # Forecasting can still be mathematically possible, but an unstable
            # fitted system is not accepted as a routine operational pipeline.
            raise ValueError(f"Macro VAR is unstable at forecast origin {data.index[origin - 1]!s}.")
        macro_array = macro_fit.forecast(
            stationary_macro.iloc[-macro_var_lag_order:].to_numpy(dtype=float),
            steps=len(future_index),
        )
        macro_stationary_path = pd.DataFrame(macro_array, index=future_index, columns=list(regressors))
        macro_path = macro_stationary_path.copy()
        for variable in integrated:
            macro_path[variable] = float(train_x[variable].iloc[-1]) + macro_stationary_path[variable].cumsum()

        for j, period in enumerate(future_index):
            for variable in regressors:
                macro_records.append({
                    "origin": str(data.index[origin - 1]),
                    "target_date": str(period),
                    "horizon": j + 1,
                    "variable": variable,
                    "actual": float(x.iloc[origin + j][variable]),
                    "macro_forecast": float(macro_path.iloc[j][variable]),
                    "integrated_reconstruction": variable in integrated,
                    "macro_model": "joint_VAR",
                })

        fitted = ARDL(
            endog=train_y, lags=ar_lags, exog=train_x,
            order=distributed_lags, trend=trend, hold_back=hold_back,
        ).fit()
        prediction = fitted.get_prediction(
            start=origin, end=origin + len(future_index) - 1,
            dynamic=True, exog_oos=macro_path,
        ).summary_frame(alpha=float(significance_level))
        ar_fit = AutoReg(train_y, lags=benchmark_ar_lags, trend=trend, old_names=False).fit()
        ar_prediction = ar_fit.get_prediction(
            start=origin, end=origin + len(future_index) - 1, dynamic=True,
        ).summary_frame(alpha=float(significance_level))
        for horizon in horizon_list:
            pos, target = horizon - 1, origin + horizon - 1
            row, ar_row = prediction.iloc[pos], ar_prediction.iloc[pos]
            forecast_records.append({
                "origin": str(data.index[origin - 1]),
                "target_date": str(data.index[target]),
                "horizon": int(horizon),
                "actual": float(y.iloc[target]),
                "ardl_joint_macro_forecast": float(row["mean"]),
                "ardl_interval_lower": float(row["mean_ci_lower"]),
                "ardl_interval_upper": float(row["mean_ci_upper"]),
                "ar_forecast": float(ar_row["mean"]),
                "no_change_forecast": float(train_y.iloc[-1]),
                "expanding_mean_forecast": float(train_y.mean()),
                "information_set": "jointly_forecast_macro_regressors",
            })

    forecasts = pd.DataFrame(forecast_records)
    metrics = []
    for horizon, group in forecasts.groupby("horizon", sort=True):
        actual = group["actual"].to_numpy(dtype=float)
        row = {"horizon": int(horizon), "n_forecasts": int(len(group))}
        for name, column in (
            ("ardl_joint_macro", "ardl_joint_macro_forecast"),
            ("ar", "ar_forecast"),
            ("no_change", "no_change_forecast"),
            ("expanding_mean", "expanding_mean_forecast"),
        ):
            error = actual - group[column].to_numpy(dtype=float)
            row[f"{name}_mae"] = float(np.mean(np.abs(error)))
            row[f"{name}_rmse"] = float(np.sqrt(np.mean(error ** 2)))
        row["ardl_interval_coverage"] = float(np.mean(
            (actual >= group["ardl_interval_lower"].to_numpy(dtype=float))
            & (actual <= group["ardl_interval_upper"].to_numpy(dtype=float))
        ))
        row["ardl_mean_interval_width"] = float(np.mean(
            group["ardl_interval_upper"].to_numpy(dtype=float)
            - group["ardl_interval_lower"].to_numpy(dtype=float)
        ))
        metrics.append(row)

    return JointMacroOperationalARDLBacktestResult(
        dependent_variable=dependent_variable, regressors=list(regressors),
        macro_var_lag_order=macro_var_lag_order, ar_lags=ar_lags,
        distributed_lags=distributed_lags, integrated_variables=integrated,
        initial_window=initial_window, horizons=horizon_list, step=step,
        trend=trend, significance_level=float(significance_level),
        forecast_origins=len(origins),
        information_set="jointly_forecast_macro_regressors",
        uncertainty_scope=(
            "VAR macro forecasts are conditional-mean plug-in paths. ARDL "
            "intervals exclude macro forecast uncertainty, cross-variable "
            "innovation uncertainty, parameter/model-selection uncertainty, "
            "structural change and real-time data-vintage uncertainty."
        ),
        forecast_records=forecast_records, macro_forecast_records=macro_records,
        metrics=metrics,
    )
