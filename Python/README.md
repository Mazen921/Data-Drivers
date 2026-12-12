# FDA Adverse Event Monitoring System (FAERS)

## Project overview

This notebook processes a stratified sample of FDA Adverse Event Reporting System (FAERS) quarterly data, prepares a cleaned drug-report dataset, creates separate drug-level and report-level analytical datasets, and tests associations between patient characteristics and fatal versus non-fatal serious outcomes.

The notebook identifies the project data as FDA FAERS Quarterly Data Extracts covering **2020 Q1 to 2026 Q3**. It describes the input as a **50,000-row stratified sample**, with reporting quarter and sex used as stratification variables.

> **Sampling limitation recorded in the notebook:** Equal-quota sampling does not preserve the original reporting distribution across quarters or sex. Unweighted sample counts therefore must not be interpreted as actual FDA reporting volumes or population-level estimates.

The notebook loads `faers_data.csv` and exports the cleaned 50,000-row dataset as `faers_final_dataset.csv`.

## 1. Data collection and loading

### Source and record structure

- **Source:** U.S. Food and Drug Administration (FDA), FAERS Quarterly Data Extracts.
- **Collection period stated in the notebook:** 2020 Q1–2026 Q3.
- **Input file:** `faers_data.csv`.
- **Sampling:** 50,000 drug-report records, stratified by reporting quarter and sex.
- **Original row grain:** One row represents a drug associated with a particular FAERS report version.

The notebook documents six broad groups of source fields:

1. **Case and report administration:** `primaryid`, `caseid`, `caseversion`, report type, reporter occupation, countries and quarter.
2. **Patient demographics:** age, age unit, sex, weight, weight unit and age group.
3. **Drug and product:** `drug_seq`, drug role, drug name, active ingredient, dechallenge and rechallenge.
4. **Dose and administration:** route, dose amount and unit, cumulative dose, dose form and frequency.
5. **Therapy timeline:** start/end dates and reported therapy duration.
6. **Clinical events and outcomes:** event date, side effects, outcome codes, indication and FDA/manufacturer report dates.

### Loading and initial inspection

The notebook reads the CSV into a pandas DataFrame named `df_faers`. It then calls:

- `head()` to preview records.
- `info()` to inspect columns and data types.
- `describe()` to inspect descriptive statistics.
- `shape`, `size`, `count()` and `isna()` to calculate dataset dimensions and missingness.
- `duplicated()` to check fully duplicated rows.

**Example from the notebook:** the final cleaned DataFrame is reported as **50,000 rows × 48 columns**.

## 2. Data processing

The notebook defines reusable functions before applying transformations.

### Reusable functions

| Function | Purpose in the notebook |
|---|---|
| `map_country_code()` | Converts two-letter country codes to country names using `pycountry`, with explicit handling for EU, UK and XK. |
| `categorize_dose_form()` | Groups free-text dosage forms into formulation categories using text patterns. |
| `parse_outcome_codes()` | Splits reported outcome codes into a set of codes. |
| `classify_outcome_severity()` | Assigns `Fatal`, `Severe` or `Other` from the reported outcome codes. |
| `group_indication_refined_v2()` | Groups reported indications into broad therapeutic categories using keyword patterns. |
| `clean_faers_date()` | Converts supported FAERS date strings into pandas datetime values. |
| `map_age_group()` | Maps cleaned age in years into age bands. |

### Processing operations

- Removes selected redundant, sparse or administrative columns when present, including `exp_dt`, `lot_num`, `nda_num`, `e_sub`, `val_vbm`, `auth_num`, `mfr_num` and `age_grp`.
- Converts reporter and occurrence country codes to country names.
- Maps drug-role codes: `PS` to primary, `SS` to secondary, `C` to concomitant and `I` to interacting.
- Standardizes drug names by trimming whitespace, converting to uppercase and replacing selected empty/unknown placeholders with missing values.
- Maps dechallenge and rechallenge codes to readable labels.
- Creates a standardized `ingredient` field from `prod_ai`: uppercase text, normalize whitespace around the backslash separator, and alphabetically sort multi-ingredient combinations.
- Creates standardized route values and dosage-form categories.
- Converts reporter occupation codes to readable labels.

