/*
=============================================================
Project: FDA FAERS Data Warehouse
Layer: Silver
Script: Silver Data Validation
Description:
    1. Row counts Bronze vs Silver.
    2. Duplicate keys and NULL key checks.
    3. NULL counts per column.
    4. Value ranges and categories.
    5. Sample of cleaned rows.
=============================================================
*/

USE FAERS_DataWarehouse;
GO

-- 1. Row counts (Difference between Bronze and Silver)
SELECT
    (SELECT COUNT(*) FROM Bronze.FAERS_Raw)   AS Bronze_Rows,
    (SELECT COUNT(*) FROM Silver.FAERS_Clean) AS Silver_Rows,
    (SELECT COUNT(*) FROM Bronze.FAERS_Raw) - (SELECT COUNT(*) FROM Silver.FAERS_Clean) AS Rows_Removed;


-- 2. Duplicate keys (expect 0)
SELECT COUNT(*) AS Duplicate_Keys
FROM (
    SELECT primaryid, drug_seq
    FROM Silver.FAERS_Clean
    GROUP BY primaryid, drug_seq
    HAVING COUNT(*) > 1) d;

-- Check NULL values in key columns (expect 0)
SELECT
    COALESCE(SUM(CASE WHEN primaryid IS NULL THEN 1 ELSE 0 END), 0) AS null_primaryid,
    COALESCE(SUM(CASE WHEN drug_seq IS NULL THEN 1 ELSE 0 END), 0) AS null_drug_seq
FROM Silver.FAERS_Clean;


-- 3. NULL counts
SELECT
    COALESCE(SUM(CASE WHEN sex IS NULL THEN 1 ELSE 0 END), 0)                   AS null_sex,
    COALESCE(SUM(CASE WHEN age_years IS NULL THEN 1 ELSE 0 END), 0)             AS null_age,
    COALESCE(SUM(CASE WHEN age_group IS NULL THEN 1 ELSE 0 END), 0)             AS null_age_group,
    COALESCE(SUM(CASE WHEN weight_kg IS NULL THEN 1 ELSE 0 END), 0)             AS null_weight,
    COALESCE(SUM(CASE WHEN drugname IS NULL THEN 1 ELSE 0 END), 0)              AS null_drugname,
    COALESCE(SUM(CASE WHEN event_date IS NULL THEN 1 ELSE 0 END), 0)            AS null_event_date,
    COALESCE(SUM(CASE WHEN start_date IS NULL THEN 1 ELSE 0 END), 0)            AS null_start_date,
    COALESCE(SUM(CASE WHEN end_date IS NULL THEN 1 ELSE 0 END), 0)              AS null_end_date,
    COALESCE(SUM(CASE WHEN therapy_duration_days IS NULL THEN 1 ELSE 0 END), 0) AS null_duration
FROM Silver.FAERS_Clean;


-- 4. Ranges and flags
SELECT
    MIN(age_years) AS min_age, MAX(age_years) AS max_age,
    MIN(weight_kg) AS min_weight, MAX(weight_kg) AS max_weight,
    MIN(event_date) AS min_event_date, MAX(event_date) AS max_event_date,
    SUM(CAST(dq_date_conflict AS INT)) AS date_conflict_rows
FROM Silver.FAERS_Clean;

SELECT role_cod, role_label, COUNT(*) AS n
FROM Silver.FAERS_Clean
GROUP BY role_cod, role_label
ORDER BY n DESC;

SELECT age_group, COUNT(*) AS n
FROM Silver.FAERS_Clean
GROUP BY age_group
ORDER BY n DESC;

SELECT sex, COUNT(*) AS n
FROM Silver.FAERS_Clean
GROUP BY sex
ORDER BY n DESC;

-- 5. Sample rows
SELECT TOP 10 *
FROM Silver.FAERS_Clean;
GO