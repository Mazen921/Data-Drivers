# FDA FAERS Data Warehouse

A SQL Server data warehouse project built on FDA Adverse Event Reporting System (FAERS) data. The project demonstrates an end-to-end **Medallion Architecture (Bronze → Silver → Gold)** for ingesting, cleaning, validating, modeling, and analyzing adverse drug event data.

---

## 1. Project Overview

The goal of this project is to transform raw FAERS reporting data into a reliable analytical warehouse that can be queried by analysts and connected to BI tools such as Power BI, Tableau, Streamlit, or Python.

The solution is designed around three layers:

```text
                FDA FAERS CSV
                      |
                      v
              +---------------+
              |     BRONZE    |
              | Raw / Staging |
              +---------------+
                      |
                      v
              +---------------+
              |     SILVER    |
              | Clean / DQ    |
              +---------------+
                      |
                      v
              +---------------+
              |      GOLD     |
              | Facts / Dims  |
              | Analytical    |
              | Views         |
              +---------------+
                      |
          +-----------+-----------+
          |           |           |
          v           v           v
        SQL        Power BI    Tableau
                              / Python
```

The uploaded SQL implementation creates the `FAERS_DataWarehouse` database and the `Bronze`, `Silver`, and `Gold` schemas. The database creation script intentionally drops and recreates the database when it already exists, so it should only be used when a full reset is intended.

---

## 2. Dataset

The project uses a sampled FAERS CSV dataset containing the source FAERS fields plus several derived fields prepared for analysis.

The Bronze staging table is designed to preserve the source structure using **58 source columns**. Raw ingestion is intentionally permissive: source values are initially loaded as text so that malformed values do not cause the CSV ingestion step to fail.

Important source concepts include:

- `primaryid` — FAERS report identifier
- `drug_seq` — drug sequence within a report
- `drugname` — reported drug
- `role_cod` — role of the drug in the report
- `route` — administration route
- `dose_form` — reported dosage form
- `rept_cod` — report type
- `mfr_sndr` — manufacturer/sender
- `reporter_country` — reporting country
- `occr_country` — country where the event occurred
- `age` / `age_years`
- `sex`
- `wt` / `weight_kg`
- `side_effects`
- `outcomes`
- `indication`
- `start_date`
- `end_date`
- `event_date`

> **Important:** `primaryid` represents a FAERS report identifier. It should not be interpreted as a unique real-world patient identifier.

---

# 3. Architecture

## Bronze Layer

The Bronze layer is responsible for **raw ingestion and traceability**.

### Tables

### `Bronze.FAERS_Staging`

Temporary landing table containing the original source columns.

All source fields are stored as `NVARCHAR` so that the ingestion process can accept values before data-type validation and transformation.

### `Bronze.FAERS_Raw`

Stores the ingested source data and adds ETL metadata:

- `ingestion_id`
- `source_file`
- `ingestion_date`

This gives the pipeline basic load tracking and lineage.

### Bronze loading process

The stored procedure:

```sql
EXEC Bronze.Load_Bronze @FilePath = 'D:\FAERS_DataWarehouse\Dataset\faers_sample.csv';
```

performs the following:

1. Validates the supplied file path.
2. Extracts the source filename.
3. Truncates the staging table.
4. Loads the CSV into `Bronze.FAERS_Staging`.
5. Counts staged rows.
6. Transfers the staging data into `Bronze.FAERS_Raw`.
7. Adds ETL metadata.
8. Commits the transaction.
9. Reports row counts and execution duration.
10. Rolls back the transaction if an error occurs.

This design separates **raw ingestion** from **data cleaning**.

---

# 4. Silver Layer

The Silver layer converts the raw Bronze data into a cleaner, typed, analysis-ready dataset.

## `Silver.FAERS_Clean`

The Silver table contains:

- Proper SQL Server data types
- Standardized text
- Cleaned demographic fields
- Drug classifications
- Outcome classifications
- Country normalization
- Indication categories
- Data-quality flags
- ETL metadata

