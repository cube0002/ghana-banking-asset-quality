# Raw-data audit: Ghana banking asset quality

**Audit date:** 8 December 2026  
**Branch:** `portfolio/research-overhaul`  
**Status:** Updated after the 8 December 2026 Bank of Ghana Database Portal export; the original comparison below is retained as a historical audit of the pre-refresh file.

**Important:** Sections 2–5 describe the pre-refresh 2010–2025 file and its then-current M2+ quarantine. Section 7 supersedes those operational decisions using the full portal export; the refreshed source file is now used for the project.\n\n## 1. Scope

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

The Bank of Ghana's official statistical bulletins confirm that multiple September values in the project file are not M2+ observations. The September 2015 and September 2018 checks now also confirm that the project values match Reserve Money exactly, not M2+. The September 2011–2023 project values all match the corresponding official Reserve Money (RM) observations exactly or to published rounding, rather than M2+. The September 2010 value is also close to the later-vintage RM figure, although it differs by 1.77. By contrast, the September 2024 and 2025 project values match official M2+ to published precision:

| Reference month | Value in project CSV, labelled M2+ | Official Total Liquidity (M2+) | Official Reserve Money (RM) |
|---|---:|---:|---:|
| September 2011 | 4,341.41 | 15,851.00 | 4,341.00 |
| September 2012 | 6,481.85 | 20,412.00 | 6,482.00 |
| September 2013 | 7,844.67 | 23,998.00 | 7,844.70 |
| September 2014 | 10,619.49 | 32,052.00 | 10,619.50 |
| September 2015 | 11,354.60 | 39,524.60 | 11,354.60 |
| September 2016 | 15,398.54 | 48,344.65 | 15,398.54 |
| September 2017 | 17,321.66 | 59,491.10 | 17,321.66 |
| September 2018 | 20,196.06 | 73,821.71 | 20,196.06 |
| September 2019 | 23,027.84 | 85,873.10 | 23,027.84 |
| September 2020 | 30,338.05 | 109,134.40 | 30,338.05 |
| September 2021 | 39,156.13 | 124,596.60 | 39,156.13 |
| September 2022 | 53,503.90 | 160,157.59 | 53,503.90 |
| September 2023 | 63,496.22 | 219,162.17 | 63,496.22 |
| September 2024 | 311,180.28 | 311,180.28 | 120,771.47 |
| September 2025 | 353,955.08 | 353,955.08 | 112,482.40 |

Sources:

- Bank of Ghana, *Quarterly Bulletin, July–September 2013*, Table 4.1: https://www.bog.gov.gh/wp-content/uploads/2019/07/Q3-2013.pdf
- Bank of Ghana, *Statistical Bulletin — December 2017*, Monetary Survey, Table 1: https://www.bog.gov.gh/wp-content/uploads/2019/07/Statistical_Bulletin_December_2017-1.pdf
- Bank of Ghana, *Quarterly Bulletin — Q3 2020*, Table 4.1: https://www.bog.gov.gh/wp-content/uploads/2021/02/THIRD_QUARTER_BULLETIN-2020.pdf
- Bank of Ghana, *Quarterly Bulletin, July–September 2015*, Table 4.1: https://www.bog.gov.gh/wp-content/uploads/2019/07/Q3-2015.pdf
- Bank of Ghana, *Monthly Statistical Bulletin — September 2018*, Monetary Survey, Table 1: https://www.bog.gov.gh/wp-content/uploads/2019/07/Statistical-Bulletin-September-2018-1.pdf
- Bank of Ghana, *Statistical Bulletin — September 2021*, Monetary Survey, Table 1: https://www.bog.gov.gh/wp-content/uploads/2021/11/Statistical-Bulletin-September-2021.pdf
- Bank of Ghana, *Statistical Bulletin — September 2023*, Monetary Survey, Table 1: https://www.bog.gov.gh/wp-content/uploads/2024/05/Statistical-Bulletin-SEPTEMBER-2023.pdf
- Bank of Ghana, *Statistical Bulletin — December 2021*, Monetary Survey, Table 1: https://www.bog.gov.gh/wp-content/uploads/2022/03/Statistical-Bulletin-DECEMBER-2021.pdf
- Bank of Ghana, *Statistical Bulletin — December 2023*, Monetary Survey, Table 1: https://www.bog.gov.gh/wp-content/uploads/2024/05/Statistical-Bulletin-DECEMBER-2023.pdf
- Bank of Ghana, *Monthly Statistical Bulletin — September 2025*, Monetary Survey, Table 1: https://www.bog.gov.gh/wp-content/uploads/2026/02/Statistical-Bulletin_Approved_Monthly_SEPT_V1.pdf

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

