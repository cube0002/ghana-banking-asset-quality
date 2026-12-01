"""Dependence-preserving macro-input uncertainty for conditional ARDL forecasts."""
from __future__ import annotations

from typing import Dict, Sequence

import numpy as np
import pandas as pd


def forecast_ardl_macro_uncertainty(
    fitted_ardl,
    fitted_macro_var,
    historical_exog: pd.DataFrame,
    scenarios: Dict[str, pd.DataFrame],
    integrated_variables: Sequence[str] = (),
    baseline_name: str = "Baseline",
    draws: int = 2000,
    block_length: int = 1,
    significance_level: float = 0.05,
    seed: int | None = 12345,
) -> pd.DataFrame:
    """Bootstrap joint VAR innovations through supplied macro scenario paths.

    Contiguous blocks of multivariate VAR residuals are sampled and propagated
    through the fitted VAR lag matrices. The same innovation path is applied
    to every scenario in a draw, producing paired scenario contrasts.

    Quantiles describe macro-input innovation uncertainty in the conditional
    ARDL mean only. They are not full NPL prediction intervals and exclude
    ARDL/VAR parameter uncertainty, future NPL equation innovations, scenario
    calibration, model selection, structural change and data-vintage effects.
    """
    from .ardl_scenarios import _validate_future_index

    if not isinstance(historical_exog, pd.DataFrame) or historical_exog.empty:
        raise TypeError("historical_exog must be a non-empty pandas DataFrame.")
    if not historical_exog.columns.is_unique:
        raise ValueError("Historical exogenous variable names must be unique.")
    if historical_exog.index.has_duplicates or not historical_exog.index.is_monotonic_increasing:
        raise ValueError("Historical index must be unique and sorted.")
    if not all(pd.api.types.is_numeric_dtype(historical_exog[c]) for c in historical_exog):
        raise TypeError("Historical exogenous variables must be numeric.")
    if not np.isfinite(historical_exog.to_numpy(dtype=float)).all():
        raise ValueError("Historical exogenous variables must be complete and finite.")
    if not isinstance(scenarios, dict) or not scenarios:
        raise ValueError("scenarios must be a non-empty mapping of names to DataFrames.")
    if baseline_name not in scenarios:
        raise ValueError(f"A baseline scenario named {baseline_name!r} is required.")
    if not isinstance(draws, int) or draws < 100:
        raise ValueError("draws must be an integer of at least 100.")
    if not isinstance(block_length, int) or block_length < 1:
        raise ValueError("block_length must be a positive integer.")
    if not isinstance(significance_level, (int, float)) or not 0 < significance_level < 1:
        raise ValueError("significance_level must lie strictly between 0 and 1.")
    if not hasattr(fitted_ardl, "get_prediction") or not hasattr(fitted_ardl, "model"):
        raise TypeError("fitted_ardl must be fitted statsmodels ARDL results.")
    if not hasattr(fitted_macro_var, "coefs") or not hasattr(fitted_macro_var, "resid"):
        raise TypeError("fitted_macro_var must be fitted statsmodels VAR results.")
    if not hasattr(fitted_macro_var, "is_stable") or not fitted_macro_var.is_stable():
        raise ValueError("The fitted macro VAR must be stable.")
    if getattr(fitted_ardl.model, "fixed", None) is not None:
        raise NotImplementedError("ARDL models with fixed regressors are not supported.")

    columns = list(historical_exog.columns)
    ardl_endog = fitted_ardl.model.data.orig_endog
    ardl_exog = fitted_ardl.model.data.orig_exog
    if not isinstance(ardl_endog, (pd.Series, pd.DataFrame)):
        raise TypeError("Fit the ARDL model with pandas objects carrying an index.")
    if not isinstance(ardl_exog, pd.DataFrame) or list(ardl_exog.columns) != columns:
        raise ValueError("historical_exog columns must match the fitted ARDL exogenous variables exactly.")
    if not ardl_endog.index.equals(historical_exog.index) or not ardl_exog.index.equals(historical_exog.index):
        raise ValueError("historical_exog index must match the fitted ARDL estimation index exactly.")

    integrated = list(integrated_variables)
    if len(set(integrated)) != len(integrated) or not set(integrated).issubset(columns):
        raise ValueError("integrated_variables must be unique names contained in historical_exog.")
    stationary_history = historical_exog.astype(float).copy()
    for variable in integrated:
        stationary_history[variable] = historical_exog[variable].diff()
    stationary_history = stationary_history.dropna()

    var_endog = np.asarray(getattr(fitted_macro_var.model, "endog", []), dtype=float)
    expected_var = stationary_history.to_numpy(dtype=float)
    if var_endog.shape != expected_var.shape or not np.allclose(var_endog, expected_var, rtol=1e-8, atol=1e-10):
        raise ValueError("The fitted macro VAR must use the same historical regressors and transformations.")
    if int(getattr(fitted_macro_var, "k_endog", -1)) != len(columns):
        raise ValueError("The fitted macro VAR dimension must match historical_exog.")
    lag_order = int(getattr(fitted_macro_var, "k_ar", 0))
    if lag_order < 1:
        raise ValueError("The fitted macro VAR must have at least one autoregressive lag.")

    residuals = np.asarray(fitted_macro_var.resid, dtype=float)
    coefficients = np.asarray(fitted_macro_var.coefs, dtype=float)
    if residuals.ndim != 2 or residuals.shape[1] != len(columns) or not np.isfinite(residuals).all():
        raise ValueError("Fitted macro VAR residuals must be a finite two-dimensional array.")
    if coefficients.shape != (lag_order, len(columns), len(columns)) or not np.isfinite(coefficients).all():
        raise ValueError("Fitted macro VAR coefficient matrices have an incompatible shape.")
    if block_length > len(residuals):
        raise ValueError("block_length cannot exceed the number of fitted VAR residuals.")

    prepared = {}
    common_index = None
    common_horizon = None
    for name, path in scenarios.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Scenario names must be non-empty strings.")
        if not isinstance(path, pd.DataFrame):
            raise TypeError(f"Scenario {name!r} must be a pandas DataFrame.")
        if list(path.columns) != columns:
            raise ValueError(f"Scenario {name!r} columns and order must match {columns}.")
        if path.empty or path.isna().any().any():
            raise ValueError(f"Scenario {name!r} must contain complete future paths.")
        if not np.isfinite(path.to_numpy(dtype=float)).all():
            raise ValueError(f"Scenario {name!r} must contain only finite numeric values.")
        _validate_future_index(ardl_endog.index, path.index)
        if common_index is None:
            common_index, common_horizon = path.index, len(path)
        elif not path.index.equals(common_index) or len(path) != common_horizon:
            raise ValueError("All scenarios must share the same future index and horizon.")
        prepared[name] = path.astype(float)

    # Convert supplied level paths to the stationary scale used by the VAR.
    scenario_stationary = {}
    for name, path in prepared.items():
        transformed = path.copy()
        for variable in integrated:
            transformed[variable] = path[variable].diff()
            transformed.iloc[0, transformed.columns.get_loc(variable)] = (
                float(path[variable].iloc[0]) - float(historical_exog[variable].iloc[-1])
            )
        scenario_stationary[name] = transformed

    rng = np.random.default_rng(seed)
    centered_residuals = residuals - residuals.mean(axis=0, keepdims=True)
    horizon = int(common_horizon)
    simulated = {name: np.empty((draws, horizon), dtype=float) for name in prepared}
    n_residuals = len(centered_residuals)

    for draw in range(draws):
        sampled = []
        while len(sampled) < horizon:
            start = int(rng.integers(0, n_residuals - block_length + 1))
            sampled.extend(centered_residuals[start:start + block_length])
        innovations = np.asarray(sampled[:horizon], dtype=float)

        # Propagate innovations through the VAR lag matrices.
        deviations = np.zeros((horizon, len(columns)), dtype=float)
        for t in range(horizon):
            propagated = innovations[t].copy()
            for lag in range(1, lag_order + 1):
                if t - lag >= 0:
                    propagated += coefficients[lag - 1] @ deviations[t - lag]
            deviations[t] = propagated

        for name, path in prepared.items():
            stationary_path = scenario_stationary[name].to_numpy(dtype=float) + deviations
            simulated_path = pd.DataFrame(stationary_path, index=common_index, columns=columns)
            for variable in integrated:
                simulated_path[variable] = (
                    float(historical_exog[variable].iloc[-1]) + simulated_path[variable].cumsum()
                )
            prediction = fitted_ardl.get_prediction(
                start=len(ardl_endog),
                end=len(ardl_endog) + horizon - 1,
                dynamic=True,
                exog_oos=simulated_path,
            ).summary_frame(alpha=float(significance_level))
            forecast = prediction["mean"].to_numpy(dtype=float)
            if len(forecast) != horizon or not np.isfinite(forecast).all():
                raise RuntimeError("A macro innovation draw produced invalid ARDL forecasts.")
            simulated[name][draw] = forecast

    lower_q, upper_q = float(significance_level) / 2, 1 - float(significance_level) / 2
    baseline_draws = simulated[baseline_name]
    records = []
    for name, values in simulated.items():
        contrasts = values - baseline_draws
        for position, period in enumerate(common_index):
            records.append({
                "scenario": name,
                "period": str(period),
                "macro_uncertainty_mean": float(values[:, position].mean()),
                "macro_uncertainty_median": float(np.median(values[:, position])),
                "macro_uncertainty_lower": float(np.quantile(values[:, position], lower_q)),
                "macro_uncertainty_upper": float(np.quantile(values[:, position], upper_q)),
                "baseline_macro_uncertainty_mean": float(baseline_draws[:, position].mean()),
                "change_vs_baseline_mean": float(contrasts[:, position].mean()),
                "change_vs_baseline_lower": float(np.quantile(contrasts[:, position], lower_q)),
                "change_vs_baseline_upper": float(np.quantile(contrasts[:, position], upper_q)),
                "draws": int(draws),
                "block_length": int(block_length),
                "seed": seed,
                "significance_level": float(significance_level),
                "uncertainty_type": "joint VAR macro innovation uncertainty in conditional ARDL mean",
            })
    result = pd.DataFrame(records)
    numeric = result.select_dtypes(include=[np.number]).to_numpy(dtype=float)
    if not np.isfinite(numeric).all():
        raise RuntimeError("Macro-uncertainty output contains non-finite values.")
    if (result["macro_uncertainty_lower"] > result["macro_uncertainty_upper"]).any():
        raise RuntimeError("Macro-uncertainty quantile bounds are reversed.")
    return result
