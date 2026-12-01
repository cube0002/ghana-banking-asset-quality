"""Conditional predictive simulation combining ARDL and joint macro uncertainty.

The simulator jointly draws ARDL coefficients, moving blocks of fitted VAR
innovations, and moving blocks of ARDL residual innovations. It is conditional
on the selected ARDL/VAR specifications and supplied macro scenario paths.
"""
from __future__ import annotations

from typing import Dict, Sequence

import numpy as np
import pandas as pd


def forecast_ardl_predictive_distribution(
    fitted_ardl,
    fitted_macro_var,
    historical_exog: pd.DataFrame,
    scenarios: Dict[str, pd.DataFrame],
    integrated_variables: Sequence[str] = (),
    baseline_name: str = "Baseline",
    draws: int = 2000,
    macro_block_length: int = 1,
    npl_block_length: int = 1,
    significance_level: float = 0.05,
    seed: int | None = 12345,
    interval_levels: Sequence[float] | None = None,
) -> pd.DataFrame:
    """Simulate conditional NPL predictive distributions for macro scenarios.

    Each draw combines:
    1. a joint multivariate-normal draw of the ARDL coefficient vector;
    2. a moving-block bootstrap of multivariate VAR residual vectors, propagated
       through the fitted VAR lag matrices and added to the supplied macro path;
    3. a moving-block bootstrap of ARDL residuals, recursively propagated
       through the drawn ARDL autoregressive coefficients.

    The same coefficient draw, macro innovation path and NPL innovation path
    are applied across scenarios within a draw. Scenario contrasts are
    therefore paired. VAR parameters are held fixed; the ARDL coefficient
    draw uses its estimated covariance matrix.

    Output quantiles are conditional predictive intervals under this
    simulation scheme. They exclude uncertainty in scenario calibration,
    model/specification selection, transformations, structural change and
    real-time data vintages. The residual bootstrap assumes the fitted
    innovations are representative of future innovations; diagnose serial
    correlation and heteroskedasticity before use. This is not a causal or
    supervisory stress-testing model.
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
    historical_values = historical_exog.to_numpy(dtype=float)
    if not np.isfinite(historical_values).all():
        raise ValueError("Historical exogenous variables must be complete and finite.")
    if not isinstance(scenarios, dict) or not scenarios:
        raise ValueError("scenarios must be a non-empty mapping of names to DataFrames.")
    if baseline_name not in scenarios:
        raise ValueError(f"A baseline scenario named {baseline_name!r} is required.")
    if not isinstance(draws, int) or isinstance(draws, bool) or draws < 200:
        raise ValueError("draws must be an integer of at least 200.")
    for value, name in ((macro_block_length, "macro_block_length"), (npl_block_length, "npl_block_length")):
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise ValueError(f"{name} must be a positive integer.")
    if not isinstance(significance_level, (int, float)) or not 0 < significance_level < 1:
        raise ValueError("significance_level must lie strictly between 0 and 1.")
    if interval_levels is None:
        coverage_levels = [1.0 - float(significance_level)]
    else:
        if not isinstance(interval_levels, (list, tuple)) or not interval_levels:
            raise ValueError("interval_levels must be a non-empty sequence when supplied.")
        coverage_levels = [float(level) for level in interval_levels]
        if any(not 0 < level < 1 for level in coverage_levels) or len(set(coverage_levels)) != len(coverage_levels):
            raise ValueError("interval_levels must contain unique values strictly between 0 and 1.")
    if not hasattr(fitted_ardl, "model") or not hasattr(fitted_ardl, "cov_params"):
        raise TypeError("fitted_ardl must be fitted statsmodels ARDL results.")
    if not hasattr(fitted_macro_var, "model") or not hasattr(fitted_macro_var, "coefs"):
        raise TypeError("fitted_macro_var must be fitted statsmodels VAR results.")
    if getattr(fitted_ardl.model, "fixed", None) is not None:
        raise NotImplementedError("ARDL models with fixed regressors are not supported.")

    model = fitted_ardl.model
    endog = model.data.orig_endog
    exog = model.data.orig_exog
    if not isinstance(endog, (pd.Series, pd.DataFrame)):
        raise TypeError("Fit the ARDL model with pandas objects carrying an index.")
    columns = list(historical_exog.columns)
    if not isinstance(exog, pd.DataFrame) or list(exog.columns) != columns:
        raise ValueError("historical_exog columns must match the fitted ARDL exogenous variables.")
    if not endog.index.equals(historical_exog.index) or not exog.index.equals(historical_exog.index):
        raise ValueError("historical_exog index must match the fitted ARDL estimation index.")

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
    if not hasattr(fitted_macro_var, "is_stable") or not fitted_macro_var.is_stable():
        raise ValueError("The fitted macro VAR must be stable.")

    var_lags = int(getattr(fitted_macro_var, "k_ar", 0))
    var_residuals = np.asarray(fitted_macro_var.resid, dtype=float)
    var_coefficients = np.asarray(fitted_macro_var.coefs, dtype=float)
    dimension = len(columns)
    if var_lags < 1:
        raise ValueError("The fitted macro VAR must have at least one autoregressive lag.")
    if var_residuals.ndim != 2 or var_residuals.shape[1] != dimension or not np.isfinite(var_residuals).all():
        raise ValueError("Fitted macro VAR residuals must be finite and match the macro dimension.")
    if var_coefficients.shape != (var_lags, dimension, dimension) or not np.isfinite(var_coefficients).all():
        raise ValueError("Fitted macro VAR coefficient matrices have an incompatible shape.")
    if macro_block_length > len(var_residuals):
        raise ValueError("macro_block_length cannot exceed the number of fitted VAR residuals.")

    ardl_residuals = np.asarray(fitted_ardl.resid, dtype=float).reshape(-1)
    if len(ardl_residuals) < npl_block_length or not np.isfinite(ardl_residuals).all():
        raise ValueError("Fitted ARDL residuals must be finite and long enough for npl_block_length.")
    if npl_block_length > len(ardl_residuals):
        raise ValueError("npl_block_length cannot exceed the number of fitted ARDL residuals.")
    ardl_residuals = ardl_residuals - ardl_residuals.mean()

    params = np.asarray(fitted_ardl.params, dtype=float).reshape(-1)
    covariance = np.asarray(fitted_ardl.cov_params(), dtype=float)
    if covariance.shape != (len(params), len(params)):
        raise ValueError("ARDL parameter covariance matrix has an incompatible shape.")
    if not np.isfinite(params).all() or not np.isfinite(covariance).all():
        raise ValueError("ARDL parameters and covariance matrix must be finite.")
    covariance = (covariance + covariance.T) / 2
    eigenvalues, eigenvectors = np.linalg.eigh(covariance)
    tolerance = max(1.0, float(np.max(np.abs(eigenvalues)))) * 1e-10
    if float(eigenvalues.min()) < -tolerance:
        raise ValueError("ARDL parameter covariance matrix must be positive semidefinite.")
    covariance_psd = (eigenvectors * np.clip(eigenvalues, 0.0, None)) @ eigenvectors.T

    param_names = list(model.data.param_names)
    endog_name = str(getattr(model, "endog_names", getattr(model.data, "ynames", "y")))
    ar_lags = list(getattr(model, "ar_lags", []) or [])
    ar_parameter_positions = {}
    for lag in ar_lags:
        parameter_name = f"{endog_name}.L{lag}"
        if parameter_name not in param_names:
            raise ValueError(f"Could not locate ARDL autoregressive parameter {parameter_name!r}.")
        ar_parameter_positions[int(lag)] = param_names.index(parameter_name)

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
        _validate_future_index(endog.index, path.index)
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

    horizon = int(common_horizon)
    nobs = len(endog)
    rng = np.random.default_rng(seed)
    centered_var_residuals = var_residuals - var_residuals.mean(axis=0, keepdims=True)
    parameter_draws = rng.multivariate_normal(params, covariance_psd, size=draws)
    simulated = {name: np.empty((draws, horizon), dtype=float) for name in prepared}

    def sample_blocks(values: np.ndarray, length: int) -> np.ndarray:
        blocks = []
        while sum(len(block) for block in blocks) < horizon:
            start = int(rng.integers(0, len(values) - length + 1))
            blocks.append(values[start:start + length])
        return np.concatenate(blocks, axis=0)[:horizon]

    for draw_index in range(draws):
        macro_innovations = sample_blocks(centered_var_residuals, macro_block_length)
        macro_deviations = np.zeros((horizon, dimension), dtype=float)
        for t in range(horizon):
            value = macro_innovations[t].copy()
            for lag in range(1, var_lags + 1):
                if t - lag >= 0:
                    value += var_coefficients[lag - 1] @ macro_deviations[t - lag]
            macro_deviations[t] = value

        npl_innovations = sample_blocks(ardl_residuals, npl_block_length)
        for name, path in prepared.items():
            macro_path = scenario_stationary[name].to_numpy(dtype=float) + macro_deviations
            macro_path = pd.DataFrame(macro_path, index=common_index, columns=columns)
            for variable in integrated:
                macro_path[variable] = (
                    float(historical_exog[variable].iloc[-1]) + macro_path[variable].cumsum()
                )

            conditional_mean = model.predict(
                params=parameter_draws[draw_index],
                start=nobs,
                end=nobs + horizon - 1,
                dynamic=True,
                exog_oos=macro_path,
            )
            conditional_mean = np.asarray(conditional_mean, dtype=float).reshape(-1)
            if len(conditional_mean) != horizon or not np.isfinite(conditional_mean).all():
                raise RuntimeError("A simulation draw produced invalid conditional ARDL forecasts.")

            npl_deviations = np.zeros(horizon, dtype=float)
            for t in range(horizon):
                value = float(npl_innovations[t])
                for lag, position in ar_parameter_positions.items():
                    if t - lag >= 0:
                        value += float(parameter_draws[draw_index, position]) * npl_deviations[t - lag]
                npl_deviations[t] = value
            predictive_path = conditional_mean + npl_deviations
            if not np.isfinite(predictive_path).all():
                raise RuntimeError("A simulation draw produced non-finite predictive values.")
            simulated[name][draw_index] = predictive_path

    lower_q = float(significance_level) / 2
    upper_q = 1 - lower_q
    baseline_draws = simulated[baseline_name]
    records = []
    for name, values in simulated.items():
        contrasts = values - baseline_draws
        for position, period in enumerate(common_index):
            record = {
                "scenario": name,
                "period": str(period),
                "predictive_mean": float(values[:, position].mean()),
                "predictive_median": float(np.median(values[:, position])),
                "predictive_lower": float(np.quantile(values[:, position], lower_q)),
                "predictive_upper": float(np.quantile(values[:, position], upper_q)),
                "baseline_predictive_mean": float(baseline_draws[:, position].mean()),
                "change_vs_baseline_mean": float(contrasts[:, position].mean()),
                "change_vs_baseline_lower": float(np.quantile(contrasts[:, position], lower_q)),
                "change_vs_baseline_upper": float(np.quantile(contrasts[:, position], upper_q)),
                "draws": int(draws),
                "macro_block_length": int(macro_block_length),
                "npl_block_length": int(npl_block_length),
                "seed": seed,
                "significance_level": float(significance_level),
                "uncertainty_type": "ARDL parameter + joint VAR macro innovations + ARDL residual innovations",
            }
            for level in coverage_levels:
                suffix = int(round(level * 100))
                record[f"predictive_lower_{suffix}"] = float(np.quantile(values[:, position], (1.0 - level) / 2.0))
                record[f"predictive_upper_{suffix}"] = float(np.quantile(values[:, position], 1.0 - (1.0 - level) / 2.0))
                record[f"change_vs_baseline_lower_{suffix}"] = float(np.quantile(contrasts[:, position], (1.0 - level) / 2.0))
                record[f"change_vs_baseline_upper_{suffix}"] = float(np.quantile(contrasts[:, position], 1.0 - (1.0 - level) / 2.0))
            records.append(record)
    result = pd.DataFrame(records)
    numeric = result.select_dtypes(include=[np.number]).to_numpy(dtype=float)
    if not np.isfinite(numeric).all():
        raise RuntimeError("Predictive distribution output contains non-finite values.")
    if (result["predictive_lower"] > result["predictive_upper"]).any():
        raise RuntimeError("Predictive quantile bounds are reversed.")
    return result