## 6. Extended September cross-check

The suspicious pattern is not confined to the three years in the initial check. The raw September values for 2010–2023 are listed in `data/audit/m2_plus_september_reconciliation.csv`. All 16 September observations from 2010 through 2025 now have direct official M2+ level comparisons:

| September | Project CSV value labelled M2+ | Official M2+ | Evidence |
|---|---:|---:|---|
| 2010 | 3,149.77 | 11,464.00 (2010 report); 11,171.00 (2011 report) | BoG December 2010 and December 2011 monetary reports |
| 2011 | 4,341.41 | 15,851.00 | BoG December 2011 report; project value matches Reserve Money (4,341) to rounding |
| 2012 | 6,481.85 | 20,412.00 | BoG July 2013 report; project value matches Reserve Money (6,482) to rounding |
| 2013 | 7,844.67 | 23,998.00 | BoG July 2014 monetary report |
| 2014 | 10,619.49 | 32,052.00 | BoG November 2014 report; project value matches Reserve Money (10,619) to rounding |
| 2015 | 11,354.60 | 39,524.60 | BoG Q3 2015 bulletin; project value exactly matches Reserve Money (11,354.60) |
| 2016 | 15,398.54 | 48,344.65 | BoG Q3 2017 statistical bulletin |
| 2017 | 17,321.66 | 59,491.10 | BoG Q3 2017 statistical bulletin |
| 2018 | 20,196.06 | 73,821.71 | BoG September 2018 bulletin; project value exactly matches Reserve Money (20,196.06) |
| 2019 | 23,027.84 | 85,873.10 | BoG November 2020 monetary report |
| 2020 | 30,338.05 | 109,134.40 | BoG November 2020 monetary report |
| 2021 | 39,156.13 | 124,596.60 | BoG March 2022 monetary policy report |
| 2022 | 53,503.90 | 160,157.59 | BoG Monetary Survey time-series table |
| 2023 | 63,496.22 | 219,162.17 | BoG November 2023 monetary policy report |
| 2024 | 311,180.28 | 311,180.28 | BoG September 2025 bulletin; project value matches M2+ to published precision |
| 2025 | 353,955.08 | 353,955.08 | BoG September 2025 bulletin; project value matches M2+ to published precision |

Every September from 2011 through 2023 now has an official RM cross-check: the project value matches RM exactly or to published rounding in all 13 years, while the official M2+ level is substantially higher. The 2010 value is close to RM but differs by 1.77. This is strong evidence that the September 2011–2023 block was populated from the Reserve Money series rather than M2+. The September 2024 and 2025 project values match official M2+ to published precision, providing clean endpoint checks after the suspect historical block. The September 2024 and 2025 project values match official M2+ to published precision, providing clean endpoint checks after the suspect historical block. The 2010 example also illustrates source-vintage revisions: one BoG report records September 2010 M2+ as 11,464, while a later report records 11,171. The full crosswalk records blanks rather than inferred or interpolated values.

The official sources are linked row-by-row in the CSV. These point-in-time cross-checks are sufficient to keep the entire September 2010–2023 block quarantined, but not to fill in replacement values. The raw series must remain unchanged until the complete monthly source series has been recovered and reconciled.

