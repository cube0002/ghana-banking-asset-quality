# Building a Ghana Banking Asset Quality Research Project

I am building an applied financial econometrics project to investigate how non-performing loans (NPLs) in Ghana's banking sector move alongside monetary, price, exchange-rate and real-economy conditions.

I am developing the project in stages: assembling and documenting the data, building a reproducible Python workflow, exploring the relationships in the data, and testing regression, multivariate time-series and scenario-based approaches. The goal is to understand what the available aggregate evidence can—and cannot—tell us about banking-sector credit risk.

**This is a work in progress.** I am still validating the data pipeline, checking model assumptions, improving out-of-sample evaluation and refining the interpretation of results. I will update the findings as those checks are completed; I do not present exploratory outputs as established conclusions.

## Research question

**How have macroeconomic conditions and banking-sector indicators moved alongside the NPL ratio in Ghana, and what do econometric and scenario-based models suggest about the transmission of macro-financial shocks?**

The forward-looking methodology, hypotheses, data-frequency rules and model-selection framework are documented in [the research design and econometric protocol](docs/RESEARCH_DESIGN.md). The protocol defines how the analysis will be conducted; it is not a claim that the empirical tests or findings are complete.

I am organising the work around four tasks:

1. Describe the evolution of the NPL ratio and selected macro-financial indicators.
2. Examine contemporaneous associations between NPLs and potential explanatory variables.
3. Explore dynamic relationships among selected variables using a vector autoregression (VAR).
4. Translate selected macroeconomic assumptions into conditional NPL scenarios.

## Data

The repository contains two source files:

- data/raw/data_first.csv: standardized monthly banking and macro-financial indicators.
- data/raw/bog_database_portal_export_2026-12-08.csv: archived Bank of Ghana Database Portal export used for the December 2026 refresh.
- data/raw/data_first2.csv: quarterly real GDP observations.

The monthly source file now contains 248 observations from January 2006 to August 2026, based on the Bank of Ghana Database Portal export dated 8 December 2026. The quarterly GDP source remains at 2006Q1–2025Q3. The monthly indicator window therefore extends beyond the available GDP window; models requiring GDP will have a shorter sample. These are source-file coverage dates, not a claim that every model uses every observation.

| Indicator | Description | Source recorded in the source file |
|---|---|---|
| NPL ratio | Non-performing loans ratio | Bank of Ghana |
| Monetary policy rate | Policy interest rate | Bank of Ghana |
| CPI | Consumer price index | Ghana Statistical Service |
| Exchange rate | Ghana cedi per US dollar | Bank of Ghana |
| Broad money | Monetary aggregate (M2+) | Bank of Ghana |
| Gold price | Realised gold price, USD per fine ounce | Reuters |
| Return on assets | Banking-sector profitability indicator | Bank of Ghana |
| Capital adequacy ratio | Banking-sector capital indicator | Bank of Ghana |
| Real GDP | Quarterly GDP at 2013 prices | Ghana Statistical Service |

See data/README.md for the variable dictionary and source notes.

A full monthly comparison against the 8 December 2026 Bank of Ghana Database Portal export is now documented in [the source reconciliation audit](docs/DATA_AUDIT_2026-12.md) and its machine-readable comparison files. The export resolves the previous M2+ September mapping problem and supplies November–December 2025 observations. It also introduces a different exchange-rate series mnemonic (`GHA_EXR-05` rather than the previous `GHA_EXR_1`), so the exchange-rate history is treated as a series-definition/vintage change requiring review rather than a routine rounding update. The new portal export is preserved separately, and the standardized monthly source file is rebuilt from it.


### Frequency and measurement

Most banking and macro-financial series are monthly, while real GDP is quarterly. The current monthly preparation workflow converts quarterly GDP to a monthly index by linear interpolation so that it can be aligned with monthly indicators. Those interpolated values are estimates between quarterly observations; they are **not observed monthly GDP**. I have also added `load_quarterly_gdp()` to preserve the original quarterly observations for analysis at their source frequency. This allows me to compare a quarterly specification with monthly workflows rather than treating interpolated GDP as genuine monthly information.

