<p align="center">
  <img src="images/logo.png" width="140" alt="FAERS Analytics logo">
</p>

<h1 align="center">FAERS Analytics – Drug Safety Intelligence</h1>
<p align="center"><b>Power BI report on FDA Adverse Event Reporting System (FAERS) data</b><br>
Workbook: <code>FAERS power bi.pbix</code> · 3 report pages · 2020 Q1–2026 Q3</p>

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Data Sources](#2-data-sources)
3. [Data Modeling](#3-data-modeling)
4. [Data Preparation and Report Filters](#4-data-preparation-and-report-filters)
5. [Measures and Calculated Logic](#5-measures-and-calculated-logic)
6. [Visualizations](#6-visualizations)
7. [Report Pages](#7-report-pages)
8. [Filters and Interactivity](#8-filters-and-interactivity)
9. [Key Insights](#9-key-insights)
10. [Interpretation and Limitations](#10-interpretation-and-limitations)
11. [How to Open the Project](#11-how-to-open-the-project)

> **About the figures in this README:** report structure, visual fields, filter settings, KPI labels, and the Key Insights text were taken from the supplied PBIX. The Key Insights statements are embedded text annotations in the report; they are not DAX-driven cards and may not change when slicers are changed.

---

## 1. Project Overview

This project analyses adverse-event reports submitted to the U.S. Food and Drug Administration (FDA) through the **FDA Adverse Event Reporting System (FAERS)**. The Power BI report covers **27 quarters, from 2020 Q1 to 2026 Q3**.

The report contains:

| Item | Count / Description |
|---|---|
| Report pages | **3** |
| KPI cards | **18** (6 on each page) |
| Main chart and table visuals | **15** (5 on each page) |
| Slicers | **6**, synchronized across all report pages |
| Navigation and reset buttons | **4 on each page** |
| Page size | 1920 × 1080, Fit to Page |
| Reporting period | 2020 Q1–2026 Q3 (27 quarters) |

**The three report pages:**

1. **Executive Overview** – report volume, outcome severity, serious outcomes, reporting trend, and geography.
2. **Drug & Clinical Insights** – reported drugs, adverse reactions, cancer and cardiac indications, and drug roles.
3. **Patient & Polypharmacy** – patient demographics, outcome severity by sex and age, concurrent drugs, and reporting latency.

The report uses a clinical-blue visual theme, a shared left-side filter panel, page-navigation buttons, and a reset button. The dashboard background is a light grey-blue (`#EEF2F6`), with navy (`#1B4965`) and yellow (`#F4B41A`) used as key accents.

---

## 2. Data Sources

The report identifies its source as **FDA FAERS quarterly extracts**, with data **cleaned in Power Query**. The displayed reporting period is Q1 2020 through Q3 2026.

| Source / Table | Role in the report | Fields visible in report visuals |
|---|---|---|
| `Fact_AdverseEvents` | Report-level event and outcome information | `primaryid`, `quarter`, `outcome_severity`, `reporting_lag_days`; measures `Death` and `Hospitalization` |
| `Fact_ReportDrugs` | Drug records associated with reports | `primaryid`, `indication`, `gen_indication`, `role` |
| `Dim_Drug` | Drug reference information | `drugname`, `active_ingredient` |
| `Dim_Date` | Date-related analysis | `year`; measure `Median Therapy Days` |
| `Dim_Geography` (Occurrence) | Country where the event occurred | `Occurrence Country` |
| `Dim_Geography` (Reporter) | Reporter geography role | Separate role-playing instance of the geography dimension |
| `Dim_ReportPatient` | Patient demographics | `sex`, `age_group`, `age_years`, `weight_kg` |
| `Dim_Reporter` | Reporter characteristics and report counting | `reporter_Occupation`; measure `Total Reports` |
| `Bridge_Outcomes` | Outcome and indication reporting analysis | `outcome`; measures `Indication Reports`, `Avg Drugs per Report`, `Distinct Indications` |
| `Bridge_SideEffects` | Adverse-reaction analysis | `side_effect` |

The table list above is based on the table instances shown in the PBIX model diagram and the fields referenced by the report visuals. `Dim_Geography` appears twice as a role-playing dimension: once for occurrence country and once for reporter geography. Therefore, the diagram shows **10 table instances representing 9 distinct table entities**.

The PBIX contains its Power BI semantic model. The report's visible description confirms Power Query preparation, but the exact sequence of M transformations and source-file names is not documented in the report definition.

---

## 3. Data Modeling

The model combines report-level and report-drug-level facts with supporting dimensions and bridge tables.

### 3.1 Fact tables

- **`Fact_AdverseEvents`** – contains report-level event and outcome fields used for quarterly trends, severity, fatality, hospitalization, and reporting-lag analysis.
- **`Fact_ReportDrugs`** – contains drug-related report information used for drug, indication, and drug-role analysis.

### 3.2 Dimensions

- **`Dim_Date`** – supports year and therapy-duration analysis.
- **`Dim_Drug`** – provides drug name and active-ingredient fields.
- **`Dim_Geography`** – used in two roles: occurrence country and reporter geography.
- **`Dim_ReportPatient`** – provides sex, age, age group, and weight.
- **`Dim_Reporter`** – provides reporter occupation and the `Total Reports` measure.

### 3.3 Bridge tables

- **`Bridge_Outcomes`** – supports outcome counts, indication report counts, average drugs per report, and distinct indication analysis.
- **`Bridge_SideEffects`** – supports adverse-reaction reporting analysis through `side_effect`.

This is a star-schema-oriented model with additional bridge tables for multi-valued outcomes and adverse reactions. The PBIX report-definition metadata exposes the table instances and the fields used by visuals, but not a readable relationship-key/cardinality listing. For exact join columns and relationship directions, use **Model view** in Power BI Desktop.

---

## 4. Data Preparation and Report Filters

### 4.1 Power Query preparation

Each report page includes the source note:

> Data: FDA FAERS quarterly extracts, cleaned in Power Query. Slicers are synced across all dashboard pages.

The PBIX confirms that Power Query is part of the preparation workflow. It does not expose a readable list of every transformation step in the report-definition files, so this README does not assume specific cleaning operations that cannot be verified from the supplied report metadata.

### 4.2 Report-level filter

A report-level filter is configured on `Dim_Date[year]`. The visible report period is **2020 Q1–2026 Q3**; the exact selected values in the Year filter are not stated in the report-definition metadata.

### 4.3 Visual-level filters

| Visual | Filter configured in the PBIX |
|---|---|
| Reports by Occurrence Country | Top 5 countries by `Total Reports` |
| Top Drugs | Top 10 `drugname` values by `Indication Reports` |
| Top Adverse Reactions | Top 10 `side_effect` values by `Total Reports` |
| Cancer Indications | `gen_indication` = `Cancer Therapy`; Top 8 indications |
| Cardiac Indications | `gen_indication` = `Cardiac`; Top 8 indications |
| Drug Role Composition | Top 10 drugs by `Indication Reports` |
| Reports and Fatality by Age Group | `age_group` = Unknown excluded |
| Reporting Lag by Reporter Occupation | `reporter_Occupation` = Unknown excluded |
| Indication Severity Mix | `Product used for unknown indication` excluded |

These filters are visual-specific. They should not be confused with the six synchronized dashboard slicers described in [Filters and Interactivity](#8-filters-and-interactivity).

---

## 5. Measures and Calculated Logic

### 5.1 Visible KPI cards

| Report page | KPI card | Field or measure used |
|---|---|---|
| Executive Overview | Total Reports | `Dim_Reporter[Total Reports]` |
| Executive Overview | Unique Drug Products | Count of `Dim_Drug[drugname]` |
| Executive Overview | Distinct Adverse Reactions | `Bridge_SideEffects[side_effect]` |
| Executive Overview | Fatal Reports % | `Death` ÷ `Total Reports` |
| Executive Overview | Hospitalization Rate | `Hospitalization` ÷ `Total Reports` |
| Executive Overview | Median Reporting Lag | Median of `Fact_AdverseEvents[reporting_lag_days]` |
| Drug & Clinical Insights | Avg Drugs per Report | `Bridge_Outcomes[Avg Drugs per Report]` |
| Drug & Clinical Insights | Distinct Indications | `Bridge_Outcomes[Distinct Indications]` |
| Drug & Clinical Insights | Unique Drug Products | Count of `Dim_Drug[active_ingredient]` |
| Drug & Clinical Insights | Fatal Reports % | `Death` ÷ `Total Reports` |
| Drug & Clinical Insights | Manufacturers | Count of `Fact_AdverseEvents[company]` |
| Drug & Clinical Insights | Median Therapy Duration | `Dim_Date[Median Therapy Days]` |
| Patient & Polypharmacy | Median Reporting Lag | Median of `Fact_AdverseEvents[reporting_lag_days]` |
| Patient & Polypharmacy | Fatal Reports % | `Death` ÷ `Total Reports` |
| Patient & Polypharmacy | Avg Drugs per Report | `Bridge_Outcomes[Avg Drugs per Report]` |
| Patient & Polypharmacy | Average Patient Age | Average of `Dim_ReportPatient[age_years]` |
| Patient & Polypharmacy | Patients (Reports) | Count of `Fact_ReportDrugs[primaryid]` |
| Patient & Polypharmacy | Average Weight | Average of `Dim_ReportPatient[weight_kg]` |

### 5.2 Native visual calculations

The report definition exposes these DAX expressions as native visual calculations:

```DAX
Fatal Reports % = DIVIDE([Death], [Total Reports])

Hospitalization Rate = DIVIDE([Hospitalization], [Total Reports])

Fatality Rate = DIVIDE([Death], [Total Reports])
```

`Median Reporting Lag` is configured as a median aggregation over `reporting_lag_days`. Other measures, including `Total Reports`, `Indication Reports`, `Avg Drugs per Report`, `Distinct Indications`, and `Median Therapy Days`, are referenced by the visuals as model measures; their complete DAX definitions are not shown in the report-definition metadata.

### 5.3 Metric-definition notes

- The **Unique Drug Products** card does not use the same field on every page: Executive Overview counts `drugname`, while Drug & Clinical Insights counts `active_ingredient`. These values should not automatically be treated as the same metric.
- The **Patients (Reports)** card is built from a count of `Fact_ReportDrugs[primaryid]`. Its label should not be interpreted as a distinct-patient count without checking the underlying model measure and intended grain.
- The **Distinct Adverse Reactions** card uses `Bridge_SideEffects[side_effect]`; its exact model-level distinct-count logic should be verified in Model view before reusing it in another report.

---

## 6. Visualizations

The report has **5 main chart/table visuals on each page**.

### 6.1 Executive Overview

| Visual | Type | Fields / logic |
|---|---|---|
| Reports Trend Over Time | Line chart | `quarter` by `Total Reports`; Death and Hospitalization appear in tooltips |
| Event Severity Distribution | Donut chart | `outcome_severity` by `Total Reports` |
| Serious Outcomes Breakdown | Clustered bar chart | `Bridge_Outcomes[outcome]` by `Total Reports` |
| Reports by Occurrence Country | Clustered bar chart | `Occurrence Country` by `Total Reports`; Top 5 filter |
| Indication Severity Mix | 100% stacked bar chart | `indication` split by `outcome_severity`; unknown indication excluded |

### 6.2 Drug & Clinical Insights

| Visual | Type | Fields / logic |
|---|---|---|
| Top 10 Drugs | Clustered bar chart | `Dim_Drug[drugname]` by `Indication Reports`; Death and Hospitalization in tooltips |
| Top 10 Adverse Reactions | Clustered bar chart | `Bridge_SideEffects[side_effect]` by `Total Reports` |
| Top Cancer Indications | Clustered bar chart | Cancer Therapy group; Top 8 `indication` values |
| Top Cardiac Indications | Clustered bar chart | Cardiac group; Top 8 `indication` values |
| Drug Role Composition | Bar chart | `drugname` split by `Fact_ReportDrugs[role]` |

### 6.3 Patient & Polypharmacy

| Visual | Type | Fields / logic |
|---|---|---|
| Reports and Fatality by Age Group | Line and clustered column combo | `age_group`, `Total Reports`, and `Fatality Rate`; average age in tooltip |
| Reporting Lag by Reporter Occupation | Clustered bar chart | Median `reporting_lag_days` by `reporter_Occupation`; Unknown excluded |
| Gender & Outcome Severity | 100% stacked column chart | `sex` split by `outcome_severity`, using `Total Reports` |
| Indication Severity Mix | 100% stacked bar chart | `indication` split by `outcome_severity`; unknown indication excluded |
| Report Count Summary | Table | Count of `Fact_ReportDrugs[primaryid]` |

---

## 7. Report Pages

All three pages use the same overall layout and shared navigation/filter panel.

### 7.1 Executive Overview

**Title:** *FDA FAERS Executive Safety Overview – Adverse Event Reporting Trends, Geographic Distribution & Severity Breakdown*

| Area | Content |
|---|---|
| KPI row | Total Reports · Unique Drug Products · Distinct Adverse Reactions · Fatal Reports % · Hospitalization Rate · Median Reporting Lag |
| Main visuals | Reports Trend Over Time · Serious Outcomes Breakdown · Event Severity Distribution · Reports by Occurrence Country · Indication Severity Mix |
| Sidebar | FAERS Analytics branding, navigation buttons, and FILTERS section |

### 7.2 Drug & Clinical Insights

**Title:** *Drug & Clinical Risk Insights – Top Reported Medications, Adverse Reactions, Indications & Manufacturer Risk Profiles*

| Area | Content |
|---|---|
| KPI row | Avg Drugs per Report · Distinct Indications · Unique Drug Products · Fatal Reports % · Manufacturers · Median Therapy Duration |
| Main visuals | Top 10 Drugs · Top 10 Adverse Reactions · Top Cancer Indications · Top Cardiac Indications · Drug Role Composition |
| Sidebar | Shared filters and page navigation |

### 7.3 Patient & Polypharmacy

**Title:** *Patient Demographics & Polypharmacy Insights – Age & Gender Vulnerability, Concurrent Drug Risk & Reporting Latency Analysis*

| Area | Content |
|---|---|
| KPI row | Median Reporting Lag · Fatal Reports % · Avg Drugs per Report · Average Patient Age · Patients (Reports) · Average Weight |
| Main visuals | Reports and Fatality by Age Group · Reporting Lag by Reporter Occupation · Gender & Outcome Severity · Indication Severity Mix · Report Count Summary |
| Sidebar | Shared filters and page navigation |

---

## 8. Filters and Interactivity

### 8.1 Synchronized dashboard slicers

Each page contains the same **6 dropdown slicers**. The report's page text states that slicers are synchronized across all dashboard pages.

| Slicer | Field |
|---|---|
| Drug Name | `Dim_Drug[drugname]` |
| Reporting Quarter | `Fact_AdverseEvents[quarter]` |
| Country of Occurrence | `Dim_Geography (Occurrence)[Occurrence Country]` |
| Sex | `Dim_ReportPatient[sex]` |
| Age Group | `Dim_ReportPatient[age_group]` |
| Outcome Severity | `Fact_AdverseEvents[outcome_severity]` |

A report-level Year filter on `Dim_Date[year]` is also configured.

### 8.2 Navigation and reset

Every page has four buttons:

- **Executive Overview** – opens the overview page.
- **Drug & Clinical** – opens the drug and clinical page.
- **Patient & Polypharmacy** – opens the patient analysis page.
- **Reset all filters** – resets the report filters.

### 8.3 Cross-visual interaction

The report uses Power BI visual interactions so selecting a category can filter or highlight related visuals. The precise interaction behavior can be reviewed or changed through **Format → Edit interactions** in Power BI Desktop.

---

## 9. Key Insights

The following statements are taken from the report's embedded **KEY INSIGHTS** text panels. They describe the figures written into those text panels and should be checked against the live visuals after changing slicers.

### 9.1 Executive Overview

1. **Fatality and hospitalization:** 1 in 8 reports is fatal (**13.1%**) and **60.6%** involve hospitalization.
2. **Geography:** China, Japan, and the USA account for **61%** of reports; Asia accounts for **49%**.
3. **Reporting volume:** approximately **1,360 reports per quarter**, ranging from **1,269 to 1,460**.
4. **Severity:** Severe outcomes account for **57.6%** of reports.
5. **Reporting delay:** half of reports reach the FDA within **194 days** of the event.
6. **Reporter type:** physicians submit **48%** of reports, while consumers submit **15%**.

### 9.2 Drug & Clinical Insights

1. **Most reported drug:** Sodium chloride leads with **1,182 reports**; the report notes that it is mostly a co-administered diluent.
2. **Fatal share among top drugs:** Enhertu (**44.5%**) and Uptravi (**39.2%**) are highest; Ozempic is lowest (**1.1%**).
3. **Adverse reactions:** nausea, off-label use, and diarrhoea are the most reported reactions.
4. **Cancer indications:** breast cancer leads with **2,030 reports**, ahead of myeloma (**1,930**).
5. **Manufacturers:** Pfizer has **5,935 reports** and a **7.6%** fatality rate; Celgene has the highest fatality rate in the top 10 (**22.7%**).
6. **Cardiac indications:** pulmonary arterial hypertension leads with **900 reports**.

### 9.3 Patient & Polypharmacy

1. **Age:** the elderly group has a **19.2%** fatality rate, compared with **9.4%** for adults.
2. **Sex:** men account for **47%** of reports and have a higher fatality rate (**15.3%**) than women (**11.2%**).
3. **Concurrent drugs:** the report's insight text states that fatality rises from **12.2%** with one drug to approximately **24%** with four to five drugs.
4. **Polypharmacy volume:** 1 in 5 reports lists two or more concurrent drugs.
5. **Reporter occupation:** physicians have a median reporting delay of **298 days**, compared with **69 days** for other health professionals.
6. **Patient profile:** the typical patient is shown as **57 years old** and **66 kg**; women file **53%** of reports.

---

## 10. Interpretation and Limitations

FAERS is a spontaneous-reporting system used for post-market safety surveillance. A report does **not** establish that a drug caused the reported event. Reporting can be incomplete, duplicated, unverified, and affected by under-reporting and other reporting biases. FAERS report counts cannot be used on their own to calculate event incidence or to establish comparative drug risk.

For the FDA's explanation of FAERS data limitations, see the [FDA FAERS Public Dashboard – About](https://fis.fda.gov/extensions/fpdwidgets/2e01da82-13fe-40e0-8c38-4da505737e36.html).

**Important when interpreting this report:**

- A larger number of reports does not necessarily mean that a product is more dangerous or that an event is more likely to occur.
- Fatality percentages in this report describe the reports represented in the model; they are not population-level mortality rates.
- The Key Insights panels are static report text. Their figures may not respond to slicer selections or subsequent data refreshes.
- Differences in metric definitions across pages (for example, `drugname` versus `active_ingredient`) should be resolved before comparing KPI values.
- Findings are descriptive and hypothesis-generating. They should not be used alone for clinical decisions or causal conclusions.

---

## 11. How to Open the Project

1. Open **`FAERS power bi.pbix`** in **Microsoft Power BI Desktop**.
2. Start from the **Executive Overview** page.
3. Use the navigation buttons to move between Executive Overview, Drug & Clinical, and Patient & Polypharmacy.
4. Use the six slicers in the left-side **FILTERS** panel to explore the report. The slicers are synchronized across the three pages.
5. Select **Reset all filters** to return to the unfiltered view.
6. To inspect or modify data preparation, open **Transform data** (Power Query). To review table relationships and measure definitions, open **Model view**.

The PBIX includes the report's semantic model and its packaged data snapshot. Refreshing the model may still depend on the source connections and credentials configured in Power BI.