## 7. Monthly cross-checks against Bank of Ghana publications

### 2018–2020 selected months

A 17-observation cross-check for August–September 2018, July–September and December 2019, January–October 2020 and December 2020 uses archived Bank of Ghana monetary reports. Thirteen observations match M2+ at the project file's published precision. September 2018, September 2019 and September 2020 match Reserve Money instead. December 2020 differs from the March 2021 Bank of Ghana M2+ value by GH¢42.70 million; the difference is recorded as a source-vintage discrepancy pending reconciliation, not as a confirmed mapping error.

The 2018–2020 crosswalk is stored in `data/audit/m2_plus_monthly_validation_2018_2020.csv`. The source reports provide M2+ levels and, for selected months, Reserve Money values.

### 2021–2022 monthly observations

A full-month comparison is now available for 2021 and January–October 2022 using the Bank of Ghana's live Monthly Monetary Survey table. The official page lists Total Liquidity (M2+) and Reserve Money as separate monthly variables, both in millions of Ghana cedis. Comparing the project file at its published one-decimal precision gives:

| Period | Months checked | Matches official M2+ | Matches Reserve Money instead |
|---|---:|---:|---:|
| 2021 | 12 | 11 | 1 (September) |
| January–October 2022 | 10 | 9 | 1 (September) |
| **Total** | **22** | **20** | **2 (both September)** |

Across the 39 selected monthly observations now checked from August 2018 through October 2022, 33 match official M2+ at the project file's precision, five match Reserve Money instead (September 2018–2022), and one has an unresolved source-vintage difference (December 2020). This is a targeted validation sample, not a complete monthly audit of every date in the 2010–2025 file.

The project values differ from the official M2+ values by no more than GH¢0.06 million in the 20 matching months, consistent with the project's one-decimal rounding. In September 2021 and September 2022, the project values match Reserve Money exactly and differ materially from M2+.

The 2021–2022 monthly crosswalk is stored in `data/audit/m2_plus_monthly_validation_2021_2022.csv`. The Bank of Ghana page currently displays November and December 2022 as 0.00; these are treated as unavailable in this validation and are not compared as genuine zero observations.

This narrows the observed issue: it is not evidence that the whole 2021–2022 monthly M2+ series is corrupted. In the 22-month window checked, the mapping error is isolated to September in both years. However, the whole M2+ series remains excluded from formal modelling diagnostics until equivalent month-by-month checks are completed for the earlier years and the rest of the sample. This avoids silently assuming that the pattern is confined to the observed years.

## 8. Reproducibility boundary

The raw CSV and quarterly GDP source have not been edited. This audit is based on parsing the repository's raw monthly file and checking selected values against the cited Bank of Ghana publications. The notebook has been updated to quarantine M2+, but a full local notebook execution and empirical test run are still required before its generated outputs can be treated as reproduced results.


## 7. Full portal-export reconciliation and sample extension (8 December 2026)

### Source and coverage

The user supplied a CSV export from the Bank of Ghana Database Portal. The original export is preserved as `data/raw/bog_database_portal_export_2026-12-08.csv`; the standardized project source `data/raw/data_first.csv` has been rebuilt from it without changing the provider's numeric observations. The export contains 248 unique monthly observations from January 2006 through August 2026. All eight exported variables have values in all 248 rows. The comparison with the previous project file covers 192 common months, January 2010–December 2025.

The standardized raw file retains the project's original column order and `DD/MM/YYYY` date convention. The monthly cleaned file and the GDP-joined master file have been regenerated. The latter ends in July 2025 because quarterly GDP ends at 2025Q3 and is linearly interpolated only to the quarter's first month; no monthly GDP observations are created beyond that source endpoint.

### Variable-by-variable comparison

