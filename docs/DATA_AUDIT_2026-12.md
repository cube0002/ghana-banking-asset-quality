# Raw-data audit: Ghana banking asset quality

**Audit date:** 8 December 2026  
**Branch:** `portfolio/research-overhaul`  
**Status:** Preliminary source-integrity audit; no raw observations have been changed.

## 1. Scope

This audit checks the raw monthly file `data/raw/data_first.csv` and compares selected observations with Bank of Ghana statistical publications. It is a source-integrity review, not an econometric results report.

## 2. Monthly sample and missingness

The file contains 192 dated monthly observations from January 2010 to December 2025, with eight numeric series.

| Series | Missing observations | Dates |
|---|---:|---|
| Monetary policy rate | 0 | — |
| CPI | 0 | — |
| USD/GHS exchange rate | 0 | — |
| Total Liquidity (M2+) | 2 | November and December 2025 |
| Gold price | 2 | November and December 2025 |
| Return on assets | 0 | — |
| NPL ratio | 0 | — |
| Capital adequacy ratio | 0 | — |

The missing M2+ and gold-price observations are retained as missing. No forward fill, backward fill or interpolation is justified by this audit.

## 3. Confirmed M2+ series-mapping problem

The project CSV contains unusually low September values for the field labelled `Total Liquidity (M2+)` across 2010–2023. The pattern is not present in the September 2024 and September 2025 values.

The Bank of Ghana's official statistical bulletins confirm that at least the September 2021–2023 values in the project file are not M2+ observations. They are exactly the corresponding Reserve Money (RM) observations:

| Reference month | Value in project CSV, labelled M2+ | Official Total Liquidity (M2+) | Official Reserve Money (RM) |
|---|---:|---:|---:|
| September 2021 | 39,156.13 | 124,596.60 | 39,156.13 |
| September 2022 | 53,503.90 | 160,157.59 | 53,503.90 |
| September 2023 | 63,496.22 | 219,162.17 | 63,496.22 |

Sources:

- Bank of Ghana, *Statistical Bulletin — September 2021*, Monetary Survey, Table 1: https://www.bog.gov.gh/wp-content/uploads/2021/11/Statistical-Bulletin-September-2021.pdf
- Bank of Ghana, *Statistical Bulletin — September 2023*, Monetary Survey, Table 1: https://www.bog.gov.gh/wp-content/uploads/2024/05/Statistical-Bulletin-SEPTEMBER-2023.pdf
- Bank of Ghana, *Statistical Bulletin — December 2021*, Monetary Survey, Table 1: https://www.bog.gov.gh/wp-content/uploads/2022/03/Statistical-Bulletin-DECEMBER-2021.pdf
- Bank of Ghana, *Statistical Bulletin — December 2023*, Monetary Survey, Table 1: https://www.bog.gov.gh/wp-content/uploads/2024/05/Statistical-Bulletin-DECEMBER-2023.pdf

This is strong evidence of a source-series mapping or extraction error in the September observations. The audit does **not** assume that every September value from 2010–2023 is a Reserve Money observation until each year is reconciled against an authoritative source. The raw CSV is preserved unchanged.

## 4. Modelling decision

M2+ is **quarantined** from the formal monthly modelling transformations and unit-root diagnostics until the full historical series has been reconciled.

In particular:

- Do not calculate M2+ log growth from the contaminated series.
- Do not silently substitute the Reserve Money observations with guessed M2+ values.
- Do not interpolate the September observations.
- Do not winsorise or delete them as if they were ordinary statistical outliers.
- Keep M2+ available in the raw data and review table so the issue remains auditable.

The diagnostics notebook now exports the suspicious September observations, their adjacent-month values and a relative-to-neighbour measure to `data/processed/m2_plus_september_source_review.csv`. M2+ is excluded from the core modelling series and its decision-record row is marked as quarantined.

## 5. Next data work

1. Obtain the full monthly M2+ series from a stable Bank of Ghana export or archived monthly statistical bulletins.
2. Reconcile all September 2010–2023 observations and check whether any other months contain series-mapping errors.
3. Record the source vintage, units, publication date and any revisions.
4. Only after reconciliation, rebuild M2+ growth and rerun the unit-root, break and model-eligibility diagnostics.
5. Keep the two November–December 2025 M2+ gaps missing unless an authoritative release supplies the observations.

## 7. Extended September cross-check

The suspicious pattern is not confined to the three years in the initial check. The raw September values for 2010–2023 are listed in `data/audit/m2_plus_september_reconciliation.csv`. Seven years have direct official M2+ level comparisons located so far:

| September | Project CSV value labelled M2+ | Official M2+ | Evidence |
|---|---:|---:|---|
| 2010 | 3,149.77 | 11,171.00 | BoG September 2011 monetary report |
| 2013 | 7,844.67 | 23,998.00 | BoG July 2014 monetary report |
| 2019 | 23,027.84 | 85,873.10 | BoG November 2020 monetary report |
| 2020 | 30,338.05 | 109,134.40 | BoG November 2020 monetary report |
| 2021 | 39,156.13 | 124,596.60 | BoG March 2022 monetary policy report |
| 2022 | 53,503.90 | 160,157.59 | BoG Monetary Survey time-series table |
| 2023 | 63,496.22 | 219,162.17 | BoG November 2023 monetary policy report |

For September 2021–2023, the project CSV values also exactly match the official Reserve Money (RM) observations. This confirms a specific M2+/RM mapping error in those three years. For the other cross-checked years, the M2+ mismatch is confirmed but the exact Reserve Money match has not yet been established. The remaining six September years (2011, 2012, 2014–2018) remain pending direct official cross-checks. The full crosswalk records blanks rather than inferred or interpolated values.

The official sources are linked row-by-row in the CSV. These point-in-time cross-checks are sufficient to keep the entire September 2010–2023 block quarantined, but not to fill in replacement values. The raw series must remain unchanged until the complete monthly source series has been recovered and reconciled.

## 8. Reproducibility boundary

The raw CSV and quarterly GDP source have not been edited. This audit is based on parsing the repository's raw monthly file and checking selected values against the cited Bank of Ghana publications. The notebook has been updated to quarantine M2+, but a full local notebook execution and empirical test run are still required before its generated outputs can be treated as reproduced results.
