/*
=============================================================
Project: FDA FAERS Data Warehouse
Layer: Gold
Script: 01 - Gold Analytical Model (Logical Fact & Dimension Views)

Description:
    Implements a View-Based Star Schema over Silver.FAERS_Clean
    using standard SQL Server Views (CREATE OR ALTER VIEW).
    Separates report-level and drug-level grains into two logical
    Fact Views and five logical Dimension Views.

    Objects created:
        Logical Fact Views:
            1. Gold.vw_Fact_AdverseEvents
               Grain: 1 row per non-NULL primaryid.
            2. Gold.vw_Fact_ReportDrugs
               Grain: 1 row per valid (primaryid, drug_seq).

        Logical Dimension Views:
            3. Gold.vw_Dim_Drug
               Grain: 1 row per normalized drug formulation.
            4. Gold.vw_Dim_ReportPatient
               Grain: 1 row per primaryid (report-level profile).
            5. Gold.vw_Dim_Date
               Grain: 1 row per distinct calendar date.
            6. Gold.vw_Dim_Geography
               Grain: 1 row per normalized country value.
            7. Gold.vw_Dim_Reporter
               Grain: 1 row per normalized reporter-code combination.

Purpose:
    Provide a clean analytical interface directly on top of
    Silver.FAERS_Clean for SQL, Power BI, Streamlit, and Python.
    Keep report-level and drug-level measures separate to prevent
    accidental report-count inflation.

IMPORTANT:
    - Requires Silver.FAERS_Clean and the referenced columns to exist.
    - Compatible with SQL Server 2022 Express Edition.
    - Uses standard Views only; no physical Gold tables or Gold load
      procedure are required for this View-Based design.
    - Standard Views read current Silver data whenever queried;
      they do not store or refresh a separate copy of the data.
    - primaryid is a FAERS report identifier, NOT a unique patient ID.
    - Fact views exclude rows with missing grain keys:
          Report Fact: primaryid IS NOT NULL.
          Drug Fact:   primaryid IS NOT NULL AND drug_seq IS NOT NULL.
      These exclusions are surfaced in the verification queries.
    - Seriousness and fatality flags are derived from FAERS outcome
      codes in outcomes, not from the derived outcome_severity label.
    - Country values are preserved as supplied by Silver after trim
      and uppercase normalization; no country-name lookup is assumed.
=============================================================
*/

USE FAERS_DataWarehouse;
GO

/*
=============================================================
Section 0: Ensure Gold Schema Exists
=============================================================
*/

IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'Gold')
BEGIN
    EXEC(N'CREATE SCHEMA Gold;');
END;
GO


/*
=============================================================
Section 1: Logical Fact Views
=============================================================
*/


/*
-------------------------------------------------------------
1.1 Gold.vw_Fact_AdverseEvents
    Grain: One row per non-NULL primaryid.

    Logic:
        - Reduces the drug-level Silver rows to one report row.
        - Selects a representative row, prioritizing Primary Suspect
          (PS), then SS, I, C, then the lowest drug_seq.
        - Aggregates drug counts and date-conflict flags across all
          drug rows belonging to the same primaryid.
        - Derives fatal and serious flags from FAERS outcome codes:
              DE = Death
              LT = Life-Threatening
              HO = Hospitalization
              DS = Disability
              CA = Congenital Anomaly
              RI = Required Intervention
              OT = Other Serious
        - Outcome flags are aggregated across all rows for a report
          so inconsistent repeated outcome strings do not undercount.
        - Normalizes country and reporter natural keys consistently
          with their corresponding Dimension Views.
-------------------------------------------------------------
*/

CREATE OR ALTER VIEW Gold.vw_Fact_AdverseEvents
AS

