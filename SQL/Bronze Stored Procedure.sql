/*
=============================================================
Project: FDA FAERS Data Warehouse
Layer: Bronze
Script: Bronze Stored Procedures
Procedure: Bronze.Load_Bronze

Description:
    Loads FAERS source CSV into the Bronze Layer.

    Process:
        1. Load CSV into Bronze.FAERS_Staging.
        2. Transfer Staging data into Bronze.FAERS_Raw.
        3. Populate ingestion metadata.
        4. Track execution time and row counts.

    Parameter:
        @FilePath - Full path of the source CSV file.
=============================================================
*/

USE FAERS_DataWarehouse;
GO

CREATE OR ALTER PROCEDURE Bronze.Load_Bronze
    @FilePath NVARCHAR(4000)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE
        @StartTime DATETIME2,
        @EndTime DATETIME2,
        @BatchStartTime DATETIME2,
        @BatchEndTime DATETIME2,
        @RowsStaged BIGINT,
        @RowsLoaded BIGINT,
        @SourceFile NVARCHAR(255),
        @SQL NVARCHAR(MAX);

    BEGIN TRY

        SET @BatchStartTime = SYSDATETIME();

        -- Validate input parameter
        IF NULLIF(LTRIM(RTRIM(@FilePath)), '') IS NULL
            THROW 50001, 'File path cannot be empty.', 1;

        -- Extract source filename from file path
        SET @SourceFile = RIGHT(@FilePath,CHARINDEX('\', REVERSE(@FilePath) + '\') - 1);

        PRINT '===================================================';
        PRINT 'Loading Bronze Layer';
        PRINT '===================================================';

        PRINT 'Source File: ' + @SourceFile;

        BEGIN TRANSACTION;

        /*
        =====================================================
        Step 1: Load Source CSV into Staging
        =====================================================
        */

        PRINT '---------------------------------------------------';
        PRINT 'Loading FAERS Staging Table';
        PRINT '---------------------------------------------------';

        SET @StartTime = SYSDATETIME();

        PRINT '>> Truncating Table: Bronze.FAERS_Staging';

        TRUNCATE TABLE Bronze.FAERS_Staging;

        PRINT '>> Inserting Data Into: Bronze.FAERS_Staging';

        -- Dynamic SQL for BULK INSERT
        SET @SQL = N'
            BULK INSERT Bronze.FAERS_Staging
            FROM ''' + REPLACE(@FilePath, '''', '''''') + N'''
            WITH (
                FORMAT = ''CSV'',
                FIRSTROW = 2,
                FIELDQUOTE = ''"'',
                FIELDTERMINATOR = '','',
                ROWTERMINATOR = ''0x0a'',
                TABLOCK
            );';

        EXEC sys.sp_executesql @SQL;

        -- Capture staging row count
        SELECT @RowsStaged = COUNT_BIG(*)
        FROM Bronze.FAERS_Staging;

        SET @EndTime = SYSDATETIME();

        PRINT '>> Rows Loaded Into Staging: ' + CAST(@RowsStaged AS NVARCHAR(20));

        PRINT '>> Staging Load Duration: ' + CAST(DATEDIFF(SECOND, @StartTime, @EndTime) AS NVARCHAR(20)) + ' seconds';

        PRINT '>> --------------------------------';

        /*
        =====================================================
        Step 2: Load Staging Data into Raw
        =====================================================
        */

        PRINT '---------------------------------------------------';
        PRINT 'Loading FAERS Raw Table';
        PRINT '---------------------------------------------------';

        SET @StartTime = SYSDATETIME();

        PRINT '>> Truncating Table: Bronze.FAERS_Raw';

        TRUNCATE TABLE Bronze.FAERS_Raw;

        PRINT '>> Inserting Data Into: Bronze.FAERS_Raw';

        INSERT INTO Bronze.FAERS_Raw
        (
            primaryid,
            drug_seq,
            role_cod,
            drugname,
            prod_ai,
            val_vbm,
            route,
            dose_vbm,
            cum_dose_chr,
            cum_dose_unit,
            dechal,
            rechal,
            lot_num,
            exp_dt,
            nda_num,
            dose_amt,
            dose_unit,
            dose_form,
            dose_freq,
            caseid,
            caseversion,
            i_f_code,
            rept_cod,
            auth_num,
            mfr_num,
            mfr_sndr,
            lit_ref,
            occp_cod,
            reporter_country,
            occr_country,
            event_dt,
            mfr_dt,
            init_fda_dt,
            fda_dt,
            rept_dt,
            age,
            age_cod,
            age_grp,
            sex,
            e_sub,
            wt,
            wt_cod,
            side_effects,
            outcomes,
            indication,
            caseid_ther,
            start_dt,
            end_dt,
            dur,
            dur_cod,
            age_years,
            weight_kg,
            age_group,
            therapy_duration_days,
            event_date,
            start_date,
            end_date,
            quarter,
            source_file
        )
        SELECT
            primaryid,
            drug_seq,
            role_cod,
            drugname,
            prod_ai,
            val_vbm,
            route,
            dose_vbm,
            cum_dose_chr,
            cum_dose_unit,
            dechal,
            rechal,
            lot_num,
            exp_dt,
            nda_num,
            dose_amt,
            dose_unit,
            dose_form,
            dose_freq,
            caseid,
            caseversion,
            i_f_code,
            rept_cod,
            auth_num,
            mfr_num,
            mfr_sndr,
            lit_ref,
            occp_cod,
            reporter_country,
            occr_country,
            event_dt,
            mfr_dt,
            init_fda_dt,
            fda_dt,
            rept_dt,
            age,
            age_cod,
            age_grp,
            sex,
            e_sub,
            wt,
            wt_cod,
            side_effects,
            outcomes,
            indication,
            caseid_ther,
            start_dt,
            end_dt,
            dur,
            dur_cod,
            age_years,
            weight_kg,
            age_group,
            therapy_duration_days,
            event_date,
            start_date,
            end_date,
            quarter,
            @SourceFile
        FROM Bronze.FAERS_Staging;

        SET @RowsLoaded = @@ROWCOUNT;

        SET @EndTime = SYSDATETIME();

        PRINT '>> Rows Loaded Into Raw: ' + CAST(@RowsLoaded AS NVARCHAR(20));

        PRINT '>> Raw Load Duration: ' + CAST(DATEDIFF(SECOND, @StartTime, @EndTime) AS NVARCHAR(20)) + ' seconds';

        PRINT '>> --------------------------------';

        /*
        =====================================================
        Step 3: Commit Transaction
        =====================================================
        */

        COMMIT TRANSACTION;

        SET @BatchEndTime = SYSDATETIME();

        PRINT '===================================================';
        PRINT 'Bronze Layer Loading Completed Successfully';
        PRINT '===================================================';

        PRINT 'Source File: ' + @SourceFile;

        PRINT 'Staging Rows: ' + CAST(@RowsStaged AS NVARCHAR(20));

        PRINT 'Raw Rows: ' + CAST(@RowsLoaded AS NVARCHAR(20));

        PRINT 'Total Load Duration: ' + CAST(DATEDIFF(SECOND, @BatchStartTime, @BatchEndTime) AS NVARCHAR(20)) + ' seconds';

        PRINT '===================================================';

    END TRY

    BEGIN CATCH

        IF XACT_STATE() != 0
            ROLLBACK TRANSACTION;

        PRINT '===================================================';
        PRINT 'ERROR OCCURRED DURING BRONZE LOADING';
        PRINT '===================================================';

        PRINT 'Error Message: ' + ERROR_MESSAGE();

        PRINT 'Error Number: ' + CAST(ERROR_NUMBER() AS NVARCHAR(20));

        PRINT 'Error State: ' + CAST(ERROR_STATE() AS NVARCHAR(20));

        PRINT '===================================================';

        THROW;

    END CATCH

END;
GO