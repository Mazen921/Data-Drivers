<h1 align="center">Data Drivers | FAERS Drug Safety Analytics</h1>
<p align="center">
  <b>End-to-end drug safety analytics using SQL, Python, Streamlit, Tableau and Power BI</b><br>
  FDA Adverse Event Reporting System (FAERS) · 2020 Q1–2026 Q3
</p>

---

## GitHub Repository Description

> End-to-end analysis of FDA FAERS adverse-event reports using SQL, Python/Pandas, Streamlit, Tableau and Power BI to explore drug reporting patterns, adverse reactions, outcome severity and reporting delays.

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Project Idea and Research Questions](#2-project-idea-and-research-questions)
3. [Data Source and Scope](#3-data-source-and-scope)
4. [Project KPIs](#4-project-kpis)
5. [Solution Architecture](#5-solution-architecture)
6. [Tools and Project Deliverables](#6-tools-and-project-deliverables)
7. [Work Plan](#7-work-plan)
8. [Team Members](#8-team-members)
9. [Roles and Responsibilities](#9-roles-and-responsibilities)
10. [Key Findings and Recommendations](#10-key-findings-and-recommendations)
11. [Project Files](#11-project-files)
12. [How to Access the Deliverables](#12-how-to-access-the-deliverables)
13. [Data Interpretation and Limitations](#13-data-interpretation-and-limitations)
14. [Instructor](#14-instructor)

---

## 1. Project Overview

**Data Drivers – FAERS Drug Safety Analytics** is an end-to-end data analytics project based on a sample of adverse-event reports submitted to the U.S. Food and Drug Administration (FDA) through the **FDA Adverse Event Reporting System (FAERS)**.

The project examines reports spanning **27 quarters, from 2020 Q1 to 2026 Q3**. It uses a combination of data engineering, data analysis and business intelligence tools to explore reported medications, adverse reactions, patient and reporter characteristics, outcome severity, geographic distribution and reporting delays.

The same project is explored through four connected workstreams:

- **SQL:** build a structured analytical warehouse using a Bronze → Silver → Gold medallion architecture.
- **Python and Streamlit:** prepare and analyze the data with Python, then present selected findings in an interactive dashboard.
- **Tableau:** create interactive dashboards for executive safety monitoring and clinical, demographic and reporting analysis.
- **Power BI:** provide a second interactive BI report with synchronized slicers, KPI cards and drill-down analysis.

The goal is to turn a large collection of spontaneous safety reports into accessible, descriptive insights that can support further pharmacovigilance investigation. The findings are exploratory and are not intended to establish that a medication caused an event.

## 2. Project Idea and Research Questions

### Project Idea

Analyze FDA adverse-event reports to understand which drugs and side effects are most frequently reported, how reported outcomes vary across demographic and clinical groups, who submits reports, and how reporting time differs across manufacturers.

### Research Questions

| ID | Research question | Main analysis areas |
|---|---|---|
| **RQ 01** | What are the most frequent drugs, and what are their reported side effects? | Drug report volume, adverse-reaction frequency, indications and drug-level outcome summaries. |
| **RQ 02** | What factors are associated with outcome severity? | Outcome severity, fatal and serious outcomes, age, sex, weight and other report characteristics. |
| **RQ 03** | What is the typical time between the FDA receiving the initial report and receiving a follow-up report? | Initial and follow-up FDA dates and median reporting time. |
| **RQ 04** | Which companies have the highest report volumes, and how long do they take to report events? | Manufacturer report counts and the time from event date to manufacturer report date. |

## 3. Data Source and Scope

### 3.1 Source and reporting period

- **Source:** FDA Adverse Event Reporting System (FAERS) quarterly data.
- **Coverage:** 2020 Q1 through 2026 Q3 (**27 quarters**).
- **Sample size:** approximately **50,000 source rows** in the project sample.
- **Analytical report set:** **36,683 unique report records** represented by `primaryid` in the project presentation and core analyses.
- **Geographic coverage:** **95 countries** represented in the project summary.

`primaryid` is used as a report-level identifier. It identifies a report record, **not a distinct patient**. Therefore, report counts in this project should not be described as counts of unique people or patients.

### 3.2 Data model at a glance

The core analytical design is summarized as **2 fact tables and 5 dimension tables**, with additional supporting structures used by individual BI models.

| Table / structure | Purpose |
|---|---|
| `Fact_AdverseEvents` | Report-level information, including report dates, event information, geography, outcomes, severity and reporting-lag fields. |
| `Fact_ReportDrugs` | Drug records associated with reports, including drug name, active ingredient, role, route, dose form, indication and therapy details. |
| `Dim_Drug` | Drug and active-ingredient attributes. |
| `Dim_Date` | Calendar and reporting-date attributes. |
| `Dim_Geography` | Country and geographic attributes; used in separate occurrence-country and reporter-country roles where needed. |
| `Dim_ReportPatient` | Available demographic attributes such as sex, age, age group and weight. These are report-associated attributes, not a verified patient registry. |
| `Dim_Reporter` | Reporter type, occupation and related reporting attributes. |
| Supporting tables | Long-format reaction/indication data and BI bridge structures support multi-valued outcomes and side-effect analysis. |

The Tableau workbook also uses an `unpivoted_faers_data` table for side effects, indications and other long-format analysis. The Power BI semantic model includes `Bridge_Outcomes` and `Bridge_SideEffects` for outcome and reaction analysis.

## 4. Project KPIs

The following figures summarize the project presentation and the default dashboard views. A metric can vary slightly between tools when its field, analytical grain, filter context or denominator differs; see the notes below the table.

| KPI | Project value | Description |
|---|---:|---|
| Source sample | **50,000 rows** | Approximate number of source rows in the project sample. |
| Unique report records | **36,683** | Distinct report records represented by `primaryid` in the project-wide summary. |
| Distinct drug names | **4,426** | Tableau Executive Overview KPI. |
| Reported medications | **3,640** | Medication count shown in the Python/Streamlit project summary; this is not necessarily the same field definition as Tableau's distinct drug-name KPI. |
| Distinct side effects / reactions | **6,670** | Distinct reactions shown in the Tableau and project summary. |
| Countries | **95** | Countries represented in the project summary. |
| Severe outcomes | **57.6%** | Share of reports classified as Severe in the project summary. |
| Fatal outcomes | **13.1%** | Share of reports classified as Fatal in the project summary. |
| Hospitalizations | **22,242** | Hospitalization reports in the Tableau analysis. |
| Median patient age | **61 years** | Median age shown in the project presentation. |
| Median FDA time | **158.5 days** | Median time shown for the FDA initial/follow-up reporting analysis. |
| Median manufacturer delay | **251 days** | Median event-to-manufacturer-report delay across the 15 largest senders in the presentation. |

**Metric comparability:** Tableau's default filters produce **36,680 reports** after excluding records with unknown age group and unknown outcome severity. Its KPI displays the median FDA time as approximately **159 days** (158.5 in the project presentation). Drug totals also vary by tool and field—for example, `drugname` and `active_ingredient` are not interchangeable. Use the relevant tool's measure definition when comparing figures.

## 5. Solution Architecture

The project follows a multi-layer workflow from source data to interactive reporting.

```mermaid
flowchart TD
    A[FAERS quarterly source data\n2020 Q1–2026 Q3] --> B[Data ingestion and preparation]
    B --> C[SQL Bronze layer\nStaging and raw data]
    C --> D[SQL Silver layer\nCleaned and validated data]
    D --> E[SQL Gold layer\nFact and dimension views]
    E --> F[Python and Pandas\nExploration and analysis]
    E --> G[Tableau\nInteractive dashboards]
    E --> H[Power BI\nInteractive reports]
    F --> I[Streamlit\nInteractive Python dashboard]
    G --> J[Project insights and recommendations]
    H --> J
    I --> J
    E --> J
```

The tools provide complementary views of the same analytical problem:

- SQL organizes and validates the data for analysis.
- Python supports flexible data preparation, exploratory analysis and custom calculations.
- Streamlit makes selected Python analyses accessible through an interactive web application.
- Tableau and Power BI communicate the results through interactive visual reports.

## 6. Tools and Project Deliverables

### 6.1 SQL – Data Warehouse and Medallion Architecture

The SQL workstream structures the FAERS data into a layered analytical warehouse.

| Layer | Main purpose | Project work |
|---|---|---|
| **Bronze** | Ingest and preserve source data. | Raw and staging structures, including `Bronze.FAERS_Staging` and `Bronze.FAERS_Raw`. |
| **Silver** | Clean, standardize and validate the data. | `Silver.FAERS_Clean`, type conversions, deduplication at the report/drug grain, validation checks and physical indexes. |
| **Gold** | Expose analysis-ready structures. | Fact and dimension views, including `Gold.vw_Fact_AdverseEvents` and `Gold.vw_Dim_Reporter`. |

The SQL workflow includes data-quality checks, ETL metadata tracking, date and value validation (including date-conflict checks such as `dq_date_conflict`), outcome-severity flags, and a distinction between report-level and report-drug-level records. The deduplication logic includes the `(primaryid, drug_seq)` combination for report-drug records. Silver-layer indexes support query performance. The Gold layer is exposed through **views**, rather than being described as a set of physically materialized Gold tables.

**SQL analysis examples**

1. **Who reports adverse events?** The Gold-layer reporter analysis shows physicians as the largest occupation group, with **17,505 reports (47.7%)**. Health professionals, including physicians and pharmacists, account for approximately **81%** of reports; consumers account for **14.8%**.
2. **Fatality share by drug:** selected examples include Zuclopenthixol (**42 of 43 reports; 97.7%**) and Clozaril (**44 of 55; 80%**). The analysis also highlights report volume and fatal-outcome share for drugs such as Uptravi and Enhertu.

### 6.2 Python – Data Preparation and Analysis

Python is used for data loading, transformation, exploratory data analysis and custom calculations.

Main analysis areas include:

- Working with the FAERS sample using **Pandas**.
- Summarizing reports, drugs, countries, outcomes and adverse reactions.
- Exploring severity across patient/report characteristics, including age and weight groups.
- Calculating manufacturer reporting delay using the difference between manufacturer report date (`mfr_dt`) and event date (`event_dt`).
- Producing analytical outputs used by the Streamlit application and project presentation.

### 6.3 Streamlit – Interactive Python Dashboard

The Streamlit deliverable presents selected Python analyses in an interactive dashboard.

**Features documented in the project presentation:**

- Light and dark dashboard themes.
- KPI cards and an interactive 3D globe for geographic reporting patterns.
- Top-country reporting comparisons.
- Annual reporting trajectory.
- Manufacturer reporting-delay analysis.

The dashboard provides a visual way to explore key report counts, geographic concentration, outcome severity and reporting-time patterns without requiring the user to run individual analysis scripts.

The broader FAERS Streamlit application also contains clinical safety analysis workflows, including a structured Clinical Advisor Wizard, disproportionality/signal calculations (PRR, ROR and chi-square), drug and reaction exploration, and an AI-assisted research interface. The application supports English and Arabic layouts (including right-to-left alignment) and report exports. These application capabilities are separate from the core KPI and visualization summary shown in the project presentation.

### 6.4 Tableau – Executive and Clinical Safety Dashboards

The Tableau workbook, **`Final FDA.twbx`**, contains:

| Workbook component | Count |
|---|---:|
| Data sources | **2** |
| Tables in the data model | **9** |
| Worksheets | **21** |
| Dashboards | **3** |
| Filter actions | **7** |

**Dashboards**

1. **Executive Overview** – KPI cards, quarterly reporting trend, serious outcomes, event severity and geographic distribution.
2. **Drug & Clinical Insights** – top reported drugs, adverse reactions, cancer and cardiac indications, and manufacturer risk comparisons.
3. **Patient & Polypharmacy Insights** – age and sex distributions, concurrent drug counts, patient characteristics and FDA reporting latency.

**Key Tableau features**

- Star-schema-oriented relationships around `Fact_AdverseEvents`.
- Role-playing geography dimensions for occurrence country and reporter country.
- A separate unpivoted data source blended with the main data source for reaction and indication analysis.
- Shared dashboard filters for outcome severity, sex, top countries, quarter and age group.
- Interactive filter actions and navigation buttons across the three dashboards.
- Calculated fields for country grouping and median FDA time, plus table calculations for percentage of total and running totals.

The Tableau KPI set includes total reports, distinct drugs, distinct reactions, fatal reports percentage and median FDA time. An additional Serious Reports % worksheet is present outside the dashboards.

### 6.5 Power BI – Interactive BI Report

The Power BI deliverable, **`FAERS power bi.pbix`**, contains three report pages.

| Report component | Count |
|---|---:|
| Report pages | **3** |
| KPI cards | **18** |
| Main chart/table visuals | **15** |
| Synchronized slicers | **6** |
| Navigation and reset buttons | **4 per page** |

**Report pages**

1. **Executive Overview** – report volume, outcome severity, serious outcomes, quarterly trend, occurrence geography and indication severity.
2. **Drug & Clinical Insights** – top drugs and adverse reactions, cancer and cardiac indications, and drug-role composition.
3. **Patient & Polypharmacy** – reporting lag, fatality and report counts by age group, sex and outcome severity, and concurrent-drug analysis.

**Power BI model and interaction features**

- Report-level facts and report-drug facts, supported by date, drug, geography, patient and reporter dimensions.
- `Bridge_Outcomes` and `Bridge_SideEffects` structures for multi-valued outcome and reaction analysis.
- Power Query preparation.
- Six synchronized slicers for drug name, reporting quarter, country of occurrence, sex, age group and outcome severity.
- Page navigation, a reset-all-filters button and cross-visual interactions.
- DAX calculations used for fatal-report percentage, hospitalization rate and fatality rate.

The Power BI model includes measures whose full DAX definitions should be checked in Model view before reusing them elsewhere. Some KPI labels also use different underlying fields on different pages; these are documented in the Power BI report README.

## 7. Work Plan

The team followed a collaborative workflow across the four tool tracks.

| Phase | Activities | Main output |
|---|---|---|
| **1. Project scoping** | Define the project objective, reporting period, research questions and analysis requirements. | Project scope and research questions. |
| **2. Data understanding and preparation** | Review the FAERS source data, inspect fields and data grain, prepare the sample and identify quality issues. | Prepared dataset and data dictionary/field understanding. |
| **3. SQL warehouse development** | Ingest source data, build Bronze and Silver layers, validate records and expose Gold fact/dimension views. | SQL medallion warehouse and analytical views. |
| **4. Python analysis and application** | Perform data analysis, calculate metrics and build the Streamlit dashboard. | Python analysis and interactive Streamlit dashboard. |
| **5. BI development** | Build Tableau worksheets/dashboards and Power BI report pages, KPIs, filters and interactions. | Tableau workbook and Power BI report. |
| **6. Validation and presentation** | Compare definitions and outputs across tools, interpret the findings, prepare recommendations and document the deliverables. | Validated project insights, presentation and repository documentation. |

## 8. Team Members

The project was completed by five team members:

1. **Mazen Sherif**
2. **Youssef Waleed**
3. **Yomna Said**
4. **Reem Gamal**
5. **Ahmed Yasser**

## 9. Roles and Responsibilities

All five team members contributed **equally across the project**. Responsibilities were shared rather than divided into exclusive tool-specific roles. Every member participated in the project work across **SQL, Python, Streamlit, Tableau and Power BI**.

Shared responsibilities included:

- Understanding the FAERS data, its structure and reporting limitations.
- Data preparation, cleaning, validation and analysis.
- Developing and reviewing SQL warehouse components.
- Building Python analyses and the Streamlit dashboard.
- Creating and refining Tableau and Power BI visualizations.
- Checking KPI definitions and interpreting analytical results.
- Preparing project documentation, presentation content and recommendations.

| Team member | Contribution |
|---|---|
| Mazen Sherif | Equal contribution across SQL, Python, Streamlit, Tableau, Power BI, analysis and documentation. |
| Youssef Waleed | Equal contribution across SQL, Python, Streamlit, Tableau, Power BI, analysis and documentation. |
| Yomna Said | Equal contribution across SQL, Python, Streamlit, Tableau, Power BI, analysis and documentation. |
| Reem Gamal | Equal contribution across SQL, Python, Streamlit, Tableau, Power BI, analysis and documentation. |
| Ahmed Yasser | Equal contribution across SQL, Python, Streamlit, Tableau, Power BI, analysis and documentation. |

## 10. Key Findings and Recommendations

### 10.1 Key findings

**Reporting distribution**

- China, Japan and the United States together account for approximately **59.7%** of reports in the project summary.
- The top eight countries account for approximately **81%** of reports.

**Outcome severity**

- Approximately **57.6%** of reports are classified as Severe and **13.1%** as Fatal.
- Hospitalization is the leading serious outcome in the Tableau analysis, with **22,242 reports**.
- Adult and elderly groups account for the largest absolute burden of severe and fatal outcomes in the analyses. Below-average-weight cohorts also account for a high absolute volume of these outcomes; absolute volume should not be confused with a group-specific rate.

**Reporter characteristics**

- Physicians account for **47.7%** of reports (**17,505**).
- Health professionals collectively account for approximately **81%** of reports.
- Consumers account for approximately **14.8%**.

**Drugs and adverse reactions**

- Frequently reported drugs across the project outputs include Sodium Chloride, Teduglutide, Uptravi and Enhertu. Their exact order and report counts vary by tool, filters and drug-field definition.
- Commonly reported reactions include nausea, off-label use and diarrhoea.
- Selected drugs show high fatal-outcome proportions within the reports analyzed. For example, Zuclopenthixol and Clozaril have high percentages in small report groups, while Uptravi and Enhertu combine larger report volumes with notable fatal-outcome shares.

**Reporting time**

- The median FDA time between the initial and follow-up reporting dates is **158.5 days** in the project presentation.
- The median manufacturer delay is **251 days** across the 15 largest senders.
- Manufacturer delays vary widely: Novo Nordisk (**867 days**) and Takeda (**851.5 days**) are among the slowest in the analysis, while Baxter (**19 days**) and Pfizer (**53 days**) are among the fastest.

### 10.2 Recommendations

1. **Prioritize further review of high-signal drugs.** Investigate drugs with unusually high fatal-outcome proportions, while considering the number of reports and the context of each case.
2. **Improve reporting timeliness.** Review reporting workflows for manufacturers with long event-to-report delays and consider measurable timeliness targets.
3. **Monitor demographic patterns carefully.** Examine age and weight groups using both counts and appropriate denominators; high report volume alone does not establish higher individual risk.
4. **Interpret 2026 trends as partial-year data.** The project ends at 2026 Q3, so the 2026 total is not a full-year count and should not be compared directly with complete years as evidence of a decline.
5. **Validate signals with additional evidence.** Use FAERS findings to generate questions for further investigation, not as stand-alone evidence of causality or incidence.

## 11. Project Files

The GitHub repository is organized into the following tool-specific folders:

```text
Data-Drivers/
├── Power BI/       # Power BI report and related assets
├── Python/         # Python analysis and supporting files
├── SQL/            # SQL warehouse, ETL and analytical scripts
├── Streamlit/      # Interactive Python web application
├── Tableau/        # Tableau workbook and related assets
└── README.md       # Main project documentation
```

Open each folder to access its corresponding deliverables:

- [Power BI](Power%20BI/)
- [Python](Python/)
- [SQL](SQL/)
- [Streamlit](Streamlit/)
- [Tableau](Tableau/)

The main BI files documented for this project are:

- Tableau workbook: `Final FDA.twbx`
- Power BI report: `FAERS power bi.pbix`

## 12. How to Access the Deliverables

1. Open the relevant folder in this repository: `SQL`, `Python`, `Streamlit`, `Tableau` or `Power BI`.
2. **SQL:** review and execute the warehouse scripts in their intended dependency order—Bronze ingestion, Silver preparation/validation, then Gold views and analysis.
3. **Python:** open the supplied notebooks or scripts in a Python environment with the project's required packages installed.
4. **Streamlit:** open the Streamlit project folder and follow its application entry point and dependency instructions. Where the entry point is `app.py`, run it with `streamlit run app.py` from the appropriate environment.
5. **Tableau:** open `Final FDA.twbx` in Tableau Desktop. The packaged workbook contains its data extract.
6. **Power BI:** open `FAERS power bi.pbix` in Microsoft Power BI Desktop. Use the page navigation and synchronized slicers to explore the report.

For reproducibility, use the data files and dependency versions included with the relevant tool folder. Refreshing a workbook or application may require the original source data path and any connection settings configured in that project.

## 13. Data Interpretation and Limitations

FAERS is a spontaneous-reporting system used for post-market safety surveillance. A report records a suspected adverse event; it does **not** prove that a drug caused the event.

Important limitations when interpreting this project:

- **Reports are not patients.** `primaryid` identifies a report record and must not be treated as a unique-person identifier.
- **No incidence denominator:** FAERS report counts alone cannot establish the incidence or probability of an adverse event among all people taking a drug.
- **Reporting bias and under-reporting:** not every event is reported, and reporting behavior can vary by drug, manufacturer, country and reporter type.
- **Duplicates and follow-ups:** reports may contain updates or follow-up submissions. Report-level and case-level analyses require appropriate identifiers and deduplication rules.
- **Association is not causation:** a high report count or fatal-outcome percentage does not prove that a medication caused the outcome.
- **Small denominators matter:** an extreme percentage based on a small number of reports should be interpreted cautiously.
- **Metrics differ by model and filter context:** totals can vary across Python, Tableau and Power BI when the grain, included records, source fields, filters or calculation definitions differ.
- **Partial-year coverage:** 2026 data ends at Q3 in this project.

For additional context, refer to the [FDA FAERS Public Dashboard – About](https://fis.fda.gov/extensions/fpdwidgets/2e01da82-13fe-40e0-8c38-4da505737e36.html).

## 14. Instructor

**Instructor:** *To be added before final submission.*

---

<p align="center"><b>DATA DRIVERS</b><br>Turning adverse-event reports into actionable analytical insights.</p>