The December 2026 portal export contains 248 monthly observations and no blank values across the eight exported variables. However, the provider metadata lists January 2010 as the first observation for the gold-price series even though the export contains values from January 2006; this metadata inconsistency is recorded in the audit. Estimation samples should still be reported for each model because GDP has a shorter source window and transformations can change the effective sample.

## Analytical approach

### Exploratory analysis

I use the notebooks to examine the time paths, distributions and pairwise relationships of the main indicators. I treat the figures in figures/ as exploratory outputs and interpret them alongside the notebook code and data definitions.

### Time-series diagnostics

The dedicated diagnostics workflow in `notebooks/03_time_series_diagnostics.ipynb` compares ADF, Phillips–Perron and KPSS evidence for the core monthly series in levels and first differences. It includes a one-break unit-root sensitivity test with an estimated break date, a large-change screening audit and a separate quarterly GDP check using the original GDP frequency. Reusable tools also provide OLS CUSUM and Hansen parameter-stability tests, rolling-window coefficients, Breusch–Godfrey/Breusch–Pagan/White/ARCH/RESET/Jarque–Bera residual diagnostics with HAC inference, Johansen trace and maximum-eigenvalue cointegration-rank tests, a conservative model-eligibility screen, and a guarded ARDL/UECM bounds-estimation workflow. Stability, residual-diagnostic, cointegration and ARDL exercises are gated: they must only be run after the relevant integration and specification decisions have been reviewed. The workflow does not mechanically assign integration orders or choose a final model. The notebook and its execution sequence are documented in [the usage guide](docs/USAGE.md#run-the-notebooks-and-tests).

### OLS regression

I have built a reusable ordinary least squares wrapper as a descriptive conditional-association baseline. With trending macroeconomic series, serially correlated residuals and possible structural changes, a high in-sample fit or a small conventional p-value is not, by itself, evidence of a stable economic relationship or causality.

Previously reported coefficient significance and fit statistics are not presented here as independently verified headline findings. They should be regenerated from the current data and code before being used in a research summary.

### Vector autoregression

The VAR workflow estimates multivariate lag models, checks companion-matrix stability, Portmanteau residual whiteness and joint residual normality, and provides reproducible pointwise Monte Carlo impulse-response bands. A guarded VECM estimator is also available for reviewed I(1) systems with a manually selected, Johansen-supported cointegration rank. Orthogonalized responses are explicitly identified as Cholesky-order-dependent; reduced-form responses are not structural shocks. An expanding-window forecast backtest re-estimates a fixed-lag VAR at each chronological origin and compares MAE/RMSE by horizon with an expanding historical-mean benchmark. Both workflows are gated until stationarity, lag selection and residual adequacy have been reviewed. Backtest preprocessing and any data-driven selection must use only the information available at each forecast origin.

### Scenario analysis

I retain the original standardised linear-regression scenario utility as a **static, one-period benchmark**; it is not a dynamic stress test. A separate ARDL scenario-path engine now propagates user-supplied baseline/adverse/severe exogenous paths through a fitted dynamic NPL equation and returns conditional forecasts, pointwise forecast intervals and point-estimate differences from baseline. The ARDL engine must only be used after integration, cointegration/bounds, lag and residual diagnostics support the fitted specification. Scenario paths can now be calibrated from historical AR(1) innovation quantiles, with explicit adverse directions and shock-persistence assumptions. This calibration is marginal by variable and does not preserve joint cross-variable dependence or define joint tail probabilities. A separate sensitivity routine varies shock quantiles and persistence assumptions while holding the fitted ARDL model fixed; it does not include parameter or model-selection uncertainty. Scenario paths are supplied in the model estimation scale and still require documented economic justification. These tools are not bank-level regulatory stress tests and do not identify causal effects. Extrapolation beyond the observed data range should be treated cautiously. The combined predictive simulator additionally draws ARDL coefficients, moving blocks of joint macro VAR innovations and ARDL residual innovations. An expanding-window predictive backtest re-estimates the ARDL and macro VAR at each chronological origin and reports empirical coverage, interval width and Winkler scores for prespecified 80%, 90% and 95% intervals, alongside ARDL and AR point-forecast benchmarks. It holds lag orders and transformations fixed and cannot correct for revised-data vintage look-ahead without archived real-time data.

## Selected figures

The repository includes the following existing outputs:

- [NPL timeline](figures/initial_npl_trend.png)
- [Correlation matrix](figures/correlation_matrix.png)
- [Monetary policy dynamics](figures/monetary_policy_dynamics.png)
- [Impulse responses](figures/irf_npl_shocks.png)
- [Scenario results](figures/npl_stress_testing_results.png)

These figures are analysis outputs, not a substitute for inspecting the notebooks that generated them.

## Repository structure

~~~text
.
├── data/
│   ├── raw/                 # Source CSV files
│   ├── processed/           # Prepared analysis dataset
│   └── README.md            # Data dictionary and source notes
├── docs/                    # Installation and usage notes
├── figures/                 # Saved analysis figures
├── notebooks/               # Research workflow
├── src/ghana_banking/
│   ├── data/                # Data loading and preparation
│   ├── econometrics/        # Unit-root, break, stability and cointegration diagnostics
│   ├── modeling/            # OLS, VAR and scenario models
│   └── plotting/            # Time-series and diagnostic plots
├── tests/                   # Unit tests
├── requirements.txt
├── requirements-dev.txt
└── setup.py
~~~

## Reproducing the analysis

The project uses Python. The steps below assume Git and Python are installed.

~~~bash
git clone https://github.com/cube0002/ghana-banking-asset-quality.git
cd ghana-banking-asset-quality
python -m venv .venv
~~~

Activate the environment.

**Windows PowerShell**
~~~powershell
.venv\Scripts\Activate.ps1
~~~

**macOS / Linux**
~~~bash
source .venv/bin/activate
~~~

Install the project and development dependencies:

~~~bash
python -m pip install --upgrade pip
pip install -e .
pip install -r requirements-dev.txt
~~~

Run the tests and open the notebooks:

~~~bash
pytest tests/ -v
jupyter lab notebooks/
~~~

Run the notebooks in numerical order, starting with data preparation. I use the notebooks as the research record and the package under src/ for reusable functions.

## Current development priorities

I am currently prioritising:

- reproducing the notebooks from a clean environment;
- validating the data-loading and transformation steps;
- testing stationarity, serial correlation, stability and other time-series assumptions;
- comparing monthly and quarterly specifications, especially where GDP is involved;
- comparing VAR specifications and making impulse-response identification explicit;
- calibrating macroeconomic scenario paths from documented historical distributions or authoritative external scenarios;
- evaluating the combined predictive distribution with expanding-window interval coverage, width and proper interval scores;
- assessing model-selection and transformation sensitivity separately, because the predictive simulation holds the selected specification fixed.

I will treat empirical findings as provisional until these checks are complete.

## Interpretation and limitations

- The data are aggregate banking-sector indicators. They do not identify differences across individual banks or borrower groups.
- The analysis is observational. Contemporaneous regression coefficients and correlations do not establish causal effects.
- Linear interpolation of quarterly GDP creates estimated monthly values and can affect time-series inference.
- Macro-financial series may be non-stationary, serially correlated, collinear or affected by structural breaks. These properties require explicit testing and suitable inference.
- VAR impulse responses depend on model specification and the shock-identification convention.
- The scenario model is a reduced-form linear exercise. It does not model bank-level balance sheets, capital depletion, feedback loops or supervisory loss parameters.
- Results are conditional on the supplied data and assumptions. They should not be interpreted as forecasts or policy recommendations without further validation.

These limitations are part of the research, not footnotes to hide.

## Sources

The source files identify the Bank of Ghana, Ghana Statistical Service and Reuters as data providers. For background and updated releases, consult the institutions directly:

- [Bank of Ghana](https://www.bog.gov.gh/)
- [Ghana Statistical Service](https://statsghana.gov.gh/)
- [Reuters](https://www.reuters.com/)

The original downloaded source files are retained in data/raw/. Consult the source institutions for current definitions, revisions and usage conditions.

## Author and citation

**Kwame Ansere-Mensah**

~~~bibtex
@software{ansere_mensah_ghana_banking_asset_quality,
  author = {Ansere-Mensah, Kwame},
  title  = {Ghana Banking Asset Quality},
  year   = {2026},
  url    = {https://github.com/cube0002/ghana-banking-asset-quality}
}
~~~

## License

This repository is distributed under the MIT License. See LICENSE for details.