WITH normalized_source AS
(
    SELECT
        s.*,

        ';' +
        REPLACE(
            REPLACE(
                UPPER(COALESCE(s.outcomes, '')),
                ' ',
                ''
            ),
            ',',
            ';'
        ) + ';' AS normalized_outcomes,

        COALESCE(
            NULLIF(UPPER(LTRIM(RTRIM(s.occr_country))), ''),
            'UNKNOWN'
        ) AS occr_country_key,

        COALESCE(
            NULLIF(UPPER(LTRIM(RTRIM(s.reporter_country))), ''),
            'UNKNOWN'
        ) AS reporter_country_key,

        COALESCE(
            NULLIF(UPPER(LTRIM(RTRIM(s.occp_cod))), ''),
            'UNKNOWN'
        ) AS occp_cod_key,

        COALESCE(
            NULLIF(UPPER(LTRIM(RTRIM(s.rept_cod))), ''),
            'UNKNOWN'
        ) AS rept_cod_key,

        COALESCE(
            NULLIF(UPPER(LTRIM(RTRIM(s.i_f_code))), ''),
            'UNKNOWN'
        ) AS i_f_code_key

    FROM Silver.FAERS_Clean AS s

    WHERE s.primaryid IS NOT NULL
),

report_level AS
(
    SELECT
        s.primaryid,
        s.caseid,
        s.caseversion,
        s.quarter,

        -- Report dates and YYYYMMDD keys for role-playing date joins.
        s.event_date,
        s.fda_dt,
        s.init_fda_dt,

        CAST(
            CONVERT(CHAR(8), s.event_date, 112)
            AS INT
        ) AS event_date_key,

        CAST(
            CONVERT(CHAR(8), s.fda_dt, 112)
            AS INT
        ) AS fda_date_key,

        CAST(
            CONVERT(CHAR(8), s.init_fda_dt, 112)
            AS INT
        ) AS init_fda_date_key,

        -- Normalized natural keys for Geography and Reporter dimensions.
        s.occr_country_key AS occr_country,
        s.reporter_country_key AS reporter_country,

        CONCAT(
            LEN(s.occp_cod_key), ':', s.occp_cod_key, '|',
            LEN(s.rept_cod_key), ':', s.rept_cod_key, '|',
            LEN(s.i_f_code_key), ':', s.i_f_code_key
        ) AS reporter_key,

        -- Original report outcome fields retained for detailed analysis.
        s.outcomes,
        s.side_effects,

        COALESCE(
            UPPER(LTRIM(RTRIM(s.outcome_severity))),
            'unknown'
        ) AS outcome_severity,

        -- Report-level outcome flags; aggregate across all drug rows.
        CAST(
            MAX(
                CASE
                    WHEN s.normalized_outcomes LIKE '%;DE;%'
                    THEN 1
                    ELSE 0
                END
            ) OVER (PARTITION BY s.primaryid)
            AS BIT
        ) AS is_fatal_flag,

        CAST(
            MAX(
                CASE
                    WHEN s.normalized_outcomes LIKE '%;DE;%'
                      OR s.normalized_outcomes LIKE '%;LT;%'
                      OR s.normalized_outcomes LIKE '%;HO;%'
                      OR s.normalized_outcomes LIKE '%;DS;%'
                      OR s.normalized_outcomes LIKE '%;CA;%'
                      OR s.normalized_outcomes LIKE '%;RI;%'
                      OR s.normalized_outcomes LIKE '%;OT;%'
                    THEN 1
                    ELSE 0
                END
            ) OVER (PARTITION BY s.primaryid)
            AS BIT
        ) AS is_serious_flag,

        CAST(
            MAX(
                CASE
                    WHEN s.normalized_outcomes LIKE '%;HO;%'
                    THEN 1
                    ELSE 0
                END
            ) OVER (PARTITION BY s.primaryid)
            AS BIT
        ) AS is_hospitalized_flag,

        CAST(
            MAX(
                CASE
                    WHEN s.normalized_outcomes LIKE '%;LT;%'
                    THEN 1
                    ELSE 0
                END
            ) OVER (PARTITION BY s.primaryid)
            AS BIT
        ) AS is_life_threatening_flag,

        CAST(
            MAX(
                CASE
                    WHEN s.normalized_outcomes LIKE '%;DS;%'
                    THEN 1
                    ELSE 0
                END
            ) OVER (PARTITION BY s.primaryid)
            AS BIT
        ) AS is_disability_flag,

        CAST(
            MAX(
                CASE
                    WHEN s.normalized_outcomes LIKE '%;CA;%'
                    THEN 1
                    ELSE 0
                END
            ) OVER (PARTITION BY s.primaryid)
            AS BIT
        ) AS is_congenital_anomaly_flag,

        CAST(
            MAX(
                CASE
                    WHEN s.normalized_outcomes LIKE '%;RI;%'
                    THEN 1
                    ELSE 0
                END
            ) OVER (PARTITION BY s.primaryid)
            AS BIT
        ) AS is_required_intervention_flag,

        CAST(
            MAX(
                CASE
                    WHEN s.normalized_outcomes LIKE '%;OT;%'
                    THEN 1
                    ELSE 0
                END
            ) OVER (PARTITION BY s.primaryid)
            AS BIT
        ) AS is_other_serious_flag,

        -- Reporting lag is only calculated when both dates are valid.
        CASE
            WHEN s.event_date IS NOT NULL
             AND s.fda_dt IS NOT NULL
             AND s.fda_dt >= s.event_date
            THEN DATEDIFF(DAY, s.event_date, s.fda_dt)
            ELSE NULL
        END AS reporting_lag_days,

        -- Counts are based on Silver drug rows, not unique drug names.
        COUNT(*) OVER (
            PARTITION BY s.primaryid
        ) AS reported_drug_count,

        SUM(
            CASE
                WHEN UPPER(
                    LTRIM(
                        RTRIM(
                            COALESCE(s.role_cod, '')
                        )
                    )
                ) = 'PS'
                THEN 1
                ELSE 0
            END
        ) OVER (
            PARTITION BY s.primaryid
        ) AS primary_suspect_drug_count,

        MAX(
            CASE
                WHEN COALESCE(s.dq_date_conflict, 0) = 1
                THEN 1
                ELSE 0
            END
        ) OVER (
            PARTITION BY s.primaryid
        ) AS has_date_conflict_flag,

        -- Representative row: prioritize drug role, then drug sequence.
        ROW_NUMBER() OVER
        (
            PARTITION BY s.primaryid

            ORDER BY
                CASE
                    WHEN UPPER(
                        LTRIM(
                            RTRIM(
                                COALESCE(s.role_cod, '')
                            )
                        )
                    ) = 'PS' THEN 1

                    WHEN UPPER(
                        LTRIM(
                            RTRIM(
                                COALESCE(s.role_cod, '')
                            )
                        )
                    ) = 'SS' THEN 2

                    WHEN UPPER(
                        LTRIM(
                            RTRIM(
                                COALESCE(s.role_cod, '')
                            )
                        )
                    ) = 'I' THEN 3

                    WHEN UPPER(
                        LTRIM(
                            RTRIM(
                                COALESCE(s.role_cod, '')
                            )
                        )
                    ) = 'C' THEN 4

                    ELSE 5
                END,

                CASE
                    WHEN s.drug_seq IS NULL THEN 1
                    ELSE 0
                END,

                s.drug_seq ASC
        ) AS rn

    FROM normalized_source AS s
)