The table uses:

```text
PRIMARY KEY (primaryid, drug_seq)
```

which establishes the intended Silver grain as:

> **One row per report (`primaryid`) + drug (`drug_seq`).**

---

## 5. Silver Cleaning Rules

The `Silver.Load_Silver` procedure applies several transformations.

### Text cleaning

Text values are:

- Trimmed
- Converted to uppercase where appropriate
- Empty strings converted to `NULL`
- Literal `nan` values converted to `NULL`

### Data types

The procedure uses `TRY_CAST` / `TRY_CONVERT` to safely convert fields into:

- `BIGINT`
- `INT`
- `DECIMAL`
- `DATE`

### Age validation

Valid ages are retained only when:

```text
0 <= age <= 120
```

Invalid values are converted to `NULL`.

### Weight validation

Valid kilogram values are retained only when:

```text
0.4 <= weight_kg <= 400
```

Invalid values are converted to `NULL`.

### Sex standardization

Values such as:

```text
M / MALE
F / FEMALE
```

are standardized to:

```text
Male
Female
```

### Drug role classification

`role_cod` is translated into readable labels:

| Code | Meaning |
|---|---|
| PS | Primary Suspect |
| SS | Secondary Suspect |
| C | Concomitant |
| I | Interacting |
| Other | Unknown |

### Dose-form classification

The project groups raw dosage-form descriptions into analytical categories such as:

- Oral Solid
- Parenteral/Injectable
- Oral Liquid/Suspension
- Inhalation
- Nasal/Drops
- Topical/Transdermal
- Ophthalmic/Otic
- Rectal/Vaginal/Local

### Outcome severity

FAERS outcome codes are interpreted into severity categories.

The project specifically recognizes codes such as:

- `DE` — Death
- `LT` — Life-Threatening
- `HO` — Hospitalization
- `DS` — Disability
- `CA` — Congenital Anomaly
- `RI` — Required Intervention
- `OT` — Other Serious

The Silver layer derives an `outcome_severity` classification while the Gold fact views also retain explicit fatal/serious flags.

### Country mapping

Country codes are mapped into readable country names in the Silver layer.

### Indication classification

The reported indication is mapped into broader analytical categories, including:

- Cancer Therapy
- Type 2 Diabetes
- Cardiac
- Psychiatric/Psychological
- Immunological/Immune
- Allergy & Asthma
- Inflammatory Diseases
- Gastrointestinal (GIT)
- Renal
- Neural
- Respiratory
- Musculoskeletal
- Other Indications
- Other/Unknown

### Duplicate handling

The Silver layer keeps one row per:

```text
(primaryid, drug_seq)
```

using the earliest `ingestion_id`.

### Date-quality check

If:

```text
start_date > end_date
```

the row is not deleted.

Instead:

```text
dq_date_conflict = 1
```

This is important because the project preserves the data while making the quality issue visible to analysts.

---

# 6. Data Quality

The project includes validation queries for both Bronze and Silver.

## Bronze validation

Bronze checks include:

- Staging row count
- Raw row count
- Difference between staging and raw
- ETL metadata completeness
- Source filename
- First and last ingestion dates
- Sample records

The goal is to confirm that the ingestion process did not unexpectedly lose records.

## Silver validation

Silver validation checks include:

- Primary key completeness
- Duplicate `(primaryid, drug_seq)` values
- NULL counts
- Age range
- Weight range
- Event-date range
- Date conflicts
- Drug role distribution
- Age-group distribution
- Sex distribution
- Sample cleaned records

The validation layer therefore checks both:

```text
Technical correctness
        +
Business/data quality
```

---

# 7. Gold Layer

The Gold layer is designed as a **view-based analytical star schema** on top of Silver.

No physical Gold fact or dimension tables are required.

Instead, SQL Server views provide a clean analytical interface over the cleaned Silver data.

This means:

