/*
=============================================================
Project: FDA FAERS Data Warehouse
Layer: Gold
Script: 05 - Gold Performance Optimization

Description:
    Implements the physical index strategy used to support the
    View-Based Gold analytical model.

    IMPORTANT:
        Gold objects are standard Views and therefore do not receive
        regular nonclustered indexes directly.
        The indexes in this script are created on the physical
        Silver.FAERS_Clean table, which is the source queried by the
        Gold Fact and Dimension Views.

    Indexes created:
        1. IX_FAERS_Clean_PrimaryID_DrugSeq
           Supports report-level partitioning and drug-level grain.

        2. IX_FAERS_Clean_EventDate
           Supports date-based analytical filtering and the Date
           Dimension's event_date branch.

        3. IX_FAERS_Clean_Drug
           Supports drug-level grouping, filtering, and the Drug
           Dimension's distinct drug formulation logic.

        4. IX_FAERS_Clean_Reporter
           Supports the Reporter Dimension and reporter-code analysis.

        5. IX_FAERS_Clean_Geography
           Supports country-level analysis and the Geography Dimension.

    Design principle:
        Indexes are workload-driven and intentionally limited to the
        access patterns used by the Gold analytical model. Excessive
        indexing increases storage usage and write/update overhead.

    Re-runnable:
        The script drops only the indexes created by this script and
        recreates them from scratch, so it can be executed repeatedly.

    Compatible with:
        SQL Server 2022 Express Edition.
=============================================================
*/

USE FAERS_DataWarehouse;
GO

/*
=============================================================
Section 0: Validate Source Table
=============================================================
*/

IF OBJECT_ID(N'Silver.FAERS_Clean', N'U') IS NULL
BEGIN
    THROW 50001, 'Silver.FAERS_Clean does not exist. Performance indexes cannot be created.', 1;
END;
GO

/*
=============================================================
Section 1: Remove Existing Performance Indexes

Purpose:
    Make the script safely re-runnable.

IMPORTANT:
    Only indexes created by this script are dropped.
    Existing Primary Key, Unique, Clustered, or other indexes
    are not removed.
=============================================================
*/

IF EXISTS
(
    SELECT 1
    FROM sys.indexes
    WHERE object_id = OBJECT_ID(N'Silver.FAERS_Clean')
      AND name = N'IX_FAERS_Clean_PrimaryID_DrugSeq'
)
BEGIN
    DROP INDEX IX_FAERS_Clean_PrimaryID_DrugSeq
    ON Silver.FAERS_Clean;
END;
GO

IF EXISTS
(
    SELECT 1
    FROM sys.indexes
    WHERE object_id = OBJECT_ID(N'Silver.FAERS_Clean')
      AND name = N'IX_FAERS_Clean_EventDate'
)
BEGIN
    DROP INDEX IX_FAERS_Clean_EventDate
    ON Silver.FAERS_Clean;
END;
GO

IF EXISTS
(
    SELECT 1
    FROM sys.indexes
    WHERE object_id = OBJECT_ID(N'Silver.FAERS_Clean')
      AND name = N'IX_FAERS_Clean_Drug'
)
BEGIN
    DROP INDEX IX_FAERS_Clean_Drug
    ON Silver.FAERS_Clean;
END;
GO

IF EXISTS
(
    SELECT 1
    FROM sys.indexes
    WHERE object_id = OBJECT_ID(N'Silver.FAERS_Clean')
      AND name = N'IX_FAERS_Clean_Reporter'
)
BEGIN
    DROP INDEX IX_FAERS_Clean_Reporter
    ON Silver.FAERS_Clean;
END;
GO

IF EXISTS
(
    SELECT 1
    FROM sys.indexes
    WHERE object_id = OBJECT_ID(N'Silver.FAERS_Clean')
      AND name = N'IX_FAERS_Clean_Geography'
)
BEGIN
    DROP INDEX IX_FAERS_Clean_Geography
    ON Silver.FAERS_Clean;
