"""Structural checks for reproducible research notebooks."""

import ast
import csv
import json
import re
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DIAGNOSTICS_NOTEBOOK = ROOT / "notebooks" / "03_time_series_diagnostics.ipynb"


def _load_diagnostics_notebook():
    """Load the diagnostics notebook and validate its basic nbformat structure."""
    with DIAGNOSTICS_NOTEBOOK.open(encoding="utf-8") as notebook_file:
        notebook = json.load(notebook_file)

    assert notebook["nbformat"] == 4
    assert isinstance(notebook["cells"], list)
    return notebook


def test_time_series_diagnostics_notebook_code_cells_parse():
    """Every Python code cell should be syntactically valid Python."""
    notebook = _load_diagnostics_notebook()

    code_cells = [
        (index, cell)
        for index, cell in enumerate(notebook["cells"])
        if cell.get("cell_type") == "code"
    ]
    assert code_cells, "The diagnostics notebook contains no Python code cells."

    for index, cell in code_cells:
        source = cell.get("source", "")
        if isinstance(source, list):
            source = "".join(source)
        ast.parse(source, filename=f"03_time_series_diagnostics.ipynb cell {index}")


def test_time_series_diagnostics_notebook_contains_required_checks():
    """The notebook should retain the agreed diagnostics and a disabled VAR gate."""
    notebook = _load_diagnostics_notebook()
    all_source = "\n".join(
        "".join(cell.get("source", []))
        if isinstance(cell.get("source", ""), list)
        else cell.get("source", "")
        for cell in notebook["cells"]
    )

    # The notebook delegates ADF, PP and KPSS to the shared package engine.
    # Keep implementation-specific test classes out of notebook orchestration.
    unit_root_module = ROOT / "src" / "ghana_banking" / "econometrics" / "unit_root.py"
    unit_root_source = unit_root_module.read_text(encoding="utf-8")

    assert "run_unit_root_suite" in all_source
    assert "PhillipsPerron" in unit_root_source
    assert "KPSS" in unit_root_source
    break_module = ROOT / "src" / "ghana_banking" / "econometrics" / "structural_breaks.py"
    break_source = break_module.read_text(encoding="utf-8")
    assert "run_zivot_andrews_test" in all_source
    assert "zivot_andrews" in break_source
    assert "break_date" in break_source
    assert "monthly_unit_root_tests.csv" in all_source
    assert "quarterly_gdp_unit_root_tests.csv" in all_source
    assert "RUN_CANDIDATE_VAR_LAG_SELECTION = False" in all_source
    assert "GDP_Real" in all_source
    assert "RUN_PARAMETER_STABILITY = False" in all_source
    assert "assess_model_eligibility" in all_source
    assert "run_ols_stability_diagnostics" in all_source
    assert "RUN_JOHANSEN_TEST = False" in all_source
    assert "run_johansen_cointegration_test" in all_source
    assert "RUN_ARDL_BOUNDS_TEST = False" in all_source
    assert "fit_ardl_bounds_model" in all_source
    assert "RUN_VECM_ESTIMATION = False" in all_source
    assert "fit_vecm_model" in all_source
    assert "RUN_RESIDUAL_DIAGNOSTICS = False" in all_source
    assert "run_ols_residual_diagnostics" in all_source
    assert "RUN_VAR_CHRONOLOGICAL_BACKTEST = False" in all_source
    assert "RUN_VAR_IRF_MONTE_CARLO_BANDS = False" in all_source
    assert "expanding_window_var_backtest" in all_source
    assert "impulse_response_bands" in all_source
    assert "RUN_AR_BENCHMARK_BACKTEST = False" in all_source
    assert "expanding_window_ar_backtest" in all_source
    assert "RUN_HISTORICAL_SCENARIO_CALIBRATION = False" in all_source
    assert "calibrate_historical_scenario_paths" in all_source
    assert "forecast_ardl_scenarios" in all_source
    assert "RUN_SCENARIO_SENSITIVITY = False" in all_source
    assert "run_ardl_scenario_sensitivity" in all_source
    assert "RUN_JOINT_SCENARIO_CALIBRATION = False" in all_source
    assert "calibrate_joint_historical_scenario_paths" in all_source
    assert "RUN_JOINT_SCENARIO_WEIGHT_SENSITIVITY = False" in all_source
    assert "severity_weights=scheme_weights" in all_source
    assert "RUN_JOINT_SCENARIO_BLOCK_LENGTH_SENSITIVITY = False" in all_source
    assert "block_length=episode_length" in all_source
    assert "RUN_JOINT_SCENARIO_PARAMETER_UNCERTAINTY = False" in all_source
    assert "forecast_ardl_parameter_uncertainty" in all_source
    assert "RUN_ARDL_MODEL_SELECTION_SENSITIVITY = False" in all_source
    assert "run_ardl_model_selection_sensitivity" in all_source
    assert "RUN_SCENARIO_HISTORICAL_SUPPORT_AUDIT = False" in all_source
    assert "audit_scenario_historical_support" in all_source
    assert "RUN_CONDITIONAL_ARDL_BACKTEST = False" in all_source
    assert "expanding_window_ardl_backtest" in all_source


