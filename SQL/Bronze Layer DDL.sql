/*
=============================================================
Project: FDA FAERS Data Warehouse
Layer: Bronze
Script: Bronze DDL
Description:
    Creates the Bronze staging and raw tables.

Tables:
    1. Bronze.FAERS_Staging
       - Temporary landing table.
       - Contains the original 58 CSV columns.
       - No ETL metadata.

    2. Bronze.FAERS_Raw
       - Stores the ingested source data.
       - Contains the 58 source columns.
       - Includes ETL metadata:
           ingestion_id
           source_file
           ingestion_date

Important:
    Run this script only when creating or resetting
    the Bronze tables. Existing data will be dropped.
=============================================================
*/

USE FAERS_DataWarehouse;
GO

/*
=============================================================
1. Create Bronze Staging Table
=============================================================
Description:
    Creates a staging table matching the source CSV structure.
    All source columns use NVARCHAR to preserve original values
    and avoid conversion errors during ingestion.
=============================================================
*/

IF OBJECT_ID('Bronze.FAERS_Staging', 'U') IS NOT NULL
    DROP TABLE Bronze.FAERS_Staging;
GO

CREATE TABLE Bronze.FAERS_Staging
(
    primaryid NVARCHAR(50),
    drug_seq NVARCHAR(50),
    role_cod NVARCHAR(50),
    drugname NVARCHAR(500),
    prod_ai NVARCHAR(500),
    val_vbm NVARCHAR(50),
    route NVARCHAR(255),
    dose_vbm NVARCHAR(255),
    cum_dose_chr NVARCHAR(255),
    cum_dose_unit NVARCHAR(50),
    dechal NVARCHAR(50),
    rechal NVARCHAR(50),
    lot_num NVARCHAR(255),
    exp_dt NVARCHAR(20),
    nda_num NVARCHAR(50),
    dose_amt NVARCHAR(255),
    dose_unit NVARCHAR(50),
    dose_form NVARCHAR(255),
    dose_freq NVARCHAR(50),
    caseid NVARCHAR(50),
    caseversion NVARCHAR(50),
    i_f_code NVARCHAR(50),
    rept_cod NVARCHAR(50),
    auth_num NVARCHAR(255),
    mfr_num NVARCHAR(255),
    mfr_sndr NVARCHAR(255),
    lit_ref NVARCHAR(MAX),
    occp_cod NVARCHAR(50),
    reporter_country NVARCHAR(50),
    occr_country NVARCHAR(50),
    event_dt NVARCHAR(20),
    mfr_dt NVARCHAR(20),
    init_fda_dt NVARCHAR(20),
    fda_dt NVARCHAR(20),
    rept_dt NVARCHAR(20),
    age NVARCHAR(50),
    age_cod NVARCHAR(50),
    age_grp NVARCHAR(255),
    sex NVARCHAR(50),
    e_sub NVARCHAR(50),
    wt NVARCHAR(50),
    wt_cod NVARCHAR(50),
    side_effects NVARCHAR(MAX),
    outcomes NVARCHAR(MAX),
    indication NVARCHAR(500),
    caseid_ther NVARCHAR(50),
    start_dt NVARCHAR(20),
    end_dt NVARCHAR(20),
    dur NVARCHAR(50),
    dur_cod NVARCHAR(50),
    age_years NVARCHAR(50),
    weight_kg NVARCHAR(50),
    age_group NVARCHAR(255),
    therapy_duration_days NVARCHAR(50),
    event_date NVARCHAR(20),
    start_date NVARCHAR(20),
    end_date NVARCHAR(20),
    quarter NVARCHAR(50)
);
GO

/*
=============================================================
2. Create Bronze Raw Table
=============================================================
Description:
    Creates the main Bronze table.
    Preserves the original source data and adds ingestion
    metadata for tracking data loads.
=============================================================
*/

IF OBJECT_ID('Bronze.FAERS_Raw', 'U') IS NOT NULL
	DROP TABLE Bronze.FAERS_Raw;
GO

CREATE TABLE Bronze.FAERS_Raw
(
    primaryid NVARCHAR(50),
    drug_seq NVARCHAR(50),
    role_cod NVARCHAR(50),
    drugname NVARCHAR(500),
    prod_ai NVARCHAR(500),
    val_vbm NVARCHAR(50),
    route NVARCHAR(255),
    dose_vbm NVARCHAR(255),
    cum_dose_chr NVARCHAR(255),
    cum_dose_unit NVARCHAR(50),
    dechal NVARCHAR(50),
    rechal NVARCHAR(50),
    lot_num NVARCHAR(255),
    exp_dt NVARCHAR(20),
    nda_num NVARCHAR(50),
    dose_amt NVARCHAR(255),
    dose_unit NVARCHAR(50),
    dose_form NVARCHAR(255),
    dose_freq NVARCHAR(50),
    caseid NVARCHAR(50),
    caseversion NVARCHAR(50),
    i_f_code NVARCHAR(50),
    rept_cod NVARCHAR(50),
    auth_num NVARCHAR(255),
    mfr_num NVARCHAR(255),
    mfr_sndr NVARCHAR(255),
    lit_ref NVARCHAR(MAX),
    occp_cod NVARCHAR(50),
    reporter_country NVARCHAR(50),
    occr_country NVARCHAR(50),
    event_dt NVARCHAR(20),
    mfr_dt NVARCHAR(20),
    init_fda_dt NVARCHAR(20),
    fda_dt NVARCHAR(20),
    rept_dt NVARCHAR(20),
    age NVARCHAR(50),
    age_cod NVARCHAR(50),
    age_grp NVARCHAR(255),
    sex NVARCHAR(50),
    e_sub NVARCHAR(50),
    wt NVARCHAR(50),
    wt_cod NVARCHAR(50),
    side_effects NVARCHAR(MAX),
    outcomes NVARCHAR(MAX),
    indication NVARCHAR(500),
    caseid_ther NVARCHAR(50),
    start_dt NVARCHAR(20),
    end_dt NVARCHAR(20),
    dur NVARCHAR(50),
    dur_cod NVARCHAR(50),
    age_years NVARCHAR(50),
    weight_kg NVARCHAR(50),
    age_group NVARCHAR(255),
    therapy_duration_days NVARCHAR(50),
    event_date NVARCHAR(20),
    start_date NVARCHAR(20),
    end_date NVARCHAR(20),
    quarter NVARCHAR(50),

    -- ETL metadata
    ingestion_id BIGINT IDENTITY(1,1),
    source_file NVARCHAR(255),
    ingestion_date DATETIME2 DEFAULT GETDATE()
);
GO