**Example from the notebook:** `FRUCTOSE\GLYCERIN` is retained as the standardized ingredient combination in the displayed final sample. Drug names such as `OZEMPIC` and `XARELTO` are displayed in uppercase.

## 3. Data cleaning

The cleaning section standardizes fields, handles selected missing values, checks implausible values and creates analysis-ready categories.

### Drug route and dosage form

- Route text is normalized and mapped into categories such as `Intravenous use`, `Oral use`, `Subcutaneous use`, `Intramuscular use`, `Transdermal use`, `Rectal use`, `Epidural use`, `Sublingual use`, `Intrathecal use` and `Inhalation use`.
- The notebook also contains a route-imputation sequence using report/drug matches, selected ingredient/brand rules, drug name plus dosage form, ingredient-level modes and a final mode fallback.
- Dosage forms are grouped into `Parenteral/Injectable`, `Oral Solid`, `Oral Liquid/Suspension`, `Inhalation`, `Nasal/Drops`, `Topical/Transdermal`, `Ophthalmic/Otic`, `Rectal/Vaginal/Local` and `Other`.
- Missing dosage forms are imputed using the mode for drug name plus cleaned route, then ingredient plus cleaned route.
- The notebook records imputation-level and imputed/not-imputed flags during these operations. Some such helper columns are removed in the final column cleanup.

### Cumulative dose and dose units

- Cumulative dose is converted to numeric with invalid parsing coerced to missing.
- The notebook explicitly labels cumulative-dose cleaning as **“No Statistical Imputation”** and preserves missing cumulative dose values.
- Dose units are standardized, including `GM` to `G`, `MG/M**2` to `MG/M2`, `UG/M**2` to `UG/M2`, `MCG` to `UG`, `UNT` to `UNIT` and `CC` to `ML`.
- Cumulative-dose units are also normalized for case, whitespace and selected equivalent unit labels.
- The notebook inspects cumulative-dose ranges by unit and checks maximum values for `IU` and `MG`.

### Age

- Uses `age_years` to calculate mean, median, mode, minimum and maximum before cleaning.
- Converts age to numeric.
- Sets negative ages and ages greater than 120 to missing rather than taking their absolute values.
- Rounds cleaned age and stores it as nullable integer.
- Fills missing age groups from the cleaned age using these bands: Infant/Toddler, Child, Adolescent, Adult and Elderly.

### Weight

- Converts reported weight to kilograms from `KG`/`KGS`, pounds and grams.
- Rounds the converted weight to one decimal place.
- Sets weights less than or equal to zero, or greater than 350 kg, to missing.
- Creates descriptive weight bands: `< 50 kg`, `50 – < 70 kg`, `70 – < 90 kg`, `90 – < 110 kg` and `>= 110 kg`.

The notebook explicitly states that these are **descriptive weight categories, not BMI or clinical obesity classifications**.

### Outcomes and severity

The notebook preserves the raw outcome values, parses the codes and creates `outcome_severity`:

- `Fatal` if the code set contains `DE`.
- `Severe` if it contains one or more of `LT`, `HO`, `DS`, `CA`, `RI` or `OT`, and does not contain `DE`.
- `Other` otherwise.

It also creates `fatal_report` and `serious_report` Boolean indicators and flags unrecognized outcome codes for review.

**Example from the notebook:** a record with `HO; DE` is classified as `Fatal`; a record with `HO; LT` is classified as `Severe`.

### Indication