- Silver remains the physical cleaned dataset.
- Gold provides reusable analytical structures.
- Gold views always read the current Silver data.
- Analysts do not need to work directly with the raw Bronze layer.
- Report-level and drug-level grains are kept separate.

---

# 8. Gold Fact Views

## `Gold.vw_Fact_AdverseEvents`

### Grain

```text
1 row per primaryid
```

This is the **report-level fact**.

It reduces the drug-level Silver rows into one analytical row per FAERS report.

It also aggregates information across the drugs belonging to the report.

The view includes report-level information such as:

- Report identifiers
- Case information
- Event dates
- FDA dates
- Reporter information
- Geography
- Drug counts
- Primary suspect drug count
- Outcome severity
- Fatal flag
- Serious flag
- Date-quality flag

### Why this matters

If a report contains multiple drugs, counting rows directly from Silver can inflate report-level metrics.

The report fact solves this by creating a separate report-level grain.

---

## `Gold.vw_Fact_ReportDrugs`

### Grain

```text
1 row per (primaryid, drug_seq)
```

This is the **drug-level fact**.

It preserves the relationship between:

```text
Report -> Drug
```

and supports analysis such as:

- Drugs involved in reports
- Drug roles
- Dose forms
- Routes
- Indications
- Therapy duration
- Fatal/serious flags
- Follow-up cases
- Drug-level safety analysis

---

# 9. Gold Dimension Views

## `Gold.vw_Dim_Drug`

Grain:

```text
1 row per normalized drug formulation
```

The drug key is generated using SHA2-256 from normalized drug attributes.

The dimension includes:

- Drug name
- Active ingredient/product information
- Route
- Dose form
- Dose-form category

---

## `Gold.vw_Dim_ReportPatient`

Grain:

```text
1 row per primaryid
```

This provides a report-level demographic profile.

It includes:

- Sex
- Age
- Age group
- Weight
- Weight group
- Demographic completeness score

The view intentionally treats this as a **report profile**, not proof of a unique real-world patient.

---

## `Gold.vw_Dim_Date`

Provides a reusable calendar dimension based on dates found in the dataset.

It contains:

- Date key
- Full date
- Year
- Quarter
- Quarter label
- Month number
- Month name
- Year-month
- Day
- Day-of-week number
- Day-of-week name

This supports time-based reporting in BI tools.

---

## `Gold.vw_Dim_Geography`

Provides normalized country values from:

- Occurrence country
- Reporter country

It also provides flags such as:

- US flag
- Unknown flag

The dimension supports role-playing geography analysis.

---

## `Gold.vw_Dim_Reporter`

Provides normalized reporter combinations based on:

```text
occp_cod
rept_cod
i_f_code
```

It also translates reporting codes into readable labels.

Examples include:

### Occupation

- Physician
- Pharmacist
- Consumer
- Lawyer
- Other Health Professional
- Unknown

### Report type

- Expedited
- Periodic
- Direct
- Other / Unmapped

### Case status

- Initial
- Follow-up
- Unknown

---

# 10. Why Gold Uses Views Instead of Tables

The project deliberately uses **views** for the Gold analytical layer.

The main reasons are:

1. **No duplicate physical dataset**
   - Gold does not create another copy of the Silver data.

2. **Always current**
   - Gold views read Silver whenever they are queried.

3. **Safer analytical access**
   - Analysts can work with predefined analytical views instead of directly manipulating raw or cleaned storage tables.

4. **Clear analytical grains**
   - Report-level and drug-level analysis are separated.

5. **BI-friendly**
   - Power BI, Tableau, Streamlit, Python, and SQL can query the Gold views directly.

6. **Reduced metric inflation**
   - Analysts can use the report fact for report counts and the drug fact for drug counts.

---

# 11. Performance Optimization

Because Gold objects are views, the project does not create regular nonclustered indexes directly on Gold.

Instead, indexes are created on:

```text
Silver.FAERS_Clean
```

The main indexes support:

### Report / drug grain

```text
IX_FAERS_Clean_PrimaryID_DrugSeq
```

Supports report-level partitioning and drug-level access.

