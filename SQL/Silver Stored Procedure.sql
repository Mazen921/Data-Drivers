/*
=============================================================
Project: FDA FAERS Data Warehouse
Layer: Silver
Script: Silver Stored Procedure
Procedure: Silver.Load_Silver

Description:
    Cleans Bronze.FAERS_Raw and loads Silver.FAERS_Clean.

    Cleaning rules:
        1. Trim text; turn '' and 'nan' into NULL.
        2. Convert text to BIGINT / INT / DECIMAL / DATE.
        3. age_years outside 0-120        -> NULL
           weight_kg outside 0.4-400      -> NULL
           (change the numbers below if you disagree)
        4. sex kept only if F or M.
        5. role_label added from role_cod.
        6. Duplicates removed: one row per (primaryid, drug_seq),
           keeping the earliest ingestion_id.
        7. dq_date_conflict = 1 when start_date > end_date
           (rows are kept, only flagged).

    No parameters. Run with:  EXEC Silver.Load_Silver;
=============================================================
*/

USE FAERS_DataWarehouse;
GO

CREATE OR ALTER PROCEDURE Silver.Load_Silver
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE
        @StartTime  DATETIME2 = SYSDATETIME(),
        @RowsBronze BIGINT,
        @RowsSilver BIGINT;

    BEGIN TRY

        SELECT @RowsBronze = COUNT_BIG(*) FROM Bronze.FAERS_Raw;

        PRINT '===================================================';
        PRINT 'Loading Silver Layer';
        PRINT '===================================================';

        BEGIN TRANSACTION;

        PRINT '>> Truncating Table: Silver.FAERS_Clean';
        TRUNCATE TABLE Silver.FAERS_Clean;

        PRINT '>> Inserting Data Into: Silver.FAERS_Clean';

        ;WITH cleaned AS
        (
            SELECT
                TRY_CAST(primaryid AS BIGINT)   AS primaryid,
                TRY_CAST(drug_seq AS INT)       AS drug_seq,
                TRY_CAST(caseid AS BIGINT)      AS caseid,
                TRY_CAST(caseversion AS INT)    AS caseversion,
                NULLIF(NULLIF(LTRIM(RTRIM(quarter)), ''), 'nan') AS quarter,

                UPPER(NULLIF(NULLIF(LTRIM(RTRIM(role_cod)), ''), 'nan'))  AS role_cod,
                UPPER(NULLIF(NULLIF(LTRIM(RTRIM(drugname)), ''), 'nan'))  AS drugname,
                UPPER(NULLIF(NULLIF(LTRIM(RTRIM(prod_ai)), ''), 'nan'))   AS prod_ai,
                UPPER(NULLIF(NULLIF(LTRIM(RTRIM(route)), ''), 'nan'))     AS route,
                NULLIF(NULLIF(LTRIM(RTRIM(dose_vbm)), ''), 'nan')         AS dose_vbm,
                NULLIF(NULLIF(LTRIM(RTRIM(dose_amt)), ''), 'nan')         AS dose_amt,
                NULLIF(NULLIF(LTRIM(RTRIM(dose_unit)), ''), 'nan')        AS dose_unit,
                NULLIF(NULLIF(LTRIM(RTRIM(dose_form)), ''), 'nan')        AS dose_form,
                NULLIF(NULLIF(LTRIM(RTRIM(dose_freq)), ''), 'nan')        AS dose_freq,
                UPPER(NULLIF(NULLIF(LTRIM(RTRIM(dechal)), ''), 'nan'))    AS dechal,
                UPPER(NULLIF(NULLIF(LTRIM(RTRIM(rechal)), ''), 'nan'))    AS rechal,
                NULLIF(NULLIF(LTRIM(RTRIM(indication)), ''), 'nan')       AS indication,

                CASE WHEN UPPER(LTRIM(RTRIM(sex))) IN ('F', 'M')
                     THEN UPPER(LTRIM(RTRIM(sex))) END                    AS sex,
                CASE WHEN TRY_CAST(age_years AS DECIMAL(10,2)) BETWEEN 0 AND 120
                     THEN TRY_CAST(age_years AS DECIMAL(6,2)) END         AS age_years,
                NULLIF(NULLIF(LTRIM(RTRIM(age_group)), ''), 'nan')        AS age_group,
                CASE WHEN TRY_CAST(weight_kg AS DECIMAL(10,2)) BETWEEN 0.4 AND 400
                     THEN TRY_CAST(weight_kg AS DECIMAL(7,2)) END         AS weight_kg,

                NULLIF(NULLIF(LTRIM(RTRIM(occp_cod)), ''), 'nan')         AS occp_cod,
                NULLIF(NULLIF(LTRIM(RTRIM(reporter_country)), ''), 'nan') AS reporter_country,
                NULLIF(NULLIF(LTRIM(RTRIM(occr_country)), ''), 'nan')     AS occr_country,
                NULLIF(NULLIF(LTRIM(RTRIM(i_f_code)), ''), 'nan')         AS i_f_code,
                NULLIF(NULLIF(LTRIM(RTRIM(rept_cod)), ''), 'nan')         AS rept_cod,

                NULLIF(NULLIF(LTRIM(RTRIM(side_effects)), ''), 'nan')     AS side_effects,
                NULLIF(NULLIF(LTRIM(RTRIM(outcomes)), ''), 'nan')         AS outcomes,

                TRY_CONVERT(DATE, event_date, 23)   AS event_date,
                TRY_CONVERT(DATE, start_date, 23)   AS start_date,
                TRY_CONVERT(DATE, end_date, 23)     AS end_date,
                TRY_CONVERT(DATE, init_fda_dt, 112) AS init_fda_dt,
                TRY_CONVERT(DATE, fda_dt, 112)      AS fda_dt,
                CAST(TRY_CAST(therapy_duration_days AS FLOAT) AS INT) AS therapy_duration_days,

                ingestion_id,
                source_file,

                ROW_NUMBER() OVER (
                    PARTITION BY TRY_CAST(primaryid AS BIGINT), TRY_CAST(drug_seq AS INT)
                    ORDER BY ingestion_id
                ) AS rn
            FROM Bronze.FAERS_Raw
            WHERE TRY_CAST(primaryid AS BIGINT) IS NOT NULL
              AND TRY_CAST(drug_seq AS INT) IS NOT NULL
        )
        INSERT INTO Silver.FAERS_Clean
        (
            primaryid, drug_seq, caseid, caseversion, quarter,
            role_cod, role_label, drugname, prod_ai, route,
            dose_vbm, dose_amt, dose_unit, dose_form, dose_freq,
            dechal, rechal, indication,
            sex, age_years, age_group, weight_kg,
            occp_cod, reporter_country, occr_country, i_f_code, rept_cod,
            side_effects, outcomes,
            event_date, start_date, end_date, init_fda_dt, fda_dt,
            therapy_duration_days,
            dq_date_conflict,
            ingestion_id, source_file
        )
        SELECT
            primaryid, drug_seq, caseid, caseversion, quarter,
            role_cod,
            CASE role_cod
                WHEN 'PS' THEN 'Primary Suspect'
                WHEN 'SS' THEN 'Secondary Suspect'
                WHEN 'C'  THEN 'Concomitant'
                WHEN 'I'  THEN 'Interacting'
                ELSE 'Unknown'
            END,
            drugname, prod_ai, route,
            dose_vbm, dose_amt, dose_unit, dose_form, dose_freq,
            dechal, rechal, indication,
            sex, age_years, age_group, weight_kg,
            occp_cod, reporter_country, occr_country, i_f_code, rept_cod,
            side_effects, outcomes,
            event_date, start_date, end_date, init_fda_dt, fda_dt,
            therapy_duration_days,
            CASE WHEN start_date > end_date THEN 1 ELSE 0 END,
            ingestion_id, source_file
        FROM cleaned
        WHERE rn = 1;

        SET @RowsSilver = @@ROWCOUNT;

        COMMIT TRANSACTION;

        PRINT '===================================================';
        PRINT 'Silver Layer Loading Completed Successfully';
        PRINT '===================================================';
        PRINT 'Bronze Rows:        ' + CAST(@RowsBronze AS NVARCHAR(20));
        PRINT 'Silver Rows:        ' + CAST(@RowsSilver AS NVARCHAR(20));
        PRINT 'Rows Removed:       ' + CAST(@RowsBronze - @RowsSilver AS NVARCHAR(20));
        PRINT 'Total Duration:     ' + CAST(DATEDIFF(SECOND, @StartTime, SYSDATETIME()) AS NVARCHAR(20)) + ' seconds';
        PRINT '===================================================';

    END TRY
    BEGIN CATCH

        IF XACT_STATE() != 0
            ROLLBACK TRANSACTION;

        PRINT '===================================================';
        PRINT 'ERROR OCCURRED DURING SILVER LOADING';
        PRINT '===================================================';
        PRINT 'Error Message: ' + ERROR_MESSAGE();
        PRINT 'Error Number: ' + CAST(ERROR_NUMBER() AS NVARCHAR(20));
        PRINT 'Error State: ' + CAST(ERROR_STATE() AS NVARCHAR(20));
        PRINT '===================================================';

        THROW;

    END CATCH
END;
GO