SELECT
    primaryid,
    caseid,
    caseversion,
    quarter,

    event_date,
    fda_dt,
    init_fda_dt,

    event_date_key,
    fda_date_key,
    init_fda_date_key,

    occr_country,
    reporter_country,
    reporter_key,

    outcomes,
    side_effects,
    outcome_severity,

    is_fatal_flag,
    is_serious_flag,
    is_hospitalized_flag,
    is_life_threatening_flag,
    is_disability_flag,
    is_congenital_anomaly_flag,
    is_required_intervention_flag,
    is_other_serious_flag,

    reporting_lag_days,

    reported_drug_count,
    primary_suspect_drug_count,

    CAST(
        has_date_conflict_flag
        AS BIT
    ) AS has_date_conflict_flag

FROM report_level

WHERE rn = 1;

GO


/*
-------------------------------------------------------------
1.2 Gold.vw_Fact_ReportDrugs
    Grain: One row per valid (primaryid, drug_seq).

    Logic:
        - Preserves the drug-level grain from Silver.FAERS_Clean.
        - Excludes rows with NULL primaryid or drug_seq because they
          cannot participate in the declared composite grain.
        - Generates a deterministic SHA2_256 drug_key using the same
          normalized, length-prefixed attributes as vw_Dim_Drug.
        - Keeps raw therapy_duration_days and separately exposes a
          validated duration that excludes date-conflict and negative
          duration rows.
        - Derives outcome flags from FAERS outcome codes, not from the
          derived outcome_severity label.
        - Exposes indication_category for analytical use in BI tools.
-------------------------------------------------------------
*/