### Event date

```text
IX_FAERS_Clean_EventDate
```

Supports date filtering and date-based analysis.

### Drug

```text
IX_FAERS_Clean_Drug
```

Supports drug grouping and filtering.

### Reporter

```text
IX_FAERS_Clean_Reporter
```

Supports reporter-code analysis.

### Geography

```text
IX_FAERS_Clean_Geography
```

Supports country-level analysis.

The project also includes SQL Server performance tests using:

```sql
SET STATISTICS IO ON;
SET STATISTICS TIME ON;
```

and recommends using the Actual Execution Plan in SSMS when evaluating index performance.

---

# 12. Analytical Insights

The project contains a dedicated Gold analytical-insights section.

The implemented analysis focuses on three main questions.

## Insight 1 — Who is reporting the adverse events?

The project analyzes adverse-event reports by reporter occupation.

It calculates:

- Occupation
- Event count
- Percentage of total reports

This makes it possible to understand which reporter groups contribute most to the reporting volume.

The analysis is based on the report-level fact and reporter dimension, avoiding unnecessary drug-row duplication.

---

## Insight 2 — Which drugs appear in highly followed-up cases?

The project identifies reports where:

```text
caseversion > 2
```

and analyzes the drugs associated with these follow-up cases.

The output includes:

- Drug name
- Follow-up drug rows
- Distinct cases
- Maximum case version

This helps identify drugs that appear frequently in cases with repeated follow-up activity.

---

## Insight 3 — Which drugs have a notable fatal-report burden?

The project performs drug-level fatality analysis for drugs with:

```text
more than 15 fatal reports
```

For each qualifying drug, it calculates:

- Total reports
- Fatal reports
- Non-fatal reports
- Fatal percentage
- Total cases
- Fatal cases
- Reported indications

The results are ordered primarily by fatal percentage and then fatal-report count.

### Important interpretation

These results describe **reported FAERS events**, not confirmed causal relationships between a drug and an adverse event.

A high fatal-report percentage does not by itself prove that the drug caused the reported deaths.

---

# 13. Additional Analysis Enabled by the Gold Model

Although the included insight queries focus on reporter occupation, follow-up activity, and fatality, the Gold model supports much broader analysis.

Examples include:

### Drug analysis

- Most frequently reported drugs
- Drugs by route
- Drugs by dose-form category
- Primary-suspect vs concomitant drugs
- Drugs associated with serious outcomes
- Drugs by indication category

### Patient/report analysis

- Reports by age group
- Reports by sex
- Reports by weight group
- Demographic completeness

### Outcome analysis

- Fatal reports
- Serious reports
- Hospitalization
- Life-threatening events
- Disability
- Other serious outcomes

### Geography

- Reports by occurrence country
- Reports by reporter country
- Country-level fatality patterns
- Country-level reporting volume

### Time

- Reports by year
- Reports by quarter
- Reports by month
- Event-date trends
- FDA reporting-date trends

### Reporting behavior

- Initial vs follow-up reports
- Report type
- Reporter occupation
- Case version frequency

---

# 14. How to Run the Project

## Requirements

The project was designed for:

- Microsoft SQL Server 2022
- SQL Server Express Edition is supported
- SQL Server Management Studio (SSMS)
- A FAERS CSV source file

---

## Step 1 — Prepare the CSV

Place the source CSV somewhere accessible to the SQL Server instance.

Example:

```text
D:\FAERS_DataWarehouse\Dataset\faers_sample.csv
```

The SQL Server process must be able to access this file path because `BULK INSERT` is executed by SQL Server.

---

## Step 2 — Open the SQL script

Open:

```text
SQLQuery1.sql
```

in SQL Server Management Studio.

The script contains the complete project implementation, including:

1. Database creation
2. Schema creation
3. Bronze DDL
4. Bronze loading
5. Bronze validation
6. Silver DDL
7. Silver loading
8. Silver validation
9. Gold analytical model
10. Gold analytical insights
11. Performance indexes
12. Performance tests
13. Gold validation / verification