| Variable | Overlap | Exact matches | Differences greater than 0.1 | Main finding |
|---|---:|---:|---:|---|
| Monetary Policy Rate | 192 | 192 | 0 | Exact match |
| CPI | 192 | 192 | 0 | Exact match |
| USD/GHS exchange rate | 192 | 0 | 110 | New series mnemonic; definition/continuity review required |
| Total Liquidity (M2+) | 190 comparable values | 29 | 17 | Historical September mapping corrected; two old missing months supplied |
| Gold price | 190 comparable values | 161 | 4 | Four 2023 differences; two old missing months supplied |
| Return on Assets | 192 | 1 | 0 | Maximum difference 0.005 percentage points |
| Non-Performing Loan Ratio | 192 | 20 | 0 | Maximum difference 0.005 percentage points |
| Capital Adequacy Ratio | 192 | 27 | 0 | Maximum difference 0.004977 percentage points |

The full observation-level comparison and the summary statistics are available in:

- `data/audit/monthly_series_reconciliation_2026-12-08.csv`
- `data/audit/monthly_series_reconciliation_summary_2026-12-08.csv`

### Interpretation of the differences

**Monetary policy rate and CPI.** All 192 common-month values match exactly.

**Banking-sector ratios.** ROA, NPL and CAR are within 0.005 percentage points of the previous file in every overlapping month. These are consistent with differences in displayed precision, not evidence of a material change in the series.

**M2+.** The portal export supplies the correct Total Liquidity (M2+) history in the months where the previous file had September values matching Reserve Money. It also supplies November and December 2025, which were missing previously. There are 17 differences greater than 0.1 in the 192-month overlap: the 14 September observations from 2010–2023, September 2025, December 2023 and February 2024. The September mapping issue is therefore corrected in the refreshed source. September 2025 and the two small differences should be treated as source-vintage changes unless a further release comparison establishes otherwise. M2+ is no longer quarantined solely because of the old September mapping error; its stationarity and break properties still need to be tested before model selection.

**Exchange rate.** The previous source metadata identifies the exchange-rate series as `GHA_EXR_1`; the portal export identifies it as `GHA_EXR-05`. The portal metadata describes its unit as GHC per Foreign Currency, while the column label says monthly-average USD exchange rate. Although the source is Bank of Ghana and the labels appear related, the different mnemonic and 110 differences greater than 0.1 (14 greater than 1) mean that this is not safely described as a routine revision. The refreshed project file uses the portal-export series as supplied, but the definition and continuity break must be verified before drawing long-run conclusions from FX.

**Gold price.** The old file and portal export differ by more than 0.1 in four overlapping months: January 2023, May 2023, June 2023 and July 2023. The old November and December 2025 values were missing; the export supplies both. The export's metadata says the first observation is January 2010, even though its data rows contain values from January 2006. The earlier observations are retained exactly as exported, but the metadata inconsistency should be checked with the provider before treating the pre-2010 segment as fully validated.

### Sample-window decision

The monthly source window is now **January 2006–August 2026 (248 monthly observations)**. The GDP source remains **2006Q1–2025Q3**. Monthly analyses that do not require GDP can use the refreshed monthly window, subject to variable-specific checks. Analyses that require GDP are constrained by the shorter GDP source window and by the existing monthly alignment rule. Do not claim that every model uses all 248 months.

### Modelling and reproducibility decision

- The M2+ source-mapping quarantine has been lifted because the new source export supplies the full monthly M2+ series, including the formerly mis-mapped September observations.
- M2+ has been added to the candidate log-level and growth transformations in the diagnostics notebook. It is not automatically admitted to a final regression or VAR; unit-root, break and model-eligibility evidence must still be reviewed.
- The exchange-rate series is refreshed to the portal export, but the mnemonic change must remain explicit in any interpretation and model specification.
- The raw portal export is preserved separately from the normalized project CSV. The full overlap comparison is retained as an audit trail.
- The previous September crosswalk files remain useful historical evidence about the pre-refresh file; they are not the current modelling input.