END;
GO

/*
=============================================================
Section 2: Create Primary Report / Drug Grain Index

Purpose:
    Supports the two main Gold Fact View access patterns:

        Gold.vw_Fact_AdverseEvents
            PARTITION BY primaryid
            ORDER BY role_cod, drug_seq

        Gold.vw_Fact_ReportDrugs
            primaryid + drug_seq grain

    role_cod and report-level attributes are included so SQL Server
    can satisfy more of the Gold View workload directly from the index.
=============================================================
*/

CREATE NONCLUSTERED INDEX IX_FAERS_Clean_PrimaryID_DrugSeq
ON Silver.FAERS_Clean
(
    primaryid,
    drug_seq
)
INCLUDE
(
    role_cod,
    caseid,
    caseversion,
    event_date,
    fda_dt,
    init_fda_dt,
    dq_date_conflict
);
GO

/*
=============================================================
Section 3: Create Event Date Index

Purpose:
    Supports date-based analytical filtering and the event_date
    branch of Gold.vw_Dim_Date.

    The date is the leading key because date filtering is a common
    analytical workload for FAERS reporting and dashboard analysis.
=============================================================
*/

CREATE NONCLUSTERED INDEX IX_FAERS_Clean_EventDate
ON Silver.FAERS_Clean
(
    event_date
)
INCLUDE
(
    primaryid,
    fda_dt,
    init_fda_dt,
    start_date,
    end_date
);
GO

/*
=============================================================
Section 4: Create Drug Analysis Index

Purpose:
    Supports Gold.vw_Dim_Drug and drug-level analytical workloads.

    The key columns match the beginning of the normalized drug
    formulation used by the Gold Drug Dimension:

        drugname
        prod_ai

    Additional formulation attributes are included to reduce
    unnecessary lookups when the drug dimension is queried.
=============================================================
*/

CREATE NONCLUSTERED INDEX IX_FAERS_Clean_Drug
ON Silver.FAERS_Clean
(
    drugname,
    prod_ai
)
INCLUDE
(
    route,
    dose_form,
    dose_form_category,
    role_cod
);
GO

/*
=============================================================
Section 5: Create Reporter Analysis Index

Purpose:
    Supports Gold.vw_Dim_Reporter, whose grain is based on:

        occp_cod
        rept_cod
        i_f_code

    Also supports filtering and grouping by reporter attributes.
=============================================================
*/

CREATE NONCLUSTERED INDEX IX_FAERS_Clean_Reporter
ON Silver.FAERS_Clean
(
    occp_cod,
    rept_cod,
    i_f_code
);
GO

/*
=============================================================
Section 6: Create Geography Analysis Index

Purpose:
    Supports Gold.vw_Dim_Geography and country-level analysis.

    Both country columns are included because the Gold model exposes
    occurrence country and reporter country as role-playing geography
    attributes.
=============================================================
*/

CREATE NONCLUSTERED INDEX IX_FAERS_Clean_Geography
ON Silver.FAERS_Clean
(
    occr_country,
    reporter_country
);
GO

/*
=============================================================
Section 7: Index Inventory

Purpose:
    Confirm the indexes created for the Gold workload exist and
    inspect their physical type/status.
=============================================================
*/

SELECT
    i.name AS index_name,
    i.type_desc AS index_type,
    i.is_unique,
    i.is_primary_key,
    i.is_disabled,
    i.fill_factor
FROM sys.indexes AS i
WHERE i.object_id = OBJECT_ID(N'Silver.FAERS_Clean')
ORDER BY
    i.index_id;
GO

/*
=============================================================
Section 8: Index Column Definition

Purpose:
    Show the key and included columns for the performance indexes.
    This provides a transparent audit of the physical design.
=============================================================
*/

SELECT
    i.name AS index_name,
    ic.index_column_id,
    ic.key_ordinal,
    ic.is_included_column,
    c.name AS column_name