---

## Step 3 — Create/reset the database

Run the database creation section first.

It creates:

```text
FAERS_DataWarehouse
```

with:

```text
Bronze
Silver
Gold
```

schemas.

### WARNING

The database creation section contains logic equivalent to:

```sql
DROP DATABASE FAERS_DataWarehouse
```

when the database already exists.

This permanently deletes the existing database.

Only run this section when you intentionally want a clean rebuild.

---

## Step 4 — Create Bronze tables

Run the Bronze DDL section.

This creates:

```text
Bronze.FAERS_Staging
Bronze.FAERS_Raw
```

---

## Step 5 — Load the CSV

Use:

```sql
EXEC Bronze.Load_Bronze
    @FilePath = 'D:\FAERS_DataWarehouse\Dataset\faers_sample.csv';
```

The procedure loads the file into staging and then into the raw Bronze table.

---

## Step 6 — Validate Bronze

Run the Bronze validation queries.

The key check is:

```text
Staging Rows
Raw Rows
Row Difference
```

Ideally:

```text
Row Difference = 0
```

You should also verify the ETL metadata columns are populated.

---

## Step 7 — Create the Silver table

Run the Silver DDL section.

This creates:

```text
Silver.FAERS_Clean
```

with the primary key:

```text
(primaryid, drug_seq)
```

---

## Step 8 — Run Silver ETL

Execute:

```sql
EXEC Silver.Load_Silver;
```

This transforms Bronze into the cleaned Silver layer.

---

## Step 9 — Validate Silver

Run the Silver validation section.

Check:

- Primary keys
- Duplicate grain
- NULLs
- Age ranges
- Weight ranges
- Date ranges
- Date conflicts
- Role distribution
- Age groups
- Sex distribution

---

## Step 10 — Create Gold views

Run the Gold analytical model section.

This creates:

### Fact views

```text
Gold.vw_Fact_AdverseEvents
Gold.vw_Fact_ReportDrugs
```

### Dimension views

```text
Gold.vw_Dim_Drug
Gold.vw_Dim_ReportPatient
Gold.vw_Dim_Date
Gold.vw_Dim_Geography
Gold.vw_Dim_Reporter
```

---

## Step 11 — Run analytical insights

Execute the Gold analytical-insights queries.

These produce the project's three main analytical outputs:

1. Reporter occupation analysis
2. Follow-up drug analysis
3. Drug fatality analysis

---

## Step 12 — Create performance indexes

Run the Gold performance optimization section.

The indexes are created on:

```text
Silver.FAERS_Clean
```

because the Gold layer is view-based.

---

## Step 13 — Connect a BI tool

The Gold views can be consumed by:

- Power BI
- Tableau
- Python
- Streamlit
- SQL queries

For BI tools, the preferred starting point is the Gold layer rather than Bronze.

---

# 15. Example Queries

## Total reports

```sql
SELECT COUNT(*) AS total_reports
FROM Gold.vw_Fact_AdverseEvents;
```

## Total reported drugs

```sql
SELECT COUNT(*) AS total_reported_drugs
FROM Gold.vw_Fact_ReportDrugs;
```

## Reports by outcome severity

```sql
SELECT
    outcome_severity,
    COUNT(*) AS report_count
FROM Gold.vw_Fact_AdverseEvents
GROUP BY outcome_severity
ORDER BY report_count DESC;
```

## Top drugs

```sql
SELECT TOP 20
    drugname,
    COUNT(*) AS drug_report_rows
FROM Gold.vw_Fact_ReportDrugs
GROUP BY drugname
ORDER BY drug_report_rows DESC;
```

## Reports by country

```sql
SELECT
    occr_country,
    COUNT(*) AS report_count
FROM Gold.vw_Fact_AdverseEvents
GROUP BY occr_country
ORDER BY report_count DESC;
```

## Fatal reports by drug

