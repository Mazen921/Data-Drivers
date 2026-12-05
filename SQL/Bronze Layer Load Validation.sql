/*
=============================================================
Project: FDA FAERS Data Warehouse
Layer: Bronze
Script: Bronze Data Validation
Description:
    Validates the Bronze ingestion process by checking:
        1. Total records in staging and raw tables.
        2. Difference between source and loaded records.
        3. ETL metadata completeness.
        4. Sample of ingested records.
=============================================================
*/

USE FAERS_DataWarehouse;
GO

-- =============================================
-- 1. Compare row counts
-- =============================================

SELECT
    (SELECT COUNT(*) FROM Bronze.FAERS_Staging)
        AS Staging_Rows,

    (SELECT COUNT(*) FROM Bronze.FAERS_Raw)
        AS Raw_Rows,

    (SELECT COUNT(*) FROM Bronze.FAERS_Staging)
    -
    (SELECT COUNT(*) FROM Bronze.FAERS_Raw)
        AS Row_Difference;


-- =============================================
-- 2. Check ETL metadata
-- =============================================

SELECT
    COUNT(*) AS Total_Rows,
    COUNT(ingestion_id) AS Ingestion_ID_Count,
    COUNT(source_file) AS Source_File_Count,
    COUNT(ingestion_date) AS Ingestion_Date_Count
FROM Bronze.FAERS_Raw;


-- =============================================
-- 3. Check ingestion metadata values
-- =============================================

SELECT
    source_file,
    MIN(ingestion_date) AS First_Ingestion,
    MAX(ingestion_date) AS Last_Ingestion,
    COUNT(*) AS Total_Rows
FROM Bronze.FAERS_Raw
GROUP BY source_file;


-- =============================================
-- 4. Inspect sample records
-- =============================================

SELECT TOP 10 *
FROM Bronze.FAERS_Raw;
GO
