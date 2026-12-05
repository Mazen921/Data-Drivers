/*
=============================================================
Project: FDA FAERS Data Warehouse
Layer: Gold
Script: Analytical Insights
Description:
    Provides analytical insights based on the Gold views.

    Insights included:
        1. Adverse events analyzed by reporter occupation,
           showing event counts and percentage of total reports.

        2. Follow-up reports analyzed by drug, focusing on cases
           with more than two case versions and showing the number
           of follow-up drug records, distinct cases, and maximum
           case version.

        3. Drug fatality analysis for drugs with more than 15 fatal
           reports, showing total reports, fatal reports, fatality
           percentage, affected cases, and reported indications.

    Purpose:
        Supports data analysis and business reporting by providing
        summarized safety, reporting, follow-up, and drug-level
        insights from the Gold analytical layer.
=============================================================
*/



-- Insight 1
SELECT
    r.occp_label AS occupation,
    COUNT(*) AS event_count,
    CAST(100.0 * COUNT(*) / SUM(COUNT(*)) OVER () AS DECIMAL(5, 2)) AS pct_of_total
FROM Gold.vw_Fact_AdverseEvents AS f
INNER JOIN Gold.vw_Dim_Reporter AS r
    ON f.reporter_key = r.reporter_key
WHERE r.occp_label IS NOT NULL
    AND LTRIM(RTRIM(r.occp_label)) <> ''
GROUP BY r.occp_label
ORDER BY event_count DESC;



-- Insight 2
SELECT
    COALESCE(NULLIF(LTRIM(RTRIM(d.drugname)), ''), NULLIF(LTRIM(RTRIM(rd.drugname)), ''), '[Unknown Drug]') AS drug_name,
    COUNT(*) AS followup_drug_rows,
    COUNT(DISTINCT ae.caseid) AS distinct_cases_in_followup,
    MAX(ae.caseversion) AS max_caseversion
FROM Gold.vw_Fact_ReportDrugs AS rd
INNER JOIN Gold.vw_Fact_AdverseEvents AS ae
    ON rd.primaryid = ae.primaryid
LEFT JOIN Gold.vw_Dim_Drug AS d
    ON rd.drug_key = d.drug_key
WHERE ae.caseversion > 2
GROUP BY COALESCE(NULLIF(LTRIM(RTRIM(d.drugname)), ''), NULLIF(LTRIM(RTRIM(rd.drugname)), ''), '[Unknown Drug]')
ORDER BY distinct_cases_in_followup DESC, followup_drug_rows DESC;



-- Insight 3
WITH DrugReportRows AS (
    SELECT 
        COALESCE(
            NULLIF(LTRIM(RTRIM(d.drugname)), ''),
            NULLIF(LTRIM(RTRIM(rd.drugname)), ''),
            '[Unknown Drug]'
        ) AS drug_name,
        NULLIF(LTRIM(RTRIM(rd.indication)), '') AS indication,
        ae.primaryid,
        ae.caseid,
        CAST(ISNULL(ae.is_fatal_flag, 0) AS INT) AS is_fatal
    FROM Gold.vw_Fact_ReportDrugs AS rd
    INNER JOIN Gold.vw_Fact_AdverseEvents AS ae
        ON rd.primaryid = ae.primaryid
    LEFT JOIN Gold.vw_Dim_Drug AS d
        ON rd.drug_key = d.drug_key
),
DrugReportCounts AS (
    SELECT 
        drug_name,
        primaryid,
        caseid,
        MAX(is_fatal) AS is_fatal
    FROM DrugReportRows
    GROUP BY drug_name, primaryid, caseid
),
DrugIndications AS (
    SELECT DISTINCT
        drug_name,
        indication
    FROM DrugReportRows
    WHERE indication IS NOT NULL
),
AggregatedIndications AS (
    SELECT 
        drug_name,
        STRING_AGG(CAST(indication AS NVARCHAR(MAX)), ' | ') WITHIN GROUP (ORDER BY indication ASC) AS indications
    FROM DrugIndications
    GROUP BY drug_name
)
SELECT 
    c.drug_name,
    c.total_reports,
    c.fatal_reports,
    c.non_fatal_reports,
    c.fatal_pct_of_drug_reports,
    c.total_cases,
    c.fatal_cases,
    i.indications
FROM (
    SELECT 
        drug_name,
        COUNT(DISTINCT primaryid) AS total_reports,
        SUM(is_fatal) AS fatal_reports,
        COUNT(DISTINCT primaryid) - SUM(is_fatal) AS non_fatal_reports,
        CAST(
            100.0 * SUM(is_fatal) / NULLIF(COUNT(DISTINCT primaryid), 0)
            AS DECIMAL(5, 2)
        ) AS fatal_pct_of_drug_reports,
        COUNT(DISTINCT caseid) AS total_cases,
        COUNT(DISTINCT CASE WHEN is_fatal = 1 THEN caseid END) AS fatal_cases
    FROM DrugReportCounts
    GROUP BY drug_name
    HAVING SUM(is_fatal) > 15
) AS c
LEFT JOIN AggregatedIndications AS i
    ON c.drug_name = i.drug_name
ORDER BY c.fatal_pct_of_drug_reports DESC, c.fatal_reports DESC, c.drug_name ASC;