CREATE OR ALTER VIEW Gold.vw_Fact_ReportDrugs
AS

WITH normalized_source AS
(
    SELECT
        s.*,

        COALESCE(
            NULLIF(LTRIM(RTRIM(s.drugname)), ''),
            'UNKNOWN'
        ) AS drugname_norm,

        COALESCE(
            NULLIF(LTRIM(RTRIM(s.prod_ai)), ''),
            'UNKNOWN'
        ) AS prod_ai_norm,

        COALESCE(
            NULLIF(LTRIM(RTRIM(s.route)), ''),
            'UNKNOWN'
        ) AS route_norm,

        COALESCE(
            NULLIF(LTRIM(RTRIM(s.dose_form)), ''),
            'UNKNOWN'
        ) AS dose_form_norm,

        COALESCE(
            NULLIF(LTRIM(RTRIM(s.dose_form_category)), ''),
            'Unknown'
        ) AS dose_form_category_norm,

        ';' +
        REPLACE(
            REPLACE(
                UPPER(COALESCE(s.outcomes, '')),
                ' ',
                ''
            ),
            ',',
            ';'
        ) + ';' AS normalized_outcomes

    FROM Silver.FAERS_Clean AS s

    WHERE s.primaryid IS NOT NULL
      AND s.drug_seq IS NOT NULL
),

flagged_source AS
(
    SELECT
        s.*,

        MAX(
            CASE
                WHEN s.normalized_outcomes LIKE '%;DE;%'
                THEN 1
                ELSE 0
            END
        ) OVER (
            PARTITION BY s.primaryid
        ) AS is_fatal_int,

        MAX(
            CASE
                WHEN s.normalized_outcomes LIKE '%;DE;%'
                  OR s.normalized_outcomes LIKE '%;LT;%'
                  OR s.normalized_outcomes LIKE '%;HO;%'
                  OR s.normalized_outcomes LIKE '%;DS;%'
                  OR s.normalized_outcomes LIKE '%;CA;%'
                  OR s.normalized_outcomes LIKE '%;RI;%'
                  OR s.normalized_outcomes LIKE '%;OT;%'
                THEN 1
                ELSE 0
            END
        ) OVER (
            PARTITION BY s.primaryid
        ) AS is_serious_int

    FROM normalized_source AS s
)