- Trims indication text.
- Standardizes the exact text `Breast cancer female` to `Breast cancer`.
- Preserves an `indication_raw` copy.
- Converts selected empty, unknown and placeholder indication values to missing in `indication_cleaned`.
- Creates `indication_source` to distinguish originally reported indications from missing/unknown values.
- Groups reported indications into categories such as Oncology, Autoimmune/Inflammatory, Cardiovascular, Endocrine/Metabolic, Neurological/Psychiatric, Respiratory, Infectious Disease, Renal, Hematological, Gastrointestinal, Other Indications and Other/Unknown.

### Dates and therapy duration

- Converts `event_dt`, `mfr_dt`, `init_fda_dt`, `fda_dt`, `rept_dt`, `start_dt` and `end_dt` to datetime values.
- The date parser pads six-character values with a day (`01`) and four-character values with month/day (`0101`) before parsing.
- Removes redundant formatted date columns after conversion.
- Sets dates after `2026-12-31` to missing for selected date fields.
- Sets event dates later than the FDA receipt date to missing.
- Sets therapy start dates earlier than 2000 to missing.
- Sets end dates earlier than start dates to missing.
- Converts reported therapy duration into days using the reported unit (`YR`, `MON`, `WK`, `DAY`, `HR`, `MIN` or `SEC`).
- Sets negative durations and durations above 5,475 days (15 years) to missing.

**Example from the notebook:** 23 anomalous therapy-duration records were set to missing.

### Dose frequency and data types

- Normalizes dose-frequency codes and maps recognized values to readable labels, including `QD` to `Once Daily`, `BID` to `Twice Daily`, `TID` to `Three Times Daily`, `QID` to `Four Times Daily`, `QW` to `Once Weekly`, `QOD` to `Every Other Day`, `Q3W` to `Every 3 Weeks` and `PRN` to `As Needed (PRN)`.
- Extracts year and quarter from the original quarter field into separate `year` and `quarter` columns.
- Converts numeric fields such as age, weight, therapy duration and dose fields to numeric types.
- Converts selected categorical fields to pandas category dtype.

### Final column cleanup and preservation checks

The notebook drops selected intermediate/helper columns, renames cleaned fields such as `route_cleaned` to `route`, `age_cleaned` to `age` and `age_grp_cleaned` to `age_group`, and renames `mfr_sndr`, `rept_cod` and `prod_ai` to `company`, `report_code` and `active_ingredient`.

It explicitly protects these columns from being dropped:

- `primaryid`
- `caseid`
- `caseversion`
- `drug_seq`
- `drugname`
- `prod_ai`
- `ingredient`
- `outcome_severity`

Assertions verify that the protected columns remain present. The notebook then creates `faers_final` as a copy of the cleaned DataFrame.

## 4. Data modeling and analytical datasets

The notebook moves beyond the original drug-report table by selecting the latest observed case version and constructing two datasets at different grains.

### Latest observed case version

- Creates a working copy.
- Converts `caseversion` to numeric.
- Checks for missing `primaryid`, `caseid` or `caseversion`.
- Groups by `caseid`, finds the maximum observed `caseversion` and retains rows at that version.

**Notebook output:** 50,000 eligible rows become **41,792 latest-version rows**, representing **32,151 unique cases** and **32,151 unique report versions**.

### Drug-level dataset: `df_drug_latest`

This dataset retains drug-level records from the latest-version rows.

- Keeps rows with a non-missing `drug_seq`.
- Checks duplicate combinations of `primaryid` and `drug_seq`.
- Removes duplicate combinations using those two fields as the key.

**Notebook output:**

| Metric | Result |
|---|---:|
| Rows | 41,310 |
| Unique report versions | 32,151 |
| Unique drug ingredients | 2,166 |
| Unique drug names | 4,269 |
| Remaining duplicate `primaryid` + `drug_seq` keys | 0 |

### Report-level dataset: `df_report_latest`

This dataset contains one row per `primaryid`, rather than one row per drug.

Report-level fields include case ID, case version, age, age group, sex, weight, weight group, year and quarter.