def test_time_series_notebook_exposes_operational_ardl_backtest_gate():
    notebook = _load_diagnostics_notebook()
    all_source = "\\n".join(
        "".join(cell.get("source", []))
        if isinstance(cell.get("source", ""), list)
        else cell.get("source", "")
        for cell in notebook["cells"]
    )
    assert "RUN_OPERATIONAL_ARDL_BACKTEST = False" in all_source
    assert "expanding_window_operational_ardl_backtest" in all_source


def test_time_series_notebook_exposes_joint_macro_operational_backtest_gate():
    notebook = _load_diagnostics_notebook()
    all_source = "\\n".join(
        "".join(cell.get("source", []))
        if isinstance(cell.get("source", ""), list)
        else cell.get("source", "")
        for cell in notebook["cells"]
    )
    assert "RUN_JOINT_MACRO_OPERATIONAL_ARDL_BACKTEST = False" in all_source
    assert "expanding_window_joint_macro_ardl_backtest" in all_source
    assert "ardl_joint_macro_operational_metrics.csv" in all_source


def test_time_series_notebook_exposes_joint_macro_uncertainty_gate():
    notebook = _load_diagnostics_notebook()
    source = "\n".join(
        "".join(cell.get("source", []))
        for cell in notebook["cells"]
        if cell.get("cell_type") == "code"
    )
    assert "RUN_JOINT_MACRO_UNCERTAINTY = False" in source
    assert "forecast_ardl_macro_uncertainty" in source
    assert "ardl_joint_macro_uncertainty.csv" in source


def test_time_series_notebook_exposes_combined_predictive_distribution_gate():
    notebook = _load_diagnostics_notebook()
    all_source = "\n".join(
        "".join(cell.get("source", []))
        if isinstance(cell.get("source", ""), list)
        else cell.get("source", "")
        for cell in notebook["cells"]
    )
    assert "RUN_JOINT_ARDL_PREDICTIVE_DISTRIBUTION = False" in all_source
    assert "forecast_ardl_predictive_distribution" in all_source
    assert "ardl_joint_predictive_distribution.csv" in all_source

def test_m2_plus_is_available_after_portal_export_reconciliation():
    """The refreshed portal series is a candidate, not an automatically selected regressor."""
    notebook = _load_diagnostics_notebook()
    all_source = "\n".join(
        "".join(cell.get("source", []))
        if isinstance(cell.get("source", ""), list)
        else cell.get("source", "")
        for cell in notebook["cells"]
    )

    assert 'core_levels["log M2+"]' in all_source
    assert 'candidate_changes["M2+ growth (monthly log change, %)"]' in all_source
    assert "M2+ source mapping has been reconciled" in all_source
    assert "Quarantined pending reconciliation" not in all_source


def test_monthly_source_covers_jan_2006_to_aug_2026():
    """The normalized monthly source should contain 248 unique monthly rows."""
    source = ROOT / "data" / "raw" / "data_first.csv"
    with source.open(encoding="utf-8", newline="") as source_file:
        rows = list(csv.DictReader(source_file))

    dated_rows = [
        row for row in rows
        if re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", row["Name of Series"] or "")
    ]
    dates = [
        datetime.strptime(row["Name of Series"], "%d/%m/%Y")
        for row in dated_rows
    ]

    assert len(dated_rows) == 248
    assert dates[0] == datetime(2006, 1, 1)
    assert dates[-1] == datetime(2026, 8, 1)
    assert len(set(dates)) == 248
    assert all(row["Total Liquidity (M2+)"] for row in dated_rows)