SELECT

    -- Grain keys.
    s.primaryid,
    s.drug_seq,
    s.caseid,
    s.quarter,

    -- Same deterministic key expression as Gold.vw_Dim_Drug.
    CONVERT(
        VARCHAR(64),
        HASHBYTES(
            'SHA2_256',
            CONCAT(
                LEN(UPPER(s.drugname_norm)),
                ':',
                UPPER(s.drugname_norm),
                '|',

                LEN(UPPER(s.prod_ai_norm)),
                ':',
                UPPER(s.prod_ai_norm),
                '|',

                LEN(UPPER(s.route_norm)),
                ':',
                UPPER(s.route_norm),
                '|',

                LEN(UPPER(s.dose_form_norm)),
                ':',
                UPPER(s.dose_form_norm),
                '|',

                LEN(UPPER(s.dose_form_category_norm)),
                ':',
                UPPER(s.dose_form_category_norm)
            )
        ),
        2
    ) AS drug_key,

    -- Drug and exposure attributes.
    s.drugname_norm AS drugname,
    s.prod_ai_norm AS prod_ai,

    COALESCE(
        NULLIF(
            UPPER(LTRIM(RTRIM(s.role_cod))),
            ''
        ),
        'UNK'
    ) AS role_cod,

    COALESCE(
        NULLIF(
            LTRIM(RTRIM(s.role_label)),
            ''
        ),
        'Unknown'
    ) AS role_label,

    CAST(
        CASE
            WHEN UPPER(
                LTRIM(
                    RTRIM(
                        COALESCE(s.role_cod, '')
                    )
                )
            ) IN ('PS', 'SS')
            THEN 1
            ELSE 0
        END
        AS BIT
    ) AS is_suspect_flag,

    s.route_norm AS route,
    s.dose_form_norm AS dose_form,
    s.dose_form_category_norm AS dose_form_category,

    s.dose_vbm,
    s.dose_amt,
    s.dose_unit,
    s.dose_freq,

    s.dechal,
    s.rechal,

    -- Original indication + new analytical category.
    s.indication,
    s.indication_category,

    -- Therapy dates and date keys.
    s.start_date,
    s.end_date,
    s.event_date,
    s.fda_dt,

    CAST(
        CONVERT(
            CHAR(8),
            s.start_date,
            112
        ) AS INT
    ) AS start_date_key,

    CAST(
        CONVERT(
            CHAR(8),
            s.end_date,
            112
        ) AS INT
    ) AS end_date_key,

    CAST(
        CONVERT(
            CHAR(8),
            s.event_date,
            112
        ) AS INT
    ) AS event_date_key,

    CAST(
        CONVERT(
            CHAR(8),
            s.fda_dt,
            112
        ) AS INT
    ) AS fda_date_key,

    s.therapy_duration_days,

    CASE
        WHEN COALESCE(
                s.dq_date_conflict,
                1
             ) = 0
         AND s.therapy_duration_days >= 0
        THEN s.therapy_duration_days

        ELSE NULL
    END AS valid_therapy_duration_days,

    -- Report-level outcomes repeated consistently across drug rows.
    COALESCE(
        LOWER(
            LTRIM(
                RTRIM(
                    s.outcome_severity
                )
            )
        ),
        'unknown'
    ) AS outcome_severity,

    CAST(
        s.is_fatal_int
        AS BIT
    ) AS is_fatal_flag,

    CAST(
        s.is_serious_int
        AS BIT
    ) AS is_serious_flag,

    -- Data-quality flag.
    s.dq_date_conflict

FROM flagged_source AS s;

GO


/*
=============================================================
Section 2: Logical Dimension Views
=============================================================
*/


/*
-------------------------------------------------------------
2.1 Gold.vw_Dim_Drug
    Grain: One row per distinct normalized drug formulation:
           drugname, prod_ai, route, dose_form, dose_form_category.

    Notes:
        - Uses the exact same normalization and hash-key expression
          as Gold.vw_Fact_ReportDrugs.
        - Drug role is intentionally not part of this Dimension because
          the same drug can have different roles across reports.
          role_cod and role_label therefore remain on the Drug Fact.
-------------------------------------------------------------
*/

CREATE OR ALTER VIEW Gold.vw_Dim_Drug
AS

WITH normalized_drugs AS
(
    SELECT DISTINCT

        COALESCE(
            NULLIF(LTRIM(RTRIM(s.drugname)), ''),
            'UNKNOWN'
        ) AS drugname_norm,

        COALESCE(
            NULLIF(LTRIM(RTRIM(s.prod_ai)), ''),
            'UNKNOWN'
        ) AS prod_ai_norm,

        COALESCE(
            NULLIF(LTRIM(RTRIM(s.route)), ''),
            'UNKNOWN'
        ) AS route_norm,

        COALESCE(
            NULLIF(LTRIM(RTRIM(s.dose_form)), ''),
            'UNKNOWN'
        ) AS dose_form_norm,

        COALESCE(
            NULLIF(LTRIM(RTRIM(s.dose_form_category)), ''),
            'UNKNOWN'
        ) AS dose_form_category_norm

    FROM Silver.FAERS_Clean AS s
)