- Audits whether report-level fields conflict across rows sharing a `primaryid`.
- Aggregates each report-level field using the first non-missing value.
- Aggregates outcome severity using a priority order: `Fatal` above `Severe` above `Other`.
- Creates report-level `fatal_report` and `serious_report` indicators.

**Notebook output:** **32,151 rows**, **32,151 unique report IDs** and **32,151 unique cases**. The consistency audit reports no conflicts for the listed report-level fields except one report with a quarter conflict.

### Relationship and validation checks

The notebook verifies that:

- `primaryid` is unique in the report-level dataset.
- `primaryid` + `drug_seq` is unique in the drug-level dataset.
- Every report ID in the drug-level dataset exists in the report-level dataset.
- Report-level outcome values are limited to `Fatal`, `Severe` and `Other`.

The notebook prints **“ALL DATASET VALIDATIONS PASSED”**.

### Dataset sizes shown by the notebook

| Metric | Drug-level dataset | Report-level dataset |
|---|---:|---:|
| Total rows | 41,310 | 32,151 |
| Unique report versions | 32,151 | 32,151 |
| Unique cases | 32,151 | 32,151 |

This separation matters because a single report can contain multiple drug records. Demographic and report-outcome analyses are therefore performed on the report-level dataset to avoid counting multiple drugs from the same report as separate demographic observations.

## 5. Exploratory data analysis (EDA) and validation

The notebook's section titled **“Exploratory Data Analysis (EDA)”** focuses on structural checks and preparation of the analytical datasets. The visible EDA cells:

- Check that required identifiers, drug, demographic and outcome columns exist.
- Check that outcome severity contains only the expected categories.
- Count rows, unique report versions, unique cases and unique drug sequences.
- Check duplicate `primaryid` + `drug_seq` combinations.
- Select latest case versions.
- Build and validate drug-level and report-level datasets.
- Display outcome severity distributions and dataset comparisons.

### Examples from the notebook

- Before latest-version selection, the cleaned 50,000-row dataset contains 36,683 unique report versions and 32,151 unique cases.
- The initial duplicate check finds 544 duplicate `primaryid` + `drug_seq` combinations.
- After selecting latest case versions, 482 duplicate drug-report combinations are removed, leaving 41,310 unique drug-level keys.
- The report-level dataset contains 28,110 `Severe` reports and 4,041 `Fatal` reports.

**Visualization note:** the supplied notebook does not contain saved chart images or plotting cells in its EDA section. Although plotting libraries (`matplotlib` and `seaborn`) are imported, no visualization outputs are embedded in the notebook provided. For that reason, this README does not claim that charts, dashboards, heat maps or other visualizations were created. The tables and numeric outputs above are examples reproduced from the notebook itself.

## 6. Inferential statistics

The notebook runs a reusable function named `run_fatal_association()` on the report-level dataset.

### Test design

For each grouping variable, the function:

1. Keeps reports whose outcome severity is `Severe` or `Fatal`.
2. Drops rows missing the grouping variable or outcome.
3. Builds a cross-tabulation of the grouping variable against `Severe` and `Fatal`.
4. Runs a chi-square test of independence using `chi2_contingency`.
5. Calculates Cramér's V as an effect-size measure.
6. Displays outcome percentages within each group.
7. Reports the minimum expected frequency and warns if it is below 5.
8. Labels the association statistically significant when the p-value is below 0.05.

The three grouping variables tested are age group, reported weight band and sex.

### 6.1 Age group vs. outcome severity

| Age group | Severe (%) | Fatal (%) |
|---|---:|---:|
| Adolescent | 93.58 | 6.42 |
| Adult | 91.10 | 8.90 |
| Child | 96.81 | 3.19 |
| Elderly | 81.37 | 18.63 |
| Infant/Toddler | 93.74 | 6.26 |

