/*
=============================================================
Project: FDA FAERS Data Warehouse
Layer: Silver
Script: Silver DDL

Description:
    Creates Silver.FAERS_Clean, the cleaned version of
    Bronze.FAERS_Raw.

    Compared with Bronze:
        - Proper data types (BIGINT, INT, DECIMAL, DATE).
        - Redundant columns removed.
        - One row per (primaryid, drug_seq).
        - Data-quality flag column (dq_date_conflict).
        - dose_form_category added from dose_form.
        - outcome_severity added from outcomes.

Important:
    Run this script only when creating or resetting the
    Silver table. Existing data will be dropped.
=============================================================
*/

USE FAERS_DataWarehouse;
GO

IF OBJECT_ID('Silver.FAERS_Clean', 'U') IS NOT NULL
    DROP TABLE Silver.FAERS_Clean;
GO

CREATE TABLE Silver.FAERS_Clean
(
    -- Keys
    primaryid             BIGINT        NOT NULL,
    drug_seq              INT           NOT NULL,
    caseid                BIGINT,
    caseversion           INT,
    quarter               NVARCHAR(20),

    -- Drug
    role_cod              NVARCHAR(10),
    role_label            NVARCHAR(30),
    drugname              NVARCHAR(500),
    prod_ai               NVARCHAR(500),
    route                 NVARCHAR(255),
    dose_vbm              NVARCHAR(255),
    dose_amt              NVARCHAR(255),
    dose_unit             NVARCHAR(50),
    dose_form             NVARCHAR(255),
    dose_form_category    NVARCHAR(100),
    dose_freq             NVARCHAR(50),
    dechal                NVARCHAR(10),
    rechal                NVARCHAR(10),
    indication            NVARCHAR(500),

    -- Patient
    sex                   NVARCHAR(10),
    age_years             DECIMAL(6,2),
    age_group             NVARCHAR(255),
    weight_kg             DECIMAL(7,2),

    -- Report
    occp_cod              NVARCHAR(50),
    reporter_country      NVARCHAR(50),
    occr_country          NVARCHAR(50),
    i_f_code              NVARCHAR(50),
    rept_cod              NVARCHAR(50),

    -- Reaction / outcome
    side_effects          NVARCHAR(MAX),
    outcomes              NVARCHAR(MAX),
    outcome_severity      NVARCHAR(20),

    -- Dates and therapy
    event_date            DATE,
    start_date            DATE,
    end_date              DATE,
    init_fda_dt           DATE,
    fda_dt                DATE,
    therapy_duration_days INT,

    -- Data-quality flag
    dq_date_conflict      BIT           NOT NULL DEFAULT 0,

    -- ETL metadata
    ingestion_id          BIGINT,
    source_file           NVARCHAR(255),
    silver_load_date      DATETIME2     DEFAULT SYSDATETIME(),

    CONSTRAINT PK_Silver_FAERS_Clean PRIMARY KEY (primaryid, drug_seq)
);
GO