```sql
SELECT
    drugname,
    COUNT(DISTINCT primaryid) AS reports,
    SUM(CAST(is_fatal_flag AS INT)) AS fatal_reports
FROM Gold.vw_Fact_ReportDrugs
GROUP BY drugname
ORDER BY fatal_reports DESC;
```

---

# 16. Important Data Interpretation Rules

This project analyzes spontaneous adverse-event reports. Therefore, the results should be interpreted as **reported safety information**, not as proof of causality.

For example:

```text
High number of reports
        !=
Drug definitely caused the adverse event
```

Similarly:

```text
High fatality percentage
        !=
Drug is clinically proven to cause death
```

The results can be used for:

- Exploratory safety analysis
- Reporting-pattern analysis
- Data-quality analysis
- Drug-level comparison
- Geographic analysis
- Follow-up analysis
- BI dashboards

They should not be presented as causal epidemiological conclusions without additional statistical and clinical methodology.

---

# 17. Data Quality and Modeling Decisions

Several design decisions were made specifically to make the warehouse safer and more analytically reliable.

### Separate report and drug grains

A single report can contain multiple drugs.

Therefore:

```text
Report Fact
    1 row / primaryid

Drug Fact
    1 row / primaryid + drug_seq
```

This prevents analysts from accidentally multiplying report counts by the number of associated drugs.

### Preserve problematic rows

Date conflicts are flagged rather than silently deleted.

### Use `TRY_CAST`

Invalid source values do not cause the entire Silver transformation to fail.

### Keep source data

Bronze preserves the original ingestion layer.

### Use deterministic keys

The Drug Dimension uses SHA2-256 to create a repeatable `drug_key`.

### Keep Gold dynamic

Gold views read directly from Silver instead of maintaining another physical copy.

---

# 18. Project Structure

The SQL implementation is organized conceptually as follows:

```text
FDA FAERS Data Warehouse
│
├── Database
│   └── FAERS_DataWarehouse
│
├── Bronze
│   ├── FAERS_Staging
│   ├── FAERS_Raw
│   ├── Load_Bronze
│   └── Bronze Validation
│
├── Silver
│   ├── FAERS_Clean
│   ├── Load_Silver
│   └── Silver Validation
│
├── Gold
│   ├── Fact Views
│   │   ├── vw_Fact_AdverseEvents
│   │   └── vw_Fact_ReportDrugs
│   │
│   ├── Dimension Views
│   │   ├── vw_Dim_Drug
│   │   ├── vw_Dim_ReportPatient
│   │   ├── vw_Dim_Date
│   │   ├── vw_Dim_Geography
│   │   └── vw_Dim_Reporter
│   │
│   ├── Analytical Insights
│   └── Performance Optimization
│
└── BI / Analytics
    ├── Power BI
    ├── Tableau
    ├── Python
    └── Streamlit
```

---

# 19. Key Takeaways

This project demonstrates an end-to-end SQL data engineering and analytics workflow:

- Raw FAERS ingestion
- Staging architecture
- ETL metadata
- Data cleaning
- Data-type conversion
- Deduplication
- Data-quality validation
- Business-rule classification
- Outcome severity analysis
- Country normalization
- Indication categorization
- Star-schema modeling
- Report-level and drug-level fact design
- Analytical dimensions
- View-based Gold architecture
- SQL performance optimization
- Analytical insight generation
- BI-ready data modeling

The most important architectural principle is that **each layer has a clear responsibility**:

```text
Bronze = Preserve and ingest
Silver = Clean and standardize
Gold   = Model and analyze
```

---

## 20. Final Result

The final warehouse provides a controlled analytical path from:

```text
Raw FDA FAERS data
        ↓
Bronze ingestion
        ↓
Silver cleaning + data quality
        ↓
Gold analytical star schema
        ↓
Safety / reporting / drug analysis
        ↓
BI dashboards and analytical reporting
```

This makes the project suitable as a portfolio demonstration of SQL Server, ETL, data warehousing, dimensional modeling, data quality, performance optimization, and analytical SQL skills.