- Chi-square statistic: **780.9202**
- p-value: **1.042388 × 10⁻¹⁶⁷**
- Degrees of freedom: **4**
- Cramér's V: **0.1559**
- Minimum expected frequency: **66.24**
- Notebook conclusion: **Statistically significant association.**

**Example insight from the displayed percentages:** the Elderly group has the highest fatal share in this sample (18.63%), while the Child group has the lowest (3.19%).

### 6.2 Reported weight band vs. outcome severity

| Reported weight band | Severe (%) | Fatal (%) |
|---|---:|---:|
| < 50 kg | 84.76 | 15.24 |
| 50 – < 70 kg | 86.98 | 13.02 |
| 70 – < 90 kg | 88.42 | 11.58 |
| 90 – < 110 kg | 90.77 | 9.23 |
| >= 110 kg | 90.54 | 9.46 |

- Chi-square statistic: **85.6688**
- p-value: **1.094114 × 10⁻¹⁷**
- Degrees of freedom: **4**
- Cramér's V: **0.0516**
- Minimum expected frequency: **155.48**
- Notebook conclusion: **Statistically significant association.**

**Example insight from the displayed percentages:** the `< 50 kg` band has the highest fatal share (15.24%) among the displayed weight groups.

### 6.3 Sex vs. outcome severity

| Sex | Severe (%) | Fatal (%) |
|---|---:|---:|
| F | 89.39 | 10.61 |
| M | 85.22 | 14.78 |

- Chi-square statistic: **126.4684**
- p-value: **2.428404 × 10⁻²⁹**
- Degrees of freedom: **1**
- Cramér's V: **0.0627**
- Minimum expected frequency: **1,897.89**
- Notebook conclusion: **Statistically significant association.**

**Example insight from the displayed percentages:** the male group has a higher fatal share in this sample (14.78%) than the female group (10.61%).

### Interpretation limits stated or implied by the notebook

These tests identify associations in the available sample. The notebook explicitly cautions that the results do not establish causality or individual clinical risk. It also states that sex-related results should not be interpreted as biological differences in adverse-event risk.

The source data card further warns that the stratified sample does not preserve the original reporting distribution across quarter or sex. The displayed percentages and counts therefore describe this sample, not population-level adverse-event rates.

## 7. Final dataset export

The notebook exports the cleaned `df_faers` DataFrame to:

```text
faers_final_dataset.csv
```

Export settings:

- CSV format
- `index=False`
- UTF-8 with BOM (`utf-8-sig`)

**Notebook output:** exported DataFrame shape **50,000 × 48** and reported file size **23.73 MB**.

The notebook also calls `files.download()` to download the CSV in Google Colab.

## 8. Key project outputs at a glance

| Output | Notebook variable/file | Result |
|---|---|---|
| Cleaned master sample | `faers_final` / `df_faers` | 50,000 rows, 48 columns |
| Unique report versions in master sample | `primaryid` | 36,683 |
| Unique underlying cases in master sample | `caseid` | 32,151 |
| Distinct drug names | `drugname` | 4,426 |
| Distinct standardized ingredients | `ingredient` | 2,220 |
| Latest-version rows | `df_latest_rows` | 41,792 |
| Latest drug-level data | `df_drug_latest` | 41,310 rows |
| Latest report-level data | `df_report_latest` | 32,151 rows |
| Exported cleaned CSV | `faers_final_dataset.csv` | 50,000 × 48; 23.73 MB |

## 9. Scope of this README

This README is based only on the supplied Jupyter notebook, including its markdown, code and saved cell outputs. It does not add external descriptions of FAERS, infer analyses that are not present, or claim visualizations that are not in the notebook.

The notebook imports statistical and plotting packages including `f_oneway`, `pairwise_tukeyhsd`, `spearmanr`, `OrderedModel`, `matplotlib` and `seaborn`; however, the saved notebook's executed analysis shown here uses chi-square tests for the three report-level associations described above. The README therefore documents those executed tests rather than treating imported functions as completed analyses.