SELECT

    CONVERT(
        VARCHAR(64),
        HASHBYTES(
            'SHA2_256',
            CONCAT(
                LEN(UPPER(drugname_norm)),
                ':',
                UPPER(drugname_norm),
                '|',

                LEN(UPPER(prod_ai_norm)),
                ':',
                UPPER(prod_ai_norm),
                '|',

                LEN(UPPER(route_norm)),
                ':',
                UPPER(route_norm),
                '|',

                LEN(UPPER(dose_form_norm)),
                ':',
                UPPER(dose_form_norm),
                '|',

                LEN(UPPER(dose_form_category_norm)),
                ':',
                UPPER(dose_form_category_norm)
            )
        ),
        2
    ) AS drug_key,

    drugname_norm AS drugname,
    prod_ai_norm AS prod_ai,
    route_norm AS route,
    dose_form_norm AS dose_form,
    dose_form_category_norm AS dose_form_category

FROM normalized_drugs;

GO


/*
-------------------------------------------------------------
2.2 Gold.vw_Dim_ReportPatient
    Grain: One row per non-NULL primaryid (report-level demographic
           profile, NOT a unique real-world patient).

    Logic:
        - Chooses the Silver row with the most populated demographic
          attributes (sex, age_years, age_group, weight_kg).
        - Uses the lowest drug_seq as a deterministic tie-breaker.
        - Exposes a completeness score so analysts can understand how
          many of the four profile attributes are populated.

    IMPORTANT:
        If demographic values conflict across drug rows for the same
        primaryid, this view selects the most complete row; it does not
        prove which conflicting value is correct. Such conflicts should
        be reviewed by the Gold Data Quality Checks.
-------------------------------------------------------------
*/

CREATE OR ALTER VIEW Gold.vw_Dim_ReportPatient
AS

WITH patient_per_report AS
(
    SELECT

        s.primaryid,

        COALESCE(
            NULLIF(LTRIM(RTRIM(s.sex)), ''),
            'Unknown'
        ) AS sex,

        s.age_years,

        COALESCE(
            NULLIF(LTRIM(RTRIM(s.age_group)), ''),
            'Unknown'
        ) AS age_group,

        s.weight_kg,

        CASE
            WHEN s.weight_kg IS NULL
                THEN 'Unknown'

            WHEN s.weight_kg < 50
                THEN 'Under 50 kg'

            WHEN s.weight_kg < 70
                THEN '50-69 kg'

            WHEN s.weight_kg < 90
                THEN '70-89 kg'

            WHEN s.weight_kg < 110
                THEN '90-109 kg'

            ELSE '110+ kg'
        END AS weight_group,

        (
            CASE
                WHEN NULLIF(
                    LTRIM(RTRIM(s.sex)),
                    ''
                ) IS NOT NULL
                THEN 1
                ELSE 0
            END

            +

            CASE
                WHEN s.age_years IS NOT NULL
                THEN 1
                ELSE 0
            END

            +

            CASE
                WHEN NULLIF(
                    LTRIM(RTRIM(s.age_group)),
                    ''
                ) IS NOT NULL
                THEN 1
                ELSE 0
            END

            +

            CASE
                WHEN s.weight_kg IS NOT NULL
                THEN 1
                ELSE 0
            END
        ) AS demographic_completeness_score,

        ROW_NUMBER() OVER
        (
            PARTITION BY s.primaryid

            ORDER BY

                (
                    CASE
                        WHEN NULLIF(
                            LTRIM(RTRIM(s.sex)),
                            ''
                        ) IS NOT NULL
                        THEN 1
                        ELSE 0
                    END

                    +

                    CASE
                        WHEN s.age_years IS NOT NULL
                        THEN 1
                        ELSE 0
                    END

                    +

                    CASE
                        WHEN NULLIF(
                            LTRIM(RTRIM(s.age_group)),
                            ''
                        ) IS NOT NULL
                        THEN 1
                        ELSE 0
                    END

                    +

                    CASE
                        WHEN s.weight_kg IS NOT NULL
                        THEN 1
                        ELSE 0
                    END
                ) DESC,

                CASE
                    WHEN s.drug_seq IS NULL
                    THEN 1
                    ELSE 0
                END,

                s.drug_seq ASC
        ) AS rn

    FROM Silver.FAERS_Clean AS s

    WHERE s.primaryid IS NOT NULL
)