FROM sys.indexes AS i
INNER JOIN sys.index_columns AS ic
    ON i.object_id = ic.object_id
   AND i.index_id = ic.index_id
INNER JOIN sys.columns AS c
    ON ic.object_id = c.object_id
   AND ic.column_id = c.column_id
WHERE i.object_id = OBJECT_ID(N'Silver.FAERS_Clean')
  AND i.name IN
  (
      N'IX_FAERS_Clean_PrimaryID_DrugSeq',
      N'IX_FAERS_Clean_EventDate',
      N'IX_FAERS_Clean_Drug',
      N'IX_FAERS_Clean_Reporter',
      N'IX_FAERS_Clean_Geography'
  )
ORDER BY
    i.name,
    ic.key_ordinal,
    ic.index_column_id;
GO

/*
=============================================================
Section 9: Performance Test - Report / Drug Grain

Purpose:
    Provides a repeatable workload for checking logical reads,
    CPU time, and elapsed time using SQL Server statistics.

IMPORTANT:
    In SQL Server Management Studio, also enable:
        Query -> Include Actual Execution Plan

    Then compare the execution plan and STATISTICS IO/TIME output
    before and after index creation when evaluating performance.
=============================================================
*/

SET STATISTICS IO ON;
SET STATISTICS TIME ON;

SELECT
    s.primaryid,
    COUNT(*) AS reported_drug_count,
    SUM(CASE WHEN s.role_cod = 'PS' THEN 1 ELSE 0 END) AS primary_suspect_drug_count
FROM Silver.FAERS_Clean AS s
WHERE s.primaryid IS NOT NULL
GROUP BY
    s.primaryid;

SET STATISTICS IO OFF;
SET STATISTICS TIME OFF;
GO

/*
=============================================================
Section 10: Performance Test - Date Analysis

Purpose:
    Representative analytical workload using the event_date index.
=============================================================
*/

SET STATISTICS IO ON;
SET STATISTICS TIME ON;

SELECT
    YEAR(event_date) AS event_year,
    COUNT(DISTINCT primaryid) AS report_count
FROM Silver.FAERS_Clean
WHERE event_date >= '2020-01-01'
  AND event_date <  '2027-01-01'
GROUP BY
    YEAR(event_date)
ORDER BY
    event_year;

SET STATISTICS IO OFF;
SET STATISTICS TIME OFF;
GO

/*
=============================================================
Section 11: Index Usage Monitoring

Purpose:
    Shows how often SQL Server has used the created indexes since
    the database engine statistics were last reset.

    Important:
        DMV counters are cumulative for the current SQL Server
        instance/database context and may reset after restart or
        other lifecycle events. Zero usage does not automatically
        mean an index is bad; it may simply not have been exercised
        yet.
=============================================================
*/

SELECT
    i.name AS index_name,
    i.type_desc AS index_type,
    COALESCE(s.user_seeks, 0)   AS user_seeks,
    COALESCE(s.user_scans, 0)   AS user_scans,
    COALESCE(s.user_lookups, 0) AS user_lookups,
    COALESCE(s.user_updates, 0) AS user_updates,
    s.last_user_seek,
    s.last_user_scan,
    s.last_user_lookup
FROM sys.indexes AS i
LEFT JOIN sys.dm_db_index_usage_stats AS s
    ON i.object_id = s.object_id
   AND i.index_id = s.index_id
   AND s.database_id = DB_ID()
WHERE i.object_id = OBJECT_ID(N'Silver.FAERS_Clean')
  AND i.name IN
  (
      N'IX_FAERS_Clean_PrimaryID_DrugSeq',
      N'IX_FAERS_Clean_EventDate',
      N'IX_FAERS_Clean_Drug',
      N'IX_FAERS_Clean_Reporter',
      N'IX_FAERS_Clean_Geography'
  )
ORDER BY
    COALESCE(s.user_seeks, 0) DESC,
    COALESCE(s.user_scans, 0) DESC;
GO
