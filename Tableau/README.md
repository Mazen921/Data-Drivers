<p align="center">
  <img src="images/logo.png" width="140" alt="FAERS Analytics logo">
</p>

<h1 align="center">FAERS Analytics – Drug Safety Intelligence</h1>
<p align="center"><b>Tableau project on FDA Adverse Event Reporting System (FAERS) data</b><br>
Workbook: <code>Final FDA.twbx</code> · Saved with Tableau 2026.2.3</p>

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Data Sources](#2-data-sources)
3. [Data Modeling](#3-data-modeling)
4. [Data Preparation inside Tableau](#4-data-preparation-inside-tableau)
5. [Calculated Fields](#5-calculated-fields)
6. [Visualizations (Worksheets)](#6-visualizations-worksheets)
7. [Dashboards](#7-dashboards)
8. [Filters and Interactivity](#8-filters-and-interactivity)
9. [Key Insights](#9-key-insights)
10. [How to Open the Project](#10-how-to-open-the-project)

> **Note about the images:** all pictures in this file are the preview images that Tableau saved inside the workbook. All numbers in this file come from the workbook's own data extract, with the same filters that the workbook uses.

---

## 1. Project Overview

This project analyses adverse event reports that were sent to the FDA (FAERS). The data covers **27 quarters, from 2020 Q1 to 2026 Q3**.

The workbook contains:

| Item | Count |
|---|---|
| Data sources | 2 (`Fact_AdverseEvents+` and `unpivoted_faers_data`) |
| Tables in the data model | 9 |
| Worksheets | 21 |
| Dashboards | 3 |
| Filter actions | 7 |
| Navigation buttons | 3 on every dashboard |

**Main numbers (Executive Overview KPIs):**

| KPI | Value |
|---|---|
| Total Reports | **36,680** |
| Number Of Unique Drugs | **4,426** (shown as 4K) |
| Unique Side Effects | **6,670** (shown as 6.7K) |
| Fatal Reports % | **13.1%** |
| Median FDA Time (follow-up reports) | **159 days** |

---

## 2. Data Sources

The data comes from CSV files (Text File connection). The connection is saved as an **extract (.hyper)** inside the packaged workbook, so the project opens without the original CSV files.

| Table | Rows in extract | What it holds |
|---|---|---|
| `Fact_AdverseEvents` | 36,683 | One row per report (`primaryid`): quarter, event / FDA dates, occurrence and reporter country, company, outcomes, side effects, `outcome_severity`, 8 outcome flags (fatal, serious, hospitalized, life-threatening, disability, congenital anomaly, required intervention, other serious), `reporting_lag_days`, `reported_drug_count` |
| `Fact_ReportDrugs` | 49,456 | Drugs inside each report: `drug_key`, `drugname`, `prod_ai`, role, route, dose form, dose, indication, company, therapy dates and duration |
| `Dim_Drug` | 11,040 | Drug details: name, active ingredient, route, dose form category |
| `Dim_Date` | 5,777 | Calendar: year, quarter, month, day, day of week |
| `Dim_Geography` | 99 | Country code, region, US flag, unknown flag |
| `Dim_ReportPatient` | 36,683 | Patient: sex, age, age group, weight, weight group, demographic completeness score |
| `Dim_Reporter` | 33 | Reporter occupation (code and label), healthcare professional flag, report type, initial / follow-up |
| `unpivoted_faers_data` | 262,300 | Long (unpivoted) table with side effects, indications, general indication group (`gen_indication`), cleaned route and cleaned age group |

---

## 3. Data Modeling

### 3.1 Star schema with relationships

The main data source `Fact_AdverseEvents+` uses Tableau **relationships** (logical layer). `Fact_AdverseEvents` is the center of the model.

`Dim_Geography` is added **two times** as a role-playing dimension:
- `Dim_Geography(Occurrence)` – the country where the event happened
- `Dim_Geography(Reporter)` – the country of the reporter

```mermaid
erDiagram
    Fact_AdverseEvents }o--|| Dim_Date : "event_date_key = date_key"
    Fact_AdverseEvents }o--|| Dim_Geography_Occurrence : "occr_country = country_code"
    Fact_AdverseEvents }o--|| Dim_Geography_Reporter : "reporter_country = country_code"
    Fact_AdverseEvents ||--|| Dim_ReportPatient : "primaryid"
    Fact_AdverseEvents }o--|| Dim_Reporter : "reporter_key"
    Fact_AdverseEvents ||--o{ Fact_ReportDrugs : "primaryid"
    Fact_ReportDrugs }o--|| Dim_Drug : "drug_key"
    Fact_AdverseEvents }o--o{ unpivoted_faers_data : "primaryid"
```

| From | To | Join fields | Cardinality set in Tableau |
|---|---|---|---|
| Fact_AdverseEvents | Dim_Date | `event_date_key` = `date_key` | Many-to-one |
| Fact_AdverseEvents | Dim_Geography (Occurrence) | `occr_country` = `country_code` | Many-to-one |
| Fact_AdverseEvents | Dim_Geography (Reporter) | `reporter_country` = `country_code` | Many-to-one |
| Fact_AdverseEvents | Dim_ReportPatient | `primaryid` = `primaryid` | One-to-one |
| Fact_AdverseEvents | Dim_Reporter | `reporter_key` = `reporter_key` | Many-to-one |
| Fact_AdverseEvents | Fact_ReportDrugs | `primaryid` = `primaryid` | One-to-many |
| Fact_ReportDrugs | Dim_Drug | `drug_key` = `drug_key` | Many-to-one |
| Fact_AdverseEvents | unpivoted_faers_data | `primaryid` = `primaryid` | Many-to-many (default) |

**Example:** the KPI *Number Of Unique Drugs* counts `drugname` from `Fact_ReportDrugs`. It works because `Fact_ReportDrugs` is related to `Fact_AdverseEvents` by `primaryid`, so all report filters (severity, sex, quarter …) also filter the drugs.

### 3.2 Second data source and blending

`unpivoted_faers_data` is also added as a **separate data source**. It is linked to the main data source with **data blending**. The blend fields are:

- `quarter`, `sex`, `outcome_severity`, `outcomes`, `side_effects`
- `drugname`, `indication`, `dose_form`, `dose_freq`, `dose_unit`, `dechal`, `rechal`
- `i_f_code`, `rept_cod`, `reporter_country`
- `fda_dt` and `init_fda_dt` (all date levels)
- `age_grp_cleaned` ↔ `age_group`
- `Country Top 5 + Others` ↔ `Country Top 5 + Others`

All 21 worksheets use `Fact_AdverseEvents+` as their main data source.

---

## 4. Data Preparation inside Tableau

### 4.1 Changing data types

The outcome flags were `boolean` in the files. In Tableau they were changed to **integer measures**:

`Is Fatal Flag`, `Is Hospitalized Flag`, `Is Life Threatening Flag`, `Is Disability Flag`, `Is Congenital Anomaly Flag`, `Is Required Intervention Flag`, `Is Serious Flag`

Now each flag works in two ways:
- `AVG(flag)` = a **rate**. Example: `AVG(Is Fatal Flag)` = **13.1%** (Fatal Reports % KPI).
- `SUM(flag)` = a **count**. Example: `SUM(Is Hospitalized Flag)` = **22,242** hospitalizations.

### 4.2 Aliases (cleaner labels)

| Field | Original value | Alias |
|---|---|---|
| Country Top 5 + Others | UNITED STATES / Others | USA / OTHERS |
| Occr Country | UNITED STATES | USA |
| Occp Cod | CN / HP / LW / MD / PH | Consumer / Health Professional / Lawyer / Physician / Pharmacist |
| Indication | Plasma cell myeloma | Myeloma |
| Indication | Non-small cell lung cancer | NSCLC (Lung) |
| Indication | Acute myeloid leukaemia / Acute lymphocytic leukaemia / Chronic lymphocytic leukaemia | AML / ALL / CLL |
| Indication | Diffuse large B-cell lymphoma | DLBCL |
| Indication | Malignant melanoma | Melanoma |
| Indication | Breast cancer / Breast cancer female | Breast / Breast (Female) |
| Side Effects | Platelet count decreased | Platelet count dec |
| Measure Names | sum of each outcome flag | Hospitalization, Fatal, Life-Threatening, Disability, Congenital Anomaly, Required Intervention |

### 4.3 Data source filter

A data source filter removes reports with **Age Group = "Unknown"** (it uses the calculated field `Age Group (copy)`).

### 4.4 Global data filter on severity

The Outcome Severity filter keeps only **Fatal, Severe and Other**. This removes the 2 reports with "Unknown" severity.

**Result:** 36,683 reports in the fact table → **36,680** reports in the dashboards.

---

## 5. Calculated Fields

| Calculated field | Formula | Used in |
|---|---|---|
| **Country Top 5 + Others** (main data source) | `IF [occr_country] IN ("CHINA", "JAPAN", "UNITED STATES", "FRANCE", "GERMANY") THEN [occr_country] ELSE "Others" END` | Top Countries Flags, "Top 5 Countries" filter |
| **Country Top 5 + Others** (unpivoted data source) | `CASE [occr_country] WHEN "China" THEN "CHINA" WHEN "Japan" THEN "JAPAN" WHEN "United States" THEN "USA" WHEN "France" THEN "FRANCE" WHEN "Germany" THEN "GERMANY" ELSE "Others" END` | Blending link |
| **Median FDA Time** | `MEDIAN(DATEDIFF('day', [init_fda_dt], [fda_dt]))` | KPI - Median FDA Time |
| **Age Group (copy)** | `[age_group]` | Data source filter (exclude "Unknown") |
| **MIN(0)** (2 fields) | `MIN(0)` | Dual axis for the donut chart (Event Severity Distribution) |
| **MIN(0)** | `MIN(0)` | Dual axis for company logos (Top Companies & Risk) |

**Table calculations:**
- **Percent of Total** – labels of the donut chart (Event Severity Distribution).
- **Running Total of AVG(Is Fatal Flag)** – bar color in Top Companies & Risk (fatality rate).

---

## 6. Visualizations (Worksheets)

The workbook has **21 worksheets**. 19 are used in the dashboards. *Drug Risk Matrix* and *KPI - Serious Reports %* are extra worksheets.

### 6.1 KPI cards (6 worksheets)

Text marks with a custom label (title + value).

| Worksheet | Measure | Value |
|---|---|---|
| KPI - Total Reports | `CNTD(Primaryid)` | 36,680 |
| KPI - Distinct Drugs | `CNTD(Drugname)` | 4,426 |
| KPI - Distinct Reactions | `CNTD(Side Effects)` from the unpivoted table | 6,670 |
| KPI - Fatal Reports% | `AVG(Is Fatal Flag)` | 13.1% |
| KPI - Median FDA Time | `Median FDA Time` (filter: I F Label = Follow-up) | 159 |
| KPI - Serious Reports % *(not on a dashboard)* | `AVG(Is Serious Flag)` | 100.0% |

### 6.2 Quarterly Trend

<img src="images/quarterly_trend.png" width="260" align="right">

- **Chart:** Line
- **Columns:** Quarter · **Rows:** `CNTD(Primaryid)` (axis: "Number of Reports")
- **Example:** highest point **1,459** reports in 2020Q1; lowest **1,269** in 2026Q3.

<br clear="right">

### 6.3 Serious Outcomes Breakdown

<img src="images/serious_outcomes.png" width="260" align="right">

- **Chart:** Horizontal bars, **log scale** axis ("Number of Reports (Log Scale)")
- **Rows:** Measure Names · **Columns:** Measure Values (SUM of 6 outcome flags)
- **Example:** Hospitalization 22,242 · Fatal 4,814 · Life-Threatening 4,273 · Disability 1,466 · Congenital Anomaly 88 · Required Intervention 12

<br clear="right">

### 6.4 Event Severity Distribution

<img src="images/event_severity.png" width="260" align="right">

- **Chart:** Donut (two Pie marks on a dual `MIN(0)` axis)
- **Color:** Outcome Severity · **Angle:** `CNTD(Primaryid)` · **Label:** Percent of Total
- **Example:** Severe **57.65%** (21,145) · Other **29.23%** (10,721) · Fatal **13.12%** (4,814)

<br clear="right">

### 6.5 Global Safety Map

<img src="images/global_safety_map.png" width="260" align="right">

- **Chart:** Filled map by **Reporter Country**
- **Color and size:** `CNTD(Primaryid)`
- **Example:** China 9,419 · Japan 7,360 · United States 5,196 reports (by reporter country)

<br clear="right">

### 6.6 Top Countries Flags

<img src="images/top_countries_flags.png" width="260" align="right">

- **Chart:** Shape marks with **custom flag images** (shape folder "Country")
- **Rows:** Country Top 5 + Others · **Label:** country name and `CNTD(Primaryid)`
- **Example:** China 9,467 · Japan 7,346 · USA 5,094 · France 3,632 · Germany 1,491 · Others 9,650

<br clear="right">

### 6.7 Top 10 Drugs

<img src="images/top10_drugs.png" width="260" align="right">

- **Chart:** Horizontal bars, color by count
- **Rows:** Drugname · **Columns:** `CNTD(primaryid)` from Fact_ReportDrugs
- **Filter:** Top 10 drugs by number of reports
- **Example:** Sodium Chloride 993 · Teduglutide 813 · Uptravi 719 · Ozempic 713 · Cyclophosphamide 573 · Enhertu 452 · Keytruda 437 · Cytarabine 434 · Isatuximab 424 · Venetoclax 330

<br clear="right">

### 6.8 Top 10 Side Effects

<img src="images/top10_side_effects.png" width="260" align="right">

- **Chart:** Horizontal bars with labels
- **Rows:** Side Effects (unpivoted table) · **Columns:** `CNTD(Primaryid)`
- **Filter:** Top 10 by report count (context filter)
- **Example:** Nausea 3,163 · Off label use 3,125 · Diarrhoea 2,903 · Pyrexia 2,506 · Vomiting 2,490

<br clear="right">

### 6.9 Top Cancers

<img src="images/top_cancers.png" width="260" align="right">

- **Chart:** Horizontal bars with labels
- **Rows:** Indication (unpivoted table, with short aliases) · **Columns:** `CNTD(Primaryid)`
- **Filter:** Top 10 indications after excluding 11 non-cancer values (for example Hypertension, Prophylaxis, Type 2 diabetes mellitus, Product used for unknown indication)
- **Example:** Breast 1,612 · Myeloma 1,309 · Multiple myeloma 885 · NSCLC (Lung) 693 · AML 686

<br clear="right">

### 6.10 Top Cardiac Conditions

<img src="images/top_cardiac.png" width="260" align="right">

- **Chart:** Horizontal bars with labels
- **Rows:** Indication · **Columns:** `CNTD(Primaryid)`
- **Filter:** Top 6 indications after excluding 97 non-cardiac values
- **Example:** Pulmonary arterial hypertension 909 · Hypertension 474 · Atrial fibrillation 272 · Thrombosis prophylaxis 189 · Cardiac failure 181 · Coronary artery disease 68

<br clear="right">

### 6.11 Top Companies & Risk

<img src="images/top_companies_risk.png" width="260" align="right">

- **Chart:** Dual axis – Shape marks with **company logos** (shape folder "Pharma Logos") on a `MIN(0)` axis + bars of `CNTD(Primaryid)`
- **Color:** fatality rate (darker bar = higher fatality rate)
- **Filter:** Top 5 companies by report count
- **Example:**

| Company | Reports | Fatality rate |
|---|---|---|
| Pfizer | 5,935 | 7.6% |
| Takeda | 2,645 | 13.7% |
| Novartis | 2,528 | 12.2% |
| Sanofi Aventis | 1,816 | 7.8% |
| Mylan | 1,791 | 12.1% |

<br clear="right">

### 6.12 Reports by Age Group

<img src="images/age_group.png" width="260" align="right">

- **Chart:** Vertical bars, **log scale** axis ("count of Patients")
- **Columns:** Age Group · **Rows:** `CNTD(Primaryid)` · **Color:** `AVG(Is Fatal Flag)`
- **Example:** Adult 18,830 · Elderly 15,045 · Child 1,322 · Adolescent 859 · Infant/Toddler 624

<br clear="right">

### 6.13 Gender & Outcome Breakdown

<img src="images/gender_outcome.png" width="260" align="right">

- **Chart:** Stacked bars ("count of Patients")
- **Columns:** Sex · **Rows:** `CNTD(Primaryid)` · **Color:** Outcome Severity
- **Example:** Female – Severe 11,049 · Other 6,225 · Fatal 2,181 / Male – Severe 10,096 · Other 4,496 · Fatal 2,633

<br clear="right">

### 6.14 Polypharmacy Impact

<img src="images/polypharmacy.png" width="260" align="right">

- **Chart:** Vertical bars, **log scale** axis, color by drug count
- **Columns:** Reported Drug Count · **Rows:** `CNTD(Primaryid)`
- **Filter:** Reported Drug Count from 1 to 15
- **Example:** 1 drug 29,355 · 2 drugs 4,797 · 3 drugs 1,353 · 4 drugs 547 · 5 drugs 266 … 15 drugs 5

<br clear="right">

### 6.15 FDA Reporting Latency

<img src="images/fda_latency.png" width="260" align="right">

- **Chart:** Horizontal bars, darker color = longer delay
- **Rows:** Occp Cod (reporter occupation, with aliases) · **Columns:** `MEDIAN(Reporting Lag Days)`
- **Filter:** reporter occupation "UNKNOWN" excluded
- **Example (median days):** Lawyer 1,107.5 · Physician 298 · Consumer 172 · Pharmacist 101 · Health Professional 69

<br clear="right">

### 6.16 Drug Risk Matrix (extra worksheet)

<img src="images/drug_risk_matrix.png" width="260" align="right">

- **Chart:** Bubble scatter plot
- **X:** number of reports per drug · **Y:** `AVG(Is Hospitalized Flag)` (hospitalization rate)
- **Color:** `AVG(Is Fatal Flag)` (red/orange = higher fatality) · **Size:** `CNTD(Primaryid)` · **Label:** Drugname
- **Filter:** only drugs with **100 or more** reports (72 drugs) · **Reference line:** average on the X axis
- **Example:** Selinexor has the highest hospitalization rate (97.2%, 106 reports). Enhertu has the highest fatality rate (44.5%, 452 reports).

<br clear="right">

---

## 7. Dashboards

All three dashboards use the same design:

- **Header:** project logo, title, subtitle and a medicine icon.
- **Left side panel:** "FAERS ANALYTICS – DRUG SAFETY INTELLIGENCE", 3 navigation buttons and a **FILTERS** section.
- **Navigation buttons:** 🏠 Overview · 💊 Drug & Clinical · 👥 Demographics. The button of the open dashboard is yellow (`#f4b41a`); the others are dark blue (`#1b4965`).
- **Chart titles** are text objects with small icons (for example a globe for the map, a hospital for serious outcomes, a pill for polypharmacy).
- **Size:** Automatic.

### 7.1 Executive Overview

<img src="images/dash_executive_overview.png" width="300" align="right">

**Title:** *FDA FAERS Executive Safety Overview – Adverse Event Reporting Trends, Geographic Distribution & Severity Breakdown*

| Area | Content |
|---|---|
| Top row | 5 KPI cards: Total Reports, Number Of Unique Drugs, Unique Side Effects, Fatal Reports %, Median FDA Time |
| Middle row | Reports Trend Over Time (Quarterly Trend) · Serious Outcomes Breakdown |
| Bottom row | Reports by Country (Global Safety Map + Top Countries Flags) · Event Severity Distribution (with color legend) |

<br clear="right">

### 7.2 Drug & Clinical Insights

<img src="images/dash_drug_clinical.png" width="300" align="right">

**Title:** *Drug & Clinical Risk Insights – Top Reported Medications, Adverse Reactions, Indications & Manufacturer Risk Profiles*

| Area | Content |
|---|---|
| Top row | Top 10 Drugs · Top 10 Side Effects |
| Bottom row | Top Cancers · Top Cardiac Conditions · Top Companies & Risk |

<br clear="right">

### 7.3 Patient & Polypharmacy Insights

<img src="images/dash_patient_polypharmacy.png" width="300" align="right">

**Title:** *Patient Demographics & Polypharmacy Insights – Age & Gender Vulnerability, Concurrent Drug Risk & Reporting Latency Analysis*

| Area | Content |
|---|---|
| Top row | Reports by Age Group (fatality color legend) · Gender & Outcome Breakdown (severity legend) |
| Bottom row | Polypharmacy Impact (note: "Color intensity indicates polypharmacy risk level (1 to 15 concurrent drugs)") · FDA Reporting Latency |

<br clear="right">

---

## 8. Filters and Interactivity

### 8.1 Dashboard filters (left panel)

Every dashboard has the same **5 multi-select dropdown filters**. They are shared filters, so they apply to **all worksheets** in the workbook.

| Filter | Values |
|---|---|
| Outcome Severity | Fatal, Severe, Other |
| Sex | Female, Male |
| Top 5 Countries (`Country Top 5 + Others`) | China, Japan, USA, France, Germany, Others |
| Quarter | 2020Q1 … 2026Q3 |
| Age Group | Adult, Elderly, Child, Adolescent, Infant/Toddler |

**Example:** choosing *Sex = Male* on the Overview changes the KPIs, the trend, the map and also the charts on the other two dashboards.

### 8.2 Worksheet filters

| Worksheet | Filter |
|---|---|
| Top 10 Drugs | Top 10 by `CNTD(primaryid)` |
| Top 10 Side Effects | Top 10 by `CNTD(primaryid)` (context filter) |
| Top Cancers | Top 10 indications, 11 non-cancer values excluded |
| Top Cardiac Conditions | Top 6 indications, 97 non-cardiac values excluded |
| Top Companies & Risk | Top 5 companies by `CNTD(primaryid)` |
| Drug Risk Matrix | Drugs with `CNTD(primaryid) >= 100` |
| Polypharmacy Impact | Reported Drug Count between 1 and 15 |
| FDA Reporting Latency | Occupation "UNKNOWN" excluded |
| KPI - Median FDA Time | I F Label = Follow-up |
| Serious Outcomes Breakdown | Measure Names = the 6 outcome flags |

### 8.3 Filter actions

All actions run **on select** and are **cleared** when the selection is removed.

| Action | Source sheet | Target |
|---|---|---|
| Filter 2 (generated) | Event Severity Distribution | Executive Overview |
| Filter 3 (generated) | Quarterly Trend | Executive Overview |
| Filter1 | All Executive Overview sheets except the 5 KPI cards (field: Quarter) | Executive Overview |
| Filter 1 (generated) | Top 10 Drugs | Drug & Clinical Insights |
| Filter 4 (generated) | Top 10 Side Effects | Drug & Clinical Insights |
| Filter 6 (generated) | Top Cancers | Drug & Clinical Insights |
| Filter 8 (generated) | Top Cardiac Conditions | Drug & Clinical Insights |

**Example:** click *Fatal* in the Event Severity donut → the Executive Overview shows only fatal reports. Click a drug in *Top 10 Drugs* → the side effects, cancers, cardiac conditions and companies charts show only reports for that drug.

### 8.4 Navigation

The three buttons on each dashboard use **Go to Sheet** to move between Overview, Drug & Clinical and Demographics.

---

## 9. Key Insights

All numbers use the default filters of the workbook (36,680 reports, 2020Q1–2026Q3).

**Volume and severity**
1. The workbook has **36,680 reports**, **4,426 unique drugs** and **6,670 unique side effects**.
2. Reporting is stable over time: between **1,269** (2026Q3) and **1,459** (2020Q1) reports per quarter.
3. **57.65%** of reports are Severe, **29.23%** Other and **13.12%** Fatal. The Serious Reports % KPI is 100%.
4. **Hospitalization** is the most common serious outcome: **22,242** reports (60.6% of all reports).

**Geography**
5. **China** has the most reports (9,467 by occurrence country, 25.8%), then Japan (7,346) and the USA (5,094).
6. The top 5 countries together have **73.7%** of all reports.

**Drugs and clinical**
7. The most reported drug is **Sodium Chloride** (993 reports), then Teduglutide (813), Uptravi (719) and Ozempic (713).
8. The top side effects are **Nausea** (3,163), Off label use (3,125) and Diarrhoea (2,903).
9. **Breast cancer** is the top cancer indication (1,612), then Myeloma (1,309). **Pulmonary arterial hypertension** is the top cardiac indication (909).
10. **Pfizer** has the most reports (5,935) but the lowest fatality rate in the top 5 (7.6%). **Takeda** has the highest fatality rate in the top 5 (13.7%).
11. In the Drug Risk Matrix, **Enhertu** has the highest fatality rate (44.5%) among drugs with 100+ reports. **Ozempic** (1.1%) and **Mounjaro** (1.7%) have high volume but low fatality.

**Patients**
12. **Adults** have the most reports (18,830), but the **Elderly** group has the highest fatality rate (19.2%, compared with 9.4% for adults and 3.1% for children).
13. **Females** have more reports (19,455 vs 17,225), but **males** have more fatal reports (2,633 vs 2,181). Male fatality rate is 15.3%; female fatality rate is 11.2%.
14. **80.0%** of reports list only **one drug** (29,355). The number of reports drops quickly as the number of drugs grows (5 reports with 15 drugs).

**Reporting time**
15. For follow-up reports, the median time between `init_fda_dt` and `fda_dt` is **159 days**.
16. **Lawyers** have the longest median reporting delay (1,107.5 days). **Health Professionals** have the shortest (69 days).

---

## 10. How to Open the Project

1. Open `Final FDA.twbx` in **Tableau Desktop** (the file was saved with Tableau 2026.2.3).
2. The data is inside the file as an extract, so the CSV files are not needed.
3. Start from the **Executive Overview** dashboard and use the left buttons to move between dashboards.
4. Use the **FILTERS** panel on the left, or click on charts to filter the dashboard.