SELECT

    primaryid,
    sex,
    age_years,
    age_group,
    weight_kg,
    weight_group,
    demographic_completeness_score

FROM patient_per_report

WHERE rn = 1;

GO


/*
-------------------------------------------------------------
2.3 Gold.vw_Dim_Date
    Grain: One row per distinct calendar date found in:
           event_date, fda_dt, init_fda_dt, start_date, and end_date.

    Notes:
        - date_key uses YYYYMMDD.
        - Month and weekday labels are generated using CASE mappings
          so they do not depend on the SQL Server session language.
        - day_of_week_num uses ISO-style numbering: Monday = 1,
          Sunday = 7.
        - No weekend flag is included because weekend definitions can
          vary by country and business context.
-------------------------------------------------------------
*/

CREATE OR ALTER VIEW Gold.vw_Dim_Date
AS

WITH all_dates AS
(
    SELECT
        event_date AS full_date

    FROM Silver.FAERS_Clean

    WHERE event_date IS NOT NULL


    UNION


    SELECT
        fda_dt

    FROM Silver.FAERS_Clean

    WHERE fda_dt IS NOT NULL


    UNION


    SELECT
        init_fda_dt

    FROM Silver.FAERS_Clean

    WHERE init_fda_dt IS NOT NULL


    UNION


    SELECT
        start_date

    FROM Silver.FAERS_Clean

    WHERE start_date IS NOT NULL


    UNION


    SELECT
        end_date

    FROM Silver.FAERS_Clean

    WHERE end_date IS NOT NULL
),

date_parts AS
(
    SELECT

        full_date,

        YEAR(full_date) AS year_num,

        DATEPART(
            QUARTER,
            full_date
        ) AS quarter_num,

        MONTH(full_date) AS month_num,

        DAY(full_date) AS day_num,

        (
            (
                DATEDIFF(
                    DAY,
                    CONVERT(DATE, '19000101', 112),
                    full_date
                ) % 7 + 7
            ) % 7
        ) + 1 AS day_of_week_num

    FROM all_dates
)

SELECT

    CAST(
        CONVERT(
            CHAR(8),
            full_date,
            112
        ) AS INT
    ) AS date_key,

    full_date,

    year_num,

    quarter_num,

    CONCAT(
        year_num,
        'Q',
        quarter_num
    ) AS quarter_label,

    month_num,

    CASE month_num
        WHEN 1 THEN 'January'
        WHEN 2 THEN 'February'
        WHEN 3 THEN 'March'
        WHEN 4 THEN 'April'
        WHEN 5 THEN 'May'
        WHEN 6 THEN 'June'
        WHEN 7 THEN 'July'
        WHEN 8 THEN 'August'
        WHEN 9 THEN 'September'
        WHEN 10 THEN 'October'
        WHEN 11 THEN 'November'
        WHEN 12 THEN 'December'
    END AS month_name,

    CONVERT(
        CHAR(7),
        full_date,
        120
    ) AS year_month,

    day_num,

    day_of_week_num,

    CASE day_of_week_num
        WHEN 1 THEN 'Monday'
        WHEN 2 THEN 'Tuesday'
        WHEN 3 THEN 'Wednesday'
        WHEN 4 THEN 'Thursday'
        WHEN 5 THEN 'Friday'
        WHEN 6 THEN 'Saturday'
        WHEN 7 THEN 'Sunday'
    END AS day_of_week_name

FROM date_parts;

GO


/*
-------------------------------------------------------------
2.4 Gold.vw_Dim_Geography
    Grain: One row per distinct normalized value found in occr_country
           or reporter_country, including UNKNOWN when NULL/blank.

    Notes:
        - This Dimension supports role-playing joins from the report
          Fact using occr_country and reporter_country.
        - Values are normalized, not translated into country names.
        - is_us_flag is based on the source value 'US'; other values
          are not assumed to be ISO codes without source validation.
-------------------------------------------------------------
*/