def test_m2_plus_september_crosswalk_confirms_historical_rm_mapping():
    """The 2011–2023 September values map to RM, while 2024–2025 match M2+."""
    crosswalk = ROOT / "data" / "audit" / "m2_plus_september_reconciliation.csv"
    with crosswalk.open(encoding="utf-8", newline="") as crosswalk_file:
        rows = list(csv.DictReader(crosswalk_file))

    historical_rows = {
        row["reference_month"]: row
        for row in rows
        if "2011-09" <= row["reference_month"] <= "2023-09"
    }
    assert len(historical_rows) == 13

    for reference_month, row in historical_rows.items():
        project_value = float(row["project_csv_value_labelled_m2plus"])
        official_m2plus = float(row["official_m2plus_value"])
        official_rm = float(row["official_reserve_money_value"])

        assert abs(project_value - official_rm) <= 0.5, reference_month
        assert abs(project_value - official_m2plus) > 1000, reference_month
        assert row["official_source_url"]

    for reference_month in ("2024-09", "2025-09"):
        row = next(
            row for row in rows if row["reference_month"] == reference_month
        )
        project_value = float(row["project_csv_value_labelled_m2plus"])
        official_m2plus = float(row["official_m2plus_value"])
        official_rm = float(row["official_reserve_money_value"])

        assert abs(project_value - official_m2plus) < 0.01
        assert abs(project_value - official_rm) > 1000



def test_m2_plus_monthly_validation_matches_official_series_except_september():
    """The 2021–2022 monthly crosswalk should isolate the September mapping error."""
    crosswalk = (
        ROOT / "data" / "audit" / "m2_plus_monthly_validation_2021_2022.csv"
    )
    with crosswalk.open(encoding="utf-8", newline="") as crosswalk_file:
        rows = list(csv.DictReader(crosswalk_file))

    assert len(rows) == 22
    m2_matches = [
        row for row in rows
        if row["assessment"] == "Matches M2+ at project one-decimal precision"
    ]
    rm_mismatches = [
        row for row in rows
        if row["assessment"] == "Matches Reserve Money; M2+ mapping error"
    ]

    assert len(m2_matches) == 20
    assert len(rm_mismatches) == 2
    assert {row["reference_month"] for row in rm_mismatches} == {
        "2021-09", "2022-09"
    }

    for row in m2_matches:
        assert float(row["absolute_difference_from_m2plus"]) <= 0.06
        assert row["source_url"]

    for row in rm_mismatches:
        assert abs(
            float(row["project_csv_m2plus"])
            - float(row["official_bog_reserve_money"])
        ) < 0.01
        assert abs(
            float(row["project_csv_m2plus"])
            - float(row["official_bog_m2plus"])
        ) > 1000



def test_m2_plus_2018_2020_monthly_crosswalk_distinguishes_mapping_and_vintage():
    """2018–2020 monthly checks should separate RM swaps from source revisions."""
    crosswalk = (
        ROOT / "data" / "audit" / "m2_plus_monthly_validation_2018_2020.csv"
    )
    with crosswalk.open(encoding="utf-8", newline="") as crosswalk_file:
        rows = list(csv.DictReader(crosswalk_file))

    assert len(rows) == 17
    assessments = {}
    for row in rows:
        assessments[row["reference_month"]] = row["assessment"]

    assert sum(
        value == "Matches M2+ at project one-decimal precision"
        for value in assessments.values()
    ) == 13
    assert {
        month for month, value in assessments.items()
        if value == "Matches Reserve Money; M2+ mapping error"
    } == {"2018-09", "2019-09", "2020-09"}
    assert assessments["2020-12"] == (
        "Source-vintage discrepancy; investigate revision"
    )

    december = next(row for row in rows if row["reference_month"] == "2020-12")
    assert float(december["absolute_difference_from_m2plus"]) == 42.70
    assert december["publication_vintage"] == "March 2021 report"