CREATE OR ALTER VIEW Gold.vw_Dim_Geography
AS

WITH all_countries AS
(
    SELECT

        COALESCE(
            NULLIF(
                UPPER(
                    LTRIM(
                        RTRIM(occr_country)
                    )
                ),
                ''
            ),
            'UNKNOWN'
        ) AS country_code

    FROM Silver.FAERS_Clean


    UNION


    SELECT

        COALESCE(
            NULLIF(
                UPPER(
                    LTRIM(
                        RTRIM(reporter_country)
                    )
                ),
                ''
            ),
            'UNKNOWN'
        ) AS country_code

    FROM Silver.FAERS_Clean
)

SELECT

    country_code,

    CAST(
        CASE
            WHEN country_code = 'US'
            THEN 1
            ELSE 0
        END
        AS BIT
    ) AS is_us_flag,

    CAST(
        CASE
            WHEN country_code = 'UNKNOWN'
            THEN 1
            ELSE 0
        END
        AS BIT
    ) AS is_unknown_flag

FROM all_countries;

GO


/*
-------------------------------------------------------------
2.5 Gold.vw_Dim_Reporter
    Grain: One row per distinct normalized combination of
           (occp_cod, rept_cod, i_f_code).

    Logic:
        - Uses the same length-prefixed reporter_key expression as
          Gold.vw_Fact_AdverseEvents.
        - Keeps original codes and provides readable labels.
        - Unrecognized codes remain visible as raw codes and receive
          'Other / Unmapped' or 'Unknown' labels instead of being lost.
-------------------------------------------------------------
*/

CREATE OR ALTER VIEW Gold.vw_Dim_Reporter
AS

WITH distinct_reporters AS
(
    SELECT DISTINCT

        COALESCE(
            NULLIF(
                UPPER(
                    LTRIM(
                        RTRIM(occp_cod)
                    )
                ),
                ''
            ),
            'UNKNOWN'
        ) AS occp_cod,

        COALESCE(
            NULLIF(
                UPPER(
                    LTRIM(
                        RTRIM(rept_cod)
                    )
                ),
                ''
            ),
            'UNKNOWN'
        ) AS rept_cod,

        COALESCE(
            NULLIF(
                UPPER(
                    LTRIM(
                        RTRIM(i_f_code)
                    )
                ),
                ''
            ),
            'UNKNOWN'
        ) AS i_f_code

    FROM Silver.FAERS_Clean
)

SELECT

    CONCAT(
        LEN(occp_cod),
        ':',
        occp_cod,
        '|',

        LEN(rept_cod),
        ':',
        rept_cod,
        '|',

        LEN(i_f_code),
        ':',
        i_f_code
    ) AS reporter_key,

    occp_cod,

    CASE occp_cod
        WHEN 'MD' THEN 'Physician'
        WHEN 'PH' THEN 'Pharmacist'
        WHEN 'OT' THEN 'Other / Unmapped'
        WHEN 'CN' THEN 'Consumer'
        WHEN 'LW' THEN 'Lawyer'
        WHEN 'UNKNOWN' THEN 'Unknown'
        ELSE 'Other Health Professional'
    END AS occp_label,

    CAST(
        CASE
            WHEN occp_cod IN ('MD', 'PH', 'OT')
            THEN 1
            ELSE 0
        END
        AS BIT
    ) AS is_healthcare_professional_flag,

    rept_cod,

    CASE rept_cod
        WHEN 'EXP' THEN 'Expedited'
        WHEN 'PER' THEN 'Periodic'
        WHEN 'DIR' THEN 'Direct'
        WHEN 'UNKNOWN' THEN 'Unknown'
        ELSE 'Other / Unmapped'
    END AS rept_label,

    i_f_code,

    CASE i_f_code
        WHEN 'I' THEN 'Initial'
        WHEN 'F' THEN 'Follow-up'
        WHEN 'UNKNOWN' THEN 'Unknown'
        ELSE 'Other / Unmapped'
    END AS i_f_label

FROM distinct_reporters;

GO